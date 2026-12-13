import json, os, re, sqlite3, sys, threading, queue, subprocess
from pathlib import Path
from tkinter import Menu, Menubutton, Frame, Label, Button, Tk, StringVar, Text, END, simpledialog, messagebox, filedialog
from tkinter import ttk
from urllib.parse import urlparse
import requests, win32crypt
from app_version import APP_TITLE, VERSION

BASE=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))
EP=json.loads((BASE/"episodes.json").read_text("utf-8-sig"))
IG=json.loads((BASE/"instagram-receipts.json").read_text("utf-8-sig"))
from meta import PAGE, GRAPH, api, save_verified_page_token
from multi_ui import connections, upload_dialog, retry
from transfers import TIKTOK_PENDING, save_youtube_disclosure
from oneclick import publish_episode
from publish_text import social_text, validate
PUBLIC = "已人工核對公開"
SITES={"Facebook":"https://business.facebook.com/","YouTube":"https://studio.youtube.com/channel/UCBxQysztHMnV679hBRXOSIA","TikTok":"https://www.tiktok.com/tiktokstudio/upload","X":"https://x.com/projectab_twins"}
def open_platform(url):
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        root = os.environ.get(key)
        if root:
            edge = Path(root) / "Microsoft/Edge/Application/msedge.exe"
            if edge.is_file():
                subprocess.Popen([str(edge), "--profile-directory=Default", url])
                return
    os.startfile("microsoft-edge:" + url)

def caption(e,site=None):
    if site in ("YouTube","Facebook"):
        return e["title"]+"\n\n"+e["caption"]
    return social_text(e)
def initial(n,s):
    if n<15:return "舊佇列已送出，待核對"
    if n==15:return {"Instagram":"既有草稿，待替換文案","Facebook":"既有 API 草稿待核對","YouTube":"已送出，待 Studio 核對"}.get(s,"待對照舊紀錄")
    return "待核對"
def setup(db):
    db.execute("create table if not exists progress(n integer,s text,state text,id text,primary key(n,s))")
    db.execute("create table if not exists settings(k text primary key,v blob)")
    # Project.AB's verified manual receipt supersedes the failed API media attempt.
    x_url = "https://x.com/projectab_twins/status/2124349224305487967"
    with db:
        db.execute("""delete from progress where s in ('TikTok','X') and id=''
                      and state='待核對 · 另一個 Edge 發布面板正在執行'""")
        db.execute("insert or ignore into progress values(19,'X','貼文存在，影片已刪除',?)", (x_url,))
        db.execute("update progress set state='貼文存在，影片已刪除',id=? where n=19 and s='X' and id in (?,?)",
                   (x_url,"2124345366460137472",x_url))
def apply_audit(db, receipts):
    """Apply each observation once, retaining the prior upload attempt for reference."""
    with db:
        db.execute("""create table if not exists publication_audit(
            n integer, s text, url text, prior_state text, prior_id text,
            primary key(n,s,url))""")
        for receipt in receipts:
            if not receipt["public"]:
                continue
            n, site, url = receipt["episode"], receipt["site"], receipt["url"]
            if site not in SITES:
                continue
            inserted = db.execute("""insert or ignore into publication_audit
                select ?,?,?,p.state,p.id from (select 1) left join progress p
                on p.n=? and p.s=?""", (n,site,url,n,site))
            if not inserted.rowcount:
                continue
            db.execute("""insert into progress values(?,?,?,?)
                on conflict(n,s) do update set state=excluded.state,id=excluded.id
                where progress.state != ? or progress.id in ('',excluded.id)""",
                (n,site,PUBLIC,url,PUBLIC))

class Desktop:
    def __init__(self,root,folder):
        self.root=root; self.path=folder/"progress.db";self.db=sqlite3.connect(self.path);setup(self.db)
        audit_file = BASE / "verified-publications.json"
        if audit_file.is_file():
            apply_audit(self.db,json.loads(audit_file.read_text("utf-8")))
        self.q=queue.Queue();self.busy=False
        root.title(APP_TITLE)
        root.geometry("680x440")
        root.minsize(580, 415)
        paper, ink, muted, teal = "#f6f5f1", "#202e2b", "#4e645e", "#176652"
        font = ("Microsoft JhengHei UI", 10)
        root.configure(bg=paper)
        root.option_add("*Font", font)
        page = Frame(root, bg=paper, padx=30, pady=20)
        page.pack(fill="both", expand=True)
        top = Frame(page, bg=paper)
        top.pack(fill="x", pady=(0,16))
        Label(top, text="Project.AB", font=("Segoe UI Semibold",21), bg=paper, fg=ink).pack(side="left")
        tools = Menubutton(top, text="更多  ▾", bg=paper, fg=muted, relief="flat", cursor="hand2")
        tools.pack(side="right")
        menu = Menu(tools, tearoff=False)
        tools.configure(menu=menu)
        from episode_queue import open_queue
        for title, fn in [
            ("單站操作與紀錄", self.toggle_details), ("批量上傳", lambda:open_queue(self,EP)),
            ("本集合成內容揭露", self.change_disclosure),
            ("平台帳號", lambda:connections(self,open_platform)), ("前往平台核對", lambda:open_platform(SITES[self.site.get()])),
            ("儲存影片 ID", lambda:self.record(False)), ("核對後允許重試", lambda:retry(self)),
            ("查 Facebook 狀態", self.facebook_status),
        ]:
            menu.add_command(label=title, command=lambda action=fn:self.run(action))
        self.episode = ttk.Combobox(page, state="readonly", font=("Microsoft JhengHei UI",12),
            values=[f"{e['episode']:03}    {e['title'].split('|')[0].strip()}" for e in EP])
        self.episode.pack(fill="x", ipady=4)
        last = self.setting("last_episode", 21)
        if str(last).isdigit() and int(last)<20:last=20
        index = next((i for i,e in enumerate(EP) if str(e["episode"]) == str(last)), 14)
        self.episode.current(index)
        self.episode.bind("<<ComboboxSelected>>", self.select_episode)
        self.launch=Button(page,text="發布本集到四個平台",bg=teal,fg="white",activebackground="#114c3d",
                           activeforeground="white",relief="flat",borderwidth=0,padx=20,pady=9,
                           cursor="hand2",command=lambda:self.run(self.publish_all))
        self.launch.pack(fill="x",pady=(14,10))
        ttk.Button(page,text="每小時上傳一支（四平台，不含 IG）",
                   command=lambda:self.run(lambda:open_queue(self,EP))).pack(fill="x",pady=(0,10))
        self.overview=Label(page,bg=paper,fg=ink,anchor="nw",justify="left",wraplength=590)
        self.overview.pack(fill="x",pady=(0,7))
        self.details=Frame(page,bg=paper)
        page=self.details
        self.site = StringVar(value="X")
        tabs = Frame(page,bg=paper)
        tabs.pack(fill="x",pady=(12,10))
        self.tabs = {}
        for site in ("YouTube","TikTok","Facebook","X"):
            btn = Button(tabs,text=site,relief="flat",borderwidth=0,background=paper,fg=muted,
                         cursor="hand2",padx=12,pady=4,command=lambda target=site:self.select_site(target))
            btn.pack(side="left",padx=(0,3))
            self.tabs[site]=btn
        self.state=StringVar()
        card=Frame(page,bg="white",padx=16,pady=11,highlightthickness=1,highlightbackground="#d9dfd9")
        card.pack(fill="both",expand=True)
        self.info=Label(card,textvariable=self.state,bg="white",fg=muted,anchor="w",font=font)
        self.info.pack(fill="x",pady=(0,7))
        self.text=Text(card,wrap="word",height=4,bg="white",fg=ink,relief="flat",font=("Segoe UI",11),
                       borderwidth=0,highlightthickness=0,padx=0)
        self.text.pack(fill="both",expand=True)
        actions=Frame(page,bg=paper)
        actions.pack(fill="x",pady=(13,8))
        self.primary=Button(actions,text="",bg=teal,fg="white",activebackground="#114c3d",activeforeground="white",
                            relief="flat",borderwidth=0,padx=16,pady=7,cursor="hand2",command=lambda:self.run(self.publish_selected))
        self.primary.pack(side="left")
        for label,action in [("複製文案",self.copy),("定位影片",self.locate)]:
            Button(actions,text=label,bg=paper,fg=muted,relief="flat",cursor="hand2",
                   command=lambda fn=action:self.run(fn)).pack(side="left",padx=(9,0))
        receipt=Frame(page,bg=paper)
        receipt.pack(fill="x")
        Label(receipt,text="貼文連結或 ID",bg=paper,fg=muted).pack(side="left")
        self.ref=ttk.Entry(receipt)
        self.ref.pack(side="left",fill="x",expand=True,padx=8)
        ttk.Button(receipt,text="核對公開",command=lambda:self.run(lambda:self.record(True))).pack(side="right")
        self.show()
        root.protocol("WM_DELETE_WINDOW",lambda:None if self.busy else root.destroy());root.after(150,self.poll)
    def run(self,f):
        if self.busy:return
        try:f()
        except Exception as e:messagebox.showerror(APP_TITLE,str(e))
    def current(self):
        return EP[self.episode.current()]
    def toggle_details(self):
        if self.details.winfo_manager():
            self.details.pack_forget()
            self.root.geometry("680x440")
        else:
            self.details.pack(fill="both",expand=True)
            self.root.geometry("730x730")
    def disclose(self):
        return str(self.setting("oneclick_disclose_"+str(self.current()["episode"]), "1"))!="0"
    def change_disclosure(self):
        required=messagebox.askyesnocancel("本集合成內容揭露","本集有需要揭露的寫實合成畫面或聲音嗎？")
        if required is not None:
            with self.db:
                key="oneclick_disclose_"+str(self.current()["episode"])
                self.db.execute("insert or replace into settings values(?,?)",(key,str(int(required))))
                save_youtube_disclosure(self.db, self.current()["episode"], required)
    def publish_all(self):
        e=self.current()
        if e["episode"]<=19:
            messagebox.showinfo(APP_TITLE,"本集已有歷史發文，可從「更多 → 單站操作與紀錄」核對。")
            return
        path=self.media()
        if path:
            disclosure=self.disclose()
            self.work(lambda:publish_episode(self.path,e,path,disclosure,open_platform))
    def select_episode(self, event):
        with self.db:
            self.db.execute("replace into settings values('last_episode',?)", (str(self.current()["episode"]),))
        self.show()
    def select_site(self,site):
        self.site.set(site)
        self.show()
    def publish_selected(self):
        site=self.site.get()
        n = self.current()["episode"]
        receipt = self.db.execute("select state,id from progress where n=? and s=?",(n,site)).fetchone()
        if receipt and receipt[0] == PUBLIC:
            url = receipt[1] or ""
            host = urlparse(url).hostname
            allowed = {"YouTube":("www.youtube.com","youtu.be"), "Facebook":("www.facebook.com","business.facebook.com"),
                       "Instagram":("www.instagram.com",), "TikTok":("www.tiktok.com",), "X":("x.com","www.x.com")}
            open_platform(url if url.startswith("https://") and host in allowed[site] else SITES[site])
            return
        if site in ("YouTube","Facebook"):
            upload_dialog(self,only_site=site)
            return
        if site=="TikTok":
            self.tiktok_studio()
            return
        e=self.current()
        row=self.db.execute("select state,id from progress where n=? and s=?", (e["episode"],site)).fetchone()
        path=self.media()
        if not path:
            return
        self.copy()
        if site=="X" and not row and e["episode"]>15:
            url="https://x.com/compose/post"
        else:
            url=SITES[site]
        open_platform(url)
        with self.db:
            self.db.execute("insert or ignore into progress values(?,?,?,?)",
                            (e["episode"],site,"待手動發布",""))
        self.show()
        self.state.set("文案已複製 · "+path.name+" · 請核對帳號與既有貼文")
    def setting(self,k,default=None):
        row=self.db.execute("select v from settings where k=?",(k,)).fetchone();return row[0] if row else default
    def show(self,*_):
        e=self.current();s=self.site.get();row=self.db.execute("select state,id from progress where n=? and s=?",(e["episode"],s)).fetchone() or (initial(e["episode"],s),"")
        rows=dict(self.db.execute("select s,state from progress where n=?",(e["episode"],)))
        if not self.busy:
            complete = all(rows.get(site) == PUBLIC for site in SITES)
            self.launch.configure(text="四站皆已核對公開" if complete else "發布本集到四個平台",
                                  state="disabled" if complete else "normal")
        default="歷史貼文待核對" if e["episode"]<=19 else "尚未送出"
        self.overview.configure(text="\n".join(site+"   ·   "+rows.get(site,default) for site in self.tabs))
        for site,tab in self.tabs.items():
            tab.configure(bg="#d9e9e1" if site==s else "#f6f5f1",fg="#185743" if site==s else "#4e645e")
        label = f"發布到 {s}" if s in ("YouTube","Facebook") else f"在 Edge 開啟 {s}"
        if row[0]==PUBLIC:
            label=f"查看 {s} 貼文"
        self.primary.configure(text=label)
        self.state.set(row[0]);self.ref.delete(0,END);self.ref.insert(0,row[1]);self.text.config(state="normal");self.text.delete("1.0",END);self.text.insert("1.0",caption(e,s));self.text.config(state="disabled")
    def copy(self):
        site=self.site.get()
        validate(self.current(),site)
        self.root.clipboard_clear();self.root.clipboard_append(caption(self.current(),site))
    def tiktok_studio(self):
        e = self.current()
        row = self.db.execute("select state,id from progress where n=? and s='TikTok'", (e["episode"],)).fetchone()
        self.site.set("TikTok")
        self.show()
        if e["episode"] <= 15 or (row and row != (TIKTOK_PENDING, "")):
            open_platform("https://www.tiktok.com/tiktokstudio/content")
            messagebox.showinfo("TikTok Studio", "本集有既有紀錄。請先在 Project.AB 核對貼文、草稿及收件匣。")
            return
        path = self.media()
        if not path:
            return
        open_platform(SITES["TikTok"])
        self.db.execute("insert or ignore into progress values(?, 'TikTok', ?, '')", (e["episode"], TIKTOK_PENDING))
        self.db.commit()
        self.copy()
        self.show()
        messagebox.showinfo("TikTok Studio", f"第 {e['episode']:03} 集文案已複製。請在 Edge 核對 Project.AB 帳號及既有貼文，再選擇影片：\n{path}\n\n發布後，把貼文連結填回工作台，按「核對公開」。")
    def media(self):
        default=Path.home()/"Documents/Codex/2026-11-19/new-chat-13/outputs/ProjectAB-Edge/extension/media"
        e=self.current();p=Path(self.setting("media",default))/e["filename"]
        if not p.is_file():
            d=filedialog.askdirectory(title="選取原有的 media 影片資料夾")
            if not d:return
            p=Path(d)/e["filename"]
            if not p.is_file():raise ValueError("資料夾內找不到 "+e["filename"])
            self.db.execute("replace into settings values('media',?)",(d,));self.db.commit()
        if p.stat().st_size!=e["size"]:raise ValueError("影片大小與原始集數清單不符")
        return p
    def locate(self):
        import subprocess
        p=self.media()
        if p:subprocess.Popen(["explorer.exe","/select,"+str(p)])
    def record(self,public):
        i=self.ref.get().strip()
        if not i:raise ValueError("請先填寫影片 ID 或連結")
        if public and not messagebox.askyesno("發布核對","已在所選平台確認本集公開？"):return
        self.db.execute("replace into progress values(?,?,?,?)",(self.current()["episode"],self.site.get(),"已人工核對公開" if public else self.state.get(),i));self.db.commit();self.show()
    def work(self,fn):
        self.busy=True;self.root.config(cursor="watch")
        self.launch.configure(state="disabled",text="處理中…")
        self.episode.configure(state="disabled")
        def task():
            try:self.q.put((True,fn()))
            except Exception as e:self.q.put((False,str(e) if isinstance(e,ValueError) else "操作未完成。請核對網路及已保存的影片紀錄。"))
        threading.Thread(target=task,daemon=True).start()
    def poll(self):
        try:
            ok,msg=self.q.get_nowait();self.busy=False;self.root.config(cursor="");self.launch.configure(state="normal",text="發布本集到四個平台");self.episode.configure(state="readonly");self.show();(messagebox.showinfo if ok else messagebox.showerror)(APP_TITLE,msg)
        except queue.Empty:pass
        self.root.after(150,self.poll)
    def connect(self):
        t=simpledialog.askstring("Facebook 專頁連線","貼上 Project.AB 專頁權杖",show="*")
        if not t:return
        def check():
            token=t.strip()
            if api(GRAPH+"me?fields=id,name",token)["id"]!=PAGE:raise ValueError("專頁 ID 不符")
            with sqlite3.connect(self.path) as db:
                save_verified_page_token(db,win32crypt.CryptProtectData(token.encode(),None,None,None,None,0))
            return "已驗證 Project.AB，權杖已由 Windows 加密保存。"
        self.work(check)
    def facebook_status(self):
        if self.site.get()!="Facebook":raise ValueError("請先選擇 Facebook")
        if self.state.get() == PUBLIC:
            self.publish_selected()
            return
        b=self.setting("token")
        if not b:raise ValueError("請先點「連接 Facebook」")
        t=win32crypt.CryptUnprotectData(b,None,None,None,0)[1].decode()
        vid=self.ref.get().strip()
        if not re.fullmatch(r"[0-9]+",vid):raise ValueError("請填寫 Facebook 影片的數字 ID")
        self.work(lambda:json.dumps(api(GRAPH+vid+"?fields=status",t)["status"],ensure_ascii=False,indent=2));return
if __name__=="__main__":
    if "--check" in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            r=Tk();r.withdraw();app=Desktop(r,Path(temp));assert app.current()["episode"]==21 and EP[99]["episode"]==100 and app.text.get("1.0","end").count(EP[20]["title"])==1
            assert r.title().endswith(f"v{VERSION}")
            app.db.close();r.destroy()
    else:
        import win32api, win32event
        instance=win32event.CreateMutex(None,False,"Local\\ProjectABDesktopQueue")
        if win32api.GetLastError()==183:
            messagebox.showinfo(APP_TITLE,"已有工作台正在執行。請從已開啟視窗的標題確認版本。");sys.exit(0)
        folder=Path(os.environ["LOCALAPPDATA"])/"ProjectAB-Desktop";folder.mkdir(exist_ok=True);root=Tk();app=Desktop(root,folder);root.mainloop()

