'use strict'
const petFields={hp:'生命个体值',attack:'攻击个体值',defense:'防御个体值',nick:'昵称',level:'等级',passives:'被动词条',actives:'主动技能',jobs:'工作适应性',stars:'浓缩星级',soulHp:'生命强化',soulAttack:'攻击强化',soulDefense:'防御强化',soulWork:'工作速度强化'}
const ivNames=['hp','attack','defense'], boostNames=['stars','soulHp','soulAttack','soulDefense','soulWork']
const petTicks=new Set(), petStars=new Set(), skillNames=new Map(), activeNames=new Map()
let petGroup=null, petPage='basic', petList=[], skillKeys=[], allSkills=[], allMoves=[], ownedTraits=new Set()
const realSkills=values=>(values||[]).filter(v=>v&&v!=='None')
function initPetData(){
 for(const [id,skill] of Object.entries(db.passives||{}))skillNames.set(id.toLowerCase(),skill)
 for(const [id,name] of Object.entries(db.actives||{}))activeNames.set(id.toLowerCase(),name)
 allMoves=Object.keys(db.actives||{}).sort((a,b)=>moveName(a).localeCompare(moveName(b),'zh-CN'))
 allSkills=Object.keys(db.passives||{}).sort(skillOrder)
}
const trait=id=>skillNames.get(id.toLowerCase())||{name:'未收录词条',effect:`暂无已核实的说明（${id}）`}
const moveName=id=>activeNames.get(id.toLowerCase())||`未收录技能（${id}）`
const traitText=id=>trait(id).name+' · '+trait(id).effect
const skillOrder=(a,b)=>trait(a).name.localeCompare(trait(b).name,'zh-CN')
const petSex=p=>p.sex==='M'?'♂':p.sex==='F'?'♀':''
const petName=p=>[info(p.id,true).name||p.id,p.nick].filter(Boolean).join(' · ')
const editedPet=p=>({...p,...changes[p.key]})
function describePetChanges(p,patch){
 if(patch.clone)return '复制 1 只到终端空位'
 function fmt(k,v){
  if(k==='jobs')return Object.entries(v).filter(([name])=>p.jobs[name]!==patch.jobs[name]).map(([name,n])=>name+' '+n).join(' / ')
  if(k==='passives')return v.map(s=>s==='None'?'空':trait(s).name).join(' / ')||'无'
  if(k==='actives')return v.map(moveName).join(' / ')||'无'
  return v===''?'未设置':v
 }
 return Object.entries(patch).map(([k,v])=>`${petFields[k]} ${fmt(k,p[k])} → ${fmt(k,v)}`).join(' · ')
}
function petStorageKey(){return 'favorite:'+world.key}
function syncPetGroup(){
 if(data===petGroup)return
 petGroup=data;petTicks.clear();petStars.clear();petPage='basic'
 try{
  const favorites=new Set(JSON.parse(localStorage.getItem(petStorageKey())||'[]'))
  for(const p of data.pals)if(favorites.has(p.key))petStars.add(p.key)
 }catch{}
 const owned=data.pals.filter(p=>p.editable).flatMap(p=>realSkills(p.passives))
 ownedTraits=new Set(owned.map(id=>id.toLowerCase()))
 skillKeys=[...new Set([...allSkills,...owned])].sort(skillOrder)
}
function palDesk(){
 syncPetGroup()
 if(tab==='create')return creationDesk()
 const clone=tab==='clone'
 const filters=[['all','全部'],['party','队伍'],['storage','终端'],['base','据点'],['stars','★ 收藏']]
 const elements=[...new Set(data.pals.map(p=>info(p.id,true).element).filter(Boolean))]
 const tools=`<div class="pet-tools flex">${badge()}<small class="grow">队伍、终端及据点 · ${data.pals.length} 只</small>${btn('petBook',I('layers',19)+'词条图鉴')}${clone?btn('tab:all','← 返回编辑','mint'):btn('petTemplate',I('wand',21)+'培养模板')+btn('tab:clone','复制已有')+btn('tab:create','＋ 添加帕鲁','mint')}</div>`
 return `${tools}<div class="pet-layout"><section class="panel cream roster">
 <div class="pad gap"><input type="search" id="q" placeholder="名称、拼音、编号、工种或词条" aria-label="搜索帕鲁" value="${html(q)}">
 <div class="flex filters">${clone?'<b class="grow">选择复制来源</b>':filters.map(([k,t])=>btn('tab:'+k,t,k===tab?'on':'')).join('')}
 <select id="group" aria-label="筛选属性">${option('','全属性',group)+elements.map(k=>option(k,k,group)).join('')}</select></div>
 ${clone?'':`<div class="flex"><small class="grow" id="petCount"></small>${btn('petAll','全选筛选结果','link')}${btn('petClear','清空','link')}</div>`}</div>
 <div id="results"></div></section><div id="detail" class="stack"></div></div>`
}
function petMatches(p){
 if(tab==='clone'?!p.cloneable:tab==='stars'?!petStars.has(p.key):tab!=='all'&&tab!==p.container)return false
 const o=info(p.id,true)
 if(group&&o.element!==group)return false
 if(!q.trim())return true
 const e=editedPet(p)
 const blob=[p.id,o.name,o.en,o.py,p.nick,e.nick,o.no,'#'+o.no,o.element,loc(p),
  ...Object.keys(o.jobs||{}),...realSkills(e.passives).flatMap(id=>[id,traitText(id)]),
  ...(e.actives||[]).map(moveName)].join(' ').toLowerCase()
 return q.trim().toLowerCase().split(/\s+/).every(s=>blob.includes(s))
}
function updateTicks(){
 if(!$('#petCount'))return
 $('#petCount').textContent=`已选 ${petTicks.size} 只`
 for(const input of document.querySelectorAll('[data-tick]'))input.checked=petTicks.has(input.dataset.tick)
}
const selectionAllowed=p=>p.editable&&!changes[p.key]?.clone
function palCards(){
 if(tab==='create')return creationCards()
 petList=data.pals.filter(petMatches)
 const max=Math.max(1,Math.ceil(petList.length/size))
 page=Math.min(max-1,Math.max(0,page))
 drawn=petList.slice(page*size,page*size+size)
 const chosen=drawn.find(r=>r.key===active)||drawn[0]
 active=chosen?.key||''
 const before=$('.pet-rows')?.scrollTop||0
 const rows=drawn.map((r,i)=>{
  const p=editedPet(r), checked=petStars.has(p.key),jobs=Object.keys(info(p.id,true).jobs||{})
  return `<div class="flex pet-row ${p.key===active?'chosen':''}">
  ${tab==='clone'?'':`<input type="checkbox" data-tick="${html(p.key)}" aria-label="勾选${html(petName(p))}" ${selectionAllowed(p)?'':'disabled'}>`}
  <button data-act="pick:${i}" class="grow">${pic(p.id,true)}<span class="grow"><b>${html(petName(p))} ${petSex(p)}${checked?' ★':''}</b>
  <small>Lv.${p.level??'–'} · ${loc(p)}${jobs.length?' · '+html(jobs.slice(0,2).join(' / ')):''}</small></span>
  ${changes[p.key]?'<em>已改</em>':!p.editable?'<small>只读</small>':''}</button></div>`
 }).join('')
 $('#results').innerHTML=`<div class="pet-rows">${rows||empty(tab==='clone'?'当前没有可安全复制的终端帕鲁。':'没有匹配的帕鲁。')}</div><div class="flex pages">
 <small class="grow">共 ${petList.length} 只</small>${btn('prev','〈','',!page)}<b>${page+1} / ${max}</b>${btn('next','〉','',page+1===max)}</div>`
 $('.pet-rows').scrollTop=before
 const selected=$('.pet-row.chosen')
 if(selected){
  const box=$('.pet-rows'),d=selected.getBoundingClientRect(),b=box.getBoundingClientRect()
  if(d.top<b.top||d.bottom>b.bottom)box.scrollTop+=(d.top-b.top)
 }
 updateTicks()
 $('#detail').innerHTML=chosen?petDetails(chosen):`<section class="panel cream">${empty('从左侧选择帕鲁，查看技能和培养数据。')}</section>`
 icons()
}
function traitTiles(values){
 const ids=realSkills(values)
 return ids.length?ids.map(id=>`<div class="trait"><b>${html(trait(id).name)}</b><span>${html(trait(id).effect)}</span></div>`).join(''):'<small>没有被动词条</small>'
}
function petSlider(p,k,max,min=0){
 const v=p[k],name=petFields[k],enabled=v!=null&&max!=null
 if(!enabled)return `<div class="pet-stat"><b>${name}</b><small>${v==null?'存档未记录':html(v)+' · 只读'}</small></div>`
 return `<div class="pet-stat"><b>${name}</b><input type="range" min="${min}" max="${max}" value="${v}" aria-label="${name}滑块" data-slider="${k}">
 <input ${ivNames.includes(k)?'data-iv':'data-stat'}="${k}" aria-label="${name}" type="number" min="${min}" max="${max}" required value="${v}"></div>`
}
function petSkills(p){
 const activeIds=[...new Map([...allMoves,...(p.learned||[]),...(p.actives||[])].map(id=>[id.toLowerCase(),id])).values()]
 function slot(isMove,i){
  const cls=isMove?'move':'skill',label=(isMove?'主动技能 ':'被动词条 ')+(i+1)
  const value=(isMove?p.actives:p.passives)[i]||''
  const options=(isMove?activeIds:tab==='create'?allSkills:skillKeys).map(id=>option(id,isMove?moveName(id):traitText(id),value)).join('')
  return `<div class="skill-slot"><div class="flex between"><small>${label}</small>${btn('petLookup:'+cls+i,I('search',15)+'查找','link')}</div><select class="${cls} full" aria-label="${label}">${option('',isMove?'空技能':'空词条',value)}${options}</select></div>`
 }
 const slots=[0,1,2,3].map(i=>slot(false,i)).join('')
 const moves=p.activeEditable?[0,1,2].map(i=>slot(true,i)).join(''):html((p.actives||[]).map(moveName).join(' / ')||'无法读取主动技能')
 return `<div class="flex between"><b>被动词条 · ${skillKeys.length} 种</b><small>不限已拥有 · 最多 4 条</small></div><div class="trait-selects">${slots}</div>
 <div class="flex between"><b>主动技能 · ${activeIds.length} 种</b><small>${p.activeEditable?'最多装备 3 个':''}</small></div><div class="active-selects">${moves}</div>
 <small>${p.activeEditable?'换下的主动技能会保留在学习记录里。':''}专属招式可能需要对应物种动作，特殊词条也可能有触发条件。请先在测试世界验证。</small>`
}
function lookupSkill(code){
 const idx=+code.at(-1),cls=code.slice(0,-1)
 const boxes=[...document.querySelectorAll('#detail .'+cls)],dest=boxes[idx]
 const list=[...dest.options].filter(o=>o.value)
 const other=new Set(boxes.filter(n=>n!==dest).map(n=>n.value.toLowerCase()))
 const isActive=cls==='move'
 $('#modal').innerHTML=`<div class="bar">${I('search',21)}<strong>${isActive?'主动技能':'被动词条'} · 第 ${idx+1} 格</strong></div>
 <div class="pad gap"><div class="flex"><input type="search" id="skillQuery" class="grow" placeholder="输入中文名、效果或原始 ID" aria-label="查找技能">${btn('cancel','关闭','tiny')}</div><div id="skillMatches"></div></div>`
 const search=$('#skillQuery'), results=$('#skillMatches')
 function update(){
  const term=search.value.trim().toLowerCase()
  const hits=list.filter(o=>(o.textContent+' '+o.value).toLowerCase().includes(term))
  results.innerHTML=hits.map(o=>{
   const used=other.has(o.value.toLowerCase())
   const text=isActive?moveName(o.value):trait(o.value).name
   return `<button type="button" data-choice="${html(o.value)}" ${used?'disabled':''}><span class="grow"><b>${html(text)}</b><small>${html(isActive?o.value:trait(o.value).effect)}</small></span>${used?'已占用':dest.value===o.value?'当前':'选择'}</button>`
  }).join('')||empty('未找到匹配的技能。')
  results.scrollTop=0
 }
 search.addEventListener('input',update)
 results.addEventListener('click',event=>{
  const button=event.target.closest('button[data-choice]')
  if(!button||button.disabled)return
  dest.value=button.dataset.choice
  $('#modal').close()
  dest.dispatchEvent(new Event('input',{bubbles:true}))
  dest.focus()
 })
 update();$('#modal').showModal()
}
function workForms(p){
 const values=Object.entries(p.jobs||info(p.id,true).jobs||{})
 if(!values.length)return '<small>此帕鲁没有可用的工作适应性。</small>'
 if(!p.jobsEditable)return `<small>${p.jobsLegacy?'旧版技术书加成':'工作适应性'}　${html(values.map(([j,n])=>j+(p.jobsLegacy?' +':' Lv.')+n).join('　'))} · 只读</small>`
 return `<div class="flex between"><b>工作适应性${p.jobsLegacy?' · 技术书加成':''}</b>${btn('petJobMax','全部升满','tiny')}</div>
 <small>${p.jobsLegacy?'旧版存档仅显示技术书增加的等级。':'包含图鉴基础等级和技术书加成，不含浓缩或词条加成。'}</small><div class="job-grid">${values.map(([j,n])=>{
  const min=p.jobBase[j],max=p.jobMax[j]
  return `<label class="flex between"><span>${html(j)} <small>${p.jobsLegacy?'技术书':'基础 '+min}</small></span><select data-job="${html(j)}" aria-label="${html(j)}适应性">${Array.from({length:max-min+1},(_,i)=>option(i+min,(p.jobsLegacy?'+':'Lv.')+(min+i),n)).join('')}</select></label>`
 }).join('')}</div>`
}
function petDetails(r){
 if(tab==='create')return creationDetail(r)
 const p=editedPet(r),o=info(r.id,true),chosen=petStars.has(p.key),clone=tab==='clone'||p.clone
 const head=`<div class="flex pet-head">${pic(p.id,true)}<div class="grow wrap"><h2>${html(petName(p))} ${petSex(p)} ${changes[p.key]?'<span class="tag">已暂存</span>':''}</h2>
 <small>${html(o.no?'#'+o.no+' · ':'')}${html(o.element?o.element+'属性 · ':'')}${/^boss_/i.test(p.id)?'头目 · ':''}Lv.${p.level??'–'} · ${loc(p)}</small></div>
 ${btn('petFavorite',chosen?'★ 已收藏':'☆ 收藏',chosen?'mint':'')}</div>`
 let body=''
 if(clone){
  body=`<p>复制一只已有帕鲁到终端的首个可用空位。新帕鲁保留原有属性，并生成独立编号。</p><b>剩余可用空位 ${data.cloneSlots-cloneCount()}</b>${changes[p.key]&&!p.clone?'<small>这只帕鲁有暂存改动，请先写入或撤销。</small>':''}${btn('clone',p.clone?'已暂存复制':'＋ 添加到终端','mint',!!changes[p.key]||cloneCount()>=data.cloneSlots)}`
 }else if(!p.editable){
  body=`<div class="warn">导入帕鲁、未识别的角色或不支持的数据仅供查看。</div><p>${html((p.actives||[]).map(moveName).join(' / '))}</p>`
 }else{
  const tabs=[['basic','基础属性'],['skills','技能词条'],['train','强化培养']]
  const statPage=(k,content)=>`<div data-sheet="${k}" ${petPage===k?'':'hidden'}>${content}</div>`
  const nick=p.nickEditable?`<input id="petNick" value="${html(p.nick)}" aria-label="昵称" maxlength="14" placeholder="未设置昵称">`:html(p.nick||'未设置')
  const basic=`<div class="flex between"><b>昵称</b>${nick}</div>${petSlider(p,'level',p.levelMax,1)}
   ${ivNames.map(k=>petSlider(p,k,100)).join('')}<div class="flex between"><small>${p.levelMax?'调整等级会同步经验值。':'无法核对经验曲线，等级只读。'}${ivNames.some(k=>p[k]>100)?' 超过 100 的原值可原样保留。':''}</small>${btn('petMax','个体值拉满','tiny',ivNames.every(k=>p[k]==null))}</div>`
  const train=`<h3>${'★'.repeat(Math.min(4,p.stars||0))}${'☆'.repeat(Math.max(0,4-(p.stars||0)))}　浓缩与帕鲁之魂</h3>${boostNames.map(k=>petSlider(p,k,k==='stars'?4:20)).join('')}${workForms(p)}`
  body=`<div class="pet-tabs flex">${tabs.map(([k,t])=>btn('petSheet:'+k,t,petPage===k?'on':'')).join('')}</div>
   ${statPage('basic',basic)}${statPage('skills',petSkills(p))}${statPage('train',train)}
   <div class="flex"><small class="grow" id="petStatus">暂存后可在「预览改动」中核对。</small>${btn('palSave','暂存属性改动','mint')}</div>`
 }
 const canEdit=p.editable&&!clone
 const extra=`${canEdit?btn('petSheet:skills','替换词条','tiny'):''}${btn('mateFor:'+p.id,'查配种','tiny')}`
 return `<section class="panel cream">${head}<div class="pad gap">${p.container==='base'?'<div class="warn">在岗帕鲁属于共享据点。请确认队友已退出，写入会影响据点工作。</div>':''}${body}${changes[p.key]?btn('undo:'+p.key,'撤销此项','tiny'):''}</div></section>
 ${panel('heart','当前被动词条',`<div id="traitTiles">${traitTiles(p.passives)}</div>`,extra,'cream current-traits')}`
}
function readTraitSlots(){return [...document.querySelectorAll('#detail .skill')].map(v=>v.value||'None')}
function petPending(){return view==='pals'&&!!$('#petStatus [data-act="petRevert"]')}
function confirmPetLeave(fn){
 dialog('当前帕鲁还有未暂存的输入','<p>继续会丢弃刚才输入的内容。要保留这些修改，请取消并先暂存。</p>','放弃输入',()=>{
  $('#detail').innerHTML=petDetails(drawn.find(r=>r.key===active))
  return fn()
 })
}
function stagePet(r){
 if(!r?.editable||changes[r.key]?.clone)throw Error('此角色仅供查看')
 const patch={}
 for(const input of document.querySelectorAll('[data-iv],[data-stat]')){
  const name=input.dataset.iv||input.dataset.stat
  if(input.valueAsNumber!==r[name])patch[name]=number(input)
 }
 const nick=$('#petNick')
 if(nick&&nick.value!==r.nick){
  if(nick.value!==nick.value.trim())throw Error('昵称首尾不能留空格')
  patch.nick=nick.value
 }
 const values=readTraitSlots()
 if(values.some((v,i)=>v!==(r.passives[i]||'None'))){
  const actual=realSkills(values).map(v=>v.toLowerCase())
  if(new Set(actual).size!==actual.length)throw Error('词条不能重复')
  while(values.length&&values.at(-1)==='None'&&values.length>r.passives.length)values.pop()
  patch.passives=actual.length?values:[]
 }
 if(r.activeEditable){
  const moves=[...document.querySelectorAll('.move')].map(n=>n.value).filter(Boolean)
  if(JSON.stringify(moves)!==JSON.stringify(r.actives)){
   if(!moves.length)throw Error('请至少保留一个主动技能')
   if(new Set(moves.map(id=>id.toLowerCase())).size!==moves.length)throw Error('主动技能不能重复')
   patch.actives=moves
  }
 }
 if(r.jobsEditable){
  const jobs=Object.fromEntries([...document.querySelectorAll('[data-job]')].map(n=>[n.dataset.job,Number(n.value)]))
  if(Object.keys(jobs).some(k=>jobs[k]!==r.jobs[k]))patch.jobs=jobs
 }
 if(Object.keys(patch).length)changes[r.key]=patch
 else delete changes[r.key]
 header();cards();popup(changes[r.key]?'已暂存，请在「预览改动」中核对':'与原始属性一致，未加入改动')
}
function traitBook(){
 const term=$('#traitQuery').value.trim().toLowerCase()
 const available=ownedTraits
 const list=allSkills.filter(id=>(id+' '+traitText(id)).toLowerCase().includes(term)&&(!$('#traitOwned').checked||available.has(id.toLowerCase())))
 $('#traitCount').textContent=`共 ${list.length} 条`
 $('#traitBook').innerHTML=list.map(id=>`<div class="trait" title="${html(id)}"><b>${html(trait(id).name)}</b><span>${html(trait(id).effect)}</span><small>${available.has(id.toLowerCase())?'已拥有':'可新增'}</small></div>`).join('')||empty('没有找到匹配的词条')
 $('#traitBook').scrollTop=0
}
function openBook(){
 $('#modal').innerHTML=`<div class="bar">${I('layers',22)}<strong>被动词条图鉴</strong></div><div class="pad gap">
 <input type="search" id="traitQuery" placeholder="搜索中文名、效果或原始 ID" aria-label="搜索词条">
 <div class="flex between"><label><input id="traitOwned" type="checkbox"> 仅看本世界已拥有词条</label><small id="traitCount"></small></div>
 <div id="traitBook"></div>${btn('cancel','关闭','mint')}</div>`
 traitBook();$('#modal').showModal()
}
function templateDialog(r){
 const targets=petTicks.size?data.pals.filter(p=>petTicks.has(p.key)):(r?[r]:[])
 if(!targets.length)throw Error('请先选择一只帕鲁')
 const allowed=targets.filter(p=>selectionAllowed(p)&&!petStars.has(p.key))
 if(!allowed.length)throw Error('收藏、只读和待复制的帕鲁不会套用模板。请选择其他帕鲁。')
 const samples=[['个体值拉满',[]],['战斗输出',['PAL_ALLAttack_up3','Legend','Noukin','PAL_ALLAttack_up2']],
 ['据点工作',['CraftSpeed_up3','CraftSpeed_up2','CraftSpeed_up1','PAL_CorporateSlave']],
 ['高速坐骑',['MoveSpeed_up_3','MoveSpeed_up_2','Legend','Stamina_Up_3']]]
 if(r?.editable&&realSkills(editedPet(r).passives).length)samples.push(['当前帕鲁的被动 · '+petName(r),realSkills(editedPet(r).passives)])
 const presets=samples.map(([title,ids])=>{
  const known=ids.map(id=>skillKeys.find(s=>s.toLowerCase()===id.toLowerCase())).filter(Boolean)
  return {title,known,total:ids.length}
 })
 const body=`<p>将对 <b class="ink">${allowed.length}</b> 只帕鲁生效，跳过 ${targets.length-allowed.length} 只收藏、只读或待复制的帕鲁。模板只修改下方勾选的项目。</p>
 <select id="petPreset" aria-label="培养模板">${presets.map(({title,known,total},i)=>option(i,title+(total?`（可用 ${known.length}/${total}）`:''),0)).join('')}</select>
 <label><input id="presetIV" type="checkbox" checked> 已有个体值提升至 100，保留超过 100 的原值</label>
 <label><input id="presetPassive" type="checkbox" disabled> 用下列词条替换全部被动</label>
 <div id="presetPreview"></div><div class="warn">暂存后请核对预览。替换被动会覆盖已有词条，包括之前暂存的词条。收藏只保护批量培养。</div>`
 dialog('培养模板',body,'暂存模板',()=>{
  const max=$('#presetIV').checked,replace=$('#presetPassive').checked
  if(!max&&!replace)throw Error('请至少勾选一个培养项目')
  const chosen=presets[+$('#petPreset').value].known
  if(replace&&(!chosen.length||new Set(chosen.map(v=>v.toLowerCase())).size!==chosen.length))throw Error('模板词条不可用或重复')
  let n=0
  for(const p of allowed){
   const patch={...changes[p.key]}
   if(max)for(const k of ivNames){
    if(p[k]!=null&&p[k]<100)patch[k]=100
    else delete patch[k]
   }
   if(replace){
    if(JSON.stringify(chosen)===JSON.stringify(p.passives))delete patch.passives
    else patch.passives=chosen
   }
   if(JSON.stringify(patch)!==JSON.stringify(changes[p.key]||{}))n++
   if(Object.keys(patch).length)changes[p.key]=patch
   else delete changes[p.key]
  }
  header();cards();popup(`已更新 ${n} 只帕鲁的暂存改动，请在预览中核对`)
 })
 function refresh(){
  const entry=presets[+$('#petPreset').value], slots=entry.known
  const valid=slots.length===entry.total&&new Set(slots.map(s=>s.toLowerCase())).size===slots.length
  $('#presetPassive').disabled=!slots.length||!valid
  $('#presetPassive').checked=!!slots.length&&valid
  $('#presetPreview').innerHTML=(entry.total&&!valid?'<p>模板包含无效或重复词条，已停用替换。</p>':'')+(slots.length?traitTiles(slots):'<small>保留现有被动词条</small>')
 }
 $('#petPreset').addEventListener('change',refresh);refresh()
}
function petAction(op,k){
 const r=drawn.find(p=>p.key===active)
 switch(op){
 case 'petRevert':$('#detail').innerHTML=petDetails(r);icons();break
 case 'petCreate':return createPets(r)
 case 'petLookup':return lookupSkill(k)
 case 'petJobMax':
  for(const n of document.querySelectorAll('[data-job]')){
   n.selectedIndex=n.options.length-1
   n.dispatchEvent(new Event('input',{bubbles:true}))
  }
  break
 case 'petBook':return openBook()
 case 'petSheet':
  petPage=k
  for(const pane of document.querySelectorAll('[data-sheet]'))pane.hidden=pane.dataset.sheet!==k
  for(const tabButton of document.querySelectorAll('.pet-tabs button'))tabButton.classList.toggle('on',tabButton.dataset.act==='petSheet:'+k)
  if($('#detail').getBoundingClientRect().top<0)window.scrollTo(0,0)
  break
 case 'petFavorite':
  if(petStars.has(active))petStars.delete(active)
  else petStars.add(active)
  localStorage.setItem(petStorageKey(),JSON.stringify([...petStars]))
  if(tab==='stars')cards()
  else{
   $('[data-act="petFavorite"]').outerHTML=btn('petFavorite',petStars.has(active)?'★ 已收藏':'☆ 收藏',petStars.has(active)?'mint':'')
   $('.pet-row.chosen b').textContent=`${petName(editedPet(r))} ${petSex(r)}${petStars.has(active)?' ★':''}`
  }
  break
 case 'petAll':
  for(const p of petList)if(selectionAllowed(p))petTicks.add(p.key)
  updateTicks();break
 case 'petClear':petTicks.clear();updateTicks();break
 case 'petMax':
  for(const n of document.querySelectorAll('[data-iv]')){
   if(n.valueAsNumber>=100)continue
   n.value=100;n.dispatchEvent(new Event('input',{bubbles:true}))
  }
  break
 case 'petTemplate':return templateDialog(r)
 }
}
document.addEventListener('input',e=>{
 const n=e.target,d=n.dataset
 if(n.id==='traitQuery'||n.id==='traitOwned')return traitBook()
 if(d.tick){
  if(n.checked)petTicks.add(d.tick)
  else petTicks.delete(d.tick)
  return updateTicks()
 }
 if(!n.closest('[data-sheet]'))return
 if(d.slider)$(`[data-iv="${d.slider}"],[data-stat="${d.slider}"]`).value=n.value
 if(d.iv||d.stat)$(`[data-slider="${d.iv||d.stat}"]`).value=n.value
 if(d.stat==='stars'||d.slider==='stars'){
  const stars=Number($('[data-slider="stars"]').value)
  $('[data-sheet="train"] h3').textContent='★'.repeat(stars)+'☆'.repeat(4-stars)+'　浓缩与帕鲁之魂'
 }
 if(n.classList.contains('skill'))$('#traitTiles').innerHTML=traitTiles(readTraitSlots())
 $('#petStatus').innerHTML='<b class="ink">有未暂存的输入　</b>'+btn('petRevert','还原输入','tiny')
})
