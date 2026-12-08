import os, sys, json, csv, re, time, urllib.request, urllib.parse, urllib.error, unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter, defaultdict

BASE = 'C:/Users/igor/ovoschevoz_music'
CSV_IN = f'{BASE}/tracks.csv'
CACHE_PATH = f'{BASE}/track_metadata_cache.json'

BAD_TRACK_KW = (
    'karaoke', 'lullaby', 'tribute', 'made famous', 'instrumental', 'ringtone',
    '8-bit', '8 bit', 'piano version', 'music box', 'workout', 'cover version',
    'кавер', 'караоке', 'минус'
)
LIVE_REMIX_KW = ('(live', '[live', ' live ', 'remix', 'ремикс', 'acoustic', 'акустик', 'unplugged', 'demo', 'club mix', 'radio edit')
COMP_KW = (
    'greatest hits', 'best of', 'the very best', 'the best', 'collection', 'anthology',
    'essentials', 'ultimate', 'complete', 'gold', 'platinum', 'legends', 'various',
    'this is it', 'now that', 'now!', 'hits of', 'top hits', 'party hits', 'workout',
    'malhar', 'academia', 'fitness', 'running', 'driving', 'chillout', 'party mix',
    'soundtrack', 'music from', 'best songs', 'the singles', 'all time', 'classic hits',
    'лучшие песни', 'лучшее', 'сборник', 'избранное', 'хиты', 'легенды русского',
    'grand collection', 'золотая коллекция', 'все хиты', 'mp3', '100 лучших', 'the best of'
)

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
    # Strip common remaster/deluxe/bonus suffixes
    s = re.sub(r'\s*\((?:[^)]*(?:remaster|deluxe|bonus|anniversary|expanded|edition|version|box set|reissue|special|super deluxe|explicit|clean)[^)]*)\)', '', s, flags=re.I)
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
    inter = len(ta & tb)
    return inter / len(ta)

def is_ru_cis(artist: str, song: str) -> bool:
    if re.search(r'[а-яА-ЯёЁ]', artist + ' ' + song):
        return True
    al = artist.lower()
    return any(x in al for x in ('t.a.t.u', 'serebro', 'little big', 'hi-fi', 'face', 'pharaoh', 'jony', 'feduk', 'miyagi', 'zivert', 'loboda', 'noize mc', 'oxxxymiron', 'quest pistols', 'the hatters', 'lumen', 'louna', 'smash!!', 'morgenshtern', 'instasamka', 'monetochka', 'niletto', 'dabro', 'iowa', 'kazka'))

def http_get_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))

def pick_best_itunes(artist: str, song: str, results: list):
    cands = []
    # Clean song of 'OST ...' suffixes for matching
    song_match = re.sub(r'\(OST[^)]*\)', '', song, flags=re.I).strip()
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
        a_ov = max(token_overlap(artist, xa), token_overlap(re.split(r'\s*(?:&|,|feat\.?|ft\.?| и )\s*', artist, flags=re.I)[0], xa))
        s_ov = token_overlap(song_match, xt)
        # Require decent match on both artist and song
        if a_ov < 0.45 or s_ov < 0.45:
            continue
        col_art = (x.get('collectionArtistName') or '').lower()
        is_va = 1 if (col_art in ('various artists', 'сборник', 'разные исполнители') or x.get('collectionArtistId') == 36270 or (col_art and token_overlap(col_art, xa) < 0.3)) else 0
        is_live = 1 if any(k in xtl or k in xcl for k in LIVE_REMIX_KW) else 0
        is_comp = 1 if (is_va or any(k in xcl for k in COMP_KW)) else 0
        is_single = 1 if (xcl.endswith('- single') or xcl.endswith('- ep') or norm_str(xc) == norm_str(xt)) else 0
        # Score: prefer exact song/artist, non-live, studio album (never Various Artists), earliest release year
        exact_bonus = 0 if (a_ov >= 0.85 and s_ov >= 0.85) else 1
        cands.append((is_va, is_live, exact_bonus, is_comp, is_single, yr, clean_album_name(xc), xc, x.get('primaryGenreName') or '', xa, xt))
    if not cands:
        return None
    # Also find the earliest valid release year across all non-live exact matches (in case studio album is remastered with later releaseDate)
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
    song_q = re.sub(r'\([^)]*\)', '', song).strip() or song
    artist_q = re.split(r'\s*(?:&|,|feat\.?|ft\.?| и )\s*', artist, flags=re.I)[0].strip() or artist
    q = urllib.parse.urlencode({'term': f'{artist_q} {song_q}', 'entity': 'song', 'limit': 15, 'country': country})
    url = f'https://itunes.apple.com/search?{q}'
    for attempt in range(4):
        try:
            data = http_get_json(url, timeout=12)
            return pick_best_itunes(artist, song, data.get('results', []))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                time.sleep(3 * (attempt + 1))
            else:
                return None
        except Exception:
            time.sleep(1.5)
    return None

def fetch_deezer(artist: str, song: str):
    song_q = re.sub(r'\([^)]*\)', '', song).strip() or song
    artist_q = re.sub(r'\b(feat\.?|ft\.?)\b.*', '', artist, flags=re.I).strip() or artist
    q = urllib.parse.urlencode({'q': f'{artist_q} {song_q}', 'limit': 10})
    url = f'https://api.deezer.com/search?{q}'
    try:
        data = http_get_json(url, timeout=10)
        items = data.get('data', [])
        for x in items:
            xa = (x.get('artist') or {}).get('name') or ''
            xt = x.get('title') or ''
            if token_overlap(artist, xa) >= 0.45 and token_overlap(song_q, xt) >= 0.45:
                alb = x.get('album') or {}
                alb_id = alb.get('id')
                alb_title = clean_album_name(alb.get('title') or '')
                yr = None
                genre = ''
                if alb_id:
                    try:
                        ad = http_get_json(f'https://api.deezer.com/album/{alb_id}', timeout=10)
                        rd = (ad.get('release_date') or '')[:4]
                        if rd.isdigit() and 1920 <= int(rd) <= 2026:
                            yr = int(rd)
                        gs = (ad.get('genres') or {}).get('data') or []
                        if gs: genre = gs[0].get('name') or ''
                    except Exception:
                        pass
                return {
                    'year': yr,
                    'album': alb_title,
                    'genre': genre,
                    'matched_artist': xa,
                    'matched_song': xt,
                    'source': 'deezer',
                }
    except Exception:
        pass
    return None

def lookup_one(pair):
    artist, song = pair
    # Skip pure 'OST ...' without real track title if it starts with 'OST '
    ru = is_ru_cis(artist, song)
    primary = 'RU' if ru else 'US'
    secondary = 'US' if ru else 'RU'
    time.sleep(0.35)
    res = fetch_itunes(artist, song, primary)
    if not res:
        time.sleep(0.35)
        res = fetch_itunes(artist, song, secondary)
    if not res:
        res = fetch_deezer(artist, song)
    if not res:
        res = {'year': None, 'album': '', 'genre': '', 'source': 'not_found'}
    return pair, res

def main():
    test_limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    with open(CSV_IN, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    # Unique named (artist, song) pairs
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
    with ThreadPoolExecutor(max_workers=2) as ex:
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
