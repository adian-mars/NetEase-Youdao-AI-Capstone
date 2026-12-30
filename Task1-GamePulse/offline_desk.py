"""Build a standalone, local-only review copy. No server, API requests or profile URLs."""
from pathlib import Path
import json
from desk import load_items,summary

ROOT=Path(__file__).parent

def build():
    rows=load_items(7)
    for x in rows:
        for entry in x["meta"].values():
            entry.pop("url",None)
    html=(ROOT/"desk.html").read_text("utf8")
    a=html.index("async function api(")
    b=html.index("let view=",a)
    html=html[:a]+"""const snapshot="""+json.dumps(rows,ensure_ascii=False).replace("<","\\u003c")+""";
async function api(path,body){
 const list=structuredClone(snapshot);
 for(const x of list){
   if(!x.draft)continue;
   const key='gamepulse.offline.'+x.id;
   let local=[];try{local=JSON.parse(localStorage.getItem(key)||'[]')}catch{}
   if(local.length){x.history=local.concat(x.history);Object.assign(x,local[0])}
   if(path==='/review/'+x.id){
     if(x.version!==body.version)throw Error('草稿已变化，请刷新');
     local.unshift({...body,version:x.version+1,updated:Math.floor(Date.now()/1000)});
     localStorage.setItem(key,JSON.stringify(local));return local[0]
   }
   if(path==='/export/'+x.id&&x.status==='已采纳')return x;
 }
 if(path==='/analytics')return __REPORT__;
 if(path==='/topics')return list;
 throw Error('此操作在离线版不可用')
}
"""+html[b:]
    html=html.replace('__REPORT__',json.dumps(summary(7),ensure_ascii=False).replace("<","\\u003c")).replace("['state','batch']","['state']")
    html=html.replace('<meta charset="utf-8">','''<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'">''')
    html=html.replace('<main>', '<main><div class="warn">离线快照 · 审核仅存于当前浏览器，不同步工作台。请及时导出已采纳的方案。只读查看未生成样本，不调用 API。请勿公开分发评论原文。</div>')
    html=html.replace('<select id="days"','<select disabled id="days"').replace('<button id="batch"','<button hidden id="batch"')
    html=html.replace("!x.draft?'<input","false?'<input")
    a=html.index(" if(!d){")
    b=html.index(" $('editor').innerHTML=x.flags",a)
    html=html[:a]+""" if(!d){$('editor').innerHTML='<h3>候选证据预览</h3><p>尚未生成 AI 草稿。可筛选“待审核”查看现有草稿。</p>';return}
"""+html[b:]
    html=html[:html.index('function preview(')]+html[html.index("$('reload').onclick"):]
    html=html[:html.index('<dialog')]+html[html.index('<script>'):]
    assert 'fetch(' not in html and '__TOKEN__' not in html and 'steamcommunity.com/profiles/' not in html
    (ROOT/"GamePulse_Offline.html").write_text(html,encoding="utf8")
    # Guest view has no draft records, author links, or review permissions.
    guest=html[:html.index("const snapshot=")]+"""const snapshot=[];
async function api(path){
 if(path==='/analytics')return """+html.split("if(path==='/analytics')return ",1)[1].split(";\n",1)[0]+""";
 if(path==='/topics')return [];
 throw Error('只读访问')
}
"""+html[html.index("let view="):]
    guest=guest.replace("<button>选题审核</button><button>系统评测</button>","")
    guest=guest.replace("离线快照 · 审核仅存于当前浏览器，不同步工作台。请及时导出已采纳的方案。只读查看未生成样本，不调用 API。请勿公开分发评论原文。","访客视图 · 仅展示历史样本的汇总数据，无原文、生成或审核权限。<a href='GamePulse_Cross.html'>查看跨平台话题复核 ↗</a>　<a href='GamePulse_Cases.html'>进入三组真实选题审核演练 →</a>")
    guest=guest.replace("当前没有可审核的方案，需足够的独立帖子及有效片段。","访客视图不提供草稿。")
    guest=guest.replace("count();show(visible.find(x=>x.id===active));dashboard()","count();dashboard();if(report)$('dates').textContent=report.dates[0]+' UTC 起的七天 · 按原帖去重'")
    assert 'localStorage' not in guest and 'fetch(' not in guest
    (ROOT/"GamePulse_Guest.html").write_text(guest,encoding="utf8")
    print(len(rows),sum('draft' in x for x in rows))

if __name__=="__main__":
    build()
