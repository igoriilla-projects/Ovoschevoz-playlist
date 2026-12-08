import os, sys, json, csv, re, time, unicodedata, threading, asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
import requests

BASE_DIR = 'C:/Users/igor/ovoschevoz_music'
INPUT_CSV = f'{BASE_DIR}/tracks_enriched.csv'
TOKENS_FILE = f'{BASE_DIR}/spotify_tokens.json'
SEARCH_CACHE_FILE = f'{BASE_DIR}/spotify_search_cache.json'
STATE_FILE = f'{BASE_DIR}/spotify_playlist_state.json'
MATCHED_CSV = f'{BASE_DIR}/spotify_matched.csv'
NOT_FOUND_CSV = f'{BASE_DIR}/spotify_not_found.csv'

PLAYLIST_URI = 'spotify:playlist:5lTVdNeLCNAokqviCvZKYw'
PLAYLIST_URL = 'https://open.spotify.com/playlist/5lTVdNeLCNAokqviCvZKYw'
PRE_ADDED_URIS = [
    'spotify:track:40riOy7x9W7GXjyGp4pjAv',  # Eagles - Hotel California
    'spotify:track:4GpN14TnR5kMxwh25bAqXV',  # ДДТ - Что такое осень
]

PATHFINDER_URL = 'https://api-partner.spotify.com/pathfinder/v2/query'
SEARCH_HASH = 'b02683192a98dde7966b5e6655a79eeb62713eab703eda9902c932818dd52751'
ADD_HASH = 'b907ad6b088d5bf7680fa81198996d58398c2d55dfcdf59fcc959e0be98a418a'
APP_VER = '1.3.14.1354.g719858534734'

TRANSLIT_MAP = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
    'і': 'i', 'ї': 'yi', 'є': 'ye', 'ґ': 'g', 'ў': 'u',
}

ANNO_PAREN_RE = re.compile(
    r'\s*\((?:OST|ост|реклама|из\s+(?:к/ф|м/ф|т/с|фильм|сериал|мульт|игр)|'
    r'фильм|сериал|мульт|кавер|cover|пародия|заставка|ремикс|remix|версия|'
    r'песня\s+из|саундтрек|soundtrack|theme)[^)]*\)',
    re.IGNORECASE,
)
GENERIC_TITLES = {'main title', 'theme', 'main theme', 'opening', 'intro', 'outro', 'soundtrack', 'ost'}
BAD_VERSION_WORDS = [
    'karaoke', 'tribute', 'lullaby', '8-bit', '8 bit', 'ringtone', 'music box',
    'piano cover', 'guitar cover', 'acoustic cover', 'cover version', 'made famous by',
    'in the style of', 'originally performed by', 'sped up', 'slowed', 'nightcore',
    'instrumental version', 'backing track', 'minus', 'минус', 'караоке',
]
SOFT_PENALTY_WORDS = ['live', 'remix', 'rmx', 'acoustic', 'demo', 'club mix', 'extended', 'radio edit', 'cover', 'instrumental']

ARTIST_ALIASES = {
    'тату': 'tatu', 't.a.t.u.': 'tatu', 'tatu': 'tatu',
    'би-2': 'bi 2', 'би 2': 'bi 2',
    'ддт': 'ddt',
    'макс корж': 'maks korzh',
    'маksим': 'maksim', 'макsим': 'maksim', 'максим': 'maksim',
    'кино': 'kino',
    'король и шут': 'korol i shut',
    'руки вверх': 'ruki vverh', 'руки вверх!': 'ruki vverh',
    'отпетые мошенники': 'otpetye moshenniki',
    'ленинград': 'leningrad',
    'земфира': 'zemfira',
    'сплин': 'splean',
    'агата кристи': 'agata kristi',
    'мумий тролль': 'mumiy troll',
    'наутилус помпилиус': 'nautilus pompilius',
    'сектор газа': 'sektor gaza',
    'гражданская оборона': 'grazhdanskaya oborona',
    'ария': 'aria',
    'кипелов': 'kipelov',
    'иванушки international': 'ivanushki international',
    'блестящие': 'blestyashie',
    'виа гра': 'via gra',
    'винта́ж': 'vintazh', 'винтаж': 'vintazh',
    'звери': 'zveri',
    'нервы': 'nervy',
    'пошлая молли': 'poshlaya molly',
    'лсп': 'lsp',
    'океан ельзи': 'okean elzy', 'океан эльзы': 'okean elzy',
    'бумбокс': 'boombox',
    'скриптонит': 'skriptonit',
    'баста': 'basta',
    'оксимирон': 'oxxxymiron', 'oxxxymiron': 'oxxxymiron',
    'моргенштерн': 'morgenshtern',
    'элджей': 'eldzhey',
    'тимати': 'timati',
    'егор крид': 'egor krid',
    'нюша': 'nyusha',
    'ёлка': 'elka', 'елка': 'elka',
    'алла пугачёва': 'alla pugacheva', 'алла пугачева': 'alla pugacheva',
    'валерий меладзе': 'valeriy meladze',
    'григорий лепс': 'grigoriy leps',
    'филипп киркоров': 'philipp kirkorov',
    'николай басков': 'nikolay baskov',
    'дима билан': 'dima bilan',
    'сергей лазарев': 'sergey lazarev',
    'полина гагарина': 'polina gagarina',
    'леонид агутин': 'leonid agutin',
    'софия ротару': 'sofiya rotaru',
    'игорь николаев': 'igor nikolaev',
    'михаил круг': 'mikhail krug',
    'шура': 'shura',
    'на-на': 'na na',
    'на на': 'na na',
    'любэ': 'lyube',
    'чайф': 'chaif',
    'чиж & co': 'chizh', 'чиж и ко': 'chizh',
    'смысловые галлюцинации': 'smyslovye gallyutsinatsii',
    'ногу свело!': 'nogu svelo', 'ногу свело': 'nogu svelo',
    'ляпис трубецкой': 'lyapis trubetskoy',
    'animal джаz': 'animal jazz',
    'порнофильмы': 'pornofilmy',
    'княzz': 'knyazz',
    'верка сердючка': 'verka serduchka',
    'таисия повалий': 'taisiya povaliy',
    'ирина аллегрова': 'irina allegrova',
    'таня буланова': 'tatyana bulanova', 'татьяна буланова': 'tatyana bulanova',
    'ласковый май': 'laskoviy may',
    'мираж': 'mirazh',
    'комбинация': 'kombinatsiya',
    'кар-мэн': 'car man',
    'технология': 'tehnologiya',
    'альянс': 'alyans',
    'браво': 'bravo',
    'машина времени': 'mashina vremeni',
    'воскресение': 'voskresenie',
    'аквариум': 'akvarium',
    'алиса': 'alisa',
    'пикник': 'piknik',
    'кремоторий': 'krematoriy', 'крематорий': 'krematoriy',
    'тайм-аут': 'time out',
    'несчастный случай': 'neschastniy sluchay',
    'мельница': 'melnitsa',
    'слот': 'slot',
    'lumen': 'lumen', 'люмен': 'lumen',
    'тараканы!': 'tarakany',
    'наив': 'naiv',
    'элизиум': 'elizium',
    'психея': 'psiheya',
    'amatory': 'amatory',
    'stigmata': 'stigmata',
    'дискотека авария': 'diskoteka avariya',
    'градусы': 'gradusy',
    'серебро': 'serebro',
    'фабрика': 'fabrika',
    'корни': 'korni',
    'гости из будущего': 'gosti iz buduschego',
    'вирус': 'virus', 'вирус!': 'virus',
    'краски': 'kraski',
    'демо': 'demo',
    'пропаганда': 'propaganda',
    'тату': 'tatu',
    'глюкоза': 'glyukoza', 'глюк’оzа': 'glyukoza',
    'виа гра': 'via gra',
    'а-студио': 'a studio', 'a-studio': 'a studio',
    'моральный кодекс': 'moralniy kodeks',
    'танцы минус': 'tantsy minus',
    'ночные снайперы': 'nochnye snaypery',
    'сурганова и оркестр': 'surganova',
    'чичерина': 'chicherina',
    'юта': 'yuta',
    'маша и медведи': 'masha i medvedi',
    'умантурман': 'uma2rman', 'uma2rman': 'uma2rman', 'уматурман': 'uma2rman',
    'каста': 'kasta',
    'многоточие': 'mnogotochie',
    'децл': 'detsl',
    'гуф': 'guf',
    'ак-47': 'ak 47',
    'noize mc': 'noize mc',
    'анакондаз': 'anacondaz',
    'монеточка': 'monetochka',
    'гречка': 'grechka',
    'алёна швец': 'alena shvets',
    'доря': 'dora', 'дора': 'dora',
    'инстасамка': 'instasamka',
    'клава кока': 'klava koka',
    'зиверт': 'zivert',
    'артик и асти': 'artik asti', 'artik & asti': 'artik asti',
    'хаммали & наваи': 'hammali navai',
    'мияги': 'miyagi',
    'макан': 'macan',
    'шаман': 'shaman',
}

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))

def translit_ru(s):
    out = []
    for ch in s.lower():
        out.append(TRANSLIT_MAP.get(ch, ch))
    return ''.join(out)

def norm_lat(s):
    if not s:
        return ''
    s0 = s.strip().lower()
    if s0 in ARTIST_ALIASES:
        s0 = ARTIST_ALIASES[s0]
    s0 = strip_accents(s0)
    s0 = translit_ru(s0)
    # Unify common transliteration variants
    s0 = s0.replace('shch', 'sh').replace('sch', 'sh').replace('kh', 'h')
    s0 = s0.replace('ph', 'f').replace('ck', 'k').replace('w', 'v')
    s0 = s0.replace('j', 'y').replace('ee', 'i').replace('ii', 'i').replace('iy', 'i').replace('yi', 'i')
    s0 = re.sub(r'[^a-z0-9]+', ' ', s0).strip()
    return s0

def token_overlap(a, b):
    ta = [t for t in a.split() if t]
    tb = [t for t in b.split() if t]
    if not ta or not tb:
        return 0.0
    sa, sb = set(ta), set(tb)
    # Exact or prefix/fuzzy token match
    matched = 0.0
    for w in sa:
        if w in sb:
            matched += 1.0
        else:
            best = max(SequenceMatcher(None, w, x).ratio() for x in sb)
            if best >= 0.78:
                matched += best
    return matched / len(sa)

def sim_str(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        shorter = min(len(a), len(b))
        longer = max(len(a), len(b))
        if shorter >= 3:
            return 0.85 + 0.15 * (shorter / longer)
    ov_ab = token_overlap(a, b)
    ov_ba = token_overlap(b, a)
    seq = SequenceMatcher(None, a, b).ratio()
    return max(seq, 0.7 * ov_ab + 0.3 * ov_ba)

def clean_song_for_search(song):
    s = song.strip()
    # Check if stripping annotation leaves a meaningful title
    stripped = ANNO_PAREN_RE.sub('', s).strip(' -—:')
    if stripped and stripped.lower() not in GENERIC_TITLES and len(stripped) >= 2:
        return stripped
    # If it's 'OST Movie Name' or 'Main Title (OST Movie Name)', strip just 'OST' word
    s2 = re.sub(r'[()]', ' ', s)
    s2 = re.sub(r'\b(?:OST|ост)\b', '', s2, flags=re.IGNORECASE)
    s2 = re.sub(r'\s+', ' ', s2).strip()
    return s2 or s

def primary_artist(artist):
    # Split on feat / ft / & / , / и
    parts = re.split(r'\s+(?:feat\.?|ft\.?|featuring|&|and|и|x|×)\s+|,\s*', artist, maxsplit=1, flags=re.IGNORECASE)
    return parts[0].strip() if parts else artist.strip()

def load_tokens():
    with open(TOKENS_FILE, encoding='utf-8') as f:
        d = json.load(f)
    return d['authorization'], d['client_token']

def refresh_tokens_via_cdp():
    import websockets
    tabs = requests.get('http://127.0.0.1:9229/json/list', timeout=5).json()
    page = next(t for t in tabs if t.get('type') == 'page' and 'spotify.com' in t.get('url', ''))
    ws_url = page['webSocketDebuggerUrl']

    async def _get():
        async with websockets.connect(ws_url, max_size=20*1024*1024) as ws:
            req_id = 0
            async def send(method, params=None):
                nonlocal req_id
                req_id += 1
                await ws.send(json.dumps({'id': req_id, 'method': method, 'params': params or {}}))
                return req_id
            await send('Network.enable')
            await send('Page.reload', {'ignoreCache': False})
            auth = None
            ctok = None
            t0 = time.time()
            while time.time() - t0 < 20:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue
                msg = json.loads(raw)
                if msg.get('method') == 'Network.requestWillBeSent':
                    req = msg['params']['request']
                    hdrs = {k.lower(): v for k, v in req.get('headers', {}).items()}
                    if hdrs.get('authorization', '').startswith('Bearer ') and hdrs.get('client-token'):
                        auth = hdrs['authorization']
                        ctok = hdrs['client-token']
                        break
            return auth, ctok

    auth, ctok = asyncio.run(_get())
    if auth and ctok:
        with open(TOKENS_FILE, 'w', encoding='utf-8') as f:
            json.dump({'authorization': auth, 'client_token': ctok, 'saved_at': time.time()}, f)
        print('[TOKEN] Refreshed via CDP OK', flush=True)
        return auth, ctok
    raise RuntimeError('Failed to refresh Spotify tokens via CDP')

class SpotifyClient:
    def __init__(self):
        self.auth, self.ctok = load_tokens()
        self.lock = threading.Lock()
        self.refresh_lock = threading.Lock()
        self.last_refresh = 0.0
        self.session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
        self.session.mount('https://', adapter)

    def headers(self):
        with self.lock:
            return {
                'authorization': self.auth,
                'client-token': self.ctok,
                'content-type': 'application/json;charset=UTF-8',
                'accept': 'application/json',
                'app-platform': 'WebPlayer',
                'spotify-app-version': APP_VER,
                'origin': 'https://open.spotify.com',
                'referer': 'https://open.spotify.com/',
                'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            }

    def maybe_refresh(self, failed_auth):
        with self.refresh_lock:
            with self.lock:
                if self.auth != failed_auth:
                    return
            if time.time() - self.last_refresh < 15:
                return
            auth, ctok = refresh_tokens_via_cdp()
            with self.lock:
                self.auth = auth
                self.ctok = ctok
                self.last_refresh = time.time()

    def query(self, operation, sha_hash, variables):
        payload = {
            'variables': variables,
            'operationName': operation,
            'extensions': {'persistedQuery': {'version': 1, 'sha256Hash': sha_hash}},
        }
        for attempt in range(5):
            hdrs = self.headers()
            try:
                r = self.session.post(PATHFINDER_URL, headers=hdrs, json=payload, timeout=20)
            except requests.RequestException:
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 401:
                self.maybe_refresh(hdrs['authorization'])
                continue
            if r.status_code == 429:
                ra = r.headers.get('Retry-After')
                wait = float(ra) if ra and ra.isdigit() else (2.0 * (2 ** attempt))
                time.sleep(min(wait, 30.0))
                continue
            if r.status_code >= 500:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f'Spotify {operation} HTTP {r.status_code}: {r.text[:250]}')
        raise RuntimeError(f'Spotify {operation} failed after retries')

    def search_tracks(self, term, limit=8):
        data = self.query('searchTracks', SEARCH_HASH, {
            'searchTerm': term,
            'offset': 0,
            'limit': limit,
            'numberOfTopResults': limit,
            'includeAudiobooks': False,
            'includeArtistHasConcertsField': False,
            'includePreReleases': False,
        })
        items = data.get('data', {}).get('searchV2', {}).get('tracksV2', {}).get('items', [])
        out = []
        for it in items:
            d = (it.get('item') or {}).get('data') or {}
            uri = d.get('uri')
            if not uri or not uri.startswith('spotify:track:'):
                continue
            out.append({
                'uri': uri,
                'name': d.get('name') or '',
                'artists': [a.get('profile', {}).get('name', '') for a in (d.get('artists') or {}).get('items', [])],
                'album': (d.get('albumOfTrack') or {}).get('name', ''),
                'playable': bool((d.get('playability') or {}).get('playable', False)),
            })
        return out

    def add_to_playlist(self, playlist_uri, track_uris):
        return self.query('addToPlaylist', ADD_HASH, {
            'playlistUri': playlist_uri,
            'playlistItemUris': track_uris,
            'newPosition': {'moveType': 'BOTTOM_OF_PLAYLIST', 'fromUid': None},
            'interactionId': None,
        })

def score_candidate(artist_q, song_q, raw_song, cand, rank):
    a_q = norm_lat(artist_q)
    a_q_prim = norm_lat(primary_artist(artist_q))
    s_q = norm_lat(song_q)
    raw_l = raw_song.lower()

    c_name = cand['name']
    c_artists = cand['artists']
    c_album = cand['album']
    c_name_n = norm_lat(c_name)
    # Also strip trailing ' - Remastered ...' / ' (Remaster ...)' for title comparison
    c_name_clean = re.sub(r'\s*[-–(].*?(?:remaster|mono|stereo|single version|album version|radio edit|bonus|deluxe|anniversary).*$', '', c_name, flags=re.IGNORECASE).strip()
    c_name_clean_n = norm_lat(c_name_clean) or c_name_n

    s_sim = max(sim_str(s_q, c_name_n), sim_str(s_q, c_name_clean_n))

    a_sims = []
    for ca in c_artists:
        ca_n = norm_lat(ca)
        a_sims.append(sim_str(a_q, ca_n))
        a_sims.append(sim_str(a_q_prim, ca_n))
    joined_a = norm_lat(' '.join(c_artists))
    a_sims.append(sim_str(a_q, joined_a))
    a_sim = max(a_sims) if a_sims else 0.0

    # Check bad cover/karaoke/tribute markers
    hay = f'{c_name} {c_album} {joined_a}'.lower()
    penalty = 0.0
    for bw in BAD_VERSION_WORDS:
        if bw in hay and bw not in raw_l:
            penalty += 0.55
            break
    for sw in SOFT_PENALTY_WORDS:
        if re.search(r'\b' + re.escape(sw) + r'\b', c_name.lower()) and sw not in raw_l:
            penalty += 0.14
            break

    playable_bonus = 0.08 if cand['playable'] else -0.25
    rank_bonus = max(0.0, 0.05 - 0.01 * rank)

    score = 0.58 * s_sim + 0.42 * a_sim + playable_bonus + rank_bonus - penalty
    return score, a_sim, s_sim

def find_best_track(client, artist, song):
    clean_s = clean_song_for_search(song)
    prim_a = primary_artist(artist)

    queries = []
    # If artist is generic OST / Various / Реклама, search song directly
    if artist.lower() in ('ost', 'various artists', 'разные исполнители', 'реклама'):
        queries.append(clean_s)
    else:
        queries.append(f'{artist} {clean_s}')
        if prim_a.lower() != artist.lower():
            queries.append(f'{prim_a} {clean_s}')
        # If song has parenthetical subtitle or slash, also try base title
        base_s = re.split(r'\s*[/|]\s*|\s+\(', clean_s, maxsplit=1)[0].strip()
        if base_s and base_s.lower() != clean_s.lower() and len(base_s) >= 3:
            queries.append(f'{prim_a} {base_s}')

    best = None
    best_meta = (-999.0, 0.0, 0.0)

    for qi, q in enumerate(queries):
        cands = client.search_tracks(q, limit=8)
        for rank, c in enumerate(cands):
            sc, a_sim, s_sim = score_candidate(artist, clean_s, song, c, rank)
            if sc > best_meta[0]:
                best = c
                best_meta = (sc, a_sim, s_sim)
        # Early exit on confident playable match
        if best and best['playable'] and best_meta[0] >= 0.78 and best_meta[2] >= 0.65:
            break
        if qi == 0 and best and best_meta[0] >= 0.85:
            break

    sc, a_sim, s_sim = best_meta
    # Acceptance criteria to prevent false positives
    ok = False
    if best:
        if s_sim >= 0.60 and a_sim >= 0.40 and sc >= 0.50:
            ok = True
        elif s_sim >= 0.82 and a_sim >= 0.20 and sc >= 0.52:
            # Handles heavily aliased/transliterated artist names when title is near-exact
            ok = True
        elif artist.lower() in ('ost', 'various artists', 'разные исполнители') and s_sim >= 0.65 and sc >= 0.45:
            ok = True

    if ok:
        return {
            'found': True,
            'uri': best['uri'],
            'spotify_name': best['name'],
            'spotify_artists': ', '.join(best['artists']),
            'spotify_album': best['album'],
            'playable': best['playable'],
            'score': round(sc, 3),
            'a_sim': round(a_sim, 3),
            's_sim': round(s_sim, 3),
        }
    return {
        'found': False,
        'best_rejected': (f"{', '.join(best['artists'])} - {best['name']}" if best else None),
        'score': round(sc, 3) if best else 0.0,
        'a_sim': round(a_sim, 3) if best else 0.0,
        's_sim': round(s_sim, 3) if best else 0.0,
    }

def load_unique_tracks():
    cnt = Counter()
    with open(INPUT_CSV, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            a = (r.get('artist') or '').strip()
            s = (r.get('song') or '').strip()
            if not a or not s or s.startswith('(') or s.lower() in ('неизвестно', 'unknown', '-', '—'):
                continue
            cnt[(a, s)] += 1
    # Sort by frequency desc, then artist, song
    items = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0][0].lower(), kv[0][1].lower()))
    return items

def main():
    dry_limit = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0
    no_add = ('--no-add' in sys.argv) or (dry_limit > 0)

    items = load_unique_tracks()
    print(f'Loaded {len(items)} unique named (artist, song) pairs', flush=True)

    cache = {}
    if os.path.exists(SEARCH_CACHE_FILE):
        with open(SEARCH_CACHE_FILE, encoding='utf-8') as f:
            cache = json.load(f)

    client = SpotifyClient()

    to_search = []
    for (a, s), count in items:
        key = f'{a}|||{s}'
        if key not in cache:
            to_search.append((key, a, s, count))

    if dry_limit > 0:
        to_search = to_search[:dry_limit]

    print(f'Cached: {len(cache)} | To search now: {len(to_search)}', flush=True)

    t0 = time.time()
    done = 0
    stats = Counter()
    lock = threading.Lock()

    def worker(task):
        key, a, s, count = task
        try:
            res = find_best_track(client, a, s)
        except Exception as e:
            res = {'found': False, 'error': str(e)}
        return key, a, s, res

    if to_search:
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(worker, t) for t in to_search]
            for fut in as_completed(futs):
                key, a, s, res = fut.result()
                with lock:
                    cache[key] = res
                    done += 1
                    stats['found' if res.get('found') else 'not_found'] += 1
                    if dry_limit > 0:
                        if res.get('found'):
                            print(f"  OK [{res['score']}] {a} — {s}  ==>  {res['spotify_artists']} — {res['spotify_name']} ({res['uri']})", flush=True)
                        else:
                            print(f"  MISS [{res.get('score')}] {a} — {s}  (rejected: {res.get('best_rejected')})", flush=True)
                    elif done % 50 == 0 or done == len(to_search):
                        dt = time.time() - t0
                        rate = done / dt if dt > 0 else 0
                        eta = (len(to_search) - done) / rate / 60 if rate > 0 else 0
                        with open(SEARCH_CACHE_FILE, 'w', encoding='utf-8') as f:
                            json.dump(cache, f, ensure_ascii=False)
                        print(f'Search {done}/{len(to_search)} [{dt:.0f}s, {rate:.2f}/s, ETA {eta:.1f}m] {dict(stats)}', flush=True)
        if dry_limit > 0:
            with open(SEARCH_CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(cache, f, ensure_ascii=False)

    if no_add:
        print('Dry-run / --no-add complete.', flush=True)
        return

    # Build ordered deduplicated URI list + export CSVs
    matched_rows = []
    not_found_rows = []
    ordered_uris = []
    seen_uris = set()

    for (a, s), count in items:
        key = f'{a}|||{s}'
        res = cache.get(key) or {'found': False}
        if res.get('found'):
            uri = res['uri']
            track_id = uri.split(':')[-1]
            dup = uri in seen_uris
            if not dup:
                seen_uris.add(uri)
                ordered_uris.append(uri)
            matched_rows.append({
                'appearances': count,
                'artist': a,
                'song': s,
                'spotify_artists': res.get('spotify_artists', ''),
                'spotify_name': res.get('spotify_name', ''),
                'spotify_album': res.get('spotify_album', ''),
                'playable': res.get('playable', True),
                'score': res.get('score', ''),
                'duplicate_uri': dup,
                'spotify_uri': uri,
                'spotify_url': f'https://open.spotify.com/track/{track_id}',
            })
        else:
            not_found_rows.append({
                'appearances': count,
                'artist': a,
                'song': s,
                'best_rejected': res.get('best_rejected') or '',
                'score': res.get('score', ''),
                'error': res.get('error', ''),
            })

    with open(MATCHED_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['appearances', 'artist', 'song', 'spotify_artists', 'spotify_name', 'spotify_album', 'playable', 'score', 'duplicate_uri', 'spotify_uri', 'spotify_url'])
        w.writeheader()
        w.writerows(matched_rows)

    with open(NOT_FOUND_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['appearances', 'artist', 'song', 'best_rejected', 'score', 'error'])
        w.writeheader()
        w.writerows(not_found_rows)

    print(f'Matched pairs: {len(matched_rows)}/{len(items)} ({100*len(matched_rows)/len(items):.1f}%) | Unique Spotify URIs: {len(ordered_uris)} | Not found: {len(not_found_rows)}', flush=True)

    # Load or init playlist state
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding='utf-8') as f:
            state = json.load(f)
    else:
        state = {'playlist_uri': PLAYLIST_URI, 'playlist_url': PLAYLIST_URL, 'added_uris': list(PRE_ADDED_URIS)}

    added_set = set(state['added_uris'])
    to_add = [u for u in ordered_uris if u not in added_set]
    print(f'Playlist {PLAYLIST_URI}: already added={len(added_set)}, remaining to add={len(to_add)}', flush=True)

    batch_size = 50
    for i in range(0, len(to_add), batch_size):
        chunk = to_add[i:i+batch_size]
        client.add_to_playlist(PLAYLIST_URI, chunk)
        state['added_uris'].extend(chunk)
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False)
        print(f'Added batch {i+len(chunk)}/{len(to_add)} (total in playlist: {len(state["added_uris"])})', flush=True)
        time.sleep(0.4)

    print(f'ALL DONE! Playlist URL: {PLAYLIST_URL} | Total tracks: {len(state["added_uris"])}', flush=True)

if __name__ == '__main__':
    main()
