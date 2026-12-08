# Ovoschevoz-playlist

Полная база загаданных песен, субтитров, статистики и плейлистов со всех выпусков YouTube-канала [@ovoschevoz](https://www.youtube.com/@ovoschevoz).

## Плейлисты
- **Spotify:** [Овощевоз — Все треки](https://open.spotify.com/playlist/5lTVdNeLCNAokqviCvZKYw) — **2 370** уникальных треков
- **Яндекс Музыка:** [Овощевоз — Все треки](https://music.yandex.ru/users/beonefree/playlists/1013) — **2 261** уникальный трек

Треки в обоих плейлистах отсортированы по убыванию частоты появления в выпусках канала.

## Охват данных
- Проверено обычных видео канала: **476** (**422** с субтитрами, 46 спонсорских, 8 без субтитров)
- Извлечено позиций треков: **3 943** (**1 572** уникальных артиста, **2 610** уникальных пар «артист — песня»)
- Метаданные (год, альбом, жанр) найдены для **3 119** позиций (**2 281** уникальный трек, **1 875** альбомов)

## Структура репозитория
### Данные и каталоги
- `tracks.csv` — базовая таблица всех 3 943 загаданных треков по выпускам
- `tracks_enriched.csv` — расширенная таблица с колонками `release_year`, `decade`, `album`, `genre`
- `summary.md` — сводка по базе треков
- `stats.md` — аналитика и статистика канала
- `catalog_by_year.md` — каталог треков по годам и десятилетиям
- `catalog_by_artist_album.md` — каталог «Артист → Альбом → Треки»
- `spotify_matched.csv` / `spotify_not_found.csv` — отчёт сопоставления для Spotify
- `ym_matched.csv` / `ym_not_found.csv` — отчёт сопоставления для Яндекс Музыки

### Сырые артефакты и кэши
- `transcripts/` — 422 файла сырых субтитров выпусков (`{index}_{video_id}.txt`)
- `batches/` — промежуточные JSON-батчи извлечения треков
- `channel_videos.json`, `manifest.json`, `batch_plan.json`, `wave3_plan.json` — реестры видео и статусов загрузки
- `track_metadata_cache.json`, `spotify_search_cache.json`, `ym_search_cache.json` — кэши поиска метаданных и стримингов
- `spotify_playlist_state.json`, `ym_playlist_state.json` — состояния сборки плейлистов

### Скрипты
- `fetch_transcripts.py` — выгрузка субтитров YouTube
- `analyze_stats.py` — сбор статистики по выпускам и трекам
- `enrich_metadata.py` / `enrich_metadata_fast.py` — обогащение годами, альбомами и жанрами (iTunes / Deezer API)
- `build_catalogs.py` — генерация `tracks_enriched.csv`, `catalog_by_year.md`, `catalog_by_artist_album.md`
- `build_spotify_playlist.py` — поиск и сборка плейлиста в Spotify
- `build_ym_playlist.py` — поиск и сборка плейлиста в Яндекс Музыке