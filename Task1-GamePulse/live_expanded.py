"""Local DeepSeek run for three pre-reviewed pairs. Never sends URLs or usernames."""
import hashlib
import os
import sys
from expanded_batch import ROOT,ALL,draft,read,dump,escape
from workflow import provider
from deepseek_key import saved

CASES=[(44,"平衡性"),(75,"社区氛围"),(341,"性能优化")]

def signature(r):
    text='|'.join([r['game'],r['date'],r['text'],r['match']['text'],r['match']['topic']])
    return hashlib.sha256(text.encode()).hexdigest()

def run_batch():
    os.environ.update(OTEL_SDK_DISABLED='true',LANGCHAIN_TRACING_V2='false',LANGSMITH_TRACING='false')
    if provider()[0]!='deepseek' or not (saved() or os.getenv('DEEPSEEK_API_KEY')):
        raise SystemExit('当前环境无法访问 DeepSeek 密钥。请在保存密钥的 Windows 用户下运行。')
    pairs=read(ROOT/'Expanded_pairs.json')
    dest=ROOT/'DeepSeek'
    dest.mkdir(exist_ok=True)
    cards=[]
    for idx,topic in CASES:
        r=next(x for x in pairs if x['index']==idx and x['match']['topic']==topic)
        key=signature(r)
        if key!=EXPECTED[idx]:
            raise SystemExit('输入内容变更，停止发送。')
        path=dest/(key+'.json')
        if path.exists():
            a=read(path)
        else:
            ledger=[]
            try:
                a=draft(r,live=True,rules=ALL,ledger=ledger)
            except Exception as exc:
                print(topic,type(exc).__name__,'未通过，已停止。请求尝试次数',len(ledger))
                with (dest/'failures.log').open('a',encoding='utf8') as f:
                    f.write(f'{idx} {type(exc).__name__} {ledger}\n')
                raise SystemExit(1) from None
            dump(path,a)
        d=a['result']
        tokens=sum(u.get('total_tokens') or 0 for u in a['usage'])
        print(topic,len(a['usage']),'calls',tokens,'reported tokens')
        cards.append('<article><h2>'+escape(d['title'])+'</h2><p>'+escape(d['angle'])+'</p><p>'+escape(d['risk'])+'</p>'+
                     ''.join('<blockquote>'+escape(c['text'])+'<br>'+escape(c['quote'])+'</blockquote>' for c in d['claims'])+
                     f'<small>DeepSeek · {len(a["usage"])} calls · {tokens} reported tokens</small></article>')
        (dest/'Live.html').write_text('<!doctype html><meta charset="utf-8"><title>DeepSeek 复核</title><style>body{max-width:860px;margin:auto;font:16px/1.8 system-ui}article{padding:20px;border-bottom:1px solid #abc}blockquote{color:#09655b}</style><h1>跨平台选题 · 待人工审核</h1>'+''.join(cards),'utf8')
    print(dest/'Live.html')

EXPECTED={44: '39656bce50dd46181a24be193c1e70389f9266fa64cc8171cde4c5249955f5c3', 75: 'cfacefb61d696aa73efe7a5aed773b1626d224d9667740ebdab5eef5ebca0967', 341: '3225acae82af362136b5ac781efa15dacbd04e73f8d90e8e603a37776a104556'}
if __name__=='__main__':run_batch()
