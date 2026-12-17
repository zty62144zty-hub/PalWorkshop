'use strict'
const $=s=>document.querySelector(s)
const html=s=>String(s??'').replace(/[&<>"']/g,v=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[v]))
const I=peachIcon
const btn=(act,text,cls='',disabled=false)=>`<button type="button" data-act="${html(act)}" class="${cls}" ${disabled?'disabled':''}>${text}</button>`
const option=(v,t,current)=>`<option value="${html(v)}" ${v===current?'selected':''}>${html(t)}</option>`
const human=n=>n<1048576?`${Math.ceil(n/1024)} KB`:`${(n/1048576).toFixed(2)} MB`
const heroCat=`<img class="cat" src="peach-cat.svg" alt="">`
const panel=(icon,title,body,extra='',cls='')=>`<section class="panel ${cls}"><div class="bar">${I(icon,28)}<strong>${html(title)}</strong>${extra}<div class="deco"><i></i><i></i><i></i></div></div><div class="pad">${body}</div></section>`
const empty=text=>`<div class="empty">${I("cat",44)}<p>${html(text)}</p></div>`
const labels={bag:'随身背包',key:'特殊道具',box:'据点仓储',food:'饲料袋',storage:'终端',party:'队伍'}
const loc=r=>`${labels[r.container]}${r.box?' '+r.box+' 号箱':''} · 第 ${r.slot} 格`
const pages=[['home','control','控制台'],['items','bag','背包与仓储'],['pals','edit','帕鲁编辑'],['rates','settings','世界设置'],['backup','save','备份恢复']]
const bridge=window.chrome?.webview, pending=new Map()
let rid=0, timer, blocked=false, world, data, worlds=[], db, version, view='home', field={}, changes={}, group='', q='', tab='bag', page=0, active='', filter='all', drawn=[], afterConfirm
const cache=new Map(), itemIds=new Map(), palIds=new Map()
const size=12
const count=()=>Object.keys(field).length+Object.keys(changes).length
let rescue=null,runtimeWarning=null
let classic=localStorage.getItem('palette')==='classic'
const theme=()=>document.documentElement.classList.toggle('classic',classic)
theme()
bridge?.addEventListener('message',({data:r})=>{
 if(r.fatal){pending.forEach(p=>p.reject(Error('本地组件异常退出，请重新读取存档')));pending.clear();return}
 const job=pending.get(r.rid)
 if(job){pending.delete(r.rid);r.error?job.reject(Error(r.error)):job.resolve(r.value)}
})
function rpc(op,params={}){
 return new Promise((resolve,reject)=>{
  if(!bridge) return reject(Error('请通过 PalWorkshop.exe 打开帕鲁工坊'))
  pending.set(++rid,{resolve,reject})
  bridge.postMessage({op,rid,...params})
 })
}
function popup(text){
 clearTimeout(timer)
 $('#toast').textContent=text
 $('#toast').hidden=false
 timer=setTimeout(()=>$('#toast').hidden=true,4200)
}
async function work(fn){
 if(blocked) return
 blocked=true
 $('#busy').hidden=false
 try{await fn()}catch(e){popup(e.message)}finally{blocked=false;$('#busy').hidden=true}
}
function dialog(title,body,action,fn){
 afterConfirm=fn
 $('#modal').innerHTML=`<div class="bar">${I('twinkle',26)}<strong>${html(title)}</strong></div><div class="pad gap">${body}<div class="flex end">${btn('cancel','取消')}${btn('confirm',action,'mint')}</div></div>`
 $('#modal').showModal()
}
function guard(fn){
 if(!count())return fn()
 dialog('要放弃当前改动吗？',`<p>还有 ${count()} 项改动尚未写入。继续将清空这批改动。</p>`,'放弃改动',fn)
}
function catalogId(id,isPal=false){
 let key=String(id).toLowerCase()
 if(isPal)key=key.replace(/^(boss_|gym_|raid_|predator_)/,'')
 return (isPal?palIds:itemIds).get(key)||id
}
const info=(id,pal=false)=>(pal?db.pals:db.items)[catalogId(id,pal)]||{}
const pic=(id,pal=false,big=false)=>`<div class="${big?'hero':'pic'}" data-icon="${html(catalogId(id,pal))}" data-pal="${pal?1:0}">${I(pal?'cat':'box',big?68:38)}</div>`
async function icons(){
 for(const pal of [false,true]){
  const nodes=Array.from(document.querySelectorAll(`[data-pal="${pal?1:0}"]`))
  const missing=new Set()
  function paint(n){
   const key=Number(pal)+n.dataset.icon
   const src=cache.get(key)
   if(src){const img=new Image();img.src=src;img.alt='';n.replaceChildren(img)}
   else if(!cache.has(key)) missing.add(n.dataset.icon)
  }
  nodes.forEach(paint)
  if(!missing.size)continue
  try{
   const result=await rpc('icons',{ids:[...missing].slice(0,32),pal})
   missing.forEach(k=>cache.set(Number(pal)+k,result[k]||null))
   nodes.filter(n=>n.isConnected).forEach(paint)
   if(cache.size>360)for(const key of [...cache.keys()].slice(0,100))cache.delete(key)
  }catch{}
 }
}
function header(){
 $('#header').innerHTML=`${btn('home','<img src="peach-mark.svg" alt="">帕鲁工坊','logo')}<nav>${pages.map(([v,icon,title])=>btn(v,I(icon,23)+title,v===view?'active':'',!['home','backup'].includes(v)&&!data)).join('')}</nav>${btn('theme',I('heart',18)+(classic?'桃桃像素':'经典 UI'),'tiny')}${btn('preview',I('box',22)+`预览改动${count()?' · '+count():''}`,'mint',!count())}`
}
const badge=()=>`<select id="world" aria-label="选择世界">${worlds.map(w=>option(w.key,w.name+' · '+w.suffix,world?.key)).join('')}</select>`
function home(){
 const choose=worlds.length?worlds.map(w=>`<div class="row flex ${w.key===world?.key?'selected':''}"><div class="grow wrap"><h3>${html(w.name)}</h3><small>${html(w.archived?'仅存备份':w.pending?'中断待处理':w.missing?'文件缺失':w.player||'房主')} · ${html(w.suffix)}<br>${html(w.modified)}</small></div><div class="gap">${w.host&&!w.archived&&!w.pending&&!w.missing?btn('world:'+w.key,w===world&&data?'已载入':'载入','tiny',w===world&&!!data):''}${btn('rescue:'+w.key,'存档救援','tiny mint')}</div></div>`).join(''):empty('没有找到本机 Steam 单机世界或历史备份。请先在游戏中建立世界，保存并退出游戏。')
 const head=`<div class="dash"><div class="gap wrap"><div><span class="tag">STEAM · WINDOWS</span> <small>v${html(version)}</small></div><h1>${html(world?.name||'选择一个世界')}</h1>${data?`<p>${html(world.player||'房主')}　Lv.${world.level??'–'}　·　第 ${world.day??'–'} 天<br>最近保存于 ${html(world.modified)}　${data.format}</p>`:'<p>读取本机存档，编辑单机或自己开房的世界。</p>'}<div class="buttons">${data?btn('items',I('bag',22)+' 打开背包','primary')+btn('backup','备份存档','mint'):btn('scan','重新扫描','mint')}</div></div><img src="peach-cat.svg" alt=""></div>`
 const warnings=(data?.warnings||[]).map(x=>`<div class="warn">${html(x)}</div>`).join('')
 const metrics=data?`<div class="metrics">${[['items','bag','物品格',data.items.length],['pals','heart','自有帕鲁',data.pals.length],['rates','settings','可调参数',data.fields.length]].map(([link,i,t,n])=>btn(link,`<span>${I(i,23)} ${t}</span><b>${n}</b>`)).join('')}</div>`:''
 const points=data?.fields.filter(f=>f.integer)||[]
 return `<div class="split"><div class="stack">${panel('control','房主控制台',`<div class="gap">${rescueNotice()}${head}${metrics}${warnings}${points.length?`<h2>${I('twinkle',24)} 房主科技</h2><div class="fields">${points.map(fieldRow).join('')}</div>`:''}</div>`)}${panel('save','使用须知',`<div class="gap"><p>1. 完全退出游戏，等 Steam 云同步结束。<br>2. 调整数值或物品，点击右上角「预览改动」。<br>3. 确认写入后再启动游戏。合作世界的设置会影响所有队员。</p><div class="warn">候选版本 · 存档格式已离线验证，尚未完成游戏内验证。请先在测试世界使用。热键扩展未启用。</div></div>`)}</div>${panel('layers','本机世界',`<div class="gap">${choose}<p>读取 %LOCALAPPDATA%\\Pal\\Saved\\SaveGames 下的 Steam 世界。存档和图标仅在本机处理。</p></div>`,btn('scan','重新扫描','tiny mint'))}</div>`
}
function fieldRow(f){
 return `<label class="row flex between ${f.key in field?'changed':''}"><span class="grow"><b>${html(f.label)}</b><br><small>${f.min} – ${f.max}　原值 ${f.value}</small></span><input data-field="${f.key}" type="number" required min="${f.min}" max="${f.max}" step="${f.integer?1:'any'}" value="${field[f.key]??f.value}"></label>`
}
function summary(){
 return panel('layers','待写入改动',`<div class="gap">${count()?lines():empty('调整数值后会在这里列出改动。')}${btn('preview','预览改动','primary full',!count())}${btn('clear','全部撤销','full',!count())}</div>`)
}
function rates(){
 const rows=data.fields.filter(f=>!f.integer)
 return `<div class="split">${panel('settings','世界设置',`<div class="gap"><p>倍率为 1 表示标准值。只显示当前世界中存在的字段。</p>${rows.length?`<div class="fields">${rows.map(fieldRow).join('')}</div>`:empty('未找到可编辑的世界设置。')}</div>`,badge())}<div class="stack detail">${summary()}${heroCat}</div></div>`
}
function rescueNotice(){
 return runtimeWarning?`<div class="warn gap"><b>运行组件需要处理</b><span>${html(runtimeWarning)}</span>${runtimeWarning.includes('aka.ms/vc14/')?btn('runtime','打开微软官方下载 · x64','tiny'):''}</div>`:''
}
function backups(){
 const state=rescue||data
 const records=state?.backups||[]
 const pending=!!rescue?.pending
 const heading=rescue?'存档救援':'备份与恢复'
 const list=records.map(b=>`<div class="row flex"><div class="grow wrap"><h3>${html(b.date)}　<span class="tag">${html(b.reason)}</span></h3><small>${human(b.size)} · ${html(b.id.slice(0,8))}${b.exportOnly?' · 仅导出留存':''}</small></div>${btn('export:'+b.id,'导出','tiny')}${btn('restore:'+b.id,'恢复此版本','',b.exportOnly||rescue?.canRestore===false)}</div>`).join('')
 const advice=rescue?.archived?'原世界目录已不存在。可将备份导出到独立目录，再核对其他角色及世界数据。':rescue?.canRestore===false?'原目录暂时无法安全写入。请先导出备份，再检查文件权限和路径。':rescue?'备份列表可独立读取。恢复会补回快照中包含的缺失文件，并保留原目录中的其他文件。':'还原前会自动保存当前版本。'
 const message=pending?`<div class="warn gap"><b>上次写入中断</b>请先退出游戏并等待同步结束。可尝试安全回滚，若检测到外部改动，请先导出备份核对，再决定是否恢复指定版本。${btn('recover','尝试安全回滚','mint',!rescue.canRestore)}</div>`:''
 const head=`<div class="flex between"><b class="wrap">${html(world?.name||'尚未选择世界')} · ${records.length} 个还原点</b>${data?btn('make','＋ 手动备份','mint'):btn('scan','重新扫描','tiny')}</div>`
 return `<div class="split">${panel('save',heading,`<div class="gap">${rescueNotice()}${head}${rescue?.error?`<div class="warn wrap">${html(rescue.error)}</div>`:''}${message}${list||empty('未找到该世界的历史备份。')}</div>`,world?badge():'')}<div class="stack detail">${panel('layers','恢复范围',`<div class="gap"><b>${advice}</b><p>还原点覆盖世界、房主角色、已有的世界选项和世界元数据。其他玩家的独立角色、游戏自动备份和 Steam 云端记录不在范围内。</p><div class="warn">请完全退出游戏，等待云同步完成并关闭其他编辑器。合作世界建议额外备份整个存档目录。</div>${btn('folder','打开备份目录','mint')}${btn('exports','打开救援导出目录')}</div>`)}${heroCat}</div></div>`
}
function source(){
 const pal=view==='pals'
 if(pal)return data.pals.filter(r=>tab==='all'||(tab==='clone'?r.cloneable:r.container===tab))
 if(tab==='catalog'||tab==='special')return Object.keys(db.items).filter(id=>(db.items[id].group==='特殊道具')===(tab==='special')).map(id=>({key:'new:'+id,id,container:tab==='special'?'key':'bag',isNew:true}))
 return data.items.filter(r=>tab==='bag'?['bag','food','key'].includes(r.container):r.container==='box')
}
function availability(r){
 if(!r.isNew)return r.editable?'':'只读'
 if(!db.add[r.container].includes(r.id))return '只读图鉴'
 if(r.container==='key'){
  if(data.items.some(e=>e.container==='key'&&catalogId(e.id)===r.id))return '已拥有'
  if(Object.values(changes).some(p=>p.id===r.id))return '已暂存'
 }
 if(!data.empty.some(e=>e.container===r.container&&!changes[e.key]))return '无空位'
 return ''
}
function usable(r){return !availability(r)}
function grid(){
 const pal=view==='pals', list=source()
 const choices=pal?[['all','全部帕鲁'],['party','同行队伍'],['storage','终端'],['clone','添加帕鲁']]:[['bag','已有物品'],['box','据点仓储'],['catalog','添加物品'],['special','特殊道具']]
 const opts=[...new Set(list.map(r=>{let o=info(r.id,pal);return pal?o.element:o.group}).filter(Boolean))]
 const tabs=choices.map(([k,t])=>btn('tab:'+k,t,' '+(tab===k?'on':''))).join('')
 const tools=`<div class="flex tools"><input id="q" class="grow" type="search" aria-label="搜索" placeholder="搜索名称、拼音或 ID" value="${html(q)}"><select id="group">${option('',pal?'全部属性':'全部分类',group)+opts.map(k=>option(k,k,group)).join('')}</select>${pal?'':`<select id="filter">${option('all','全部条目',filter)}${option('edit',tab==='catalog'||tab==='special'?'仅可添加':'仅可调整',filter)}</select>`}</div>`
 return `<div class="split">${panel(pal?'edit':'bag',pal?'帕鲁编辑':'背包与仓储',`<div class="tabs">${tabs}</div>${tools}<div id="results"></div>`,badge())}<div id="detail" class="stack detail"></div></div>`
}
function cards(){
 const pal=view==='pals', list=source().filter(r=>{
  const o=info(r.id,pal)
  return (!group||(pal?o.element:o.group)===group)&&(filter==='all'||usable(r))&&[r.id,o.name,o.en,o.py,r.nick,o.sub,o.no,...(r.passives||[])].join(' ').toLowerCase().includes(q.trim().toLowerCase())
 })
 const max=Math.max(1,Math.ceil(list.length/size))
 page=Math.min(max-1,Math.max(0,page))
 drawn=list.slice(page*size,page*size+size)
 const selected=drawn.find(r=>r.key===active)||drawn[0]
 active=selected?.key||''
 const cells=drawn.map((r,i)=>{
  const o=info(r.id,pal), name=r.nick||o.name||r.id, change=changes[r.key]
  const label=pal?`Lv.${r.level||1}`:r.isNew?(o.sub||''):('×'+(change?.count??r.count))
  const footer=pal?(tab==='clone'?'复制到终端':labels[r.container]+' · '+r.slot+(r.editable?'':' · 只读')):r.isNew?(availability(r)||'＋ 添加'):(r.editable?'调整数量':labels[r.container]+' · 只读')
  return `<button data-act="pick:${i}" title="${html(name)}" class="cell ${active===r.key?'chosen':''}">${pic(r.id,pal)}<span class="amount">${html(label)}</span>${change?'<span class="flag">已改</span>':''}<span class="title">${html(name)}</span><span class="action ${(pal?r.editable:usable(r))?'mint':''}">${footer}</span></button>`
 }).join('')
 $('#results').innerHTML=`<div class="flex pages"><b class="grow">共 <span class="ink">${list.length.toLocaleString()}</span> 项　${I('heart',16)} ${I('heart',16)} ${I('heart',16)}</b>${btn('prev','〈','',!page)}<span class="number">${page+1} / ${max}</span>${btn('next','〉','',page+1===max)}</div>${cells?`<div class="grid">${cells}</div>`:empty(tab==='box'?'只显示可核实归属的普通储物箱。':tab==='clone'?'没有可安全复制的自有终端帕鲁。':'当前筛选下没有结果。')}`
 $('#detail').innerHTML=(selected?details(selected,pal):'')+(pal?'':heroCat)
 icons()
}
function lines(){
 const row=(t,v,key)=>`<div class="flex row"><div class="grow wrap"><b>${html(t)}</b><br><small>${html(v)}</small></div>${btn('undo:'+key,'撤销','tiny')}</div>`
 return `<div class="gap scroll">${Object.entries(field).map(([key,v])=>{const f=data.fields.find(f=>f.key===key);return row(f.label,`${f.value} → ${v}`,key)}).join('')}${Object.entries(changes).map(([key,p])=>{
  const pal=data.pals.find(v=>v.key===key), item=data.items.find(v=>v.key===key), slot=data.empty.find(v=>v.key===key)
  const name=pal?(pal.nick||info(pal.id,true).name||pal.id):info((item||p).id).name||(item||p).id
  const line=pal?p.clone?'复制 1 只到终端空位':Object.entries(p).map(([k,v])=>`${({hp:'生命',attack:'攻击',defense:'防御',passives:'被动'})[k]} ${pal[k]||'–'} → ${v}`).join(' · '):item?`${item.count} → ${p.count}`:`新增 ×${p.count}`
  return row(name,`${loc(pal||item||slot)} · ${line}`,key)
 }).join('')}</div>`
}
function render(){
 header()
 $('#main').innerHTML=({home,items:grid,pals:grid,rates,backup:backups})[view]()
 if(['items','pals'].includes(view))cards()
}
function resetFilter(){
 group='';q='';filter='all';page=0;active=''
}
function goto(v){
 view=data||v==='backup'?v:'home'
 resetFilter();tab=view==='items'?'bag':'all';render()
 window.scrollTo(0,0)
}
function params(){return {key:world.key,signature:data?.signature??rescue?.signature}}
async function rescueWorld(w,error=''){
 const state=await rpc('rescue',{key:w.key})
 rescue={...state,error};world=w;data=null;field={};changes={};goto('backup')
}
async function selectWorld(w){
 if(!w){data=null;world=null;rescue=null;field={};changes={};goto('home');return}
 if(w.pending||w.missing||w.archived||!w.host)return rescueWorld(w)
 let fresh
 try{fresh=await rpc('read',{key:w.key})}
 catch(err){return rescueWorld(w,err.message)}
 data=fresh;world=w;rescue=null;changes={};field={};goto('home')
}
async function scan(prefer){
 const result=await rpc('list')
 worlds=result.worlds;version=result.version;runtimeWarning=result.runtimeWarning
 world=null;data=null;rescue=null;field={};changes={};goto('home')
 await selectWorld(worlds.find(w=>w.key===prefer)||worlds.find(w=>w.host&&!w.archived)||worlds[0])
}
function preview(){
 const invalid=$('[data-field][aria-invalid="true"]')
 if(invalid){invalid.focus();invalid.reportValidity();return}
 if(!count()){popup('还没有待写入的改动');return}
 const payload=structuredClone({...params(),fields:field,changes})
 const description=lines(),total=count()
 return rpc('preview',payload).then(r=>{
  const files=r.files.map(f=>`<div class="flex between"><b>${html(f.name)}</b><small>${human(f.before)} → ${human(f.after)}</small></div>`).join('')
  dialog(`写入前核对 · ${world.name}`,`${description}${files}<div class="warn">请退出游戏、等待 Steam 云同步结束并关闭其他编辑器。确认后会先备份再写入。新版存档可能变大，首次请使用测试世界。</div>`,`备份并写入 ${total} 项`,async()=>{
   if(JSON.stringify(payload)!==JSON.stringify({...params(),fields:field,changes}))throw Error('改动已更新，请重新预览')
   try{await rpc('commit',{...payload,digest:r.digest,seed:r.seed})}
   catch(err){await checkPending(err);return}
   await scan(world.key)
   popup('已写入并校验。可在「备份恢复」中还原。')
  })
 })
}
async function checkPending(err){
 const state=await rpc('rescue',{key:world.key})
 if(state.pending){await rescueWorld(world,err.message);return}
 throw err
}
function number(input){
 if(!input.value||!input.checkValidity()||!Number.isInteger(input.valueAsNumber))throw Error(`请输入 ${input.min} – ${input.max} 的整数`)
 return input.valueAsNumber
}
async function action(cmd){
 const ix=cmd.indexOf(':'), k=ix<0?'':cmd.slice(ix+1), op=ix<0?cmd:cmd.slice(0,ix)
 if(op==='backup'&&!data&&!rescue&&worlds.length)return rescueWorld(worlds[0])
 if(pages.some(([id])=>id===op))return goto(op)
 const r=drawn.find(x=>x.key===active)
 switch(op){
 case 'theme':
  classic=!classic;theme();header();localStorage.setItem('palette',classic?'classic':'peach');break
 case 'scan':return guard(()=>scan(world?.key))
 case 'world':return guard(()=>selectWorld(worlds.find(w=>w.key===k)))
 case 'cancel':$('#modal').close();break
 case 'confirm':$('#modal').close();return afterConfirm()
 case 'tab':resetFilter();tab=k;render();break
 case 'prev':case 'next':page+=op==='next'?1:-1;cards();break
 case 'pick':active=drawn[+k].key;cards();break
 case 'max':$('#amount').value=$('#amount').max;break
 case 'amount':{
  const n=number($('#amount'))
  if(!usable(r))throw Error('此物品当前不可添加或修改')
  if(r.isNew)changes[$('#slot').value]={id:r.id,count:n}
  else if(n===r.count)delete changes[r.key]
  else changes[r.key]={count:n}
  header();cards();popup('已暂存，点击「预览改动」核对后写入');break
 }
 case 'palSave':{
  if(!r?.editable)throw Error('此角色仅供查看')
  const p={}
  for(const input of document.querySelectorAll('[data-iv]')){
   const name=input.dataset.iv
   if(input.valueAsNumber!==r[name])p[name]=number(input)
  }
  const values=[...document.querySelectorAll('.skill')].map(v=>v.value||'None')
  const passiveAt=i=>r.passives[i]||'None'
  if(values.some((v,i)=>v!==passiveAt(i))){
   const actual=values.filter(v=>v!=='None').map(v=>v.toLowerCase())
   if(new Set(actual).size!==actual.length)throw Error('词条不能重复')
   while(values.length&&values.at(-1)==='None'&&values.length>r.passives.length)values.pop()
   p.passives=actual.length?values:[]
  }
  if(Object.keys(p).length)changes[r.key]=p;else delete changes[r.key]
  header();cards();popup(changes[r.key]?'已更新待写入改动':'与原始属性一致，未加入改动');break
 }
 case 'clone':changes[r.key]={clone:true};header();cards();popup('已加入待写入改动');break
 case 'undo':$('#modal').close();delete changes[k];delete field[k];render();break
 case 'clear':return guard(()=>{changes={};field={};render()})
 case 'preview':return preview()
 case 'make':
  data.backups=await rpc('backup',params());render();popup('备份完成并已校验');break
 case 'folder':bridge.postMessage('openBackups');break
 case 'exports':bridge.postMessage('openRescue');break
 case 'runtime':bridge.postMessage('openRuntime');break
 case 'rescue':return guard(()=>rescueWorld(worlds.find(w=>w.key===k)))
 case 'export':{
  const out=await rpc('export',{key:world.key,id:k})
  return dialog('已校验并导出备份',`<p>备份已导出为独立副本，原世界未改动。</p><div class="row wrap">${html(out.folder)}</div>`,'打开救援导出目录',()=>bridge.postMessage('openRescue'))
 }
 case 'recover':
  return dialog('恢复中断的写入','<p>仅在文件仍与中断记录匹配时回滚。请先完全退出游戏并确认同步结束。</p>','尝试安全回滚',async()=>{
   try{await rpc('recover',{key:world.key})}
   catch(err){return rescueWorld(world,err.message)}
   await scan(world.key)
   popup('中断记录已处理')
  })
 case 'restore':{
  if(count())throw Error('请先写入或撤销待处理的改动')
  const state=rescue||data
  const record=state.backups.find(b=>b.id===k)
  if(!record||record.exportOnly||state.canRestore===false)throw Error('此备份仅可导出')
  return dialog('恢复备份',`<p>${html(world.name)} 将回到 ${html(record.date)}，还原点 ${html(record.id.slice(0,8))}。将先保留当前文件，再覆盖备份中的对应文件并补回缺失项。</p>${state.pending?'<div class="warn">此操作将替换可能由其他程序写入的内容。请先核对要保留的版本。中断记录将单独留存。</div>':''}<p>请退出游戏和其他编辑器，并确认云同步完成。</p>`,'确认恢复',async()=>{
   try{await rpc('restore',{key:world.key,signature:state.signature,id:k})}
   catch(err){await checkPending(err);return}
   await scan(world.key);goto('backup');popup('备份已恢复并校验')
  })
 }

 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button[data-act]')
 if(b&&!blocked)work(()=>action(b.dataset.act))
})
function updateField(node){
 const key=node.dataset.field, f=data.fields.find(f=>f.key===key)
 const valid=node.checkValidity()
 if(valid)node.removeAttribute('aria-invalid')
 else node.setAttribute('aria-invalid','true')
 if(!valid||node.valueAsNumber===f.value)delete field[key]
 else field[key]=node.valueAsNumber
 node.closest('label').classList.toggle('changed',key in field)
 const b=$('header [data-act="preview"]')
 b.disabled=count()===0;b.innerHTML=I('box',22)+`预览改动${count()?' · '+count():''}`
 if(view==='rates')$('.detail').innerHTML=summary()+heroCat
}
document.addEventListener('input',e=>{
 const node=e.target
 if(node.id==='q'){q=node.value;page=0;active='';cards()}
 if(node.dataset.field)updateField(node)
})
document.addEventListener('change',e=>{
 const node=e.target
 if(node.id==='world'){
  const id=node.value;node.value=world.key
  if(!blocked)work(()=>action((view==='backup'&&rescue?'rescue:':'world:')+id))
 }else if(node.id==='group'||node.id==='filter'){
  if(node.id==='group')group=node.value;else filter=node.value
  active='';page=0;cards()
 }else if(node.dataset.field&&!node.checkValidity()){
  popup(`请输入 ${node.min} – ${node.max} 范围内的有效数值`)
 }
})
document.addEventListener('keydown',e=>{
 if(e.ctrlKey&&e.key.toLowerCase()==='s'){
  e.preventDefault()
  if(!blocked&&!$('#modal').open&&data)work(preview)
 }
})
work(async()=>{
 try{
  db=await rpc('catalog')
  for(const k of Object.keys(db.items))itemIds.set(k.toLowerCase(),k)
  for(const k of Object.keys(db.pals))palIds.set(k.toLowerCase(),k)
  await scan()
  document.documentElement.dataset.ready='yes'
 }catch(e){
  if(!$('#header').innerHTML)$('#main').innerHTML=empty(e.message)
  throw e
 }
})
function cloneCount(){return Object.values(changes).filter(v=>v.clone).length}
function details(r,pal){
 const o=info(r.id,pal), name=o.name||r.id, patch=changes[r.key]||{}
 const intro=`${pic(r.id,pal,true)}<div class="wrap"><h2>${I('heart',23)} ${html(r.nick||name)}</h2><small>${html(r.nick?name+' · ':'')}${html(r.id)}</small></div>`
 let controls=''
 if(pal&&!r.editable){
  controls=`<span class="hint">${loc(r)} · Lv.${r.level}</span><div class="warn">此角色来自导入、未识别为可编辑的帕鲁，或原始数据不受支持。为保留原始存档，仅供查看。</div>`
 }else if(pal){
  const values=[['hp','生命'],['attack','攻击'],['defense','防御']].filter(([k])=>r[k]!=null)
  const skills=[...new Set(data.pals.filter(p=>p.editable).flatMap(p=>p.passives))].filter(k=>k&&k!=='None').sort()
  const attrs=values.map(([k,label])=>`<label class="flex between">${label}个体值<input data-iv="${k}" type="number" min="0" max="100" value="${patch[k]??r[k]}"></label>`).join('')
  const passives=(patch.passives||r.passives)
  const pass=skills.length?[0,1,2,3].map(i=>`<select class="full skill" aria-label="被动词条 ${i+1}">${option('','空词条',passives[i]||'')+skills.map(s=>option(s,s,passives[i])).join('')}</select>`).join(''):''
  const clone=tab==='clone'||patch.clone
  controls=`<span class="hint">${loc(r)}　${html(o.element)}属性 · Lv.${r.level}</span>${clone?`<p>复制这只普通帕鲁到首个可用的终端空位。会生成独立编号，保留原有属性。只允许复制核对通过的自有帕鲁。</p><b>剩余可用空位 ${data.cloneSlots-cloneCount()}</b>${btn('clone','＋ 添加到终端','primary',!!changes[r.key]||cloneCount()>=data.cloneSlots)}`:`${attrs}${pass?'<small>被动词条 · 从已拥有的词条中选择</small>'+pass:''}${btn('palSave','暂存属性改动','mint')}`}`
 }else{
  const slots=data.empty.filter(e=>e.container===r.container&&!changes[e.key])
  const reason=availability(r)
  const max=r.container==='key'?1:o.stack
  controls=`<div class="flex"><span class="tag">${html(o.group||'未分类')}</span><small>${html(o.sub)}　${r.isNew?'':loc(r)}</small></div>`
  if(reason==='已拥有'||reason==='已暂存')controls+='<p>已拥有或已加入本次改动。伙伴装备只能持有一件。</p>'
  else if(reason==='无空位')controls+='<p>没有可用空位，请先在游戏中整理背包。</p>'
  else if(reason)controls+='<div class="warn">当前版本只支持查看此物品。无法确认附加数据时会停用写入。</div>'
  else controls+=`${r.isNew?`<label>放入 <select id="slot">${slots.map(s=>option(s.key,loc(s))).join('')}</select></label>`:''}<label class="flex between">${r.isNew?'添加数量':'修改后数量'}<input id="amount" type="number" min="1" max="${max}" value="${patch.count??r.count??1}">${btn('max','最大','tiny')}</label><small>每格上限 ${max}　${r.isNew?'剩余空位 '+slots.length:'当前数量 '+r.count}</small>${btn('amount',I('bag',22)+(r.isNew?'加入改动':'暂存数量'),'primary full')}`
 }
 return panel('twinkle',pal?'帕鲁详情':'物品详情',`<div class="gap">${intro}${controls}${changes[r.key]?btn('undo:'+r.key,'撤销此项'):''}</div>`,'','cream')
}
