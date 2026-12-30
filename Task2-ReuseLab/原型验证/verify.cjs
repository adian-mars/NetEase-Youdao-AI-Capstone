const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
function run(file,extra=''){
 const html=fs.readFileSync(__dirname+'/'+file+'.html','utf8'),el={};
 class E{constructor(){this.children=[];this.value='';this.textContent=''}append(...x){this.children.push(...x)}replaceChildren(){this.children=[]}setAttribute(){} set selectedIndex(i){this.idx=i;if(this.options)this.value=this.options[i]} get selectedIndex(){return this.idx||0}}
 for(let [,id] of html.matchAll(/id="([^"]+)"/g))el[id]=new E();
 for(let [,id,list] of html.matchAll(/<select id="([^"]+)"[^>]*>(.*?)<\/select>/g))el[id].options=Array.from(list.matchAll(/<option>(.*?)<\/option>/g),m=>m[1]);
 const document={getElementById:k=>el[k],createElement:()=>new E(),createTextNode:s=>s,addEventListener:()=>{}};
 const ctx={document,performance,window:{scrollTo(){}},crypto:require('crypto'),assert};
 vm.runInNewContext(html.split('<script>')[1].split('</script>')[0]+extra,ctx);return {el,ctx}
}
let {el:e}=run('复投核验助手');
function click(t){let b=e.actions.children.find(b=>b.textContent===t);assert(b,t);b.onclick()}
function role(v){e.role.value=v;e.role.onchange()}
function approve(){role('投手');click('提交签核');role('品牌审批人');click('确认并生成交接单');assert.equal(e.status.textContent,'已确认')}
click('改用原片并缩期');approve();e.day.onclick();assert.match(e.ticket.innerHTML,/已失效/);
role('达人运营');click('重新确认平台状态');e.boost.checked=false;e.boost.onchange();assert.match(e.rank.children[0].textContent,/付款/);e.rank.children[0].onclick();e.confirmDate.onclick();assert.match(e.reviewMsg.textContent,/请检查/);
e.absent.onclick();assert.equal(e.status.textContent,'待处理');e.boost.checked=true;e.boost.onchange();e.rank.children[0].onclick();e.confirmDate.onclick();assert.equal(e.status.textContent,'可送审');
e.week.onclick();assert.match(e.notice.textContent,/7 天/);e.week.onclick();assert.match(e.notice.textContent,/1 天/);click('重新确认平台状态');approve();role('达人运营');click('模拟撤销平台权限');assert.match(e.ticket.innerHTML,/已失效/);
e.reset.onclick();e.mode.value='原帖加热';e.mode.onchange();role('达人运营');click('补充延期凭据至 1 月 21 日');e.conflicting.onclick();e.all.children[6].onclick();e.confirmDate.onclick();approve();assert.match(e.ticket.innerHTML,/01-21/);
let results=[];for(let i=0;i<3;i++){let v=run('匿名复核实验',';globalThis.receipt=out');v.el.group.selectedIndex=i;v.el.start.onclick();for(let j=0;j<60;j++){v.el.choices.children.at(-1).onclick();v.el.next.onclick()}assert(!v.el.save.disabled);results.push(v.ctx.receipt)}
let {ctx}=run('实验结果汇总');let data=results.flatMap(x=>ctx.valid(x));assert.equal(data.filter(x=>x.correct).length,18);assert.throws(()=>ctx.valid(results[0].slice(1)));assert(ctx.stats(data).every(x=>x[1]===60)); console.log('PASS: prototype state, dates, review, 3 groups x 60 cases, scoring and incomplete-record rejection')
