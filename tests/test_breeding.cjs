'use strict'
const assert = require('node:assert/strict')
const {createBreeder} = require('../web/breeding.js')
const {pals} = require('../palworkshop/catalog.json')
const data = require('../palworkshop/breeding.json')
const b = createBreeder(pals, data)

assert.equal(b.species.length, 298)
assert.equal(data.special.length, 144)
assert.equal(b.power('BOSS_BlackGriffon'), 550)
assert.equal(b.male('LilyQueen'), 30)
assert.equal(b.sex('BlackGriffon'), 'both')
assert.equal(b.normalize('boss_sheepball'), 'SheepBall')
assert.equal(b.normalize('ChickenPal_Gold'), 'ChickenPal')
assert.equal(b.normalize('PlantSlime_Flower'), 'PlantSlime')
for (const id of ['WorldTreeDragon', 'constructor', '__proto__', null, '']) {
  assert.equal(b.child(id, 'Anubis'), null)
  assert.equal(b.power(id), null)
  assert.equal(b.sex(id), 'none')
  assert.deepEqual(b.parents(id), [])
}

// 分别覆盖普通平均、同距离、跳过特殊子代、同种、联动限制和 1.1 新增组合。
assert.equal(b.child('SheepBall', 'Ganesha'), 'CuteFox')
assert.equal(b.child('ChickenPal', 'SheepBall'), 'Ganesha')
assert.equal(b.child('Anubis', 'ThunderBird'), 'LazyDragon')
assert.equal(b.child('BOSS_JetDragon', 'SheepBall'), 'Ronin')
assert.equal(b.child('BOSS_JetDragon', 'JetDragon'), 'JetDragon')
assert.deepEqual(b.parents('JetDragon'), [['JetDragon', 'JetDragon']])
assert.equal(b.child('YakushimaMonster001', 'YakushimaMonster001_Blue'), 'YakushimaMonster001_Blue')
assert.equal(b.child('YakushimaMonster001', 'Anubis'), null)
assert.equal(b.child('ThunderBird', 'GrassPanda'), 'ElecPanda')
assert.equal(b.child('GhostBeast', 'WhiteShieldDragon'), 'BlackGriffon')
assert.equal(b.child('BOSS_CatMage', 'FoxMage'), 'FoxMage_Dark')
assert.equal(b.child('FoxMage', 'CatMage'), 'CatMage_Fire')
assert.deepEqual(b.parents('CatMage_Fire').filter(([a,b]) => a !== b), [['FoxMage', 'CatMage']])

for (const [a, z, baby, directed = false] of data.special) {
  assert.equal(b.child(a, z), baby)
  assert.equal(b.ordered(a, z), directed)
  if (!directed) assert.equal(b.child(z, a), baby)
  assert.ok(data.rows[baby].exclusive)
}

// 所有正查和反查结果一一对应。只有性别影响子代时才允许同一对亲本列两次。
const index = new Map()
for (const baby of b.species) {
  assert.ok(pals[baby].name)
  assert.ok(b.male(baby) > 0 && b.male(baby) < 100 && b.power(baby) > 0)
  for (const [a, z] of b.parents(baby)) {
    assert.equal(b.child(a, z), baby)
    const key = `${a}/${z}`
    assert.ok(!index.has(key))
    index.set(key, baby)
    if (!b.ordered(a,z)) index.set(`${z}/${a}`, baby)
  }
}
assert.equal(index.size, 287 ** 2 + 11 ** 2)
for (const a of b.species) {
  for (const z of b.species) {
    const baby = b.child(a, z)
    assert.equal(baby, index.get(`${a}/${z}`) ?? null)
    assert.equal(b.ordered(a, z), baby !== b.child(z, a))
  }
}
console.log(`配种数据校验通过，${b.species.length} 种亲本，${index.size} 个有效公母组合。`)
