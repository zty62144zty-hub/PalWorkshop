'use strict'

// Palworld Steam build 27199634. The other 11 ignored rows belong to the
// Terraria family. In the mutation pool IgnoreCombi still applies, but having
// a fixed breeding recipe does NOT in itself exclude a species.
const inheritanceExcluded=new Set([
 'KingBahamut_Dragon','MimicDog','DarkAlien','WhiteAlienDragon','ElecPanda','LilyQueen','LilyQueen_Dark',
 'ThunderDragonMan','Horus','Horus_Water','BlackGriffon','MoonQueen','SnowTigerBeastman','BlueSkyDragon',
 'Mothman','FlowerPrince','NightLady','NightLady_Dark','DarkMechaDragon','LegendDeer','SaintCentaur',
 'BlackCentaur','IceHorse','IceHorse_Dark','PoseidonOrca','JetDragon','KingWhale'
])
const mutationTraits=['MutationPal_Babysitter','MutationPal_Mutant','MutationPal_Immortal','MutationPal_ExplosionResist','RideJumpCount_Increase2']
const inheritanceCakes=[
 {name:'蛋糕',effect:'普通配种，每批 1 枚。'},
 {name:'蘑菇蛋糕',bonus:true,effect:'每批 1 枚，潜力加成 1～5 点。'},
 {name:'蔬菜蛋糕',double:true,effect:'每批 2 枚，每枚分别计算。'},
 {name:'豪华蔬菜蛋糕',bonus:true,mutation:true,effect:'每批 1 枚，潜力加成 1～5 点，突变率提高约 2 个百分点。'},
 {name:'特制蛋糕',special:true,effect:'每批 1 枚，按从双亲被动中抽取最多 4 条估算。'}
]
const mutationPools=new WeakMap()
function mutationPool(engine){
 if(!mutationPools.has(engine)){
  const pool=engine.species.filter(id=>!inheritanceExcluded.has(id)&&!id.startsWith('Yakushima'))
   .map(id=>({id,power:engine.power(id),priority:engine.priority(id)})).sort((x,y)=>x.power-y.power)
  mutationPools.set(engine,pool)
 }
 return mutationPools.get(engine)
}

// https://gatgem.com/g/palworld/159
// Enumerate the integer interval instead of sampling random outcomes.
// Equal-distance ties use game priority, including low-priority variants.
function mutationTargets(engine,a,b){
 const x=engine.power(a),y=engine.power(b),pool=mutationPool(engine)
 if(!pool.length||!x||!y||[a,b].some(id=>engine.normalize(id)?.startsWith('Yakushima')))return []
 const lower=Math.min(x,y),width=Math.round(lower*.1)
 const min=Math.round(lower*.5)+Math.round(Math.abs(x-y)*.4)+1
 const hits=new Map()
 let i=0
 for(let rank=min;rank<min+width;rank++){
  while(i+1<pool.length){
   const gap=pool[i].power+pool[i+1].power-2*rank
   if(gap>0||(!gap&&pool[i].priority>pool[i+1].priority))break
   i++
  }
  hits.set(pool[i].id,(hits.get(pool[i].id)||0)+1)
 }
 return Array.from(hits,([id,weight])=>({id,chance:weight/width})).sort((x,y)=>y.chance-x.chance)
}

// https://palworld.gamevault.in/zh-hans/breeding/
// https://bloxodes.com/articles/palworld-radiant-mutated-eggs
// The special branch replaces a subset of the *mutated* eggs. Its threshold
// concerns the projected mutation species, not the normal offspring.
function mutationEstimate(engine,a,b,cake,ancient,gene){
 const targets=mutationTargets(engine,a,b)
 if(!targets.length)return null
 const chance=(1+(cake.mutation?2:0)+(gene?2:0))/100
 const eligible=targets.filter(t=>engine.power(t.id)<=140).reduce((n,t)=>n+t.chance,0)
 const radiant=ancient?chance*eligible*.60:0
 const plain=chance-radiant
 const ordinary=targets.map(t=>({id:t.id,chance:t.chance*chance*(ancient&&engine.power(t.id)<=140 ? .4 : 1)/plain}))
  .sort((x,y)=>y.chance-x.chance)
 return {chance,ordinary,plain,eligible,radiant,gold:radiant*5/(mutationPool(engine).length+5)}
}
function hatchAtLeastOnce(p,eggs){
 if(!p||eggs<=0)return 0
 if(p>=1)return 1
 // A large batch may round to exactly one in binary64. Keep the display
 // distinguishable from a guaranteed result.
 return Math.min(1-Number.EPSILON,-Math.expm1(eggs*Math.log1p(-p)))
}
const inheritanceUnique=list=>[...new Set(list.filter(id=>id&&id!=='None'))]
const inheritanceBound=id=>/^GYM_|_otomo$|Boss$|^WorldTreeDragon$/i.test(id)

// https://www.palmods.gg/tools/mutation
// Conditional on a regular hatch. Count only direct inheritance. Drawing
// duplicates, guessing fresh passives, or multiplying by IV or mutation rates
// would misstate the probability of the requested set.
function inheritedChance(pool,wanted,special){
 const n=pool.length,k=wanted.length
 if(!k)return 1
 if(k>4||wanted.some(id=>!pool.includes(id)))return 0
 const weights=special?[0,0,0,1]:[.4,.3,.2,.1]
 return Math.min(1,weights.reduce((sum,weight,i)=>{
  const drawn=Math.min(n,i+1)
  if(drawn<k)return sum
  let chance=weight
  for(let j=0;j<k;j++)chance*=(drawn-j)/(n-j)
  return sum+chance
 },0))
}

// Average over the possible first-generation subsets, conditional on keeping
// every trait required from that generation. All first-generation masks are
// equally likely only within a fixed draw size.
function inheritedRoute(pool,third,wanted,special){
 const required=wanted.filter(id=>!third.includes(id))
 const first=inheritedChance(pool,required,special)
 if(!first||pool.length>8)return {required,first,second:null}
 const weights=special?[0,0,0,1]:[.4,.3,.2,.1]
 let weighted=0,total=0
 for(let j=0;j<weights.length;j++){
  if(!weights[j])continue
  const n=Math.min(pool.length,j+1)
  let trials=0,passed=0,sum=0
  for(let mask=0;mask<2**pool.length;mask++){
   const subset=pool.filter((_,i)=>mask&(1<<i))
   if(subset.length!==n)continue
   trials++
   if(required.some(id=>!subset.includes(id)))continue
   passed++
   sum+=inheritedChance(inheritanceUnique([...subset,...third]),wanted,special)
  }
  weighted+=weights[j]*sum/trials
  total+=weights[j]*passed/trials
 }
 return {required,first,second:total?Math.min(1,weighted/total):null}
}

// The per-stat 30/30/40 model is a community estimate. It does not establish
// independence across stats, so no probability of three perfect IVs is shown.
function inheritanceIv(a,b,bonus){
 const asDist=v=>Number.isInteger(v)&&v>=0&&v<=100?Array.from({length:101},(_,i)=>Number(i===v)):Array.isArray(v)?v:null
 const x=asDist(a),y=asDist(b)
 if(!x||!y)return null
 const dist=Array(101).fill(0)
 for(let i=0;i<=100;i++){
  const weight=.3*(x[i]+y[i])+.4/101
  if(bonus)for(let plus=1;plus<=5;plus++)dist[Math.min(100,i+plus)]+=weight/5
  else dist[i]=weight
 }
 return dist
}
function inheritancePercent(chance){
 if(chance==null||!Number.isFinite(chance))return '—'
 if(chance<=0)return '0%'
 if(chance>=1)return '100%'
 if(chance>=.99995)return '＞99.99%'
 if(chance<.000001)return '＜0.0001%'
 return Number((chance*100).toFixed(chance<.001?4:2))+'%'
}

let inheritanceContext
const inheritedId=p=>typeof p==='string'?p:p.id
const inheritedName=p=>html(typeof p==='string'?speciesName(p):petName(p))
const inheritedList=ids=>ids.map(id=>html(trait(id).name)).join('、')
function inheritanceStage(a,b,baby,stage,cake,ancient,gene,eggs,needSex=''){
 const model=mutationEstimate(breeder,inheritedId(a),inheritedId(b),cake,ancient,gene)
 const male=breeder.male(baby)
 const sex=needSex?`需留${needSex==='M'?'公':'母'}帕鲁，常规子代中约 ${needSex==='M'?male:100-male}%`:`常规子代 · 公 ${male}% / 母 ${100-male}%`
 const header=`<div class="flex between"><b class="wrap">${stage}${inheritedName(a)} × ${inheritedName(b)} → ${inheritedName(baby)}</b><small>${sex}</small></div>`
 if(!model)return `<section class="row gap">${header}<small>联动组或未知亲本的突变规则尚未核实，暂不估算。</small></section>`
 const pct=inheritancePercent
 const {chance,ordinary,plain,eligible,radiant,gold}=model
 const many=p=>pct(hatchAtLeastOnce(p,eggs))
 const hint=!eligible?'这组亲本没有达到闪耀条件的突变候选。':!ancient?'切换至古代配种牧场后，可估算闪耀突变。':`闪耀突变中约 ${pct(gold/radiant)} 为皮皮鸡（金色），其余 ${mutationPool(breeder).length} 种各占约 ${pct(1/(mutationPool(breeder).length+5))}。`
 return `<section class="row gap">${header}
 <div class="metrics">
 <div><small>常规蛋</small><h2>${pct(1-chance)}</h2></div>
 <div><small>普通突变</small><h2 class="ink">${pct(plain)}</h2></div>
 <div><small>闪耀突变</small><h2 class="ink">${pct(radiant)}</h2></div>
 </div>
 <small>${eggs} 枚蛋中至少出现一次　任意突变 <b>${many(chance)}</b>　闪耀突变 <b>${many(radiant)}</b>${gold?`　皮皮鸡（金色）<b>${many(gold)}</b>`:''}</small>
 <details data-stage="${stage}"><summary>普通突变候选 ${ordinary.length} 种 · ${inheritedName(ordinary[0].id)} 占 ${pct(ordinary[0].chance)}</summary>
 <div class="flex between"><small>候选 · 配种力</small><small>普通突变占比　 /　 单枚总概率　 /　 ${eggs} 枚至少一次</small></div>
 ${ordinary.map(({id,chance:q})=>`<div class="flex between"><b>${inheritedName(id)} · ${breeder.power(id)}</b><small>${pct(q)}　 /　 ${pct(plain*q)}　 /　 ${many(plain*q)}</small></div>`).join('')}
 </details><small>${hint}</small></section>`
}
function inheritancePassiveSummary(ctx,wanted,cake){
 if(!ctx.owned)return ''
 if(!wanted.length)return '<small>勾选亲本的被动词条，即可估算常规子代直接继承的概率。</small>'
 const {pool,third,mid}=ctx
 const pct=inheritancePercent
 const {required,first,second}=inheritedRoute(pool,third,wanted,cake.special)
 const result=mid
  ?`<div>第一代需保留 <b>${inheritedList(required)||'任意词条'}</b>　${required.length?pct(first):'无需筛选词条'}</div>
    <div>保留后，第二代同时继承所选词条 <b class="ink">${pct(second)}</b></div>`
  :`<div>常规子代同时继承所选 ${wanted.length} 条被动 <b class="ink">${pct(first)}</b></div>`
 return `<div class="row gap">${result}<small>${cake.special?'按随机抽取最多 4 条估算。':'按抽取 1～4 条的机会依次为 40%、30%、20%、10% 估算。'}双亲相同词条合并，抽取数最多等于可选条数。忽略新随机词条与特殊限制，性别和突变另算。</small></div>`
}
function inheritanceIvSummary({a,b,c,mid,owned},cake){
 if(!owned)return ''
 const high=dist=>dist?inheritancePercent(dist.slice(90).reduce((sum,v)=>sum+v,0)):'—'
 return `<details data-stage="iv"><summary>常规蛋 · 个体值达到 90 的机会</summary>
 <div class="metrics">${[['hp','生命'],['attack','攻击'],['defense','防御']].map(([id,name])=>{
  const first=inheritanceIv(a[id],b[id],cake.bonus)
  return `<div><strong>${name}</strong><small>　${html(a[id])} × ${html(b[id])}${mid?' → × '+html(c[id]):''}</small>
   <div>${mid?'第一代 ':''}${high(first)}</div>${mid?`<div>第二代 ${high(inheritanceIv(first,c[id],cake.bonus))}</div>`:''}</div>`
 }).join('')}</div>
 <small>每项按父母各 30%、0～100 随机 40% 估算。${cake.bonus?'蛋糕加成按 1～5 点等可能、最高 100 计算。':''}缺失或超出范围的数值显示为「—」。</small></details>`
}
function inheritanceActiveSummary({a,b,c,mid,owned}){
 if(!owned)return ''
 const moves=p=>inheritanceUnique(p.actives||[]).map(id=>html(moveName(id))+(/^(Unique_|Partner_|Weapon_Use)/i.test(id)?'（特殊）':'')).join('、')||'未装备或未读取'
 return `<details><summary>主动技能来源 · 当前装备</summary>
 ${[a,b,...(mid?[c]:[])].map((p,i)=>`<div class="wrap"><b>${i===2?'第二代配偶 · ':''}${inheritedName(p)}</b>　${moves(p)}</div>`).join('')}
 <small>这里只列出亲本当前装备的技能。专属技能、子代适配与实际传承由游戏判定。</small></details>`
}
function inheritanceStats(ctx,wanted,cake,ancient,gene,batches){
 const {a,b,c,target,mid}=ctx
 const eggs=batches*(cake.double?2:1)
 const first=inheritanceStage(a,b,mid||target,mid?'第一代 · ':'',cake,ancient,gene,eggs,mid?(c.sex==='M'?'F':'M'):'')
 const second=mid?inheritanceStage(...(c.sex==='M'?[c,mid]:[mid,c]),target,'第二代 · ',cake,ancient,gene,eggs):''
 return `<small>${cake.effect} ${mid?'两代分别按相同设置计算。':''}</small>
 ${inheritancePassiveSummary(ctx,wanted,cake)}${first}${second}${inheritanceIvSummary(ctx,cake)}`
}
function inheritancePanel(a,b,target,traits=[],mid,c){
 const owned=typeof a!=='string'&&typeof b!=='string'&&(!mid||typeof c==='object'&&c!=null)
 const parents=owned?[a,b,...(mid?[c]:[])]:[]
 const names=new Map(Object.keys(db.passives||{}).map(id=>[id.toLowerCase(),id]))
 const canonical=id=>names.get(id.toLowerCase())||id
 const skills=parents.map(p=>inheritanceUnique(p.passives||[]).map(canonical))
 const all=inheritanceUnique(skills.flat())
 const eligible=id=>!inheritanceBound(id)&&names.has(id.toLowerCase())
 const available=all.filter(eligible),excluded=all.filter(id=>!eligible(id))
 const pool=inheritanceUnique(skills.slice(0,2).flat()).filter(eligible)
 const third=inheritanceUnique(skills[2]||[]).filter(eligible)
 const selectedIds=traits.map(canonical)
 const wanted=available.filter(id=>selectedIds.includes(id)).slice(0,4)
 inheritanceContext={a,b,mid,c,target,pool,third,owned}
 const choices=available.map(id=>{
  const sources=skills.flatMap((ids,i)=>ids.includes(id)?[['公','母','第二代配偶'][i]]:[])
  const selected=wanted.includes(id)
  return `<label title="${html(trait(id).effect)}"><input type="checkbox" name="inheritTrait" value="${html(id)}"${selected?' checked':wanted.length===4?' disabled':''}> ${html(trait(id).name)} <small>${sources.join(' / ')}</small></label>`
 }).join('')
 return `<div class="gap" id="inheritancePlan">
 <small>社区模型估算，供配种规划参考。按每枚蛋独立计算，实际结果由游戏随机决定。</small>
 <div class="flex between"><label>蛋糕 <select id="inheritanceCake">${inheritanceCakes.map((cake,i)=>`<option value="${i}">${cake.name}</option>`).join('')}</select></label>
 <select id="inheritanceFacility" aria-label="牧场"><option value="normal">配种牧场</option><option value="ancient">古代配种牧场</option></select>
 <label>批数 <input type="number" min="1" max="10000" step="1" id="inheritanceBatches" value="10"></label></div>
 <label><input type="checkbox" id="inheritanceGene"> 据点已启用「基因改造」 <small>突变率提高约 2 个百分点，不叠加</small></label>
 ${owned?`<div class="divider"><b>目标被动 · 最多选 4 条</b>${choices?`<div class="job-grid">${choices}</div>`:'<small>　没有可计算的亲本词条</small>'}
 ${excluded.length?`<small>未计入专属或未知词条　${inheritedList(excluded)}</small>`:''}</div>`:'<small>如需分析被动遗传、主动技能与个体值，请在配方列表选择自己的亲本。</small>'}
 <div class="gap" id="inheritanceStats">${inheritanceStats(inheritanceContext,wanted,inheritanceCakes[0],false,false,10)}</div>
 ${inheritanceActiveSummary(inheritanceContext)}
 <details><summary>突变词条与特殊外观</summary>
 <p>普通突变常见首领体型、两星与 90～100 个体值。闪耀突变可出现满个体值。以下为突变相关词条，具体组合以孵化为准。</p>
 ${mutationTraits.map(id=>`<div><b>${html(trait(id).name)}</b>　<small>${html(trait(id).effect)}</small></div>`).join('')}
 <p>常规配方中，皮皮鸡（金色）和叶泥泥（花朵）按原种计算。首领、稀有光效和特殊外观不能仅凭亲本或被动词条推断。</p></details>
 <details><summary>突变估算方法</summary>
 <p>单枚基础突变率按 1% 估算。根据双亲配种力和差值枚举随机区间，选取配种力最近的突变候选。古代配种牧场中，配种力不高于 140 的候选按 60% 转为闪耀突变，余下才计入普通突变。各类蛋的单枚概率合计为 100%，不同类别可能孵出同种帕鲁。</p>
 <small>游戏数据与社区计算资料（Gatgem、GameVault、Bloxodes、PalMods）可能随版本更新。多代路线的第二代以已取得所需第一代为前提。</small></details>
 </div>`
}
if(typeof document!=='undefined')document.addEventListener('input',e=>{
 const root=e.target.closest('#inheritancePlan')
 if(!root||!inheritanceContext)return
 const traits=[...root.querySelectorAll('[name="inheritTrait"]')]
 const wanted=traits.filter(node=>node.checked).map(node=>node.value)
 for(const node of traits)node.disabled=!node.checked&&wanted.length>=4
 const stats=root.querySelector('#inheritanceStats')
 const batches=root.querySelector('#inheritanceBatches').valueAsNumber
 if(!Number.isInteger(batches)||batches<1||batches>10000){
  stats.innerHTML='<small role="alert">请输入 1～10000 之间的整数批数。</small>'
  return
 }
 const open=new Set([...stats.querySelectorAll('details[open]')].map(node=>node.dataset.stage))
 const cake=inheritanceCakes[root.querySelector('#inheritanceCake').value]
 const ancient=root.querySelector('#inheritanceFacility').value==='ancient'
 const gene=root.querySelector('#inheritanceGene').checked
 stats.innerHTML=inheritanceStats(inheritanceContext,wanted,cake,ancient,gene,batches)
 for(const node of stats.querySelectorAll('details'))node.open=open.has(node.dataset.stage)
})
if(typeof module!=='undefined'&&module.exports)module.exports={mutationTargets,mutationEstimate,mutationPool,inheritanceCakes,inheritancePercent,inheritedRoute,inheritedChance,inheritanceIv,hatchAtLeastOnce,inheritancePanel,mutationTraits}
