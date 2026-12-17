'use strict'
const assert=require('node:assert/strict')
const {createBreeder}=require('../web/breeding.js')
const {pals,items}=require('../palworkshop/catalog.json')
const passives=require('../palworkshop/passives.json')
const data=require('../palworkshop/breeding.json')
const b=createBreeder(pals,data)
let input
global.document={addEventListener(event,fn){if(event==='input')input=fn}}
const {mutationTargets,mutationEstimate,mutationPool,inheritanceCakes,inheritancePercent,
 inheritedRoute,inheritedChance,inheritanceIv,hatchAtLeastOnce,inheritancePanel,mutationTraits}=require('../web/inheritance.js')
const close=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-11,`${actual} ≠ ${expected}`)
const sum=values=>values.reduce((t,p)=>t+p,0)
const [cake,,vegetable,deluxe,special]=inheritanceCakes
assert.deepEqual(inheritanceCakes.map(c=>c.name),['Cake','Cake02','Cake03','Cake04','Cake05'].map(id=>items[id].name))
assert.ok(vegetable.double&&deluxe.bonus&&special.special)
assert.ok(mutationTraits.every(id=>passives[id]?.name&&passives[id]?.effect))

const pool=mutationPool(b)
assert.equal(pool.length,260)
assert.ok(pool.every(({id,power,priority},i)=>pals[id]&&power>0&&power%10===0&&
 (!i||pool[i-1].power<power)&&priority===data.rows[id].priority))
for(const id of ['__proto__',null,'YakushimaMonster001','WorldTreeDragon']){
 assert.deepEqual(mutationTargets(b,id,id),[])
 assert.equal(mutationEstimate(b,id,id,cake,true,true),null)
}
assert.deepEqual(mutationTargets(b,'BOSS_BlackGriffon','ChickenPal_Gold'),mutationTargets(b,'ChickenPal','BlackGriffon'))
assert.deepEqual(mutationTargets(b,'BlueSkyDragon','MoonQueen'),[{id:'GhostDragon_Fire',chance:1}])
assert.deepEqual(mutationTargets(b,'BlueSkyDragon','KingBahamut'),[{id:'Umihebi_Fire',chance:1}])
assert.deepEqual(mutationTargets(b,'GhostDragon','GhostDragon'),[
 {id:'Umihebi_Fire',chance:26/30},{id:'GhostDragon_Fire',chance:4/30}
])
// Of ranks 1151–1380, 1215 and 1225 both prefer the neighboring species.
// BlueDragon_Ice therefore wins 1216–1224, despite having a unique power.
assert.equal(b.priority('BOSS_BlueDragon_Ice'),578)
assert.equal(b.priority('constructor'),null)
const tie=mutationTargets(b,'BluePlatypus_Fire','BluePlatypus_Fire')
close(tie.find(t=>t.id==='BlueDragon_Ice').chance,9/230)
close(tie.find(t=>t.id==='SkyDragon').chance,11/230)
const dome='DomeArmorDragon'
const normal=mutationEstimate(b,dome,dome,cake,false,false)
close(normal.chance,.01)
close(normal.plain,.01)
close(normal.radiant,0)
const ancient=mutationEstimate(b,dome,dome,deluxe,true,true)
close(ancient.chance,.05)
close(ancient.plain,.02)
close(ancient.radiant,.03)
close(ancient.gold,.03*5/265)
const mixed=mutationEstimate(b,'GhostDragon','GhostDragon',cake,true,false)
close(mixed.radiant,.01*4/30*.6)
close(mixed.ordinary[0].chance*mixed.plain,.01*26/30)
close(mixed.ordinary[1].chance*mixed.plain,.01*4/30*.4)

let checked=0
for(const a of b.species)for(const z of b.species){
 const model=mutationEstimate(b,a,z,deluxe,true,true)
 if(a.startsWith('Yakushima')||z.startsWith('Yakushima')){assert.equal(model,null);continue}
 checked++
 close(model.plain+model.radiant,.05)
 close(sum(model.ordinary.map(t=>t.chance)),1)
 assert.ok(model.ordinary.every((t,i,arr)=>t.chance>0&&(!i||arr[i-1].chance>=t.chance)))
 assert.ok(model.gold>=0&&model.gold<=model.radiant&&model.radiant<=.03+1e-12)
}
assert.equal(checked,287**2)

const targets=['a','b','c','d']
const extras=[...targets,'e','f','g','h']
close(inheritedChance(targets,targets,false),.1)
close(inheritedChance(targets,targets,true),1)
close(inheritedChance(extras,targets,false),.1/70)
close(inheritedChance(extras,targets,true),1/70)
close(inheritedChance([],[],false),1)
close(inheritedChance([],targets,true),0)
close(inheritedChance(targets,['z'],true),0)
const route=inheritedRoute(['a','b'],['c','d'],targets,false)
assert.deepEqual(route.required,['a','b'])
close(route.first,.6)
close(route.second,.1)
const extra=inheritedRoute(targets,['d','e'],['a','d','e'],true)
close(extra.first,1)
close(extra.second,2/5)
assert.equal(inheritedRoute([],[],targets,false).second,null)
close(inheritedRoute([],['b'],['b'],false).second,1)
for(const bonus of [true,false])for(const x of [0,5,90,100]){
 const dist=inheritanceIv(x,100,bonus)
 close(sum(dist),1)
 close(sum(inheritanceIv(dist,50,bonus)),1)
}
close(inheritanceIv(100,100,false)[100],.6+.4/101)
close(inheritanceIv(100,100,true)[100],.6+.4*4/101)
close(sum(inheritanceIv(0,0,false).slice(90)),.4*11/101)
for(const bad of [101,-1,null,undefined,'100',1.1])assert.equal(inheritanceIv(bad,100,true),null)
close(hatchAtLeastOnce(.01,100),1-.99**100)
close(hatchAtLeastOnce(0,300),0)
close(hatchAtLeastOnce(1,300),1)
assert.equal(inheritancePercent(hatchAtLeastOnce(.05,10000)),'＞99.99%')
assert.equal(inheritancePercent(null),'—')
assert.equal(inheritancePercent(.999999),'＞99.99%')

// Render both recipe and save-backed modes, then exercise the dialog inputs.
global.breeder=b
global.db={passives}
global.speciesName=id=>pals[id].name
global.petName=p=>p.nick||pals[p.id].name
global.trait=id=>passives[id]||{name:id}
global.moveName=id=>id
global.html=s=>String(s).replaceAll('<','&lt;').replaceAll('"','&quot;')
assert.match(inheritancePanel('YakushimaMonster001','YakushimaMonster001','YakushimaMonster001'),/暂不估算/)
assert.match(inheritancePanel(dome,dome,dome),/磐甲龙/)
const dad={id:dome,sex:'M',nick:'<img>',hp:90,attack:70,defense:80,passives:['None','Legend','SnowBoss'],actives:['Unique_<test>']}
const mom={...dad,sex:'F',nick:'',passives:['legend','Witch']}
const other={...dad,nick:'',passives:['Invader']}
const output=inheritancePanel(dad,mom,dome,['Legend','Witch','Invader'],dome,other)
assert.match(output,/第一代需保留/)
assert.match(output,/第二代同时继承/)
assert.match(output,/公 \/ 母/)
assert.match(output,/需留母帕鲁/)
assert.match(output,/特殊/)
assert.match(output,/基因改造/)
assert.ok(!output.includes('<img>')&&!output.includes('<test>'))
assert.equal((output.match(/name="inheritTrait"/g)||[]).length,3)
const stats={innerHTML:'',querySelectorAll:()=>[]}
const nodes={
 '#inheritanceStats':stats,
 '#inheritanceBatches':{valueAsNumber:10},
 '#inheritanceFacility':{value:'ancient'},
 '#inheritanceCake':{value:'2'},
 '#inheritanceGene':{checked:true}
}
const boxes=targets.map(value=>({value,checked:true})).concat({value:'e',checked:false})
const root={querySelector:s=>nodes[s],querySelectorAll:()=>boxes}
const change=()=>input({target:{closest:()=>root}})
change()
assert.ok(boxes[4].disabled)
assert.match(stats.innerHTML,/20 枚蛋/)
assert.match(stats.innerHTML,/1.8%/)
assert.match(stats.innerHTML,/皮皮鸡（金色）/)
boxes[1].checked=false
nodes['#inheritanceBatches'].valueAsNumber=NaN
change()
assert.ok(!boxes[4].disabled)
assert.match(stats.innerHTML,/请输入/)
console.log(`遗传与突变估算通过。${checked} 组公母、${pool.length} 种候选、两代被动与个体值、交互输入均已核对。`)
