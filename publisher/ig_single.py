import json
import os
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from publish_text import social_text, validate

BASE = Path(__file__).resolve().parent
episodes = json.loads((BASE / "episodes.json").read_text(encoding="utf-8-sig"))
labels = [f"{e['episode']:03}   {e['title']}" for e in episodes]

def video_matches(path, ep):
    return (path.name.casefold() in {Path(ep[k]).name.casefold() for k in ("source","filename")}
            and path.is_file() and path.stat().st_size == ep["size"])

def start():
    ep = episodes[combo.current()]
    try:
        validate(ep, "Instagram")
        name = filedialog.askopenfilename(title=f"選擇原片 {ep['source']} 或 {ep['filename']}", filetypes=[("MP4","*.mp4")])
        if not name:
            return
        video = Path(name)
        if not video_matches(video, ep):
            raise ValueError("檔名或大小與本集紀錄不符。請選擇 " + ep["source"] + " 或 " + ep["filename"])
        install_dirs = ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
        edge = next((p for key in install_dirs if os.getenv(key) for p in
                     [Path(os.environ[key]) / "Microsoft/Edge/Application/msedge.exe"] if p.is_file()), None)
        if not edge:
            raise ValueError("找不到 Microsoft Edge。")
        root.clipboard_clear()
        root.clipboard_append(social_text(ep))
        subprocess.Popen(["explorer.exe", "/select,", str(video)])
        subprocess.Popen([str(edge), "https://www.instagram.com/project.alicebella/"])
        status.set("文案已複製。確認登入 @project.alicebella，再將選取的影片拖入 IG 建立視窗，貼上文案並分享。")
    except (OSError, ValueError, tk.TclError) as exc:
        messagebox.showerror("無法準備本集", str(exc))

if __name__ == "__main__":
    root = tk.Tk()
    root.title("Project.AB · IG 單集發片 v1.0.0")
    frame = ttk.Frame(root, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame,text="Instagram Reel   ·   @project.alicebella",font=("Segoe UI",16)).pack(anchor="w")
    combo = ttk.Combobox(frame, values=labels, width=64, state="readonly")
    combo.pack(fill="x", pady=16)
    combo.set("選擇集數")
    button = ttk.Button(frame,text="選原片並開啟 Edge",command=start,state="disabled")
    button.pack(fill="x", ipady=6)
    combo.bind("<<ComboboxSelected>>", lambda event: button.configure(state="normal"))
    status = tk.StringVar(value="發片前先核對 IG 個人檔案與草稿，避免重複分享。")
    ttk.Label(frame,textvariable=status,wraplength=465).pack(anchor="w",pady=(14,0))
    root.mainloop()
