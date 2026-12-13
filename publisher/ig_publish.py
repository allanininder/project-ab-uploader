"""Account-scoped Instagram adapter sharing the hourly publisher's safety records."""
import os
import sqlite3
import threading
import time
from pathlib import Path

import msvcrt
from ig_browser_driver import Browser
from publish_text import social_text, validate

ACCOUNT = 'project.ab.twins'
DATA = Path(os.environ['LOCALAPPDATA']) / 'ProjectAB-IG-Hourly' / ACCOUNT
SENT = '已分享 Reel'
PENDING = '待核對 · 曾送出 Instagram 分享'
HOUR = 3600


def _schema(db):
    db.execute('create table if not exists ig_publications(account text, n integer, state text, id text, primary key(account,n))')
    db.execute('create table if not exists progress(n integer, s text, state text, id text, primary key(n,s))')


def sync_history(db):
    """Read the hourly history and mirror only this account's records to progress."""
    _schema(db)
    history = DATA / 'history.sqlite'
    if history.exists():
        with sqlite3.connect(history.resolve().as_uri() + '?mode=ro', uri=True) as source:
            rows = source.execute("select ep,state from posts where state in ('sent','pending')").fetchall()
        for n, state in rows:
            label = SENT if state == 'sent' else PENDING
            db.execute('insert or ignore into ig_publications values(?,?,?,?)', (ACCOUNT, n, label, ''))
            if state == 'sent':
                db.execute('update ig_publications set state=? where account=? and n=? and state=?', (SENT, ACCOUNT, n, PENDING))
    db.execute("""insert into progress(n,s,state,id)
        select n,'Instagram',state,id from ig_publications where account=?
        on conflict(n,s) do update set state=excluded.state,id=excluded.id""", (ACCOUNT,))
    db.commit()


def publish_instagram(db_path, episode, video, stop=None, progress=lambda text: None):
    stop = stop if stop is not None else threading.Event()
    DATA.mkdir(parents=True, exist_ok=True)
    lock = (DATA / 'running.lock').open('a+b')
    try:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return '已有 Instagram 每小時發布程式執行中，請稍後再試'
        try:
            return _publish(db_path, episode, video, stop, progress)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        lock.close()


def _publish(db_path, episode, video, stop, progress):
    browser = None
    claimed = False
    result = None
    try:
        n = int(episode['episode'])
        history = DATA / 'history.sqlite'
        with sqlite3.connect(history) as h:
            h.execute('create table if not exists posts(ep integer primary key,state text,stamp real)')
        with sqlite3.connect(db_path) as db:
            sync_history(db)
            row = db.execute('select state from ig_publications where account=? and n=?', (ACCOUNT, n)).fetchone()
            if row:
                return row[0]
        with sqlite3.connect(history) as h:
            last = h.execute("select max(stamp) from posts where state='sent'").fetchone()[0]
        delay = max(0, last + HOUR - time.time()) if last is not None else 0
        if stop.is_set() or (delay and stop.wait(delay)):
            return '已暫停，尚未分享'
        validate(episode, 'Instagram')
        job = {'id': n, 'account': ACCOUNT, 'caption': social_text(episode), 'media_path': str(video)}
        browser = Browser(DATA / 'Edge', DATA / 'receipts', stop, progress)
        browser.prepare(job)

        def claim():
            nonlocal claimed
            if stop.is_set():
                raise RuntimeError('已暫停，尚未分享')
            with sqlite3.connect(db_path) as db:
                db.execute('attach database ? as hourly', (str(history),))
                db.execute('begin immediate')
                db.execute('insert into ig_publications values(?,?,?,?)', (ACCOUNT, n, PENDING, ''))
                db.execute("insert into progress values(?,'Instagram',?,'') on conflict(n,s) do update set state=excluded.state,id=excluded.id", (n, PENDING))
                db.execute("insert into hourly.posts values(?,'pending',?)", (n, time.time()))
                db.commit()
            claimed = True

        proof = browser.submit(job, claim)
        with sqlite3.connect(db_path) as db:
            db.execute('attach database ? as hourly', (str(history),))
            db.execute('begin immediate')
            db.execute('update ig_publications set state=?,id=? where account=? and n=?', (SENT, str(proof), ACCOUNT, n))
            db.execute("update progress set state=?,id=? where n=? and s='Instagram'", (SENT, str(proof), n))
            db.execute("update hourly.posts set state='sent',stamp=? where ep=?", (time.time(), n))
            db.commit()
        result = SENT
    except Exception as exc:
        result = (PENDING + '；請先到 IG 核對，勿重試：' if claimed else '尚未分享，準備失敗：') + str(exc)
    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
    return result
