const assert=require('node:assert/strict'),fs=require('node:fs');
const js=fs.readFileSync('GamePulse_Cases.html','utf8').split('<script>')[1].split('</script>')[0];
let saved=null;
function load(){
 const e=()=>({children:[],setAttribute(){},append(b){this.children.push(b)}}),ids={};
 const doc={createElement:e,getElementById:id=>ids[id]??=e()};
 const store={getItem:()=>saved,setItem:(k,v)=>saved=v};
 const count=new Function('document','localStorage',js+'\nreturn ()=>accepted().length')(doc,store);
 return {ids,count};
}
let {ids,count}=load();
ids.tabs.children[2].onclick();ids.reason.value='check';ids.reason.oninput();ids.accept.onclick();
assert.equal(count(),0);ids.revise.onclick();ids.accept.onclick();assert.equal(count(),1);
assert.equal(load().count(),1);ids.title.oninput();assert.equal(count(),0);
ids.hold.onclick();assert.equal(count(),0);ids.reject.onclick();assert.equal(count(),0);
ids.tabs.children[0].onclick();ids.accept.onclick();assert.equal(count(),0);
console.log('PASS review guard, edits, decisions and reload');
