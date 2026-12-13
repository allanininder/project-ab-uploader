import json
import sqlite3
from pathlib import Path
from tkinter import BooleanVar, Toplevel, ttk, filedialog, messagebox
from accounts import load, login
from transfers import batch, youtube_disclosure, save_youtube_disclosure

def panel(app, title):
    w=Toplevel(app.root);w.title(title);w.transient(app.root);w.grab_set()
    frame=ttk.Frame(w,padding=18);frame.pack(fill="both",expand=True)
    return w,frame
def saved_name(app,site):
    if site=="Facebook":return "Project.AB" if app.setting("token") else ""
    account=load(app.db,site)
    return account["name"] if account else ""
def connections(app,open_edge):
    w,f=panel(app,"平台帳號")
    ttk.Label(f,text="平台帳號",font=("Microsoft JhengHei UI",16,"bold")).grid(row=0,column=0,sticky="w")
    def start(site):
        w.destroy()
        if site=="TikTok":app.tiktok_studio();return
        if site=="Facebook":app.connect();return
        path=filedialog.askopenfilename(title="選取 Google Cloud 的桌面應用程式 OAuth 用戶端 JSON（須啟用 YouTube Data API）",filetypes=[("Google OAuth JSON","*.json")])
        if not path:return
        try:
            data=json.loads(Path(path).read_text("utf-8-sig"))["installed"]
            client={"id":data["client_id"],"secret":data["client_secret"]}
        except (KeyError,ValueError,OSError):raise ValueError("請選擇 Google 桌面應用程式 OAuth JSON")
        def authorize():
            with sqlite3.connect(app.path) as db:return login(site,client,open_edge,db)
        app.work(authorize)
    for i,s in enumerate(("YouTube","TikTok","Facebook"),1):
        name="Edge 手動發布" if s=="TikTok" else saved_name(app,s)
        ttk.Label(f,text=s,width=12).grid(row=i,column=0,sticky="w",pady=5)
        ttk.Label(f,text=name or "未連接",width=24).grid(row=i,column=1,sticky="w")
        button = "開啟 TikTok Studio" if s=="TikTok" else ("重新授權" if name else "連接")
        ttk.Button(f,text=button,command=lambda site=s:app.run(lambda:start(site))).grid(row=i,column=2)
def upload_dialog(app, only_site=None):
    e=app.current();n=e["episode"];w,f=panel(app,"一鍵上傳")
    ttk.Label(f,text=f"第 {n:03} 集   ·   "+e["title"].split("|")[0],wraplength=530,font=("Microsoft JhengHei UI",13,"bold")).pack(anchor="w",pady=(0,10))
    labels={"YouTube":"公開影片","Facebook":"發布 Reel"}
    if only_site:
        labels={only_site:labels[only_site]}
    boxes={}
    for site,label in labels.items():
        name=saved_name(app,site)
        previous=app.db.execute("select state from progress where n=? and s=?",(n,site)).fetchone()
        blocked=previous or not name or (n==15 and site in ("YouTube","Facebook")) or n<15
        v=BooleanVar(w,value=bool(not blocked and n>15));boxes[site]=v
        text=site+" · "+(name or "未連接")+" · "+(previous[0] if previous else label)
        if n<=15:text+="（已有舊佇列紀錄）"
        ttk.Checkbutton(f,text=text,variable=v,state="disabled" if blocked else "normal").pack(anchor="w")
    def manual_tiktok():
        w.destroy()
        app.run(app.tiktok_studio)
    if not only_site:
        ttk.Button(f,text="TikTok Studio 手動發布（Edge）",command=manual_tiktok).pack(anchor="w",pady=4)
    ai=BooleanVar(w,value=youtube_disclosure(app.db,n))
    if "YouTube" in labels:
        ttk.Checkbutton(f,text="YouTube：包含需揭露的合成內容",variable=ai).pack(anchor="w",pady=1)
    def submit():
        sites=[s for s,v in boxes.items() if v.get()]
        if not sites:messagebox.showinfo("一鍵上傳","請選擇已連接且尚未送出的平台。",parent=w);return
        if n<=15 and not messagebox.askyesno("核對舊紀錄","已在 "+"、".join(sites)+" 核對本集尚未上傳？",parent=w):return
        opts={"ai":ai.get(),"verified":n==15}
        p=app.media()
        if not p:return
        if "YouTube" in sites:
            with app.db:
                save_youtube_disclosure(app.db,n,ai.get())
        w.destroy()
        def send():
            with sqlite3.connect(app.path) as db:
                result = batch(db,e,p,sites,opts)
            if "YouTube" in sites:
                import threading
                from desk import open_platform
                from oneclick import confirm_uploaded_youtube_comments
                messages = []
                confirm_uploaded_youtube_comments(app.path, e, open_platform, threading.Event(), messages.append)
                return "\n".join([result, *messages])
            return result
        app.work(send)
    ttk.Button(f,text="上傳至勾選平台",command=lambda:app.run(submit)).pack(anchor="e",pady=(12,0))
def retry(app):
    n=app.current()["episode"];site=app.site.get()
    record=app.db.execute("select state,id from progress where n=? and s=?",(n,site)).fetchone()
    if site in ("X","Instagram","TikTok") and n>=20:
        if not record or record[1] or record[0] in ("已人工核對公開","平台已回覆送出"):
            raise ValueError("只有尚未取得發布回覆的單站紀錄可解除鎖定")
        if messagebox.askyesno("單站重試",f"已在 {site} 確認第 {n:03} 集沒有公開貼文、處理中影片或草稿？"):
            with app.db:
                if not app.db.execute("delete from progress where n=? and s=? and state=? and id=?",(n,site,*record)).rowcount:
                    raise ValueError("此站紀錄已更新，請重新核對")
                app.db.execute("create table if not exists attempts(n integer,s text,state text,id text)")
                app.db.execute("insert into attempts values(?,?,?,?)",(n,site,*record))
                app.db.execute("delete from settings where k=?",(f"oneclick_owner_{n}_{site}",))
                app.db.execute("insert or replace into settings values(?,1)",(f"oneclick_retry_{n}_{site}",))
            app.show()
        return
    youtube_failed = site == "YouTube" and record and (record[0].startswith('結果待核對 · ') or record[0] in {
        "YouTube 回報上傳未完成：" + value for value in ("failed", "rejected", "deleted")})
    facebook_auth = site == "Facebook" and record and record[0].startswith(
        ("建立 Reel 時授權失敗 · ", "傳送影片時授權失敗 · ", "送出發布要求時授權失敗 · "))
    if n<16 or not record or (not youtube_failed and not facebook_auth and record[0] not in {"已開始，重試前需核對","發布貼文中","已取得 Facebook 影片 ID","上傳工作已建立","已取得影片 ID，待完成","開始上傳，重送前需核對","正在建立 X 貼文，重送前需核對","媒體仍在處理，請核對"}):
        raise ValueError("只有未取得完成回執的上傳可以解除重試鎖定")
    if messagebox.askyesno("允許單一平台重試",f"已在 {site} 核對第 {n} 集沒有完成上傳或發布？\n舊 ID：{record[1] or '無'}"):
        with app.db:
            if not app.db.execute("delete from progress where n=? and s=? and state=? and id=?",(n,site,*record)).rowcount:
                raise ValueError("此站紀錄已更新，請重新核對")
            app.db.execute("create table if not exists attempts(n integer,s text,state text,id text)")
            app.db.execute("insert into attempts values(?,?,?,?)",(n,site,*record))
        app.show()

