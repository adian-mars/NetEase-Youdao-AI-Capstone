"""Static, synthetic-only, offline product walkthrough."""
from pathlib import Path
from main import seed,DEMO_END
from engine import connect,analyze,pack
from sources import GAMES
from workflow import propose

db=connect(":memory:")
seed(db)
cards=[]
for game in GAMES:
    for g in analyze(db,game,DEMO_END,q95=100):
        key=propose(db,g)
        cards.append(db.execute("select data from drafts where id=?",(key,)).fetchone()[0])
page=Path(__file__).with_name("template.html").read_text(encoding="utf8")
Path(__file__).with_name("GamePulse.html").write_text(page.replace("/*DATA*/[]","["+",".join(cards)+"]"),encoding="utf8")
