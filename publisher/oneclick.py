import json
import os
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from transfers import batch, youtube_disclosure
from publish_text import validate
from queue_health import acknowledged

WEB = ("TikTok", "X")
DIRECT = ("YouTube", "Facebook")
SITES = (*DIRECT, *WEB)
EXT_ID = "lkalfnjondgekoapmijmjhicbpbnmioi"
ORIGIN = "chrome-extension://" + EXT_ID
CHECK = "已交給 Edge，重試前需核對"
X_RESULT_GRACE = 20
EDGE_MUTEX = r"Local\ProjectABEdgePublication"
COMMENT_RESULTS = {"留言已開啟", "兒童專屬，YouTube 停用留言", "私人影片，YouTube 停用留言"}
X_PHASES = {
    "claimed": "Edge 已接手",
    "media": "讀取影片原檔",
    "composer": "開啟 X 編輯器",
    "preview": "準備草稿與影片預覽",
    "submit": "進入發布步驟，等待 X 回覆",
}
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "oneclick_assets"


def extension_folder():
    profile = Path.home() / "AppData/Local/Microsoft/Edge/User Data/Default"
    for filename in ("Secure Preferences", "Preferences"):
        p = profile / filename
        if not p.is_file():
            continue
        ext = json.loads(p.read_text("utf8")).get("extensions", {}).get("settings", {}).get(EXT_ID, {})
        if ext.get("disable_reasons") or ext.get("state") == 0:
            raise ValueError("請在 Edge 啟用 Project AB 擴充功能")
        folder = Path(ext.get("path", ""))
        if folder.is_absolute() and (folder / "manifest.json").is_file():
            manifest = json.loads((folder / "manifest.json").read_text("utf-8-sig"))
            if manifest.get("version") == "0.3.28" and manifest.get("name") == "Project AB · Edge 上傳器":
                return folder
    raise ValueError("Edge Default 找不到 Project AB 0.3.28 網頁發布元件")


def put_file(path, data):
    if path.is_file() and path.read_bytes() == data:
        return
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


class WebRun:
    def __init__(self, db_path, episode, video, sites, disclose, pending=None, youtube_comment_id=None):
        comment_job = youtube_comment_id is not None
        if comment_job:
            if sites != ["YouTube"] or not re.fullmatch(r"[A-Za-z0-9_-]{11}", youtube_comment_id):
                raise ValueError("無效的 YouTube 影片 ID")
        elif not sites or any(site not in WEB for site in sites):
            raise ValueError('此版本網頁發布僅支援 TikTok、X，不包含 IG')
        self.db_path, self.video = db_path, video
        self.job = dict(episode=episode, sites=sites, disclose=disclose)
        self.youtube_comment_id = youtube_comment_id
        if comment_job:
            self.job["youtubeCommentId"] = youtube_comment_id
        self.pending = pending
        self.job["reconcileOnly"] = pending is not None
        self.job["retryBeforeSubmit"] = bool(
            sites == ["TikTok"] and pending and not pending[1] and pending[0].endswith("已停在發布前")
        )
        self.ticket = secrets.token_urlsafe(32)
        self.started = False
        self.finished = threading.Event()
        self.results = {}
        self.x_result_at = None
        self.claimed = set()
        self.lock = threading.Lock()

    def recover_timeout(self):
        if self.job["sites"] != ["X"]:
            return False
        n = self.job["episode"]["episode"]
        with self.lock, closing(sqlite3.connect(self.db_path)) as db, db:
            row = db.execute("select state from progress where n=? and s='X'", (n,)).fetchone()
            if row and acknowledged("X", row[0]):
                self.results["X"] = row[0]
            if "X" in self.results:
                return True

            owner = f"oneclick_owner_{n}_X"
            phase_key = f"oneclick_phase_{n}_X"
            phase = db.execute("select v from settings where k=?", (phase_key,)).fetchone()
            if "X" in self.claimed:
                label = X_PHASES.get(phase[0] if phase else "claimed", X_PHASES["claimed"])
                state = f"待核對 · Edge 連線逾時（最後階段：{label}）"
                db.execute("""update progress set state=? where n=? and s='X' and state=?
                              and exists(select 1 from settings where k=? and v=?)""",
                           (state, n, CHECK, owner, self.ticket))
                if db.execute("delete from settings where k=? and v=?", (owner, self.ticket)).rowcount:
                    db.execute("delete from settings where k=?", (phase_key,))
            else:
                label = "Edge 尚未接手本集" if self.started else "等待 Edge 連線"
                state = f"尚未開始 · Edge 連線逾時（最後階段：{label}）"
            self.results["X"] = state
            return True

    def event(self, action, body):
        with self.lock:
            if action == "start" and not self.started:
                self.started = True
                return self.job
            if not self.started or self.finished.is_set():
                raise ValueError()
            if action == "done" and len(self.results) == len(self.job["sites"]):
                self.finished.set()
                return {}
            site = body.get("site")
            if site not in self.job["sites"]:
                raise ValueError()
            if self.youtube_comment_id is not None:
                if action != "result":
                    raise ValueError()
                state = self.results.setdefault(site, str(body.get("state", ""))[:240] or "留言狀態待核對")
                return {"state": state}
            if action == "diagnostic" and site == "TikTok":
                diagnostic_path = self.db_path.parent / 'tiktok-diagnostics.jsonl'
                with diagnostic_path.open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps(dict(at=time.time(), episode=self.job['episode']['episode'], **body), ensure_ascii=False) + '\n')
                return {}
            if site in self.results:
                if action in ("defer", "result"):
                    link = str(body.get("link", ""))[:400]
                    if (action == "result" and site == "X" and acknowledged(site, self.results[site])
                            and body.get("state") == self.results[site]
                            and urlsplit(link).scheme == "https" and urlsplit(link).hostname == "x.com"):
                        with closing(sqlite3.connect(self.db_path)) as db, db:
                            db.execute("update progress set id=? where n=? and s=? and state=? and id=''",
                                       (link, self.job["episode"]["episode"], site, self.results[site]))
                    return {"state": self.results[site]}
                raise ValueError()
            key = (self.job["episode"]["episode"], site)
            owner = f"oneclick_owner_{key[0]}_{site}"
            phase_key = f"oneclick_phase_{key[0]}_{site}"
            with closing(sqlite3.connect(self.db_path)) as db, db:
                if action == "claim":
                    if site in self.claimed:
                        raise ValueError()
                    if self.pending is not None:
                        count = 0
                        if site == "TikTok" and self.job["retryBeforeSubmit"]:
                            count = db.execute(
                                "update progress set state=? where n=? and s=? and state=? and id=?",
                                (CHECK, *key, *self.pending),
                            ).rowcount
                    else:
                        count = db.execute("insert or ignore into progress values(?,?,?,'')", (*key, CHECK)).rowcount
                    if count:
                        db.execute("insert or replace into settings values(?,?)", (owner,self.ticket))
                        if site == "X":
                            db.execute("insert or replace into settings values(?,?)", (phase_key, "claimed"))
                        self.claimed.add(site)
                        db.execute("delete from settings where k=?", (f"oneclick_retry_{key[0]}_{site}",))
                    else:
                        self.results[site] = db.execute("select state from progress where n=? and s=?",key).fetchone()[0]
                    return {"claimed": bool(count)}
                if action == "stage":
                    phase = body.get("phase")
                    if site != "X" or site not in self.claimed or not isinstance(phase, str) or phase not in X_PHASES:
                        raise ValueError()
                    saved = db.execute("""update settings set v=? where k=?
                                         and exists(select 1 from settings where k=? and v=?)""",
                                       (phase, phase_key, owner, self.ticket)).rowcount
                    if not saved:
                        raise ValueError()
                    return {}
                if action not in ("defer","result"):
                    raise ValueError()
                state = str(body.get("state", ""))[:240] or "待核對"
                if action == "defer":
                    row=db.execute("select state from progress where n=? and s=?",key).fetchone()
                    self.results[site] = row[0] if row else state
                    return {"state":self.results[site]}
                link = str(body.get("link", ""))[:400]
                domain = {"Instagram":"www.instagram.com","TikTok":"www.tiktok.com","X":"x.com"}[site]
                if urlsplit(link).scheme != "https" or urlsplit(link).hostname != domain:
                    link = ""
                if site in self.claimed:
                    updated = db.execute("""update progress set state=?,id=? where n=? and s=? and state=?
                                  and exists(select 1 from settings where k=? and v=?)""",
                               (state,link,*key,CHECK,owner,self.ticket)).rowcount
                    if updated and site == "X":
                        db.execute("delete from settings where k=?", (phase_key,))
                    db.execute("delete from settings where k=? and v=?", (owner,self.ticket))
                elif site == "X" and self.pending is not None:
                    if state == "平台已回覆送出" and re.fullmatch(r"https://x[.]com/projectab_twins/status/[0-9]+", link, re.I):
                        db.execute("update progress set state=?,id=? where n=? and s=? and state=? and id=?",
                                   (state, link, *key, *self.pending))
                elif site == "TikTok" and self.pending is not None:
                    if link and state in ("TikTok Studio 已核對公開", "審核中", "私人"):
                        db.execute(
                            "update progress set state=?,id=? where n=? and s=? and state=? and id=?",
                            (state, link, *key, *self.pending),
                        )
                else:
                    db.execute("insert or ignore into progress values(?,?,?,?)", (*key,state,link))
                row=db.execute("select state from progress where n=? and s=?",key).fetchone()
                self.results[site] = row[0] if row else "已解除舊工作，待重試"
                if self.job["sites"] == ["X"] and acknowledged(site, self.results[site]):
                    self.x_result_at = time.monotonic()
                return {"state":self.results[site]}

    def serve(self, open_edge):
        folder = extension_folder()
        for name in ("ab-oneclick-core.js","ab-oneclick-forms.js","ab-oneclick-runner.js","ab-oneclick.html"):
            put_file(folder / name, (ASSETS / name).read_bytes())
        run = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def route(self):
                if self.headers.get("Origin") != ORIGIN or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                    return ""
                prefix = "/" + run.ticket + "/"
                return self.path[len(prefix):] if self.path.startswith(prefix) else ""

            def headers_for(self, status, size, mime):
                self.send_response(status)
                self.send_header("Access-Control-Allow-Origin", ORIGIN)
                self.send_header("Access-Control-Allow-Private-Network","true")
                self.send_header("Access-Control-Allow-Methods","POST, GET, OPTIONS")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(size))
                self.end_headers()

            def do_OPTIONS(self):
                self.headers_for(204 if self.route() else 403, 0, "text/plain")

            def do_GET(self):
                if self.route() != "media" or not run.started or run.finished.is_set():
                    return self.send_error(403)
                with run.video.open("rb") as media:
                    self.headers_for(200,os.fstat(media.fileno()).st_size,"video/mp4")
                    shutil.copyfileobj(media,self.wfile)

            def do_POST(self):
                action = self.route()
                if not action:
                    return self.send_error(403)
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 <= size <= 4096:
                        raise ValueError()
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body,dict):
                        raise ValueError()
                    data=json.dumps(run.event(action,body),ensure_ascii=False).encode()
                except (ValueError, TypeError):
                    return self.send_error(409)
                self.headers_for(200,len(data),"application/json")
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.timeout = .4
            with sqlite3.connect(self.db_path) as db:
                self.job["verifiedRetry"]=[s for s in self.job["sites"] if db.execute(
                    "select 1 from settings where k=?",(f"oneclick_retry_{self.job['episode']['episode']}_{s}",)).fetchone()]
            job = dict(ticket=self.ticket,port=server.server_port,expires=int((time.time()+90)*1000))
            put_file(folder/"ab-oneclick-job.json", json.dumps(job).encode())
            open_edge(ORIGIN+"/ab-oneclick.html#"+self.ticket)
            start = time.monotonic()
            while not self.finished.is_set():
                now = time.monotonic()
                result_grace_expired = self.x_result_at is not None and now - self.x_result_at >= X_RESULT_GRACE
                timeout = 120 if self.youtube_comment_id is not None else 1800
                if result_grace_expired or now - start > (timeout if self.started else 60):
                    if self.recover_timeout():
                        self.finished.set()
                        break
                    raise ValueError("Edge 連線逾時，請查看分頁及各站紀錄")
                server.handle_request()


def confirm_uploaded_youtube_comments(db_path, episode, open_edge, stop, progress):
    """Handle a saved upload receipt independently of upload retries."""
    import win32api
    import win32event

    n = episode["episode"]
    key = f"youtube_comments_pending_{n}"
    with closing(sqlite3.connect(db_path)) as db:
        row = db.execute("""select p.id from progress p join settings s on s.v = p.id
                           where p.n=? and p.s='YouTube' and s.k=?""", (n, key)).fetchone()
    if not row or stop.is_set():
        return
    video_id = row[0]
    progress(f"YouTube 第 {n:03} 集 · 核對 Studio 留言")
    mutex = win32event.CreateMutex(None, False, EDGE_MUTEX)
    acquired = False
    state = "留言待核對 · Edge 發布器忙碌或工作已停止"
    try:
        for _ in range(60):
            if stop.is_set():
                break
            acquired = win32event.WaitForSingleObject(mutex, 500) != win32event.WAIT_TIMEOUT
            if acquired:
                run = WebRun(db_path, episode, None, ["YouTube"], False, youtube_comment_id=video_id)
                run.serve(open_edge)
                state = run.results.get("YouTube", "留言待核對 · Studio 未回覆")
                break
    except (OSError, ValueError) as error:
        state = f"留言待核對 · {error}"
    finally:
        if acquired:
            win32event.ReleaseMutex(mutex)
        win32api.CloseHandle(mutex)
    if state in COMMENT_RESULTS:
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("delete from settings where k=? and v=?", (key, video_id))
    progress(f"YouTube 第 {n:03} 集 · {state}")

def publish_episode(db_path, episode, video, disclose, open_edge, sites=None, stop=None, progress=lambda text: None):
    stop = stop or threading.Event()
    selected = list(SITES if sites is None else sites)
    if any(site not in SITES for site in selected):
        raise ValueError("未知平台")
    n = episode["episode"]
    with closing(sqlite3.connect(db_path)) as db, db:
        previous = {site: (state, link) for site, state, link in
                    db.execute("select s,state,id from progress where n=?", (n,))}
    if n <= 19:
        return "第 001 至 019 集已有歷史發文，請從「更多」逐站核對。"
    results = {site: row[0] for site, row in previous.items()}
    for site in selected:
        if stop.is_set():
            results.setdefault(site, "未執行 · 已停止")
            continue
        progress(site + " · 核對紀錄與影片")
        pending = previous.get(site)
        if pending and (site not in WEB or acknowledged(site, pending[0])):
            continue
        try:
            validate(episode, site)
            if site in WEB:
                run = WebRun(db_path, episode, video, [site], disclose, pending=pending)
                run.serve(open_edge)
                results[site] = run.results.get(site, "待核對")
            else:
                with closing(sqlite3.connect(db_path)) as db:
                    ai = youtube_disclosure(db, n, disclose) if site == "YouTube" else disclose
                    results[site] = batch(db,episode,video,[site],{"ai":ai}).removeprefix(site+" · ")
                if site == "YouTube":
                    confirm_uploaded_youtube_comments(db_path, episode, open_edge, stop, progress)
        except Exception as exc:
            results[site] = "待核對 · " + str(exc)
    return "\n".join(f"{s} · {results.get(s,'待核對')}" for s in selected)
