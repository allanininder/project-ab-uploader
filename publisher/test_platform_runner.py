import sqlite3
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import platform_runner as runner
from episode_catalog import load_episode_catalog


class Clock:
    def __init__(self): self.now = 1000
    def time(self): return self.now


class Stop:
    def __init__(self, clock, cancel=False):
        self.clock, self.cancel, self.waits = clock, cancel, []
        self.stopped = False
    def is_set(self): return self.stopped
    def wait(self, delay):
        self.waits.append(delay)
        if self.cancel:
            self.stopped = True
            return True
        self.clock.now += delay
        return False


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.db = self.folder / 'state.db'
        self.clock = Clock()
        self.stop = Stop(self.clock)
        self.log = []
        self.episodes = [{'episode': n, 'filename': f'{n}.mp4', 'source': f'source{n}.mp4', 'size': 3} for n in range(20, 29)]
        for e in self.episodes: (self.folder / e['filename']).write_bytes(b'abc')
        self.patches = [patch.object(runner.time, 'time', self.clock.time), patch.object(runner, 'publish_episode', self.publish)]
        for p in self.patches: p.start(); self.addCleanup(p.stop)
        self.calls = []

    def publish(self, db, e, video, disclose, edge, **kw):
        self.calls.append((e['episode'], kw['sites'], self.clock.now, video))
        return kw['sites'][0] + (' · TikTok Studio 已核對公開' if kw['sites'][0] == 'TikTok' else ' · 平台已回覆送出')

    def runq(self, site, first, last, stop=None):
        return runner.run_queue(site, self.db, self.episodes, self.folder, first, last, stop or self.stop, self.log.append, lambda url: None)

    def test_defaults_routing_and_no_wait_for_skips(self):
        self.runq('YouTube', 20, 24)
        self.assertEqual([(24, ['YouTube'])], [(c[0], c[1]) for c in self.calls])
        self.assertEqual([], self.stop.waits)
        self.runq('Facebook', 24, 26)
        self.runq('X', 24, 26)
        self.assertEqual([['YouTube'], ['Facebook'], ['X']], [c[1] for c in self.calls])
        self.assertEqual([], self.stop.waits)

    def test_cadence_persists_and_restart(self):
        self.runq('YouTube', 24, 25)
        self.assertEqual([1000, 4600], [c[2] for c in self.calls])
        self.assertEqual([3600], self.stop.waits)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(8200, db.execute('select next_due from platform_schedule where platform=?', ('YouTube',)).fetchone()[0])
        fresh = Stop(self.clock)
        self.runq('YouTube', 26, 26, fresh)
        self.assertEqual([3600], fresh.waits)
        self.assertEqual(8200, self.calls[-1][2])

    def test_uncertain_stops_and_success_skips(self):
        self.runq('YouTube', 20, 20)
        with sqlite3.connect(self.db) as db:
            db.execute('insert into progress values(24,?,?,?)', ('YouTube', '待核對', 'receipt'))
        result = self.runq('YouTube', 24, 25)
        self.assertIn('等待核對', result)
        self.assertFalse(self.calls)
        with sqlite3.connect(self.db) as db:
            db.execute('update progress set state=? where n=24', ('已人工核對公開',))
        self.runq('YouTube', 24, 25)
        self.assertEqual([25], [c[0] for c in self.calls])
        self.assertEqual([], self.stop.waits)

    def test_stop_isolation(self):
        self.runq('YouTube', 24, 24)
        cancel = Stop(self.clock, True)
        self.assertEqual('已停止', self.runq('YouTube', 25, 25, cancel))
        self.runq('Facebook', 26, 26)
        self.assertEqual(['YouTube', 'Facebook'], [c[1][0] for c in self.calls])

    def test_wait_for_shared_edge_is_cancelable(self):
        from concurrent.futures import ThreadPoolExecutor
        import win32api
        import win32event

        mutex_name = rf'Local\ProjectAB-Test-{self.folder.name}'
        mutex = win32event.CreateMutex(None, True, mutex_name)
        try:
            with patch.object(runner, 'EDGE_MUTEX', mutex_name), ThreadPoolExecutor(max_workers=1) as pool:
                stop = Stop(self.clock, cancel=True)
                self.assertEqual('已停止', pool.submit(self.runq, 'TikTok', 24, 24, stop).result(timeout=3))
                self.assertFalse(self.calls)
                self.assertIn('等待另一平台', self.log[0])
        finally:
            win32event.ReleaseMutex(mutex)
            win32api.CloseHandle(mutex)

    def test_instagram_history_and_adapter(self):
        import ig_publish
        seen = []
        def sync(db): seen.append('sync')
        def publish(db, e, video, **kwargs):
            seen.append((str(db), e['episode']))
            return ig_publish.SENT
        with patch.object(ig_publish, 'sync_history', sync), patch.object(ig_publish, 'publish_instagram', publish):
            self.runq('Instagram', 20, 22)
        self.assertEqual(['sync', (str(self.db), 22)], seen)
        self.assertFalse(self.calls)

    def test_tiktok_independent_queue_and_pending_receipt(self):
        self.assertEqual(23, runner.COMPLETED['TikTok'])
        self.runq('TikTok', 20, 23)
        self.assertEqual([], self.calls)
        self.assertEqual([], self.stop.waits)
        with sqlite3.connect(self.db) as db:
            db.execute('insert into progress values(24,?,?,?)', ('TikTok', '待核對', 'receipt'))
        with patch.object(runner, 'publish_episode', return_value='TikTok · 待核對') as check:
            self.assertIn('結果需核對', self.runq('TikTok', 24, 24))
        self.assertEqual(1, check.call_count)
        self.assertIn('自動核對上次發布結果', '\n'.join(self.log))
        with sqlite3.connect(self.db) as db:
            self.assertIsNone(db.execute('select next_due from platform_schedule where platform=?', ('TikTok',)).fetchone())
            db.execute('delete from progress where n=? and s=?', (24, 'TikTok'))
        self.runq('TikTok', 20, 24)
        self.assertEqual([(24, ['TikTok'])], [(c[0], c[1]) for c in self.calls])
        with sqlite3.connect(self.db) as db:
            self.assertEqual(4600, db.execute('select next_due from platform_schedule where platform=?', ('TikTok',)).fetchone()[0])
            self.assertEqual(1, db.execute('select count(*) from platform_schedule').fetchone()[0])

    def test_rejected_facebook_and_missing_file(self):
        self.runq('X', 20, 20)
        with sqlite3.connect(self.db) as db:
            db.executemany('insert into settings values(?,?)', [('token', 'bad'), ('facebook_rejected_token', 'bad')])
        self.assertIn('授權已失效', self.runq('Facebook', 26, 26))
        (self.folder / '24.mp4').write_bytes(b'x')
        self.assertIn('找不到', self.runq('YouTube', 24, 24))
        self.assertFalse(self.calls)

    def test_extension_reaches_episode_1000_and_stops_at_missing_entry(self):
        record = dict(episode=1000, filename='EP1000_Final.mp4', size=3,
                      title='Episode 1000', caption='Episode test caption.')
        catalog = self.folder / 'episodes.json'
        catalog.write_text(json.dumps([record]), encoding='utf-8')
        (self.folder / record['filename']).write_bytes(b'abc')
        self.episodes = load_episode_catalog(self.episodes, self.folder)
        self.assertIn('第 999 集：缺少影片清單', self.runq('YouTube', 999, 1000))
        self.assertFalse(self.calls)
        self.assertIn('本批處理完成', self.runq('YouTube', 1000, 1000))
        self.assertEqual([1000], [call[0] for call in self.calls])
        with self.assertRaises(ValueError):
            self.runq('YouTube', 1001, 1001)
        with self.assertRaises(ValueError):
            load_episode_catalog(self.episodes, self.folder)


if __name__ == '__main__': unittest.main()

