"use strict";
async function runOneEpisode(){
 const panelUrl=location.href;
 async function closeCompletedPanel(){
  // getCurrent only identifies this extension page. Edge may omit Tab.url
  // without the broad tabs permission. Never look up the active user tab.
  const self=await chrome.tabs.getCurrent();
  if(self?.id==null || location.href!==panelUrl || (self.url && self.url!==panelUrl))return;
  if(panelUrl!==chrome.runtime.getURL("ab-oneclick.html")+"#"+config.ticket)return;
  await chrome.tabs.remove(self.id);
 }
 const config=await (await fetch(chrome.runtime.getURL("ab-oneclick-job.json"),{cache:"no-store"})).json();
 if(location.hash.slice(1)!==config.ticket || Date.now()>config.expires)throw Error("請從桌面工作台重新開啟本集");
 const endpoint="http://127.0.0.1:"+Number(config.port)+"/"+config.ticket;
 async function notify(action,body={}){
  const response=await fetch(endpoint+"/"+action,{method:"POST",headers:{"Content-Type":"text/plain"},body:JSON.stringify(body),credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(10000)});
  if(!response.ok)throw Error("桌面工作台無法接收進度");
  return response.json();
 }
 const job=await notify("start");
 // Older packaged desktop builds do not accept telemetry; do not block publishing.
 globalThis.abDiagnostic=body=>notify("diagnostic",body).catch(()=>{});
 if(job.youtubeCommentId){
  let state;
  try{state=await updateStudioComments(job.youtubeCommentId)}
  catch(error){state="留言待核對 · "+error.message}
  const saved=await notify("result",{site:"YouTube",state});
  await notify("done");
  $("#note").textContent=saved.state;
  await closeCompletedPanel();
  return;
 }
 const ep=publishingEpisode(job.episode);
 ep.disclose=job.disclose;
 const lines=[];
 const completed=[];
 let bytes;
 const loadBytes=async()=>{
  if(!bytes){
   const res=await fetch(endpoint+"/media",{credentials:"omit",cache:"no-store"});
   if(!res.ok)throw Error("工作台無法提供原片");
   bytes=new Uint8Array(await res.arrayBuffer());
   if(bytes.length!==ep.size)throw Error("影片大小不符");
  }
  return bytes;
 };
 await navigator.locks.request("project-ab-publishing",{ifAvailable:true},async lock=>{
  for(const site of job.sites){
   $("#note").textContent="第 "+ep.episode+" 集 · "+site;
   let state="待核對",link="",claimed=false,event="result";
   try{
    if(!lock)throw Error("另一個 Edge 發布面板正在執行");
    log=await chrome.storage.local.get(null);
    const k=key(ep.episode,site);
    if(!log[k] && site==="X")log[k]={profile:"https://x.com/projectab_twins"};
    let found=false;
    if(job.reconcileOnly || ((!log[k]?.state || (site==="TikTok" && log[k]?.tiktokPublic!==true)) && site!=="Instagram"))
     found=await reconcileReceipt(ep,site,true);
    const verifiedRetry=job.verifiedRetry.includes(site) && log[k]?.state!=="已送出" && !(site==="TikTok" && log[k]?.tiktokReceipt);
    const allowPublish=job.reconcileOnly
     ? job.retryBeforeSubmit && !found && !log[k]?.tiktokReceipt && !log[k]?.tiktokClickTriggeredAt && log[k]?.state!=="已送出"
     : !log[k]?.state || verifiedRetry;
    if(allowPublish){
     if(!(await notify("claim",{site})).claimed){lines.push(site+" · 已有工作紀錄");continue}
     claimed=true;
     const xProgress=site==="X"?{
      stage:phase=>notify("stage",{site,phase}),
      acknowledge:()=>notify("result",{site,state:"平台已回覆送出",link:""}),
     }:undefined;
     await publish(ep,site,loadBytes,{attended:true,confirmedRetry:verifiedRetry,xProgress});
    }
    if(site!=="Instagram" && log[k]?.state==="已送出" && !/^https:\/\//.test(log[k]?.message||"")){
     try{await reconcileReceipt(ep,site,true)}catch{/* A missing permalink leaves the platform acknowledgement intact. */}
    }
    const entry=job.reconcileOnly && !found && !claimed ? {} : log[k]||{};
    state=site==="TikTok" ? (entry.tiktokPublic===true && entry.state==="已送出" ? "TikTok Studio 已核對公開" : (entry.state==="已送出" ? "待核對" : (entry.state||"待核對"))) : (entry.state==="已送出"?"平台已回覆送出":(entry.message||entry.state||"待核對"));
    link=entry.tiktokReceipt||entry.instagramReceipt||(/^https:\/\//.test(entry.message||"")?entry.message:"");
   }catch(error){
    event=claimed?"result":"defer";
    state=(claimed?"待核對 · ":"尚未開始 · ")+error.message;
   }
   let saved;
   try{saved=await notify(event,{site,state,link})}
   catch{saved=await notify(event,{site,state,link})}
   lines.push(site+" · "+saved.state);
   if((site==="TikTok" && saved.state==="TikTok Studio 已核對公開") || (site==="X" && saved.state==="平台已回覆送出"))completed.push(site);
  }
 });
 await notify("done");
 $("#note").textContent=lines.join("\n");
 if(completed.length===job.sites.length){
  try{await cleanupPublishedTabs(ep,completed)}catch{}
  // The result was acknowledged by the desktop before this job panel closes.
  await closeCompletedPanel();
 }
}
runOneEpisode().catch(error=>document.getElementById("note").textContent=error.message);
