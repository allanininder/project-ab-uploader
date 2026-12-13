from pathlib import Path
from qa_fixtures import EP
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sqlite3, threading, urllib.request, urllib.parse
import accounts, transfers, desk, multi_ui
from tkinter import Tk
from types import SimpleNamespace
from contextlib import closing
from tkinter import ttk
import episode_queue
import oneclick
class R:
    def __init__(self,d=None,code=200,headers=None):self.d=d or {};self.status_code=code;self.headers=headers or {}
    def json(self):return self.d

def check_receipts(tmp, file):
    from meta import MetaAuthorizationError
    path = Path(tmp) / "receipts.db"
    with closing(sqlite3.connect(path)) as db, db:
        desk.setup(db)
        db.execute("insert into settings values('token',?)", (desk.win32crypt.CryptProtectData(b"test",None,None,None,None,0),))
        for i, (response, fragment, vid) in enumerate([
            ({"id": None}, "未回傳有效影片 ID", ""),
            ({"id": "   "}, "未回傳有效影片 ID", ""),
            ({"id": "abc", "status": None}, "可見性待核對", "abc"),
            ({"id": "def", "status": {"privacyStatus": "public","uploadStatus":"rejected"}}, "未完成：rejected", "def"),
            ({"id": "ghi", "status": {"privacyStatus":"private"}}, "可見性：private", "ghi"),
            ({"id": "jkl", "status": {"privacyStatus":"public"}}, "公開發布，待處理", "jkl")
        ]):
            e = EP[30+i]
            with patch("transfers.access", return_value="test"), patch("transfers.request", side_effect=[
                R(headers={"Location":"https://www.googleapis.com/session"}), R(response)]) as calls:
                transfers.batch(db,e,file,["YouTube"],{})
                state, stored = db.execute("select state,id from progress where n=? and s='YouTube'",(e["episode"],)).fetchone()
                assert fragment in state and stored == vid, (state, stored)
                assert "略過" in transfers.batch(db,e,file,["YouTube"],{}) and calls.call_count == 2
        start = {"video_id":123, "upload_url":"https://rupload.facebook.com/upload"}
        for i, (responses, fragment, vid) in enumerate([
            ([{"video_id":None}], "未回傳有效影片 ID", ""),
            ([start, {"success":"false"}], "已取得", "123"),
            ([start, {"success":True}, {"success":False}], "已取得", "123"),
            ([start, {"success":True}, {"success":True}], "待處理", "123")
        ]):
            e = EP[30+i]
            with patch("meta.api", side_effect=responses) as calls:
                transfers.batch(db,e,file,["Facebook"],{})
                state, stored = db.execute("select state,id from progress where n=? and s='Facebook'",(e["episode"],)).fetchone()
                assert fragment in state and stored == vid, (state, stored)
                assert "略過" in transfers.batch(db,e,file,["Facebook"],{}) and calls.call_count == len(responses)
        for i, (prefix, phase, expected_id) in enumerate([
            ([], "建立 Reel 時", ""),
            ([start], "傳送影片時", "123"),
            ([start, {"success":True}], "送出發布要求時", "123"),
        ]):
            e = EP[60+i]
            with patch("meta.api",side_effect=[*prefix,MetaAuthorizationError("HTTP 401")]) as calls:
                assert phase in transfers.batch(db,e,file,["Facebook"],{})
                state, vid = db.execute("select state,id from progress where n=? and s='Facebook'",(e["episode"],)).fetchone()
                assert phase in state and "401" in state and vid==expected_id
                assert "略過" in transfers.batch(db,e,file,["Facebook"],{}) and calls.call_count==len(prefix)+1
                if i==0:
                    from meta import save_verified_page_token
                    other=EP[70]
                    assert "尚未送出" in transfers.batch(db,other,file,["Facebook"],{})
                    assert calls.call_count==1
                    db.execute("insert into progress values(?, 'Facebook', ?, '123')",(other["episode"],state))
                    save_verified_page_token(db,desk.win32crypt.CryptProtectData(b"new",None,None,None,None,0))
                    assert db.execute("select id from progress where n=? and s='Facebook'",(e["episode"],)).fetchone() is None
                    assert db.execute("select id from progress where n=? and s='Facebook'",(other["episode"],)).fetchone()==("123",)

def check_disclosure(tmp, file):
    path = Path(tmp) / "disclosure.db"
    e = EP[40]
    n = e["episode"]
    with closing(sqlite3.connect(path)) as db, db:
        desk.setup(db)
        app = SimpleNamespace(db=db, current=lambda:e)
        app.setting = lambda k,d:desk.Desktop.setting(app,k,d)
        db.execute("insert into settings values(?,1)",(f"youtube_disclosure_{n}",))
        assert multi_ui.youtube_disclosure(db,n)
        with patch("desk.messagebox.askyesnocancel",return_value=False):
            desk.Desktop.change_disclosure(app)
        assert not desk.Desktop.disclose(app) and not multi_ui.youtube_disclosure(db,n)
        multi_ui.save_youtube_disclosure(db,n,True)
        assert not desk.Desktop.disclose(app)
        assert multi_ui.youtube_disclosure(db,n+1)
        for site in ("Facebook", *oneclick.WEB):
            db.execute("insert into progress values(?,?,?,?)",(n,site,"已核對","example"))
    with patch("oneclick.batch",return_value="YouTube · 測試") as adapter:
        oneclick.publish_episode(path,e,file,False,None,sites=["YouTube"])
        assert adapter.call_args.args[-1] == {"ai":True}
    with closing(sqlite3.connect(path)) as db, db:
        multi_ui.save_youtube_disclosure(db,n,False)
    with patch("oneclick.batch",return_value="YouTube · 測試") as adapter:
        oneclick.publish_episode(path,e,file,True,None,sites=["YouTube"])
        assert adapter.call_args.args[-1] == {"ai":False}

def check_queue_restart(app, file):
    episode = dict(EP[20], filename=file.name, size=file.stat().st_size)
    def immediate_thread(target, daemon):
        return SimpleNamespace(start=target)
    with patch("episode_queue.saved_name",return_value="Project.AB"), patch("episode_queue.filedialog.askdirectory",return_value=str(file.parent)), patch("episode_queue.messagebox.askyesno",return_value=True):
        episode_queue.open_queue(app,[episode])
        app.root.winfo_children()[-1].withdraw()
        window = app.root.winfo_children()[-1]
        frame = window.winfo_children()[0]
        buttons = {w.cget("text"):w for w in frame.winfo_children() if isinstance(w,ttk.Button)}
        launch = buttons["選擇影片資料夾並開始"]
        cancel = buttons["完成目前請求後停止"]
        log = next(w for w in frame.winfo_children() if isinstance(w,ttk.Treeview))
        def cancel_after_first(*args, **kwargs):
            cancel.invoke()
            return "平台已回覆送出"
        with patch("episode_queue.threading.Thread",side_effect=immediate_thread), patch("episode_queue.publish_episode",side_effect=cancel_after_first) as send:
            launch.invoke()
            assert send.call_count == 1 and launch.instate(["!disabled"])
            assert "未執行" in [log.set(row,"result") for row in log.get_children()]
            send.side_effect = None
            send.side_effect = lambda *args, sites, **kwargs: "TikTok Studio 已核對公開" if sites == ["TikTok"] else "平台已回覆送出"
            launch.invoke()
            assert send.call_count == 5 and len(log.get_children()) == 4
            assert all(episode_queue.acknowledged(log.set(row,"site"), log.set(row,"result")) for row in log.get_children())
        window.destroy()

def test():
    with TemporaryDirectory() as tmp:
        db=sqlite3.connect(":memory:");desk.setup(db)
        file=Path(tmp)/"test.mp4";file.write_bytes(b"a"*2000)
        check_receipts(tmp, file)
        check_disclosure(tmp, file)
        db.execute("insert into settings values('token',?)",(desk.win32crypt.CryptProtectData(b"example",None,None,None,None,0),))
        ep=EP[15];opts=dict(ai=True)
        events=[]
        def request(method,url,**kw):
            events.append(url)
            if "googleapis.com/upload" in url:
                assert kw["json"]["status"]=={"privacyStatus":"public","containsSyntheticMedia":True}
                return R(headers={"Location":"https://www.googleapis.com/session"})
            if url.endswith("session"):return R({"id":"y"})
            raise AssertionError(url)
        def fb(url,t,method,**kw):
            if kw.get("data",{}).get("upload_phase")=="start" if isinstance(kw.get("data"),dict) else False:return {"video_id":"123","upload_url":"https://rupload.facebook.com/upload"}
            if isinstance(kw.get("data"),dict) and kw["data"].get("upload_phase")=="finish":assert kw["data"]["video_state"]=="PUBLISHED"
            return {"success":True}
        with patch("transfers.request",request),patch("transfers.access",return_value="example"),patch("meta.api",fb):
            sites=["X", *transfers.UPLOAD, "TikTok"]
            result=transfers.batch(db,ep,file,sites,opts)
            assert "待手動發布（X 網頁）" in result and not any("api.x.com" in url for url in events)
            rows=dict(db.execute("select s,id from progress where n=16"))
            assert rows=={"Facebook":"123","YouTube":"y","TikTok":"","X":""},rows
            assert db.execute("select state from progress where n=16 and s='YouTube'").fetchone()==("YouTube 已接收影片，可見性待核對",)
            assert db.execute("select state from progress where s='TikTok' and n=16").fetchone()==(transfers.TIKTOK_PENDING,)
            assert not any("tiktok" in url for url in events)
            count=len(events);transfers.batch(db,ep,file,sites,opts);assert len(events)==count
            with patch.dict(transfers.UPLOAD,{"YouTube":lambda *a:(_ for _ in ()).throw(ValueError("測試失敗"))}):
                result=transfers.batch(db,EP[16],file,["YouTube","TikTok"],opts)
                assert "測試失敗" in result and db.execute("select id from progress where n=17 and s='TikTok'").fetchone()==("",)
            assert "略過" in transfers.batch(db,EP[14],file,["Facebook","YouTube"],opts)
        from io import BytesIO
        class CallbackServer:
            def __init__(self,addr,handler):self.handler=handler
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def handle_request(self):
                h=object.__new__(self.handler);h.path=callback[0];h.wfile=BytesIO()
                h.send_response=lambda *a:None;h.end_headers=lambda:None;h.do_GET()
        callback=[]
        for site in accounts.PROVIDERS:
            def browser(url):
                q=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query);assert q["code_challenge_method"]==["S256"]
                callback[:]=["/callback/?"+urllib.parse.urlencode(dict(state=q["state"][0],code="sample"))]
            def who(*a,**kw):return R({"items":[{"id":"UCBxQysztHMnV679hBRXOSIA","snippet":{"title":"Project.AB"}}],"data":{"username":"alicebella","user":{"display_name":"Project.AB"}}})
            with patch("accounts.HTTPServer",CallbackServer),patch("accounts.exchange",return_value={"access_token":"example","scope":"user.info.basic,video.publish","expires":9999999999}),patch("accounts.request",who):
                assert "已連接" in accounts.login(site,{"id":"test"},browser,db)
                assert accounts.access(db,site)=="example"
        desk.EP = EP
        root=Tk();root.withdraw();app=desk.Desktop(root,Path(tmp));check_queue_restart(app,file);multi_ui.upload_dialog(app);root.update_idletasks();root.destroy();app.db.close()
    print("Two upload adapters and TikTok Studio handoff, receipts, duplicate prevention, partial failures, legacy queue, three OAuth callbacks and GUI OK")
test()


