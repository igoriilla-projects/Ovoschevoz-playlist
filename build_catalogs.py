import os, json, csv
from collections import Counter, defaultdict

BASE = 'C:/Users/igor/ovoschevoz_music'
CSV_IN = f'{BASE}/tracks.csv'
CACHE_PATH = f'{BASE}/track_metadata_cache.json'

def main():
    with open(CSV_IN, encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    with open(CACHE_PATH, encoding='utf-8') as f:
        cache = json.load(f)

    enriched_rows = []
    # Track unique (artist, song) -> metadata + episode appearances
    unique_tracks = {}
    track_appearances = defaultdict(list)

    matched_rows = 0
    named_rows = 0
    for r in rows:
        a = r['artist'].strip()
        s = r['song'].strip()
        meta = cache.get(f'{a}|||{s}') if (a and s) else None
        yr = meta.get('year') if meta else None
        alb = (meta.get('album') or '').strip() if meta else ''
        gen = (meta.get('genre') or '').strip() if meta else ''
        src = (meta.get('source') or '') if meta else ('no_song_title' if not s else 'no_artist')
        dec = f'{(yr // 10) * 10}-е' if yr else ''
        if a and s:
            named_rows += 1
            if yr or alb:
                matched_rows += 1
        er = dict(r)
        er['release_year'] = str(yr) if yr else ''
        er['decade'] = dec
        er['album'] = alb
        er['genre'] = gen
        er['metadata_source'] = src
        enriched_rows.append(er)

        if a and s:
            key = (a, s)
            unique_tracks[key] = (yr, alb, gen, src)
            track_appearances[key].append((int(r['video_index']), r['video_title'], r['video_url']))

    # 1. Write tracks_enriched.csv (UTF-8 with BOM for Excel)
    out_csv = f'{BASE}/tracks_enriched.csv'
    fields = ['video_index', 'video_id', 'video_title', 'video_url', 'artist', 'song', 'release_year', 'decade', 'album', 'genre', 'metadata_source']
    with open(out_csv, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(enriched_rows)

    # Compute stats over unique tracks & all appearances
    year_unique = defaultdict(list)
    year_plays = Counter()
    decade_plays = Counter()
    decade_unique = Counter()
    album_unique = defaultdict(set)
    album_plays = Counter()
    genre_plays = Counter()
    unknown_year_tracks = []

    for (a, s), (yr, alb, gen, src) in unique_tracks.items():
        plays = len(track_appearances[(a, s)])
        if yr:
            year_unique[yr].append((a, s, alb, plays))
            year_plays[yr] += plays
            d = f'{(yr // 10) * 10}-е'
            decade_plays[d] += plays
            decade_unique[d] += 1
        else:
            unknown_year_tracks.append((a, s, alb, plays))
        if alb:
            album_unique[(a, alb, yr)].add(s)
            album_plays[(a, alb)] += plays
        if gen:
            genre_plays[gen] += plays

    # Consolidate album_unique by (artist, album) taking earliest year
    alb_agg = defaultdict(lambda: {'songs': set(), 'plays': 0, 'year': None})
    for (a, s), (yr, alb, gen, src) in unique_tracks.items():
        if not alb: continue
        d = alb_agg[(a, alb)]
        d['songs'].add(s)
        d['plays'] += len(track_appearances[(a, s)])
        if yr and (d['year'] is None or yr < d['year']):
            d['year'] = yr

    # 2. Write catalog_by_year.md
    y_lines = []
    y_lines.append('# ОВОЩЕВОЗ — все треки по годам выхода')
    y_lines.append('')
    y_lines.append(f'Всего уникальных названных треков: **{len(unique_tracks)}** (из них определён год выхода: **{sum(len(v) for v in year_unique.values())}** / {sum(len(v) for v in year_unique.values())/len(unique_tracks)*100:.1f}%).')
    y_lines.append(f'По всем {named_rows} появлениям с названием песни метаданные найдены для **{matched_rows}** ({matched_rows/named_rows*100:.1f}%).')
    y_lines.append('')
    y_lines.append('## Распределение по десятилетиям')
    for d in sorted(decade_unique.keys()):
        y_lines.append(f'- **{d}:** {decade_unique[d]} уникальных треков ({decade_plays[d]} появлений в выпусках)')
    y_lines.append('')
    y_lines.append('## Топ-15 самых популярных годов выпуска (по уникальным трекам)')
    top_yrs = sorted(year_unique.items(), key=lambda x: (-len(x[1]), -year_plays[x[0]]))[:15]
    for rank, (yr, items) in enumerate(top_yrs, start=1):
        y_lines.append(f'{rank}. **{yr}** — {len(items)} уникальных треков ({year_plays[yr]} появлений)')
    y_lines.append('')
    y_lines.append('## Все треки по годам (от старых к новым)')
    for yr in sorted(year_unique.keys()):
        items = sorted(year_unique[yr], key=lambda x: (-x[3], x[0].lower(), x[1].lower()))
        y_lines.append(f'### {yr} ({len(items)} уник. треков / {year_plays[yr]} появлений)')
        for a, s, alb, plays in items:
            alb_txt = f' — *«{alb}»*' if alb else ''
            pl_txt = f' ({plays}×)' if plays > 1 else ''
            y_lines.append(f'- **{a}** — {s}{alb_txt}{pl_txt}')
        y_lines.append('')
    if unknown_year_tracks:
        y_lines.append(f'### Год не определён автоматически ({len(unknown_year_tracks)} треков)')
        for a, s, alb, plays in sorted(unknown_year_tracks, key=lambda x: (x[0].lower(), x[1].lower())):
            pl_txt = f' ({plays}×)' if plays > 1 else ''
            y_lines.append(f'- **{a}** — {s}{pl_txt}')
        y_lines.append('')

    out_year = f'{BASE}/catalog_by_year.md'
    with open(out_year, 'w', encoding='utf-8') as f:
        f.write('\n'.join(y_lines))

    # 3. Write catalog_by_artist_album.md
    aa_lines = []
    aa_lines.append('# ОВОЩЕВОЗ — все треки по артистам и альбомам')
    aa_lines.append('')
    aa_lines.append('## Топ-30 самых «загадываемых» альбомов (по числу уникальных треков с альбома)')
    top_albs = sorted(alb_agg.items(), key=lambda x: (-len(x[1]['songs']), -x[1]['plays'], x[0][0].lower()))[:30]
    for rank, ((a, alb), info) in enumerate(top_albs, start=1):
        yr_s = f' ({info["year"]})' if info['year'] else ''
        songs_s = ', '.join(sorted(info['songs']))
        aa_lines.append(f'{rank}. **{a} — «{alb}»{yr_s}** — {len(info["songs"])} уник. треков ({info["plays"]} появлений): {songs_s}')
    aa_lines.append('')

    # Group all unique tracks by artist -> album
    by_artist = defaultdict(lambda: defaultdict(list))
    artist_play_totals = Counter()
    for (a, s), (yr, alb, gen, src) in unique_tracks.items():
        plays = len(track_appearances[(a, s)])
        artist_play_totals[a] += plays
        alb_label = alb if alb else '(альбом не определён)'
        by_artist[a][alb_label].append((yr, s, plays))

    aa_lines.append(f'## Полный каталог: Артист → Альбом → Треки ({len(by_artist)} артистов с названиями песен)')
    for a in sorted(by_artist.keys(), key=lambda x: (-artist_play_totals[x], x.lower())):
        albs = by_artist[a]
        total_u = sum(len(v) for v in albs.values())
        aa_lines.append(f'### {a} ({total_u} уник. треков / {artist_play_totals[a]} появлений)')
        # Sort albums by earliest year, unknown last
        def alb_sort_key(kv):
            albn, items = kv
            yrs = [x[0] for x in items if x[0]]
            return (1 if albn == '(альбом не определён)' else 0, min(yrs) if yrs else 9999, albn.lower())
        for albn, items in sorted(albs.items(), key=alb_sort_key):
            yrs = [x[0] for x in items if x[0]]
            yr_tag = f' [{min(yrs)}]' if yrs and albn != '(альбом не определён)' else ''
            aa_lines.append(f'- **{albn}**{yr_tag}:')
            for yr, s, plays in sorted(items, key=lambda x: (-x[2], x[1].lower())):
                pl_txt = f' ({plays}×)' if plays > 1 else ''
                y_inline = f' ({yr})' if (yr and albn == '(альбом не определён)') else ''
                aa_lines.append(f'  - {s}{y_inline}{pl_txt}')
        aa_lines.append('')

    out_aa = f'{BASE}/catalog_by_artist_album.md'
    with open(out_aa, 'w', encoding='utf-8') as f:
        f.write('\n'.join(aa_lines))

    print('WROTE:', out_csv, os.path.getsize(out_csv), 'bytes')
    print('WROTE:', out_year, os.path.getsize(out_year), 'bytes')
    print('WROTE:', out_aa, os.path.getsize(out_aa), 'bytes')
    print(f'Matched named rows: {matched_rows}/{named_rows} ({matched_rows/named_rows*100:.1f}%)')
    print(f'Unique tracks with year: {sum(len(v) for v in year_unique.values())}/{len(unique_tracks)}')
    print('Decades (unique):', sorted(decade_unique.items()))
    print('Top 10 years:', [(yr, len(items), year_plays[yr]) for yr, items in top_yrs[:10]])
    print('Top 10 albums:', [(a, alb, info['year'], len(info['songs']), info['plays']) for (a, alb), info in top_albs[:10]])
    yrs_sorted = sorted(year_unique.keys())
    print('Oldest 5 tracks:', [(yr, x[0], x[1]) for yr in yrs_sorted[:5] for x in year_unique[yr][:2]][:5])
    print('Newest 5 tracks:', [(yr, x[0], x[1]) for yr in yrs_sorted[-3:] for x in year_unique[yr][:2]][:5])

if __name__ == '__main__':
    main()
