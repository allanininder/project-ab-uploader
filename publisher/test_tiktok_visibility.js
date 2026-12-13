// Offline VM fixture: no browser, account, or publication calls.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('oneclick_assets/ab-oneclick-core.js', 'utf8');
const start = source.indexOf('async function activateTikTokStudio(');
const end = source.indexOf('async function readTab(', start);
assert(start >= 0 && end > start, 'activateTikTokStudio must precede readTab');
const code = source.slice(start, end);

async function run({minimized=false, visibleAfter=0, origin='https://www.tiktok.com', pathname='/tiktokstudio/upload'}={}) {
  const calls=[]; let now=1000, probes=0;
  const tabs={
    get:async id=>{calls.push(['tabs.get',id]);return {id,windowId:42,active:true}},
    update:async(id,opts)=>{calls.push(['tabs.update',id,{...opts}]);return {id,windowId:42}}
  };
  const windows={
    get:async id=>{calls.push(['windows.get',id]);return {id,state:minimized?'minimized':'normal'}},
    update:async(id,opts)=>{calls.push(['windows.update',id,{...opts}]);return {id,...opts}}
  };
  class FakeDate extends Date {static now(){return now}}
  const context={URL,Date:FakeDate,setTimeout:()=>1,clearTimeout:()=>{},chrome:{tabs,windows},location:{origin,pathname,href:origin+pathname},document:{hidden:true,visibilityState:'hidden'},
    tabCall:(method,...args)=>tabs[method](...args),
    delay:async ms=>{calls.push(['delay',ms]);now+=ms},
    onTab:async(id,fn,args,world)=>{
      calls.push(['onTab',id,world,Array.from(args)]);probes++;
      context.document.hidden=probes<=visibleAfter;
      context.document.visibilityState=context.document.hidden?'hidden':'visible';
      return fn(...args);
    }};
  vm.createContext(context);vm.runInContext(code,context);
  let error;try{await context.activateTikTokStudio(7)}catch(e){error=e}
  return {calls,probes,error,elapsed:now-1000};
}

(async()=>{
  const result=await run({minimized:true,visibleAfter:2});
  assert.ifError(result.error);
  assert.deepStrictEqual(result.calls.slice(0,4),[
    ['tabs.get',7],['windows.get',42],['windows.update',42,{state:'normal'}],['tabs.update',7,{active:true}]
  ]);
  assert.deepStrictEqual(result.calls[4],['windows.update',42,{focused:true}]);
  assert.equal(result.probes,3);
  assert(result.calls.filter(c=>c[0]==='onTab').every(c=>c[1]===7 && c[2]==='ISOLATED' && c[3].length===0));
  assert(result.calls.filter(c=>c[0]==='delay').every(c=>c[1]===500));
  const active=await run();
  assert.ifError(active.error);
  assert(active.calls.some(c=>c[0]==='tabs.update' && c[1]===7 && c[2].active===true),'active tab must still be selected');
  assert(!active.calls.some(c=>c[0]==='windows.update' && 'state' in c[2]));
  for(const options of [{visibleAfter:Infinity},{origin:'https://example.com'},{pathname:'/tiktokstudio/content'}]){
    const rejected=await run(options);
    assert(rejected.error && rejected.error.message.includes('已停在發布前'),String(rejected.error));
    assert(rejected.elapsed>=11000 && rejected.elapsed<=13000,`unexpected timeout ${rejected.elapsed}`);
    assert(rejected.probes>0 && rejected.probes<30);
  }
  const hidden=await run({visibleAfter:Infinity});
  const wrongUrl=await run({pathname:'/tiktokstudio/content'});
  assert(hidden.error.message.includes('背景或被遮蔽'),hidden.error.message);
  assert(wrongUrl.error.message.includes('網址不是 TikTok Studio 上傳頁'),wrongUrl.error.message);
  assert.notEqual(hidden.error.message,wrongUrl.error.message);

  const ctx={};vm.createContext(ctx);vm.runInContext(code,ctx);
  const candidates=[{id:1},{id:2},{id:3}], episode={episode:33};
  const skipped=[], visited=[];
  const found=await ctx.findTikTokDraft(candidates,episode,async(candidate,ep)=>{
    assert.strictEqual(ep,episode);visited.push(candidate.id);
    if(candidate.id===1)throw Error('inaccessible');
    return candidate.id===2;
  },async(candidate,error)=>skipped.push([candidate.id,error.message]));
  assert.strictEqual(found,candidates[1]);
  assert.deepStrictEqual(visited,[1,2,3]);
  assert.deepStrictEqual(skipped,[[1,'inaccessible']]);
  const allSkipped=[];
  const absent=await ctx.findTikTokDraft(candidates,episode,async()=>{throw Error('inaccessible')},async c=>allSkipped.push(c.id));
  assert.strictEqual(absent,undefined);
  assert.deepStrictEqual(allSkipped,[1,2,3]);
  await assert.rejects(ctx.findTikTokDraft(candidates,episode,async candidate=>candidate.id!==1,async()=>{}),/同一集有多個相符的草稿/);
  console.log('TikTok visibility offline fixtures passed');
})().catch(e=>{console.error(e);process.exitCode=1});
