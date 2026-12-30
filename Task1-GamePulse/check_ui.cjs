const fs=require('node:fs'),assert=require('node:assert/strict');
const guest=process.argv.includes('--guest');
const html=fs.readFileSync(guest?'GamePulse_Guest.html':'GamePulse_Offline.html','utf8');
const code=html.split('<script>')[1].split('</script>')[0];
assert(!code.includes("fetch("));
const items={},element=()=>({dataset:{},classList:{toggle(){}},children:[],value:'',innerHTML:''});
for(const m of html.matchAll(/id="(\w+)"/g))items[m[1]]=element();
items.tabs.children=Array.from({length:guest?3:5},element);
const doc={getElementById:k=>items[k],querySelector:()=>element(),querySelectorAll:()=>[]};
const run=new Function('document','window','localStorage','assert','guest',code.replace(/reload\(\)\s*$/,'')+`
return (async()=>{
 await reload();assert.equal(rows.length>0,!guest);assert.ok(report);
 for(const [i,label] of ['每日样本量','话题提及量排行','每日提及量','选题标题','人工标注进度'].slice(0,guest?3:5).entries()){
 $('tabs').children[i].onclick();assert.ok($(i===3?'editor':'panels').innerHTML.includes(label),label);
 }
 $('game').value='永劫无间';$('game').onchange();$('tabs').children[1].onclick();
 $('panels').onclick({target:{closest:()=>({dataset:{trend:'0'}})}});
 assert.equal(view,2);assert.ok(metric);
 console.log("Offline navigation OK", rows.length,report.stats[''].total);
})()`);
run(doc,{}, {getItem:()=>null},assert,guest).catch(e=>{console.error(e);process.exitCode=1});
