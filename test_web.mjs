import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compare, choose, clock, minute, preset, run, connection } from './docs/matinee.js'
const data = JSON.parse(readFileSync(new URL('./docs/data/festival.json', import.meta.url)))
const { films, routes, wishes } = data.catalogue
const byRoute = (id) => preset(routes.find((r) => r.code === id))

test('all 96 agents replay the exact tool, gate, model and stop sequence', () => {
  const rows = routes.flatMap((r) =>
    Object.keys(wishes).flatMap((key) => compare(data, preset(r), key).results),
  )
  assert.equal(rows.length, 96)
  for (const policy of ['propose', 'filter']) {
    let group = rows.filter((r) => r.policy === policy)
    assert.equal(group.length, 48)
    let m = data.metrics[policy]
    assert.equal(
      group.reduce((v, r) => v + r.calls, 0),
      m.chats,
    )
    assert.equal(
      group.reduce((v, r) => v + r.tokens, 0),
      m.input + m.output,
    )
    assert.equal(group.filter((r) => r.film).length, m.issued)
  }
  assert.equal(new Set(rows.map((r) => r.record.trace)).size, 96)
})
test('every two-to-six film shortlist in each cyclic order has six score rows', () => {
  const menus = new Set()
  for (let i = 0; i < 6; i++)
    for (let bits = 1; bits < 64; bits++) {
      const pool = films.map((_, j) => films[(i + j) % 6]).filter((_, j) => (1 << j) & bits)
      if (pool.length < 2) continue
      menus.add(pool.map((f) => f.code).join(' '))
      for (let key of Object.keys(wishes)) {
        const picked = choose(data, key, pool)
        assert(pool.some((f) => f.code === picked.code))
        assert(picked.values.every(Number.isFinite))
        assert(picked.input >= 1)
      }
    }
  assert.equal(menus.size, 186)
})
test('passing midnight and equality on both boundaries', () => {
  const film = films.find((f) => f.code === 'signal'),
    route = byRoute('edge')
  assert.equal(clock(minute(film.start)), '00:09')
  assert.equal(clock(route.end), '23:43')
  for (let delta of [-1, 0, 1]) {
    const verdict = connection({ ...route, deadline: 91 + delta, end: -6 - delta }, film)
    assert.equal(verdict.door_slack, delta)
    assert.equal(verdict.bus_slack, delta)
    assert.equal(verdict.ok, delta >= 0)
  }
  assert.throws(() => minute('2026-12-20T24:05'))
})
test('one minute turns the only valid option into none without a model call', () => {
  let route = byRoute('edge')
  const before = compare(data, route, 'food')
  assert.equal(before.results[1].film, 'signal')
  assert.equal(before.results[1].calls, 0)
  const after = compare(data, { ...route, deadline: 90 }, 'food')
  assert(!after.recorded)
  assert.equal(after.results[1].film, null)
  assert.equal(after.results[1].stop, 'empty')
  assert.equal(after.results[1].calls, 0)
})
test('custom routes stay safe, even when a second proposal fails', () => {
  for (let end = -35; end <= -1; end += 2)
    for (let deadline = 65; deadline <= 140; deadline += 3)
      for (let margin of [0, 3, 8, 15])
        for (let step_free of [false, true])
          for (let captions of [false, true]) {
            let route = { code: 'early', end, deadline, margin, step_free, captions }
            let valid = films.filter(
              (f) =>
                (!captions || f.captions) &&
                (!step_free || f.accessible != null) &&
                end + (step_free ? f.accessible : f.walk) + margin <= minute(f.start) &&
                deadline >= minute(f.start) + f.length + f.to_bus,
            )
            for (let wish of Object.keys(wishes))
              for (let policy of ['propose', 'filter']) {
                const x = run(data, route, wish, policy)
                if (x.film) assert(valid.some((f) => f.code === x.film))
                if (policy === 'filter') {
                  assert.equal(x.calls, valid.length > 1 ? 1 : 0)
                  assert.equal(!!x.film, valid.length > 0)
                } else assert(x.calls <= 2)
              }
          }
})
test('wrong answers in a recorded run fail closed', () => {
  let key = 'quiet-island'
  const altered = {
    ...data,
    rows: data.rows.map((r) => (r.case === key ? { ...r, film: 'wrong' } : r)),
  }
  assert.throws(() => compare(altered, byRoute('quiet'), 'island'), /no longer matches/)
})
