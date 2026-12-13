/* Runs in the extension's isolated world in a single publishing tab. */
globalThis.abForm = (() => {
 const visible=e=>!!e?.getClientRects().length && getComputedStyle(e).visibility!=="hidden";
 const label=e=>(e.getAttribute("aria-label")||e.innerText?.trim()||e.title||e.querySelector('svg[aria-label],img[alt]')?.getAttribute("aria-label")||e.querySelector("img[alt]")?.alt||"").trim();
 const list=(q,root=document)=>root?[...root.querySelectorAll(q)].filter(visible):[];
 const scope=()=>list('[role="dialog"],ytcp-uploads-dialog').at(-1)||document;
 const buttons=(pattern,root=scope(),includeDisabled=false)=>list('button,[role="button"],[role="radio"],[role="menuitem"],[role="menuitemcheckbox"],a,ytcp-button,tp-yt-paper-radio-button',root).filter(e=>pattern.test(label(e))&&(includeDisabled||!e.disabled&&e.getAttribute("aria-disabled")!=="true")).filter((e,i,a)=>!a.some(other=>other!==e&&e.contains(other)));
 const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function wait(get,msg,ms=18000){
  const end=Date.now()+ms;do{const value=get();if(value)return value;await delay(400)}while(Date.now()<end);throw Error(msg);
 }
 async function click(re,composer=scope){const e=await wait(()=>{const a=buttons(re,composer());return a.length===1&&a[0]},"找不到唯一操作 "+re.source);e.click();await delay(700)}
 const only=items=>items.length===1?items[0]:null;
 const xPostSelector='[data-testid="tweetButton"],[data-testid="tweetButtonInline"]';
 function xComposer(){
  if(location.origin!=="https://x.com")return null;
  const modal=scope();
  const root=modal===document?document:modal;
  if(root===document&&!/^\/compose\/(?:post|tweet)\/?$/.test(location.pathname))return null;
  const editor=only(list(xNative+","+xEditable,root));
  if(!editor||editor.closest('article'))return null;
  if(root!==document)return root;
  for(let box=editor.parentElement;box&&box!==document.body;box=box.parentElement){
   const actions=list(xPostSelector,box).length||list('button,[role=button]',box).filter(el=>publish.X.test(label(el))).length;
   if(actions===1)return box;
  }
  return null;
 }
 function xInput(){
  const box=xComposer();if(!box)return null;
  const accepts=el=>!el.disabled&&(!el.accept||/video\/|\.(?:mp4|mov)\b|\*\/\*/i.test(el.accept));
  const files=[...box.querySelectorAll('input[type=file]')].filter(accepts);
  if(files.length)return only(files.filter(el=>el.dataset.testid==="fileInput"))||only(files);
  const linked=[...box.querySelectorAll('label[for]')].map(el=>el.control).filter(el=>el?.type==="file"&&accepts(el));
  if(linked.length)return only([...new Set(linked)]);
  // X can mount its hidden media input beside the dialog. Use it only when
  // this page contains exactly one editor and exactly one X media input.
  for(let parent=box.parentElement;parent;parent=parent.parentElement){
   if(list(xNative+","+xEditable,parent).length!==1)return null;
   const nearby=[...parent.querySelectorAll('input[type=file][data-testid=fileInput]')].filter(el=>
    accepts(el)&&!el.closest('article,[role=dialog]'));
   if(nearby.length)return only(nearby);
  }
  return null;
 }
 function xPost(){
  const box=xComposer();if(!box)return null;
  const official=list(xPostSelector,box);
  return official.length?only(official.filter(el=>!el.disabled&&el.getAttribute("aria-disabled")!=="true")):only(buttons(publish.X,box));
 }
 const xAttachment='button[aria-label^="Edit "],button[aria-label^="編輯"],[data-testid="attachments"] video';
 let xSelection=null;
 function input(site){
  if(site==="X")return xInput();
  const box=scope();
  let root=box;
  if(site==="Facebook"){
   const forms=box.querySelectorAll('form[aria-label="Reel" i],[role=form][aria-label="Reel" i]');
   if(forms.length>1)return null;
   root=forms[0]||box;
  }
  return only([...root.querySelectorAll('input[type=file]')].filter(e=>!e.disabled&&(!e.accept||/video|mp4|\*\/\*/i.test(e.accept))));
 }
 const tiktokField=()=>only(list('[data-e2e="caption_container"] [contenteditable=true]',document));
 function tiktokCounts(field){
  let scope=field.closest('[data-e2e="caption_container"]');
  for(let i=0;scope && i<4;i++,scope=scope.parentElement){
   // Studio renders the current count, slash and limit in separate spans.
   // Read the smallest complete counter, excluding the editable caption itself.
   const candidates=list("span,div",scope).filter(el=>el!==field&&!field.contains(el)&&!el.contains(field));
   const complete=el=>normal(el.innerText).match(/^([\d,]+)\s*\/\s*(4,?000|2,?200)$/);
   const counts=candidates.filter(el=>!candidates.some(child=>child!==el&&el.contains(child)&&complete(child)))
    .map(el=>normal(el.innerText).match(/^([\d,]+)\s*\/\s*(4,?000|2,?200)$/)).filter(Boolean);
   if(counts.length)return counts.map(m=>Number(m[1].replace(/,/g,"")));
  }
  return [];
 }
 const tiktokNormalize=text=>(text||"").replace(/\r\n?/g,"\n").replace(/\u00a0/g," ").replace(/[\u200B\uFEFF]/g,"");
 function tiktokEditorText(field){
  const blocks=[...field.querySelectorAll('[data-block="true"]')].filter(block=>!block.querySelector('[data-block="true"]'));
  const text=node=>node.nodeType===3?node.nodeValue:node.nodeName==="BR"?"\n":[...node.childNodes].map(text).join("");
  const lineText=line=>line.textContent===""&&line.querySelector("br")?"":text(line);
  const blockText=block=>{
   // TikTok can wrap multiple Draft.js lines, including empty ones, in one data-block.
   const styleLine=".public-DraftStyleDefault-block";
   const lines=[...block.querySelectorAll(styleLine)].filter(line=>!line.querySelector(styleLine));
   if(lines.length && lines.map(line=>line.textContent).join("")===block.textContent)
    return lines.map(lineText).join("\n");
   return lineText(block);
  };
  return tiktokNormalize(blocks.length?blocks.map(blockText).join("\n"):(field.innerText??field.textContent??""));
 }
 const tiktokCaption=ep=>socialCaption(ep).replace(/\r\n?/g,"\n").replace(/\n{2,}/g,"\n");
 function tiktokCaptionIssue(ep){
  const field=tiktokField(), expected=tiktokCaption(ep);
  if(!field)return "找不到唯一的 TikTok 說明欄";
  if(expected.length>2200)return "本集文案超過工作台 2200 字上限";
  const actual=tiktokEditorText(field), normalizedExpected=tiktokNormalize(expected);
  if(actual!==normalizedExpected){
   // Studio's first Draft block can render blank while its own full preview
   // retains the title. Accept only this exact rendering defect, with the
   // complete preview AND independent character counter matching the script.
   // Responsive Studio can hide its full preview without removing its text.
   const previews=[...document.querySelectorAll(".meta-data-top > .caption")];
   const missingTitle="\n"+normalizedExpected.split("\n").slice(1).join("\n");
   if(normal(actual)!==normal(missingTitle) || previews.length!==1 || normal(tiktokNormalize(previews[0].textContent))!==normal(normalizedExpected))
    return "TikTok 說明欄與本集原稿不符，請核對重複的文字或標籤";
  }
  const counts=tiktokCounts(field);
  if(!counts.length)return "找不到 TikTok 說明欄字數計數器";
  const normalized=tiktokNormalize(expected);
  return counts.every(n=>n===normalized.length||n===Array.from(normalized).length)?"":"TikTok 字數計數器與本集原稿不符";
 }
 async function pasteDraftText(field,text,isEmpty,rich=false,includeHtml=rich){
  field.focus();
  if(rich)await delay(1200);
  if(!isEmpty()){
   const range=document.createRange(), selection=getSelection();
   range.selectNodeContents(field);
   selection.removeAllRanges();selection.addRange(range);
   if(rich)await delay(250);
   document.execCommand("delete");
   if(rich)await delay(500);
   await wait(isEmpty,"平台尚未清除上一段文字，已停在發布前",4000);
  }
  const data=new DataTransfer();data.setData("text/plain",text);
  if(includeHtml){const escape=s=>s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");data.setData("text/html",text.split("\n").map(line=>"<p>"+(escape(line)||"<br>")+"</p>").join(""));}
  field.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true,cancelable:true,composed:true}));
 }
 async function writeTikTokCaption(ep){
  await wait(()=>!document.hidden,"TikTok 分頁需顯示以同步文案，已停在發布前",120000);
  await wait(()=>/Uploaded|已上傳/.test(document.body.innerText)&&tiktokField(),"等待 TikTok 完成上傳",120000);
    // Studio initializes the filename caption after the editor mounts.
    // Wait for that initialization to settle before replacing the text.
    let last="",stableAt=Date.now();
    await wait(()=>{const f=tiktokField();if(!f)return false;const current=f.textContent;
     if(current!==last){last=current;stableAt=Date.now()}
     return Date.now()-stableAt>=5000;
    },"等待 TikTok 文案欄初始化",30000);
    const field=tiktokField();
  if(!tiktokCaptionIssue(ep))return;
  // Draft.js owns hashtag entities. insertText can leave orphaned hashtag nodes.
  const expected=tiktokCaption(ep);
  if(expected.length>2200)throw Error("本集文案超過工作台 2200 字上限");
  const empty=()=>tiktokField()===field && tiktokEditorText(field)==="" && tiktokCounts(field).every(n=>n===0);
  // Draft.js sometimes drops the first HTML paragraph but retains its character count.
  const missingTitle="\n"+expected.split("\n").slice(1).join("\n");
  await pasteDraftText(field,expected,empty,true,tiktokEditorText(field)!==missingTitle);
  try{await wait(()=>!tiktokCaptionIssue(ep),"TikTok 文案尚未同步",30000)}
  catch(error){throw Error((tiktokCaptionIssue(ep)||error.message)+"，已停在發布前")}

 }

 async function verifyIdentity(site){
  if(site==="Instagram")return; // The adapter checks the owner profile and the Reel editor.
  if(site==="X"){
   const profile=document.querySelector('a[data-testid="AppTabBar_Profile_Link"],nav a[aria-label="Profile"],nav a[aria-label="個人檔案"]');
   if(location.origin!=="https://x.com" || profile?.origin!==location.origin ||
      profile.pathname.replace(/\/$/,"").toLowerCase()!=="/projectab_twins")
    throw Error("X 無法確認 @projectab_twins，請核對 Edge 登入帳號");
   return;
  }
  if(site==="TikTok"){
   await wait(()=>!document.hidden,"TikTok 分頁未顯示，已停在發布前",120000);
   const profile='/@project.alice.bella';
   const ownLinks=()=>list('header a[href],nav a[href],aside a[href],[data-e2e*="profile"] a[href],a[data-e2e*="profile"][href],[role="menu"] a[href],[role="dialog"] a[href]')
    .filter(a=>a.origin===location.origin && /^\/@[^/]+\/?$/.test(a.pathname));
   const correct=()=>{const links=ownLinks();return links.length && links.every(a=>a.pathname.replace(/\/$/,"").toLowerCase()===profile)};
   if(location.origin!=="https://www.tiktok.com" || !location.pathname.startsWith("/tiktokstudio/"))throw Error("TikTok Studio 網址不符");
   if(!correct()){
    const findAvatar=()=>only(list('button[aria-haspopup="dialog"]').filter(el=>el.querySelector("img") && !el.getAttribute("role"))) ||
     only(list('header [data-e2e*="avatar"],header button[aria-label*="profile" i],header [aria-label*="帳號"]'));
    const avatar=await wait(findAvatar,"TikTok Studio 尚未載入帳號選單，請確認已登入",18000);
    avatar.click();
    try{
     const links=await wait(()=>{const found=ownLinks();return found.length&&found},
      "TikTok Studio 帳號選單未提供個人資料連結",12000);
     if(!links.every(a=>a.pathname.replace(/\/$/,"").toLowerCase()===profile))
      throw Error("TikTok Studio 登入帳號與 @project.alice.bella 不符");
    }finally{if(avatar.getAttribute("aria-expanded")==="true")avatar.click()}
   }
  }
 }

 async function prepare(site,ep){
  await verifyIdentity(site);
  if(site==="Facebook")globalThis.abStopFacebookResult?.();
  if(site==="X"){
   let opened=false;
   await wait(()=>{
    if(/^\/(?:i\/flow\/login|login)(?:\/|$)/.test(location.pathname)||list('input[autocomplete=username],input[autocomplete=current-password]').length)
     throw Error("X 顯示登入頁，請先登入發布帳號");
    const box=xComposer(),file=xInput();
    if(box&&file){
     const edit=only(list(xNative+","+xEditable,box));
     if(normal(edit.value??edit.innerText)||file.files.length||list('[data-testid=attachments] video,[data-testid=attachments] img',box).length)
      throw Error("X 發文框已有草稿內容，請先保留草稿再開啟空白發文框");
     return true;
    }
    if(!opened&&!box&&location.pathname==="/home"&&scope()===document){
     const trigger=only(list('[data-testid=SideNav_NewTweet_Button]'));
     if(trigger){opened=true;trigger.click()}
    }
    return false;
   },"X 未找到可選影片的發文框。請開啟 X 的「發文」，確認能看到新增媒體按鈕",45000);
   globalThis.abParts=[];return;
  }
  if(site==="YouTube"){await click(/^(Create|建立)$/i);await click(/^(Upload videos|上傳影片)$/i)}
  if(site==="Facebook"){
   await wait(()=>list('main,[role=main],[role=dialog]').find(e=>/建立 Reel|Create (?:a )?Reel/i.test(e.innerText)),
    "未進入 Reel 建立頁，請確認 Facebook 已切換成 Project.AB 粉絲專頁");
  }
  if(site==="Instagram"){
   const profile=new URL(location.href);
   if(profile.origin!=="https://www.instagram.com"||!["/"+ep.instagramAccount,"/"+ep.instagramAccount+"/reels"].includes(profile.pathname.replace(/\/$/,"")))
    throw Error("Instagram 個人檔案與本次發布帳號不符");
   if(!(scope()!==document && input(site)))await click(/^(Create|New post|建立|建立貼文|新增貼文|新貼文)$/i);
   const choice=await wait(()=>{
    if(scope()!==document && input())return "file";
    const menu=buttons(/^(Post|貼文)$/i).filter(e=>e.getAttribute("role")!=="tab" && !e.getAttribute("href")?.startsWith("/"+ep.instagramAccount+"/"));
    return menu.length===1&&menu[0];
   },"尚未出現 Instagram 新貼文選單或檔案欄位");
   if(choice!=="file")choice.click()
  }
  await wait(()=>input(site),"請確認發布帳號已登入並開啟建立影片頁");globalThis.abParts=[];
 }
 async function fill(q,text,root=scope,timeout=18000,missing="找不到唯一的文案欄位"){
  const el=await wait(()=>{
   const box=typeof root==="function"?root():root;
   return box&&(typeof q==="function"?q(box):only(list(q,box)));
  },missing,timeout);
  el.focus();if(el.isContentEditable){const range=document.createRange();range.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(range);document.execCommand("insertText",false,text)}
  else {Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),"value").set.call(el,text);el.dispatchEvent(new Event("input",{bubbles:true}))}
  await wait(()=>normal(el.isContentEditable?el.innerText:el.value)===normal(text),"文案寫入後核對失敗",2000)
 }
 const normal=text=>(text||"").replace(/\s+/g," ").trim();
 async function ai(box=scope()){
  const controls=list('[role=switch],input[type=checkbox]',box);
  const control=controls.find(e=>/AI|人工智慧/i.test(e.getAttribute("aria-label")||e.closest("label")?.innerText||"")) ||
   (controls.length===1 && /新增 AI 標籤|Add AI label/i.test(box.innerText)?controls[0]:null);
  if(!control)throw Error("找不到 AI 標籤");
  if(control.getAttribute("aria-checked")!=="true"&&!control.checked)control.click()
 }
 const publish={YouTube:/^(Publish|發佈|發布)$/i,Instagram:/^(Share|分享)$/i,Facebook:/^(Publish|發佈|發布|Share|分享)$/i,TikTok:/^(Post|發佈|發布)$/i,X:/^(Post|發佈|發文)$/i};
 const next=/^(Next|Continue|下一步|繼續)$/i;
 const igField=['aria-label','aria-placeholder','placeholder','data-placeholder'].flatMap(attr=>['caption','說明文字','撰寫說明'].flatMap(name=>['[contenteditable=true]','textarea'].map(tag=>tag+'['+attr+'*="'+name+'" i]'))).join(',');
 function instagramCounts(box){
  const candidates=[...list('button,[role=button],span',box),...list('div',box).filter(el=>el.childElementCount===0)];
  return candidates.map(el=>normal(el.innerText).match(/^([\d,]+)\s*\/\s*2,?200$/)).filter(Boolean).map(m=>Number(m[1].replace(/,/g,'')));
 }
 function editorText(field){
  return (field.value ?? field.innerText ?? "").replace(/\r\n?/g,"\n").replace(/\u00a0/g," ");
 }
 function instagramCaptionSaved(ep){
  const box=scope(),field=only(list(igField,box));
  if(!field)return false;
  const expected=socialCaption(ep);
  if(editorText(field)!==expected)return false;
  const counts=instagramCounts(box);
  return counts.length>0 && counts.every(n=>n===expected.length || n===Array.from(expected).length);
 }
 async function writeInstagramCaption(ep){
  const text=socialCaption(ep);
  if(text.length>2200)throw Error("IG 文案超過 2200 字，已保留草稿");
  const field=only(list(igField,scope()));
  if(!field)throw Error("Instagram 沒有可辨識的說明文字欄");
  const selection=getSelection();
  function selectContents(atStart=false){
   const range=document.createRange();
   range.selectNodeContents(field);
   if(atStart)range.collapse(true);
   selection.removeAllRanges();
   selection.addRange(range);
  }
  if(!instagramCaptionSaved(ep)){
   field.focus();
   if(field.isContentEditable){
    if(editorText(field).trim() || instagramCounts(scope()).some(n=>n!==0)){
     selectContents();
     document.execCommand("delete");
    }
    await wait(()=>{
     const counts=instagramCounts(scope());
     return field.isConnected && !editorText(field).trim() && counts.length && counts.every(n=>n===0);
    },"IG 尚未清空舊文案，已保留草稿",4000);
    selectContents(true);
    const data=new DataTransfer();
    data.setData("text/plain",text);
    field.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true,cancelable:true,composed:true}));
   }else{
    await fill(igField,text);
   }
   await wait(()=>instagramCaptionSaved(ep),"IG 未保留一份完整文案，已暫停分享",5000);
  }
  // Leave the final hashtag before a click can select an autocomplete suggestion.
  if(field.isContentEditable)selectContents(true);
  else field.setSelectionRange(0,0);
  field.blur();
  await delay(300);
  if(!instagramCaptionSaved(ep))throw Error("IG 離開文字欄後改寫了文案，已保留草稿");
 }

 const fbField=['aria-label','aria-placeholder','placeholder','data-placeholder'].flatMap(attr=>['Reel','說明','描述','caption','description'].flatMap(word=>['[contenteditable=true]','textarea'].map(tag=>tag+'['+attr+'*="'+word+'" i]'))).join(',');
 async function writeFacebookCaption(text){
  const field=()=>only(list(fbField,fbComposer()));
  const value=()=>{const el=field();return normal(el?.isContentEditable?el.innerText:el?.value)};
  const el=field();
  if(el?.isContentEditable&&value()!==normal(text)){
   el.focus();
   const range=document.createRange();range.selectNodeContents(el);
   const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
   const data=new DataTransfer();data.setData("text/plain",text);
   el.dispatchEvent(new ClipboardEvent("paste",{bubbles:true,cancelable:true,composed:true,clipboardData:data}));
   await wait(()=>value()===normal(text),"",1500).catch(()=>false);
  }
  if(value()!==normal(text))await fill(fbField,text,fbComposer);
  field()?.blur();
  await delay(400);
  await wait(()=>value()===normal(text),"Facebook 編輯器離開欄位後沒有保留本集文案",3000);
 }
 const xNative='textarea[data-testid^="tweetTextarea"],textarea[aria-label="What\'s happening?" i],textarea[placeholder="What\'s happening?" i],textarea[aria-label*="新鮮事"],textarea[aria-label*="正在發生"]';
 const xEditable='[contenteditable=true][data-testid^="tweetTextarea"],[data-testid^="tweetTextarea"] [contenteditable=true]';
 const socialCaption=ep=>ep.title+"\n\n"+ep.caption;
 function instagramSelection(ep){
  const box=scope();
  if(box===document||!["/"+ep.instagramAccount,"/"+ep.instagramAccount+"/reels"].includes(location.pathname.replace(/\/$/,"")))return null;
  const select=only(buttons(/^(從電腦選擇|Select from computer)$/i,box));
  const files=input("Instagram")?.files;
  const file=files?.length===1&&files[0];
  return select && file?.name===ep.filename && file.size===ep.size ? {select,file} : null;
 }
 async function enterInstagramEditor(ep){
  // Give the normal selection time to render crop/edit. Only use the drop zone
  // when the same file is still sitting in the unchanged initial picker.
  if(!instagramSelection(ep))return;
  const editor=()=>buttons(next).length===1||only(list(igField,scope()));
  const end=Date.now()+6000;
  while(Date.now()<end && instagramSelection(ep) && !editor())await delay(300);
  const selected=instagramSelection(ep);
  if(!selected||editor())return;
  if(instagramBusy(scope()))return;
  const transfer=new DataTransfer();transfer.items.add(selected.file);
  for(const type of ["dragenter","dragover","drop"]){
   selected.select.dispatchEvent(new DragEvent(type,{bubbles:true,cancelable:true,composed:true,dataTransfer:transfer}));
  }
  await wait(()=>editor()||!instagramSelection(ep),"Instagram 仍停在選檔頁：已交付 "+ep.filename+"，尚未顯示編輯畫面",30000);
 }
 function instagramStage(){
  const box=scope();
  if(box===document)return "";
  if(only(list(igField,box))&&only(buttons(publish.Instagram,box,true)))return "caption";
  const headings=list('h1,h2,[role=heading]',box).map(el=>normal(el.innerText));
  if(headings.some(text=>/^(編輯|Edit)$/i.test(text)))return "edit";
  if(headings.some(text=>/^(裁切|Crop)$/i.test(text)))return "crop";
  return "";
 }
 function instagramVideo(stage){
  const videos=list("video",scope());
  let video=only(videos);
  // The edit screen also mounts a small video for the cover picker.
  if(stage==="edit" && videos.length>1){
   const previews=videos.map(element=>{
    const {width,height}=element.getBoundingClientRect();
    return {element,area:width*height};
   }).sort((a,b)=>b.area-a.area);
   if(previews[0].area>previews[1].area)video=previews[0].element;
  }
  return video?.currentSrc && !video.error && video.readyState>=2 && video.videoWidth>0 && video.videoHeight>0 ? video : null;
 }
 function instagramBusy(box){
  if(box.getAttribute?.("aria-busy")==="true")return true;
  return list('progress,[role=progressbar],[aria-busy=true]',box).some(el=>{
   if(el.getAttribute("aria-busy")==="true")return true;
   if(el.tagName==="PROGRESS")return el.position!==1;
   if(el.getAttribute("role")!=="progressbar")return true;
   const now=el.getAttribute("aria-valuenow"),max=el.getAttribute("aria-valuemax")??"100",min=el.getAttribute("aria-valuemin")??"0";
   return !now?.trim()||!max.trim()||![now,max,min].every(v=>Number.isFinite(Number(v)))||
    Number(max)<=Number(min)||Number(now)!==Number(max);
  });
 }
 function instagramAction(pattern,box){
  const button=only(buttons(pattern,box));
  return button&&!button.closest('[aria-disabled=true],[inert],:disabled')?button:null;
 }
 async function selectInstagramOriginal(){
  const crop=/^(?:Select (?:crop|aspect ratio)(?: size)?|Change aspect ratio|選擇[「『]?(?:裁切|裁剪|長寬比|外觀比例|顯示比例).*|調整(?:裁切|長寬比|比例).*)$/i;
  const control=await wait(()=>only(buttons(crop)),"IG 裁切頁找不到比例選單",15000);
  control.click();
  const option=await wait(()=>{
   const items=list('button,[role=button],[role=option],[role=radio],[role=menuitem],span',scope())
    .filter(el=>/^(?:原始(?:尺寸|比例|大小)?|Original(?: aspect ratio)?)(?:$|\s)/i.test(label(el)));
   return only(items.filter(el=>!items.some(child=>child!==el&&el.contains(child))));
  },"IG 未顯示原始比例選項",10000);
  (option.closest('button,[role=button],[role=option],[role=radio],[role=menuitem]')||option).click();
 }
 async function advanceInstagram(){
  let stage=await wait(instagramStage,"IG 選檔後未顯示裁切或編輯畫面",90000);
  while(stage!=="caption"){
   if(stage==="crop")await selectInstagramOriginal();
   const expected=stage==="crop"?["edit","caption"]:["caption"];
   const deadline=Date.now()+90000;
   let attempts=0,retryAfter=0,advanced=false;
   while(Date.now()<deadline){
    const current=instagramStage();
    if(expected.includes(current)){stage=current;advanced=true;break}
    const box=scope();
    const button=current===stage && !instagramBusy(box) && instagramVideo(stage) && instagramAction(next,box);
    if(!button && attempts){
     // Wait for navigation to settle after IG disables the editor or shows upload progress.
     retryAfter=Date.now()+12000;
    }else if(button && Date.now()>=retryAfter && attempts<3){
     button.click();attempts++;retryAfter=Date.now()+12000;
    }
    await delay(400);
   }
   if(!advanced)throw Error("IG 停在"+(stage==="crop"?"裁切頁":"編輯頁")+"，尚未進入下一步；已保留草稿");
  }
 }
 function matchesSocialDraft(site,ep){
  if(site==="Facebook"){
   const preview=facebookPreview();
   if(!ep.title?.trim()||!ep.caption?.trim()||!preview||buttons(publish.Facebook,fbComposer()).length!==1)return false;
   if(preview.querySelector('textarea,input:not([type=hidden]),[contenteditable=true]'))return false;
   if(!list('h1,h2,h3,[role=heading],a',preview).some(el=>label(el)==="Project.AB"))return false;
   const lines=preview.innerText.split(/\r?\n/).map(line=>line.trim());
   const index=lines.indexOf("Project.AB");
   if(index<0)return false;
   const title=normal(ep.title), caption=normal(ep.caption);
   return lines.slice(index+1).some((line,i)=>{
    const first=normal(line);
    if(first!==title&&!first.startsWith(title+" "))return false;
    return normal(lines.slice(index+1+i).join(" ")).indexOf(caption,title.length)>=0;
   });
  }
  const box=site==="X"?xComposer():scope();
  if(!box||box===document)return false;
  if(site==="X"){
   const edit=only(list('button[aria-label^="Edit "],button[aria-label^="編輯"]',box));
   const ready=list('[role="status"]',box).filter(el=>[ep.filename+": Ready",ep.filename+"：就緒",ep.filename+": 就緒"].includes(normal(el.innerText)));
   return !!edit && (label(edit).replace(/^(Edit |編輯\s*)/i,"")===ep.filename || ready.length===1);
  }
  if(site==="Instagram"){
   if(instagramSelection(ep))return true;
   // An old cropped draft can have the same copy and a square video. Only
   // resume the caption screen for the media attached by this uploader.
   const proof=globalThis.abInstagramDraft;
   const video=only(list("video",box));
   if(!video||proof?.filename!==ep.filename||proof.size!==ep.size||proof.video!==video||proof.src!==video.currentSrc)return false;
   return instagramCaptionSaved(ep) && buttons(publish.Instagram,box).length===1 &&
    box.innerText.split(/\r?\n/).some(line=>line.trim()===ep.instagramAccount);
  }
  return false;
 }
 function fbComposer(){
  const box=scope();
  return box===document?(only(list('main,[role=main]'))||document.body):box;
 }
 function canResumeSocialDraft(site,ep){
  if(site==="TikTok")return location.origin==="https://www.tiktok.com" && location.pathname.replace(/\/$/,"")==="/tiktokstudio/upload" &&
   !!tiktokField() && /Uploaded|已上傳/.test(document.body.innerText) &&
   document.body.innerText.split(/\r?\n/).some(line=>line.trim()===ep.filename);
  if(matchesSocialDraft(site,ep))return true;
  return (site==="Instagram"||site==="Facebook")&&!!ep.originalTitle&&ep.originalTitle!==ep.title&&
   matchesSocialDraft(site,{...ep,title:ep.originalTitle});
 }
 function facebookPreview(){
  return only(list('aside[aria-label],[role=complementary][aria-label],[role=region][aria-label],section[aria-label]').filter(el=>
   /^(?:Facebook\s*)?(?:(?:貼文|Reel)\s*預覽|(?:Post|Reel) preview)$/i.test(el.getAttribute("aria-label").trim())));
 }
 let nativeProof=null;
 async function verifyFacebookEditor(ep){
  nativeProof=null;
  if(matchesSocialDraft("Facebook",ep))return;
  const field=()=>only(list(fbField,fbComposer()));
  const oldField=field();
  const back=only(buttons(/^(返回|上一步|Back|Previous)$/i,fbComposer()));
  if(!back)throw Error("Facebook 無法返回原草稿核對文案，已停在分享前");
  back.click();
  const input=await wait(()=>{const el=field();return el&&el!==oldField&&el},"Facebook 返回後未找到重新開啟的說明欄，已保留草稿");
  if(normal(input.isContentEditable?input.innerText:input.value)!==normal(socialCaption(ep)))
   throw Error("Facebook 返回後內文未完整保存，已保留草稿");
  await advanceUntil(()=>only(buttons(publish.Facebook,fbComposer())),"Facebook Reel",fbComposer);
  await facebookSettings();
  nativeProof={ep:ep.filename,copy:socialCaption(ep),button:only(buttons(publish.Facebook,fbComposer())),url:location.href};
 }
 const publicAudience=/^(?:所有人|公開|Everyone|Public)(?:\s|$)/i;
 const friendsAudience=/^(?:朋友|Friends|只限本人|Only me)(?:\s|$)/i;
 function audienceName(el){
  const ids=(el.getAttribute("aria-labelledby")||"").split(/\s+/).filter(Boolean);
  return normal(el.getAttribute("aria-label")||ids.map(id=>document.getElementById(id)?.textContent).join(" ").trim()||
   el.innerText||el.labels?.[0]?.innerText);
 }
 function audienceButton(pattern){
  const box=fbComposer();
  const prefix=/^(?:(?:貼文分享對象|分享對象|Post audience|Audience)\s*[:：]?\s*)+/i;
  return only(list('button,[role=button]',box).filter(el=>
   [audienceName(el),normal(el.innerText)].some(name=>pattern.test(name.replace(prefix,"")))));
 }
 function facebookAiSwitch(){
  const matches=list('[role=switch],input[type=checkbox]',fbComposer()).filter(el=>
   /^(?:新增\s*AI\s*標籤|Add (?:an? )?AI label)(?:\s|$)/i.test(audienceName(el)));
  // Page settings render one switch as a clickable row containing a second switch input.
  return only(matches.filter(el=>!matches.some(other=>other!==el&&other.contains(el))));
 }
 const isEnabledSwitch=el=>el?.getAttribute("aria-checked")==="true"||el?.checked===true;
 async function facebookSettings(){
  await publicReel();
  const toggle=facebookAiSwitch();
  if(!toggle)return;
  if(!isEnabledSwitch(toggle))toggle.click();
  await wait(()=>isEnabledSwitch(facebookAiSwitch()),"Facebook 未確認 AI 標籤已開啟");
 }
 async function publicReel(){
  if(audienceButton(publicAudience))return;
  const current=audienceButton(friendsAudience);
  if(!current && list('[aria-label],p',fbComposer()).some(el=>
   /^(?:(?:分享對象|觀眾|Audience)\s*[:：]\s*)?(?:所有人|公開|Everyone|Public)$/i.test(audienceName(el))))return;
  if(!current)throw Error("無法辨識這支 Reel 的分享對象");
  current.click();
  const radio=await wait(()=>only(list('input[type=radio],[role=radio]',fbComposer())
   .filter(el=>publicAudience.test(audienceName(el)))),"找不到 Reel 的「所有人」選項");
  if(!radio.checked&&radio.getAttribute("aria-checked")!=="true")radio.click();
  await wait(()=>list('input[type=radio],[role=radio]',fbComposer()).some(el=>publicAudience.test(audienceName(el))&&
   (el.checked||el.getAttribute("aria-checked")==="true")),"Facebook 未選取「所有人」");
  await click(/^(完成|Done)$/i,fbComposer);
  await wait(()=>audienceButton(publicAudience),"Reel 設定未顯示分享給所有人");
 }
 // Both Meta wizards may skip an editing step or reuse the same Next button.
 async function advanceUntil(ready,site,composer=scope,beforeNext){
  for(let step=0;step<=3;step++){
   const result=await wait(()=>ready()?"ready":only(buttons(next,composer())),site+" 等待編輯畫面或下一步",90000);
   if(result==="ready")return;
   if(step===3)break;
   if(beforeNext)await beforeNext();
   const before=normal(composer().innerText);
   result.click();
   await wait(()=>ready()||!result.isConnected||!visible(result)||normal(composer().innerText)!==before,site+" 尚未切換編輯步驟",45000);
  }
  throw Error(site+" 未到達預期的編輯畫面");
 }
 async function xDisclosure(){
  const disclosure=/^(Content Disclosures|內容揭露|內容揭示)$/i;
  const more=/^(More|更多)$/i;
  const composer=xComposer();
  if(!composer)throw Error("找不到 X 貼文編輯視窗");
  const toolbar=re=>only(buttons(re,composer).filter(el=>!el.closest('[role=menu]')));
  const menuItem=()=>only(list('[role=menu] [role=menuitem]').filter(el=>disclosure.test(label(el))));
  const option=()=>only(list('[role=menu] [role=menuitemcheckbox],[role=menu] [role=checkbox],[role=menu] input[type=checkbox]').filter(el=>
   /^(Made with AI|使用 AI 製作|由 AI 製作)$/i.test(normal(el.getAttribute("aria-label")||el.textContent))));
  let restoreWidth;
  async function open(){
   if(option())return option();
   let trigger=toolbar(disclosure)||menuItem();
   if(!trigger){
    const overflow=await wait(()=>toolbar(more),"找不到 X 編輯器的更多選單");
    overflow.click();
    trigger=await wait(menuItem,"X 更多選單尚未出現內容揭露");
   }
   const nested=trigger.getAttribute("role")==="menuitem";
   trigger.click();
   try{return await wait(option,"X 未顯示 Made with AI",4000)}catch(error){
    if(!nested||restoreWidth)throw error;
    // Some narrow layouts unmount the overflow item before its submenu opens.
    // Give this editor room for the direct disclosure control, then restore it.
    const value=composer.style.getPropertyValue("min-width");
    const priority=composer.style.getPropertyPriority("min-width");
    restoreWidth=()=>value?composer.style.setProperty("min-width",value,priority):composer.style.removeProperty("min-width");
    composer.style.setProperty("min-width",Math.max(960,composer.clientWidth+300)+"px","important");
    const direct=await wait(()=>toolbar(disclosure),"X 更多選單已關閉，編輯器仍未顯示內容揭露",5000);
    direct.click();
    return wait(option,"X 未顯示 Made with AI",5000);
   }
  }
  const checked=el=>el?.getAttribute("aria-checked")==="true"||el?.checked===true;
  try{
   const item=await open();
   if(!checked(item)){
    item.click();
    await wait(()=>checked(option())||!option(),"X 未套用 Made with AI");
    if(!checked(await open()))throw Error("X 未確認 Made with AI 已勾選");
   }
   if(option()){
    const trigger=toolbar(disclosure);
    if(trigger)trigger.click();
    else composer.querySelector(xNative+","+xEditable)?.click();
   }
  }finally{restoreWidth?.()}
 }
 async function finishSocial(site,ep){
  const caption=socialCaption(ep);
  if(site==="Instagram"){
   await enterInstagramEditor(ep);
   await advanceInstagram();
   if(!scope().innerText.split(/\r?\n/).some(line=>line.trim()===ep.instagramAccount))
    throw Error("IG 分享頁的發布帳號不符");

   const video=await wait(instagramVideo,"IG 分享頁尚未載入本集影片",45000);
   const src=video.currentSrc;
   if(ep.disclose)await ai();
   await wait(()=>!instagramBusy(scope())&&instagramAction(publish.Instagram,scope()),"IG 分享鍵尚未啟用，已保留草稿",45000);
   if(video!==instagramVideo()||video.currentSrc!==src)throw Error("IG 影片預覽已變更，請核對草稿");
   await writeInstagramCaption(ep);
   if(video!==instagramVideo()||video.currentSrc!==src)throw Error("IG 影片預覽已變更，請核對草稿");
   globalThis.abInstagramDraft={filename:ep.filename,size:ep.size,video,src,restoredCopy:caption};
  }else if(site==="Facebook"){
   await advanceUntil(()=>{
    return only(list(fbField,fbComposer()));
   },"Facebook Reel",fbComposer);
   await writeFacebookCaption(caption);
   await advanceUntil(()=>{
    return only(buttons(publish.Facebook,fbComposer()));
   },"Facebook Reel",fbComposer);
   await facebookSettings();
   await verifyFacebookEditor(ep);
  }else if(site==="X"){
   const attachment=await wait(()=>list(xAttachment,xComposer())[0],"等待 X 完成影片預覽",90000);
   if(xSelection?.name===ep.filename&&xSelection?.size===ep.size)xSelection.attachment=attachment;
   const selector=await wait(()=>[xNative,xEditable].find(q=>only(list(q,xComposer()))),"找不到 X 貼文的文字欄位");
   const field=only(list(selector,xComposer()));
   if(normal(editorText(field))!==normal(caption)){
    if(field.isContentEditable){
     await pasteDraftText(field,caption,()=>field.isConnected&&!editorText(field).trim());
     await wait(()=>normal(editorText(field))===normal(caption),"X 未保留本集完整文案",5000);
    }else await fill(selector,caption,xComposer);
   }
   /* Optional X disclosure is left at its platform default. */
  }else throw Error("不支援的平台");
  await wait(()=>site==="X"?xPost():buttons(publish[site],site==="Facebook"?fbComposer():scope()).length===1,"尚未到達發布畫面",90000);
 }
 const youtubeComposer=()=>only(list("ytcp-uploads-dialog"));
 function sameDraft(ep){
  const box=youtubeComposer();
  return !!box && box.innerText.split(/\r?\n/).some(line=>line.trim()===ep.filename);
 }
 async function youtubeDetails(ep){
  const titleSelector='#title-textarea [contenteditable=true][role=textbox], [contenteditable=true][aria-label*="影片內容的標題"],[contenteditable=true][aria-label*="title" i]';
  const descriptionSelector='#description-textarea [contenteditable=true][role=textbox],[contenteditable=true][aria-label*="向觀眾介紹你的影片"],[contenteditable=true][aria-label*="Tell viewers" i]';
  const box=await wait(youtubeComposer,"等待 YouTube 上傳草稿",60000);
  if(!list(titleSelector,box).length){
   const details=list('[role=tab]',box).find(e=>/^(詳細資訊|Details)$/i.test(label(e)));
   if(details)details.click();
  }
  const field=(specific,legacy)=>current=>{
   const matches=list(specific,current);
   return only(matches.length?matches:list(legacy,current));
  };
  await fill(field(titleSelector,'#title-textarea [contenteditable=true]'),ep.title,youtubeComposer,60000,"YouTube 草稿無法唯一辨識標題欄");
  await fill(field(descriptionSelector,'#description-textarea [contenteditable=true]'),ep.caption,youtubeComposer,60000,"YouTube 草稿無法唯一辨識說明欄");
  const audience=await wait(()=>{
   const current=youtubeComposer();if(!current)return null;
   const radios=list('[role=radio],tp-yt-paper-radio-button',current);
   return radios.find(e=>e.getAttribute('name')==='VIDEO_MADE_FOR_KIDS_NOT_MFK') ||
          radios.find(e=>/No, it.s not made for kids|否[，,]\s*這不是兒童專屬(?:的)?影片/i.test(label(e)));
  },"找不到一般觀眾選項");
  audience.click();
  const visibility=list('[role=tab]',youtubeComposer()).find(e=>/^(瀏覽權限|Visibility)$/i.test(label(e)));
  if(visibility)visibility.click();
  else for(let i=0;i<3;i++)await click(/^(Next|下一步)$/i,youtubeComposer);
  await click(/^(Public|公開)$/i,youtubeComposer);
 }
 async function resume(site,ep){
  if(site!=="YouTube" || !sameDraft(ep))throw Error("請開啟本集原有的 YouTube 上傳草稿");
  await youtubeDetails(ep);
  await wait(()=>youtubeComposer()&&buttons(publish.YouTube,youtubeComposer()).length===1,"等待原草稿的發布按鈕");
 }
 function stageFile(site,ep){
  
  const dt=new DataTransfer();dt.items.add(new File(globalThis.abParts,ep.filename,{type:"video/mp4"}));delete globalThis.abParts;
  const el=input(site);if(!el)throw Error("影片欄位已變更");el.files=dt.files;
  if(site==="Instagram" && (el.files[0]?.name!==ep.filename||el.files[0]?.size!==ep.size))throw Error("IG 所選影片與本集不符");
  if(site==="X"){
   const file=el.files[0];
   if(file?.name!==ep.filename||file?.size!==ep.size)throw Error("X 所選影片與本集檔名或大小不符");
   xSelection={name:file.name,size:file.size};
  }
  return el;
 }
 async function draft(site,ep){
  if(site==="TikTok" && canResumeSocialDraft(site,ep))return finishTikTokDraft(ep);
  const el=stageFile(site,ep);
  if(site==="Instagram")el.dispatchEvent(new Event("input",{bubbles:true,composed:true}));
  el.dispatchEvent(new Event("change",{bubbles:true,composed:true}));await delay(2000);
  if(["Instagram","Facebook","X"].includes(site))return finishSocial(site,ep);
  const caption=socialCaption(ep);
  if(site==="TikTok")await finishTikTokDraft(ep);
  if(site==="YouTube")await youtubeDetails(ep);
  await wait(()=>buttons(publish[site],site==="YouTube"?youtubeComposer():scope()).length===1,"尚未到達發布畫面",90000)
 }
 async function finishTikTokDraft(ep){
  await writeTikTokCaption(ep);
  if(!only(list('button[role="combobox"],[role="combobox"]').filter(el=>/^(所有人|Everyone)$/i.test(normal(el.innerText)))))throw Error("無法核對公開狀態");
  if(ep.disclose){
   const more=list("button,span").find(e=>/^(顯示更多|Show more)$/i.test(label(e)));more?.click();
   const toggle=await wait(()=>document.querySelector('[data-e2e="aigc_container"] [aria-checked]'),"找不到 AI 標籤");
   if(toggle.getAttribute("aria-checked")==="false"){toggle.click();await delay(500);if(buttons(/^(開啟|Turn on)$/i).length===1)await click(/^(開啟|Turn on)$/i)}
   await wait(()=>document.querySelector('[data-e2e="aigc_container"] [aria-checked]')?.getAttribute("aria-checked")==="true","TikTok 未確認合成內容揭露");
  }
 }
 async function facebookResult(button,ep){
  globalThis.abStopFacebookResult?.();
  const source=new URL(location.href);
  const regions='[role=alert],[role=status],[aria-live=polite],[aria-live=assertive],[role=dialog],h1,h2,h3';
  const initial=list(regions,document);
  const previous=new Map(initial.map(el=>[el,normal(el.innerText)]));
  const initialText=new Set(previous.values());
  const success=/(?:Reel|連續短片|貼文)\s*已(?:經|成功)?(?:發[布佈]|分享)|(?:已成功|已經|已)(?:分享|發[布佈])(?:了)?(?:你的|您的|這支|這則)?\s*(?:Reel|貼文)|(?:your|the) (?:reel|post) (?:has been |was |is now )(?:successfully )?(?:published|shared|live)|(?:reel|post) (?:successfully (?:published|shared)|published successfully)/i;
  const processing=/(?:Reel|影片|短片)\s*(?:(?:仍在|正在)(?:處理|上傳|發[佈布])|處理中|上傳中)|(?:正在處理|正在上傳)(?:你的|您的)?\s*(?:影片|Reel)|(?:your|the) (?:reel|video) is (?:being processed|processing|uploading)/i;
  const denied=/(?:無法|未能|不能)(?:發[布佈]|分享)(?:你的|您的|這支)?\s*(?:Reel|貼文)|(?:could not|couldn.t|unable to) (?:publish|share) (?:your |this )?(?:reel|post)/i;
  let receipt=null, published=false;
  // Watch the share response in this document. Never visit a results page or repeatedly scan it.
  return new Promise((resolve,reject)=>{
   let finished=false, lastProof="", writes=Promise.resolve();
   const observer=new MutationObserver(mutations=>{
    const affected=new Set();
    for(const mutation of mutations){
     const el=mutation.target.nodeType===1?mutation.target:mutation.target.parentElement;
     const parent=el?.closest(regions);
     if(parent)affected.add(parent);
     for(const node of mutation.addedNodes){
      if(node.nodeType!==1)continue;
      if(node.matches(regions))affected.add(node);
      for(const region of node.querySelectorAll(regions))affected.add(region);
     }
    }
    inspect(affected);
   });
   // Free the panel while a slow platform response can still arrive in this document.
   const release=setTimeout(()=>resolve({published:false,receipt}),12000);
   const deadline=setTimeout(()=>finish(),300000);
   function persist(value){
    if(!ep?.facebookAttempt)return;
    const proof={attempt:ep.facebookAttempt,...value}, mark=JSON.stringify(proof);
    if(mark===lastProof)return;
    lastProof=mark;
    writes=writes.then(()=>chrome.storage.local.set({["fb-result/"+ep.facebookAttempt]:proof}));
    writes.catch(reject);
   }
   function finish(error){
    if(finished)return;
    finished=true;observer.disconnect();clearTimeout(release);clearTimeout(deadline);
    if(globalThis.abStopFacebookResult===finish)delete globalThis.abStopFacebookResult;
    writes.then(()=>error?reject(error):resolve({published,receipt}),reject);
   }
   function inspect(elements){
    if(finished)return;
    try{
     if(!sameFacebookComposer(source)){finish();return}
     for(const el of elements){
      if(!visible(el))continue;
      const text=normal(el.innerText),before=previous.get(el)||"";
      if(!text||text===before||initialText.has(text))continue;
      previous.set(el,text);
      if(denied.test(text)&&!denied.test(before)){
       persist({published:false,rejected:true,message:text.slice(0,200)});
       finish(Object.assign(Error(text.slice(0,200)),{rejectedByPlatform:true}));return;
      }
      if(!success.test(text)&&!processing.test(text))continue;
      const box=el.closest('[role=dialog]')||el;
      const urls=new Set(list('a[href]',box).map(a=>new URL(a.href)).filter(u=>
       u.origin==="https://www.facebook.com"&&/^\/reel\/\d+\/?$/.test(u.pathname)).map(u=>u.origin+u.pathname.replace(/\/?$/,"/")));
      if(urls.size===1)receipt=[...urls][0];
      if(success.test(text)&&!success.test(before))published=true;
      if(published||receipt)persist({published,receipt});
     }
     if(published)finish();
    }catch(error){finish(error)}
   }
   try{
    globalThis.abStopFacebookResult=finish;
    observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:["role","aria-live","aria-hidden","hidden"]});
    button.click();
    inspect(list(regions,document));
   }catch(error){finish(error)}
  });
 }
 async function waitForFacebookAction(ready,composer,message){
  const start=Date.now(),limit=start+600000;
  let deadline=start+45000,high=null;
  for(;;){
   const action=ready();
   if(action)return action;
   const meter=only(list('[role=progressbar][aria-valuenow],progress[value]',composer()));
   if(meter){
    const native=meter.tagName==="PROGRESS";
    const raw=meter.getAttribute(native?"value":"aria-valuenow");
    const min=native?0:Number(meter.getAttribute("aria-valuemin")||0);
    const max=Number(meter.getAttribute(native?"max":"aria-valuemax")||(native?1:100));
    const value=Number(raw);
    if(raw?.trim()&&Number.isFinite(value)&&Number.isFinite(min)&&Number.isFinite(max)&&max>min&&value>=min&&value<=max){
     const fraction=(value-min)/(max-min);
     if(high!==null&&fraction>high)deadline=Math.min(limit,Date.now()+45000);
     high=Math.max(high??fraction,fraction);
    }
   }
   if(Date.now()>=deadline)throw Error(message);
   await delay(400);
  }
 }
 function sameFacebookComposer(url){
  const current=new URL(location.href);
  return current.origin===url.origin&&current.pathname.replace(/\/$/,"")===url.pathname.replace(/\/$/,"")&&
   current.searchParams.get("asset_id")===url.searchParams.get("asset_id");
 }
 async function traceFacebookShare(ep,submit){
  // Observe the existing adapter without clicking or changing its chosen action.
  const url=new URL(location.href);
  const inComposer=(url.origin==="https://www.facebook.com"&&/^\/reels\/create\/?$/.test(url.pathname))||
   (url.origin==="https://business.facebook.com"&&/^\/latest\/reels_composer\/?$/.test(url.pathname));
  if(!inComposer||!ep.facebookAttempt)return submit();
  const phaseWrites=[];
  let ready=false,clicked=false;
  function remember(phase){
   try{
    const key="fb-"+phase+"/"+ep.facebookAttempt;
    phaseWrites.push(chrome.storage.local.set({[key]:true}).catch(()=>{}));
   }catch{/* Losing a diagnostic never changes the publish result. */}
  }
  function shareControl(){
   try{
    if(!sameFacebookComposer(url))return null;
    if(url.origin==="https://business.facebook.com"&&globalThis.abSuite?.shareControlForObserver)
     return globalThis.abSuite.shareControlForObserver();
    const root=fbComposer();
    const candidates=list('button,[role=button],input[type=submit]',root).filter(el=>
     !el.closest("nav,aside,[role=menu],[role=navigation]")&&publish.Facebook.test(label(el)||el.value||""));
    return only(candidates.filter(el=>!candidates.some(other=>other!==el&&el.contains(other))));
   }catch{return null}
  }
  const enabled=el=>el&&!el.disabled&&!el.matches(":disabled")&&!el.closest('[aria-disabled=true]');
  function recordReady(){
   if(!ready){ready=true;remember("ready")}
  }
  function observeClick(event){
   try{
    const button=shareControl();
    if(!enabled(button)||clicked||!event.composedPath().includes(button))return;
    recordReady();clicked=true;remember("click");
   }catch{/* A changing page can make the observation inconclusive. */}
  }
  try{window.addEventListener("click",observeClick,{capture:true,passive:true})}catch{return submit()}
  try{
   const initial=shareControl();
   if(initial&&!enabled(initial)&&!globalThis.abSuite?.shareControlForObserver){
    // A suite can present the final action before video processing finishes.
    // Wait only when the action is unambiguous; the adapter still owns its draft checks.
    try{
     await waitForFacebookAction(()=>{
      if(clicked)return true;
      if(!sameFacebookComposer(url))throw Error("Facebook 已離開本次分享頁，請先核對發布結果");
      return enabled(shareControl());
     },fbComposer,"Facebook 分享鍵未就緒或已離開畫面，請核對草稿與已發布清單");
    }catch(error){
     const current=shareControl();
     if(current&&!enabled(current))error.beforeSend=true;
     throw error;
    }
    if(clicked)return {published:false,receipt:null};
   }
   if(enabled(shareControl()))recordReady();
   return await submit(()=>clicked);
  }
  catch(error){
   if(clicked&&error?.beforeSend)throw Object.assign(Error(error.message),{rejectedByPlatform:error.rejectedByPlatform===true});
   throw error;
  }finally{
   window.removeEventListener("click",observeClick,true);
   await Promise.all(phaseWrites);
  }
 }
 async function submitFacebook(ep,wasClicked=()=>false){
  const start=new URL(location.href);
  let button;
  try{
   button=await waitForFacebookAction(()=>{
    if(wasClicked())return true;
    if(!sameFacebookComposer(start))throw Error("Facebook 已離開本次分享頁，請先核對發布結果");
    return only(buttons(publish.Facebook,fbComposer()));
   },fbComposer,"Facebook 分享鍵未就緒或無法唯一辨識，請核對草稿與已發布清單");
  }catch(error){
   if(sameFacebookComposer(start)&&buttons(publish.Facebook,fbComposer(),true).length)error.beforeSend=true;
   throw error;
  }
  if(wasClicked())return {published:false,receipt:null};
  const restored=nativeProof?.button===button&&nativeProof?.url===location.href&&nativeProof?.ep===ep.filename&&nativeProof.copy===socialCaption(ep);
  if(!button||(!restored&&!matchesSocialDraft("Facebook",ep)))throw Object.assign(Error("Facebook 未核對本集文案與分享按鈕，已保留草稿"),{beforeSend:true});
  nativeProof=null;
  return facebookResult(button,ep);
 }
 async function submitInstagram(ep){
  const composer=scope(),share=instagramAction(publish.Instagram,composer);
  if(!share||instagramBusy(composer)||!instagramVideo()||!matchesSocialDraft("Instagram",ep)||instagramSelection(ep)||
     globalThis.abInstagramDraft?.restoredCopy!==socialCaption(ep))
   throw Object.assign(Error("Instagram 分享前無法確認完整畫面與本集文案，已暫停"),{beforeSend:true});
  const notice='[role=alert],[role=status],[aria-live],[data-testid="toast"]';
  const message=el=>(el.innerText||"").split(/\r?\n/).some(line=>/^(?:我們已分享你的\s*Reel|Your reel has been shared)[。.!！]?$/iu.test(normal(line)));
  // A pre-existing confirmation can be remounted as a new DOM node after Share.
  const stale=list(notice+',[role=dialog]',document).some(message);
  share.click();
  const receipt=await wait(()=>{
   if(stale)return null;
   const dialogs=list('[role=dialog]',document);
   if(dialogs.length>1)return null;
   const dialog=dialogs[0];
   if(dialog){
    if(list(igField,dialog).length||buttons(publish.Instagram,dialog,true).length)return null;
    if(message(dialog) && (dialog===composer || only(buttons(/^(完成|Done)$/i,dialog))))return {dialog};
    if(dialog!==composer)return null;
   }
   const toast=list(notice,document).find(el=>message(el)&&!el.closest('article,form,[role=dialog],button'));
   return toast?{dialog:null,toast}:null;
  },"已按發布，平台結果待核對",90000);
  if(ep.instagramAttempt){
   // Only associate a permalink supplied inside this submission's fresh confirmation.
   const urls=new Set(list("a[href]",receipt.dialog||receipt.toast).map(link=>new URL(link.href)).filter(url=>{
    const match=url.pathname.match(/^\/(?:(?<owner>[\w.]+)\/)?(?:reel|p)\/[\w-]+\/?$/);
    return url.origin==="https://www.instagram.com"&&match&&(!match.groups.owner||match.groups.owner===ep.instagramAccount);
   }).map(url=>url.origin+url.pathname.replace(/\/?$/,"/")));
   const receiptKey=ep.instagramAccount+"/"+ep.episode;
   await chrome.storage.local.set({["ig-proof/"+receiptKey]:ep.instagramAttempt,
    ["ig-post/"+receiptKey]:{attempt:ep.instagramAttempt,permalink:urls.size===1?[...urls][0]:null}});
   if(receipt.dialog && only(list('[role=dialog]',document))===receipt.dialog && message(receipt.dialog)){
    only(buttons(/^(完成|Done)$/i,receipt.dialog))?.click();
   }
  }
  return true;
 }
 async function submit(site,ep,wasClicked){
  await verifyIdentity(site);
  if(site==="TikTok"){
   if(!only(list('button[role="combobox"],[role="combobox"]').filter(el=>/^(所有人|Everyone)$/i.test(normal(el.innerText)))))throw Object.assign(Error("TikTok 公開對象未確認，已停在發布前"),{beforeSend:true});
   const issue=tiktokCaptionIssue(ep);
   if(issue)throw Object.assign(Error(issue+"，已停在發布前"),{beforeSend:true});
  }
  if(site==="Facebook")return submitFacebook(ep,wasClicked);
  if(site==="Instagram")return submitInstagram(ep);
  const re={YouTube:/Video published|影片已發[布佈]/i,Facebook:/已成功.*分享你的貼文|successfully shared|(?:你的|您的)\s*(?:Reel|連續短片)\s*已(?:成功)?發[佈布]|Your reel (?:has been|was) published/i,X:/Your post was sent|你的貼文已發送/i,TikTok:/影片已發[布佈]|Your video has been posted/i}[site];
  const region='[role=alert],[role=status],[role=dialog],[aria-live],h1,h2,h3,ytcp-dialog,[data-testid="toast"]';
  const prior=new Map(list(region,document).map(el=>[el,normal(el.innerText)]));
  const priorBody=re.test(document.body.innerText);

  if(site==="X"){
   const action=xPost(),field=only(list(xNative+","+xEditable,xComposer()));
   const kept=xSelection?.name===ep.filename&&xSelection.size===ep.size&&list(xAttachment,xComposer()).includes(xSelection.attachment);
   if(!action||!field||normal(field.value??field.innerText)!==normal(socialCaption(ep))||(!kept&&!matchesSocialDraft(site,ep)))
    throw Object.assign(Error("X 發布前未核對到本集影片、文案與發文按鈕"),{beforeSend:true});
   action.click();
  }else if(site==="TikTok"){
   // Account-menu closing animations may briefly remain the last role=dialog.
   // The upload page owns Post; wait for its unique enabled document button.
   const action=await wait(()=>only(buttons(publish.TikTok,document)),"找不到唯一 TikTok 發布按鈕，已停在發布前",18000);
   if(tiktokCaptionIssue(ep))throw Object.assign(Error("TikTok 發布前文案已變更"),{beforeSend:true});
   const clickedAt=new Date().toISOString();
   action.click();
   await delay(1200);
   if(buttons(/^(立即發佈|Post now)$/i).length===1)await click(/^(立即發佈|Post now)$/i);
   return {clickedAt,episode:ep.episode};
  }else await click(publish[site],site==="Facebook"?fbComposer:site==="YouTube"?youtubeComposer:scope);
  if(site==="TikTok"&&buttons(/^(立即發佈|Post now)$/i).length===1)await click(/^(立即發佈|Post now)$/i);

  await wait(()=>{
   if(list(region,document).some(el=>{
    const text=normal(el.innerText);
    return re.test(text)&&prior.get(el)!==text&&!re.test(prior.get(el)||"");
   })||(!priorBody&&re.test(document.body.innerText)))return true;
   if(site==="YouTube" && list('#uploads-still-processing-dialog-title').length)
    throw Error("已送出，YouTube 正在處理影片；待 Studio 清單確認公開");
   return false;
  },"已按發布，平台結果待核對",90000);
  return true;
 }
 async function resumeSocial(site,ep){
  if(!canResumeSocialDraft(site,ep))throw Error("目前的草稿與本集不符");
  if(site==="TikTok")return finishTikTokDraft(ep);
  if(site==="Facebook"){
   if(!matchesSocialDraft(site,ep)){
    const back=only(buttons(/^(返回|上一步|Back|Previous)$/i,fbComposer()));
    if(!back)throw Error("舊草稿未提供可核對的編輯欄，已停在分享前");
    back.click();
    const field=await wait(()=>only(list(fbField,fbComposer())),"找不到本集舊草稿的說明欄");
    if(normal(field.value??field.innerText)!==normal(socialCaption({...ep,title:ep.originalTitle})))throw Error("舊草稿內文與本集不符，已停在分享前");
    return finishSocial(site,ep);
   }
   await facebookSettings();
   if(!matchesSocialDraft(site,ep))throw Error("Reel 預覽已變更，請核對發布身分與本集文案");
   return;
  }
  await finishSocial(site,ep);
 }
 function tiktokDiagnostic(ep){
  const field=tiktokField();
  return {expected:tiktokCaption(ep),actual:field?tiktokEditorText(field):null,
   counts:field?tiktokCounts(field):[], previews:[...document.querySelectorAll('.meta-data-top > .caption')].map(el=>el.textContent),
   issue:tiktokCaptionIssue(ep),hidden:document.hidden};
 }
 return {tiktokDiagnostic,facebookResult,traceFacebookShare,waitForFacebookAction,prepare,draft,submit,resume,sameDraft,matchesSocialDraft,canResumeSocialDraft,resumeSocial,stageFile,finishSocial,
  hasInstagramSelection:ep=>!!instagramSelection(ep)};
})();
