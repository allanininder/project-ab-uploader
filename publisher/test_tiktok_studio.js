const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('oneclick_assets/ab-oneclick-core.js','utf8');
const code=source.slice(source.indexOf('function tiktokStudioReceipt('),source.indexOf('async function reconcileReceipt('));
const ep={caption:'Caption'}; const title='Title';
function test(audience, text='', owner='project.alice.bella', count=1){
 const rows=[];
 for(let i=0;i<count;i++){
  const link={innerText:'Title Caption',href:'https://www.tiktok.com/@'+owner+'/video/123'};
  const row={innerText:`Title Caption ${audience} ${text}`,querySelectorAll:s=>s==='button'?[{innerText:audience}]:[link]};
  link.closest=()=>row; rows.push(link);
 }
 const ctx={URL,location:{origin:'https://www.tiktok.com',pathname:'/tiktokstudio/content'},document:{querySelectorAll:()=>rows}};
 vm.createContext(ctx);vm.runInContext(code,ctx);return ctx.tiktokStudioReceipt(ep,[title]);
}
assert.equal(test('Everyone').state,'已送出');
assert.equal(test('Everyone','Content under review').state,'審核中');
assert.equal(test('Only me').state,'私人');
assert.equal(test('Everyone','Restricted').state,'待核對');
assert.equal(test('Everyone','','other').state,'待核對');
assert.equal(test('Everyone','','project.alice.bella',2).state,'待核對');
assert.equal(test('Friends').state,'待核對');
console.log('TikTok Studio offline fixtures passed');
