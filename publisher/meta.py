from urllib.parse import urlparse
import requests
PAGE="1387630351108185"
GRAPH="https://graph.facebook.com/v25.0/"
class MetaAuthorizationError(ValueError):
    pass

def save_verified_page_token(db, encrypted):
    with db:
        db.execute("replace into settings values('token',?)",(encrypted,))
        db.execute("delete from settings where k='facebook_rejected_token'")
        # Meta rejected the start request before allocating a video. Later phases
        # or missing acknowledgements must keep their duplicate protection.
        rejected = db.execute("""select n,s,state,id from progress where s='Facebook'
            and n>=20 and id='' and state like '建立 Reel 時授權失敗 · %'""").fetchall()
        if rejected:
            db.execute("create table if not exists attempts(n integer,s text,state text,id text)")
            db.executemany("insert into attempts values(?,?,?,?)",rejected)
            db.executemany("delete from progress where n=? and s=? and state=? and id=?",rejected)

def api(url,t,method="GET",**kw):
    host=urlparse(url)
    if host.scheme!="https" or host.netloc not in ("graph.facebook.com","rupload.facebook.com"):raise ValueError("Meta 上傳網址不符")
    headers=kw.pop("headers",{})
    headers["Authorization"]=("OAuth " if host.netloc=="rupload.facebook.com" else "Bearer ")+t
    r=requests.request(method,url,headers=headers,allow_redirects=False,timeout=(12,180),**kw)
    if not 200<=r.status_code<300:
        try:
            code = r.json().get('error',{}).get('code')
        except (ValueError,AttributeError,TypeError):
            code = None
        if r.status_code==401 or code in (190,102):
            raise MetaAuthorizationError(f"Facebook 回覆 HTTP {r.status_code}，請在「更多 → 平台帳號 → Facebook」重新連接 Project.AB 專頁")
        raise ValueError(f"Meta 回覆 HTTP {r.status_code}。請核對專頁權限及影片狀態。")
    return r.json()
