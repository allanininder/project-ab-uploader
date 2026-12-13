from pathlib import Path
p=Path(__file__).parent
d=p/"desk.py";s=d.read_text("utf-8-sig")
a=s.index("def api(");b=s.index("def setup",a)
(p/"meta.py").write_text('from urllib.parse import urlparse\nimport requests\nPAGE="1387630351108185"\nGRAPH="https://graph.facebook.com/v25.0/"\n'+s[a:b],encoding="utf8")
s=s[:a]+s[b:];s=s.replace('PAGE="1387630351108185"\nGRAPH="https://graph.facebook.com/v25.0/"','from meta import PAGE, GRAPH, api\nfrom multi_ui import connections, upload_dialog, retry')
s=s.replace('actions=[','actions=[("平台帳號",lambda:connections(self,open_platform)),("一鍵上傳",lambda:upload_dialog(self)),("核對後允許重試",lambda:retry(self)),')
s=s.replace(',("建立 Facebook 草稿",lambda:self.facebook(True))','').replace('self.facebook(False)','self.facebook_status()')
s=s.replace('def facebook(self,upload):','def facebook_status(self):')
a=s.index('        if not upload:');b=s.index('        e=self.current();n=e["episode"]',a)
s=s[:a]+''.join(line[4:] for line in s[a:b].splitlines(True)[1:])+s[s.index('if __name__',b):]
s=s.replace('folder=Path(os.environ["LOCALAPPDATA"])','import win32api, win32event\n        instance=win32event.CreateMutex(None,False,"Local\\\\ProjectABDesktopQueue")\n        if win32api.GetLastError()==183:\n            messagebox.showinfo("Project.AB","桌面版已開啟");sys.exit(0)\n        folder=Path(os.environ["LOCALAPPDATA"])')
d.write_text(s,encoding="utf8")
t=p/"transfers.py";t.write_text(t.read_text("utf-8-sig").replace("from desk import api, GRAPH, PAGE","from meta import api, GRAPH, PAGE"),encoding="utf8")

