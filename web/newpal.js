'use strict'
let creationSerial=0
const remainingSlots=()=>Math.max(0,data.cloneSlots-cloneCount())
function creationDesk(){
 const elements=[...new Set(Object.values(db.pals).map(p=>p.element).filter(Boolean))]
 return `<div class="flex pet-tools">${badge()}<b>图鉴创建</b><small class="grow">${Object.keys(db.pals).length} 种 · 直接放入终端</small>
 ${btn('petBook',I('layers',19)+'词条图鉴')}${btn('tab:clone','复制已有')}${btn('tab:all','← 返回编辑','mint')}</div>
 <div class="pet-layout creation"><section class="panel cream roster">
 <div class="pad gap"><input type="search" id="q" aria-label="搜索图鉴" placeholder="名称、编号、拼音、工种或 ID" value="${html(q)}">
 <div class="flex"><select id="filter" class="grow" aria-label="筛选拥有状态">${option('all','全部种类',filter)}${option('missing','仅未拥有',filter)}${option('owned','仅已拥有',filter)}</select>
 <select id="group" class="grow" aria-label="筛选属性">${option('','全部属性',group)+elements.map(k=>option(k,k,group)).join('')}</select></div></div>
 <div id="results"></div></section><div id="detail" class="stack"></div></div>`
}
function creationCards(){
 const have=new Set(data.pals.map(p=>catalogId(p.id,true)))
 const terms=q.trim().toLowerCase().split(/\s+/)
 const candidates=Object.entries(db.pals).filter(([id,o])=>{
  if(group&&o.element!==group)return false
  if(filter!=='all'&&have.has(id)!==(filter==='owned'))return false
  const text=[id,o.name,o.py,o.en,'#'+o.no,o.element,...Object.keys(o.jobs||{})].join(' ').toLowerCase()
  return terms.every(s=>text.includes(s))
 }).map(([id,o])=>({id,key:'species:'+id,...o}))
 const max=Math.max(1,Math.ceil(candidates.length/size))
 page=Math.max(0,Math.min(max-1,page))
 drawn=candidates.slice(page*size,page*size+size)
 const choice=drawn.find(r=>r.key===active)||drawn[0]
 active=choice?.key||''
 const rows=drawn.map((p,i)=>`<button class="dex-choice ${active===p.key?'chosen':''}" data-act="pick:${i}">${pic(p.id,true)}
 <span><small>#${html(p.no)} · ${html(p.element)}</small><b>${html(p.name)}</b><small class="${have.has(p.id)?'':'ink'}">${have.has(p.id)?'已拥有':'未拥有'}</small></span></button>`).join('')
 const scroll=$('.dex-list')?.scrollTop||0
 $('#results').innerHTML=`<div class="dex-list">${rows||empty('当前筛选没有匹配的帕鲁。')}</div>
 <div class="flex pages"><small class="grow">共 ${candidates.length} 种</small>${btn('prev','〈','',page===0)}<b>${page+1} / ${max}</b>${btn('next','〉','',page+1===max)}</div>`
 $('.dex-list').scrollTop=choice&&choice===drawn[0]?0:scroll
 $('#detail').innerHTML=choice?creationDetail(choice):`<section class="panel cream">${empty('请输入其他名称或清除筛选。')}</section>`
 icons()
}
function creationDetail(r){
 const left=remainingSlots()
 const cap=data.createLevelMax
 const header=`<div class="flex pet-head">${pic(r.id,true)}<div class="grow"><small>图鉴 #${html(r.no)} · ${html(r.element)}属性</small><h2>${html(r.name)}</h2><small>${html(Object.entries(r.jobs||{}).map(([k,n])=>k+' '+n).join(' · '))}</small></div><span class="tag">终端还可放 ${left} 只</span></div>`
 if(!cap||!left)return `<section class="panel cream">${header}<div class="pad gap"><div class="warn">${!left?'没有可用的终端空格。请在游戏中整理终端，或撤销待新增的帕鲁。':'当前世界的版本、终端关联或公会数据无法核实，请先用游戏载入世界并正常保存退出。'}</div>${btn('preview','核对待写入改动','mint',!count())}</div></section>`
 if(!['basic','skills'].includes(petPage))petPage='basic'
 const starter=db.starters?.[r.id]||'AirCanon'
 const fresh={level:1,hp:50,attack:50,defense:50,passives:[],actives:[starter],learned:[],activeEditable:true}
 const basic=`<div class="flex between"><b>昵称</b><input id="petNick" maxlength="14" placeholder="选填，留空显示种类名" aria-label="昵称"></div>
 <div class="flex birth-options"><label>性别 <select id="createSex">${option('M','雄性 ♂','M')}${option('F','雌性 ♀','M')}${option('pair','一公一母','M')}</select></label>
 <label>数量 <input type="number" id="createQty" value="1" min="1" max="${left}" required></label>
 ${btn('petMax','个体值拉满','tiny')}</div>
 ${petSlider(fresh,'level',cap,1)}${ivNames.map(k=>petSlider(fresh,k,100)).join('')}
 <small>已预选「${html(moveName(starter))}」，可在「技能词条」中替换。每只新帕鲁都会生成独立编号。</small>`
 return `<section class="panel cream">${header}<div class="gap pad"><div class="flex pet-tabs">${btn('petSheet:basic','基础属性',petPage==='basic'?'on':'')}${btn('petSheet:skills','技能词条',petPage==='skills'?'on':'')}</div>
 <div data-sheet="basic" ${petPage==='basic'?'':'hidden'}>${basic}</div>
 <div data-sheet="skills" ${petPage==='skills'?'':'hidden'}>${petSkills(fresh)}</div>
 <div class="flex"><small class="grow" id="petStatus">暂存后可继续选择其他种类。</small>${btn('petCreate','＋ 暂存到终端','mint')}</div></div></section>
 ${panel('heart','新帕鲁的被动词条','<div id="traitTiles"><small>尚未选择被动词条</small></div>',btn('petSheet:skills','选择技能','tiny'),'cream current-traits')}`
}
function createPets(r){
 const sex=$('#createSex').value
 const qty=sex==='pair'?2:number($('#createQty'))
 if(qty>remainingSlots())throw Error('终端空位不足，请减少数量')
 const nick=$('#petNick').value
 if(nick.trim()!==nick)throw Error('昵称首尾不能留空格')
 const attrs=Object.fromEntries([...document.querySelectorAll('[data-iv],[data-stat]')].map(n=>[n.dataset.iv||n.dataset.stat,number(n)]))
 const passives=readTraitSlots()
 while(passives.at(-1)==='None')passives.pop()
 const actives=[...document.querySelectorAll('.move')].map(n=>n.value).filter(Boolean)
 if(!actives.length)throw Error('请选择至少一个主动技能')
 for(const group of [realSkills(passives),actives]){
  if(new Set(group.map(s=>s.toLowerCase())).size!==group.length)throw Error('技能或词条不能重复')
 }
 for(let i=0;i<qty;i++){
  changes['create:'+(++creationSerial)]={id:r.id,sex:sex==='pair'?(i===0?'M':'F'):sex,nick,...attrs,passives,actives}
 }
 header();cards();popup(`已暂存 ${qty} 只${r.name}，点击「预览改动」核对后写入`)
}
function creationDescription(p){
 return `终端空位 · ${p.sex==='M'?'雄性':'雌性'} · Lv.${p.level} · 生命 / 攻击 / 防御 ${p.hp} / ${p.attack} / ${p.defense} · 主动 ${p.actives.map(moveName).join('、')} · 被动 ${realSkills(p.passives).map(id=>trait(id).name).join('、')||'无'}`
}
document.addEventListener('change',e=>{
 if(e.target.id==='createSex'){
  const pair=e.target.value==='pair'
  $('#createQty').disabled=pair
  $('#createQty').value=pair?2:1
 }
})
