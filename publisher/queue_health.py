ACKNOWLEDGED = {'已人工核對公開', '平台已回覆送出', '已送出公開發布，待處理', 'Facebook 已接收 Reel 發布要求，待處理'}

def acknowledged(site, result):
    prefix = site + ' · '
    state = result[len(prefix):] if result.startswith(prefix) else result
    if site == 'TikTok':
        return state in {'已人工核對公開', 'TikTok Studio 已核對公開'}
    return state in ACKNOWLEDGED

def preflight(db, sites):
    if 'Facebook' in sites and db.execute("""select 1 from settings a join settings b
            on a.v=b.v where a.k='token' and b.k='facebook_rejected_token'""").fetchone():
        return 'Facebook 授權已失效。請先到「更多 → 平台帳號 → Facebook」重新連接，或取消勾選 Facebook。尚未開始本批發布。'
    return ''
