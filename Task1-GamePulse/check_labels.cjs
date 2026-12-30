const fs=require('node:fs'), assert=require('node:assert/strict');
const code=fs.readFileSync("Label_pilot.html","utf8").split("<script>")[1].split("</script>")[0];
const els={},element=()=>({children:[],value:'',append(x){this.children.push(x)},replaceChildren(){this.children=[]},add(){},click(){}});
const document={getElementById:k=>els[k]??=element(),createElement:element};
const map=new Map(),store={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)};
const run=new Function('document','window','localStorage','Option','setTimeout','URL',code+`
return {items,answers,idx}
`);
function boot(){return run(document,{scrollTo(){}},store,function(){},()=>{},{createObjectURL(){return ''}})}
let initial=boot();assert.equal(initial.items.length,30);
els.save.onclick();assert.equal(map.size,0);
for(let i=0;i<30;i++){els.state.children[3].onclick();els.mood.children[4].onclick();els.save.onclick()}
els.export.onclick();assert.equal(JSON.parse(els.raw.value).answers.length,30);assert.equal(Object.keys(boot().answers).length,30);
console.log("30 mock answers exported and restored in memory");
