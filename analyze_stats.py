import os, glob, json, csv, re
from collections import Counter, defaultdict

base = 'C:/Users/igor/ovoschevoz_music'
with open(f'{base}/manifest.json', encoding='utf-8') as f:
    mf = json.load(f)
with open(f'{base}/channel_videos.json', encoding='utf-8') as f:
    ch = json.load(f)
with open(f'{base}/tracks.csv', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))

print('=== CHANNEL_VIDEOS META ===')
ch_list = ch['videos'] if isinstance(ch, dict) and 'videos' in ch else ch
print('len:', len(ch_list), 'sample keys:', list(ch_list[0].keys()))
print('sample 0:', ch_list[0])
print('sample -1:', ch_list[-1])

# Parse views/duration if present
def parse_dur(s):
    if not s: return 0
    parts = [int(p) for p in re.findall(r'\d+', str(s))]
    if len(parts) == 2: return parts[0]*60 + parts[1]
    if len(parts) == 3: return parts[0]*3600 + parts[1]*60 + parts[2]
    return 0

def parse_views(s):
    if not s: return 0
    s = str(s).lower().replace('\xa0', ' ').replace(',', '.').strip()
    m = re.search(r'([\d.]+)\s*(млн|тыс|k|m)?', s)
    if not m: return 0
    val = float(m.group(1))
    unit = m.group(2) or ''
    if 'млн' in unit or unit == 'm': return int(val * 1_000_000)
    if 'тыс' in unit or unit == 'k': return int(val * 1_000)
    # Handle spaces in raw integers like '12 345'
    digits = re.sub(r'[^\d]', '', s)
    return int(digits) if digits else int(val)

ch_by_id = {v['id']: v for v in ch_list}

# 1. RU/CIS vs Foreign
RU_LATIN = {
    't.a.t.u.', 'serebro', 'little big', 'hi-fi', 'face', 'pharaoh', 'jony',
    'feduk', 'miyagi', 'miyagi & andy panda', 'instasamka', 'monetochka',
    "5'nizza", 'kasta', 'cream soda', 'ic3peak', 'quest pistols',
    'quest pistols show', 'burito', 'zivert', 'loboda', 'maruv', 'kazka',
    'verka serduchka', 'basta', 'noize mc', 'oxxxymiron', "l'one", 'timati',
    'mot', 'jah khalib', 'hammali & navai', 'artik & asti', 'rassa',
    'filatov & karas', 'dj smash', 'smash!!', 'swanky tunes', 'matrang',
    'rakhim', 'gafur', 'eldzhey', 'slava marlow', 'dora', 'sirotkin',
    'shortparis', 'molchat doma', 'ploho', 't-fest', 'kizaru', 'big baby tape',
    'og buda', 'mayot', 'obladaet', 'markul', 'loqiemean', 'pyrokinesis',
    'gspd', 'dead blonde', 'niletto', 'dabro', 'gayazov$ brother$',
    'rauf & faik', 'macan', 'xolidayboy', 'shaman', 'mia boyka',
    'a-studio', 'uma2rman', 'pizza', 'morgenshtern', 'lumen', 'louna',
    'the hatters', 'wildways', 'nervy', 'motorama', 'tesla boy', 'pompeya',
    'dima bilan', 'sergey lazarev', 'polina gagarina', 'alsou', 'nyusha',
    'egor krid', 'klava koka', 'mari kraimbrery', 'anna asti', 'manizha',
    't-killah', 'dj feel', 'harddjs', 'vitas', 'iowa', 'mband', 'quest pistols',
    'grivina', 'kambulat', "ramil'", 'ando', 'elley duhe', 'imany', 'matvey',
    'kняzz', 'knyazz', 'animal jazz', 'amatori', 'stigmata', 'jane air',
    'moscow', 'misha marvin', 'vanek', 'tri dnya dozhdya', 'serebro',
}
RU_LATIN_SUBSTR = (
    'little big', 't.a.t.u', 'serebro', 'noize mc', 'zivert', 'loboda',
    'maruv', 'artik & asti', 'hammali', 'quest pistols', 'the hatters',
    'feduk', 'pharaoh', 'miyagi', 'gayazov', 'niletto', 'dabro', 'lumen',
    'louna', 'smash!!', 'hi-fi', "5'nizza", 'iowa', 'mband', 'filatov & karas',
    'dj smash', 'dima bilan', 'sergey lazarev', 'kazka', 'verka serduchka',
    'instasamka', 'monetochka', 'oxxxymiron', 'jah khalib', 'rauf & faik',
    'mia boyka', 'gspd', 'dead blonde', 'cream soda', 'ic3peak', 'molchat doma'
)

def classify_origin(a):
    if not a: return 'unknown'
    al = a.lower().strip()
    if re.search(r'[а-яА-ЯёЁ]', a):
        return 'ru_cis'
    if al in RU_LATIN or any(x in al for x in RU_LATIN_SUBSTR):
        return 'ru_cis'
    if re.search(r'[a-zA-Z]', a):
        return 'foreign'
    return 'other'

orig_all = Counter(classify_origin(r['artist']) for r in rows)
print('\n=== ORIGIN SPLIT ===')
print('All:', orig_all)
for label, lo, hi in [('Early (#301-476)', 301, 476), ('Mid (#151-300)', 151, 300), ('Fresh (#1-150)', 1, 150)]:
    c = Counter(classify_origin(r['artist']) for r in rows if lo <= int(r['video_index']) <= hi)
    tot = c['ru_cis'] + c['foreign']
    print(f'  {label}: RU/CIS={c["ru_cis"]} ({c["ru_cis"]/tot*100:.1f}%), Foreign={c["foreign"]} ({c["foreign"]/tot*100:.1f}%)')

# 2. Artists depth & one-hitters & longevity
artist_total = Counter()
artist_songs = defaultdict(Counter)
artist_indices = defaultdict(list)
artist_orig = {}
pair_total = Counter()
vid_tracks = defaultdict(list)

for r in rows:
    a = r['artist'].strip()
    s = r['song'].strip()
    idx = int(r['video_index'])
    vid_tracks[idx].append((a, s))
    if a:
        artist_total[a] += 1
        artist_indices[a].append(idx)
        artist_orig[a] = classify_origin(a)
        if s:
            artist_songs[a][s.lower()] += 1
            pair_total[(a, s)] += 1

print('\n=== ARTIST DIVERSITY ===')
one_timers = sum(1 for a, c in artist_total.items() if c == 1)
two_plus = sum(1 for a, c in artist_total.items() if c >= 2)
ten_plus = sum(1 for a, c in artist_total.items() if c >= 10)
print(f'Total unique artists: {len(artist_total)} | 1-time: {one_timers} ({one_timers/len(artist_total)*100:.1f}%) | 2+: {two_plus} | 10+: {ten_plus}')

print('Top 15 by UNIQUE songs:')
uniq_rank = sorted([(len(sc), artist_total[a], a) for a, sc in artist_songs.items()], reverse=True)
for u, tot, a in uniq_rank[:15]:
    print(f'  {a}: {u} unique / {tot} total ({u/tot*100:.0f}% unique)')

print('Top 15 one-song wonders (1 unique song, >=3 named plays):')
osw = []
for a, sc in artist_songs.items():
    if len(sc) == 1 and sum(sc.values()) >= 3:
        sn_low = next(iter(sc.keys()))
        canon_s = Counter([r['song'] for r in rows if r['artist']==a and r['song'].lower()==sn_low]).most_common(1)[0][0]
        osw.append((sum(sc.values()), artist_total[a], a, canon_s))
osw.sort(key=lambda x: (-x[0], -x[1], x[2]))
for cnt, tot, a, s in osw[:20]:
    print(f'  {a} — {s}: {cnt}/{tot}')

print('Top 15 RU/CIS artists:', [(a, c) for a, c in artist_total.most_common() if artist_orig[a]=='ru_cis'][:15])
print('Top 15 Foreign artists:', [(a, c) for a, c in artist_total.most_common() if artist_orig[a]=='foreign'][:15])

print('Top 12 longevity (span max_idx - min_idx, >=10 plays):')
span_rank = sorted([(max(idxs)-min(idxs), len(idxs), min(idxs), max(idxs), a) for a, idxs in artist_indices.items() if len(idxs) >= 10], reverse=True)
for sp, cnt, mn, mx, a in span_rank[:12]:
    print(f'  {a}: span {sp} (#{mx} -> #{mn}), {cnt} plays')

print('Top 8 by era:')
for label, lo, hi in [('Early (#301-476)', 301, 476), ('Mid (#151-300)', 151, 300), ('Fresh (#1-150)', 1, 150)]:
    c = Counter(r['artist'].strip() for r in rows if r['artist'].strip() and lo <= int(r['video_index']) <= hi)
    print(f'  {label}:', c.most_common(8))

# 3. Title analysis (all 476 videos): formats & decades
print('\n=== FORMATS & DECADES (all 476 titles) ===')
decades = Counter()
formats = Counter()
for m in mf:
    t = m['title'].lower()
    for dec, pat in [
        ('60-е', r'\b60[- ]?[хxе]|196\d'),
        ('70-е', r'\b70[- ]?[хxе]|197\d'),
        ('80-е', r'\b80[- ]?[хxе]|198\d'),
        ('90-е', r'\b90[- ]?[хxе]|199\d'),
        ('2000-е', r'2000[- ]?[хxе]|нулев|200[1-9]'),
        ('2010-е', r'2010[- ]?[хxе]|201[1-9]'),
        ('2020-е', r'202[0-6]'),
    ]:
        if re.search(pat, t):
            decades[dec] += 1
    for fmt, pat in [
        ('За 1 секунду', r'за 1 секунд|за одну секунд'),
        ('Рок-выпуски', r'\bрок\b|рок-|метал|панк'),
        ('Кино / сериалы / мультфильмы / игры (OST)', r'фильм|сериал|мульт|саундтрек|игр[аеуы]|реклам|тв[- ]?шоу'),
        ('По эмодзи', r'эмодзи'),
        ('По тексту / продолжи песню', r'по тексту|продолжи'),
        ('Наоборот (реверс)', r'наоборот'),
        ('По каверу', r'кавер'),
        ('По концовке / вступлению / соло', r'концовк|вступлени|соло'),
        ('По 1 слову / звуку / букве', r'по 1 слову|по слову|по звуку|по одной букве|на букву|с аббревиатур'),
        ('Стыдно подпевать / зашквар', r'стыдно подпевать|зашквар'),
        ('Медляки', r'медляк'),
        ('Вспомни песню за 10 секунд', r'вспомни песню|за 10 секунд'),
        ('Новогодние / зимние', r'новогод|новый год|зим'),
        ('По фото / рисунку / клипу / в кино', r'фото|рисунк|клип|в кино'),
    ]:
        if re.search(pat, t):
            formats[fmt] += 1
print('Decades:', decades.most_common())
print('Formats:', formats.most_common())

# 4. Episode track count records
ep_counts = [(len(v), idx, mf[idx-1]['title']) for idx, v in vid_tracks.items()]
ep_counts.sort(reverse=True)
print('\n=== EPISODE TRACK COUNT ===')
quiz_only = [len(v) for v in vid_tracks.values() if len(v) > 0]
print(f'Avg tracks per quiz ep: {sum(quiz_only)/len(quiz_only):.2f}, median: {sorted(quiz_only)[len(quiz_only)//2]}')
print('Top 10 most tracks in one episode:')
for c, idx, title in ep_counts[:10]:
    print(f'  #{idx}: {c} tracks — {title}')

# 5. Transcript corpus stats (all 422 transcripts!)
print('\n=== TRANSCRIPTS CORPUS (422 files) ===')
total_words = 0
total_chars = 0
total_sec = 0
ep_dur_words = []

# Meme/false-guess checks: mentions in transcript vs actual quiz answers
meme_targets = {
    'Король и Шут': (r'король и шут|короля и шута|королем и шутом|горшок|горшка|горшенев|горшенёв|\bкиш\b', {'Король и Шут', 'КняZz'}),
    'Валерий Меладзе': (r'меладзе', {'Валерий Меладзе', 'Константин Меладзе', 'ВИА Гра'}),
    'Алла Пугачёва': (r'пугачев|пугачёв', {'Алла Пугачёва'}),
    'Виктор Цой / Кино': (r'\bцой\b|\bцоя\b|группа кино|группы кино', {'Кино', 'Виктор Цой'}),
    'Rammstein': (r'рамштайн|раммштайн|rammstein', {'Rammstein'}),
    'Бритни Спирс': (r'бритни|britney', {'Britney Spears'}),
    'Майкл Джексон': (r'майкл джексон|майкла джексона|michael jackson', {'Michael Jackson'}),
    'Земфира': (r'земфир', {'Земфира'}),
    'Шаман (SHAMAN)': (r'\bшаман\b|\bшамана\b|shaman', {'SHAMAN'}),
    'Моргенштерн': (r'моргенштерн|morgenshtern', {'Моргенштерн'}),
    'Басков / Киркоров': (r'киркоров|басков', {'Филипп Киркоров', 'Николай Басков'}),
}
meme_stats = {k: {'mentioned_eps': 0, 'false_mention_eps': 0, 'total_mentions': 0} for k in meme_targets}

# Host/participant mentions in intro (first 1800 chars) and full transcript
names_re = {
    'Влад': r'\bвлад[ауеом]?\b|владик',
    'Марина': r'\bмарин[ауеой]?\b|маринка|мариночк',
    'Даша': r'\bдаш[ауеойи]?\b|дарь[яию]|дашул',
    'Ксюша': r'\bксюш[ауеойи]?\b|ксени[яию]|ксюх',
    'Женя': r'\bжен[яиюеё]\b|женек|женёк|евгени[йя]',
    'Семён': r'\bсем[её]н[ауе]?\b|с[её]м[ауе]\b',
    'Ярик': r'\bярик[ауе]?\b|ярослав',
    'Саша': r'\bсаш[ауеойи]?\b|саньк|александр[ау]?',
    'Ваня': r'\bван[яиюе]\b|ваньк|иван[ау]?\b',
    'Миша': r'\bмиш[ауеойи]?\b|михаил',
    'Лиза': r'\bлиз[ауеой]?\b|лизавет',
    'Катя': r'\bкат[яиюе]\b|катюш|екатерин',
    'Настя': r'\bнаст[яиюе]\b|настюш|анастаси',
    'Дима': r'\bдим[ауеой]?\b|дмитри',
    'Лена': r'\bлен[ауеой]?\b|елен[ау]',
}
intro_name_eps = Counter()
full_name_eps = Counter()

# Phrases & audio markers
phrase_counts = Counter()
phrase_pats = {
    '[музыка]': r'\[музыка\]',
    '[аплодисменты]': r'\[аплодисменты\]',
    '[смех]': r'\[смех\]',
    'сдаюсь / сдаёмся': r'\bсда[юё]с|\bсда[её]мс|\bсда[её]ш',
    'подожди / подождите': r'\bподожди',
    'забирай': r'\bзабирай',
    'блин': r'\bблин\b',
    'господи': r'\bгосподи\b',
    'боже': r'\bбоже\b',
    'канал Longplay': r'long ?play|лонг ?плей',
    'канал Lyrics': r'\blyrics\b|лирикс',
    'спонсор / бусти': r'спонсор|бусти|boosty|патреон|patreon',
}

tr_by_vid = {}
for fp in glob.glob(f'{base}/transcripts/*.txt'):
    bn = os.path.basename(fp)
    vid_part = bn.split('_', 1)[1][:-4]
    tr_by_vid[vid_part] = fp

by_idx_mf = {m['index']: m for m in mf}
for m in mf:
    if m['status'] != 'ok': continue
    p = m.get('path') or m.get('file') or tr_by_vid.get(m['id'])
    if not p or not os.path.exists(p): continue
    txt = open(p, encoding='utf-8').read()
    # Strip header lines
    body = '\n'.join(txt.splitlines()[2:])
    words = re.findall(r'[а-яА-ЯёЁa-zA-Z0-9]+', body)
    wc = len(words)
    total_words += wc
    total_chars += len(body)
    # Last timestamp in transcript
    tss = re.findall(r'\[(\d+):(\d+)\]', body)
    last_sec = int(tss[-1][0])*60 + int(tss[-1][1]) if tss else 0
    # Prefer channel_videos duration if available
    cv = ch_by_id.get(m['id'], {})
    dur_sec = parse_dur(cv.get('duration')) or last_sec
    total_sec += dur_sec
    ep_dur_words.append((dur_sec, wc, m['index'], m['title'], cv.get('duration', ''), cv.get('views', '')))

    body_low = body.lower()
    intro_low = body_low[:2000]
    for nm, pat in names_re.items():
        if re.search(pat, intro_low):
            intro_name_eps[nm] += 1
        if re.search(pat, body_low):
            full_name_eps[nm] += 1

    for ph, pat in phrase_pats.items():
        phrase_counts[ph] += len(re.findall(pat, body_low))

    ep_artists = {a for a, _ in vid_tracks.get(m['index'], [])}
    for label, (pat, canon_set) in meme_targets.items():
        hits = len(re.findall(pat, body_low))
        if hits > 0:
            meme_stats[label]['mentioned_eps'] += 1
            meme_stats[label]['total_mentions'] += hits
            if not (ep_artists & canon_set):
                meme_stats[label]['false_mention_eps'] += 1

print(f'Total words: {total_words:,} | Total chars: {total_chars:,} | Total duration (422 eps): {total_sec/3600:.1f} hours ({total_sec/86400:.2f} days)')
print(f'Avg words/ep: {total_words/422:.0f} | Avg duration/ep: {total_sec/422/60:.1f} min')

# Longest & shortest & most talkative
ep_dur_words.sort(reverse=True)
print('Top 5 LONGEST episodes:')
for d, w, idx, t, ds, vs in ep_dur_words[:5]:
    print(f'  #{idx}: {d//60}:{d%60:02d} ({w} words) — {t}')
print('Top 5 MOST WORDS in one episode:')
for d, w, idx, t, ds, vs in sorted(ep_dur_words, key=lambda x: -x[1])[:5]:
    print(f'  #{idx}: {w} words ({d//60}:{d%60:02d}, {w/(d/60):.0f} wpm) — {t}')

print('\n=== VIEWS STATS (all 476 from channel_videos.json) ===')
v_list = [(parse_views(v.get('views')), v.get('views'), v.get('duration'), v.get('title'), v.get('id')) for v in ch_list]
tot_views = sum(x[0] for x in v_list)
tot_dur_all = sum(parse_dur(v.get('duration')) for v in ch_list)
print(f'Total views (476 videos): ~{tot_views:,} | Total duration (476 videos): {tot_dur_all/3600:.1f} hours ({tot_dur_all/86400:.2f} days)')
print('Top 10 most viewed videos:')
for vw, vstr, dstr, title, vid in sorted(v_list, reverse=True)[:10]:
    print(f'  {vstr} ({dstr}) — {title}')

print('\n=== MEME / FALSE-GUESS EFFECT ===')
for k, st in sorted(meme_stats.items(), key=lambda x: -x[1]['false_mention_eps']):
    print(f'  {k}: mentioned in {st["mentioned_eps"]} eps ({st["total_mentions"]} times), FALSE/BANTER eps (not in answers): {st["false_mention_eps"]}')

print('\n=== PARTICIPANT NAMES IN INTRO (first ~2000 chars) ===')
for nm, c in intro_name_eps.most_common():
    print(f'  {nm}: {c} intros ({full_name_eps[nm]} full eps)')

print('\n=== PHRASES & MARKERS ===')
for ph, c in phrase_counts.most_common():
    print(f'  {ph}: {c:,}')
