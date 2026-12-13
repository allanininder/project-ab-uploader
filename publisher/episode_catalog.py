"""Episode range and optional catalog entries stored with the videos."""
import json
from pathlib import Path

MAX_EPISODE = 1000


def episode_range(first, last):
    first, last = int(first), int(last)
    if not 1 <= first <= last <= MAX_EPISODE:
        raise ValueError(f'請選擇有效的集數範圍（1～{MAX_EPISODE}）。')
    return range(first, last + 1)


def load_episode_catalog(built_in, folder):
    catalog = Path(folder) / 'episodes.json'
    if not catalog.exists():
        return built_in
    try:
        entries = json.loads(catalog.read_text('utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise ValueError('無法讀取影片資料夾內的 episodes.json。') from exc
    if not isinstance(entries, list):
        raise ValueError('episodes.json 必須是影片清單。')

    known = {entry['episode'] for entry in built_in}
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise ValueError(f'episodes.json 第 {index} 筆不是影片項目。')
        n = entry.get('episode')
        if type(n) is not int or not 1 <= n <= MAX_EPISODE or n in known:
            raise ValueError(f'episodes.json 第 {index} 筆集數無效，或與另一筆集數重複。')
        for field in ('filename', 'source'):
            if field == 'source' and field not in entry:
                continue
            name = entry.get(field)
            if not isinstance(name, str) or Path(name).name != name or Path(name).suffix.lower() != '.mp4':
                raise ValueError(f'第 {n} 集的 {field} 必須是 MP4 檔名。')
        if type(entry.get('size')) is not int or entry['size'] <= 0:
            raise ValueError(f'第 {n} 集的 size 必須是影片的位元組數。')
        for field in ('title', 'caption'):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f'第 {n} 集缺少 {field}。')
        known.add(n)
    return [*built_in, *entries]
