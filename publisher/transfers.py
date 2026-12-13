import sqlite3
from urllib.parse import urlsplit
import win32crypt
from accounts import access, bearer, request
from publish_text import validate

def youtube_disclosure(db, episode, default=True):
    for key in (f"youtube_disclosure_{episode}", f"oneclick_disclose_{episode}"):
        row = db.execute("select v from settings where k=?", (key,)).fetchone()
        if row is not None:
            return str(row[0]) != "0"
    return default

def save_youtube_disclosure(db, episode, required):
    db.execute("insert or replace into settings(k,v) values(?,?)",
               (f"youtube_disclosure_{episode}", str(int(required))))

def upload_url(url,domain):
    u=urlsplit(url)
    if u.scheme!="https" or u.username or u.password or not (u.hostname==domain or (u.hostname or "").endswith("."+domain)):
        raise ValueError("平台提供的上傳網址不符")
    return url
def youtube(t,e,path,opts,receipt):
    size=path.stat().st_size
    status = {"privacyStatus": "public"}
    if opts.get("ai"):
        status["containsSyntheticMedia"] = True
    metadata = {"snippet": {"title": e["title"], "description": e["caption"], "categoryId": "27"}, "status": status}
    init=request("POST","https://www.googleapis.com/upload/youtube/v3/videos",params={"uploadType":"resumable","part":"snippet,status"},headers={**bearer(t),"X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"video/mp4"},json=metadata)
    url=upload_url(init.headers["Location"],"googleapis.com")
    with path.open("rb") as f:
        data=request("PUT",url,headers={"Content-Type":"video/mp4"},data=f).json()
    vid = data.get("id") if isinstance(data, dict) else None
    if not isinstance(vid, str) or not vid.strip():
        raise ValueError("YouTube 未回傳有效影片 ID，請先到 Studio 核對")
    status = data.get("status")
    status = status if isinstance(status, dict) else {}
    privacy = status.get("privacyStatus")
    if status.get("uploadStatus") in ("failed", "rejected", "deleted"):
        state = "YouTube 回報上傳未完成：" + status["uploadStatus"]
    elif privacy == "public":
        state = "已送出公開發布，待處理"
    elif isinstance(privacy, str) and privacy:
        state = "YouTube 回報可見性：" + privacy
    else:
        state = "YouTube 已接收影片，可見性待核對"
    receipt(state, vid.strip())
def facebook(t,e,path,opts,receipt):
    from meta import api, GRAPH, PAGE, MetaAuthorizationError
    endpoint=GRAPH+PAGE+"/video_reels"
    def phase(stage, vid, url, **kwargs):
        try:
            return api(url,t,"POST",**kwargs)
        except MetaAuthorizationError as exc:
            state = f"{stage}授權失敗 · {exc}"
            receipt(state, vid)
            raise ValueError(state) from exc
    data=phase("建立 Reel 時", "", endpoint, data={"upload_phase":"start"})
    raw_id = data.get("video_id") if isinstance(data, dict) else None
    if not isinstance(raw_id, (str, int)) or not str(raw_id).isascii() or not str(raw_id).isdigit():
        raise ValueError("Facebook 未回傳有效影片 ID，請先到專頁核對")
    vid = str(raw_id)
    receipt("已取得 Facebook 影片 ID", vid)
    with path.open("rb") as f:
        reply=phase("傳送影片時",vid,data["upload_url"],headers={"Content-Type":"application/octet-stream","offset":"0","file_size":str(path.stat().st_size)},data=f)
    if not isinstance(reply, dict) or reply.get("success") is not True:raise ValueError("Meta 尚未確認接收影片")
    result=phase("送出發布要求時",vid,endpoint,data={"upload_phase":"finish","video_id":vid,"video_state":"PUBLISHED","title":e["title"],"description":e["caption"]})
    if not isinstance(result, dict) or result.get("success") is not True:raise ValueError("Meta 尚未確認 Reel 發布，請核對已保存的影片 ID")
    receipt("Facebook 已接收 Reel 發布要求，待處理",vid)
UPLOAD={"Facebook":facebook,"YouTube":youtube}
TIKTOK_PENDING = "待手動發布（TikTok Studio）"

def batch(db,e,path,sites,opts):
    lines=[];n=e["episode"]
    for site in sites:
        if site not in ("TikTok","X") and site not in UPLOAD:
            lines.append(site+" · 已停用，略過發布")
            continue
        def receipt(state,identifier):
            with db:
                db.execute("update progress set state=?,id=? where n=? and s=?",(state,str(identifier),n,site))
                if site == "YouTube" and state == "已送出公開發布，待處理":
                    db.execute("insert or replace into settings values(?,?)", (f"youtube_comments_pending_{n}", identifier))
                if site=="Facebook" and not identifier and state.startswith("建立 Reel 時授權失敗"):
                    db.execute("""insert or replace into settings(k,v)
                        select 'facebook_rejected_token',v from settings where k='token' and v=?""",(row[0],))
        try:
            if n<=15 and not opts.get("verified",False):
                lines.append(site+" · 舊紀錄待核對，已略過");continue
            if db.execute("select 1 from progress where n=? and s=?",(n,site)).fetchone():
                lines.append(site+" · 已有紀錄，已略過");continue
            validate(e,site)
            if site in ("TikTok","X"):
                pending = TIKTOK_PENDING if site=="TikTok" else "待手動發布（X 網頁）"
                db.execute("insert or ignore into progress values(?,?,?,?)", (n,site,pending,""))
                db.commit()
                state = db.execute("select state from progress where n=? and s=?", (n,site)).fetchone()[0]
                lines.append(site+" · "+state)
                continue
            if site=="Facebook":
                row=db.execute("select v from settings where k='token'").fetchone()
                if not row:raise ValueError("請先連接專頁")
                if db.execute("select 1 from settings where k='facebook_rejected_token' and v=?",row).fetchone():
                    raise ValueError("Facebook 專頁需要重新授權，本集尚未送出")
                token=win32crypt.CryptUnprotectData(row[0],None,None,None,0)[1].decode()
            else:token=access(db,site)
            inserted=db.execute("insert or ignore into progress values(?,?,?,?)",(n,site,"已開始，重試前需核對","")).rowcount;db.commit()
            if not inserted:
                lines.append(site+" · 已有其他工作，已略過");continue
            UPLOAD[site](token,e,path,opts,receipt)
            lines.append(site+" · "+db.execute("select state from progress where n=? and s=?",(n,site)).fetchone()[0])
        except Exception as exc:
            reason = str(exc) if isinstance(exc,ValueError) else '未取得完整回執，請核對後重試（'+type(exc).__name__+'）'
            with db:
                db.execute("""update progress set state=? where n=? and s=?
                    and state='已開始，重試前需核對' and id=''""",
                    ('結果待核對 · '+reason,n,site))
            lines.append(site+" · "+reason)
    return "\n".join(lines)

