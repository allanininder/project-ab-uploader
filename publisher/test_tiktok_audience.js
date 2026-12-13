const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('oneclick_assets/ab-oneclick-core.js', 'utf8');
const code = source.slice(source.indexOf('async function ensureTikTokReceiptPublic('), source.indexOf('async function reconcileReceipt('));
const receipt = 'https://www.tiktok.com/@project.alice.bella/video/123';
const ep = { caption: 'Body #tag' }, titles = ['Title'];

async function run({caption='Title Body #tag', link=receipt, audience='Only me', duplicate=false, extraVideo=false, extraButton=false, options=['Everyone'], existingMenu=false, pathname='/tiktokstudio/content'}={}) {
  let buttonClicks=0, optionClicks=0;
  const button={innerText:audience,click(){buttonClicks++}};
  const anchor={href:link,innerText:caption};
  const row={querySelectorAll(selector){
    if(selector.startsWith('a['))return extraVideo?[anchor,{}]:[anchor];
    return extraButton?[button,button]:[button];
  }};
  anchor.closest=()=>row;
  const menu=options.map(text=>({innerText:text,getClientRects:()=>[{}],click(){optionClicks++;button.innerText=text}}));
  const context={location:{origin:'https://www.tiktok.com',pathname},setTimeout:fn=>fn(),getComputedStyle:()=>({visibility:'visible'}),document:{querySelectorAll(selector){
    return selector.startsWith('a[')?(duplicate?[anchor,anchor]:[anchor]):(existingMenu || buttonClicks ? menu : []);
  }}};
  vm.createContext(context);vm.runInContext(code,context);
  const result=await context.ensureTikTokReceiptPublic(ep,titles,receipt);
  return {result,buttonClicks,optionClicks};
}
(async()=>{
  assert.deepStrictEqual(await run(),{result:true,buttonClicks:1,optionClicks:1});
  assert.deepStrictEqual(await run({audience:'Everyone'}),{result:true,buttonClicks:0,optionClicks:0});
  assert.deepStrictEqual(await run({existingMenu:true}),{result:false,buttonClicks:0,optionClicks:0});
  for(const input of [{caption:'Title Body #extra'}, {link:receipt+'4'}, {duplicate:true}, {extraVideo:true}, {extraButton:true}, {audience:'Friends'}, {pathname:'/other'}])
    assert.deepStrictEqual(await run(input),{result:false,buttonClicks:0,optionClicks:0});
  for(const options of [[],['Everyone','Everyone'],['Everyone else']])
    assert.deepStrictEqual(await run({options}),{result:false,buttonClicks:1,optionClicks:0});
  console.log('TikTok audience offline fixtures passed');
})().catch(e=>{console.error(e);process.exitCode=1});
