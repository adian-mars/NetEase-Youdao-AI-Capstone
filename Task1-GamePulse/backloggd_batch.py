"""Offline batch evaluation of an exported list, without adding pilot summaries."""
from collections import Counter
from pathlib import Path
import argparse
import os
import re
import psycopg
from cross_platform import (GAMES, RULES, draft, dump, encode, local_uri, period,
                            read, report, samples, search, topics)

def passage(text):
    if not topics(text) or topics(text[:500]):
        return text
    i=min(re.search(RULES[k][0],text,re.I).start() for k in topics(text))
    return text[i-220:i+260]

def analyze_file(path):
    os.environ.update(OTEL_SDK_DISABLED="true",LANGCHAIN_TRACING_V2="false",LANGSMITH_TRACING="false")
    all_rows=samples([path])
    rows=[]
    for i,r in enumerate(all_rows,1):
        if r["text"].strip().casefold()=="this review contains spoilers":
            continue
        text=passage(r["text"])
        if text!=r["text"]:
            r.update(full_text=r["text"],text=text,kind="长评局部摘录")
        rows.append(dict(r,index=i,match=None))
    cache=path.parent/"vectors.json"
    vectors=read(cache) if cache.exists() else {}
    candidates=[r for r in rows if topics(r["text"])]
    missing=sorted({r["text"] for r in candidates}-vectors.keys())
    if missing:
        vectors.update(zip(missing,encode(missing,cpu=True),strict=True))
        dump(cache,vectors)
    with psycopg.connect(local_uri(),options="-c default_transaction_read_only=on") as db:
        for r in candidates:
            r["match"]=search(db,r,vectors[r["text"]])
    for r in rows:r.pop("full_text",None)
    pairs=[r for r in rows if r["match"]]
    for r in pairs:
        r["agent"]=draft(r)
    order={"周内":0,"边界日待核":1,"跨期":2}
    pairs.sort(key=lambda r:(order[period(r["date"])],r["game"],-r["match"]["score"]))
    counts=Counter((r["game"],period(r["date"])) for r in pairs)
    summary=f'<section><h2>本批次 · 不含手工补录的试点概述</h2><p>导出 {len(read(path))} 条，按原帖编号去重后 {len(all_rows)} 条，剔除剧透占位 {len(all_rows)-len(rows)} 条。按两个话题初筛后有 {len(candidates)} 条进入向量检索，匹配到 {len(set(r["match"]["url"] for r in pairs))} 篇不同的 Steam 原帖。</p>'
    for g,name in GAMES.items():
        summary+=f'<p><b>{name}</b>　可用 {sum(x["game"]==g for x in rows)} 条　'+ '　'.join(f'{k}配对 {counts[g,k]}' for k in order)+'</p>'
    summary+='<p>若前五百字符未出现目标词，补查首次命中处附近的段落。不同评论可命中同一篇 Steam 原帖。边界日与跨期配对不计入周内结果。未匹配可能来自语言或话题覆盖不足。</p></section>'
    page=report(pairs).replace(f'Backloggd {len(pairs)} 条',f'Backloggd 可用 {len(rows)} 条').replace('</header>','</header>'+summary).replace('未配对样本保留在下方。','未配对样本收录在同名 JSON 中。')
    (path.parent/'Backloggd_Analysis.html').write_text(page,'utf8')
    dump(path.parent/'Backloggd_Analysis.json',rows)
    print(len(rows),len(candidates),len(pairs),counts,len(set(r['match']['url'] for r in pairs)))
    for r in pairs:
        print(r["index"],r["date"],r["match"]["score"],r["match"]["topic"],r["match"]["date"])
    assert all([v for k,v in r['agent']['stages']]==['OK']*4 for r in pairs)
    assert page.count('<article>')==len(pairs)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('file',type=Path)
    analyze_file(parser.parse_args().file)
