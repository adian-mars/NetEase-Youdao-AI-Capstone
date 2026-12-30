const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/Web.html','utf8');
class El{
 constructor(){this.children=[]}
 append(x){this.children.push(x)}
 replaceChildren(){this.children=[]}
 focus(){} scrollIntoView(){}
}
const ui=Object.fromEntries([...html.matchAll(/ id="(.*?)"/g)].map(x=>[x[1],new El()]));
const form=new El(),document={getElementById:id=>ui[id],createElement:()=>new El(),querySelector:()=>form,querySelectorAll:()=>Object.values(ui)};
const sent=[];
const fetch=async (url,opts)=>{
 if(url==='/status')return {json:async()=>({ready:true})};
 const o=JSON.parse(opts.body);sent.push(o);
 return {ok:true,json:async()=>({query:'示例',found:3,kept:2,at:'2026-12-20T00:00:00Z',models:2,tokens:120,verdict:'证据不足',msg:o.q+'回复',sources:[{title:'测试',url:'https://example.org',excerpt:'摘要'}]})}
};
const ctx={document,fetch,AbortSignal,confirm:()=>true};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ctx);
(async()=>{
 await new Promise(r=>setImmediate(r));
 assert(ui.send.disabled);
 ui.post.value='测试的公开原帖';ui.paid.checked=true;ui.paid.onchange();
 async function send(q){ui.q.value=q;await form.onsubmit({preventDefault(){}})}
 await send('@grok 核查');assert.equal(ui.sources.children.length,1);
 assert(ui.post.readOnly);assert(!ui.save.disabled);
 for(let n=1;n<6;n++)await send('追问'+n);
 assert.equal(sent[5].history.length,4);
 ui.history.children[1].children[2].children[0].onclick();
 await send('回到首轮');
 assert.equal(sent.at(-1).history.length,1);assert.equal(sent.at(-1).history[0].q,'@grok 核查');
 ui.root.onclick();await send('@grok 新问题');assert.equal(sent.at(-1).history.length,0);
 ui.new.onclick();assert.equal(ui.history.children.length,0);assert(ui.send.disabled);
 console.log('PASS web UI simulation: consent, cited answer, last four turns, branch, reset');
})().catch(e=>{console.error(e);process.exitCode=1});

