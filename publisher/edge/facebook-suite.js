/* Injected only into the Project.AB Business Suite Reel composer. */
globalThis.abSuite=(()=>{
 const clean=s=>(s||"").replace(/[\u200b\ufeff]/g,"").replace(/\s+/g," ").trim();
 const visible=e=>!!e.getClientRects().length&&getComputedStyle(e).visibility!=="hidden";
 const items=q=>[...document.querySelectorAll(q)].filter(visible);
 const only=a=>a.length===1?a[0]:null;
 const name=e=>clean(e.getAttribute("aria-label")||e.innerText||e.value);
 const enabled=e=>e&&e.isConnected&&!e.disabled&&!e.matches(':disabled')&&!e.closest('[aria-disabled="true"],[inert]')&&e.getAttribute("aria-busy")!=="true";
 const button=re=>only(items('button,[role=button]').filter(e=>enabled(e)&&re.test(name(e))));
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 function address(){
  const u=new URL(location.href);
  return u.origin==="https://business.facebook.com"&&u.pathname.replace(/\/$/,"")==="/latest/reels_composer"&&u.searchParams.get("asset_id")==="1387630351108185";
 }
 function destination(){
  const box=only(items('[role=combobox]').filter(e=>clean(e.innerText)==="Project.AB"));
  return address()&&box&&box.querySelector('img[alt="Facebook" i],[aria-label="Facebook" i]')&&!box.querySelector('img[alt="Instagram" i],[aria-label="Instagram" i]');
 }
 async function wait(check,message,timeout=15000){
  const end=Date.now()+timeout;
  do{
   const alert=items('[role=alert]').map(name).find(x=>/上傳失敗|無法上傳|未能上傳|upload failed|couldn.t upload/i.test(x));
   if(alert)throw Error(alert);
   const result=check();if(result)return result;
   await delay(400);
  }while(Date.now()<end);
  throw Error(typeof message==="function"?message():message);
 }
 async function prepare(){
  globalThis.abStopFacebookResult?.();
  await wait(destination,"Business Suite 尚未選定 Facebook 專頁 Project.AB");
  await wait(()=>button(/^(新增影片|Add video)$/i),"找不到 Business Suite 的新增影片按鈕");
  globalThis.abParts=[];
 }
 function emptyDraft(){
  if(!destination()||currentStep()!=="create"||!button(/^(新增影片|Add video)$/i))return false;
  if(document.querySelector('video,[role=progressbar],progress,#project-ab-suite-file'))return false;
  if([...document.querySelectorAll('input[type=file]')].some(el=>el.files?.length))return false;
  if(items('input:not([type]),input[type=text],textarea,[contenteditable=true]').some(el=>clean(el.value??el.innerText)))return false;
  return !/\.(?:mp4|mov|webm)\b/i.test(document.body.innerText);
 }
 function sameDraft(site,ep){
  if(!destination())return false;
  const filenames=items('span,div,p,[title],[aria-label]').flatMap(el=>
   [el.getAttribute('title'),el.getAttribute('aria-label'),el.childElementCount?null:el.textContent].map(clean)
    .filter(text=>text===ep.filename||/^\d{3}(?:-[^\r\n]+)?\.mp4$/i.test(text)));
  const selected=[...document.querySelectorAll('input[type=file]:not(#project-ab-suite-file)')].flatMap(el=>[...(el.files||[])]);
  const identity=filenames.length?filenames.every(name=>name===ep.filename):
   selected.length===1&&selected[0].name===ep.filename&&selected[0].size===ep.size;
  // A grey Continue button identifies an in-progress draft, not a missing draft.
  return identity&&currentStep()==="create"&&!!footerAction(next,false);
 }
 function stageFile(site,ep){
  if(!destination())throw Error("Facebook 發布目的地已改變");
  const file=new File(globalThis.abParts,ep.filename,{type:"video/mp4"});
  delete globalThis.abParts;
  if(file.size!==ep.size)throw Error("Facebook 第 "+ep.episode+" 集檔案大小不符");
  const input=document.createElement("input");input.type="file";input.hidden=true;input.id="project-ab-suite-file";
  document.getElementById(input.id)?.remove();
  const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;document.body.append(input);
 }
 function write(el,value,usePaste=false){
  el.focus();
  if(el.isContentEditable){
   const r=document.createRange();r.selectNodeContents(el);
   const s=getSelection();s.removeAllRanges();s.addRange(r);
   if(usePaste||!document.execCommand("insertText",false,value)){
    const data=new DataTransfer();data.setData("text/plain",value);
    el.dispatchEvent(new ClipboardEvent("paste",{bubbles:true,cancelable:true,composed:true,clipboardData:data}));
   }
  }else{
   Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,value);
   el.dispatchEvent(new Event("input",{bubbles:true,composed:true}));
   el.dispatchEvent(new Event("change",{bubbles:true}));
  }
  el.blur();
 }
 const next=/^(繼續|下一步|Continue|Next)$/i;
 const share=/^(立即分享|分享|發佈|發布|Share now|Share|Publish now|Publish)$/i;
 function currentStep(){
  const active=only(items('[aria-current=step]'));
  const label=active&&clean(active.innerText);
  if(/^(建立|Create)$/i.test(label))return "create";
  if(/^(編輯|Edit)$/i.test(label))return "edit";
  if(/^(分享|Share)$/i.test(label))return "share";
  if(!active&&items('button,[role=button]').some(el=>share.test(name(el)))&&
     items('button,[role=button]').some(el=>/^(返回|上一步|Back|Previous)$/i.test(name(el)))&&
     /隱藏式輔助字幕|新增票選活動|分享到社團|Closed captions|Share to groups/i.test(document.body.innerText))return "share";
  return null;
 }
 function footerAction(pattern,requireEnabled=true){
  const matches=new Set();
  for(const anchor of items('button,[role=button]').filter(el=>/^(取消|返回|上一步|Cancel|Back|Previous)$/i.test(name(el)))){
   for(let group=anchor.parentElement;group&&group!==document.body;group=group.parentElement){
    if(group.querySelector('h1,h2,h3,[role=heading],input,[contenteditable=true]'))break;
    const actions=[...group.querySelectorAll('button,[role=button]')].filter(el=>visible(el)&&pattern.test(name(el)));
    if(actions.length){if(actions.length===1&&(!requireEnabled||enabled(actions[0])))matches.add(actions[0]);break}
   }
  }
  if(matches.size===0&&(pattern===next||(pattern===share&&currentStep()==="share"))){
   const candidates=items('button,[role=button]').filter(el=>pattern.test(name(el)));
   const footer=candidates.filter(el=>el.closest('footer,[role=contentinfo]'));
   const candidate=only(footer.length?footer:candidates);
   return candidate&&(!requireEnabled||enabled(candidate))?candidate:null;
  }
  return matches.size===1?[...matches][0]:null;
 }
 const pending=()=>items('[role=progressbar][aria-valuenow],progress[value]').some(el=>{
  const labelledBy=el.getAttribute("aria-labelledby")||"";
  const label=[name(el),...labelledBy.split(/\s+/).map(id=>document.getElementById(id)?.textContent||"")].join(" ");
  return /上傳|upload/i.test(label)&&Number(el.getAttribute("aria-valuenow")??el.value)<Number(el.getAttribute("aria-valuemax")??el.max??100);
 });
 function waitingReason(){
  if(pending())return "影片仍在上傳";
  if(footerAction(next,false))return "已找到繼續，但按鈕尚未啟用";
  const count=items('button,[role=button]').filter(el=>next.test(name(el))).length;
  return "無法定位繼續按鈕（可見候選 "+count+" 個）";
 }
 const progress=message=>{globalThis.abSuiteProgress={message,at:Date.now()}};
 // Upload completion and button enablement are separate events. React can also
 // replace or briefly enable the footer while saving the description.
 async function continueStep(expected){
  let candidate=null,readySince=0,lastClick=null,attempts=0,reason="等待影片處理與繼續按鈕";
  const label=expected==="create"?"建立":"編輯";
  const report=message=>{reason=message;progress("Facebook · "+label+"："+message)};
  return wait(()=>{
   if(!address())throw Error("Facebook 編輯器頁面已變更");
   const active=currentStep(),now=Date.now();
   if(active==="share"||(expected==="create"&&active==="edit"))return active;
   if(active&&active!==expected)throw Error("Facebook 編輯器步驟已變更");
   if(lastClick!==null&&now-lastClick<30000){
    report("已按繼續，等待換頁（第 "+attempts+" 次）");return false;
   }
   if(attempts>=3)throw Error("Business Suite 按下繼續 3 次仍停在"+label+"頁；已保留影片，請檢查頁面提示");
   const action=active===expected&&!pending()&&footerAction(next);
   if(!action){
    candidate=null;readySince=0;
    report(active===expected?waitingReason():"無法辨識目前步驟");
    return false;
   }
   if(action!==candidate){candidate=action;readySince=now;}
   if(now-readySince<2000){report("繼續已可按，等待穩定 2 秒");return false;}
   if(expected==="create"&&!destination())throw Error("Facebook 發布目的地已改變");
   action.scrollIntoView({block:"nearest"});
   // Query again after scrolling; never click a detached or disabled old node.
   if(action!==footerAction(next)||!enabled(action)||pending()||currentStep()!==expected){candidate=null;return false;}
   action.click();attempts++;lastClick=now;candidate=null;
   report("已按繼續，等待換頁（第 "+attempts+" 次）");
   return false;
  },()=>"Business Suite 等待逾 10 分鐘："+reason+"；已保留影片，可接續重試",600000);
 }
 function copyFields(){
  function label(el){
   const ids=(el.getAttribute("aria-labelledby")||"").split(/\s+/).filter(Boolean);
   const names=[...['aria-label','aria-placeholder','placeholder','data-placeholder'].map(a=>el.getAttribute(a)),
    ...ids.map(id=>document.getElementById(id)?.textContent),...[...(el.labels||[])].map(l=>l.innerText)].filter(Boolean);
   if(!names.length){
    for(let group=el.parentElement;group&&group!==document.body;group=group.parentElement){
     if(group.querySelectorAll('input:not([type=hidden]),textarea,[contenteditable=true]').length!==1)break;
     const caption=[...group.querySelectorAll('label,legend,h3,h4,[role=heading]')].find(node=>visible(node)&&/^(?:Reel\s*)?(?:標題|說明|描述|貼文內容|title|description|caption)(?:\s*[·（(]|$)/i.test(clean(node.innerText)));
     if(caption){names.push(caption.innerText);break}
    }
   }
   return clean(names.join(" "));
  }
  const fields=items('input:not([type]),input[type=text],textarea,[contenteditable=true]').filter(el=>enabled(el)&&!el.readOnly);
  const title=only(fields.filter(el=>/標題|\btitle\b/i.test(label(el))));
  const desc=only(fields.filter(el=>el!==title&&/說明|描述|貼文|Reel 內容|caption|description|describe your reel|\bpost\b/i.test(label(el))));
  return {title,desc};
 }
 function nativeComposer(message){
  return Object.assign(Error(message),{usePageComposer:true});
 }
 async function saveCopy(expected,initial,repair=false){
  const keys=Object.keys(expected);
  const refs={...initial};
  const labels={title:"標題",desc:"說明"};
  const tries={title:0,desc:0};
  const last={title:0,desc:0};
  let reason="",stableSince=null;
  await wait(()=>{
   for(const key of keys){
    const el=copyFields()[key]||(refs[key]?.isConnected&&visible(refs[key])?refs[key]:null);
    if(el)refs[key]=el;
    const value=clean(el?.isContentEditable?el.innerText:el?.value);
    if(el&&value===clean(expected[key]))continue;
    stableSince=null;
    reason=labels[key]+(el?"讀回 "+value.length+" 字，預期 "+clean(expected[key]).length+" 字":"欄位未找到");
    if(el&&tries[key]<3&&Date.now()-last[key]>=1500){
     write(el,expected[key],repair?tries[key]%2===0:tries[key]%2===1);tries[key]++;last[key]=Date.now();
    }
    return false;
   }
   stableSince??=Date.now();
   return Date.now()-stableSince>=1000;
  },()=>"Business Suite 文案核對失敗："+reason);
 }
 function previewHasCopy(ep){
  const expected=[ep.title,ep.caption].map(clean);
  return items('[role=complementary][aria-label],section[aria-label],[role=region][aria-label]').some(el=>{
   if(!/預覽|preview/i.test(el.getAttribute("aria-label"))||el.querySelector('input,textarea,[contenteditable=true]'))return false;
   const text=clean(el.innerText);
   return expected.every(value=>value&&text.includes(value));
  });
 }
 const back=/^(返回|上一步|Back|Previous)$/i;
 async function backOne(){
  const stage=currentStep(),forward=footerAction(stage==="share"?share:next,false);
  for(let group=forward?.parentElement;group&&group!==document.body;group=group.parentElement){
   const prev=only([...group.querySelectorAll('button,[role=button]')].filter(el=>visible(el)&&enabled(el)&&back.test(name(el))));
   if(!prev)continue;
   prev.click();
   return wait(()=>{const step=currentStep();return step&&step!==stage&&step},"Facebook 返回後沒有切換步驟");
  }
  throw Error("Facebook 無法辨識分享列的返回按鈕");
 }
 function finalDraft(){
  return address()&&currentStep()==="share"&&!!footerAction(share,false);
 }
 function shareControlForObserver(){
  return address()&&currentStep()==="share"?footerAction(share,false):null;
 }
 async function finalAction(wasClicked=()=>false){
  return globalThis.abForm.waitForFacebookAction(()=>{
   if(wasClicked())return true;
   if(!address())throw Error("Business Suite 已離開此專頁的分享編輯器，請核對發布結果");
   return currentStep()==="share"&&!pending()&&footerAction(share);
  },()=>document,"Business Suite 尚未找到啟用的最終分享鍵，請核對目前的草稿");
 }
 async function reopen(site,ep){
  if(!finalDraft())throw Error("Facebook 草稿已切換");
  for(let i=0;i<2&&currentStep()!=="create";i++)await backOne();
  await wait(()=>sameDraft(site,ep),"已有的 Facebook 草稿無法核對本集檔名，已停止");
 }
 async function checkSavedInEditor(ep,verifyMedia=false,allowRepair=!verifyMedia){
  const title=clean(ep.title),caption=clean(ep.caption),combined=clean(ep.title+" "+ep.caption);
  const finalFields=copyFields();
  let titleOK=false,descOK=false,foreign=false,step=currentStep();
  for(let i=0;i<2&&step!=="create";i++){
   step=await backOne();
   let read;
   const inspect=()=>{
    const fields=copyFields();
    const value=key=>{
     const el=fields[key];
     return el&&el!==finalFields[key]?clean(el.isContentEditable?el.innerText:el.value):null;
    };
    const t=value("title"),d=value("desc");
    read={title:t,desc:d};
    if(t===null&&d===null)return false;
    const combinedBody=d===combined&&(t===null||!t||t===title);
    return combinedBody||((t===null||t===title)&&(d===null||d===caption));
   };
   const deadline=Date.now()+8000;
   while(!inspect()&&Date.now()<deadline)await delay(400);
   const t=read.title,d=read.desc;
   if(t!==null)titleOK=t===title;
   if(d!==null)descOK=d===caption||d===combined;
   if(d===combined&&(t===null||!t||t===title))titleOK=true;
   const other=(value,expected)=>!!value&&!expected.some(text=>text.startsWith(value));
   if(other(t,[title,clean(ep.originalTitle)])||other(d,[caption,combined,clean(ep.originalTitle+" "+ep.caption)]))foreign=true;
   if(titleOK&&descOK&&(!verifyMedia||step==="create"))break;
  }
  if(!titleOK||!descOK){
   if(!allowRepair||foreign||step!=="create"||!sameDraft("Facebook",ep))
    throw nativeComposer("Facebook 返回後未讀到本集完整文案，請核對原草稿的標題與說明");
   progress("Facebook · 已核對本集影片，正在原草稿補回文案");
   await prepareCopy(ep,true);
   await finalAction();
   await checkSavedInEditor(ep,true,false);
   return true;
  }
  if(verifyMedia&&(step!=="create"||!sameDraft("Facebook",ep)))
   throw Error("Business Suite 無法確認原草稿使用本集影片，已停止送出");
  while(step!=="share")step=await continueStep(step);
  return false;
 }
 function previewIsPublic(){
  for(const el of items('[aria-label],[title],img[alt]')){
   if(!/^(公開|所有人|Public|Everyone)$/i.test(clean(el.getAttribute("aria-label")||el.title||el.alt)))continue;
   for(let box=el.parentElement;box&&box!==document.body&&clean(box.innerText).length<400;box=box.parentElement){
    if(/Project\.AB/.test(box.innerText)&&/Reel\s*\d|\d+\s*(?:秒|seconds)/i.test(box.innerText))return true;
   }
  }
  return false;
 }
 async function prepareCopy(ep,repair=false){
  let saved=false,titleSaved=false;
  let stage=await wait(currentStep,"無法辨識 Business Suite 的建立步驟");
  for(const expected of ["create","edit","share"]){
   if(stage!==expected)continue;
   if(stage==="create")await wait(()=>{
    progress("Facebook · 建立："+waitingReason());
    return !pending()&&footerAction(next);
   },()=>"Business Suite 建立頁等待逾 10 分鐘："+waitingReason()+"；已保留影片，可接續重試",600000);
   const {title,desc}=copyFields();
   if(title||desc){
    const expected={};
    if(title)expected.title=ep.title;
    if(desc)expected.desc=title||titleSaved?ep.caption:ep.title+"\n\n"+ep.caption;
    await saveCopy(expected,{title,desc},repair);
    if(title)titleSaved=true;
    if(desc)saved=true;
   }
   if(stage==="share")break;
   stage=await continueStep(expected);
  }
  if(!saved)throw nativeComposer("Business Suite 未提供可核對的標題與說明");
 }
 async function draft(site,ep){
  if(!destination())throw Error("Facebook 發布目的地已改變");
  delete globalThis.abSuiteReady;
  progress("Facebook · 檢查影片與文案");
  await prepareCopy(ep);
  await finalAction();
  const editorProof=!previewHasCopy(ep);
  const copyRepaired=editorProof&&await checkSavedInEditor(ep);
  const verifiedAction=footerAction(share,false);
  const switchForAI=()=>only(items('input[type=checkbox],[role=switch],[role=checkbox]').filter(el=>
   /AI 標籤|AI 資訊|AI label|AI info/i.test(clean([el.getAttribute('aria-label'),el.labels?.[0]?.innerText,el.parentElement?.innerText].join(" ")))));
  if(!switchForAI())button(/^(Expand advanced settings|展開進階設定|顯示更多|Show more)$/i)?.click();
  const checked=()=>{const el=switchForAI();return !el||el.checked||el.getAttribute("aria-checked")==="true"};
  const ai=switchForAI();
  if(ai&&!checked()){
   ai.click();
   await wait(checked,"Business Suite 未確認 AI 標籤");
  }
  const publicAudience=()=>previewIsPublic()||items('input[type=radio],[role=radio]').some(el=>
   /^(公開|所有人|Public|Everyone)(?:\s|$)/i.test(clean(el.getAttribute('aria-label')||el.labels?.[0]?.innerText||(el.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>document.getElementById(id)?.innerText).filter(Boolean).join(' ')||el.closest('tr,[role=row]')?.innerText))&&
   (el.checked||el.getAttribute('aria-checked')==='true'));
  await wait(publicAudience,"Business Suite 未能確認分享對象為公開").catch(error=>{if(error.message==="Business Suite 未能確認分享對象為公開")throw nativeComposer(error.message);throw error});
  const destinationVisible=()=>items('[role=combobox]').some(e=>e.querySelector('img[alt="Facebook" i],img[alt="Instagram" i]'));
  globalThis.abSuiteReady={filename:ep.filename,size:ep.size,title:ep.title,caption:ep.caption,
   action:verifiedAction,editorProof,copyRepaired,
   settingsOK:()=>address()&&currentStep()==="share"&&checked()&&publicAudience()&&!pending()&&(!destinationVisible()||destination())};
 }
 async function submit(site,ep,wasClicked=()=>false){
  const ready=globalThis.abSuiteReady;
  if(!ready)throw Error("Business Suite 缺少本次草稿確認，請先核對發布結果");
  if(ready.filename!==ep.filename||ready.size!==ep.size||ready.title!==ep.title||ready.caption!==ep.caption)
   throw Object.assign(Error("Business Suite 草稿與本集不符"),{beforeSend:true});
  // Consume the proof now so concurrent/repeated submit calls cannot dispatch a second click.
  delete globalThis.abSuiteReady;
  let action;
  try{
   action=await finalAction(wasClicked);
   if(wasClicked())return {published:false,receipt:null};
   action.scrollIntoView({block:"nearest"});
   if(action!==ready.action||action!==footerAction(share)||(!ready.editorProof&&!previewHasCopy(ep))){
    // React can replace the footer after settings are saved. Never trust the replacement
    // until the create screen identifies the file/account and restores this episode's copy.
    await checkSavedInEditor(ep,true,!ready.copyRepaired);
    ready.editorProof=true;
    ready.action=footerAction(share,false);
    action=await finalAction(wasClicked);
    if(wasClicked())return {published:false,receipt:null};
    action.scrollIntoView({block:"nearest"});
   }
   if(action!==ready.action||action!==footerAction(share)||!enabled(action)||!ready.settingsOK())
    throw Error("Business Suite 分享設定已變更，已停止送出");
  }catch(error){
   if(!wasClicked()&&address()&&currentStep()&&footerAction(currentStep()==="share"?share:next,false))error.beforeSend=true;
   throw error;
  }
  return globalThis.abForm.facebookResult(action,ep);
 }
 return {prepare,stageFile,draft,submit,sameDraft,emptyDraft,finalDraft,reopen,shareControlForObserver};
})();
