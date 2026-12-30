"""Source adapters. Store no user profiles. All times are UTC epoch seconds."""
import datetime as dt
import json
import re
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from urllib.error import HTTPError, URLError

GAMES = {"2767030": ["Marvel Rivals", "MarvelRivals", "漫威争锋"],
         "1203220": ["Naraka Bladepoint", "NarakaBladepoint", "永劫无间"]}
STEAM = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
SKY = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"


def get(url, params):
    req = Request(url+"?"+urlencode(params), headers={"User-Agent":"GamePulseCapstone/0.1"})
    for attempt in range(4):
        wait = 2**attempt
        try:
            with urlopen(req, timeout=15) as response:
                return json.load(response)
        except HTTPError as e:
            if e.code != 429 and e.code < 500 or attempt == 3:
                raise
            retry = e.headers.get("Retry-After", "")
            if retry.isdigit():
                wait = max(wait, int(retry))
                if wait > 120:
                    raise
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(wait)


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00","Z")


def sky_windows(alias,start,end,fetch,depth=0):
    """Split full pages by time. Refuse gaps at the minimum resolution."""
    page=fetch(SKY,dict(q=alias,sort="latest",since=iso(start),until=iso(end),limit=100))
    rows=page["posts"]
    if len(rows)<100 and not page.get("cursor"):
        yield from rows
        return
    if end-start<=60 or depth>=12:
        raise ValueError("sky incomplete window")
    mid=(start+end)//2
    yield from sky_windows(alias,start,mid,fetch,depth+1)
    yield from sky_windows(alias,mid,end,fetch,depth+1)


def collect(game, source, start, end, fetch=get, limit=25):
    """Refuse incomplete windows. Caller advances checkpoint only after commit."""
    aliases = GAMES[game] if source == "sky" else [None]
    for alias in aliases:
        cursor = ""
        for _ in range(limit):
            if alias:
                for r in sky_windows(alias,start,end,fetch):
                    rec = r["record"]
                    body = rec["text"]
                    if re.sub(r"\W","",alias.lower()) not in re.sub(r"\W","",body.lower()):
                        continue
                    did, _, key = r["uri"][5:].split("/")
                    link = "https://bsky.app/profile/"+quote(did,safe=":")+"/post/"+quote(key)
                    t = int(dt.datetime.fromisoformat(rec["createdAt"]).timestamp())
                    yield (r["uri"], t, t, (rec.get("langs") or ["und"])[0], body, link)
                break
            else:
                edit = source == "edits"
                args = dict(appid=int(game), languages=["all"], filter=2 if edit else 1,
                            purchase_type=1, num_per_page=100, cursor=cursor or "*")
                if not edit:
                    args.update(date_range_start=start,date_range_end=end-1)
                data = fetch(STEAM, {"input_json":json.dumps(args)})
                page = data.get("response", data)
                if not page and "response" in data:
                    break
                rows = page.get("reviews", [])
                if "reviews" not in page and page.get("query_summary",{}).get("num_reviews") != 0:
                    raise ValueError("unexpected Steam response")
                for r in rows:
                    t = int(r["timestamp_created"])
                    u = int(r["timestamp_updated"])
                    if edit and u < start:
                        break
                    sid = str(int(r["author"]["steamid"]))
                    link = f"https://steamcommunity.com/profiles/{sid}/recommended/{game}/"
                    yield (str(r["recommendationid"]), t, u, r["language"], r["review"], link)
                if edit and rows and int(rows[-1]["timestamp_updated"]) < start:
                    break
            nxt = page.get("cursor")
            if not rows or not nxt:
                break
            if nxt == cursor:
                raise ValueError("repeated cursor")
            cursor = nxt
        else:
            raise ValueError("window truncated; reduce range")


def sync(db, now, fetch=get):
    from engine import ingest,digest
    db.execute("""create table if not exists sync_counts(
        game text,src text,stop bigint,received int,added int,edited int,unchanged int,
        fresh int,primary key(game,src,stop))""")
    db.commit()
    for game in GAMES:
        for src in ("steam","sky","edits"):
            last = db.execute("select max(stop) from runs where game=? and src=? and status='ok'",
                              (game,src)).fetchone()[0]
            if last and now-last < (21600 if src=="edits" else 1800):
                continue
            start = last-7200 if last else now-(21600 if src=="edits" else 7*86400)
            count = 0
            try:
                batch = list(collect(game,src,start,now,fetch))
                added=edited=fresh=0
                origin="steam" if src=="edits" else src
                for row in batch:
                    pid=digest(game+":"+origin+":"+row[0])
                    exists=db.execute("select 1 from posts where id=?",(pid,)).fetchone()
                    changed=ingest(db, game, origin, row)
                    count+=changed
                    if changed and not exists:
                        added+=1
                        if last is not None and last<=row[1]<now:
                            fresh+=1
                    else:
                        edited+=changed
                db.execute("insert into sync_counts values(?,?,?,?,?,?,?,?)",
                           (game,src,now,len(batch),added,edited,len(batch)-count,fresh if last is not None else None))
                status = "ok"
            except Exception as e:
                db.rollback()
                status = type(e).__name__+" "+str(e)[:120]
                count = 0
            db.execute("insert into runs values(?,?,?,?,?,?)",(game,src,start,now,count,status))
            db.commit()
            print(game,src,count,status)
