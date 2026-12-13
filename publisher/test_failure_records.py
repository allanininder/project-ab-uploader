import unittest,sqlite3
from unittest.mock import patch,Mock
import transfers,meta
from queue_health import preflight,acknowledged

class FailureTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('create table progress(n,s,state,id,primary key(n,s)); create table settings(k primary key,v);')
    def test_missing_youtube_response_keeps_reason_and_reservation(self):
        e=dict(episode=25,title='Title',caption='Caption')
        with patch.object(transfers,'access',return_value='fixture'),patch.dict(transfers.UPLOAD,{'YouTube':Mock(side_effect=ValueError('YouTube 回覆 HTTP 403（quotaExceeded）'))}):
            transfers.batch(self.db,e,None,['YouTube'],{})
            row=self.db.execute('select state,id from progress').fetchone()
            self.assertIn('quotaExceeded',row[0]);self.assertEqual(row[1],'')
            transfers.batch(self.db,e,None,['YouTube'],{})
            self.assertEqual(transfers.UPLOAD['YouTube'].call_count,1)
    def test_rejected_facebook_preflight(self):
        self.db.executemany('insert into settings values(?,?)',[('token',b'fixture'),('facebook_rejected_token',b'fixture')])
        self.assertIn('重新連接',preflight(self.db,['Facebook']))
        self.assertEqual(preflight(self.db,['X']),'')
    def test_meta_oauth_error_on_http400(self):
        response=Mock(status_code=400)
        response.json.return_value={'error':{'code':190}}
        with patch.object(meta.requests,'request',return_value=response),self.assertRaises(meta.MetaAuthorizationError):
            meta.api(meta.GRAPH+'me','fixture')
    def test_unknown_is_not_success(self):
        for value in ['已開始，重試前需核對','待核對','尚未送出','已取得 Facebook 影片 ID','已處理']:
            self.assertFalse(acknowledged('YouTube',value))
        self.assertTrue(acknowledged('X','X · 平台已回覆送出'))
        for state in ['平台已回覆送出','已送出公開發布，待處理','審核中','私人','待核對']:
            self.assertFalse(acknowledged('TikTok',state))
        for state in ['已人工核對公開','TikTok Studio 已核對公開']:
            self.assertTrue(acknowledged('TikTok',state))

if __name__=='__main__':unittest.main()
