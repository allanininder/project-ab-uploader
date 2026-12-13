const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync(__dirname+'/oneclick_assets/ab-oneclick-core.js','utf8');
const fn=source.slice(source.indexOf('async function cleanupPublishedTabs'),source.indexOf('let episodes='));
async function run(state,publicFlag,url,episode=35,site='TikTok'){
 const removed=[];
 const ctx={URL,log:{'35/TikTok':{state,tiktokPublic:publicFlag}},key:(n,s)=>n+'/'+s,
 chrome:{storage:{session:{get:async()=>({'ab-owned-tab/4':{id:4,episode,site}}),remove:async()=>{}}}},
 tabCall:async(method,id)=>method==='get'?{url}:removed.push(id)};
 vm.createContext(ctx);vm.runInContext(fn,ctx);
 await ctx.cleanupPublishedTabs({episode:35},['TikTok']);return removed;
}
(async()=>{
 assert.deepStrictEqual(await run('已送出',true,'https://www.tiktok.com/tiktokstudio/content'),[4]);
 for(const args of [
  ['待核對',true,'https://www.tiktok.com/tiktokstudio/content'],
  ['已送出',false,'https://www.tiktok.com/tiktokstudio/content'],
  ['已送出',true,'https://www.tiktok.com/tiktokstudio/upload'],
  ['已送出',true,'https://example.com/'],
  ['已送出',true,'https://www.tiktok.com/tiktokstudio/content',34],
  ['已送出',true,'https://www.tiktok.com/tiktokstudio/content',35,'X'],
 ])assert.deepStrictEqual(await run(...args),[]);
 const runner=fs.readFileSync(__dirname+'/oneclick_assets/ab-oneclick-runner.js','utf8');
 assert(runner.indexOf('await notify("done")')<runner.indexOf('await cleanupPublishedTabs'));
 assert(runner.includes('completed.length===job.sites.length'));
 console.log('Tab cleanup tests passed: public owned tab only; drafts, uncertain, other episodes/platforms preserved.');
})().catch(e=>{console.error(e);process.exitCode=1});
