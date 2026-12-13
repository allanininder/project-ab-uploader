import base64
import hashlib
import json
import secrets
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlparse, parse_qs

import requests
import win32crypt

CALLBACK = "http://127.0.0.1:49736/callback/"
UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
PROVIDERS = {
    "YouTube": ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token", UPLOAD_SCOPE+" "+READ_SCOPE),
    "TikTok": ("https://www.tiktok.com/v2/auth/authorize/", "https://open.tiktokapis.com/v2/oauth/token/", "user.info.basic,video.publish"),
    "X": ("https://x.com/i/oauth2/authorize", "https://api.x.com/2/oauth2/token", "tweet.read users.read tweet.write media.write offline.access"),
}
def request(method, url, **kw):
    try:
        r=requests.request(method,url,timeout=(10,180),allow_redirects=False,**kw)
    except requests.RequestException:
        raise ValueError("網路中斷或逾時，請查看平台紀錄。") from None
    if not 200<=r.status_code<300:
        if urlparse(url).hostname in ("oauth2.googleapis.com","www.googleapis.com"):
            try:
                error = r.json()["error"]
                reason = error if isinstance(error,str) else error["errors"][0]["reason"]
            except (KeyError, IndexError, TypeError, ValueError):
                reason = ""
            if reason == "invalid_grant":
                raise ValueError("Google 授權已失效，請重新連接 Project.AB 的 YouTube 帳號")
            if isinstance(reason,str) and reason.isascii() and reason.replace("_","").isalnum() and len(reason)<65:
                raise ValueError(f"YouTube 回覆 HTTP {r.status_code}（{reason}）")
        raise ValueError(f"平台回覆 HTTP {r.status_code}，請核對授權、額度與應用程式設定。")
    return r

def seal(data):
    return win32crypt.CryptProtectData(json.dumps(data).encode(),None,None,None,None,0)
def load(db,site):
    row=db.execute("select v from settings where k=?",("oauth/"+site,)).fetchone()
    if row:return json.loads(win32crypt.CryptUnprotectData(row[0],None,None,None,0)[1])
def save(db,site,data):
    db.execute("replace into settings values(?,?)",("oauth/"+site,seal(data)));db.commit()
def exchange(site,client,fields):
    key="client_key" if site=="TikTok" else "client_id"
    fields={**fields,key:client["id"]}
    if client.get("secret"):fields["client_secret"]=client["secret"]
    data=request("POST",PROVIDERS[site][1],data=fields).json()
    if not data.get("access_token"):raise ValueError("授權未成功，請核對應用程式設定。")
    data["expires"]=time.time()+int(data.get("expires_in",3600))
    return data
def bearer(t):return {"Authorization":"Bearer "+t}
def login(site,client,open_edge,db):
    state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(64)
    digest=hashlib.sha256(verifier.encode())
    challenge=digest.hexdigest() if site=="TikTok" else base64.urlsafe_b64encode(digest.digest()).decode().rstrip("=")
    result={}
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            url=urlparse(self.path);p=parse_qs(url.query)
            valid=url.path=="/callback/" and p.get("state")==[state]
            if valid:result.update(code=p.get("code",[""])[0])
            self.send_response(200 if valid else 400);self.end_headers()
            self.wfile.write(b"Return to Project.AB Desktop." if valid else b"Invalid callback.")
    with HTTPServer(("127.0.0.1",49736),Callback) as server:
        server.timeout=1
        q={"client_key" if site=="TikTok" else "client_id":client["id"],"scope":PROVIDERS[site][2],"state":state,"response_type":"code","redirect_uri":CALLBACK,"code_challenge":challenge,"code_challenge_method":"S256"}
        if site=="YouTube":q.update(prompt="consent",access_type="offline")
        open_edge(PROVIDERS[site][0]+"?"+urlencode(q))
        deadline=time.monotonic()+180
        while not result and time.monotonic()<deadline:server.handle_request()
    if not result.get("code"):raise ValueError("帳號未完成授權。")
    tokens=exchange(site,client,dict(grant_type="authorization_code",code=result["code"],code_verifier=verifier,redirect_uri=CALLBACK))
    t=tokens["access_token"];headers=bearer(t)
    if site=="YouTube":
        items=request("GET","https://www.googleapis.com/youtube/v3/channels",headers=headers,params={"part":"snippet","mine":"true"}).json()["items"]
        target=next((i for i in items if i["id"]=="UCBxQysztHMnV679hBRXOSIA"),None)
        if not target:raise ValueError("登入的 YouTube 頻道與 Project.AB 不符。")
        name=target["snippet"]["title"]
    elif site=="X":
        name="@"+request("GET","https://api.x.com/2/users/me",headers=headers).json()["data"]["username"]
    else:
        info=request("GET","https://open.tiktokapis.com/v2/user/info/",headers=headers,params={"fields":"display_name,open_id"}).json()
        name=info["data"]["user"]["display_name"]
        if "video.publish" not in tokens.get("scope","").split(","):raise ValueError("TikTok 未授予 video.publish。")
    save(db,site,dict(client=client,tokens=tokens,name=name))
    return site+" 已連接 "+name
def access(db,site):
    data=load(db,site)
    if not data:raise ValueError("請先連接帳號")
    tokens=data["tokens"]
    if tokens["expires"]<time.time()+90:
        old=tokens.get("refresh_token")
        if not old:raise ValueError("授權已過期，請重新連接帳號")
        new=exchange(site,data["client"],dict(grant_type="refresh_token",refresh_token=old))
        new.setdefault("refresh_token",old);data["tokens"]=new;save(db,site,data);tokens=new
    if site == "TikTok" and "video.publish" not in tokens.get("scope","").split(","):
        raise ValueError("TikTok 需要 Direct Post 權限，請重新授權 video.publish")
    return tokens["access_token"]

