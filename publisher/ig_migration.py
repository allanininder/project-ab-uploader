"""Preserve the old account's receipts before switching the workbench to Twins."""
from ig_publish import ACCOUNT, sync_history


def activate_twins(db):
    with db:
        row = db.execute("select v from settings where k='ig_active_account'").fetchone()
        if not row:
            db.execute("""create table if not exists ig_legacy_progress(
                account text,n integer,state text,id text,primary key(account,n))""")
            db.execute("""insert or ignore into ig_legacy_progress
                select 'project.alicebella',n,state,id from progress where s='Instagram'""")
            db.execute("delete from progress where s='Instagram'")
            db.execute("insert into settings values('ig_active_account',?)", (ACCOUNT,))
            db.execute("insert or ignore into settings values('ig_completed_range_pending','1')")
        elif row[0] != ACCOUNT:
            raise ValueError('IG 帳號設定不同，請先核對工作台資料')
        sync_history(db)
        # Actual sent/pending receipts are imported; missing rows are not success.


def set_completed_range(db, last):
    if not isinstance(last,int) or not 0 <= last <= 100:
        raise ValueError('完成集數必須介於 0 至 100')
    with db:
        for n in range(1, last+1):
            db.execute("insert or ignore into ig_publications(account,n,state,id) values(?,?,?,?)",
                       (ACCOUNT,n,'使用者確認已完成 · 略過重發',''))
        db.execute("""insert or replace into progress(n,s,state,id)
            select n,'Instagram',state,id from ig_publications where account=?""",(ACCOUNT,))
        db.execute("insert or replace into settings values('ig_completed_range_pending','0')")
        db.execute("insert or replace into settings values('ig_user_completed_through',?)",(str(last),))
