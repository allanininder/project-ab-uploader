"""Offline regression tests for the four-platform publishing scope."""
import sqlite3
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import desk
import episode_queue
import oneclick


class FourPlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'progress.db'
        with sqlite3.connect(self.path) as db:
            desk.setup(db)
        self.ep = {'episode': 21, 'title': 'Title', 'caption': 'Caption',
                   'filename': 'video.mp4', 'source': 'video.mp4', 'size': 3}
        (Path(self.tmp.name) / 'video.mp4').write_bytes(b'123')

    def test_setup_and_audit_leave_instagram_records_untouched(self):
        with sqlite3.connect(self.path) as db:
            rows = [(15, 'Instagram', '待核對 · 另一個 Edge 發布面板正在執行', ''),
                    (20, 'Instagram', 'old account receipt', 'old-id')]
            db.executemany('insert into progress values(?,?,?,?)', rows)
            desk.setup(db)
            desk.apply_audit(db, [dict(episode=20, site='Instagram', url='https://example.test/new', public=True),
                                  dict(episode=21, site='Instagram', url='https://example.test/new', public=True),
                                  dict(episode=21, site='X', url='https://x.com/example', public=True)])
            self.assertEqual(db.execute("select * from progress where s='Instagram' order by n").fetchall(), rows)
            self.assertEqual(db.execute("select s from publication_audit").fetchall(), [('X',)])

    def test_dispatches_four_platforms_and_rejects_instagram(self):
        dispatched = []
        def batch(db, episode, video, sites, options):
            dispatched.extend(sites)
            return sites[0] + ' · success'
        class Web:
            def __init__(self, db, ep, video, sites, disclose, pending=None):
                self.sites = sites
                self.results = {}
            def serve(self, open_edge):
                dispatched.extend(self.sites)
                self.results = {s: 'success' for s in self.sites}
        with patch.object(oneclick, 'batch', side_effect=batch), patch.object(oneclick, 'WebRun', Web), \
             patch.object(oneclick, 'youtube_disclosure', return_value=False):
            output = oneclick.publish_episode(self.path, self.ep, 'v', False, lambda _: self.fail('browser opened'))
            self.assertEqual(dispatched, ['YouTube', 'Facebook', 'TikTok', 'X'])
            self.assertNotIn('Instagram', output)
            dispatched.clear()
            output = oneclick.publish_episode(self.path, self.ep, 'v', False, None, sites=['X', 'Facebook'])
            self.assertEqual(dispatched, ['X', 'Facebook'])
            self.assertNotIn('YouTube', output)
            with self.assertRaises(ValueError):
                oneclick.publish_episode(self.path, self.ep, 'v', False, None, sites=['YouTube', 'Instagram'])
            self.assertEqual(dispatched, ['X', 'Facebook'])

    def test_cancel_after_first_stops_remaining_platforms(self):
        stop = threading.Event()
        calls = []
        def batch(db, episode, video, sites, options):
            calls.extend(sites)
            stop.set()
            return sites[0] + ' · completed'
        with patch.object(oneclick, 'batch', side_effect=batch), \
             patch.object(oneclick, 'youtube_disclosure', return_value=False), \
             patch.object(oneclick, 'WebRun', side_effect=AssertionError('unexpected web dispatch')):
            output = oneclick.publish_episode(self.path, self.ep, 'v', False, None, stop=stop)
        self.assertEqual(calls, ['YouTube'])
        self.assertEqual(output.count('未執行 · 已停止'), 3)

    def test_hidden_queue_selected_sites_exclude_instagram(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        test = self
        class App:
            path = test.path
            busy = False
            def current(self): return test.ep
            def setting(self, key): return ''
            def show(self): pass
        app = App()
        app.root, app.db = root, db
        calls = []
        waits = []
        class FastEvent:
            def __init__(self): self.stopped = False
            def clear(self): self.stopped = False
            def set(self): self.stopped = True
            def is_set(self): return self.stopped
            def wait(self, seconds):
                waits.append((seconds, list(calls)))
                return self.stopped
        class ImmediateThread:
            def __init__(self, target, daemon): self.target = target
            def start(self): self.target()
        def fake_publish(*args, sites, **kwargs):
            site, = sites
            calls.append(site)
            if site == 'TikTok':
                return getattr(self, 'queue_result', 'TikTok Studio 已核對公開')
            return '平台已回覆送出'
        def panel(app, title):
            window = tk.Toplevel(root)
            window.withdraw()
            frame = tk.Frame(window)
            frame.pack()
            return window, frame
        with patch.object(episode_queue, 'panel', side_effect=panel), \
             patch.object(episode_queue, 'saved_name', return_value='connected'), \
             patch.object(episode_queue.filedialog, 'askdirectory', return_value=self.tmp.name), \
             patch.object(episode_queue.messagebox, 'askyesno', return_value=True), \
             patch.object(episode_queue, 'youtube_disclosure', return_value=False), \
             patch.object(episode_queue.threading, 'Event', FastEvent), \
             patch.object(episode_queue.threading, 'Thread', ImmediateThread), \
             patch.object(episode_queue, 'publish_episode', side_effect=fake_publish):
            episode_queue.open_queue(app, [self.ep, dict(self.ep, episode=self.ep['episode']+1)])
            window = root.winfo_children()[0]
            frame = window.winfo_children()[0]
            controls = frame.winfo_children()[0]
            combos = [w for w in controls.winfo_children() if w.winfo_class() == 'TCombobox']
            self.assertEqual(len(combos), 2)  # No continuous-upload option.
            combos[1].current(1)
            checks = [w for w in frame.winfo_children() if w.winfo_class() == 'TCheckbutton']
            self.assertEqual([w.cget('text').split(' · ')[0] for w in checks], ['YouTube', 'TikTok', 'Facebook', 'X'])
            for w in checks:
                if w.cget('text').startswith(('YouTube', 'Facebook')):
                    w.invoke()
            button = next(w for w in frame.winfo_children() if w.winfo_class() == 'TButton' and w.cget('text') == '選擇影片資料夾並開始')
            button.invoke()
            if hasattr(self,'queue_result'):
                self.assertEqual(calls, ['TikTok', 'X'])
                self.assertEqual(waits, [])
                self.assertTrue(window.queue_blocked)
            else:
                self.assertEqual(calls, ['TikTok', 'X', 'TikTok', 'X'])
                self.assertEqual(waits, [(3600, ['TikTok', 'X'])])
            window.destroy()

    def test_tiktok_submission_without_public_confirmation_stops_queue(self):
        self.queue_result = '平台已回覆送出'
        self.test_hidden_queue_selected_sites_exclude_instagram()

    def test_failed_episode_stops_without_hour_wait_or_next_episode(self):
        self.queue_result = '待核對 · 文案不符'
        self.test_hidden_queue_selected_sites_exclude_instagram()


if __name__ == '__main__':
    unittest.main()
