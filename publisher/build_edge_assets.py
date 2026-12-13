"""Reuse the installed Project.AB browser adapters without starting its old queue."""
import hashlib
import sys
from pathlib import Path


def verified(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected adapter version: {path.name}")
    return raw.decode("utf-8-sig")


def build(source, dest):
    dest.mkdir(exist_ok=True)
    core = verified(source / "panel.js", "e7b148f5c7101669e8e27075545fcff104805f11ea16da57e0840d358bdbf3aa")
    forms = verified(source / "forms.js", "ddca371a53148877318a498c9271651e83ed18701eaec9c69e56b03c47f47315")
    core = core[:core.index("async function publishWithRecovery(")]
    core = core.replace('"forms.js"', '"ab-oneclick-forms.js"')
    # A Reel can be created from either tab of the owner's profile.
    for receiver, owner in (("location","account"), ("u","instagramAccount"), ("new URL(tab.url)","instagramAccount")):
        for op in ("===", "!=="):
            expr = f'{receiver}.pathname.replace(/\\/$/,""){op}"/"+{owner}'
            permitted = f'["/"+{owner},"/"+{owner}+"/reels"].includes({receiver}.pathname.replace(/\\/$/,""))'
            core = core.replace(expr, ("" if op=="===" else "!") + permitted)
    core = core.replace('answer?.error||"平台操作中斷"',
        'answer?.error||(site+" 在 "+action+" 步驟失去分頁回覆"+(action==="submit"?"，請先核對平台貼文及處理中紀錄":"，請核對現有草稿"))')
    core = core.replace('try{outcome=await step("submit")}catch(err){',
        'try{outcome=await step("submit")}catch(err){\n   if(site==="Instagram"&&await confirmedInstagram(e))return;')
    start = forms.index(" function instagramCaptionSaved(ep){")
    end = forms.index(" const fbField=", start)
    forms = forms[:start] + (Path(__file__).parent / "instagram_caption.js").read_text("utf8") + "\n" + forms[end:]
    for receiver in ("profile","location"):
        forms = forms.replace(f'{receiver}.pathname.replace(/\\/$/,"")!=="/"+ep.instagramAccount',
            f'!["/"+ep.instagramAccount,"/"+ep.instagramAccount+"/reels"].includes({receiver}.pathname.replace(/\\/$/,""))')
    forms = forms.replace(" async function prepare(site,ep){",
        (Path(__file__).parent/"tiktok_caption.js").read_text("utf8")+"\n async function prepare(site,ep){")
    forms = forms.replace("""await fill('[data-e2e="caption_container"] [contenteditable=true]',caption,document,90000);""",
                          "await writeTikTokCaption(ep);")
    forms = forms.replace("await xDisclosure();", "/* Optional X disclosure is left at its platform default. */")
    start = forms.index(" async function verifyInstagramDraftCopy(ep){")
    end = forms.index(" async function finishSocial(site,ep){",start)
    forms = forms[:start] + forms[end:]
    # Going back remounts Instagram's composer with a zero count even when text is visible.
    forms = forms.replace("   await writeInstagramCaption(ep);\n   await verifyInstagramDraftCopy(ep);", "")
    forms = forms.replace('if(!instagramCaptionSaved(ep))throw Error("Instagram 尚未保存本集內文");',
                          'await writeInstagramCaption(ep);\n   if(video!==instagramVideo()||video.currentSrc!==src)throw Error("IG 影片預覽已變更，請核對草稿");')
    forms = forms.replace("if(normal(field.value??field.innerText)!==normal(caption))await fill(selector,caption,xComposer);",
        """if(normal(editorText(field))!==normal(caption)){
    if(field.isContentEditable){
     await pasteDraftText(field,caption,()=>field.isConnected&&!editorText(field).trim());
     await wait(()=>normal(editorText(field))===normal(caption),"X 未保留本集完整文案",5000);
    }else await fill(selector,caption,xComposer);
   }""")
    forms = forms.replace('return !!edit && label(edit).replace(/^(Edit |編輯\\s*)/i,"")===ep.filename;',
        '''const ready=list('[role="status"]',box).filter(el=>[ep.filename+": Ready",ep.filename+"：就緒",ep.filename+": 就緒"].includes(normal(el.innerText)));
   return !!edit && (label(edit).replace(/^(Edit |編輯\\s*)/i,"")===ep.filename || ready.length===1);''')
    forms = forms.replace('await ai();', 'if(ep.disclose)await ai();')
    forms = forms.replace('if(!/所有人|Everyone/.test(document.body.innerText))',
        """if(!only(list('button[role="combobox"],[role="combobox"]').filter(el=>/^(所有人|Everyone)$/i.test(normal(el.innerText)))))""")
    forms = forms.replace('const more=list("button,span").find', 'if(ep.disclose){const more=list("button,span").find')
    forms = forms.replace('await click(/^(開啟|Turn on)$/i)}}', """await click(/^(開啟|Turn on)$/i)}await wait(()=>document.querySelector('[data-e2e="aigc_container"] [aria-checked]')?.getAttribute("aria-checked")==="true","TikTok 未確認合成內容揭露");}}""")
    guard = (Path(__file__).parent / "identity.js").read_text("utf8")
    forms = forms.replace(" async function prepare(site,ep){", guard + "\n async function prepare(site,ep){\n  await verifyIdentity(site);")
    forms = forms.replace(" async function submit(site,ep,wasClicked){", """ async function submit(site,ep,wasClicked){
  await verifyIdentity(site);
  if(site==="TikTok"){
   const issue=tiktokCaptionIssue(ep);
   if(issue)throw Object.assign(Error(issue+"，已停在發布前"),{beforeSend:true});
  }""")
    for name, data in [("core", core), ("forms", forms)]:
        (dest / f"ab-oneclick-{name}.js").write_text(data, encoding="utf8")
    (dest/"ab-oneclick-runner.js").write_bytes((Path(__file__).parent/"edge_runner.js").read_bytes())
    (dest/"ab-oneclick.html").write_text(
        '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><title>Project.AB</title>'
        '<main><h1>Project.AB</h1><pre id="note" role="status">正在連接桌面工作台…</pre></main>'
        '<script src="ab-oneclick-core.js"></script><script src="ab-oneclick-runner.js"></script></html>',encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
