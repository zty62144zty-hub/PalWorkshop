// Optional UI regression suite. No access to Steam, live saves or game files.
// Run with Node.js, Playwright and Microsoft Edge from the repository root.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { pathToFileURL } = require('node:url')
const path = require('node:path')

async function main() {
  const browser = await chromium.launch({channel:'msedge',headless:true})
  try {
    const page = await browser.newPage({viewport:{width:1120,height:690}})
    page.setDefaultTimeout(4000)
    const errors = []
    page.on('pageerror', err => errors.push(err.message))
    const entry = pathToFileURL(path.join(__dirname,'../web/index.html')).href
    const seen = []
    let damaged = false
    const state = {
      signature:'v1', format:'PlM1', warnings:[], backups:[],
      fields:['ExpRate','PalCaptureRate'].map(key=>({key,label:key,integer:false,min:0.1,max:10,value:1})),
      items:[{key:'item:1',container:'key',slot:1,id:'A',count:1,editable:false}],
      empty:[{key:'empty:2',container:'key',slot:2}],
      pals:[
        {key:'pal:1',id:'Test',editable:true,container:'storage',slot:1,level:1,
         hp:102,attack:60,defense:80,passives:['Fast','None','Strong','Warm']},
        {key:'pal:2',id:'Unknown',editable:false,container:'storage',slot:2,level:1,passives:[]}
      ]
    }
    const gear=Object.fromEntries(['A','B'].map(id=>[id,{name:id,group:'特殊道具',stack:1}]))
    const reply = {
      list:{version:'test',worlds:[{key:'test',host:true,name:'Local',suffix:'000001'}]},
      catalog:{items:gear,pals:{Test:{name:'Test'}},add:{key:['A','B'],bag:[]}},
      icons:{},read:state,preview:{files:[],digest:'v2',seed:'sample'},commit:{},
      rescue:{canRestore:true,signature:'bad',backups:[{id:'snapshot',date:'2026',reason:'test',size:4}]},
      export:{folder:'Rescue'},restore:{}
    }
    await page.exposeFunction('answer',request=>{
      seen.push(request)
      if(damaged && request.op==='read')return {rid:request.rid,error:'Cannot read'}
      return {rid:request.rid,value:reply[request.op]}
    })
    await page.addInitScript(()=>{
      let receive
      window.chrome.webview={
        addEventListener:(_,fn)=>{receive=fn},
        postMessage:async req=>receive({data:await window.answer(req)})
      }
    })
    const byAction=name=>page.locator(`[data-act="${name}"]`).first()
    const idle=()=>page.locator('#busy').waitFor({state:'hidden'})
    const click=async name=>{await byAction(name).click();await idle()}
    const lastPreview=()=>seen.filter(r=>r.op==='preview').at(-1)
    const reload=async()=>{await page.reload();await page.waitForSelector('html[data-ready="yes"]')}
    await page.goto(entry)
    await page.waitForSelector('html[data-ready="yes"]')
    await click('theme')
    await reload()
    assert.equal(await page.locator('html.classic').count(),1)
    await click('theme')
    await click('rates')
    await page.fill('[data-field="ExpRate"]','1.7')
    await page.keyboard.press('Control+s')
    await page.waitForSelector('dialog[open]')
    assert.deepEqual(lastPreview().fields,{ExpRate:1.7})
    await click('cancel')
    await page.fill('[data-field="PalCaptureRate"]','1.4')
    await page.locator('.detail [data-act="preview"]').click()
    await page.waitForSelector('dialog[open]')
    assert.deepEqual(lastPreview().fields,{ExpRate:1.7,PalCaptureRate:1.4})
    await click('confirm')
    assert.deepEqual(seen.find(r=>r.op==='commit').fields,lastPreview().fields)
    await click('items')
    await click('tab:special')
    await page.selectOption('#filter','edit')
    assert.equal(await page.locator('.cell').count(),1)
    assert.equal(await page.locator('.cell .title').textContent(),'B')
    await click('amount')
    assert.equal(await page.locator('.cell').count(),0)
    await reload()
    await click('pals')
    await click('palSave')
    assert(await byAction('preview').isDisabled())
    await page.fill('[data-iv="attack"]','95')
    await click('palSave')
    await click('preview')
    assert.deepEqual(lastPreview().changes,{'pal:1':{attack:95}})
    await click('cancel')
    await page.locator('.skill').nth(2).selectOption('')
    await click('palSave')
    await click('preview')
    assert.deepEqual(lastPreview().changes['pal:1'].passives,['Fast','None','None','Warm'])
    await click('cancel')
    await click('pick:1')
    assert.equal(await byAction('palSave').count(),0)
    damaged=true
    await reload()
    assert(await byAction('restore:snapshot').isEnabled())
    await click('export:snapshot')
    assert.match(await page.locator('#modal').innerText(),/Rescue/)
    await click('cancel')
    await click('restore:snapshot')
    damaged=false
    await click('confirm')
    assert.equal(seen.find(r=>r.op==='restore').signature,'bad')
    assert.deepEqual(errors,[])
    console.log('PASS: theme, Ctrl+S, preview, item eligibility, passive slots, read-only roles, rescue')
  } finally { await browser.close() }
}
main().catch(error=>{console.error(error);process.exitCode=1})
