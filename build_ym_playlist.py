import os, sys, json, csv, re, time, unicodedata, threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
import requests

BASE_DIR = 'C:/Users/igor/ovoschevoz_music'
INPUT_CSV = f'{BASE_DIR}/tracks_enriched.csv'
COOKIES_FILE = f'{BASE_DIR}/ym_cookies.json'
SEARCH_CACHE_FILE = f'{BASE_DIR}/ym_search_cache.json'
STATE_FILE = f'{BASE_DIR}/ym_playlist_state.json'
MATCHED_CSV = f'{BASE_DIR}/ym_matched.csv'
NOT_FOUND_CSV = f'{BASE_DIR}/ym_not_found.csv'

UID = 63445088
LOGIN = 'beonefree'
PLAYLIST_KIND = 1013
PLAYLIST_UUID = '75320ca9-766a-245c-8368-1ab243fcf925'
PLAYLIST_URL = f'https://music.yandex.ru/users/{LOGIN}/playlists/{PLAYLIST_KIND}'
PRE_ADDED_IDS = ['10776533', '1695498']  # Eagles - Hotel California, ДДТ - Что такое осень

API_BASE = 'https://api.music.yandex.ru'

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
    'instrumental version', 'backing track', 'minus', 'минус', 'караоке', 'трибьют',
    'кавер', 'колыбельная', 'the popstar band', 'hit crew', 'countdown singers',
    'starlite singers', 'party tyme', 'ameritz', 'prosource', 'done again',
    'soundalike', 'cover band', 'mega hits',
]
SOFT_PENALTY_WORDS = ['live', 'remix', 'rmx', 'acoustic', 'demo', 'club mix', 'extended', 'radio edit', 'cover', 'instrumental', 'ремикс', 'акустика']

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
    'винтаж': 'vintazh',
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
    'на-на': 'na na', 'на на': 'na na',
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
    'крематорий': 'krematoriy',
    'несчастный случай': 'neschastniy sluchay',
    'мельница': 'melnitsa',
    'слот': 'slot',
    'lumen': 'lumen', 'люмен': 'lumen',
    'тараканы!': 'tarakany',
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
    'глюкоза': 'glyukoza', 'глюк’оzа': 'glyukoza',
    'а-студио': 'a studio', 'a-studio': 'a studio',
    'моральный кодекс': 'moralniy kodeks',
    'танцы минус': 'tantsy minus',
    'ночные снайперы': 'nochnye snaypery',
    'чичерина': 'chicherina',
    'маша и медведи': 'masha i medvedi',
    'уматурман': 'uma2rman', 'uma2rman': 'uma2rman',
    'a-dessa': 'stas kostyushkin',
    'каста': 'kasta',
    'многоточие': 'mnogotochie',
    'децл': 'detsl',
    'гуф': 'guf',
    'ак-47': 'ak 47',
    'монеточка': 'monetochka',
    'клава кока': 'klava koka',
    'зиверт': 'zivert',
    'артик и асти': 'artik asti', 'artik & asti': 'artik asti',
    'хаммали & наваи': 'hammali navai',
    'мияги': 'miyagi',
}

def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))

def translit_ru(s):
    return ''.join(TRANSLIT_MAP.get(ch, ch) for ch in s.lower())

def norm_lat(s):
    if not s:
        return ''
    s0 = s.strip().lower()
    if s0 in ARTIST_ALIASES:
        s0 = ARTIST_ALIASES[s0]
    s0 = strip_accents(s0)
    s0 = translit_ru(s0)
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
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        # Guard against short single-word accidental substring matches
        shorter, longer = min(len(a), len(b)), max(len(a), len(b))
        if shorter / longer >= 0.45:
            return 0.84 + 0.16 * (shorter / longer)
    ov_ab = token_overlap(a, b)
    ov_ba = token_overlap(b, a)
    seq = SequenceMatcher(None, a, b).ratio()
    return max(seq, 0.7 * ov_ab + 0.3 * ov_ba)

def clean_song_for_search(song):
    s = song.strip()
    stripped = ANNO_PAREN_RE.sub('', s).strip(' -—:')
    if stripped and stripped.lower() not in GENERIC_TITLES and len(stripped) >= 2:
        return stripped
    s2 = re.sub(r'[()]', ' ', s)
    s2 = re.sub(r'\b(?:OST|ост)\b', '', s2, flags=re.IGNORECASE)
    s2 = re.sub(r'\s+', ' ', s2).strip()
    return s2 or s

def primary_artist(artist):
    parts = re.split(r'\s+(?:feat\.?|ft\.?|featuring|&|and|и|x|×)\s+|,\s*', artist, maxsplit=1, flags=re.IGNORECASE)
    return parts[0].strip() if parts else artist.strip()

class YMClient:
    def __init__(self):
        with open(COOKIES_FILE, encoding='utf-8') as f:
            data = json.load(f)
        self.uid = data.get('uid', UID)
        self.session = requests.Session()
        adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
        self.session.mount('https://', adapter)
        for c in data['cookies']:
            self.session.cookies.set(c['name'], c['value'], domain=c['domain'], path=c['path'])
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Origin': 'https://music.yandex.ru',
            'Referer': 'https://music.yandex.ru/',
            'Accept': 'application/json',
            'X-Yandex-Music-Client': 'YandexMusicWebNext/1.0.0',
            'X-Yandex-Music-Without-Invocation-Info': 'true',
            'X-Requested-With': 'XMLHttpRequest',
        })

    def search_tracks(self, text, page=0):
        for attempt in range(5):
            try:
                r = self.session.get(f'{API_BASE}/search', params={'type': 'track', 'text': text, 'page': page}, timeout=20)
            except requests.RequestException:
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code == 200:
                j = r.json()
                raw_tracks = (j.get('tracks') or j.get('result', {}).get('tracks') or {}).get('results', [])
                out = []
                for t in raw_tracks[:10]:
                    tid = str(t.get('id') or '')
                    if not tid:
                        continue
                    albs = t.get('albums') or []
                    alb_id = str(albs[0].get('id')) if albs and albs[0].get('id') is not None else ''
                    alb_title = (albs[0].get('title') or '') if albs else ''
                    arts = [a.get('name') or '' for a in (t.get('artists') or [])]
                    out.append({
                        'id': tid,
                        'album_id': alb_id,
                        'title': t.get('title') or '',
                        'version': t.get('version') or '',
                        'artists': arts,
                        'album': alb_title,
                        'available': bool(t.get('available', False)),
                    })
                return out
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(min(2.0 * (2 ** attempt), 30.0))
                continue
            raise RuntimeError(f'YM search HTTP {r.status_code}: {r.text[:250]}')
        raise RuntimeError('YM search failed after retries')

    def get_playlist(self, kind=PLAYLIST_KIND):
        r = self.session.get(f'{API_BASE}/users/{self.uid}/playlists/{kind}', timeout=20)
        r.raise_for_status()
        return r.json()

    def add_tracks(self, kind, tracks, at_index, revision):
        diff = [{'op': 'insert', 'at': at_index, 'tracks': tracks}]
        for attempt in range(4):
            r = self.session.post(
                f'{API_BASE}/users/{self.uid}/playlists/{kind}/change',
                data={'diff': json.dumps(diff), 'revision': str(revision)},
                timeout=30,
            )
            if r.status_code == 200:
                return r.json()
            if r.status_code == 412:
                # Revision mismatch — fetch latest revision and retry
                pl = self.get_playlist(kind)
                revision = pl.get('revision', revision)
                at_index = pl.get('trackCount', at_index)
                diff[0]['at'] = at_index
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2.0 * (attempt + 1))
                continue
            raise RuntimeError(f'YM add_tracks HTTP {r.status_code}: {r.text[:300]}')
        raise RuntimeError('YM add_tracks failed after retries')

def sim_artist(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a in b or b in a) and min(len(a), len(b)) >= 4:
        shorter, longer = min(len(a), len(b)), max(len(a), len(b))
        if shorter / longer >= 0.45:
            return 0.85 + 0.15 * (shorter / longer)
    ov_ab = token_overlap(a, b)
    ov_ba = token_overlap(b, a)
    ov = 0.7 * ov_ab + 0.3 * ov_ba
    seq = SequenceMatcher(None, a, b).ratio()
    # Only trust pure char sequence ratio when high enough (transliteration/typos), not random 0.38 overlap
    if ov >= 0.35:
        return max(ov, seq)
    return seq if seq >= 0.62 else ov

def score_candidate(artist_q, song_q, raw_song, cand, rank):
    a_q = norm_lat(artist_q)
    a_q_prim = norm_lat(primary_artist(artist_q))
    s_q = norm_lat(song_q)
    raw_l = raw_song.lower()

    c_title = cand['title']
    c_ver = cand['version']
    c_full_title = f'{c_title} ({c_ver})' if c_ver else c_title
    c_artists = cand['artists']
    c_album = cand['album']

    c_title_n = norm_lat(c_title)
    c_full_n = norm_lat(c_full_title)
    c_clean = re.sub(r'\s*[-–(].*?(?:remaster|mono|stereo|single version|album version|radio edit|bonus|deluxe|anniversary).*$', '', c_title, flags=re.IGNORECASE).strip()
    c_clean_n = norm_lat(c_clean) or c_title_n

    s_sim = max(sim_str(s_q, c_title_n), sim_str(s_q, c_clean_n), sim_str(s_q, c_full_n))

    a_sims = []
    for ca in c_artists:
        ca_n = norm_lat(ca)
        a_sims.append(sim_artist(a_q, ca_n))
        a_sims.append(sim_artist(a_q_prim, ca_n))
    joined_a = norm_lat(' '.join(c_artists))
    a_sims.append(sim_artist(a_q, joined_a))
    a_sim = max(a_sims) if a_sims else 0.0

    hay = f'{c_title} {c_ver} {c_album} {joined_a}'.lower()
    penalty = 0.0
    for bw in BAD_VERSION_WORDS:
        if bw in hay and bw not in raw_l:
            penalty += 0.55
            break
    ver_title_l = f'{c_title} {c_ver}'.lower()
    for sw in SOFT_PENALTY_WORDS:
        if re.search(r'\b' + re.escape(sw) + r'\b', ver_title_l) and sw not in raw_l:
            penalty += 0.14
            break

    avail_bonus = 0.10 if cand['available'] else -0.60
    rank_bonus = max(0.0, 0.05 - 0.008 * rank)

    score = 0.56 * s_sim + 0.44 * a_sim + avail_bonus + rank_bonus - penalty
    return score, a_sim, s_sim

def find_best_track(client, artist, song):
    clean_s = clean_song_for_search(song)
    prim_a = primary_artist(artist)

    queries = []
    is_generic_artist = artist.lower() in ('ost', 'various artists', 'разные исполнители', 'реклама') or '(ost)' in artist.lower()
    if is_generic_artist:
        queries.append(clean_s)
        if '(ost)' in artist.lower():
            queries.append(f'{artist} {clean_s}')
    else:
        queries.append(f'{artist} {clean_s}')
        if prim_a.lower() != artist.lower():
            queries.append(f'{prim_a} {clean_s}')
        base_s = re.split(r'\s*[/|]\s*|\s+\(', clean_s, maxsplit=1)[0].strip()
        if base_s and base_s.lower() != clean_s.lower() and len(base_s) >= 3:
            queries.append(f'{prim_a} {base_s}')

    best_avail = None
    best_avail_meta = (-999.0, 0.0, 0.0)
    best_unavail = None
    best_unavail_meta = (-999.0, 0.0, 0.0)

    for qi, q in enumerate(queries):
        cands = client.search_tracks(q)
        for rank, c in enumerate(cands):
            sc, a_sim, s_sim = score_candidate(artist, clean_s, song, c, rank)
            if c['available']:
                if sc > best_avail_meta[0]:
                    best_avail = c
                    best_avail_meta = (sc, a_sim, s_sim)
            else:
                # Score without availability penalty to detect legitimately unavailable tracks
                sc_no_avail = sc + 0.70
                if sc_no_avail > best_unavail_meta[0]:
                    best_unavail = c
                    best_unavail_meta = (sc_no_avail, a_sim, s_sim)
        if best_avail and best_avail_meta[0] >= 0.80 and best_avail_meta[1] >= 0.50 and best_avail_meta[2] >= 0.65:
            break

    def passes(cand, meta):
        if not cand:
            return False
        sc, a_sim, s_sim = meta
        if s_sim >= 0.60 and a_sim >= 0.38 and sc >= 0.52:
            return True
        if is_generic_artist and s_sim >= 0.72 and len(norm_lat(clean_s).split()) >= 2 and sc >= 0.45:
            return True
        return False

    if passes(best_avail, best_avail_meta):
        sc, a_sim, s_sim = best_avail_meta
        full_title = f"{best_avail['title']} ({best_avail['version']})" if best_avail['version'] else best_avail['title']
        return {
            'found': True,
            'id': best_avail['id'],
            'album_id': best_avail['album_id'],
            'ym_title': full_title,
            'ym_artists': ', '.join(best_avail['artists']),
            'ym_album': best_avail['album'],
            'available': True,
            'score': round(sc, 3),
            'a_sim': round(a_sim, 3),
            's_sim': round(s_sim, 3),
        }

    if passes(best_unavail, best_unavail_meta):
        sc, a_sim, s_sim = best_unavail_meta
        return {
            'found': False,
            'reason': 'unavailable_on_ym',
            'best_rejected': f"{', '.join(best_unavail['artists'])} - {best_unavail['title']}",
            'score': round(sc, 3),
            'a_sim': round(a_sim, 3),
            's_sim': round(s_sim, 3),
        }

    sc, a_sim, s_sim = best_avail_meta
    return {
        'found': False,
        'reason': 'not_found',
        'best_rejected': (f"{', '.join(best_avail['artists'])} - {best_avail['title']}" if best_avail else None),
        'score': round(sc, 3) if best_avail else 0.0,
        'a_sim': round(a_sim, 3) if best_avail else 0.0,
        's_sim': round(s_sim, 3) if best_avail else 0.0,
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
    return sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0][0].lower(), kv[0][1].lower()))

def main():
    dry_limit = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0
    no_add = ('--no-add' in sys.argv) or (dry_limit > 0)

    items = load_unique_tracks()
    print(f'Loaded {len(items)} unique named (artist, song) pairs', flush=True)

    cache = {}
    if os.path.exists(SEARCH_CACHE_FILE):
        with open(SEARCH_CACHE_FILE, encoding='utf-8') as f:
            cache = json.load(f)

    client = YMClient()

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
            res = {'found': False, 'reason': 'error', 'error': str(e)}
        return key, a, s, res

    if to_search:
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(worker, t) for t in to_search]
            for fut in as_completed(futs):
                key, a, s, res = fut.result()
                with lock:
                    cache[key] = res
                    done += 1
                    bucket = 'found' if res.get('found') else res.get('reason', 'not_found')
                    stats[bucket] += 1
                    if dry_limit > 0:
                        if res.get('found'):
                            print(f"  OK [{res['score']}] {a} — {s}  ==>  {res['ym_artists']} — {res['ym_title']} (id={res['id']})", flush=True)
                        else:
                            print(f"  MISS [{res.get('reason')}] {a} — {s}  (rejected: {res.get('best_rejected')})", flush=True)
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

    matched_rows = []
    not_found_rows = []
    ordered_tracks = []
    seen_ids = set()

    for (a, s), count in items:
        key = f'{a}|||{s}'
        res = cache.get(key) or {'found': False, 'reason': 'not_found'}
        if res.get('found'):
            tid = str(res['id'])
            aid = str(res.get('album_id') or '')
            dup = tid in seen_ids
            if not dup:
                seen_ids.add(tid)
                tr = {'id': tid}
                if aid:
                    tr['albumId'] = aid
                ordered_tracks.append(tr)
            url = f'https://music.yandex.ru/album/{aid}/track/{tid}' if aid else f'https://music.yandex.ru/track/{tid}'
            matched_rows.append({
                'appearances': count,
                'artist': a,
                'song': s,
                'ym_artists': res.get('ym_artists', ''),
                'ym_title': res.get('ym_title', ''),
                'ym_album': res.get('ym_album', ''),
                'score': res.get('score', ''),
                'a_sim': res.get('a_sim', ''),
                's_sim': res.get('s_sim', ''),
                'duplicate_id': dup,
                'track_id': tid,
                'album_id': aid,
                'ym_url': url,
            })
        else:
            not_found_rows.append({
                'appearances': count,
                'artist': a,
                'song': s,
                'reason': res.get('reason', 'not_found'),
                'best_rejected': res.get('best_rejected') or '',
                'score': res.get('score', ''),
                'error': res.get('error', ''),
            })

    with open(MATCHED_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['appearances', 'artist', 'song', 'ym_artists', 'ym_title', 'ym_album', 'score', 'a_sim', 's_sim', 'duplicate_id', 'track_id', 'album_id', 'ym_url'])
        w.writeheader()
        w.writerows(matched_rows)

    with open(NOT_FOUND_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['appearances', 'artist', 'song', 'reason', 'best_rejected', 'score', 'error'])
        w.writeheader()
        w.writerows(not_found_rows)

    unavail_cnt = sum(1 for r in not_found_rows if r['reason'] == 'unavailable_on_ym')
    print(f'Matched pairs: {len(matched_rows)}/{len(items)} ({100*len(matched_rows)/len(items):.1f}%) | Unique YM tracks: {len(ordered_tracks)} | Not found: {len(not_found_rows)} (unavailable: {unavail_cnt})', flush=True)

    # Sync live playlist state
    pl = client.get_playlist(PLAYLIST_KIND)
    rev = pl.get('revision', 2)
    track_count = pl.get('trackCount', len(PRE_ADDED_IDS))

    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding='utf-8') as f:
            state = json.load(f)
    else:
        state = {'kind': PLAYLIST_KIND, 'url': PLAYLIST_URL, 'added_ids': list(PRE_ADDED_IDS)}

    added_set = set(state['added_ids'])
    to_add = [t for t in ordered_tracks if t['id'] not in added_set]
    print(f'Playlist kind={PLAYLIST_KIND}: rev={rev}, trackCount={track_count}, already={len(added_set)}, to_add={len(to_add)}', flush=True)

    batch_size = 50
    for i in range(0, len(to_add), batch_size):
        chunk = to_add[i:i+batch_size]
        res_pl = client.add_tracks(PLAYLIST_KIND, chunk, track_count, rev)
        rev = res_pl.get('revision', rev + 1)
        track_count = res_pl.get('trackCount', track_count + len(chunk))
        state['added_ids'].extend([t['id'] for t in chunk])
        state['revision'] = rev
        state['track_count'] = track_count
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False)
        print(f'Added batch {i+len(chunk)}/{len(to_add)} (rev={rev}, trackCount={track_count})', flush=True)
        time.sleep(0.35)

    print(f'ALL DONE! Playlist URL: {PLAYLIST_URL} | Total tracks: {track_count}', flush=True)

if __name__ == '__main__':
    main()
