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
    await click('petSheet:skills')
    await page.locator('.skill').nth(2).selectOption('')
    await click('palSave')
    await click('preview')
    assert.deepEqual(lastPreview().changes['pal:1'].passives,['Fast','None','None','Warm'])
    await click('cancel')
    await click('pick:1')
    assert.equal(await byAction('palSave').count(),0)
    const facts=require('../palworkshop/catalog.json')
    const traitDb=require('../palworkshop/passives.json')
    Object.assign(reply.catalog,{
      pals:facts.pals,breeding:require('../palworkshop/breeding.json'),passives:traitDb,
      actives:require('../palworkshop/actives.json'),starters:require('../palworkshop/starters.json')
    })
    const sample={...state.pals[0],level:65,levelMax:80,stars:2,soulWork:2,soulHp:1,soulDefense:3,soulAttack:6,
      nick:'',nickEditable:true,id:'BOSS_BlackGriffon',sex:'M',actives:['SandTornado','MudShot'],
      learned:['SandTornado','MudShot','AirCanon'],activeEditable:true,
      passives:['PAL_ALLAttack_up3','Witch','Legend','Invader']}
    const parent=(key,id,sex,passives=[])=>({...sample,key:'pal:'+key,slot:key,id,sex,passives})
    reply.hotkeys={ready:true,installed:false,target:'isolated',keys:['F5','F6','F7','F8'],speed:'1.50'}
    state.cloneSlots=3
    state.createLevelMax=80
    state.pals=[sample,parent(2,'CatMage','M',['Legend']),parent(3,'FoxMage','F',['Invader']),{...parent(4,'SheepBall','M'),container:'base',box:1,jobsEditable:true,jobs:{手工:2},jobBase:{手工:2},jobMax:{手工:10}}]
    await reload()
    await click('pals')
    for(const id of sample.passives){
      const text=await page.locator('#traitTiles').innerText()
      assert(text.includes(traitDb[id].name)&&text.includes(traitDb[id].effect)&&!text.includes(id))
    }
    await click('petBook')
    assert.equal(await page.locator('#traitBook .trait').count(),132)
    await page.fill('#traitQuery','魔女')
    assert.match(await page.locator('#traitBook').innerText(),/冰属性攻击伤害/)
    await click('cancel')
    await page.fill('#q','鬼神')
    assert.equal(await page.locator('.pet-row').count(),1)
    await click('petFavorite')
    await reload();await click('pals');await click('tab:stars')
    assert.equal(await page.locator('.pet-row').count(),1)
    await click('tab:all');await click('petAll');await click('petTemplate');await click('confirm')
    await click('preview')
    assert.equal(Object.keys(lastPreview().changes).length,3)
    assert(!lastPreview().changes['pal:1'])
    assert.deepEqual(lastPreview().changes['pal:2'],{attack:100,defense:100})
    await click('cancel')
    await reload();await click('pals')
    await page.fill('#petNick','小桃')
    await click('pick:1')
    assert.match(await page.locator('#modal').innerText(),/未暂存/)
    await click('cancel')
    assert.equal(await page.inputValue('#petNick'),'小桃')
    await page.fill('[data-stat="level"]','70')
    await click('petMax')
    await click('petSheet:train')
    await page.fill('[data-stat="stars"]','4')
    await page.fill('[data-stat="soulHp"]','6')
    await click('petSheet:skills')
    await page.locator('.move').nth(1).selectOption('AcidRain')
    await page.locator('.move').nth(0).selectOption('AirCanon')
    await page.locator('.skill').nth(1).selectOption('')
    assert(!(await page.locator('#traitTiles').innerText()).includes('魔女'))
    await click('palSave')
    await click('preview')
    assert.deepEqual(lastPreview().changes['pal:1'],{
      attack:100,defense:100,nick:'小桃',level:70,stars:4,soulHp:6,
      actives:['AirCanon','AcidRain'],passives:['PAL_ALLAttack_up3','None','Legend','Invader']
    })
    const preview=await page.locator('#modal').innerText()
    assert(preview.includes('鬼神')&&preview.includes('魔女')&&!preview.includes('PAL_ALLAttack_up3'))
    await click('cancel')
    await click('mateFor:BOSS_BlackGriffon')
    assert.equal(await page.inputValue('#mateTarget'),'BlackGriffon')
    await click('mateGallery')
    await page.fill('#gallerySearch','棉悠悠')
    assert.equal(await page.locator('.species-grid button').count(),1)
    await click('mateFor:SheepBall')
    assert.equal(await page.inputValue('#mateTarget'),'SheepBall')
    await click('mateBaby')
    assert.equal(await page.inputValue('#mateTarget'),'FoxMage_Dark')
    await click('mateMode:own')
    assert.equal(await page.locator('.recipe').count(),1)
    await page.selectOption('#mateSkill','Witch')
    assert.equal(await page.locator('.recipe').count(),0)
    await click('mateDrop:Witch')
    await click('mateVisit:pal:2')
    assert.match(await page.locator('.pet-head').innerText(),/暗巫猫/)
    await click('breed');await click('mateSwap');await click('mateBaby')
    assert.equal(await page.inputValue('#mateTarget'),'CatMage_Fire')
    await click('mateMode:own')
    assert.equal(await page.locator('.recipe').count(),0)
    await page.fill('#mateQuery','棉悠悠')
    assert.equal(await page.inputValue('#mateTarget'),'SheepBall')
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth))
    await page.selectOption('#mateFather','FoxMage_Dark')
    await page.selectOption('#mateMother','SheepBall')
    await click('mateBaby')
    await click('mateMode:two')
    assert(await page.locator('.step').count()>0)
    await click('mateInherit:0')
    await page.selectOption('#inheritanceCake','2')
    await page.fill('#inheritanceBatches','5')
    const stats=page.locator('#inheritanceStats')
    assert.match(await stats.innerText(),/10 枚蛋/)
    await page.fill('#inheritanceBatches','-1')
    assert.match(await stats.innerText(),/请输入/)
    await click('cancel')
    await click('mateInherit:prediction')
    await page.selectOption('#inheritanceFacility','ancient')
    await page.check('#inheritanceGene')
    assert.match(await stats.innerText(),/突变/)
    await click('cancel')
    await click('mateClone')
    assert.equal(await page.locator('.dex-choice.chosen').count(),1)
    await click('tab:all')
    await click('tab:create')
    await page.fill('#petNick','未暂存新个体')
    await page.selectOption('#filter','missing')
    await click('confirm')
    assert.equal(await page.inputValue('#filter'),'missing')
    await page.fill('#q','空涡龙')
    assert.equal(await page.locator('.dex-choice').count(),1)
    await page.fill('#petNick','樱桃')
    await page.selectOption('#createSex','pair')
    await page.fill('[data-stat="level"]','55')
    await click('petMax')
    await click('petSheet:skills')
    assert.equal(await page.locator('.skill').first().locator('option').count(),133)
    assert.equal(await page.locator('.move').first().locator('option').count(),348)
    await click('petLookup:move0')
    await page.fill('#skillQuery','酸雨')
    await page.locator('[data-choice="AcidRain"]').click()
    await click('petLookup:skill0')
    await page.fill('#skillQuery','神速')
    await page.locator('[data-choice="MoveSpeed_up_3"]').click()
    await click('petCreate')
    await click('preview')
    const newborns=Object.entries(lastPreview().changes).filter(([k])=>k.startsWith('create:')).map(([,v])=>v)
    assert.deepEqual(newborns.map(p=>p.sex),['M','F'])
    assert.deepEqual(newborns[0],{id:'JetDragon',hp:100,attack:100,defense:100,level:55,nick:'樱桃',sex:'M',actives:['AcidRain'],passives:['MoveSpeed_up_3']})
    assert.match(await page.locator('#modal').innerText(),/酸雨/)
    await click('cancel')
    await click('tab:all')
    await click('tab:base')
    assert.match(await page.locator('#detail').innerText(),/共享据点/)
    await click('petSheet:train')
    await click('petJobMax')
    await click('palSave');await click('preview')
    assert.deepEqual(lastPreview().changes['pal:4'].jobs,{'手工':10})
    await click('cancel')
    await click('home')
    await click('hotPanel')
    assert.equal(await page.locator('.hotKey').count(),4)
    await page.locator('.hotKey').first().selectOption('F6')
    await click('hotInstall')
    assert.match(await page.locator('#hotkeys').innerText(),/不能重复/)
    await click('cancel')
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
    console.log('PASS: theme, Ctrl+S, preview, item eligibility, slots, read-only, skill search, templates, breeding, inheritance, creation, worker jobs, hotkeys, rescue')
  } finally { await browser.close() }
}
main().catch(error=>{console.error(error);process.exitCode=1})
