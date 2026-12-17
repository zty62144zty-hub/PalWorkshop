'use strict'

// 只预测常规蛋。金色皮皮鸡与花朵叶泥泥共用原种的配种编号，不推算外观和突变。
function createBreeder(speciesDb, breedingData) {
  const {rows, aliases, special} = breedingData
  const species = Object.keys(rows).filter(id => Object.hasOwn(speciesDb, id))
  const names = new Map(species.map(id => [id.toLowerCase(), id]))
  for (const [alias, id] of Object.entries(aliases)) {
    if (names.has(id.toLowerCase())) names.set(alias.toLowerCase(), id)
  }
  const normalize = id => names.get(String(id).replace(/^BOSS_/i, '').toLowerCase()) ?? null
  const male = id => rows[normalize(id)]?.male ?? null
  const power = id => rows[normalize(id)]?.power ?? null
  function sex(id) {
    const value = male(id)
    return value == null ? 'none' : value === 100 ? 'M' : value === 0 ? 'F' : 'both'
  }

  // 配方的第四列为 true 时第一位必须是公，第二位必须是母。
  const fixed = new Map()
  const directed = new Set()
  const key = (a, b) => `${a}/${b}`
  for (const [a, b, baby, ordered] of special) {
    fixed.set(key(a, b), baby)
    if (ordered) {
      directed.add(key(a, b))
      directed.add(key(b, a))
    } else {
      fixed.set(key(b, a), baby)
    }
  }
  const ordered = (a, b) => directed.has(key(normalize(a), normalize(b)))

  // 普通池排除 IgnoreCombi 标记及所有固定配方的子代。距离相同，优先级高的胜出。
  const pool = Object.keys(rows).filter(id => !rows[id].exclusive)
  const nearest = new Map()
  function ordinary(midpoint) {
    if (nearest.has(midpoint)) return nearest.get(midpoint)
    let best = null, distance = Infinity
    for (const id of pool) {
      const delta = Math.abs(rows[id].power - midpoint)
      if (delta < distance || (delta === distance && rows[id].priority > rows[best].priority)) {
        best = id
        distance = delta
      }
    }
    nearest.set(midpoint, best)
    return best
  }

  function result(a, b) {
    const father = rows[a], mother = rows[b]
    if (!father || !mother || father.group !== mother.group || father.male === 0 || mother.male === 100) return null
    if (a === b) return a
    const recipe = fixed.get(key(a, b))
    if (recipe) return recipe
    if (father.group) return null // 泰拉瑞亚联动帕鲁仅在组内按固定配方组合
    return ordinary(Math.floor((father.power + mother.power + 1) / 2))
  }
  function child(a, b) {
    return normalize(result(normalize(a), normalize(b)))
  }

  // 第一次反查时建立索引。可对调性别且结果相同的配方只列一次。
  let reverse
  function parents(id) {
    const target = normalize(id)
    if (!target) return []
    if (!reverse) {
      reverse = new Map(species.map(id => [id, []]))
      for (let i = 0; i < species.length; ++i) {
        for (let j = i; j < species.length; ++j) {
          const a = species[i], b = species[j]
          const first = result(a, b)
          reverse.get(first)?.push([a, b])
          if (a !== b) {
            const second = result(b, a)
            if (first !== second) reverse.get(second)?.push([b, a])
          }
        }
      }
    }
    return reverse.get(target)
  }
  return {species, normalize, power, priority:id=>rows[normalize(id)]?.priority??null, male, sex, ordered, child, parents}
}

if (typeof module !== 'undefined' && module.exports) module.exports = {createBreeder}
