import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from qa_fixtures import EP
from unittest.mock import Mock

import desk
from oneclick import publish_episode


def main():
    receipts = [dict(episode=n, site=s, url=f"https://example.invalid/{s}/{n}",
                     public=(n, s) != (19, "X"))
                for n in range(1, 24) for s in (*desk.SITES, "Instagram")]
    with sqlite3.connect(":memory:") as db:
        desk.setup(db)
        db.execute("insert into progress values(22,'Facebook','草稿','old-draft')")
        db.execute("insert into progress values(21,'X',?,?)", (desk.PUBLIC,"newer-link"))
        desk.apply_audit(db, receipts)
        assert db.execute("select prior_id from publication_audit where n=22 and s='Facebook'").fetchone() == ("old-draft",)
        assert db.execute("select id from progress where n=21 and s='X'").fetchone() == ("newer-link",)
        assert db.execute("select state from progress where n=19 and s='X'").fetchone()[0] != desk.PUBLIC
        assert db.execute("select count(*) from progress where state=?", (desk.PUBLIC,)).fetchone() == (91,)
        db.execute("update progress set state='後續人工修正' where n=22 and s='Facebook'")
        desk.apply_audit(db,receipts)
        assert db.execute("select state from progress where n=22 and s='Facebook'").fetchone()[0] == "後續人工修正"

    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        dbpath=Path(tmp)/"progress.db"
        with closing(sqlite3.connect(dbpath)) as dst:
            original=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tmp)/"empty.db"
            if len(sys.argv)>1 and not original.is_file():
                raise FileNotFoundError(original)
            if original.is_file():
                with closing(sqlite3.connect(original.as_uri()+"?mode=ro",uri=True)) as src:
                    src.backup(dst)
            desk.setup(dst)
            desk.apply_audit(dst,receipts)
            assert dst.execute("select count(*) from progress where n=23 and state=?", (desk.PUBLIC,)).fetchone() == (4,)
        edge=Mock(side_effect=AssertionError("Should skip an already published episode"))
        result=publish_episode(dbpath,EP[22],None,False,edge)
        assert result.count(desk.PUBLIC)==4
        edge.assert_not_called()
    print("Verified historical receipts, exception handling, manual edits, migration and four-platform duplicate guard.")

if __name__=="__main__":
    main()
