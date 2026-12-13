from pathlib import Path
import json
from playwright.sync_api import sync_playwright

source = (Path(__file__).parent / 'oneclick_assets' / 'ab-oneclick-forms.js').read_text(encoding='utf-8')
source = source.replace('async function submit(site,ep,wasClicked){\n  await verifyIdentity(site);', 'async function submit(site,ep,wasClicked){\n  /* Fixture isolates the final audience guard. */', 1)
source = source.replace(' return {tiktokDiagnostic,facebookResult,', ' globalThis.tiktokTest={tiktokEditorText,tiktokCaptionIssue,writeTikTokCaption};\n return {tiktokDiagnostic,facebookResult,', 1)
assert 'globalThis.tiktokTest=' in source
html = '''<!doctype html><span id="upload-status">Uploaded</span><div data-e2e="caption_container"><div id="editor" contenteditable="true"></div><span id="count">0 / 2200</span></div>
<script>
const editor=document.querySelector('#editor'), count=document.querySelector('#count');
let pasteMode='normal', insertCalls=0, deleteCalls=0, pastes=[], deletedTexts=[];
function render(text){ editor.innerHTML=''; for(const line of text.split('\\n')){const b=document.createElement('div'); b.dataset.block='true'; if(line){const span=document.createElement('span');span.textContent=line;b.append(span)}else b.append(document.createElement('br'));editor.append(b)} count.textContent=text.length+' / 2200'; }
editor.addEventListener('paste',e=>{e.preventDefault();const plain=e.clipboardData.getData('text/plain');pastes.push({plain,html:e.clipboardData.getData('text/html')});render(pasteMode==='wrong'?'wrong':plain);if(pasteMode==='badcounter')count.textContent=(plain.length+6)+' / 2200';});
document.execCommand=(command,ui,text)=>{if(command==='delete'){deleteCalls++;deletedTexts.push(editor.textContent);if(pasteMode!=='unclearable')render('');return true}if(command==='insertText'){insertCalls++;render(text);return true}return false};
render('');
</script>'''
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    page = browser.new_page()
    page.set_content(html)
    page.add_script_tag(content=source)
    ep={'title':'EP25 😀','caption':'one  two\n\n#tag'}
    page.evaluate('(ep)=>render((ep.title+"\\n\\n"+ep.caption).replace(/\\n{2,}/g,"\\n"))',ep)
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)==''
    # Observed live Studio structure: three spans for 215 / 4000.
    page.evaluate("count.innerHTML='<span>'+tiktokTest.tiktokEditorText(editor).length+'</span><span>/</span><span>4000</span>'")
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)==''
    page.evaluate("count.firstElementChild.textContent='999'")
    assert '字數計數器與' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)
    page.evaluate("count.innerHTML=''")
    assert '找不到' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)
    page.evaluate("count.innerHTML='<span>'+tiktokTest.tiktokEditorText(editor).length+'</span><span>/</span><span>4000</span>';count.style.display='none'")
    assert '找不到' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)
    page.evaluate("count.style.display='';render('\\n215/4000')")
    page.evaluate("count.textContent=''")
    assert '找不到' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',{'title':'','caption':'215/4000'})
    page.evaluate('(ep)=>render((ep.title+"\\n\\n"+ep.caption).replace(/\\n{2,}/g,"\\n"))',ep)
    page.evaluate("document.querySelector('#count').textContent=Array.from(tiktokTest.tiktokEditorText(editor)).length+' / 2200'")
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)==''
    page.evaluate("count.textContent='999 / 2200'")
    assert '字數' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)
    page.evaluate('(ep)=>render((ep.title+"\\n\\n"+ep.caption).replace(/\\n{2,}/g,"\\n"))',ep)
    page.evaluate("const first=editor.firstElementChild; const nested=document.createElement('div'); nested.dataset.block='true'; while(first.firstChild) nested.append(first.firstChild); first.append(nested)")
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)==''
    page.evaluate("editor.querySelector('span').textContent += ' extra'")
    assert '不符' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep)
    # Studio can place multiple line blocks inside a single data-block wrapper.
    ep26 = dict(episode=26, title="The blue pencil", caption="A question about feelings.\n#Feelings #Shorts")
    ep26['title'] = f"{ep26['episode']:03}｜{ep26['title']}"
    page.evaluate('''(ep) => {
        const text = (ep.title + "\\n\\n" + ep.caption).replace(/\\n{2,}/g, "\\n");
        const wrapper = document.createElement('div');
        wrapper.dataset.block = 'true';
        for (const line of text.split('\\n')) {
            const block = document.createElement('div');
            block.className = 'public-DraftStyleDefault-block';
            if (line) { const span = document.createElement('span'); span.textContent = line; block.append(span); }
            else block.append(document.createElement('br'));
            wrapper.append(block);
        }
        editor.replaceChildren(wrapper);
        count.textContent = text.length + '/4000';
    }''', ep26)
    assert page.evaluate("editor.querySelectorAll('[data-block=true]').length") == 1
    assert page.evaluate("editor.querySelectorAll('.public-DraftStyleDefault-block').length") == 3
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep26) == ''
    page.evaluate("editor.querySelector('.public-DraftStyleDefault-block span').textContent += ' extra'; count.textContent='203/4000'")
    assert '不符' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep26)
    page.evaluate("editor.querySelector('.public-DraftStyleDefault-block span').textContent = editor.querySelector('.public-DraftStyleDefault-block span').textContent.slice(0, -6); editor.querySelector('.public-DraftStyleDefault-block:last-child span').textContent += ' #Shorts'; count.textContent='205/4000'")
    assert '不符' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep26)
    # A blank first Draft block is accepted only with the complete unique preview
    # and the independently matching counter; neither alone is sufficient.
    preview_ep = {'title':'Title 😀', 'caption':'Body\n#tag'}
    page.evaluate('''ep=>{
        const expected=ep.title+'\\n'+ep.caption;
        render('\\n'+ep.caption);
        count.textContent=expected.length+' / 2200';
        const box=document.createElement('div');box.className='meta-data-top';
        const preview=document.createElement('div');preview.className='caption';
        preview.textContent=expected;box.append(preview);document.body.append(box);
    }''', preview_ep)
    issue = lambda: page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',preview_ep)
    assert issue() == ''
    # The responsive preview may be hidden and insert whitespace around blocks.
    page.evaluate("document.querySelector('.meta-data-top').style.display='none';document.querySelector('.caption').textContent='  Title 😀  \\n  Body   \\n #tag  '")
    assert issue() == ''
    page.evaluate("(ep)=>{render('\\nBody   \\n\\n#tag');count.textContent=(ep.title+'\\n'+ep.caption).length+' / 2200'}",preview_ep)
    assert issue() == ''
    page.evaluate("document.querySelector('.caption').textContent='Wrong title Body #tag'")
    assert '不符' in issue()
    page.evaluate("document.querySelector('.caption').textContent='Title 😀 Wrong body #tag'")
    assert '不符' in issue()
    page.evaluate("document.querySelector('.caption').textContent='Title 😀 Body #tag #extra'")
    assert '不符' in issue()
    page.evaluate("(ep)=>{render('\\n'+ep.caption);count.textContent=(ep.title+'\\n'+ep.caption).length+' / 2200';document.querySelector('.caption').textContent=ep.title+'\\n'+ep.caption}",preview_ep)
    page.evaluate("document.querySelector('.meta-data-top > .caption').textContent += ' wrong'")
    assert '不符' in issue()
    page.evaluate("document.querySelector('.meta-data-top > .caption').remove()")
    assert '不符' in issue()
    page.evaluate("(ep)=>{const b=document.querySelector('.meta-data-top');const c=document.createElement('div');c.className='caption';c.textContent=ep.title+'\\n'+ep.caption;b.append(c,c.cloneNode(true))}",preview_ep)
    assert '不符' in issue()
    page.evaluate("document.querySelector('.meta-data-top > .caption:last-child').remove()")
    page.evaluate("(ep)=>{render('\\nWrong body\\n#tag');count.textContent=(ep.title+'\\n'+ep.caption).length+' / 2200'}",preview_ep)
    assert '不符' in issue()
    page.evaluate("(ep)=>{render('\\n'+ep.caption+' #extra');count.textContent=(ep.title+'\\n'+ep.caption).length+' / 2200'}",preview_ep)
    assert '不符' in issue()
    page.evaluate("(ep)=>{render('\\n'+ep.caption);count.textContent=((ep.title+'\\n'+ep.caption).length+1)+' / 2200'}",preview_ep)
    assert '字數計數器與' in issue()
    page.evaluate("document.querySelector('.meta-data-top').remove()")
    ep67 = dict(episode=67, title="How does rain form?", caption="Clouds and rain.\n#Science #Shorts", filename="067-rain.mp4")
    ep67['title'] = '067｜' + ep67['title']
    page.evaluate(r"""ep=>{
        const full=(ep.title+'\n'+ep.caption).replace(/\n{2,}/g,'\n');
        render(full.slice(full.indexOf('\n')));
        count.textContent=full.length+' / 4000';
        pastes=[];
        document.body.insertAdjacentHTML('beforeend','<div class="meta-data-top"><div class="caption"></div></div>');
        document.querySelector('.meta-data-top .caption').textContent=ep.filename.replace(/\.mp4$/,'');
    }""",ep67)
    assert '不符' in page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep67)
    page.evaluate('(ep)=>tiktokTest.writeTikTokCaption(ep)',ep67)
    assert page.evaluate('pastes.length===1 && pastes[0].html===""')
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep67)==''
    page.evaluate("document.querySelector('.meta-data-top').remove()")
    # A hidden document must not start writing before it becomes visible.
    hidden_result = page.evaluate('''async ep=>{
        let hidden=true;Object.defineProperty(document,'hidden',{configurable:true,get:()=>hidden});
        render('');pasteMode='normal';pastes=[];deleteCalls=0;
        const work=tiktokTest.writeTikTokCaption(ep);
        await new Promise(r=>setTimeout(r,1000));
        const before={pastes:pastes.length,deletes:deleteCalls,text:editor.textContent};
        hidden=false;await work;delete document.hidden;
        return before;
    }''',ep)
    assert hidden_result == {'pastes':0,'deletes':0,'text':''}
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep) == ''
    # Upload completes first, then Studio asynchronously initializes the filename.
    # Assert no early paste, and that the initialized filename is actually cleared.
    page.evaluate('''async ep=>{
        render(''); pasteMode='normal'; pastes=[]; deleteCalls=0; deletedTexts=[];
        document.querySelector('#upload-status').textContent='Uploading';
        setTimeout(()=>document.querySelector('#upload-status').textContent='Uploaded',400);
        setTimeout(()=>render('EP30.mp4'),1400);
        await tiktokTest.writeTikTokCaption(ep);
    }''',ep)
    assert page.evaluate('deletedTexts') == ['EP30.mp4']
    assert page.evaluate('deleteCalls') == 1
    assert page.evaluate('pastes.length') == 1
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',ep) == ''
    page.evaluate('pastes=[]')
    page.evaluate("render('');pasteMode='normal'")
    payload_ep={'title':'A & <B> 😀','caption':'one > two\n\n#tag & end'}
    page.evaluate('(ep)=>tiktokTest.writeTikTokCaption(ep)',payload_ep)
    assert page.evaluate('(ep)=>tiktokTest.tiktokCaptionIssue(ep)',payload_ep)==''
    assert page.evaluate('pastes') == [{'plain':'A & <B> 😀\none > two\n#tag & end', 'html':'<p>A &amp; &lt;B&gt; 😀</p><p>one &gt; two</p><p>#tag &amp; end</p>'}]
    page.evaluate("render('old');pasteMode='wrong';pastes=[];deleteCalls=0")
    result=page.evaluate("async ep=>{try{await tiktokTest.writeTikTokCaption(ep);return 'accepted'}catch(e){return e.message}}",ep)
    assert '不符' in result and '已停在發布前' in result, result
    assert page.evaluate('pastes.length') == 1
    assert page.evaluate('deleteCalls') == 1
    assert page.evaluate('insertCalls') == 0
    page.evaluate("render('');pasteMode='badcounter';pastes=[];deleteCalls=0")
    result=page.evaluate("async ep=>{try{await tiktokTest.writeTikTokCaption(ep);return 'accepted'}catch(e){return e.message}}",ep)
    assert '字數計數器與' in result and '已停在發布前' in result, result
    assert page.evaluate('pastes.length') == 1
    assert page.evaluate('deleteCalls') == 0
    assert page.evaluate('insertCalls') == 0
    page.evaluate("render('old');pasteMode='unclearable'")
    try:
        page.evaluate('(ep)=>tiktokTest.writeTikTokCaption(ep)',ep)
        raise AssertionError('unclearable editor accepted')
    except Exception as e:
        assert '清除' in str(e), str(e)
    assert page.evaluate('insertCalls') == 0
    # Final submit checks audience and caption before a single Post click.
    page.evaluate("()=>{document.body.insertAdjacentHTML('beforeend','<button role=combobox>Only me</button><button id=post>Post</button>');window.postClicks=0;document.querySelector('#post').onclick=()=>window.postClicks++}")
    result=page.evaluate("async ep=>{try{await abForm.submit('TikTok',ep);return 'accepted'}catch(e){return e.message}}", ep)
    assert '公開對象未確認' in result, result
    assert page.evaluate('window.postClicks') == 0, page.evaluate('window.postClicks')
    page.evaluate("document.querySelector('[role=combobox]').innerText='Everyone'")
    result=page.evaluate("async ep=>{try{await abForm.submit('TikTok',ep);return 'accepted'}catch(e){return e.message}}", ep)
    assert '不符' in result, result
    assert page.evaluate('window.postClicks') == 0, page.evaluate('window.postClicks')
    page.evaluate('(ep)=>render((ep.title+"\\n\\n"+ep.caption).replace(/\\n{2,}/g,"\\n"))',ep)
    # A lingering account dialog must not hide the upload page's Post button.
    page.evaluate("document.body.insertAdjacentHTML('beforeend','<div role=dialog>Account menu closing</div>')")
    assert page.evaluate("document.querySelector('[role=dialog]').getClientRects().length > 0 && !document.querySelector('[role=dialog]').contains(document.querySelector('#post'))")
    submit_ep={**ep,'episode':33}
    result=page.evaluate("ep=>abForm.submit('TikTok',ep)",submit_ep)
    assert result['episode'] == 33 and result['clickedAt'].endswith('Z'), result
    assert page.evaluate('window.postClicks') == 1, page.evaluate('window.postClicks')
    browser.close()
print('TikTok offline browser fixture passed')


