# Project.AB 上傳工具製作紀錄

2026-12-13 · Windows 發布器 v2026.12.9.1 與 Quiet Moments 單片工作流程

同一支影片要發到五個平台，最麻煩的是按了發布，卻不知道平台有沒有收到。為了避免重複貼文，每個平台各自保存進度。即使其中一站需要重新登入，其他站仍可以繼續。

## 從一份影片清單開始

1. **整理素材。** 批次影片用集數對應影片和文案。重製影片時要更新檔案大小與可用的雜湊資料，否則清單仍指向舊版。單片另建工作目錄，保存平台文案、指定檔案的 SHA-256 與各站回執，避免占用原有集數。
2. **分開排程。** 用 Python 和 Tkinter 做整合入口，各平台有自己的起訖集、停止按鈕和紀錄。將集數上限從 100 提到 1000 後，選單、輸入驗證和清單讀取都要接受四位數。上限只代表可以選取的範圍，遇到缺檔或缺文案仍須停止。
3. **先核對再送出。** 確認目標帳號，檢查本機紀錄和近期貼文。標題相同時再核對影片、說明和連結。若前一次已按發布但結果不明，保留待核對狀態，不能因搜尋暫時找不到就再傳一遍。
4. **保存回執。** 批次用 SQLite 記錄平台、集數、狀態與識別碼。單片可用獨立 JSON 保存回覆。送出前先寫入處理中，收到影片 ID 就保存，再查處理及可見性。發布成功後，批次模式才計算下一支的 60 分鐘間隔。

## 五個平台如何接入

| 平台 | 實作方式 | 如何驗收 |
| --- | --- | --- |
| YouTube Shorts | 核對頻道，用 YouTube Data API 建立可續傳上傳工作，傳送 MP4 | 查影片 ID、處理結果及公開權限。另進 Studio 詳細資料查看留言，允許時開啟、儲存並重新載入 |
| Facebook Reels | 核對專頁，依序建立 Reel、傳檔、送出發布要求 | 檢查處理完成、已發布、所有人可見以及永久連結 |
| Instagram Reels | 以專用 Edge 設定檔開啟 Instagram，透過 Playwright 核對帳號、原始比例和文案 | 關閉非預期的跨站分享或先停下來，避免 Facebook 收到兩次。取得分享成功提示後回個人頁找同一篇 |
| TikTok | 在 Studio 確認帳號、完整說明、上傳狀態、公開對象與內容揭露 | 在作品清單按影片連結定位。待審時保留 ID，審核完成後重新整理，核對 Everyone |
| X | 核對登入帳號和近期影片，加入原檔與文案，等上傳進度結束 | 只按一次發布。重新載入個人頁，找到含影片及相符文案的貼文，保存狀態連結 |

瀏覽器作業共用同一個桌面時要依序執行。只回收本次工作建立且確認完成的分頁，保留其他分頁及未送出的草稿。帳號或權限不符時停止該站。平台因觀眾設定而限制留言時，保留原設定並回報原因。

## 開發時遇到的問題

| 現象 | 處理方式 |
| --- | --- |
| 重製後的影片無法通過大小檢查 | 核對新版素材並更新清單。保留舊發布紀錄，避免重製觸發自動重發 |
| Instagram 首頁載入逾時 | 首頁導航先等到連線開始載入，再核對實際登入狀態。只在尚未分享的導航階段有限重試 |
| TikTok 編輯器自動帶入檔名 | 等平台完成初始化，取代預填文字，再比對全文、字數和預覽。內容不足以確認時停在發布前 |
| X 已送出但回覆逾時 | 查帳號動態的影片與文案，找到唯一符合的貼文再補寫連結 |
| YouTube 已公開，留言仍關閉 | 將留言驗收獨立處理。留言查詢失敗時只重查設定，絕不重傳影片 |

## 離線範例：兩個工作同時拿到同一支影片

以下是從批次流程抽出的教學範例。另存為 demo.py，以 Python 3 執行。只使用記憶體資料庫，不需要帳號，也不會發文。正式版須使用持久化資料庫，才能在重新開機後繼續核對。

```python
import sqlite3

db = sqlite3.connect(":memory:")
db.execute("""CREATE TABLE jobs (
    platform TEXT, account TEXT, work_id TEXT, state TEXT, receipt TEXT,
    PRIMARY KEY (platform, account, work_id)
)""")

def claim(key):
    with db:
        return db.execute(
            "INSERT OR IGNORE INTO jobs VALUES (?, ?, ?, 'pending', NULL)",
            key
        ).rowcount == 1

def confirm(key, receipt):
    if not receipt.strip():
        raise ValueError("Missing receipt")
    with db:
        return db.execute(
            """UPDATE jobs SET state='verified', receipt=?
               WHERE platform=? AND account=? AND work_id=? AND state='pending'""",
            (receipt, *key)
        ).rowcount == 1

key = ("TikTok", "demo", "quiet-moments-02")
assert claim(key)
assert not claim(key)  # A timeout must not create a second submission.
assert confirm(key, "demo-video-id")
assert not claim(key)
assert claim(("X", "demo", "quiet-moments-02"))
print("OK")
```

同一作品換了剪輯版本，仍沿用原作品識別碼。雜湊用來辨認檔案版本。若需要再次發布，先由操作者核對原貼文與重發目的。

## 打包和測試

桌面版本以 platform_app.py 為入口，使用 PyInstaller 的 ProjectAB-OneClick.spec 打包。打包前核對版本、集數清單和 Edge 發布元件。以下命令在具備完整原始碼與依賴的開發目錄執行。本頁只附離線範例。

```powershell
python -m unittest discover -p "test_*.py"
node test_tab_cleanup.js
node test_tiktok_audience.js
node test_tiktok_studio.js
node test_tiktok_visibility.js
python -m PyInstaller --noconfirm ProjectAB-OneClick.spec
```

驗收時測試第 100、101、1000 集及超出上限的輸入，再模擬檔案被替換、登入失效、按發布後斷線、審核中和程式重啟。檢查已確認的工作會被略過，結果不明的工作會停下來，不會重複上架。

## 實例：Through the Alps

Quiet Moments 第二集是獨立單片。V4 為 16 秒直式動畫，1080 × 1920、24 fps。先核對 384 幀與六個切點，檢查木橋、列車、蝴蝶、姐妹表情和天鵝，再聽完整環境聲。五個平台共用同一份影片，文案按各站調整。

> We came for the mountains. Bella stopped for a butterfly. 🦋

這次實測中，YouTube 公開後的留言原本關閉，在 Studio 開啟並重載後確認所有人可留言。TikTok 在審核期間一度顯示 Only me，待審核結束後重載才確認 Everyone。這兩項都需要獨立於檔案上傳結果驗收。

[YouTube](https://www.youtube.com/shorts/-scfitHnu0E) · [Facebook](https://www.facebook.com/reel/1151554257505179/) · [Instagram](https://www.instagram.com/project.ab.twins/reel/Dg32-WJqe3D/) · [TikTok](https://www.tiktok.com/@project.alice.bella/video/7718621255015976213) · [X](https://x.com/projectab_twins/status/2131950306800066735)

公開文件僅保留製作流程、離線範例及公開作品連結。授權資料、瀏覽器設定檔、進度資料庫、診斷截圖與影片原檔均留在本機。
