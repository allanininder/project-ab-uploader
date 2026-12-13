# Project.AB 五平台上傳工具

Windows 桌面版 v2026.12.9.1 原始碼快照，包含 YouTube、Facebook、Instagram、TikTok、X 的發布模組、佇列、離線測試、Edge 擴充功能及 PyInstaller 設定。見[製作過程](../docs/uploader-making-of.md)。

## 開發與打包

使用 Windows、Python 3.10 和 Microsoft Edge。在本目錄執行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install requests pywin32 playwright pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller ProjectAB-OneClick.spec
```

桌面入口為 platform_app.py。打包時直接使用 oneclick_assets，無須重新產生。edge 內含 0.3.28 版擴充功能原始碼。開發時在 Edge 載入解壓縮的 edge 資料夾，核對 oneclick.py 的 EXT_ID 與實際擴充功能 ID。搬移路徑可能改變 ID。部分平台有 Project.AB 公開身分檢查，移植時需核對目標頻道、專頁與網址，保留防誤發檢查。

## 資料與授權

本快照不含登入資料、執行中的工作、影片、私人文案或發布歷史。請自行設定平台授權。內附清單為空，請在影片目錄另放 episodes.json，將範例的 size 改成實際檔案位元組數。

```json
[{"episode":1,"filename":"001.mp4","source":"001.mp4","size":123456,"title":"Example","caption":"Example caption"}]
```

空白發布紀錄無法防止重發舊片。請先核對各平台紀錄，勿把範例資料覆蓋到使用中的環境。請勿提交執行後產生的本機資料或打包輸出。
