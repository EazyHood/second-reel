import { compare, clock, minute, preset } from './matinee.js'
const $ = (id) => document.getElementById(id)
const routeNames = {
  quiet: 'Captions after 23:42',
  early: 'All screens open',
  late: 'Step-free at 23:42',
  lift: 'Lift to Cobalt',
  bus: 'The 01:15 bus',
  empty: 'Nothing fits',
  edge: 'Last possible minute',
  extra: 'Ten minutes early',
}
const wishes = {
  island: 'A mystery on an island',
  food: 'A midnight kitchen comedy',
  music: 'A live music documentary',
  radio: 'A radio mystery',
  sleep: 'An animated space comedy',
  wild: 'A wildlife documentary',
}
const reasons = { stairs: 'stairs only', captions: 'no captions' }
const alt = {
  signal: 'A lighthouse beams into a red sun',
  blue: 'A trumpet silhouetted against the moon',
  orbit: 'An astronaut asleep in a hammock between two stars',
  tide: 'Two swimmers heading for an island',
  soup: 'Rival chefs at a single burner',
  birds: 'A night owl on a golden moon',
}
const limits = { end: [-35, -1], deadline: [65, 140] }
const two = (n) => String(n).padStart(2, '0')
const gap = (t, kind) =>
  t === 0
    ? 'Just in time for ' + kind
    : Math.abs(t) + ' min ' + (t < 0 ? 'late for ' : 'before ') + kind
const note = (d) =>
  d.reasons
    .map(
      (k) =>
        reasons[k] ||
        (k === 'doors'
          ? -d.door_slack + ' min late at the door'
          : -d.bus_slack + ' min late for the bus'),
    )
    .join(', ')
function timebox(d) {
  return [
    d.door_slack === 0 ? 'At doors close' : d.door_slack + ' min to spare',
    d.bus_slack === 0 ? 'At bus departure' : d.bus_slack + ' min before bus',
  ]
}
function open(id) {
  $(id).scrollIntoView({ block: 'start' })
  if (location.hash !== '#' + id) history.replaceState(null, '', '#' + id)
}
function init(data) {
  const cat = data.catalogue
  const getRoute = (k) => preset(cat.routes.find((r) => r.code === k))
  const film = (k) => cat.films.find((f) => f.code === k)
  const name = (k) => film(k).name
  let route = getRoute('quiet'),
    wish = 'island',
    last = null,
    challenge = false,
    current
  for (const [k, v] of Object.entries(wishes)) $('wish').add(new Option(v, k))
  for (const [k, v] of Object.entries(routeNames)) $('route').add(new Option(v, k))
  const custom = new Option('Custom trip', 'custom')
  custom.disabled = true
  $('route').add(custom)
  const tiles = cat.films.map((f) => {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.innerHTML =
      '<img width="320" height="480" loading="lazy" src="prints/' +
      f.code +
      '.webp" alt=""><small>' +
      clock(minute(f.start)) +
      ' · ' +
      f.length +
      ' min</small><b>' +
      f.name +
      '</b><span></span>'
    btn.addEventListener('click', () => show(f))
    $('posters').appendChild(btn)
    return btn.lastChild
  })
  function show(f) {
    const d = current.checks.find((i) => i.code === f.code)
    const start = minute(f.start),
      end = start + f.length
    const facts = [
      ['Screens at', clock(start) + ' · ' + f.room],
      [
        route.step_free ? 'Step-free walk' : 'Walk',
        d.walk == null ? 'Unavailable' : d.walk + ' min',
      ],
      ['Arrival', d.walk == null ? 'No route' : clock(route.end + d.walk)],
      ['Doors close', clock(start - route.margin)],
      ['Captions', f.captions ? 'Available' : 'Unavailable'],
      ['Film ends', clock(end)],
      ['Exit to stop', f.to_bus + ' min'],
      ['At the stop', clock(end + f.to_bus) + ' for ' + clock(route.deadline)],
    ]
    $('more').innerHTML =
      '<img alt="' +
      alt[f.code] +
      '" src="prints/' +
      f.code +
      '.webp"><div><p class="eyebrow">' +
      f.room +
      ' / ' +
      f.length +
      ' min</p><h3 id="title">' +
      f.name +
      '</h3><p class="description">' +
      f.pitch +
      '</p><dl>' +
      facts.map(([k, v]) => '<div><dt>' + k + '</dt><dd>' + v + '</dd></div>').join('') +
      '</dl><p class="' +
      (d.ok ? 'good' : 'bad') +
      '">' +
      (d.ok ? 'You can make this screening.' : 'Can’t make it · ' + note(d)) +
      '</p></div>'
    $('info').showModal()
  }
  function details(step) {
    if (step.op === 'read_programme')
      return ['Read the programme', 'Six films, in the same order for both runs.']
    if (step.op === 'find_connections') {
      const n = step.options.length
      return [
        'Check every connection',
        n +
          ' of 6 fit.' +
          (n === 0
            ? ' No model call needed.'
            : n === 1
              ? ' One option. Skip the model.'
              : ' Choose among ' + step.options.map(name).join(', ') + '.'),
      ]
    }
    if (step.op === 'chat') {
      const pairs = step.options.map(
        (code, i) => cat.tags[code].padEnd(8, ' ') + step.values[i],
      )
      return [
        'Qwen picks ' + name(step.code),
        step.input +
          ' in · ' +
          step.output +
          ' out · tag “' +
          cat.tags[step.code] +
          '”' +
          '<details><summary>Saved tag scores</summary><pre>' +
          pairs.join('\n') +
          '</pre>The highest value wins. Ties go to the first tag.</details>',
      ]
    }
    if (step.op === 'check_connection')
      return [
        name(step.code) + (step.ok ? ' fits' : ' ruled out'),
        step.ok
          ? gap(step.door_slack, 'doors') + ' · ' + gap(step.bus_slack, 'bus')
          : note(step) + '.',
      ]
  }
  function runView(row) {
    const rec = row.record,
      before = row.policy === 'propose'
    const outcome = row.film
      ? name(row.film)
      : row.stop === 'empty'
        ? 'No film fits'
        : 'Out of attempts'
    const rows = row.steps.map((step, i) => {
      const [top, line] = details(step)
      const ms = rec ? rec.steps[i].ms : null
      const duration = ms == null ? '' : (ms < 0.01 ? '&lt;0.01' : ms.toFixed(2)) + ' ms'
      return (
        '<li><span class="no">' +
        two(i + 1) +
        '</span><div><b>' +
        top +
        '</b><div class="reason">' +
        line +
        '</div></div><span class="ms">' +
        duration +
        '</span></li>'
      )
    })
    return (
      '<article class="run"><div class="run-head"><h3>' +
      (before ? 'Pick first' : 'Check first') +
      '</h3><span class="tag">' +
      (rec ? 'Trace ' + rec.trace : 'Custom trip') +
      '</span></div><div class="result ' +
      (row.film ? 'ok' : '') +
      '"><span>' +
      outcome +
      '</span><span class="money">' +
      row.calls +
      ' call' +
      (row.calls === 1 ? '' : 's') +
      ' · ' +
      row.tokens +
      ' tokens' +
      (rec ? ' · ' + rec.ms.toFixed(1) + ' ms' : '') +
      '</span></div><ol>' +
      rows.join('') +
      '</ol></article>'
    )
  }
  function ticket(row) {
    const id = row.film
    const n = id ? cat.films.findIndex((f) => f.code === id) : Object.keys(wishes).indexOf(wish)
    const f = cat.films[n]
    const status = current.checks[n]
    $('quick').innerHTML =
      '<img alt="" src="prints/' +
      f.code +
      '.webp" width="38" height="57"><span><b>' +
      (id ? f.name + ' · ' + clock(minute(f.start)) : 'No film fits') +
      '</b><small>' +
      (id ? f.room + ' · ' + timebox(status)[1] : 'Try a later bus') +
      '</small></span><span aria-hidden="true">↓</span>'
    const drawId = f.code + (id ? 'open' : 'closed')
    if (last !== drawId) {
      $('art').innerHTML =
        '<img src="prints/' +
        f.code +
        '.webp" width="800" height="1200" alt="' +
        (id ? '' : 'Requested genre · ') +
        f.name +
        ' — ' +
        alt[f.code] +
        '">'
      const stage = $('art').parentElement
      stage.classList.remove('turn')
      void stage.offsetWidth
      stage.classList.add('turn')
      last = drawId
    }
    const paper = $('ticket')
    paper.classList.toggle('empty', !id)
    paper.innerHTML =
      '<small><span>Harbour</span><span>' +
      (id ? 'No. ' + two(n + 1) : 'Closed') +
      '</span></small>' +
      (id
        ? '<p class="film">' +
          f.name +
          '</p><p class="seat">' +
          clock(minute(f.start)) +
          ' · ' +
          f.room +
          '</p>' +
          '<p class="mid">' +
          timebox(status)
            .map((t) => '<span>' + t + '</span>')
            .join('') +
          '</p>'
        : '<p class="film void">No ticket</p><p class="seat">No film fits</p><p class="mid">Leave earlier or try a later bus.</p>') +
      '<div class="perforation"></div><div class="stripe"></div>'
    $('logline').textContent = id
      ? f.pitch
      : 'Your first choice, ' +
        f.name +
        ', is out. ' +
        note(status).replace(/^./, (s) => s.toUpperCase()) +
        '.'
    $('narrate').textContent =
      'Leave ' +
      clock(route.end) +
      ', bus ' +
      clock(route.deadline) +
      '. ' +
      (id
        ? f.name + ' at ' + clock(minute(f.start)) + '. ' + timebox(status).join('. ')
        : 'No films fit.')
  }
  function draw() {
    current = compare(data, route, wish)
    const [a, b] = current.results
    $('route').value = current.recorded ? route.code : 'custom'
    $('wish').value = wish
    $('phrase').textContent = cat.wishes[wish]
    for (const id of ['captions', 'step_free']) $(id).checked = route[id]
    for (const id of ['end', 'deadline']) $(id).textContent = clock(route[id])
    for (const btn of document.querySelectorAll('[data-dir]')) {
      const field = btn.dataset.field
      btn.disabled = route[field] === limits[field][+btn.dataset.dir < 0 ? 0 : 1]
    }
    $('margin').value = route.margin
    $('close').textContent = route.margin + ' min'
    $('margin').setAttribute('aria-valuetext', route.margin + ' minutes early')
    const dropped = a.steps
      .filter((s) => s.op === 'check_connection' && !s.ok)
      .map((s) => name(s.code))
    const count = current.checks.filter((d) => d.ok).length
    const aim = cat.films[Object.keys(cat.wishes).indexOf(wish)]
    const offTarget =
      current.checks.find((d) => d.code === aim.code)?.ok &&
      a.film === b.film &&
      b.film &&
      b.film !== aim.code
    const conclusion = offTarget
      ? 'Both runs missed the better match. ' +
        aim.name +
        ' fits this request and the schedule. Qwen still chose ' +
        name(b.film) +
        '.'
      : b.stop === 'empty'
        ? 'Both runs end without a ticket. A timetable check alone can tell us that no screening fits.'
        : !a.film
          ? 'The first run tried ' +
            dropped.join(' and ') +
            '. It gave up with ' +
            count +
            ' possible ' +
            (count === 1 ? 'screening' : 'screenings') +
            ' still available. Checking first found ' +
            name(b.film) +
            '.'
          : a.film === b.film
            ? 'Both found ' +
              name(b.film) +
              '. ' +
              (a.calls === b.calls
                ? 'The check saved no model calls on this trip.'
                : b.calls === 0
                  ? 'Only one film fits, so the second run skipped the model.'
                  : 'The second run needed fewer suggestions.')
            : 'Both tickets work. The shortlist changed the model’s pick from ' +
              name(a.film) +
              ' to ' +
              name(b.film) +
              '.'
    $('diagnosis').textContent = '“' + cat.wishes[wish] + '” ' + conclusion
    $('runs').innerHTML = current.results.map(runView).join('')
    $('source').textContent =
      (current.recorded
        ? 'Recorded in Python. The step times include local instrumentation, so they may differ slightly from Sentry.'
        : 'New trip. Calls and tokens are what the Python agent would use. No times or trace IDs are attached.') +
      ' Qwen’s scores are precomputed. The browser checks the route.'
    current.checks.forEach((d, i) => {
      const ok = d.ok
      tiles[i].textContent = ok ? 'Fits your trip' : note(d)
      tiles[i].className = ok ? 'good' : 'bad'
    })
    $('test').hidden = !challenge
    $('edge').hidden = challenge
    $('toggle').textContent = route.deadline === 91 ? 'Change to 01:30' : 'Return to 01:31'
    ticket(b)
  }
  function apply(code = 'quiet', w = 'island', test = false) {
    challenge = test
    route = getRoute(code)
    wish = w
    draw()
  }
  $('request').addEventListener('submit', (event) => event.preventDefault())
  $('request').addEventListener('reset', (event) => {
    event.preventDefault()
    apply()
  })
  $('wish').addEventListener('change', (e) => {
    wish = e.target.value
    draw()
  })
  $('route').addEventListener('change', (e) => {
    if (e.target.value !== 'custom') apply(e.target.value, wish)
  })
  for (const id of ['captions', 'step_free'])
    $(id).addEventListener('change', () => {
      challenge = false
      route[id] = $(id).checked
      draw()
    })
  $('margin').addEventListener('input', () => {
    challenge = false
    route.margin = Number($('margin').value)
    draw()
  })
  for (const btn of document.querySelectorAll('[data-dir]')) {
    btn.addEventListener('click', () => {
      const k = btn.dataset.field
      const [low, high] = limits[k]
      route[k] = Math.max(low, Math.min(high, route[k] + Number(btn.dataset.dir)))
      challenge = false
      draw()
    })
  }
  $('edge').addEventListener('click', () => {
    apply('edge', 'island', true)
    $('toggle').focus({ preventScroll: true })
    open('compare')
  })
  $('toggle').addEventListener('click', () => {
    route.deadline = route.deadline === 91 ? 90 : 91
    draw()
  })
  $('miss').addEventListener('click', () => {
    apply('early', 'radio')
    $('route').focus({ preventScroll: true })
    open('compare')
  })
  $('original').addEventListener('click', () => {
    apply()
    $('wish').focus({ preventScroll: true })
    open('box')
  })
  $('info').addEventListener('click', (e) => {
    const r = $('info').getBoundingClientRect()
    if (
      e.target === $('info') &&
      (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
    )
      $('info').close()
  })
  draw()
  if (['#box', '#compare', '#programme', '#traces', '#film', '#method'].includes(location.hash))
    requestAnimationFrame(() =>
      $(location.hash.slice(1)).scrollIntoView({ behavior: 'instant' }),
    )
}
try {
  const res = await fetch('./data/festival.json')
  if (!res.ok) throw Error('No data')
  init(await res.json())
} catch (e) {
  $('error').hidden = false
  document
    .querySelectorAll('form#request *:is(input,select,button), #edge,#original,#route')
    .forEach((el) => {
      el.disabled = true
    })
  console.error(e.message)
}
