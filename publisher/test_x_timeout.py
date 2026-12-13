"""Offline tests for X timeout recovery; never opens a browser or production DB."""
import gc
import json
import threading
from urllib.request import Request, urlopen
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import oneclick


class XTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(gc.collect)
        self.db_path = Path(self.tmp.name) / 'test.db'
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.executescript('CREATE TABLE progress(n, s, state, id, PRIMARY KEY(n,s));'
                             'CREATE TABLE settings(k PRIMARY KEY, v);')
        self.episode = {'episode': 21, 'title': 'Title', 'caption': 'Caption'}

    def run_for(self, site='X'):
        run = oneclick.WebRun(self.db_path, self.episode, Path(self.tmp.name) / 'v.mp4', [site], False)
        run.event('start', {})
        return run

    def rows(self):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            return (db.execute('SELECT * FROM progress ORDER BY n,s').fetchall(),
                    db.execute('SELECT * FROM settings ORDER BY k').fetchall())

    def test_unclaimed_x_timeout_populates_result(self):
        run = self.run_for()
        self.assertTrue(run.recover_timeout())
        self.assertIn('X', run.results)
        self.assertIn('Edge 尚未接手本集', run.results['X'])
        self.assertEqual(self.rows(), ([], []))

    def test_final_receipt_survives_timeout_before_done(self):
        run = self.run_for()
        self.assertTrue(run.event('claim', {'site': 'X'})['claimed'])
        run.event('result', {'site': 'X', 'state': '平台已回覆送出', 'link': 'https://x.com/user/status/123'})
        before = self.rows()
        self.assertTrue(run.recover_timeout())
        self.assertEqual(run.results['X'], '平台已回覆送出')
        self.assertEqual(self.rows(), before)
        self.assertEqual(before[0], [(21, 'X', '平台已回覆送出', 'https://x.com/user/status/123')])

    def test_claimed_preview_timeout_is_diagnostic_and_blocks_duplicate_claim(self):
        run = self.run_for()
        self.assertTrue(run.event('claim', {'site': 'X'})['claimed'])
        run.event('stage', {'site': 'X', 'phase': 'preview'})
        self.assertTrue(run.recover_timeout())
        progress, settings = self.rows()
        self.assertEqual(settings, [], 'expired runner must lose its write authority')
        self.assertEqual(self.run_for().event('claim', {'site': 'X'}), {'claimed': False})
        state = progress[0][2]
        self.assertIn('待核對 · Edge 連線逾時', state)
        self.assertIn('最後階段', state)
        self.assertIn('預覽', state)
        self.assertEqual(progress[0][3], '')
        self.assertEqual(run.results['X'], state)

    def test_success_saved_before_optional_permalink_probe(self):
        run = self.run_for()
        run.event('claim', {'site': 'X'})
        run.event('result', {'site': 'X', 'state': '平台已回覆送出'})
        run.event('result', {'site': 'X', 'state': '待核對 · 查詢逾時'})
        run.event('result', {'site': 'X', 'state': '平台已回覆送出', 'link': 'https://x.com/user/status/123'})
        self.assertEqual(self.rows()[0], [(21, 'X', '平台已回覆送出', 'https://x.com/user/status/123')])

    def test_http_acknowledgement_finishes_without_done_after_grace(self):
        folder = Path(self.tmp.name)
        run = oneclick.WebRun(self.db_path, self.episode, folder / 'v.mp4', ['X'], False)
        opened = threading.Event()
        errors = []

        def serve():
            try:
                run.serve(lambda _url: opened.set())
            except Exception as error:
                errors.append(error)

        worker = threading.Thread(target=serve, daemon=True)
        with patch.object(oneclick, 'extension_folder', return_value=folder), patch.object(oneclick, 'X_RESULT_GRACE', .1):
            worker.start()
            try:
                self.assertTrue(opened.wait(3))
                job = json.loads((folder / 'ab-oneclick-job.json').read_text('utf-8'))
                endpoint = f"http://127.0.0.1:{job['port']}/{job['ticket']}"

                def notify(action, **data):
                    request = Request(endpoint + '/' + action, json.dumps(data).encode(),
                                      {'Origin': oneclick.ORIGIN, 'Content-Type': 'text/plain'})
                    with urlopen(request, timeout=3) as response:
                        return json.load(response)

                notify('start')
                self.assertTrue(notify('claim', site='X')['claimed'])
                notify('stage', site='X', phase='submit')
                notify('result', site='X', state='平台已回覆送出')
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(errors, [])
                self.assertEqual(run.results['X'], '平台已回覆送出')
            finally:
                run.finished.set()
                worker.join(4)

    def test_stage_before_claim_is_rejected_and_leaves_db_untouched(self):
        run = self.run_for()
        before = self.rows()
        with self.assertRaises(ValueError):
            run.event('stage', {'site': 'X', 'phase': 'preview'})
        self.assertEqual(self.rows(), before)

    def test_non_x_timeout_is_not_recovered(self):
        run = self.run_for('TikTok')
        before = self.rows()
        self.assertFalse(run.recover_timeout())
        self.assertEqual(self.rows(), before)
        self.assertEqual(run.results, {})

    def test_publish_episode_returns_recovered_x_result(self):
        def serve(run, open_edge):
            run.event('start', {})
            run.event('claim', {'site': 'X'})
            run.event('stage', {'site': 'X', 'phase': 'preview'})
            self.assertTrue(run.recover_timeout())
        with patch.object(oneclick, 'validate'), patch.object(oneclick.WebRun, 'serve', serve):
            result = oneclick.publish_episode(self.db_path, self.episode, Path('unused'), False,
                                              lambda _: self.fail('browser opened'), sites=['X'])
        self.assertIn('X · 待核對 · Edge 連線逾時', result)
        self.assertIn('預覽', result)


if __name__ == '__main__':
    unittest.main()
