const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/ThreadLens.html','utf8');
class Element{
 constructor(){this.children=[];this.selectedIndex=0;this.classList={add(){},remove(){}}}
 append(x){this.children.push(x)}
 replaceChildren(){this.children=[]}
 focus(){}
 scrollIntoView(){}
 get text(){return [this.textContent,...this.children.map(x=>x.text)].join(' ')}
}
const ui=Object.fromEntries([...html.matchAll(/ id="(.*?)"/g)].map(x=>[x[1],new Element()]));
const form=new Element(),document={getElementById:id=>ui[id],createElement:()=>new Element(),querySelector:s=>s==='form'?form:new Element(),querySelectorAll:()=>[]};
vm.runInNewContext([...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(x=>x[1]).join('\n'),{document});
function send(q,date){ui.q.value=q;ui.date.value=date||'2026-03-20';form.onsubmit({preventDefault(){}})}
function action(n,i){ui.feed.children[n*2-1].children.at(-1).children[i].onclick()}
send('@grok 这是真的吗？','2025-04-28');send('法国火灾呢？','2025-04-29');send('停电原因是什么？');
assert.match(ui.sources.text,/专家组终报/);
action(2,0);send('出处？');assert.match(ui.sources.text,/Verificat/);assert.doesNotMatch(ui.sources.text,/终报/);assert.match(ui.feed.text,/你 → #2/);
action(1,1);assert.match(ui.trace.text,/#1 · 2025-04-28/);assert.match(ui.target.text,/#4/);
ui.fail.checked=true;send('停电原因是什么？');assert.match(ui.state.text,/未完成/);ui.fail.checked=false;send('有来源吗？');assert.match(ui.sources.text,/Verificat/);
send('@grokabc 真的？');assert.match(ui.trace.text,/未触发/);
ui.root.onclick();send('出处？');assert.match(ui.trace.text,/未触发/);
ui.missing.checked=true;ui.missing.onchange();send('@grok 总结原帖');assert.match(ui.trace.text,/缺上下文/);assert.equal(ui.feed.children.length+ui.sources.children.length,0);
ui.scene.selectedIndex=1;ui.scene.onchange();send('@grok 这是真的吗？');assert.match(ui.sources.text,/EFE/);
ui.scene.selectedIndex=2;ui.scene.onchange();send('@grok 这是真的吗？','2026-12-20');assert.match(ui.trace.text,/冲突/);
console.log('PASS simulated DOM: branch, snapshot, timeout, mention, root, visibility, scene switch')
;(async()=>{
 let requests=0;
 const sandbox={document,AbortSignal,location:{protocol:'http:'},fetch:async(path,options)=>{
 if(path==='/status')return {json:async()=>({ready:true})};
 requests++;
 assert.equal(path,'/ask');
 assert.equal(JSON.parse(options.body).date,'2025-04-28');
 return {ok:true,json:async()=>({topic:'all',state:'DeepSeek · 核查',msg:'首日只确认停电。',refs:[],tokens:123})}
 }};
 vm.runInNewContext([...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(x=>x[1]).join('\n'),sandbox);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(ui.live.disabled,false);
 ui.scene.selectedIndex=0;ui.scene.onchange();ui.live.checked=true;ui.date.value='2025-04-28';
 await form.onsubmit({preventDefault(){}});
 assert.match(ui.trace.text,/123 tokens/);
 ui.q.value='@grok 查住址';await form.onsubmit({preventDefault(){}});
 assert.equal(requests,1);console.log('PASS mock online UI and preflight')
})().catch(e=>{console.error(e);process.exitCode=1});
