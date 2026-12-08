import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from youtube_transcript_api import YouTubeTranscriptApi

BASE_DIR = 'C:/Users/igor/ovoschevoz_music'
TR_DIR = os.path.join(BASE_DIR, 'transcripts')
MANIFEST_PATH = os.path.join(BASE_DIR, 'manifest.json')
VIDEOS_PATH = os.path.join(BASE_DIR, 'channel_videos.json')

os.makedirs(TR_DIR, exist_ok=True)

with open(VIDEOS_PATH, 'r', encoding='utf-8') as f:
    videos = json.load(f)['videos']

existing_manifest = {}
if os.path.exists(MANIFEST_PATH):
    with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
        for m in json.load(f):
            existing_manifest[m['index']] = m

PERMANENT_MARKERS = (
    'members-only',
    "this channel's members",
    'Join this channel',
    'VideoUnavailable',
    'video is unavailable',
    'video is unplayable',
    'TranscriptsDisabled',
    'Subtitles are disabled',
    'NoTranscriptFound',
    'No transcripts were found',
    'AgeRestricted',
    'private video',
)

BLOCK_MARKERS = (
    'IpBlocked',
    'RequestBlocked',
    'Too Many Requests',
    '429',
    'blocking requests from your IP',
)

thread_local = threading.local()
lock = threading.Lock()
block_streak = 0
abort_event = threading.Event()


def get_api():
    if not hasattr(thread_local, 'api'):
        thread_local.api = YouTubeTranscriptApi()
    return thread_local.api


def classify_error(err_text: str) -> str:
    low = err_text.lower()
    if 'member' in low or 'спонсор' in low or 'unplayable' in low:
        return 'members_only'
    if 'subtitles are disabled' in low or 'transcriptsdisabled' in low or 'no transcript' in low:
        return 'no_transcript'
    if 'unavailable' in low or 'private' in low or 'age' in low:
        return 'unavailable'
    if any(m.lower() in low for m in BLOCK_MARKERS):
        return 'ip_blocked'
    return 'error'


def is_permanent(err_text: str) -> bool:
    low = err_text.lower()
    return any(m.lower() in low for m in PERMANENT_MARKERS)


def is_block(err_text: str) -> bool:
    low = err_text.lower()
    return any(m.lower() in low for m in BLOCK_MARKERS)


def fetch_one(idx: int, v: dict) -> dict:
    global block_streak
    vid = v['id']
    title = v['title']
    pad = f'{idx:02d}' if idx < 100 else f'{idx:03d}'
    txt_path = os.path.join(TR_DIR, f'{pad}_{vid}.txt')

    # Keep already completed entries (including 1..50)
    prev = existing_manifest.get(idx)
    if prev and prev.get('id') == vid:
        if prev.get('status') == 'ok' and os.path.exists(prev.get('transcript_path', '')) and os.path.getsize(prev['transcript_path']) > 50:
            return prev
        if idx <= 50 and prev.get('status') not in (None, 'pending', 'ip_blocked', 'error'):
            return prev

    # Check if transcript file already on disk
    for cand in (txt_path, os.path.join(TR_DIR, f'{idx:03d}_{vid}.txt')):
        if os.path.exists(cand) and os.path.getsize(cand) > 50:
            with open(cand, 'r', encoding='utf-8') as f:
                txt = f.read()
            return {
                'index': idx,
                'id': vid,
                'title': title,
                'url': f'https://www.youtube.com/watch?v={vid}',
                'transcript_path': cand,
                'status': 'ok',
                'lang': 'ru',
                'chars': len(txt),
                'error': None,
            }

    entry = {
        'index': idx,
        'id': vid,
        'title': title,
        'url': f'https://www.youtube.com/watch?v={vid}',
        'transcript_path': txt_path,
        'status': 'pending',
        'lang': None,
        'chars': 0,
        'error': None,
    }

    if abort_event.is_set():
        entry['status'] = 'aborted_ip_block'
        entry['error'] = 'Stopped early due to repeated YouTube IP blocks'
        return entry

    api = get_api()
    for attempt in range(3):
        try:
            time.sleep(0.25)
            tlist = api.list(vid)
            avail = [t.language_code for t in tlist]
            lang = 'ru' if 'ru' in avail else (avail[0] if avail else None)
            if not lang:
                entry['status'] = 'no_transcript'
                entry['error'] = 'No transcripts available'
                with lock:
                    block_streak = 0
                return entry
            tr = api.fetch(vid, languages=[lang])
            lines = []
            for i_seg, s in enumerate(tr):
                text = s.text.replace('\n', ' ').strip()
                if not text:
                    continue
                if i_seg % 10 == 0:
                    mins = int(s.start // 60)
                    secs = int(s.start % 60)
                    lines.append(f'[{mins:02d}:{secs:02d}] {text}')
                else:
                    lines.append(text)
            full_text = f'VIDEO #{idx}: {title}\nURL: {entry["url"]}\n\n' + ' '.join(lines)
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(full_text)
            entry['status'] = 'ok'
            entry['lang'] = lang
            entry['chars'] = len(full_text)
            entry['error'] = None
            with lock:
                block_streak = 0
            return entry
        except Exception as e:
            err_str = f'{type(e).__name__}: {e}'
            entry['error'] = err_str[:500]
            if is_permanent(err_str):
                entry['status'] = classify_error(err_str)
                with lock:
                    block_streak = 0
                return entry
            if is_block(err_str):
                with lock:
                    block_streak += 1
                    cur_streak = block_streak
                if cur_streak >= 8:
                    abort_event.set()
                    entry['status'] = 'ip_blocked'
                    return entry
                time.sleep(10 * (attempt + 1))
            else:
                time.sleep(3 * (attempt + 1))

    entry['status'] = classify_error(entry['error'] or '')
    return entry


def save_manifest(results_map: dict):
    ordered = [results_map[i] for i in sorted(results_map.keys())]
    tmp = MANIFEST_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(ordered, f, ensure_ascii=False, indent=2)
    os.replace(tmp, MANIFEST_PATH)


def main():
    t0 = time.time()
    results = dict(existing_manifest)
    todo = []
    for idx, v in enumerate(videos, 1):
        prev = results.get(idx)
        if prev and prev.get('id') == v['id'] and (
            (prev.get('status') == 'ok' and os.path.exists(prev.get('transcript_path', '')) and os.path.getsize(prev['transcript_path']) > 50)
            or (idx <= 50 and prev.get('status') not in (None, 'pending', 'ip_blocked', 'error', 'aborted_ip_block'))
        ):
            continue
        todo.append((idx, v))

    print(f'Total videos: {len(videos)}, already done: {len(videos) - len(todo)}, to fetch: {len(todo)}', flush=True)

    done_new = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        fut_map = {ex.submit(fetch_one, idx, v): idx for idx, v in todo}
        for fut in as_completed(fut_map):
            entry = fut.result()
            results[entry['index']] = entry
            done_new += 1
            if done_new % 20 == 0 or done_new == len(todo):
                save_manifest(results)
                ok_n = sum(1 for r in results.values() if r.get('status') == 'ok')
                mem_n = sum(1 for r in results.values() if r.get('status') == 'members_only')
                notr_n = sum(1 for r in results.values() if r.get('status') == 'no_transcript')
                blk_n = sum(1 for r in results.values() if r.get('status') in ('ip_blocked', 'aborted_ip_block'))
                oth_n = len(results) - ok_n - mem_n - notr_n - blk_n
                elapsed = int(time.time() - t0)
                print(f'Progress: {len(results)}/{len(videos)} (+{done_new}/{len(todo)}) [{elapsed}s] | ok={ok_n} members={mem_n} no_tr={notr_n} blocked={blk_n} other={oth_n}', flush=True)

    save_manifest(results)
    counts = {}
    for r in results.values():
        st = r.get('status', 'unknown')
        counts[st] = counts.get(st, 0) + 1
    print(f'DONE in {int(time.time() - t0)}s | counts={json.dumps(counts, ensure_ascii=False)}', flush=True)


if __name__ == '__main__':
    main()
