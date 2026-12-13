import argparse,json,os,queue,sqlite3,threading,sys,subprocess
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from contextlib import closing
from platform_runner import COMPLETED,run_queue
from desk import EP,open_platform
from oneclick import WEB
from accounts import login
from meta import api,GRAPH,PAGE,save_verified_page_token
import win32crypt
from app_version import VERSION
from episode_catalog import MAX_EPISODE, episode_range, load_episode_catalog
URLS={'YouTube':'https://studio.youtube.com/channel/UCBxQysztHMnV679hBRXOSIA','Facebook':'https://business.facebook.com/','X':'https://x.com/projectab_twins','Instagram':'https://www.instagram.com/project.ab.twins/','TikTok':'https://www.tiktok.com/tiktokstudio/upload'}

class App:
    def __init__(self,root,platform,base):
        self.root,self.platform=root,platform
        # IG has account-scoped receipts and a dedicated database. Other stations
        # retain the existing workbench's OAuth and duplicate-prevention records.
        base.mkdir(parents=True,exist_ok=True)
        self.path=base/('instagram-twins.db' if platform=='Instagram' else 'progress.db')
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('create table if not exists progress(n integer,s text,state text,id text,primary key(n,s))')
            db.execute('create table if not exists settings(k text primary key,v blob)')
            media=db.execute("select v from settings where k='media'").fetchone()
        self.events=queue.Queue();self.stop=threading.Event();self.busy=False
        root.title(f'Project.AB · {platform} 每小時一支 v{VERSION}')
        box=ttk.Frame(root,padding=18);box.pack(fill='both',expand=True)
        ttk.Label(box,text=f'{platform} 獨立發布',font=('Microsoft JhengHei UI',18)).pack(anchor='w')
        ttk.Label(box,text=f'Allan 已確認完成到 {COMPLETED[platform]:03}；預設從 {COMPLETED[platform]+1:03} 接續。').pack(anchor='w')
        ttk.Label(box,text='每次成功後等待 60 分鐘；出錯只停此平台。請保持開機且不要睡眠。').pack(anchor='w')
        row=ttk.Frame(box);row.pack(fill='x',pady=10)
        self.first=tk.StringVar(value=str(COMPLETED[platform]+1));self.last=tk.StringVar(value=str(COMPLETED[platform]+1))
        for title,var in [('起始集',self.first),('結束集',self.last)]:
            ttk.Label(row,text=title).pack(side='left')
            ttk.Combobox(row,textvariable=var,values=tuple(range(COMPLETED[platform]+1,MAX_EPISODE+1)),width=7).pack(side='left',padx=5)
        self.folder=tk.StringVar(value=str(media[0]) if media else '')
        ttk.Entry(box,textvariable=self.folder,width=70).pack(fill='x')
        ttk.Button(box,text='選擇影片資料夾',command=self.choose).pack(anchor='w')
        self.disclose=tk.BooleanVar(value=True)
        if platform=='YouTube':
            ttk.Checkbutton(box,text='本批 YouTube 揭露合成內容',variable=self.disclose).pack(anchor='w')
        buttons=ttk.Frame(box);buttons.pack(fill='x',pady=10)
        self.start_button=ttk.Button(buttons,text='開始此平台每小時發布',command=self.start);self.start_button.pack(side='left')
        ttk.Button(buttons,text='停止此平台',command=self.stop.set).pack(side='left',padx=5)
        ttk.Button(buttons,text='登入／重新連接',command=self.connect).pack(side='left')
        ttk.Button(box,text='核對起始集後允許重試',command=self.retry).pack(anchor='w')
        self.status=tk.StringVar(value='尚未開始；請選擇結束集數與影片資料夾。')
        ttk.Label(box,textvariable=self.status,wraplength=640).pack(anchor='w',pady=8)
        self.log=tk.Text(box,width=84,height=12,state='disabled');self.log.pack(fill='both',expand=True)
        root.protocol('WM_DELETE_WINDOW',self.close);root.after(150,self.poll)
    def choose(self):
        if self.busy:return
        value=filedialog.askdirectory(initialdir=self.folder.get() or None)
        if value:self.folder.set(value)
    def work(self,fn):
        if self.busy:return
        self.busy=True;self.stop.clear();self.start_button.state(['disabled'])
        def task():
            try:self.events.put(('log',fn()))
            except Exception as e:self.events.put(('log','已停止：'+str(e)))
            finally:self.events.put(('done',''))
        threading.Thread(target=task,daemon=True).start()
    def start(self):
        if self.busy:return
        folder=Path(self.folder.get())
        if not self.folder.get() or not folder.is_dir():
            messagebox.showerror('尚未開始','請選擇有效的影片資料夾。');return
        try:
            selected=episode_range(self.first.get(),self.last.get())
            first,last=selected[0],selected[-1]
            episodes=load_episode_catalog(EP,folder)
        except ValueError as exc:
            messagebox.showerror('尚未開始',str(exc));return
        if not messagebox.askyesno('確認此平台發布',f'{self.platform}：第 {first:03}～{last:03} 集，每次成功後等待一小時。\n只發布此平台，是否開始？'):return
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("insert or replace into settings values('media',?)",(str(folder),))
        disclose=self.disclose.get()
        self.work(lambda:run_queue(self.platform,self.path,episodes,folder,first,last,self.stop,
            lambda text:self.events.put(('log',text)),open_platform,disclose))
    def connect(self):
        if self.busy:return
        if self.platform=='Instagram':
            from ig_publish import DATA
            from ig_browser_driver import Browser
            def ig_login():
                import msvcrt
                DATA.mkdir(parents=True,exist_ok=True)
                with (DATA/'running.lock').open('a+b') as lock:
                    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                    except OSError:return '請先關閉舊 IG 每小時發布器，再登入。'
                    browser=Browser(DATA/'Edge',DATA/'receipts',self.stop)
                    try:
                        browser.open();self.events.put(('log','請登入 @project.ab.twins，完成後按「停止此平台」。'))
                        self.stop.wait()
                    finally:browser.close()
                return '登入視窗已結束'
            self.work(ig_login);return
        if self.platform in WEB:open_platform(URLS[self.platform]);return
        if self.platform=='Facebook':
            token=simpledialog.askstring('Facebook 重新連接','貼上 Project.AB 專頁存取權杖',show='*')
            if not token:return
            def fb():
                if api(GRAPH+'me?fields=id,name',token.strip())['id']!=PAGE:raise ValueError('專頁 ID 不符')
                with closing(sqlite3.connect(self.path)) as db:
                    save_verified_page_token(db,win32crypt.CryptProtectData(token.strip().encode(),None,None,None,None,0))
                return 'Facebook 專頁已重新連接'
            self.work(fb);return
        file=filedialog.askopenfilename(title='選擇既有 Google 桌面 OAuth JSON',filetypes=[('JSON','*.json')])
        if not file:return
        try:
            data=json.loads(Path(file).read_text('utf-8-sig'))['installed'];client={'id':data['client_id'],'secret':data['client_secret']}
        except Exception:messagebox.showerror('檔案不符','請選擇 Google 桌面 OAuth 用戶端 JSON');return
        def yt():
            with closing(sqlite3.connect(self.path)) as db:return login('YouTube',client,open_platform,db)
        self.work(yt)
    def retry(self):
        if self.busy:return
        try:n=episode_range(self.first.get(),self.first.get())[0]
        except ValueError as exc:
            messagebox.showerror('無法重試',str(exc));return
        if self.platform=='Instagram':
            messagebox.showinfo('IG 紀錄保護','IG 不會自動解除待核對紀錄。請先確認原貼文與處理狀態。');return
        from queue_health import acknowledged
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute('select state,id from progress where n=? and s=?',(n,self.platform)).fetchone()
            if row and self.platform == 'TikTok' and 'tiktok.com/@project.alice.bella/video/' in (row[1] or '').lower():
                messagebox.showinfo('TikTok 紀錄保護','已有此影片連結，請在 TikTok Studio 核對審核及公開狀態，避免重複上傳。');return
            if not row or acknowledged(self.platform,row[0]):
                messagebox.showinfo('紀錄','本集沒有待解除紀錄，或平台已有成功回覆。');return
            if not messagebox.askyesno('核對後重試',f'請先到 {self.platform} 確認第 {n:03} 集沒有公開影片、處理中影片或草稿。\n確定沒有，才解除此集此平台的防重鎖定？'):return
            with db:
                db.execute('create table if not exists attempts(n integer,s text,state text,id text)')
                db.execute('insert into attempts values(?,?,?,?)',(n,self.platform,*row))
                db.execute('delete from progress where n=? and s=? and state=? and id=?',(n,self.platform,*row))
                if self.platform in WEB:db.execute('insert or replace into settings values(?,1)',(f'oneclick_retry_{n}_{self.platform}',))
        self.status.set('已允許此集此平台重試，尚未發布。')
    def poll(self):
        while not self.events.empty():
            kind,text=self.events.get_nowait()
            if kind=='done':self.busy=False;self.start_button.state(['!disabled'])
            else:
                if text == getattr(self, '_last_log_text', None):continue
                self._last_log_text = text
                self.status.set(text);self.log.configure(state='normal');self.log.insert('end',text+'\n');self.log.see('end');self.log.configure(state='disabled')
        self.root.after(150,self.poll)
    def close(self):
        if self.busy:
            self.stop.set();self.status.set('正在停止此平台；目前請求結束後可關閉。')
        else:self.root.destroy()

class GuiParser(argparse.ArgumentParser):
    def error(self,message):
        raise ValueError(message)
    def _print_message(self,message,file=None):
        if file is not None:
            file.write(message)

def parse_options(argv=None):
    parser=GuiParser()
    parser.add_argument('--platform',choices=list(COMPLETED))
    parser.add_argument('--check',action='store_true')
    return parser.parse_args(argv)

def platform_picker(root):
    root.title(f'Project.AB · 選擇發布平台 v{VERSION}')
    frame=ttk.Frame(root,padding=24);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='選擇要開啟的平台',font=('Microsoft JhengHei UI',18)).pack(pady=(0,12))
    def launch(platform):
        command=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve())]
        child_env = os.environ.copy()
        child_env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
        subprocess.Popen(command+['--platform',platform], env=child_env)
    for platform,completed in COMPLETED.items():
        ttk.Button(frame,text=f'{platform} · 從 {completed+1:03} 開始',
                   command=lambda p=platform:launch(p)).pack(fill='x',pady=5,ipady=6)
    ttk.Label(frame,text='各平台獨立執行，每小時一支。選擇平台不會立即上傳。').pack(pady=(12,0))

if __name__=='__main__':
    try:args=parse_options()
    except ValueError:
        root=tk.Tk();root.withdraw();messagebox.showerror('啟動參數不符','請直接雙擊主程式，再選擇發布平台。');root.destroy();raise SystemExit(2)
    if args.check:
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            r=tk.Tk();r.withdraw()
            if args.platform:
                app=App(r,args.platform,Path(temp));assert int(app.first.get())==COMPLETED[args.platform]+1
                row = next(child for child in r.winfo_children()[0].winfo_children()
                           if any(isinstance(widget, ttk.Combobox) for widget in child.winfo_children()))
                choices = [widget['values'] for widget in row.winfo_children() if isinstance(widget, ttk.Combobox)]
                assert len(choices) == 2 and all(int(values[-1]) == MAX_EPISODE for values in choices)
            else:
                platform_picker(r)
                buttons=[widget for widget in r.winfo_children()[0].winfo_children() if isinstance(widget, ttk.Button)]
                assert len(buttons)==len(COMPLETED)==5
            r.destroy()
    elif not args.platform:
        root=tk.Tk();platform_picker(root);root.mainloop()
    else:
        import win32api,win32event
        # Legacy four-site app cannot run beside independent station writers.
        legacy=win32event.CreateMutex(None,False,'Local\\ProjectABDesktopQueue')
        if win32api.GetLastError()==183:
            messagebox.showinfo('請關閉舊版','請先關閉原四平台工作台，再開獨立發布器。');raise SystemExit
        win32api.CloseHandle(legacy)
        mutex=win32event.CreateMutex(None,False,'Local\\ProjectABStation-'+args.platform)
        if win32api.GetLastError()==183:
            messagebox.showinfo('已開啟','此平台已有獨立發布器執行中。');raise SystemExit
        root=tk.Tk();app=App(root,args.platform,Path(os.environ['LOCALAPPDATA'])/'ProjectAB-Desktop');root.mainloop()
