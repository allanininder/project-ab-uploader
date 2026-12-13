"""Exercise the real extension transport in a fresh profile, without platform traffic."""
import json
import sys
import sqlite3
import tempfile
import threading
from io import BytesIO
from pathlib import Path
from qa_fixtures import EP
from unittest.mock import patch

import desk
import oneclick


def browser_test():
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        extension=root/"extension"
        extension.mkdir()
        (extension/"manifest.json").write_text(json.dumps(dict(
            name="Project.AB QA",version="1.0",manifest_version=3,permissions=["storage","scripting"],
            background={"service_worker":"worker.js"})),encoding="utf8")
        (extension/"worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});",encoding="utf8")
        ep=EP[22].copy()
        video=root/"fixture.mp4"
        video.write_bytes(b"one-click test video")
        ep["size"]=video.stat().st_size
        database=root/"qa.db"
        with sqlite3.connect(database) as db:
            desk.setup(db)
        opened=threading.Event()
        url=[]
        def launch(address):
            url.append(address)
            opened.set()
        with sync_playwright() as pw:
            executable=next((Path.home()/"AppData/Local/ms-playwright").glob("chromium-*/chrome-win64/chrome.exe"))
            context=pw.chromium.launch_persistent_context(str(root/"profile"),executable_path=str(executable),
                headless=True,args=[f"--disable-extensions-except={extension}",f"--load-extension={extension}"])
            try:
                context.route("https://**/*", lambda route: route.abort())
                worker=next(iter(context.service_workers),None) or context.wait_for_event("serviceworker")
                origin=worker.url.rsplit("/",1)[0]
                run=oneclick.WebRun(database,ep,video,list(oneclick.WEB),True)
                errors=[]
                def serve():
                    try:run.serve(launch)
                    except Exception as exc:errors.append(exc)
                with patch.object(oneclick,"ORIGIN",origin),patch.object(oneclick,"extension_folder",return_value=extension):
                    thread=threading.Thread(target=serve,daemon=True)
                    thread.start()
                    assert opened.wait(4)
                    fixtures={f"{ep['episode']}/{s}"+("/project.alicebella" if s=="Instagram" else ""):{"state":"已送出","tiktokPublic":s=="TikTok","message":"https://example.invalid/receipt"} for s in oneclick.WEB}
                    worker.evaluate("records=>chrome.storage.local.set(records)",fixtures)
                    page=context.new_page()
                    with page.expect_event("close", timeout=12000):
                        page.goto(url[0], wait_until="commit")
                    thread.join(3)
                    assert not errors and not thread.is_alive(), errors
                    assert run.results == {"X":"平台已回覆送出", "TikTok":"TikTok Studio 已核對公開"}, run.results
                    with sqlite3.connect(database) as db:
                        assert db.execute("select count(*) from progress where n=?",(ep["episode"],)).fetchone()[0]==2
                    db.close()
            finally:
                context.close()
        # A second attempt at the same web station cannot reacquire the reservation.
        run=oneclick.WebRun(database,EP[20],video,["X"],True)
        run.event("start",{})
        assert run.event("claim",{"site":"X"})=={"claimed":True}
        interrupted=oneclick.WebRun(database,EP[20],video,["X"],True)
        interrupted.event("start",{})
        assert interrupted.event("claim",{"site":"X"})=={"claimed":False}
    print("Browser handshake, two station receipts, database persistence and interrupted-run duplicate protection passed")


def offline_test():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        database=root/"qa.db"
        with sqlite3.connect(database) as db:
            desk.setup(db)
        video=root/"fixture.mp4"
        video.write_bytes(b"demo")
        ep=EP[22].copy()
        ep["size"]=4
        sent=[]
        def ui(run, open_edge):
            assert run.event("start",{})["episode"]==ep
            if run.job["reconcileOnly"]:
                assert run.job["sites"] == ["TikTok"]
                run.event("result", dict(site="TikTok", state="待核對 · 登入", link=""))
                run.event("done", {})
                return
            for site in run.job["sites"]:
                assert run.event("claim",dict(site=site))["claimed"]
                state="待核對 · 登入" if site=="TikTok" else "平台已回覆送出"
                run.event("result",dict(site=site,state=state,link=""))
                sent.append(site)
            run.event("done",{})
        def direct(db, episode, path, sites, options):
            assert options["ai"] and episode==ep and path==video
            site=sites[0]
            db.execute("insert into progress values(?,?,?,?)",(episode["episode"],site,"待處理","receipt"))
            db.commit()
            sent.append(site)
            return site+" · 待處理"
        with patch.object(oneclick.WebRun,"serve",ui),patch.object(oneclick,"batch",direct):
            message=oneclick.publish_episode(database,ep,video,True,None)
            assert set(sent)==set(oneclick.SITES) and len(sent)==4
            assert "TikTok · 待核對 · 登入" in message
            assert oneclick.publish_episode(database,ep,video,True,None)==message and len(sent)==4
            assert "歷史" in oneclick.publish_episode(database,EP[18],video,True,None)
        partial=oneclick.WebRun(database,EP[20],video,["X"],True)
        partial.event("start",{})
        assert partial.event("claim",{"site":"X"})["claimed"]
        retry=oneclick.WebRun(database,EP[20],video,["X"],True)
        retry.event("start",{})
        assert not retry.event("claim",{"site":"X"})["claimed"]
        run=oneclick.WebRun(database,EP[21],video,["X"],True)
        class Socket:
            def __init__(self,data):self.data=data;self.response=b""
            def makefile(self,*_):return BytesIO(self.data)
            def sendall(self,data):self.response+=bytes(data)
        class Server:
            server_port=48393
            def __init__(self,address,handler):self.handler=handler
            def __enter__(self):return self
            def __exit__(self,*_):pass
            def send(self,method,route,body=None,origin=oneclick.ORIGIN):
                data=json.dumps(body or {}).encode()
                wire=(f"{method} /{run.ticket}/{route} HTTP/1.0\r\nHost: 127.0.0.1:{self.server_port}\r\n"
                      f"Origin: {origin}\r\nContent-Length: {len(data)}\r\n\r\n").encode()+data
                sock=Socket(wire)
                self.handler(sock,("127.0.0.1",42),self)
                return sock.response
            def handle_request(self):
                assert b"403" in self.send("POST","start",origin="https://example.com").splitlines()[0]
                assert b"200" in self.send("POST","start").splitlines()[0]
                assert self.send("GET","media").endswith(video.read_bytes())
                assert b'"claimed": true' in self.send("POST","claim",dict(site="X"))
                assert b"200" in self.send("POST","result",dict(site="X",state="待核對")).splitlines()[0]
                assert b"200" in self.send("POST","done").splitlines()[0]
        with patch.object(oneclick,"ThreadingHTTPServer",Server),patch.object(oneclick,"extension_folder",return_value=root):
            run.serve(lambda address:None)
        assert run.finished.is_set() and (root/"ab-oneclick.html").is_file()
        # Busy browser, lost response, and a delayed callback after a verified retry.
        def new_run():
            job=oneclick.WebRun(database,EP[40],video,["X"],True)
            job.event("start",{})
            return job
        blocked=new_run()
        body={"site":"X","state":"尚未開始 · 面板忙碌"}
        assert blocked.event("defer",body)==blocked.event("defer",body)
        blocked.event("done",{})
        assert not db.execute("select 1 from progress where n=41").fetchone()
        stale=new_run()
        assert stale.event("claim",{"site":"X"})["claimed"]
        # User checked the account and explicitly released the old attempt.
        with db:db.execute("delete from progress where n=41")
        active=new_run()
        assert active.event("claim",{"site":"X"})["claimed"]
        assert stale.event("result",dict(site="X",state="舊工作回覆"))["state"]==oneclick.CHECK
        with db:db.execute("update progress set state='已人工核對公開',id='verified' where n=41")
        late={"site":"X","state":"舊回覆","link":""}
        assert active.event("result",late)==active.event("result",late)=={"state":"已人工核對公開"}
        assert db.execute("select id from progress where n=41").fetchone()==("verified",)
        with db:
            for site in oneclick.WEB:
                db.execute("insert into progress values(51,?,?,?)",(site,"待核對 · 另一個 Edge 發布面板正在執行",
                           "verified" if site=="Instagram" else ""))
        desk.setup(db)
        assert db.execute("select s from progress where n=51").fetchall()==[]
        db.close()
    print("Four-site dispatch, isolated site failure, durable results, legacy protection and interrupted-run deduplication passed")


if __name__=="__main__":
    browser_test() if "--browser" in sys.argv else offline_test()
