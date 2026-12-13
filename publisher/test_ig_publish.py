import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import ig_publish as ig
from ig_browser_driver import Browser as InstagramBrowser, ProfileNavigationError
from playwright.sync_api import TimeoutError


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir()
        self.db = Path(self.tmp.name) / 'work.db'
        self.patch = patch.object(ig, 'DATA', self.data)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        with sqlite3.connect(self.data / 'history.sqlite') as db:
            db.execute('create table posts(ep integer primary key,state text,stamp real)')
        self.ep = {'episode': 42, 'title': 'Title', 'caption': 'Caption'}

    def history(self, state, stamp=0):
        with sqlite3.connect(self.data / 'history.sqlite') as db:
            db.execute('insert into posts values(42,?,?)', (state, stamp))

    def run_publish(self, browser, stop=None):
        with patch.object(ig, 'Browser', return_value=browser):
            return ig.publish_instagram(self.db, self.ep, 'video.mp4', stop)

    def test_sent_skip(self):
        self.history('sent')
        with patch.object(ig, 'Browser') as browser:
            self.assertEqual(ig.publish_instagram(self.db, self.ep, 'v'), ig.SENT)
            browser.assert_not_called()

    def test_pending_skip(self):
        self.history('pending')
        with patch.object(ig, 'Browser') as browser:
            self.assertEqual(ig.publish_instagram(self.db, self.ep, 'v'), ig.PENDING)
            browser.assert_not_called()

    def test_claim_before_click_and_close_error(self):
        test = self
        class Browser:
            def prepare(self, job): test.assertEqual(job['account'], ig.ACCOUNT)
            def submit(self, job, claim):
                claim()
                with sqlite3.connect(test.db) as db:
                    test.assertEqual(db.execute('select state from ig_publications').fetchone()[0], ig.PENDING)
                    test.assertEqual(db.execute('select state from progress').fetchone()[0], ig.PENDING)
                with sqlite3.connect(test.data / 'history.sqlite') as db:
                    test.assertEqual(db.execute('select state from posts').fetchone()[0], 'pending')
                return 'proof'
            def close(self): raise RuntimeError('close')
        self.assertEqual(self.run_publish(Browser()), ig.SENT)
        with sqlite3.connect(self.data / 'history.sqlite') as db:
            self.assertEqual(db.execute('select state from posts').fetchone()[0], 'sent')

    def test_uncertain_failure_no_retry(self):
        class Browser:
            def prepare(self, job): pass
            def submit(self, job, claim):
                claim()
                raise RuntimeError('timeout after click')
            def close(self): pass
        self.assertIn(ig.PENDING, self.run_publish(Browser()))
        with patch.object(ig, 'Browser') as browser:
            self.assertEqual(ig.publish_instagram(self.db, self.ep, 'v'), ig.PENDING)
            browser.assert_not_called()

    def test_cancel_wait(self):
        with sqlite3.connect(self.data / 'history.sqlite') as db:
            db.execute("insert into posts values(1,'sent',?)", (time.time(),))
        stop = threading.Event()
        stop.set()
        with patch.object(ig, 'Browser') as browser:
            self.assertIn('已暫停', ig.publish_instagram(self.db, self.ep, 'v', stop))
            browser.assert_not_called()

    def test_lock_busy(self):
        with patch.object(ig.msvcrt, 'locking', side_effect=OSError('busy')):
            self.assertIn('執行中', ig.publish_instagram(self.db, self.ep, 'v'))

    def test_prepare_failure_does_not_claim(self):
        class Browser:
            def prepare(self, job): raise RuntimeError('bad video')
            def close(self): pass
        self.assertIn('尚未分享', self.run_publish(Browser()))
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute('select count(*) from ig_publications').fetchone()[0], 0)


class HomeNavigationTests(unittest.TestCase):
    def setUp(self):
        self.driver = InstagramBrowser('.', '.', threading.Event())
        self.driver.page = Mock(url='about:blank')

    def test_retries_slow_home_before_any_composer_action(self):
        self.driver.page.goto.side_effect = [TimeoutError('slow'), None]
        self.driver.load_home()
        self.assertEqual(self.driver.page.goto.call_count, 2)
        self.driver.page.goto.assert_called_with('https://www.instagram.com/', wait_until='commit', timeout=30000)
        self.driver.page.get_by_role.assert_not_called()

    def test_preserves_current_instagram_page(self):
        self.driver.page.url = 'https://www.instagram.com/accounts/login/'
        self.driver.load_home()
        self.driver.page.goto.assert_not_called()

    def test_repeated_timeout_stops_before_upload(self):
        self.driver.page.goto.side_effect = TimeoutError('slow')
        with self.assertRaises(ProfileNavigationError):
            self.driver.load_home()
        self.assertEqual(self.driver.page.goto.call_count, 2)


if __name__ == '__main__':
    unittest.main()
