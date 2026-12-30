const assert=require('node:assert/strict');
const fs=require('fs'), path='exports/sources/Backloggd_Review.html';
const html=fs.existsSync(path)?fs.readFileSync(path,'utf8'):fs.readFileSync('backloggd_template.html','utf8').replace('__DATA__','[]');
const js=html.split('<script>')[1].split('</script>')[0];
const element=()=>({append(){},style:{},setCustomValidity(){}});
const ids={};
const doc={createElement:element,getElementById:id=>ids[id]??=element()};
const {parse,seed,pending,selected}=new Function('document',js+'\nreturn {parse,seed,pending,selected}')(doc);
assert.ok([0,10].includes(seed.length));
const raw='Header\n\nTester\n\nreviewed Naraka: Bladepoint\n\nPlayed\n\non\n\nWindows PC\n\nDec 09, 2026\n\nHello\n\n0 Likes\n\n 0\nOpen review\n\nTest2 reviewed Marvel Rivals\nCompleted\nDec 25, 2026\nGreat!\n1 Like 0 Open review';
const rich='<a href="https://backloggd.com/u/Tester/review/112/">';
assert.equal(parse(raw,rich)[0].url,'https://backloggd.com/u/Tester/review/112/');
assert.equal(parse(raw)[1].game,'2767030');
assert.equal(parse(raw)[1].text,'Great!');
assert.equal(parse(raw.replace('Dec 09','Feb 31')).length,1);
for(let i=0;i<2;i++){
 ids.raw.onpaste({clipboardData:{getData:k=>k==='text/html'?rich:raw}});
 ids.raw.value=raw;ids.add.onclick();
}
assert.equal(pending.length,2);assert.equal(pending[1].check.disabled,true);
pending[0].check.checked=true;pending[0].check.onchange();assert.equal(selected().length,1);
console.log('PASS');
for(let i=0;i<250;i++){
 const check={disabled:false,checked:false};
 pending.push({check,r:{url:'https://backloggd.com/u/demo/review/'+(2000+i)+'/'}});
}
ids.all.onclick();
assert.equal(selected().length,251);
assert.equal(pending[1].check.checked,false);
assert.equal(ids.all.disabled,true);
assert.equal(ids.save.disabled,false);
ids.none.onclick();
assert.equal(selected().length,0);
assert.equal(ids.save.disabled,true);
ids.all.onclick();
assert.equal(selected().length,251);
console.log('PASS 251 selected, 1 skipped, cleared and reselected');
async function recoveryTests(){
 let store=null,written='';
 const storage={getItem:()=>store,setItem:(k,s)=>{store=s}};
 const picker=async()=>({name:'example.json',createWritable:async()=>({write:async s=>{written=s},close:async()=>{}}),getFile:async()=>({text:async()=>written})});
 function openPage(local=storage,save=picker){
  const ui={};
  const document={createElement:element,getElementById:id=>ui[id]??=element()};
  const page=new Function('document','localStorage','showSaveFilePicker',js+'\nreturn {pending,selected,restore,update}')(document,local,save);
  return {...page,ui};
 }
 const rows=Array.from({length:252},(_,i)=>({game:'1203220',date:'2026-12-11',source:'Backloggd',text:'test'+i,kind:'列表摘录',url:i?'https://backloggd.com/u/demo/review/'+(2000+i)+'/':''}));
 const first=openPage();
 first.restore(JSON.stringify(rows));first.ui.all.onclick();
 const second=openPage();
 assert.equal(second.pending.length,252);
 assert.equal(second.selected().length,251);
 assert.equal(second.pending[0].check.disabled,true);
 await second.ui.save.onclick();
 assert.deepEqual(JSON.parse(written),rows.slice(1));
 assert.match(second.ui.status.textContent,/回读核对 251/);
 await second.ui.backup.onclick();
 assert.equal(JSON.parse(written).rows.length,252);
 const backup=written;
 const denied=openPage({getItem:()=>null,setItem:()=>{throw Error('quota')}},async()=>{throw {name:'AbortError'}});
 denied.restore(backup);denied.ui.all.onclick();
 assert.match(denied.ui.storage.textContent,/已满/);
 await denied.ui.save.onclick();
 assert.match(denied.ui.status.textContent,/取消/);
 assert.equal(JSON.parse(denied.ui.preview.value).length,251);
 const fallback=openPage(storage,null);fallback.ui.download={click(){}};
 await fallback.ui.save.onclick();
 assert.match(fallback.ui.status.textContent,/无法确认/);
 assert.equal(fallback.ui.fallback.hidden,false);
 const bad=openPage(storage,async()=>({...await picker(),getFile:async()=>({text:async()=>''})}));
 await bad.ui.save.onclick();assert.match(bad.ui.status.textContent,/无法确认/);
 console.log('PASS reload, selection, backup, export readback, cancellation, quota, fallback, mismatch');
}
recoveryTests().catch(e=>{console.error(e);process.exitCode=1});

