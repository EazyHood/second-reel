// No network or DOM here. The six films and all possible tag logits live in
// data/festival.json. Clock arithmetic is integral minutes from local midnight.
export function minute(iso) {
  const match = /^2026-12-(19|20)T([0-9]{2}):([0-9]{2})$/.exec(iso)
  if (!match || +match[2] > 23 || +match[3] > 59) throw new Error('Outside the festival')
  return (+match[1] - 20) * 1440 + +match[2] * 60 + +match[3]
}
export const clock = (t) =>
  [Math.floor(((t + 1440) % 1440) / 60), (t + 1440) % 60]
    .map((n) => String(n).padStart(2, '0'))
    .join(':')
export function connection(route, film) {
  const walk = route.step_free ? film.accessible : film.walk
  const door_slack = walk == null ? null : minute(film.start) - route.end - walk - route.margin
  const bus_slack = route.deadline - minute(film.start) - film.length - film.to_bus
  const reasons = []
  if (walk == null) reasons.push('stairs')
  if (route.captions && !film.captions) reasons.push('captions')
  if (door_slack != null && door_slack < 0) reasons.push('doors')
  if (bus_slack < 0) reasons.push('bus')
  return { code: film.code, walk, door_slack, bus_slack, reasons, ok: !reasons.length }
}
export const preset = (r) => ({ ...r, end: minute(r.end), deadline: minute(r.deadline) })
export const same = (a, b) =>
  ['code', 'end', 'deadline', 'step_free', 'captions', 'margin'].every((k) => a[k] === b[k])
export function setup(catalogue, route, wish) {
  const i = catalogue.routes.findIndex((r) => r.code === route.code)
  const j = Object.keys(catalogue.wishes).indexOf(wish)
  if (i < 0 || j < 0) throw new Error('Unknown visitor')
  const order = catalogue.films
  // A deterministic rotation was part of the original benchmark.
  const k = (5 * i + 2 * j) % order.length
  return [...order.slice(k), ...order.slice(0, k)]
}
export function choose(data, wish, choices) {
  const key = choices.map((f) => data.catalogue.films.indexOf(f)).join('')
  const entry = data.logits[wish][key]
  if (!entry || entry.length !== choices.length + 1) throw new Error('Unknown shortlist')
  const [input, ...values] = entry
  const film = choices[values.indexOf(Math.max(...values))]
  return {
    op: 'chat',
    code: film.code,
    input,
    output: 1,
    options: choices.map((f) => f.code),
    values,
  }
}
export function run(data, route, wish, policy) {
  if (!['filter', 'propose'].includes(policy)) throw new Error('Unknown policy')
  const cat = data.catalogue
  let pool = setup(cat, route, wish)
  const steps = [{ op: 'read_programme', options: pool.map((f) => f.code) }]
  let calls = 0,
    tokens = 0,
    film = null
  if (policy === 'filter') {
    const examined = pool.map((f) => connection(route, f))
    pool = pool.filter((_, i) => examined[i].ok)
    steps.push({ op: 'find_connections', options: pool.map((f) => f.code), examined })
  }
  while (pool.length && calls < 2) {
    let pick = pool[0]
    if (pool.length > 1) {
      const reply = choose(data, wish, pool)
      pick = pool.find((f) => f.code === reply.code)
      steps.push(reply)
      tokens += reply.input + reply.output
      calls++
    }
    const verdict = connection(route, pick)
    steps.push({ op: 'check_connection', ...verdict })
    if (verdict.ok) {
      film = pick.code
      break
    }
    pool = pool.filter((f) => f !== pick)
  }
  return {
    policy,
    case: route.code + '-' + wish,
    film,
    calls,
    tokens,
    steps,
    stop: film ? 'ticket' : pool.length ? 'budget' : 'empty',
  }
}
export function compare(data, route, wish) {
  const presetRoute = data.catalogue.routes.find((r) => r.code === route.code)
  const recorded = same(route, preset(presetRoute))
  const films = data.catalogue.films
  const results = ['propose', 'filter'].map((policy) => {
    const item = run(data, route, wish, policy)
    if (recorded) {
      const row = data.rows.find((r) => r.case === item.case && r.policy === policy)
      if (
        !row ||
        row.stop !== item.stop ||
        row.film !== item.film ||
        row.steps.length !== item.steps.length ||
        row.steps.some((s, i) =>
          Object.keys(s).some(
            (k) => k !== 'ms' && JSON.stringify(s[k]) !== JSON.stringify(item.steps[i][k]),
          ),
        )
      ) {
        throw new Error('The replay no longer matches its trace')
      }
      item.record = row
    }
    return item
  })
  return { results, recorded, checks: films.map((f) => connection(route, f)) }
}
