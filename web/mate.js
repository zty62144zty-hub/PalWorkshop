'use strict'
let visiblePairs=[], breeder, breedWorld, breedPals=[], pairCache, galleryPage=0, galleryQuery=''
const plan={target:'Anubis',father:'CatMage',mother:'FoxMage',mode:'all',page:0,traits:[]}
const speciesName=id=>db.pals[id]?.name||id
const breedScore=p=>ivNames.reduce((n,k)=>n+(p[k]||0),0)
const parentName=p=>petName(p)+' '+petSex(p)
function initBreeding(){
 if(!breeder)breeder=createBreeder(db.pals,db.breeding)
 if(breedWorld!==data){
  breedWorld=data
  breedPals=(data?.pals||[]).filter(p=>p.editable&&breeder.normalize(p.id)&&['M','F'].includes(p.sex))
  pairCache=null;plan.traits=[];plan.page=0;plan.mode='all'
 }
}
function breedChoices(value,term=''){
 const q=term.trim().toLowerCase()
 const found=breeder.species.filter(id=>{
  const o=db.pals[id]
  return [id,o.name,o.no,'#'+o.no,o.py,o.en].join(' ').toLowerCase().includes(q)
 })
 return found.map(id=>option(id,`#${db.pals[id].no}　${speciesName(id)}`,value)).join('')||option('','没有匹配的物种','')
}
function breedPicker(id,title,value,filter=false){
 return `<label class="gap">${title}${filter?`<input type="search" id="mateQuery" placeholder="输入中文名、拼音或编号" aria-label="搜索目标帕鲁">`:''}
 <select id="${id}" aria-label="${title}">${breedChoices(value)}</select></label>`
}
function babyResult(){
 const {father,mother}=plan, baby=breeder.child(father,mother)
 const note=breeder.ordered(father,mother)?'这组配方互换公母后，子代会改变。':'可交换公母'
 return `<div class="flex offspring">${baby?`${pic(baby,true)}<div class="grow"><small>预计子代</small><h3>${html(speciesName(baby))}</h3></div>${btn('mateBaby','查配方','tiny')}`:'该组合无法配种'}</div><small>${baby?note:'泰拉瑞亚联动帕鲁只能在联动组内配种。'}</small>${baby?btn('mateInherit:prediction','遗传与突变','tiny mint'):''}`
}
function gallery(){
 const grouped=new Map()
 for(const p of breedPals){
  const id=breeder.normalize(p.id)
  if(!grouped.has(id))grouped.set(id,{id,M:0,F:0})
  grouped.get(id)[p.sex]++
 }
 const owned=[...grouped.values()].filter(({id})=>{
  const o=db.pals[id]
  return [id,o.name,o.no,o.py,o.en].join(' ').toLowerCase().includes(galleryQuery.trim().toLowerCase())
 })
 const pages=Math.max(1,Math.ceil(owned.length/16))
 galleryPage=Math.min(galleryPage,pages-1)
 const list=owned.slice(galleryPage*16,galleryPage*16+16)
 $('#galleryBody').innerHTML=`<div class="flex pages"><b class="grow">共 ${owned.length} 种</b>${btn('mateBack','〈','',!galleryPage)}<span>${galleryPage+1} / ${pages}</span>${btn('mateMore','〉','',galleryPage+1>=pages)}</div>
 <div class="species-grid">${list.map(({id,M,F})=>btn('mateFor:'+id,`${pic(id,true)}<b>${html(speciesName(id))}</b><small>公 ${M} · 母 ${F}</small>`,id===plan.target?'selected':'')).join('')}</div>
 ${owned.length?'':empty('未找到匹配的种类。')}`
 icons()
}
function openGallery(){
 galleryPage=0;galleryQuery=''
 $('#modal').innerHTML=`<div class="bar">${I('heart',22)}<strong>已拥有种类</strong></div><div class="pad">
 <div class="flex"><input type="search" class="grow" id="gallerySearch" placeholder="筛选可配种的帕鲁，点击头像反查配方" aria-label="筛选已拥有种类">${btn('cancel','关闭','tiny')}</div>
 <div id="galleryBody"></div></div>`
 $('#modal').showModal();gallery()
}
function breedDesk(){
 initBreeding()
 const n=breedPals.length,m=breedPals.filter(p=>p.sex==='M').length
 const options=[...new Set([...allSkills,...breedPals.flatMap(p=>realSkills(p.passives))])].sort(skillOrder)
 const reverse=`<div class="gap">${breedPicker('mateTarget','想要的帕鲁',plan.target,true)}
 ${n?`<div class="divider gap"><label>目标被动 · 最多 4 条</label><select id="mateSkill" aria-label="添加目标被动">${option('','＋ 添加目标词条','')+options.map(s=>option(s,traitText(s),'')).join('')}</select><div id="mateTraits" class="flex"></div><small>按已保存的亲本词条筛选，遗传结果有随机性。暂存的改动写入后生效。</small></div>`:'<small>载入含可识别公母帕鲁的世界，可匹配自有亲本并规划两代路线。</small>'}</div>`
 const forward=`<div class="gap"><div class="flex parents-pick">${breedPicker('mateFather','公帕鲁 ♂',plan.father)}${btn('mateSwap','⇄','tiny')}${breedPicker('mateMother','母帕鲁 ♀',plan.mother)}</div><div id="mateBaby" class="gap">${babyResult()}</div></div>`
 return `<div class="flex pet-tools">${data?badge():'<b>离线图鉴</b>'}<small class="grow">可匹配 ${n} 只 · 公 ${m} / 母 ${n-m}　队伍、终端及据点</small><small>常规蛋 · ${breeder.species.length} 种亲本 · 可分析遗传与突变</small></div>
 <div class="pet-layout mate-layout"><div class="stack">${panel('search','反查配方',reverse,n?btn('mateGallery','已拥有种类','tiny'):'','cream')}${panel('love','亲本预测子代',forward,'','cream')}</div>
 <section class="panel cream"><div id="pairResults"></div></section></div>`
}
function targetCard(){
 const target=plan.target,o=db.pals[target]
 const canClone=!!data?.createLevelMax
 return `<div class="flex pet-head">${pic(target,true)}<div class="grow"><small>目标子代 · #${html(o.no)}</small><h2>${html(o.name)}</h2><small>${html(o.element)}属性 · 配种力 ${breeder.power(target)} · 雄性 ${breeder.male(target)}%</small></div>
 ${canClone?btn('mateClone','添加此种类','tiny mint'):''}${btn('mateReset','重置筛选','tiny')}</div>`
}
function pairIndex(){
 if(pairCache)return pairCache
 const index=new Map(), dads=breedPals.filter(p=>p.sex==='M'),moms=breedPals.filter(p=>p.sex==='F')
 for(const a of dads)for(const b of moms){
  const baby=breeder.child(a.id,b.id)
  if(!baby)continue
  if(!index.has(baby))index.set(baby,[])
  index.get(baby).push({a,b,score:breedScore(a)+breedScore(b)})
 }
 pairCache=index
 return index
}
function matchBitset(p){
 return plan.traits.reduce((mask,id,i)=>mask|(p.passives.includes(id)?1<<i:0),0)
}
function findRoutes(){
 const {target,mode}=plan
 const full=(1<<plan.traits.length)-1
 if(mode==='all'){
  const owned=new Set(breedPals.map(p=>breeder.normalize(p.id)))
  return breeder.parents(target).map(([a,b])=>({a,b,score:Number(owned.has(a))+Number(owned.has(b))})).sort((x,y)=>y.score-x.score)
 }
 const index=pairIndex()
 if(mode==='own')return (index.get(target)||[]).filter(({a,b})=>(matchBitset(a)|matchBitset(b))===full).sort((x,y)=>y.score-x.score)

 // Keep the best first pair per skill mask for each intermediate species.
 // Only routes that introduce a different intermediate are useful here.
 const routes=[], first=new Map()
 for(const c of breedPals){
  for(const [mid,pairs] of index){
   if(mid===target)continue
   if((c.sex==='M'?breeder.child(c.id,mid):breeder.child(mid,c.id))!==target)continue
   if(!first.has(mid)){
    const best=new Map()
    for(const candidate of pairs){
     const mask=matchBitset(candidate.a)|matchBitset(candidate.b)
     if(!best.has(mask)||best.get(mask).score<candidate.score)best.set(mask,candidate)
    }
    first.set(mid,best)
   }
   let winner=null
   for(const [mask,pair] of first.get(mid)){
    if((mask|matchBitset(c))!==full)continue
    if(!winner||pair.score>winner.score)winner=pair
   }
   if(winner)routes.push({...winner,mid,c,score:winner.score+breedScore(c)})
  }
 }
 return routes.sort((x,y)=>y.score-x.score)
}
function recipeParent(id,sex){
 return `<div class="recipe-parent flex">${pic(id,true)}<div class="grow"><b>${html(speciesName(id))} ${sex}</b><small>配种力 ${breeder.power(id)}</small></div>${btn('mateFor:'+id,'反查','tiny')}</div>`
}
function petParent(p){
 const skills=realSkills(p.passives).map(s=>`<span class="${plan.traits.includes(s)?'ink':''}">${html(trait(s).name)}</span>`).join(' · ')
 return `<button class="recipe-parent" data-act="mateVisit:${html(p.key)}">${pic(p.id,true)}<span class="grow wrap"><b>${html(parentName(p))}</b><small>${loc(p)} · Lv.${p.level}</small><small>${skills||'无被动词条'}</small></span></button>`
}
function pairRow({a,b,mid,c},i){
 if(plan.mode==='all'){
  const fixed=breeder.ordered(a,b)
  return `<div class="recipe"><div class="recipe-line">${recipeParent(a,fixed?'♂':'')}${I('love',24)}${recipeParent(b,fixed?'♀':'')}</div><div class="flex between"><small class="ink">${fixed?'限定公母方向，请按标记配对。':''}</small>${btn('mateInherit:'+i,'遗传与突变','tiny')}</div></div>`
 }
 const reuse=c===a||c===b
 const step=mid?`<div class="recipe-line step"><div class="flex">${pic(mid,true)}<div class="grow"><small>第一代需孵出${reuse?' · 另一只沿用上排亲本':''}</small><h3>${html(speciesName(mid))} ${c.sex==='M'?'♀':'♂'}</h3></div></div>${I('love',24)}${petParent(c)}</div>`:''
 return `<div class="recipe"><div class="recipe-line">${petParent(a)}${I('love',24)}${petParent(b)}</div>${step}
 <div class="pair-bottom flex"><small class="grow">${[a,b,c].some(p=>p?.container==='base')?'含在岗亲本，请先在据点安排配种。':'可查看个体值、词条来源与突变条件'}</small>${btn('mateInherit:'+i,'遗传与突变','tiny mint')}</div></div>`
}
function showPairs(){
 if(!$('#mateTarget').value)return
 const own=breedPals.length>0
 const listing=plan.mode==='all', two=plan.mode==='two'
 const matches=findRoutes(), per=two?3:6
 const total=Math.max(1,Math.ceil(matches.length/per))
 plan.page=Math.max(0,Math.min(total-1,plan.page))
 const start=plan.page*per
 visiblePairs=matches.slice(start,start+per)
 const tabs=[['all','全部配方'],['own','自有亲本'],['two','两代路线']].map(([k,label])=>btn('mateMode:'+k,label,plan.mode===k?'on':'',!own&&k!=='all')).join('')
 const tip=listing?'未标注性别的组合可互换公母。匹配自有个体和目标被动，请选「自有亲本」。':two?'上排为第一代亲本，下排为第二代。每种中间子代与末代亲本保留一组高个体值推荐，词条需逐代遗传。':'只列出一公一母的现有组合，按个体值总和排序。点击亲本可打开帕鲁详情。'
 const pagination=`<div class="flex pages"><span class="grow">共 <b class="ink">${matches.length}</b> 组</span>${btn('matePrev','〈','',!plan.page)}<b>${plan.page+1} / ${total}</b>${btn('mateNext','〉','',plan.page+1===total)}</div>`
 $('#pairResults').innerHTML=`${targetCard()}<div class="pad"><div class="pet-tabs flex">${tabs}</div><p>${tip}</p>${pagination}<div class="gap recipes">
 ${visiblePairs.map(pairRow).join('')||empty(plan.traits.length?'没有覆盖全部目标被动的组合。试试减少目标词条。':two?'没有可推荐的两代路线，请查看直接配方。':'当前可用亲本不能直接配出目标，请查看全部配方或两代路线。')}</div></div>`
 if($('#mateTraits'))$('#mateTraits').innerHTML=plan.traits.map(id=>btn('mateDrop:'+id,html(trait(id).name)+' ×','tiny')).join('')
 icons()
}
function updateMateTarget(id){
 const target=breeder.normalize(id)
 if(!target)throw Error('此物种暂无可核实的常规蛋配方')
 plan.target=target;plan.page=0;plan.mode='all';plan.traits=[]
 if(view!=='breed')goto('breed')
 else{render();window.scrollTo(0,0)}
}
function mateAction(op,k){
 initBreeding()
 switch(op){
 case 'mateInherit':{
  const prediction=k==='prediction'
  const {a,b,mid,c}=prediction?{a:plan.father,b:plan.mother}:visiblePairs[+k]
  const target=prediction?breeder.child(a,b):plan.target
  $('#modal').innerHTML=`<div class="bar">${I('love',23)}<strong>遗传与突变 · ${html(speciesName(target))}</strong>${btn('cancel','关闭','tiny')}</div><div class="pad gap" id="inheritance">${inheritancePanel(a,b,target,prediction?[]:plan.traits,mid,c)}</div>`
  $('#modal').showModal();$('#modal').scrollTop=0;icons();return
 }
 case 'mateGallery':return openGallery()
 case 'mateBack':galleryPage=Math.max(0,galleryPage-1);return gallery()
 case 'mateMore':galleryPage++;return gallery()
 case 'mateClone':
  view='pals';resetFilter();petPage='basic';tab='create';q=speciesName(plan.target);active='species:'+plan.target;render();window.scrollTo(0,0);return
 case 'mateFor':
  if($('#modal').open)$('#modal').close()
  return updateMateTarget(k)
 case 'mateBaby':return updateMateTarget(breeder.child(plan.father,plan.mother))
 case 'mateReset':return updateMateTarget(plan.target)
 case 'mateSwap':
  [plan.father,plan.mother]=[plan.mother,plan.father]
  $('#mateFather').value=plan.father;$('#mateMother').value=plan.mother
  $('#mateBaby').innerHTML=babyResult();icons();return
 case 'mateVisit':{
  const i=data.pals.findIndex(p=>p.key===k)
  if(i<0)throw Error('请重新读取世界')
  view='pals';tab='all';resetFilter();active=k;page=Math.floor(i/size);petPage='basic'
  render();window.scrollTo(0,0);return
 }
 case 'mateMode':plan.mode=k;plan.page=0;break
 case 'mateDrop':plan.traits=plan.traits.filter(s=>s!==k);plan.page=0;break
 case 'matePrev':plan.page--;break
 case 'mateNext':plan.page++;break
 }
 showPairs()
}
document.addEventListener('input',e=>{
 if(e.target.id==='gallerySearch'){galleryQuery=e.target.value;galleryPage=0;return gallery()}
 if(e.target.id!=='mateQuery')return
 const sel=$('#mateTarget')
 sel.innerHTML=breedChoices(plan.target,e.target.value)
 if(sel.value&&plan.target!==sel.value){plan.target=sel.value;plan.page=0;showPairs()}
 if(!sel.value)$('#pairResults').innerHTML=empty('没有匹配的物种，请调整搜索条件。')
 else if(!$('.recipes'))showPairs()
})
document.addEventListener('change',e=>{
 const {id,value}=e.target
 if(id==='mateTarget'&&value){plan.target=value;plan.page=0;showPairs()}
 if(id==='mateFather'||id==='mateMother'){
  plan[id==='mateFather'?'father':'mother']=value
  $('#mateBaby').innerHTML=babyResult();icons()
 }
 if(id==='mateSkill'&&value){
  e.target.value=''
  if(plan.traits.includes(value))return
  if(plan.traits.length===4)return popup('最多可选 4 个目标被动')
  plan.traits.push(value)
  if(plan.mode==='all')plan.mode='own'
  plan.page=0;showPairs()
 }
})
