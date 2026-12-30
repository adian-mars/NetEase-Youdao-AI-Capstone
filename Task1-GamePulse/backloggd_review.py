from pathlib import Path
import json
from datetime import datetime, timezone
from contextlib import closing
from desk import PG, local_uri

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "exports" / "sources"


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "backloggd_seed.json"
    if not path.exists():
        write_page([])
        return
    records = json.loads(path.read_text("utf-8-sig"))
    with closing(PG(local_uri())) as db:
        for game, examples in [
            ("1203220", [(9, "The downside is the steep learning curve"), (71, "完全增加玩家上手难度"), (165, "对新手并不友好")]),
            ("2767030", [(49, "play with friends and it can be a realy fun time"), (57, "Better with friends"), (307, "game fun with friends")]),
        ]:
            for rank, excerpt in examples:
                rows = db.execute("""select p.t,p.body,p.url from review_set r join posts p
                    on p.id=r.pid and p.rev=r.rev where p.src='steam' and p.game=? and r.rank_no=?""",
                    (game, rank)).fetchall()
                [(t, body, url)] = rows
                if excerpt not in body or not url.startswith("https://steamcommunity.com/"):
                    raise ValueError((game, rank))
                records.append(dict(game=game, date=datetime.fromtimestamp(t, timezone.utc).date().isoformat(),
                                    url=url, text=excerpt, source="Steam", kind="原文摘录"))
    write_page(records)


def write_page(records):
    page = (ROOT / "backloggd_template.html").read_text("utf-8-sig")
    for name in ("Backloggd_Review.html", "Backloggd_Batch.html"):
        (OUT / name).write_text(page.replace("__DATA__", json.dumps(records,ensure_ascii=False).replace("<",r"\u003c")), "utf8")
    print("Built", len(records), "records")


if __name__ == "__main__":
    build()
