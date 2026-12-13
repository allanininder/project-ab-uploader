"""Independent, durable per-platform hourly queue."""
import sqlite3
import time
from pathlib import Path

from oneclick import EDGE_MUTEX, WEB, confirm_uploaded_youtube_comments, publish_episode
from episode_catalog import episode_range
from queue_health import acknowledged, preflight

COMPLETED = {'YouTube': 23, 'Facebook': 25, 'X': 25, 'Instagram': 21, 'TikTok': 23}
HOUR = 3600


def _success(platform, state):
    if platform == 'Instagram':
        from ig_publish import SENT
        return state in (SENT, '已人工核對公開')
    return acknowledged(platform, state)


def _media(folder, episode):
    for key in ('filename', 'source'):
        if episode.get(key):
            path = Path(folder) / Path(episode[key]).name
            if path.is_file() and path.stat().st_size == episode['size']:
                return path
    return None


def _publish_web(platform, db_path, episode, video, disclose, open_edge, stop, emit):
    import win32api
    import win32event

    # Both stations use the same Edge extension job file and composer lock.
    mutex = win32event.CreateMutex(None, False, EDGE_MUTEX)
    acquired = False
    try:
        acquired = win32event.WaitForSingleObject(mutex, 0) != win32event.WAIT_TIMEOUT
        if not acquired:
            emit(f'{platform} 等待另一平台完成 Edge 發布')
            while not stop.wait(0.4):
                acquired = win32event.WaitForSingleObject(mutex, 0) != win32event.WAIT_TIMEOUT
                if acquired:
                    break
        if stop.is_set():
            return None
        return publish_episode(db_path, episode, video, disclose, open_edge, sites=[platform], stop=stop, progress=emit)
    finally:
        if acquired:
            win32event.ReleaseMutex(mutex)
        win32api.CloseHandle(mutex)


def run_queue(platform, db_path, episodes, folder, first, last, stop, emit, open_edge, disclose=True):
    if platform not in COMPLETED:
        raise ValueError('未知平台')
    selected = episode_range(first, last)
    catalog = {int(e['episode']): e for e in episodes}
    with sqlite3.connect(db_path) as db:
        db.execute('create table if not exists progress(n integer, s text, state text, id text, primary key(n,s))')
        db.execute('create table if not exists settings(k text primary key, v text)')
        db.execute('create table if not exists platform_schedule(platform text primary key, next_due real not null)')
        issue = preflight(db, [platform])
        if issue:
            emit(issue)
            return issue
        if platform == 'Instagram':
            from ig_publish import sync_history
            # Preserve existing receipts: imported history may fill gaps but must not
            # silently replace an existing uncertain or manually verified record.
            existing = db.execute('select n,s,state,id from progress').fetchall()
            sync_history(db)
            db.executemany('insert or replace into progress values(?,?,?,?)', existing)
        db.commit()
    for n in selected:
        if stop.is_set():
            return '已停止'
        if n <= COMPLETED[platform]:
            emit(f'{platform} 第 {n:03} 集：既有完成範圍，略過')
            continue
        episode = catalog.get(n)
        if episode is None:
            message = f'{platform} 第 {n:03} 集：缺少影片清單資料，已停止。請在影片資料夾的 episodes.json 補上本集。'
            emit(message)
            return message
        with sqlite3.connect(db_path) as db:
            row = db.execute('select state from progress where n=? and s=?', (n, platform)).fetchone()
        if row:
            if _success(platform, row[0]):
                if platform == 'YouTube':
                    confirm_uploaded_youtube_comments(db_path, episode, open_edge, stop, emit)
                emit(f'{platform} 第 {n:03} 集：已有確認紀錄，略過')
                continue
            if platform not in WEB:
                message = f'{platform} 第 {n:03} 集：等待核對上次發布結果。確認尚未發布後，請將起始集設為 {n}，再按「核對起始集後允許重試」。'
                emit(message)
                return message
            emit(f'{platform} 第 {n:03} 集：自動核對上次發布結果')
        video = _media(folder, episode)
        if video is None:
            message = f'{platform} 第 {n:03} 集：找不到符合清單大小的影片，已停止'
            emit(message)
            return message
        with sqlite3.connect(db_path) as db:
            row = db.execute('select next_due from platform_schedule where platform=?', (platform,)).fetchone()
        delay = max(0, row[0] - time.time()) if row else 0
        if delay:
            emit(f'{platform} 等待至 {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row[0]))} 再發布第 {n:03} 集')
            if stop.wait(delay):
                return '已停止'
        if stop.is_set():
            return '已停止'
        video = _media(folder, episode)
        if video is None:
            message = f'{platform} 第 {n:03} 集：影片缺失或大小已變更，已停止'
            emit(message)
            return message
        if platform == 'Instagram':
            from ig_publish import publish_instagram
            result = publish_instagram(db_path, episode, video, stop=stop, progress=emit)
        elif platform in WEB:
            result = _publish_web(platform, db_path, episode, video, disclose, open_edge, stop, emit)
            if result is None:
                return '已停止'
        else:
            result = publish_episode(db_path, episode, video, disclose, open_edge, sites=[platform], stop=stop, progress=emit)
        emit(f'{platform} 第 {n:03} 集：{result}')
        if not _success(platform, result):
            return f'{platform} 第 {n:03} 集：結果需核對，已停止（{result}）'
        with sqlite3.connect(db_path) as db:
            db.execute('insert into platform_schedule values(?,?) on conflict(platform) do update set next_due=excluded.next_due', (platform, time.time() + HOUR))
    return f'{platform} 本批處理完成'
