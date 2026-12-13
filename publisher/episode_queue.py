import queue
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from tkinter import BooleanVar, StringVar, Listbox, filedialog, messagebox, ttk

from multi_ui import panel, saved_name, youtube_disclosure, save_youtube_disclosure
from oneclick import publish_episode
from queue_health import acknowledged, preflight

HOURLY_INTERVAL = 3600

def open_queue(app, episodes):
    window, frame = panel(app, "每小時上傳一支（四平台，不含 IG）")
    numbers = [str(e["episode"]) for e in episodes if e["episode"] > 19]
    first = StringVar(value=str(max(20, app.current()["episode"])))
    last = StringVar(value=first.get())
    controls = ttk.Frame(frame)
    controls.pack(anchor="w")
    for label, var, choices in (("起始集", first, numbers), ("結束集", last, numbers)):
        ttk.Label(controls, text=label).pack(side="left")
        ttk.Combobox(controls, textvariable=var, values=choices, state="readonly",
                     width=12).pack(side="left", padx=4)
    targets = {}
    for site, mode in (("YouTube", "公開影片"), ("TikTok", "Edge 自動發布"),
                       ("Facebook", "發布 Reel"), ("X", "Edge 自動發布")):
        name = "Edge" if site in ("TikTok","X") else saved_name(app, site)
        targets[site] = BooleanVar(value=bool(name))
        ttk.Checkbutton(controls.master, variable=targets[site],
                        text=f"{site} · {name or '未連接'} · {mode}",
                        state="normal" if name else "disabled").pack(anchor="w")
    ttk.Label(frame, text="四平台批次發布（不含 IG）；已有紀錄自動略過。排隊期間請保持程式開啟。").pack(anchor="w")
    ttk.Label(frame, text="固定間隔：同一支處理完所選平台後，等待 60 分鐘再上傳下一支。").pack(anchor="w")
    schedule = StringVar(value="第一支立即開始；電腦需保持開機且不要睡眠。")
    ttk.Label(frame, textvariable=schedule).pack(anchor="w")
    def edit_disclosures():
        items = [e for e in episodes if int(first.get()) <= e["episode"] <= int(last.get())]
        if not items:
            messagebox.showinfo("YouTube AI 揭露", "請先選擇有效的集數範圍。", parent=window)
            return
        editor = ttk.Frame(frame)
        chooser.pack_forget()
        editor.pack(before=log, fill="x")
        ttk.Label(editor,text="點選本批需要揭露的集數，再按儲存。").pack(anchor="w")
        listing = Listbox(editor, selectmode="multiple", exportselection=False, height=min(5,len(items)))
        listing.pack(fill="x")
        for i,e in enumerate(items):
            listing.insert("end",f"{e['episode']:03}  {e['title']}")
            if youtube_disclosure(app.db,e["episode"]):
                listing.selection_set(i)
        def finish(save):
            if save:
                selected = set(listing.curselection())
                with app.db:
                    for i,e in enumerate(items):
                        save_youtube_disclosure(app.db,e["episode"],i in selected)
            editor.destroy()
            chooser.pack(before=log,anchor="w")
            launch.state(["!disabled"])
        ttk.Button(editor,text="儲存",command=lambda:finish(True)).pack(side="left")
        ttk.Button(editor,text="取消",command=lambda:finish(False)).pack(side="left")
        launch.state(["disabled"])
    chooser = ttk.Button(frame,text="設定 YouTube 需揭露 AI 的集數",command=edit_disclosures)
    chooser.pack(anchor="w")
    log = ttk.Treeview(frame, columns=("episode", "site", "result"), show="headings", height=12)
    for col, title, width in (("episode", "集數", 55), ("site", "平台", 85), ("result", "進度", 340)):
        log.heading(col, text=title)
        log.column(col, width=width)
    log.pack(fill="both", expand=True)
    stop = threading.Event()
    updates = queue.Queue()

    def start():
        if app.busy:
            messagebox.showinfo("批量上傳", "已有發布工作執行中，請等候完成。", parent=window)
            return
        selected = [e for e in episodes if int(first.get()) <= e["episode"] <= int(last.get())]
        sites = [s for s, v in targets.items() if v.get()]
        if not selected or not sites:
            messagebox.showinfo("批量上傳", "請選有效集數範圍及已連接的平台。", parent=window)
            return
        directory = filedialog.askdirectory(parent=window, title="選擇原版影片資料夾",
                                             initialdir=app.setting("media") or None)
        if not directory:
            return
        folder = Path(directory)
        def media_path(e):
            return next((folder/Path(e[k]).name for k in ("filename","source") if e.get(k) and
                         (folder/Path(e[k]).name).is_file() and (folder/Path(e[k]).name).stat().st_size == e["size"]), None)
        def valid(e):
            return media_path(e) is not None
        bad = next((e for e in selected if not valid(e)), None)
        if bad:
            messagebox.showerror("批量上傳", "找不到符合清單大小的影片：" + bad["filename"], parent=window)
            return
        interval = HOURLY_INTERVAL
        issue = preflight(app.db, sites)
        if issue:
            messagebox.showerror("需重新連接帳號", issue, parent=window)
            return
        disclosures = {e["episode"] for e in selected if "YouTube" in sites and youtube_disclosure(app.db,e["episode"])}
        if not messagebox.askyesno("確認公開發布",
                f"第 {first.get()} 至 {last.get()} 集將依下列方式處理：\n" +
                "\n".join(f"{site} · 公開發布" for site in sites) +
                ("\nYouTube AI 揭露集數：" + ("、".join(map(str,sorted(disclosures))) or "無") if "YouTube" in sites else "") +
                "\n第一支立即開始；本支處理完畢後等 60 分鐘，再上傳下一支。", parent=window):
            return
        launch.state(["disabled"])
        chooser.state(["disabled"])
        stop.clear()
        window.queue_blocked = False
        for row in log.get_children():
            log.delete(row)
        app.busy = True
        window.protocol("WM_DELETE_WINDOW", stop.set)
        cancel.state(["!disabled"])
        for e in selected:
            for site in sites:
                key = f"{e['episode']}-{site}"
                log.insert("", "end", iid=key, values=(e["episode"], site, "排隊中"))

        def worker():
            try:
                from desk import open_platform
                for index,e in enumerate(selected):
                    if stop.is_set():
                        break
                    updates.put(("schedule", f"正在處理第 {e['episode']:03} 集"))
                    failures = []
                    for site in sites:
                        if stop.is_set():
                            break
                        key = f"{e['episode']}-{site}"
                        if not valid(e):
                            updates.put((key, "影片缺失或大小已變更"))
                            failures.append(site)
                            continue
                        result = publish_episode(app.path,e,media_path(e),e["episode"] in disclosures,
                            open_platform,sites=[site],stop=stop,
                            progress=lambda text,k=key:updates.put((k,text)))
                        updates.put((key,result))
                        if not acknowledged(site,result):
                            failures.append(site)
                    if failures:
                        updates.put(("blocked", f"第 {e['episode']:03} 集需處理：{'、'.join(failures)}；已停止後續集數，成功平台不會重發。"))
                        break
                    if index < len(selected)-1 and not stop.is_set():
                        due = time.strftime('%H:%M:%S', time.localtime(time.time()+interval))
                        updates.put(("schedule", f"等待 60 分鐘；預計 {due} 上傳第 {selected[index+1]['episode']:03} 集"))
                        if stop.wait(interval):
                            break
            except Exception as exc:
                updates.put((None, type(exc).__name__))
            finally:
                updates.put((None, ""))

        def refresh():
            while not updates.empty():
                key, result = updates.get_nowait()
                if key == "blocked":
                    schedule.set(result)
                    window.queue_blocked = True
                elif key == "schedule":
                    schedule.set(result)
                elif key is not None:
                    log.set(key, "result", result)
                elif result:
                    messagebox.showerror("批量上傳", result, parent=window)
                else:
                    for row in log.get_children():
                        if log.set(row, "result") == "排隊中":
                            log.set(row, "result", "未執行")
                    app.busy = False
                    if not getattr(window,'queue_blocked',False):
                        schedule.set("已停止" if stop.is_set() else "本批處理完成；請查看各平台結果")
                    app.show()
                    cancel.state(["disabled"])
                    chooser.state(["!disabled"])
                    launch.state(["!disabled"])
                    window.protocol("WM_DELETE_WINDOW", window.destroy)
                    return
            window.after(250, refresh)
        threading.Thread(target=worker, daemon=True).start()
        refresh()

    launch = ttk.Button(frame, text="選擇影片資料夾並開始", command=start)
    launch.pack(side="left")
    cancel = ttk.Button(frame, text="完成目前請求後停止", command=stop.set, state="disabled")
    cancel.pack(side="right")
