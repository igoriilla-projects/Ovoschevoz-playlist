import os, sys, json, csv, re, time, threading, unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
import requests
from requests.adapters import HTTPAdapter

BASE = 'C:/Users/igor/ovoschevoz_music'
CSV_IN = f'{BASE}/tracks.csv'
CACHE_PATH = f'{BASE}/track_metadata_cache.json'

BAD_TRACK_KW = (
    'karaoke', 'lullaby', 'tribute', 'made famous', 'instrumental', 'ringtone',
    '8-bit', '8 bit', 'piano version', 'music box', 'workout', 'cover version',
    'кавер', 'караоке', 'минус', 'in the style of'
)
LIVE_REMIX_KW = ('(live', '[live', ' live ', ' live)', 'remix', 'ремикс', 'acoustic', 'акустик', 'unplugged', 'demo', 'club mix', 'radio edit', 'concert', 'концерт')
COMP_KW = (
    'greatest hits', 'best of', 'the very best', 'the best', 'collection', 'anthology',
    'essentials', 'ultimate', 'complete', 'gold', 'platinum', 'legends', 'various',
    'this is it', 'now that', 'now!', 'hits of', 'top hits', 'party hits', 'workout',
    'malhar', 'academia', 'fitness', 'running', 'driving', 'chillout', 'party mix',
    'soundtrack', 'music from', 'best songs', 'the singles', 'all time', 'classic hits',
    'лучшие песни', 'лучшее', 'сборник', 'избранное', 'хиты', 'легенды русского',
    'grand collection', 'золотая коллекция', 'все хиты', 'mp3', '100 лучших', 'the best of',
    'power ballad', 'mega power', '80s', '90s', '70s', '2000s', 'hits 20', 'hits 19',
    'singles 19', 'singles 20', 'легенда'
)

_tls = threading.local()
def get_session():
    s = getattr(_tls, 'sess', None)
    if s is None:
        s = requests.Session()
        adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
        s.mount('https://', adapter)
        s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'})
        _tls.sess = s
    return s

ALBUM_CACHE = {}
ALBUM_LOCK = threading.Lock()
ITUNES_LOCK = threading.Lock()
ITUNES_NEXT_TS = 0.0
ITUNES_COOLDOWN_UNTIL = 0.0

DEEZER_SEM = threading.Semaphore(4)

def norm_str(s: str) -> str:
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace('ё', 'е')
    s = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', s)
    s = re.sub(r'[^a-zа-я0-9]+', ' ', s).strip()
    return s

def clean_album_name(name: str) -> str:
    if not name: return ''
    s = name.strip()
    s = re.sub(r'\s*\((?:[^)]*(?:remaster|deluxe|bonus|anniversary|expanded|edition|version|box set|reissue|special|super deluxe|explicit|clean|international|standard|digital)[^)]*)\)', '', s, flags=re.I)
    s = re.sub(r'\s*\[(?:[^\]]*(?:remaster|deluxe|bonus|anniversary|expanded|edition|version)[^\]]*)\]', '', s, flags=re.I)
    s = re.sub(r'\s*-\s*Single$', '', s, flags=re.I)
    s = re.sub(r'\s*-\s*EP$', '', s, flags=re.I)
    return s.strip()

def token_overlap(a: str, b: str) -> float:
    ta = set(norm_str(a).split()) - {'the', 'a', 'an', 'of', 'in', 'to', 'and', 'feat', 'ft', 'и', 'в', 'на'}
    tb = set(norm_str(b).split()) - {'the', 'a', 'an', 'of', 'in', 'to', 'and', 'feat', 'ft', 'и', 'в', 'на'}
    if not ta or not tb:
        na, nb = norm_str(a), norm_str(b)
        if not na or not nb: return 0.0
        return 1.0 if (na in nb or nb in na) else 0.0
    return len(ta & tb) / len(ta)

def is_ru_cis(artist: str, song: str) -> bool:
    if re.search(r'[а-яА-ЯёЁ]', artist + ' ' + song):
        return True
    al = artist.lower()
    return any(x in al for x in ('t.a.t.u', 'serebro', 'little big', 'hi-fi', 'face', 'pharaoh', 'jony', 'feduk', 'miyagi', 'zivert', 'loboda', 'noize mc', 'oxxxymiron', 'quest pistols', 'the hatters', 'lumen', 'louna', 'smash!!', 'morgenshtern', 'instasamka', 'monetochka', 'niletto', 'dabro', 'iowa', 'kazka', 'naviband', 'maruv', 'dorn', 'monatik'))

def clean_queries(artist: str, song: str):
    song_q = re.sub(r'\([^)]*\)', '', song).strip() or song
    artist_q = re.split(r'\s*(?:&|,|feat\.?|ft\.?| и )\s*', artist, flags=re.I)[0].strip() or artist
    return artist_q, song_q

def deezer_get(url: str, params=None):
    sess = get_session()
    for attempt in range(4):
        try:
            with DEEZER_SEM:
                r = sess.get(url, params=params, timeout=10)
            if r.status_code == 200:
                d = r.json()
                if isinstance(d, dict) and (d.get('error') or {}).get('code') == 4:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return d
            elif r.status_code in (429, 500, 502, 503):
                time.sleep(1.5 * (attempt + 1))
            else:
                return None
        except Exception:
            time.sleep(1.0)
    return None

def get_deezer_album(alb_id: int):
    with ALBUM_LOCK:
        if alb_id in ALBUM_CACHE:
            return ALBUM_CACHE[alb_id]
    ad = deezer_get(f'https://api.deezer.com/album/{alb_id}')
    info = None
    if isinstance(ad, dict) and ad.get('id'):
        rd = (ad.get('release_date') or '')[:4]
        yr = int(rd) if (rd.isdigit() and 1920 <= int(rd) <= 2026) else None
        gs = (ad.get('genres') or {}).get('data') or []
        genre = gs[0].get('name') or '' if gs else ''
        info = {
            'year': yr,
            'record_type': (ad.get('record_type') or '').lower(),
            'artist': (ad.get('artist') or {}).get('name') or '',
            'genre': genre,
            'title': ad.get('title') or '',
        }
    with ALBUM_LOCK:
        ALBUM_CACHE[alb_id] = info
    return info

def fetch_deezer(artist: str, song: str):
    artist_q, song_q = clean_queries(artist, song)
    items = []
    d = deezer_get('https://api.deezer.com/search', {'q': f'artist:"{artist_q}" track:"{song_q}"', 'limit': 15})
    if d and d.get('data'):
        items = d['data']
    else:
        d2 = deezer_get('https://api.deezer.com/search', {'q': f'{artist_q} {song_q}', 'limit': 15})
        if d2 and d2.get('data'):
            items = d2['data']
    if not items:
        return None

    prelim = []
    for x in items:
        xa = (x.get('artist') or {}).get('name') or ''
        xt = x.get('title') or ''
        alb = x.get('album') or {}
        xc = alb.get('title') or ''
        alb_id = alb.get('id')
        xal, xtl, xcl = xa.lower(), xt.lower(), xc.lower()
        if any(b in xtl or b in xcl or b in xal for b in BAD_TRACK_KW):
            continue
        a_ov = max(token_overlap(artist, xa), token_overlap(artist_q, xa))
        s_ov = token_overlap(song_q, xt)
        if a_ov < 0.45 or s_ov < 0.45:
            continue
        is_live = 1 if any(k in xtl or k in xcl for k in LIVE_REMIX_KW) else 0
        is_comp = 1 if any(k in xcl for k in COMP_KW) else 0
        is_single = 1 if (norm_str(xc) == norm_str(xt)) else 0
        exact_bonus = 0 if (a_ov >= 0.85 and s_ov >= 0.85) else 1
        prelim.append((is_live, exact_bonus, is_comp, is_single, alb_id, xc, xa, xt))
    if not prelim:
        return None

    prelim.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    seen_albs = set()
    scored = []
    for is_live, exact_bonus, is_comp, is_single, alb_id, xc, xa, xt in prelim:
        if not alb_id or alb_id in seen_albs:
            continue
        seen_albs.add(alb_id)
        ainfo = get_deezer_album(alb_id)
        if not ainfo:
            continue
        rtype = ainfo['record_type']
        alb_art = ainfo['artist']
        is_va = 1 if (alb_art.lower() in ('various artists', 'сборник', 'разные исполнители') or (alb_art and token_overlap(alb_art, xa) < 0.3)) else 0
        is_comp2 = 1 if (is_comp or is_va or rtype == 'compile') else 0
        is_single2 = 1 if (is_single or rtype in ('single', 'ep')) else 0
        yr = ainfo['year']
        yr_sort = yr if yr else 9999
        scored.append((is_va, is_live, exact_bonus, is_comp2, is_single2, yr_sort, yr, clean_album_name(xc) or xc, ainfo['genre'], xa, xt))
        if len(seen_albs) >= 4:
            break
    if not scored:
        return None
    scored.sort()
    best = scored[0]
    valid_yrs = [c[6] for c in scored if c[6] and c[1] == 0 and c[2] == best[2]]
    earliest_yr = min(valid_yrs) if valid_yrs else best[6]
    return {
        'year': earliest_yr,
        'album': best[7],
        'genre': best[8],
        'matched_artist': best[9],
        'matched_song': best[10],
        'source': 'deezer',
    }

def pick_best_itunes(artist: str, song: str, results: list):
    cands = []
    artist_q, song_match = clean_queries(artist, song)
    for x in results:
        xa = x.get('artistName') or ''
        xt = x.get('trackName') or ''
        xc = x.get('collectionName') or ''
        rd = (x.get('releaseDate') or '')[:4]
        if not rd.isdigit():
            continue
        yr = int(rd)
        if yr < 1920 or yr > 2026:
            continue
        xal, xtl, xcl = xa.lower(), xt.lower(), xc.lower()
        if any(b in xtl or b in xcl or b in xal for b in BAD_TRACK_KW):
            continue
        a_ov = max(token_overlap(artist, xa), token_overlap(artist_q, xa))
        s_ov = token_overlap(song_match, xt)
        if a_ov < 0.45 or s_ov < 0.45:
            continue
        col_art = (x.get('collectionArtistName') or '').lower()
        is_va = 1 if (col_art in ('various artists', 'сборник', 'разные исполнители') or x.get('collectionArtistId') == 36270 or (col_art and token_overlap(col_art, xa) < 0.3)) else 0
        is_live = 1 if any(k in xtl or k in xcl for k in LIVE_REMIX_KW) else 0
        is_comp = 1 if (is_va or any(k in xcl for k in COMP_KW)) else 0
        is_single = 1 if (xcl.endswith('- single') or xcl.endswith('- ep') or norm_str(xc) == norm_str(xt)) else 0
        exact_bonus = 0 if (a_ov >= 0.85 and s_ov >= 0.85) else 1
        cands.append((is_va, is_live, exact_bonus, is_comp, is_single, yr, clean_album_name(xc), xc, x.get('primaryGenreName') or '', xa, xt))
    if not cands:
        return None
    cands.sort()
    best = cands[0]
    non_live = [c[5] for c in cands if c[1] == 0 and c[2] == best[2]]
    earliest_yr = min(non_live) if non_live else best[5]
    album_clean = best[6] or best[7]
    return {
        'year': earliest_yr,
        'album': album_clean,
        'genre': best[8],
        'matched_artist': best[9],
        'matched_song': best[10],
        'source': 'itunes',
    }

def fetch_itunes(artist: str, song: str, country: str):
    global ITUNES_NEXT_TS, ITUNES_COOLDOWN_UNTIL
    artist_q, song_q = clean_queries(artist, song)
    with ITUNES_LOCK:
        now = time.time()
        if now < ITUNES_COOLDOWN_UNTIL:
            return None
        wait = ITUNES_NEXT_TS - now
        if wait > 0:
            time.sleep(wait)
        ITUNES_NEXT_TS = time.time() + 3.2
        try:
            r = get_session().get(
                'https://itunes.apple.com/search',
                params={'term': f'{artist_q} {song_q}', 'entity': 'song', 'limit': 15, 'country': country},
                timeout=10,
            )
            if r.status_code == 200:
                return pick_best_itunes(artist, song, r.json().get('results', []))
            elif r.status_code in (403, 429):
                ITUNES_COOLDOWN_UNTIL = time.time() + 60.0
                return None
        except Exception:
            return None
    return None

def lookup_one(pair):
    artist, song = pair
    res = fetch_deezer(artist, song)
    if not res or not res.get('year'):
        ru = is_ru_cis(artist, song)
        primary = 'RU' if ru else 'US'
        it_res = fetch_itunes(artist, song, primary)
        if not it_res:
            it_res = fetch_itunes(artist, song, 'US' if ru else 'RU')
        if it_res:
            res = it_res
    if not res:
        res = {'year': None, 'album': '', 'genre': '', 'source': 'not_found'}
    return pair, res

def main():
    test_limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    with open(CSV_IN, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    pairs = sorted({(r['artist'].strip(), r['song'].strip()) for r in rows if r['artist'].strip() and r['song'].strip()})
    cache = {}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, encoding='utf-8') as f:
            cache = json.load(f)
    todo = [p for p in pairs if f'{p[0]}|||{p[1]}' not in cache]
    if test_limit > 0:
        todo = todo[:test_limit]
    print(f'Total unique named pairs: {len(pairs)} | cached: {len(cache)} | to fetch: {len(todo)}', flush=True)
    if not todo:
        return
    t0 = time.time()
    done = 0
    stats = Counter()
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(lookup_one, p) for p in todo]
        for fut in as_completed(futs):
            (a, s), res = fut.result()
            cache[f'{a}|||{s}'] = res
            stats[res.get('source', 'unknown')] += 1
            done += 1
            if test_limit > 0:
                print(f'  {a} — {s} => {res.get("year")} | {res.get("album")} [{res.get("source")}]', flush=True)
            if done % 50 == 0 or done == len(todo):
                tmp = CACHE_PATH + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump(cache, f, ensure_ascii=False, indent=2)
                os.replace(tmp, CACHE_PATH)
                rate = done / max(0.1, time.time() - t0)
                eta = (len(todo) - done) / max(0.01, rate) / 60
                print(f'Progress: {done}/{len(todo)} [{time.time()-t0:.0f}s, {rate:.2f}/s, ETA {eta:.1f}m] {dict(stats)}', flush=True)
    print(f'DONE in {time.time()-t0:.1f}s | {dict(stats)}', flush=True)

if __name__ == '__main__':
    main()
