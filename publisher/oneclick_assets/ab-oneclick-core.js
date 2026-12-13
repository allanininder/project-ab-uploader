const instagramAccount="project.alicebella";

const sites={

 YouTube:"https://studio.youtube.com/channel/UCBxQysztHMnV679hBRXOSIA",

 Instagram:`https://www.instagram.com/${instagramAccount}/`,

 Facebook:"https://business.facebook.com/latest/reels_composer/?asset_id=1387630351108185",

 TikTok:"https://www.tiktok.com/tiktokstudio/upload",

 X:"https://x.com/compose/post"

};

const $=s=>document.querySelector(s);

const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));

const tabRetryDelays = [250, 500, 1000, 2000, 4000, 4000, 4000];

function tabBusy(error) {

 return /^Tabs cannot be edited right now\b/i.test(error?.message || "");

}

async function tabCall(method, ...args) {

 for (let attempt = 0; ; attempt++) {

  try {

   return await chrome.tabs[method](...args);

  } catch (error) {

   if (!tabBusy(error) || attempt === tabRetryDelays.length) throw error;

   await delay(tabRetryDelays[attempt]);

  }

 }

}

async function closeProbe(id) {

 try {

  await tabCall("remove", id);

 } catch (error) {

  // A cleanup failure must not invalidate an observed publication receipt.

  console.warn("Project AB: could not close verification tab", id, error.message);

 }

}

// Only tabs created by this publisher in this browser session are eligible.
async function cleanupPublishedTabs(ep, sites){
 const owned=await chrome.storage.session.get(null);
 for(const [marker, owner] of Object.entries(owned)){
  if(!marker.startsWith("ab-owned-tab/") || owner?.episode!==ep.episode || !sites.includes(owner.site))continue;
  const entry=log[key(ep.episode,owner.site)];
  if(entry?.state!=="已送出" || (owner.site==="TikTok" && entry.tiktokPublic!==true))continue;
  try{
   const tab=await tabCall("get",owner.id), url=new URL(tab.url);
   const finished=owner.site==="TikTok" ? url.origin==="https://www.tiktok.com" && url.pathname.replace(/\/$/,"")==="/tiktokstudio/content" :
    owner.site==="X" && url.origin==="https://x.com" && url.pathname.replace(/\/$/,"")==="/home";
   if(!finished)continue; // Preserve draft editors and tabs navigated elsewhere.
   await tabCall("remove",owner.id);
   await chrome.storage.session.remove(marker);
  }catch{/* Cleanup must not turn a successful publication into a failed one. */}
 }
}

let episodes=[],log={},tabs={},running=false,paused=false;

let initialized=false;

const key=(n,s)=>s==="Instagram" ? `${n}/${s}/${instagramAccount}` : `${n}/${s}`;

function publishingEpisode(ep){

 const number=Number(ep.episode);

 if(!Number.isSafeInteger(number)||number<1||typeof ep.title!=="string"||!ep.title.trim())throw Error("集數或標題缺漏，請檢查 episodes.json");

 const text=ep.title.trim(), prefix=String(number).padStart(3,"0")+"｜";

 const match=/^(\d+)\s*([｜|])\s*/u.exec(text);

 if(match&&match[2]==="｜"&&Number(match[1])!==number)throw Error("標題集數與 episodes.json 不符："+text);

 const originalTitle=match&&Number(match[1])===number?text.slice(match[0].length).trim():text;

 if(!originalTitle)throw Error("第 "+number+" 集缺少標題");

 return {...ep,episode:number,instagramAccount,originalTitle,title:prefix+originalTitle};

}

function receiptTitles(ep,site){

 const saved=log[key(ep.episode,site)]?.submittedTitle;

 return saved?[saved]:[...new Set([ep.title,ep.originalTitle].filter(Boolean))];

}

function status(n,s){return n<=2&&s!=="Instagram"?"已送出":log[key(n,s)]?.state||"待上傳"}

function done(n){return Object.keys(sites).every(s=>status(n,s)==="已送出")}

function confirmMissing(ep,site){

 const label=site+" 第 "+ep.episode+" 集";

 const question=site==="Instagram"

  ?"已在 @"+instagramAccount+" 確認第 "+ep.episode+" 集沒有已發布、排程或處理中的 Reel？確定後只送出一次。"

  :"已確認 "+label+" 沒有已發布、排程或處理中的影片？只重試這個平台。";

 return confirm(question);

}

async function retryMissing(ep,site){

 if(!confirmMissing(ep,site))return;

 const label=site+" 第 "+ep.episode+" 集";

 await navigator.locks.request("project-ab-publishing",{ifAvailable:true},async lock=>{

  if(!lock)throw Error("另一個發布作業正在執行");

  log=await chrome.storage.local.get(null);

  if(!["待核對","需處理"].includes(status(ep.episode,site))){render();return}

  running=true;paused=false;render();

  try{

   $("#note").textContent="正在核對 "+label;

   if(await reconcileReceipt(ep,site,true))return;

   if(paused)return;

   const bytes=await episodeBytes(ep);

   if(paused)return;

   await record(ep.episode,site,"需處理","已確認未發布，正在補發");

   await publish(ep,site,()=>bytes,{recoverFinal:site==="Facebook",confirmedRetry:site==="Instagram"});

  }catch(error){

   if(status(ep.episode,site)!=="已送出")await record(ep.episode,site,status(ep.episode,site)==="待核對"?"待核對":"需處理",error.message);

  }finally{running=false;$("#note").textContent=label+" · "+status(ep.episode,site);render()}

 });

}

async function confirmReceipt(ep,site){

 if(!confirm("已在 "+site+" 核對第 "+ep.episode+" 集已發布？"))return;

 await navigator.locks.request("project-ab-publishing",{ifAvailable:true},async lock=>{

  if(!lock)throw Error("另一個發布作業正在執行");

  log=await chrome.storage.local.get(null);

  if(["待核對","需處理"].includes(status(ep.episode,site))){

   if(site==="Instagram")await recordInstagramPublished(ep,null,false,"使用者已確認本集發布");

   else await record(ep.episode,site,"已送出","使用者核對");

  }

  else render();

 });

}

async function checkOnly(ep,site){

 await navigator.locks.request("project-ab-publishing",{ifAvailable:true},async lock=>{

  if(!lock)throw Error("另一個作業正在執行，請稍後核對");

  log=await chrome.storage.local.get(null);

  if(status(ep.episode,site)==="已送出"){render();return}

  running=true;paused=false;render();

  try{

   $("#note").textContent=site+" · 正在查詢第 "+ep.episode+" 集";

   if(site==="Facebook"&&log[key(ep.episode,site)]?.apiVideo){

    const found=await fbApiStatus(ep);$("#note").textContent=found?"Facebook 已確認發布":log[key(ep.episode,site)].message;return;

   }

   const found=await reconcileReceipt(ep,site,true);

   $("#note").textContent=found?site+" · 已確認本集已發布":"本機尚無本集的 "+site+" 發布成功回覆。請核對後再決定是否補發。";

  }finally{running=false;render()}

 });

}

function eligibleAt(episode){

 // The wait after EP 7 was explicitly waived. Later gaps use the preceding episode only.

 if(episode===8)return 0;

 const previous=episode-1;

 const times=Object.keys(sites).map(site=>log[key(previous,site)])

  .filter(entry=>entry?.state==="已送出")

  .map(entry=>entry.publishedAt??entry.firstConfirmedAt??entry.time)

  .filter(time=>Number.isFinite(time)&&time>0);

 if(times.length)return Math.min(...times)+3600000;

 // Older installations can have a deadline without individual publication times.

 return Number.isFinite(log.nextTime)?log.nextTime:0;

}

async function record(n,s,state,message="",details={}){

 const k=key(n,s),time=Date.now();

 const entry={...log[k],...details,state,message,time};

 if(state==="已送出"&&!entry.firstConfirmedAt){

  entry.firstConfirmedAt=log[k]?.state==="已送出"&&log[k].time>0?log[k].time:time;

 }

 await chrome.storage.local.set({[k]:entry});

 log[k]=entry;

 render();

}

function facebookPhaseText(entry,records){

 if(!entry)return "";

 if(entry.state==="已送出")return "發布已核對";

 const attempt=entry.facebookAttempt;

 const clicked=attempt&&records["fb-click/"+attempt]===true;

 if(entry.facebookRejected)return clicked?"已偵測到分享鍵點擊，平台回報失敗":"平台回報發布失敗";

 if(clicked)return "已偵測到分享鍵點擊，等待公開結果";

 if(entry.beforeSend)return "送出前已停止，草稿待檢查";

 if(attempt&&records["fb-ready/"+attempt]===true)return "曾看到可用的分享鍵，尚未確認是否點擊";

 if(attempt)return "已到分享步驟，尚未確認是否點擊";

 return "";

}

function render(){

 if(!initialized)return;

 const first=episodes.find(e=>!done(e.episode));

 $("#summary").textContent="100 集 · 已送出 "+episodes.filter(e=>done(e.episode)).length+" 集 · "+(first?"目前 EP "+String(first.episode).padStart(3,"0"):"全數完成")+" · 每集首次確認發片後 1 小時續發";

 const query=$("#filter").value.toLowerCase().trim();const body=$("tbody");body.replaceChildren();

 for(const e of episodes){

  if(![e.filename,e.title,String(e.episode)].some(x=>x.toLowerCase().includes(query)))continue;

  const tr=body.insertRow();tr.insertCell().textContent=String(e.episode).padStart(3,"0");

  const details=document.createElement("details"),summary=document.createElement("summary"),p=document.createElement("p");summary.textContent=e.title.split(" | ")[0];p.textContent=e.caption+"\n"+e.filename;details.append(summary,p);tr.insertCell().append(details);

  for(const [label,value] of [["標題",e.title],["內文",e.caption],["完整 IG 文案",e.title+"\n\n"+e.caption]]){

   const copy=document.createElement("button");

   copy.textContent="複製"+label;

   copy.onclick=async()=>{

    try{await navigator.clipboard.writeText(value);$("#note").textContent="已複製第 "+e.episode+" 集"+label+(label==="完整 IG 文案"&&status(e.episode,"Instagram")==="已送出"?"，可貼到原貼文的「編輯」並儲存":"")}

    catch{prompt("請複製第 "+e.episode+" 集"+label,value)}

   };

   details.append(copy);

  }

  const facebook=log[key(e.episode,"Facebook")];

  if(facebook?.state==="已送出"&&facebook.facebookAttempt){

   const phase=document.createElement("p");phase.textContent="Facebook · "+facebookPhaseText(facebook,log);details.append(phase);

  }

  if(facebook?.state==="已送出"&&facebook.message?.startsWith("手動上架，已核對原 Reel · ")){

   const link=document.createElement("a");link.href=facebook.message.slice("手動上架，已核對原 Reel · ".length);

   link.target="_blank";link.rel="noopener";link.textContent="Facebook · 已手動上架";details.append(link);

  }

  const complete=done(e.episode);

  const cell=tr.insertCell();cell.textContent=complete?"已送出":"已確認 "+Object.keys(sites).filter(s=>status(e.episode,s)==="已送出").length+" / 5";

  const igEntry=log[key(e.episode,"Instagram")];

  if(igEntry?.state==="已送出"&&!instagramCaptionVerified(igEntry)){

   const row=document.createElement("p");

   row.textContent=igEntry.instagramCaptionReportedMissing?"IG 已發布 · 原貼文內文待補":igEntry.instagramCaptionMismatch?"IG 已發布 · 公開內文與本集不符":"IG 已發布 · 公開內文待核對";

   (complete?details:cell).append(row);

   const url=storedInstagramReceipt(e);

   if(url){

    const link=document.createElement("a");link.href=url;link.target="_blank";link.rel="noopener";link.textContent="開啟原貼文";row.append(" ",link);

   }

   if(!running&&url){

    const audit=document.createElement("button");audit.textContent="核對公開內文";

    audit.onclick=()=>reviewPublishedInstagram(e).catch(err=>$("#note").textContent=err.message);row.append(audit);

   }else if(!running){

    const attach=document.createElement("button");attach.textContent="指定本集原貼文";

    attach.onclick=()=>reviewPublishedInstagram(e,true).catch(err=>$("#note").textContent=err.message);row.append(attach);

   }

  }

  for(const s of Object.keys(sites)){

   const a=log[key(e.episode,s)];

   if(!a||a.state==="已送出")continue;

   const oldScan=s==="Instagram"&&/^IG (?:貼文清單|清單讀不完整)/.test(a.message||"")||

    s==="Facebook"&&/正在核對已發佈清單|^尚未核對到本集。若/.test(a.message||"");

   const line=document.createElement("p");line.textContent=s+" · "+a.state+" "+(oldScan?"本機尚無分享回覆，請核對後再補發。":a.message||"");cell.append(line);

   if(s==="Facebook"){

    const phase=facebookPhaseText(a,log);

    if(phase)line.append(document.createElement("br"),document.createTextNode(phase));

   }

   if(running)continue;

   if(s==="TikTok"&&["審核中","私人","待核對"].includes(a.state)){
    const check=document.createElement("button");check.textContent="重新核對 TikTok 公開結果";
    check.onclick=()=>checkOnly(e,s).catch(err=>$("#note").textContent=err.message);line.append(check);
   }

   if(["需處理","待核對"].includes(a.state)){

    if(s==="Instagram"||s==="Facebook"){

     const check=document.createElement("button");check.textContent=s==="Facebook"&&a.apiVideo?"查 API 影片狀態":"查本機發布紀錄";

     check.onclick=()=>checkOnly(e,s).catch(err=>$("#note").textContent=err.message);line.append(check);

    }

    const retry=document.createElement("button");retry.textContent="已確認未發布，只重試 "+s;

    retry.onclick=()=>retryMissing(e,s).catch(err=>$("#note").textContent=err.message);line.append(retry);

   }

   if(["待核對","需處理"].includes(a.state)){

    const b=document.createElement("button");b.textContent="已核對此站貼文";

    b.onclick=()=>confirmReceipt(e,s).catch(err=>$("#note").textContent=err.message);line.append(b);

   }

  }

 }

 $("#start").disabled=running||!first;$("#pause").disabled=!running;

 const once=$("#once");

 once.disabled=running||!first;

 once.textContent=first?"只發布第 "+first.episode+" 集":"全數完成";

 once.onclick=first?()=>navigator.locks.request("project-ab-publishing",{ifAvailable:true},lock=>batch(lock,first.episode,true)):null;

}

async function onTab(id,func,args=[],world="ISOLATED"){

 const r=await chrome.scripting.executeScript({target:{tabId:id},func,args,world});

 if(!r.length||r[0].error)throw Error(r[0]?.error?.message||"頁面未回應");return r[0].result;

}

// Only the official Studio editor for the uploaded video can change this setting.
function studioCommentsStep(videoId, action){
 const channel="/channel/UCBxQysztHMnV679hBRXOSIA";
 if(location.origin!=="https://studio.youtube.com" || location.pathname!=="/video/"+videoId+"/edit")
  return "wrong-page";
 const home=document.querySelector('a#home-button');
 if(!home)return "loading";
 if(new URL(home.href).pathname!==channel)return "wrong-channel";

 const visible=el=>!!el.getClientRects().length && getComputedStyle(el).visibility!=="hidden";
 const text=el=>(el.innerText||el.textContent||"").replace(/\s+/g," ").trim();
 const unique=(selector,accept)=>{
  const matches=[...document.querySelectorAll(selector)].filter(el=>visible(el)&&accept(el));
  const leaves=matches.filter(el=>!matches.some(other=>other!==el&&el.contains(other)));
  return leaves.length===1?leaves[0]:null;
 };
 const buttons='button,[role="button"],ytcp-button,ytcp-dropdown-trigger';
 const access=document.querySelector('ytcp-video-visibility-select');
 if(access&&/^(私人|Private)$/i.test(text(access)))return "private";
 const audience=[...document.querySelectorAll('[role="radio"][aria-checked="true"],tp-yt-paper-radio-button[checked]')].filter(visible);
 if(audience.some(el=>/^(是，這是兒童專屬的影片|Yes, it.s made for kids)/i.test(text(el))))return "kids";

 const comment=unique(buttons,el=>/^(留言 (開啟|關閉|暫停)|Comments (On|Off|Pause|Paused))$/i.test(text(el)));
 if(!comment){
  const more=unique(buttons,el=>/^(顯示更多|Show more)$/i.test(text(el))||
   /^(顯示進階設定|Show advanced settings)$/i.test(el.getAttribute("aria-label")||""));
  if(more){more.click();return "loading"}
  return "loading";
 }
 const enabled=/( 開啟| On)$/i.test(text(comment));
 if(action==="read")return enabled?"on":"off";
 const clickable=el=>el&&!el.disabled&&el.getAttribute("aria-disabled")!=="true"&&!el.closest('[disabled],[aria-disabled="true"]');
 const save=unique(buttons,el=>/^(儲存|Save)$/i.test(text(el)));
 if(!save)return "loading";
 if(action==="saving")return enabled&&!clickable(save)?"on":"loading";
 if(!enabled){
  if(clickable(save))return "unsaved";
  const option=unique('[role="option"],tp-yt-paper-item',el=>/^(開啟|On)$/i.test(text(el)));
  if(option&&clickable(option)){option.click();return "changed"}
  if(!clickable(comment))return "locked";
  const menuOpen=[...document.querySelectorAll('[role="option"],tp-yt-paper-item')].some(el=>
   visible(el)&&/^(關閉|暫停|Off|Pause|Paused)$/i.test(text(el)));
  if(!menuOpen)comment.click();
  return "loading";
 }
 if(action!=="save")return "on";
 if(clickable(save)){save.click();return "saving"}
 return "on";
}

async function updateStudioComments(videoId){
 if(!/^[A-Za-z0-9_-]{11}$/.test(videoId))throw Error("YouTube 影片 ID 無效");
 const tab=await tabCall("create",{url:"https://studio.youtube.com/video/"+videoId+"/edit",active:false});
 const waitFor=async action=>{
  const deadline=Date.now()+38000;
  do{
   const current=await tabCall("get",tab.id);
   if(current.status==="complete"){
    if(!current.url?.startsWith("https://studio.youtube.com/video/"+videoId+"/edit"))
     throw Error("請在原 Edge 登入 Project.AB 的 YouTube Studio");
    const state=await onTab(tab.id,studioCommentsStep,[videoId,action]);
    if(state==="changed")action="save";
    if(state==="saving")action="saving";
    if(state==="unsaved")throw Error("Studio 有其他未儲存的變更");
    if(state==="wrong-channel")throw Error("目前 YouTube Studio 頻道與 Project.AB 不符");
    if(state==="wrong-page")throw Error("YouTube Studio 已離開指定影片的編輯頁");
    if(state==="locked")throw Error("YouTube 鎖定此影片的留言選項");
    if(["on","kids","private"].includes(state))return state;
   }
   await delay(550);
  }while(Date.now()<deadline);
  throw Error("Studio 未確認此影片的留言設定");
 };
 try{
  const state=await waitFor("write");
  if(state==="kids")return "兒童專屬，YouTube 停用留言";
  if(state==="private")return "私人影片，YouTube 停用留言";
  await tabCall("reload",tab.id);
  if(await waitFor("read")!=="on")throw Error("重新載入後無法確認留言已開啟");
  return "留言已開啟";
 }finally{await closeProbe(tab.id)}
}

async function activateTikTokStudio(tabId,timeout=12000){
 const deadline=Date.now()+timeout;
 let lastError;
 let reason="Edge 頁面未回應";
 do{
  let timer;
  try{
   const tab=await tabCall("get",tabId);
   const win=await chrome.windows.get(tab.windowId);
   // Restore first. Focusing a minimized window in the same call can leave it hidden.
   if(win.state==="minimized")await chrome.windows.update(tab.windowId,{state:"normal"});
   await tabCall("update",tabId,{active:true});
   await chrome.windows.update(tab.windowId,{focused:true});
   // Only the page can confirm visibility. The probe has no side effects if it completes late.
   const status=await Promise.race([
    onTab(tabId,()=>{
     if(location.origin!=="https://www.tiktok.com" || location.pathname.replace(/\/$/,"")!=="/tiktokstudio/upload")
      return "網址不是 TikTok Studio 上傳頁";
     return document.visibilityState==="visible"?"ready":"TikTok Studio 分頁仍在背景或被遮蔽";
    },[],"ISOLATED"),
    new Promise(resolve=>{timer=setTimeout(()=>resolve("Edge 頁面未回應"),2000)})
   ]);
   if(status==="ready")return;
   reason=tab.status==="loading"?"TikTok Studio 上傳頁仍在載入":status;
  }catch(error){lastError=error;reason="Edge 無法切換分頁或讀取頁面"}
  finally{clearTimeout(timer)}
  await delay(500);
 }while(Date.now()<deadline);
 throw Object.assign(Error(reason+"，已停在發布前",{cause:lastError}),{beforeSend:true});
}

async function findTikTokDraft(candidates,episode,inspect,onSkipped){
 let match;
 for(const candidate of candidates){
  let sameDraft;
  try{sameDraft=await inspect(candidate,episode)}
  catch(error){await onSkipped(candidate,error);continue}
  if(!sameDraft)continue;
  if(match)throw Error("同一集有多個相符的草稿，請保留一個");
  match=candidate;
 }
 return match;
}

async function readTab(id,func,args=[]){

 let timer;

 try{

  return await Promise.race([

   onTab(id,func,args),

   new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("平台頁面核對逾時，請稍後重試")),6000)})

  ]);

 }finally{clearTimeout(timer)}

}

const facebookPageId="61596829974575";

const graphBase="https://graph.facebook.com/v25.0/";

async function metaRequest(url,token,options={}){

 const target=new URL(url);

 if(!["https://graph.facebook.com","https://rupload.facebook.com"].includes(target.origin)||target.username||target.password)throw Error("Meta API 網址不符");

 const response=await fetch(url,{...options,headers:{...options.headers,Authorization:(target.hostname==="rupload.facebook.com"?"OAuth ":"Bearer ")+token},credentials:"omit",redirect:"error",referrerPolicy:"no-referrer",cache:"no-store"});

 const data=await response.json();

 if(!response.ok||data.error||data.success===false)throw Error("Meta API 錯誤 "+(data.error?.code||response.status)+"："+String(data.error?.message||"請核對專頁權限與影片狀態").replaceAll(token,"[隱藏]"));

 return data;

}

async function pageToken(){

 const {fbToken}=await chrome.storage.session.get("fbToken");

 if(!fbToken)throw Error("請在 Facebook API 設定重新連接專頁權杖");

 return fbToken;

}

async function fbApiStatus(ep){

 const id=log[key(ep.episode,"Facebook")]?.apiVideo;

 if(!/^\d+$/.test(id||""))throw Error("沒有可核對的 API 影片編號");

 const {status}=await metaRequest(graphBase+id+"?fields=status",await pageToken());

 if(status?.publishing_phase?.publish_status==="published"){

  await record(ep.episode,"Facebook","已送出","Meta API 已確認發布",{facebookReceipt:"https://www.facebook.com/reel/"+id});return true;

 }

 if(status?.video_status==="error"||Object.values(status||{}).some(x=>x?.status==="error"))

  await record(ep.episode,"Facebook","需處理","Meta 回報影片失敗，請核對影片 "+id,{apiPhase:"failed",beforeSend:false});

 return false;

}

async function fbApiPublish(ep,loadBytes){

 const token=await pageToken(),k=key(ep.episode,"Facebook"),endpoint=graphBase+"me/video_reels";

 let entry=log[k]||{};

 if(entry.apiPhase==="finish"){await fbApiStatus(ep);return}

 if(!ep.title?.trim()||!ep.caption?.trim())throw Error("本集標題或內文空白");

 const bytes=await loadBytes();if(paused)return;

 if(!bytes.length||bytes.length!==ep.size)throw Error("本集影片大小不符");

 if(!entry.apiVideo||entry.apiPhase==="failed"){

  const start=await metaRequest(endpoint,token,{method:"POST",body:new URLSearchParams({upload_phase:"start"})});

  if(!/^\d+$/.test(start.video_id)||new URL(start.upload_url).origin!=="https://rupload.facebook.com")throw Error("Meta 未提供有效的上傳位置");

  await record(ep.episode,"Facebook","需處理","已建立 API 上傳工作",{apiVideo:start.video_id,apiUpload:start.upload_url,apiPhase:"created",apiMode:log.fbApiMode,facebookAttempt:null,facebookRejected:false,beforeSend:true});

  entry=log[k];

 }

 if(entry.apiPhase!=="uploaded"){

  let offset=0;

  if(entry.apiPhase==="uploading"){

   const {status}=await metaRequest(graphBase+entry.apiVideo+"?fields=status",token);

   const raw=status?.uploading_phase?.bytes_transferred??status?.uploading_phase?.bytes_transfered;

   offset=status?.uploading_phase?.status==="complete"?bytes.length:Number(raw??NaN);

   if(!Number.isSafeInteger(offset)||offset<0||offset>bytes.length)throw Error("Meta 尚未確認上傳進度，請稍後再試同一支影片");

  }

  if(offset<bytes.length){

   await record(ep.episode,"Facebook","需處理","上傳本機影片至 Meta",{apiPhase:"uploading"});

   const upload=await metaRequest(entry.apiUpload,token,{method:"POST",headers:{"Content-Type":"application/octet-stream",offset:String(offset),file_size:String(bytes.length)},body:bytes.subarray(offset)});

   if(upload.success!==true)throw Error("Meta 未確認上傳完成");

  }

  await record(ep.episode,"Facebook","需處理","Meta 已接收影片",{apiPhase:"uploaded"});

 }

 if(paused)return;

 const mode=entry.apiMode==="PUBLISHED"?"PUBLISHED":"DRAFT";

 await record(ep.episode,"Facebook","待核對",mode==="DRAFT"?"API 草稿待核對，請在專頁設定 AI 標籤與發布":"API 已進入發布步驟，請核對結果",{apiPhase:"finish",submittedTitle:ep.title,beforeSend:false});

 await metaRequest(endpoint,token,{method:"POST",body:new URLSearchParams({upload_phase:"finish",video_id:entry.apiVideo,video_state:mode,title:ep.title,description:ep.caption})});

 await fbApiStatus(ep);

}

function fbApiSettings(){

 const dialog=document.createElement("dialog"),label=document.createElement("label"),input=document.createElement("input"),mode=document.createElement("select"),note=document.createElement("p");

 label.textContent="Project.AB 專頁存取權杖 ";input.type="password";input.autocomplete="off";label.append(input);

 for(const [value,title] of [["DRAFT","建立草稿，手動核對 AI 標籤"],["PUBLISHED","直接公開（API 不代設 AI 標籤）"]]){

  const option=document.createElement("option");option.value=value;option.textContent=title;mode.append(option);

 }

 mode.value=log.fbApiMode||"DRAFT";

 const save=document.createElement("button"),close=document.createElement("button");

 const disconnect=document.createElement("button");disconnect.textContent="中斷 API 連線";disconnect.disabled=!log.fbApiMode||running;

 disconnect.onclick=async()=>{

  if(running)return;

  await chrome.storage.session.remove("fbToken");

  await chrome.storage.local.remove("fbApiMode");delete log.fbApiMode;

  $("#note").textContent="Facebook API 已中斷。已有影片編號的工作會保留。";dialog.close();

 };

 save.textContent="驗證專頁並啟用";close.textContent="關閉";

 close.onclick=()=>dialog.close();dialog.onclose=()=>{input.value="";dialog.remove()};

 save.onclick=async()=>{

  save.disabled=true;

  try{

   const token=input.value.trim();if(!token)throw Error("請在此輸入專頁權杖");

   const page=await metaRequest(graphBase+"me?fields=id,name",token);

   const asset=new URL(sites.Facebook).searchParams.get("asset_id");

   if(page.id!==facebookPageId&&!(page.id===asset&&page.name==="Project.AB"))throw Error("權杖不屬於指定的 Project.AB 專頁");

   await chrome.storage.session.set({fbToken:token});

   await chrome.storage.local.set({fbApiMode:mode.value});log.fbApiMode=mode.value;

   $("#note").textContent="Facebook API 已連接 "+page.name+" · "+mode.selectedOptions[0].textContent;dialog.close();

  }catch(err){note.textContent=err.message}finally{save.disabled=false}

 };

 dialog.append(label,mode,save,disconnect,close,note);document.body.append(dialog);dialog.showModal();

}

function publicShortInList(titles,listUrl){

 if(location.origin+location.pathname!==listUrl)return null;

 const matches=[];

 for(const row of document.querySelectorAll('ytcp-video-row,[role=row]')){

  const titleLinks=Array.from(row.querySelectorAll('a[href]')).filter(link=>titles.includes(link.textContent.trim()));

  const ids=new Set(titleLinks.map(link=>new URL(link.href)).filter(url=>url.origin===location.origin)

   .map(url=>/^\/video\/([\w-]{11})\/edit\/?$/.exec(url.pathname)?.[1]).filter(Boolean));

  if(ids.size!==1)continue;

  const isPublic=Array.from(row.querySelectorAll('[role=cell]')).some(cell=>/^(公開|Public)$/i.test(cell.innerText.trim()));

  matches.push(isPublic?"https://youtube.com/shorts/"+[...ids][0]:null);

 }

 return matches.length===1?matches[0]:null;

}

function instagramPublishedCaption(ep,permalink,titles=[ep.title]){

 if(location.origin+location.pathname!==permalink)return null;

 const main=document.querySelector('article')||document.querySelector('main');

 if(!main)return null;

 const norm=s=>(s||"").replace(/\s+/g,' ').trim();

 const expected=titles.map(title=>norm(title+" "+ep.caption));

 function hasOnlyOwner(row){

  const profiles=[...row.querySelectorAll("a[href]")].filter(a=>{

   const url=new URL(a.href);

   return url.origin===location.origin && /^\/[\w.]+\/?$/.test(url.pathname) && !/^\/(p|reel|explore)\/?$/.test(url.pathname);

  });

  return profiles.some(a=>norm(a.innerText).replace(/^@/,"").toLowerCase()===ep.instagramAccount) &&

   profiles.every(a=>new URL(a.href).pathname.replace(/\/$/,"").toLowerCase()==="/"+ep.instagramAccount);

 }

 for(const node of main.querySelectorAll('h1,h2,span,div[dir=auto]')){

  if(node.closest('a,button,form')||!node.getClientRects().length||!expected.includes(norm(node.innerText||'')))continue;

  for(let row=node.parentElement;row&&row!==main;row=row.parentElement){

   if(row.querySelector('textarea,video'))break;

   if(hasOnlyOwner(row))return {receipt:permalink};

  }

 }

 if(main===document.querySelector('article')){

  if(main.querySelector('[aria-busy=true],[role=progressbar]'))return null;

  const headings=[...main.querySelectorAll("h1")].filter(el=>el.getClientRects().length&&!el.closest('a,button,form,footer'));

  if(headings.length!==1){

   const ownHeader=[...main.querySelectorAll("header")].some(hasOnlyOwner);

   return ownHeader?{owner:true}:null;

  }

  const heading=headings[0], caption=norm(heading.innerText);

  const truncated=/^(?:loading|載入中|正在載入)[.…。]*$/iu.test(caption)||/(?:…|\.{3})(?:\s*(?:more|更多))?$/iu.test(caption);

  let row=heading.parentElement;

  for(let depth=0;depth<2 && row && row!==main;depth++,row=row.parentElement){

   if(row.querySelector("textarea,video"))break;

   if(hasOnlyOwner(row)){

    if(!caption||truncated||[...main.querySelectorAll("button,[role=button]")].some(el=>/^(?:更多|more|see more)$/iu.test(norm(el.innerText))))return {owner:true};

    return {owner:true,mismatch:!expected.includes(caption),caption};

   }

  }

 }

 return null;

}

function instagramOwnProfile(account){

 function ready(){

  if(location.origin!=="https://www.instagram.com"||!["/"+account,"/"+account+"/reels"].includes(location.pathname.replace(/\/$/,"")))return false;

  const visible=el=>el.getClientRects().length>0;

  if([...document.querySelectorAll('[role=dialog]')].some(visible))return false;

  const profileControls=[...document.querySelectorAll('nav a[href],[role=navigation] a[href]')].filter(el=>{

   if(!visible(el))return false;

   const label=el.getAttribute("aria-label")||el.innerText||"";

   const icon=el.querySelector?.('svg[aria-label],img[alt]');

   return [label,icon?.getAttribute("aria-label"),icon?.getAttribute("alt")].some(text=>/^(?:Profile|Your profile|個人檔案|個人資料|你的個人檔案)$/i.test((text||"").trim()));

  });

  if(profileControls.length)return profileControls.every(el=>{

   const u=new URL(el.href);return u.origin===location.origin&&u.pathname.replace(/\/$/,"")==="/"+account;

  });

  const header=document.querySelector("main header,[role=main] header");

  if(!header)return false;

  const nameIs=(el,value)=>(el.innerText||"").trim().replace(/^@/,"").toLowerCase()===value;

  const named=[...header.querySelectorAll("h1,h2,h3,[role=heading],span[dir=auto],a[href]")].some(el=>visible(el)&&nameIs(el,account));

  const editable=[...header.querySelectorAll("a[href],button,[role=button]")].some(el=>{

   if(!visible(el))return false;

   if(el.href){

    const url=new URL(el.href);

    if(url.origin===location.origin&&url.pathname.replace(/\/$/,"")==="/accounts/edit")return true;

   }

   return /^(?:Edit profile|編輯個人檔案|編輯個人資料|编辑个人资料)$/i.test((el.innerText||el.getAttribute("aria-label")||"").trim());

  });

  return named&&editable;

 }

 if(ready())return true;

 // Let the profile controls finish rendering in the same document.

 return new Promise(resolve=>{

  const finish=value=>{observer.disconnect();clearTimeout(timer);resolve(value)};

  const observer=new MutationObserver(()=>{if(ready())finish(true)});

  const timer=setTimeout(()=>finish(false),4000);

  observer.observe(document.documentElement,{childList:true,subtree:true});

 });

}

async function waitOnPage(id,url,fn,args,ready,ms){

 const end=Date.now()+ms;

 do{

  await delay(400);

  const tab=await tabCall("get",id);

  if(tab.status!=="complete"||!tab.url)continue;

  const actual=tab.url.split(/[?#]/)[0], expected=url.split(/[?#]/)[0];

  if(actual.replace(/\/$/,"")!==expected.replace(/\/$/,""))continue;

  const result=await readTab(id,fn,args);

  if(ready(result))return result;

 }while(Date.now()<end);

 return null;

}

function profileVideoReceipt(site,profile,ep,titles=[ep.title]){

 const url=new URL(profile);

 if(location.origin!==url.origin||location.pathname.replace(/\/$/,"")!==url.pathname.replace(/\/$/,""))return null;

 const clean=s=>(s||"").replace(/\s+/g," ").trim();

 const captions=titles.map(title=>clean(title+" "+ep.caption)),links=new Set();

 if(site==="TikTok"){

  for(const link of document.querySelectorAll('main a[href*="/video/"],[data-e2e="user-post-item"] a[href*="/video/"]')){

   const target=new URL(link.href);

   if(target.origin!==url.origin||!/^\/@project\.alice\.bella\/video\/\d+\/?$/.test(target.pathname))continue;

   if([link.getAttribute("aria-label"),link.querySelector("img[alt]")?.alt,link.innerText].some(v=>captions.includes(clean(v))))links.add(target.origin+target.pathname);

  }

 }else{

  for(const post of document.querySelectorAll('article[data-testid="tweet"]')){

   if(post.querySelector('[data-testid="socialContext"],[data-testid="quoteTweet"]'))continue;

   if(!captions.includes(clean(post.querySelector('[data-testid="tweetText"]')?.innerText))||!post.querySelector('video,[data-testid="videoPlayer"]'))continue;

   const href=post.querySelector("time")?.closest("a[href]")?.href;

   if(!href)continue;

   const target=new URL(href),match=/^\/(\w+)\/status\/\d+$/.exec(target.pathname);

   if(target.origin===url.origin&&match&&("/"+match[1]).toLowerCase()===url.pathname.toLowerCase())links.add(target.origin+target.pathname);

  }

 }

 return links.size===1?[...links][0]:null;

}

async function confirmedFacebook(ep){

 const entry=log[key(ep.episode,"Facebook")];

 if(entry?.state==="已送出")return true;

 if(entry?.facebookAttempt){

  const k="fb-result/"+entry.facebookAttempt, legacy="fb-proof/"+ep.episode;

  const saved=await chrome.storage.local.get([k,legacy]);

  const proof=saved[k]||saved[legacy];

  if(proof?.attempt===entry.facebookAttempt){

   if(proof.published===true){

    const receipt=proof.receipt||entry.facebookReceipt||null;

    await record(ep.episode,"Facebook","已送出",receipt||"Facebook 已確認本集發布成功",{facebookReceipt:receipt});

    return true;

   }

   if(proof.rejected===true&&!entry.facebookRejected)await record(ep.episode,"Facebook","需處理",proof.message||"Facebook 回報發布失敗",{facebookRejected:true});

  }

 }

 return false;

}

function tiktokStudioReceipt(ep,titles){
 if(location.origin!=="https://www.tiktok.com"||location.pathname.replace(/\/$/,"")!=="/tiktokstudio/content")return null;
 const clean=s=>(s||"").replace(/\s+/g," ").trim();
 const captions=titles.map(t=>clean(t+" "+ep.caption));
 const matches=[...document.querySelectorAll('a[data-tt="components_PostInfoCell_a"]')].filter(a=>captions.includes(clean(a.innerText)));
 if(!matches.length)return null;
 if(matches.length!==1)return {state:"待核對",link:""};
 const a=matches[0],row=a.closest('div[data-tt="components_RowLayout_FlexRow"]');
 if(!row||row.querySelectorAll('a[href*="/video/"]').length!==1)return {state:"待核對",link:""};
 let u;try{u=new URL(a.href,location.origin)}catch{return {state:"待核對",link:""}}
 if(u.origin!==location.origin||!/^\/@project\.alice\.bella\/video\/\d+\/?$/.test(u.pathname))return {state:"待核對",link:""};
 const link=u.origin+u.pathname, text=clean(row.innerText);
 const audience=[...row.querySelectorAll('button')].map(b=>clean(b.innerText)).filter(t=>/^(Everyone|Only me|所有人|僅自己|仅自己)$/i.test(t));
 let state="待核對";
 if(/under review|reviewing|審核中|审核中/i.test(text))state="審核中";
 else if(/restricted|violation|error|failed|違規|违规|限制|錯誤|错误|失敗|失败/i.test(text))state="待核對";
 else if(audience.length===1&&/^(Only me|僅自己|仅自己)$/i.test(audience[0]))state="私人";
 else if(audience.length===1&&/^(Everyone|所有人)$/i.test(audience[0]))state="已送出";
 return {state,link};
}

async function ensureTikTokReceiptPublic(ep,titles,receipt){
 if(location.origin!=="https://www.tiktok.com"||location.pathname.replace(/\/$/,"")!=="/tiktokstudio/content")return false;
 const clean=s=>(s||"").replace(/\s+/g," ").trim();
 const captions=titles.map(t=>clean(t+" "+ep.caption));
 const matches=[...document.querySelectorAll('a[data-tt="components_PostInfoCell_a"]')].filter(a=>a.href===receipt&&captions.includes(clean(a.innerText)));
 if(matches.length!==1)return false;
 const row=matches[0].closest('div[data-tt="components_RowLayout_FlexRow"]');
 if(!row||row.querySelectorAll('a[href*="/video/"]').length!==1)return false;
 const buttons=[...row.querySelectorAll('button[data-tt="components_PrivacyCell_TUXButton"]')];
 if(buttons.length!==1)return false;
 const button=buttons[0];
 if(/^(Everyone|所有人)$/i.test(clean(button.innerText)))return true;
 if(!/^(Only me|僅自己|仅自己)$/i.test(clean(button.innerText)))return false;
 const menuSelector='div[data-tt="components_Select_Container"][cursor="pointer"]';
 const visibleOption=el=>el.getClientRects().length&&getComputedStyle(el).visibility!=="hidden";
 // A fresh probe must have no previously open menu before opening this row.
 if([...document.querySelectorAll(menuSelector)].some(visibleOption))return false;
 button.click();
 await new Promise(resolve=>setTimeout(resolve,700));
 const options=[...document.querySelectorAll('div[data-tt="components_Select_Container"][cursor="pointer"]')].filter(el=>el.getClientRects().length&&getComputedStyle(el).visibility!=="hidden"&&/^(Everyone|所有人)$/i.test(clean(el.innerText)));
 if(options.length!==1)return false;
 options[0].click();
 await new Promise(resolve=>setTimeout(resolve,1500));
 return /^(Everyone|所有人)$/i.test(clean(button.innerText));
}

async function reconcileReceipt(ep,site,checkMissing=false){

 if(!checkMissing&&!["待核對",...(site==="TikTok"?["審核中","私人"]:[])].includes(status(ep.episode,site)))return false;

 if(site==="Facebook")return confirmedFacebook(ep);

 if(site==="TikTok"){
  const url="https://www.tiktok.com/tiktokstudio/content",tab=await tabCall("create",{url,active:false});
  try{
   const deadline=Date.now()+10*60*1000;
   let proof, audienceAttempted=false;
   do{
    proof=await waitOnPage(tab.id,url,tiktokStudioReceipt,[ep,receiptTitles(ep,site)],Boolean,15000);
    if(!proof) return false;
    if(!audienceAttempted && ["審核中","私人"].includes(proof.state)){
     audienceAttempted=true;
     await onTab(tab.id,ensureTikTokReceiptPublic,[ep,receiptTitles(ep,site),proof.link]);
     await delay(2000);
     await tabCall("reload",tab.id);
     proof=await waitOnPage(tab.id,url,tiktokStudioReceipt,[ep,receiptTitles(ep,site)],Boolean,15000);
     if(!proof)return false;
    }
    if(proof.state!=="審核中")break;
    // A review is not a publication failure and must never trigger a re-upload.
    // Keep this receipt pending, then re-read Studio until it confirms public.
    if(paused||Date.now()>=deadline)break;
    await delay(30000);
    await tabCall("reload",tab.id);
   }while(Date.now()<deadline);
   if(proof){await record(ep.episode,site,proof.state,proof.link,{tiktokReceipt:proof.link,tiktokPublic:proof.state==="已送出"});return true}
   return false;
  }finally{await closeProbe(tab.id)}
 }

 if(site==="X"){

  const profile="https://x.com/projectab_twins";

  if(!profile||(site==="X"&&!/^https:\/\/x\.com\/\w{1,15}$/.test(profile)))return false;

  const tab=await tabCall("create",{url:profile,active:false});

  try{

   const receipt=await waitOnPage(tab.id,profile,profileVideoReceipt,[site,profile,ep,receiptTitles(ep,site)],Boolean,10000);

   if(receipt)await record(ep.episode,site,"已送出",receipt);

   return !!receipt;

  }finally{await closeProbe(tab.id)}

 }

 if(site==="Instagram")return confirmedInstagram(ep);

 if(site!=="YouTube")return false;

 const url=sites.YouTube+"/videos/short";

 const probe=await tabCall("create",{url,active:false});

 try{

  const end=Date.now()+20000;

  do{

   const tab=await tabCall("get",probe.id);

   if(tab.status==="complete" && tab.url && new URL(tab.url).origin===new URL(url).origin){

    const receipt=await readTab(probe.id,publicShortInList,[receiptTitles(ep,site),url]);

    if(receipt){await record(ep.episode,site,"已送出",receipt);return true}

   }

   await delay(800);

  }while(Date.now()<end);

  return false;

 }finally{await closeProbe(probe.id)}

}

// Run inside Instagram's document so its chooser initializes the upload handlers

// and receives a File constructed in the same realm as its own event listeners.

function deliverInstagramSelection(filename,size,account){

 if(location.origin!=="https://www.instagram.com"||!["/"+account,"/"+account+"/reels"].includes(location.pathname.replace(/\/$/,"")))return "Instagram 帳號頁不符";

 const visible=el=>el.getClientRects().length>0;

 const dialogs=[...document.querySelectorAll('[role=dialog]')].filter(visible);

 const box=dialogs.at(-1);

 const picks=[...(box?.querySelectorAll('button,[role=button]')||[])].filter(el=>visible(el)&&/^(從電腦選擇|Select from computer)$/i.test((el.innerText||el.getAttribute('aria-label')||'').trim()));

 if(picks.length!==1)return "Instagram 未顯示唯一的選檔按鈕";

 const matches=[...box.querySelectorAll('input[type=file]')].filter(el=>el.files.length===1&&el.files[0].name===filename&&el.files[0].size===size);

 if(matches.length!==1)return "Instagram 選檔內容與本集不符";

 const source=matches[0].files[0];

 let target=null;

 function capture(event){

  const el=event.target;

  if(!(el instanceof HTMLInputElement)||el.type!=="file")return;

  event.preventDefault();

  if(!el.disabled&&(!el.accept||/video|mp4/.test(el.accept)))target=el;

 }

 document.addEventListener("click",capture,true);

 try{picks[0].click()}finally{document.removeEventListener("click",capture,true)}

 if(!target)return "Instagram 選檔按鈕未開啟影片欄位";

 const transfer=new DataTransfer();

 transfer.items.add(new File([source],filename,{type:"video/mp4",lastModified:source.lastModified}));

 target.files=transfer.files;

 for(const type of ["input","change"])target.dispatchEvent(new Event(type,{bubbles:true,composed:true}));

 return null;

}

// Business Suite creates its file input when the Add Video button is clicked.

// Deliver to that input, including when it is detached from the document.

function selectSuiteVideo(filename,size){

 const u=new URL(location.href);

 if(u.origin!=="https://business.facebook.com"||u.pathname!=="/latest/reels_composer/"||u.searchParams.get("asset_id")!=="1387630351108185")return "Business Suite 專頁不符";

 const source=document.getElementById("project-ab-suite-file");

 const f=source?.files[0];if(!f||f.name!==filename||f.size!==size)return "Business Suite 影片核對失敗";

 const buttons=[...document.querySelectorAll('button,[role=button]')].filter(e=>e.getClientRects().length&&/^(新增影片|Add video)$/i.test((e.getAttribute('aria-label')||e.innerText).replace(/[\u200b\ufeff]/g,'').trim()));

 if(buttons.length!==1)return "找不到唯一的新增影片按鈕";

 let input;

 const proto=HTMLInputElement.prototype;

 const originals=new Map();

 try{

  for(const key of ['click','showPicker']){

   const original=proto[key];if(typeof original!=="function")continue;

   originals.set(key,Object.getOwnPropertyDescriptor(proto,key));

   Object.defineProperty(proto,key,{configurable:true,writable:true,value:function(...args){

    if(this.type!=="file")return original.apply(this,args);

    input=this;

   }});

  }

  buttons[0].click();

 }finally{

  for(const [key,descriptor] of originals){if(descriptor)Object.defineProperty(proto,key,descriptor);else delete proto[key]}

  source.remove();

 }

 if(!input||input.disabled||(input.accept&&!/video|mp4|\*\/\*/i.test(input.accept)))return "Business Suite 未開啟影片選檔器";

 const dt=new DataTransfer();dt.items.add(new File([f],filename,{type:"video/mp4",lastModified:f.lastModified}));

 input.files=dt.files;for(const type of ['input','change'])input.dispatchEvent(new Event(type,{bubbles:true,composed:true}));

 return null;

}

async function checkFacebookProfile(){

 // /me resolves to the active posting identity, even when the Reel editor hides its name.

 const probe=await tabCall("create",{url:"https://www.facebook.com/me/",active:false});

 try{

  const end=Date.now()+30000;

  do{

   const tab=await tabCall("get",probe.id);

   if(tab.status==="complete" && tab.url?.startsWith("https://www.facebook.com/")){

    const url=new URL(tab.url);

    if(url.pathname==="/profile.php" && url.searchParams.has("id")){

     if(url.searchParams.get("id")===facebookPageId)return;

     throw Error("目前 Facebook 使用其他身分。請在此 Edge 登入能管理 Project.AB 的帳號，切換至 Project.AB 後再繼續。");

    }

    if(!["/","/me","/me/"].includes(url.pathname)){

     const confirmed=await onTab(probe.id,id=>Array.from(document.querySelectorAll('a[href*="profile.php"]')).some(link=>{

      const target=new URL(link.href);

      return target.origin===location.origin && target.searchParams.get("id")===id &&

       /^(編輯個人檔案|編輯粉絲專頁|Edit (profile|Page))$/i.test((link.innerText||link.getAttribute("aria-label")||"").trim());

     }),[facebookPageId]);

     if(confirmed)return;

     break;

    }

   }

   await delay(400);

  }while(Date.now()<end);

  throw Error("未能從 Facebook 的個人檔案確認目前身分。請在此 Edge 切換至 Project.AB。");

 }finally{await closeProbe(probe.id)}

}

function openStoredYouTubeDraft(ep,listUrl){

 if(location.origin+location.pathname!==listUrl)return null;

 // Studio uses the file stem as the title until the first details edit.

 const normalize=value=>value.trim().toLowerCase().replace(/[\s_-]+/g," ");

 const names=[ep.filename.replace(/\.mp4$/i,""),ep.title,ep.originalTitle].filter(Boolean).map(normalize);

 const rows=[...document.querySelectorAll("ytcp-video-row")].filter(row=>{

  const title=row.querySelector("#video-title");

  return title&&names.includes(normalize(title.getAttribute("aria-label")||title.textContent));

 });

 if(rows.length>1)return "ambiguous";

 if(!rows.length)return null;

 const buttons=[...rows[0].querySelectorAll('button,[role=button]')].filter(el=>el.getClientRects().length&&

  !el.disabled&&el.getAttribute("aria-disabled")!=="true"&&

  /^(Edit draft|編輯草稿)$/i.test((el.getAttribute("aria-label")||el.innerText).trim()));

 if(buttons.length!==1)return null;

 buttons[0].click();return "opened";

}

async function recoverYouTubeDraft(ep){

 const url=sites.YouTube+"/videos/short";

 const tab=await tabCall("create",{url,active:false});

 let keep=false;

 try{

  const end=Date.now()+30000;

  do{

   const current=await tabCall("get",tab.id);

   if(current.status==="complete"&&current.url?.split("?")[0]===url){

    const receipt=await onTab(tab.id,publicShortInList,[receiptTitles(ep,"YouTube"),url]);

    if(receipt){await record(ep.episode,"YouTube","已送出",receipt);return null}

    const state=await onTab(tab.id,openStoredYouTubeDraft,[ep,url]);

    if(state==="ambiguous")throw Error("Studio 清單有多筆同名影片，無法唯一辨識本集草稿");

    if(state==="opened"){

     await chrome.scripting.executeScript({target:{tabId:tab.id},files:["ab-oneclick-forms.js"]});

     const deadline=Date.now()+20000;

     do{

      if(await onTab(tab.id,e=>globalThis.abForm.sameDraft(e),[ep])){keep=true;return tab}

      await delay(400);

     }while(Date.now()<deadline);

     throw Error("已開啟 Studio 草稿，但未能核對完整影片檔名");

    }

   }

   await delay(600);

  }while(Date.now()<end);

  throw Error("Studio Shorts 清單尚未找到符合本集檔名的草稿或同名公開影片");

 }finally{if(!keep)await closeProbe(tab.id)}

}

function instagramPermalink(value){

 if(typeof value!=="string"||!value.startsWith("https://"))return null;

 try{

  const url=new URL(value), parts=url.pathname.match(/^\/(?:(?<owner>[\w.]+)\/)?(?:reel|p)\/(?<id>[\w-]+)\/?$/);

  if(url.origin!=="https://www.instagram.com"||url.username||url.password||!parts||

     (parts.groups.owner&&parts.groups.owner!==instagramAccount))return null;

  return url.origin+url.pathname.replace(/\/?$/,"/");

 }catch{return null}

}

function storedInstagramReceipt(ep){

 const entry=log[key(ep.episode,"Instagram")];

 if(entry?.state!=="已送出")return null;

 return instagramPermalink(entry.instagramReceipt)||instagramPermalink(entry.captionReceipt)||instagramPermalink(entry.message);

}

function instagramCaptionVerified(entry){

 return entry?.instagramCaptionVerified??Boolean(instagramPermalink(entry?.captionReceipt));

}

function instagramReceiptOwners(url){

 const code=instagramPermalink(url)?.split("/").at(-2);

 return code?episodes.filter(item=>storedInstagramReceipt(item)?.split("/").at(-2)===code):[];

}

async function recordInstagramPublished(ep,receipt=null,verified=false,message="Instagram 已確認分享本集 Reel"){

 const entry=log[key(ep.episode,"Instagram")];

 const existing=storedInstagramReceipt(ep);

 let candidate=instagramPermalink(receipt);

 if(candidate&&instagramReceiptOwners(candidate).some(owner=>owner.episode!==ep.episode))candidate=null;

 const url=existing||candidate;

 const samePost=!existing||!candidate||existing.split("/").at(-2)===candidate.split("/").at(-2);

 const checked=instagramCaptionVerified(entry) || Boolean(verified&&candidate&&samePost);

 await record(ep.episode,"Instagram","已送出",message,{

  instagramReceipt:url,instagramCaptionVerified:checked,captionReceipt:checked?url:null,

  instagramCaptionMismatch:!checked&&entry?.instagramCaptionMismatch===true

 });

}

async function instagramAttemptProof(ep){

 const attempt=ep.instagramAttempt;

 if(!attempt)return null;

 const suffix=instagramAccount+"/"+ep.episode, proofKey="ig-proof/"+suffix, postKey="ig-post/"+suffix;

 const stored=await chrome.storage.local.get([proofKey,postKey]);

 if(stored[proofKey]!==attempt)return null;

 const post=stored[postKey];

 return {permalink:post?.attempt===attempt?instagramPermalink(post.permalink):null};

}

async function auditInstagramCaption(ep,manualUrl=null){

 const entry=log[key(ep.episode,"Instagram")];

 if(entry?.state!=="已送出")return;

 const url=instagramPermalink(manualUrl||storedInstagramReceipt(ep));

 if(!url)return;

 const code=url.split("/").at(-2);

 if(instagramReceiptOwners(url).some(item=>item.episode!==ep.episode))throw Error("這個連結已登記在另一集");

 const open=await tabCall("query",{url:"https://www.instagram.com/*",currentWindow:true});

 const existing=open.find(t=>!t.discarded&&instagramPermalink(t.url)?.split("/").at(-2)===code);

 const tab=existing||await tabCall("create",{url,active:false});

 try{

  const end=Date.now()+9000;

  let current=tab;

  const ready=t=>t.status==="complete"&&instagramPermalink(t.url)?.split("/").at(-2)===code;

  while(!ready(current)&&Date.now()<end){

   await delay(300);current=await tabCall("get",tab.id);

  }

  if(!ready(current))throw Error("原貼文尚未就緒，請稍後再按核對");

  const raw=new URL(current.url);

  const result=await readTab(tab.id,instagramPublishedCaption,[ep,raw.origin+raw.pathname,receiptTitles(ep,"Instagram")]);

  if(result?.receipt){

   await recordInstagramPublished(ep,url,true,"已核對 IG 原貼文內文");

   return;

  }

  if(!result?.owner)throw Error("無法在原貼文確認發布帳號，請稍後再核對");

  await record(ep.episode,"Instagram","已送出",entry.message,{

   instagramReceipt:url,instagramCaptionVerified:false,instagramCaptionMismatch:result.mismatch===true,captionReceipt:null

  });

 }finally{if(!existing)await closeProbe(tab.id)}

}

async function reviewPublishedInstagram(ep,attach=false){

 const input=attach?prompt("請播放原貼文，確認是 @"+instagramAccount+" 的第 "+ep.episode+" 集，再貼上該篇的 Instagram 連結。"):null;

 if(attach&&!input)return;

 const url=attach?instagramPermalink(input.trim()):null;

 if(attach&&!url)throw Error("請貼上這個帳號的 Instagram Reel 或貼文連結");

 await navigator.locks.request("project-ab-publishing",{ifAvailable:true},async lock=>{

  if(!lock)throw Error("另一個作業正在執行，請稍後核對內文");

  log=await chrome.storage.local.get(null);

  if(status(ep.episode,"Instagram")!=="已送出")return;

  if(url&&instagramReceiptOwners(url).some(owner=>owner.episode!==ep.episode))throw Error("這個連結已登記在另一集，請核對集數");

  running=true;render();

  $("#note").textContent="正在讀取第 "+ep.episode+" 集的 IG 原貼文";

  try{

   await auditInstagramCaption(ep,url);

   const result=log[key(ep.episode,"Instagram")];

   $("#note").textContent=instagramCaptionVerified(result)?"IG 原貼文的標題及內文已核對":result.instagramCaptionMismatch?

    "原貼文內文與清單不符，請編輯原貼文，再核對內文":"尚未讀到本集完整內文，請核對原貼文";

  }finally{running=false;render()}

 });

}

async function confirmedInstagram(ep){

 const entry=log[key(ep.episode,"Instagram")];

 if(entry?.state==="已送出")return true;

 if(!["待核對","需處理"].includes(entry?.state))return false;

 const legacy=entry.message==="IG 已回應分享，但在原貼文尚未讀到本集完整內文，請核對原貼文";

 const proof=await instagramAttemptProof({...ep,instagramAttempt:entry.instagramAttempt});

 if(!legacy&&!proof)return false;

 await recordInstagramPublished(ep,proof?.permalink);

 return true;

}

async function publish(e,site,loadBytes,{recoverFinal=false,confirmedRetry=false,attended=false,xProgress}={}){

 if(site==="Instagram"){

  if(await confirmedInstagram(e)||(!confirmedRetry&&!attended))return;

  const entry=log[key(e.episode,site)];

  if(!confirmedRetry&&entry){

   if(entry.instagramAttempt||entry.state==="待核對")return;

   if(entry.state==="需處理"&&!confirmMissing(e,site))return;

  }

 }

 if(site==="Facebook"&&await confirmedFacebook(e))return;

 if(site==="Facebook"&&(log.fbApiMode||log[key(e.episode,site)]?.apiVideo))return fbApiPublish(e,loadBytes);

 if(xProgress)await xProgress.stage("media");

 const bytes=await loadBytes();

 if(paused)return;

 try{return await publishInComposer(e,site,bytes,false,recoverFinal,xProgress)}

 catch(error){

  if(site!=="Facebook"||!error.usePageComposer)throw error;

  if(!confirm(error.message+"。要改用 Facebook 專頁編輯器嗎？會先開一次身分核對頁，再開啟編輯器。"))throw error;

  $("#note").textContent="正在核對 Facebook 專頁身分";

  await checkFacebookProfile();

  return publishInComposer(e,site,bytes,true);

 }

}

async function existingInstagramTab(forPublish=false){

 const open=await tabCall("query",{url:"https://www.instagram.com/*",currentWindow:true});

 const profiles=open.filter(t=>{

  const address=t.pendingUrl||t.url;

  if(t.discarded||!address)return false;

  const u=new URL(address);

  return u.origin==="https://www.instagram.com"&&["/"+instagramAccount,"/"+instagramAccount+"/reels"].includes(u.pathname.replace(/\/$/,""));

 });

 const preferred=profiles.find(t=>t.id===tabs.Instagram)||profiles.find(t=>t.active);

 if(!preferred&&forPublish&&profiles.length>1)throw Error("有多個 @"+instagramAccount+" 個人檔案分頁，請保留要用的一個再按重試");

 return preferred||profiles[0];

}

async function facebookComposerTabs(){

 const expected=new URL(sites.Facebook);

 const open=await tabCall("query",{url:expected.origin+"/latest/reels_composer*",currentWindow:true});

 return open.filter(tab=>{

  if(tab.discarded||!tab.url)return false;

  const u=new URL(tab.pendingUrl||tab.url);

  return u.origin===expected.origin&&u.pathname.replace(/\/$/,"")==="/latest/reels_composer"&&u.searchParams.get("asset_id")===expected.searchParams.get("asset_id");

 });

}

async function openPlatform(site,url){

 if(site==="Instagram"){

  const tab=await existingInstagramTab();

  if(tab)return tabCall("update",tab.id,{active:true});

 }

 if(site==="Facebook"){

  const open=await facebookComposerTabs();

  const tab=open.find(t=>t.active)||open.find(t=>t.id===tabs.Facebook)||open[0];

  if(tab)return tabCall("update",tab.id,{active:true});

 }

 return tabCall("create",{url});

}

async function publishInComposer(e,site,bytes,pageComposer,recoverFinal=false,xProgress){

 if(xProgress)await xProgress.stage("composer");

 const url=pageComposer?"https://www.facebook.com/reels/create/":sites[site];let tab;

 const suite=site==="Facebook"&&!pageComposer;

 if(suite&&!(await chrome.permissions.contains({origins:["https://business.facebook.com/*"]})))throw Error("請到 Edge 擴充功能重新載入 Project AB，允許存取 Meta Business Suite");

 const draftKey="draft/"+key(e.episode,site);

 const checkpoint=site==="YouTube" && (await chrome.storage.local.get(draftKey))[draftKey];

 let socialResume=false;

 let reopenFinal=false;

 if(suite){

  const finalTabs=[];

  let empty;

  const candidates=await facebookComposerTabs();

  for(const candidate of candidates){

   if(candidate.status!=="complete")continue;

   await chrome.scripting.executeScript({target:{tabId:candidate.id},files:["facebook-suite.js"]});

   if(await onTab(candidate.id,(platform,ep)=>globalThis.abSuite.sameDraft(platform,ep),[site,e])){

    if(tab)throw Error("找到多個相同的 Facebook 草稿，請保留一個再重試");

    tab=candidate;socialResume=true;

   }else if(recoverFinal&&await onTab(candidate.id,()=>globalThis.abSuite.finalDraft()))finalTabs.push(candidate);

   else if(!empty&&await onTab(candidate.id,()=>globalThis.abSuite.emptyDraft()))empty=candidate;

  }

  if(!tab&&finalTabs.length===1){tab=finalTabs[0];socialResume=true;reopenFinal=true}

  if(!tab&&finalTabs.length>1)throw Error("找到多個 Facebook 分享頁，請保留本集草稿後重試");

  if(!tab)tab=empty;

  if(!tab&&candidates.some(t=>t.status==="loading"))throw Error("Facebook 編輯器正在載入，請等原分頁開好再按重試");

 }

 let existingInstagram=false;

 if(site==="Instagram"){

  tab=await existingInstagramTab(true);

  existingInstagram=Boolean(tab);

 }

 let previousTab, lastTikTokTab;
 if(site==="TikTok"){
  const [active]=await tabCall("query",{currentWindow:true,active:true});
  previousTab=active?.id;
 }
 try{
 if(site==="TikTok"){
  const candidates=await tabCall("query",{url:sites.TikTok+"*",currentWindow:true});
  tab=await findTikTokDraft(candidates,e,async(candidate,episode)=>{
   lastTikTokTab=candidate.id;
   await activateTikTokStudio(candidate.id,6000);
   let timer;
   try{
    // A tab can go back to sleep between activation and inspection.
    const inspect=async()=>{
     await chrome.scripting.executeScript({target:{tabId:candidate.id},world:"MAIN",files:["ab-oneclick-forms.js"]});
     return onTab(candidate.id,ep=>globalThis.abForm.canResumeSocialDraft("TikTok",ep),[episode],"MAIN");
    };
    return await Promise.race([inspect(),new Promise((_,reject)=>{
     timer=setTimeout(()=>reject(Error("舊上傳分頁核對逾時")),5000);
    })]);
   }finally{clearTimeout(timer)}
  },async(_candidate,error)=>{
   if(globalThis.abDiagnostic)await globalThis.abDiagnostic({site,action:"skip-stale-upload-tab",diagnostic:{issue:error.beforeSend?error.message:"舊上傳分頁無法讀取"}});
  });
  socialResume=Boolean(tab);
 }
 const draftUrls={X:"https://x.com/compose/*",Facebook:"https://www.facebook.com/reels/create/*"};

 if(draftUrls[site]&&!suite){

  const candidates=await tabCall("query",{url:draftUrls[site],currentWindow:true});

  for(const candidate of candidates){

   if(site==="X"){
    await tabCall("update",candidate.id,{active:true});
    const win=await chrome.windows.get(candidate.windowId);
    await chrome.windows.update(candidate.windowId,{focused:true,...(win.state==="minimized"?{state:"normal"}:{})});
    await delay(1000);
   }else if(candidate.discarded||candidate.status!=="complete")continue;

   const resumeWorld="ISOLATED";
   await chrome.scripting.executeScript({target:{tabId:candidate.id},world:resumeWorld,files:["ab-oneclick-forms.js"]});

   if(await onTab(candidate.id,(platform,ep)=>globalThis.abForm.canResumeSocialDraft(platform,ep),[site,e],resumeWorld)){

    if(tab)throw Error("同一集有多個相符的草稿，請保留一個");

    tab=candidate;socialResume=true;

   }

  }

 }

 if(checkpoint){

  const candidates=await tabCall("query",{url:"https://studio.youtube.com/*"});

  for(const candidate of candidates){

   if(candidate.discarded||candidate.status!=="complete")continue;

   await chrome.scripting.executeScript({target:{tabId:candidate.id},files:["ab-oneclick-forms.js"]});

   if(await onTab(candidate.id,ep=>globalThis.abForm.sameDraft(ep),[e])){

    if(tab)throw Error("多個分頁開著同集草稿，請保留一個");

    tab=candidate;

   }

  }

  if(!tab){

   tab=await recoverYouTubeDraft(e);

   if(!tab)return; // The list already confirmed a public Short.

  }

 }

 if(!tab && site!=="Instagram"&&site!=="Facebook"&&site!=="TikTok"&&tabs[site]&&!pageComposer){

  try{tab=await tabCall("update",tabs[site],{url,active:false})}

  catch(error){if(!/No tab with id/i.test(error.message))throw error}

 }

 if(!tab){
  tab=await tabCall("create",{url,active:site==="TikTok"});
  if(site==="TikTok"||site==="X")await chrome.storage.session.set({["ab-owned-tab/"+tab.id]:{id:tab.id,episode:e.episode,site}});
 }

 tabs[site]=tab.id;

 if(site==="TikTok"){
  lastTikTokTab=tab.id;
  await activateTikTokStudio(tab.id,40000);
 }

 const end=Date.now()+45000;

 do{await delay(500);tab=await tabCall("get",tab.id);if(tab.status==="complete")break}while(Date.now()<end);

 if(!tab.url||new URL(tab.url).origin!==new URL(url).origin)throw Error("平台要求登入或切換帳號");

 if(site==="Instagram"&&(tab.status!=="complete"||!["/"+instagramAccount,"/"+instagramAccount+"/reels"].includes(new URL(tab.url).pathname.replace(/\/$/,""))))throw Error("IG 發布分頁尚未就緒，請確認已開啟 @"+instagramAccount+" 的個人檔案");

 const formWorld=site==="TikTok"?"MAIN":"ISOLATED";
 await chrome.scripting.executeScript({target:{tabId:tab.id},world:formWorld,files:suite?["ab-oneclick-forms.js","facebook-suite.js"]:["ab-oneclick-forms.js"]});

 // Wrap injected errors as data. Chromium versions differ in exception propagation.

 async function step(action,allowCaptionRepair=true){
  if(site==="TikTok")await activateTikTokStudio(tab.id);

  const answer=await onTab(tab.id,async(action,site,ep,suite)=>{

   try{

    const adapter=suite?globalThis.abSuite:globalThis.abForm;

    const perform=wasClicked=>adapter[action](site,ep,wasClicked);

    if(site==="Facebook"&&action==="submit")return {ok:true,result:await globalThis.abForm.traceFacebookShare(ep,perform)};

    const result=await perform();return {ok:true,result:site==="TikTok"?result:null};

   }catch(e){return {error:e.message,diagnostic:site==="TikTok"?globalThis.abForm.tiktokDiagnostic(ep):null,usePageComposer:e.usePageComposer===true,beforeSend:e.beforeSend===true,rejectedByPlatform:e.rejectedByPlatform===true}}

  },[action,site,e,suite],formWorld);

  if(answer?.diagnostic && globalThis.abDiagnostic)await globalThis.abDiagnostic({site,action,diagnostic:answer.diagnostic});
  if(allowCaptionRepair && site==="TikTok" && ["draft","resumeSocial"].includes(action)
     && answer?.diagnostic?.issue?.startsWith("TikTok 說明欄與本集原稿不符")){
   // resumeSocial reactivates the tab via step and verifies the uploaded filename before editing.
   return step("resumeSocial",false);
  }
  if(!answer?.ok)throw Object.assign(Error(answer?.error||(site+" 在 "+action+" 步驟失去分頁回覆"+(action==="submit"?"，請先核對平台貼文及處理中紀錄":"，請核對現有草稿"))),{beforeSend:answer?.beforeSend,rejectedByPlatform:answer?.rejectedByPlatform,usePageComposer:suite&&action==="draft"&&answer?.usePageComposer});

  return answer.result;

 }

 async function sendInstagramFile(){

  const error=await onTab(tab.id,deliverInstagramSelection,[e.filename,e.size,instagramAccount],"MAIN");

  if(error)throw Error(error);

  await step("finishSocial");

 }

  if((site==="YouTube"||site==="Instagram"||site==="X"||suite)&&tab.active===false){

   const [active]=await tabCall("query",{windowId:tab.windowId,active:true});

   if(active?.id!=null){previousTab=active.id;await tabCall("update",tab.id,{active:true})}

  }

  if(site==="X"){
   const win=await chrome.windows.get(tab.windowId);
   await chrome.windows.update(tab.windowId,{focused:true,...(win.state==="minimized"?{state:"normal"}:{})});
  }

  if(site==="Instagram"){

   socialResume=existingInstagram&&await onTab(tab.id,(platform,ep)=>globalThis.abForm.canResumeSocialDraft(platform,ep),[site,e]);

   if(!socialResume&&!await readTab(tab.id,instagramOwnProfile,[instagramAccount]))throw Error("請在 IG 分頁確認已登入 @"+instagramAccount+" 並開啟自己的個人檔案，再按重試。");

  }

  if(xProgress)await xProgress.stage("preview");

  if(socialResume){

   if(suite){if(reopenFinal)await step("reopen");await step("draft")}

   else if(site==="Instagram"&&await onTab(tab.id,ep=>globalThis.abForm.hasInstagramSelection(ep),[e]))await sendInstagramFile();

   else await step("resumeSocial");

  }else if(checkpoint){

   await step("resume");

  }else{

   await step("prepare");

   for(let i=0;i<bytes.length;i+=131072){

    const part=bytes.subarray(i,i+131072);let raw="";for(let j=0;j<part.length;j+=8192)raw+=String.fromCharCode(...part.subarray(j,j+8192));

    const ok=await onTab(tab.id,b=>{if(!globalThis.abParts)return false;globalThis.abParts.push(Uint8Array.from(atob(b),c=>c.charCodeAt(0)));return true},[btoa(raw)],formWorld);

    if(!ok)throw Error("傳送中頁面已變更");

   }

   if(site==="YouTube")await chrome.storage.local.set({[draftKey]:{filename:e.filename}});

   if(site==="Instagram"){

    await step("stageFile");

    await sendInstagramFile();

   }else if(suite){

    await step("stageFile");

    const error=await onTab(tab.id,selectSuiteVideo,[e.filename,e.size],"MAIN");

    if(error)throw Error(error);

    $("#note").textContent="Facebook · 影片已交給 Business Suite，等待上傳與分享設定";

    await step("draft");

   }else await step("draft");

  }

  if(site==="TikTok" && e.prepareOnly){
   if(globalThis.abDiagnostic)await globalThis.abDiagnostic({site,action:"prepared",diagnostic:await onTab(tab.id,ep=>globalThis.abForm.tiktokDiagnostic(ep),[e],"MAIN")});
   throw Object.assign(Error("草稿準備檢查完成，未按發布"),{beforeSend:true});
  }
  const details={submittedTitle:e.title};

  if(site==="Instagram"){

   // Preparing the new draft can take minutes. A prior submission can finish in that interval.

   if(await confirmedInstagram(e))return;

   details.instagramAttempt=crypto.randomUUID();

   e={...e,instagramAttempt:details.instagramAttempt};

  }

  if(site==="Facebook"){

   if(await confirmedFacebook(e))return;

   details.facebookAttempt=crypto.randomUUID();

   details.facebookReceipt=null;details.beforeSend=false;details.facebookRejected=false;

   e={...e,facebookAttempt:details.facebookAttempt};

  }

  if(site==="X"){

   details.profile=await onTab(tab.id,()=>{

    const link=document.querySelector('a[data-testid="AppTabBar_Profile_Link"]');

    return link?.origin===location.origin&&/^\/\w{1,15}$/.test(link.pathname)?link.origin+link.pathname:null;

   });

  }

  if(xProgress)await xProgress.stage("submit");

  await record(e.episode,site,"待核對",suite?"已到 Business Suite 分享步驟，核對結果前請勿重送":"已到發布步驟",details);

  let outcome;

  try{outcome=await step("submit")}catch(err){
   if(site==="Instagram"&&await confirmedInstagram(e))return;

   if(err.beforeSend){await record(e.episode,site,"需處理",err.message,{beforeSend:true});throw err}

   if(["YouTube","Facebook","TikTok"].includes(site)){

    if(await reconcileReceipt(e,site))return;

    if(suite&&!err.rejectedByPlatform)throw err;

   }

   if(err.rejectedByPlatform)await record(e.episode,site,"需處理",err.message,site==="Facebook"?{facebookRejected:true}:{});

   throw err;

  }

  if(site==="Instagram"){

   const proof=await instagramAttemptProof(e);

   await recordInstagramPublished(e,proof?.permalink);

  }else if(site==="Facebook"){

   const evidence=outcome?.receipt?{facebookReceipt:outcome.receipt}:{};

   if(outcome?.published)await record(e.episode,site,"已送出",outcome.receipt||"Facebook 已回覆發布成功",evidence);

   else{

    await record(e.episode,site,"待核對","尚未收到 Facebook 發布成功的回覆",evidence);

    await reconcileReceipt(e,site);

   }

  }else if(site==="TikTok"){
   if(!outcome?.clickedAt)throw Error("未取得程式觸發 TikTok 發布按鈕的紀錄，請核對現有貼文");
   await record(e.episode,site,"待核對","程式已觸發發布，等待 TikTok Studio 核對公開狀態",{tiktokClickTriggeredAt:outcome.clickedAt});
   if(globalThis.abDiagnostic)await globalThis.abDiagnostic({site,action:"publish-click",diagnostic:outcome});
   await reconcileReceipt(e,site,true);
  }else{

   await record(e.episode,site,"已送出");

   if(xProgress)await xProgress.acknowledge();

  }

 }finally{

  if(previousTab!=null){

   const activatedTab=site==="TikTok"?lastTikTokTab:tab?.id;
   try{if(activatedTab!==previousTab&&(await tabCall("get",activatedTab)).active)await tabCall("update",previousTab,{active:true})}catch{}

  }

 }

}

