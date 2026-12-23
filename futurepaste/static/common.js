const paths = {
  workspace: 'M3 4h18v16H3zM9 4v16M3 9h18',
  activity: 'M3 12a9 9 0 1 0 2-5.7L3 9m0-5v5h5m4-2v5l3 2',
  exports: 'M4 9V4h16v5M3 12h5l2 3h4l2-3h5v8H3zM3 12l1-3m17 3-1-3',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  upload: 'M12 16V3M7 8l5-5 5 5M4 15v5h16v-5',
  check: 'm5 12 4 4L19 6',
  ready: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7.8 12.2l2.9 2.8 5.6-6',
  alert: 'M10.3 4 2 18q-1 2 1.6 2h16.8Q23 20 22 18L13.7 4q-1.7-3-3.4 0ZM12 9v4m0 3v.3',
  link: 'M10 13a5 5 0 0 0 7 .1l3-3a5 5 0 0 0-7-7l-1.5 1.5M14 11a5 5 0 0 0-7-.1l-3 3a5 5 0 0 0 7 7l1.5-1.5',
  edit: 'M14 5 5 14l-1 6 6-1 10-10a2 2 0 0 0 0-3l-2-2a2 2 0 0 0-3 0l-1 1zm0 1 4 4',
  chevron: 'm9 6 6 6-6 6',
  back: 'm15 6-6 6 6 6',
  down: 'm6 9 6 6 6-6',
  search: 'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  slide: 'M2 4h20v13H2zM12 17v4m-4 0h8',
  card: 'M2 5h20v14H2zM6 10h6M6 14h9',
  plus: 'M12 5v14M5 12h14',
  close: 'M6 6l12 12m0-12L6 18',
  copy: 'M9 9h12v12H9zM15 6V3H3v12h3',
  external: 'M14 3h7v7m0-7L10 14m0-9H4v15h15v-6',
  data: 'M4 6c0-4 16-4 16 0S4 10 4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0',
  undo: 'M3 9h11a6 6 0 0 1 0 12H9M8 4 3 9l5 5',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0m-10-6v6l4 2',
  expand: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  team: 'M15 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2m10-13a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0m4-3a3.5 3.5 0 0 1 0 7m2 3q4 1 4 6',
  layers: 'M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5',
}
const icon = (name, size = 17) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`
const esc = (s = '') =>
  String(s).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )
const $ = (selector) => document.querySelector(selector)
const main = $('#main'),
  dialog = $('#dialog')
const date = (n) =>
  new Date(n * 1000).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
const labelFor = {
  team_id: 'Team ID',
  title: 'Official title',
  label: 'Card label',
  demo_url: 'Demo link',
  demo: 'Demo button',
}
const pt = (n) => Math.abs(n).toFixed(1)
const guest = location.pathname === '/contribute'
const fragment = location.hash.slice(1)
if (fragment) history.replaceState(null, '', location.pathname)
// A second request URL in the same tab only changes the fragment.
window.addEventListener('hashchange', () => {
  if (location.hash) location.reload()
})
const role = guest ? 'contributor' : 'organiser'
if (guest) sessionStorage.removeItem('organiser')
if (fragment) sessionStorage.setItem(role, fragment)
const key = sessionStorage.getItem(role)
const headers = guest ? { 'X-Contribution': key } : { Authorization: `Bearer ${key}` }

async function api(url, body, binary = false) {
  const args = { headers: { ...headers } }
  if (body !== undefined) {
    args.method = 'POST'
    if (body instanceof FormData) args.body = body
    else {
      args.headers['Content-Type'] = 'application/json'
      args.body = JSON.stringify(body)
    }
  }
  const res = await fetch(url, args)
  if (!res.ok) {
    const err = new Error((await res.json()).error)
    err.status = res.status
    throw err
  }
  return binary ? res.blob() : res.json()
}
async function download(url, name) {
  const file = await api(url, undefined, true)
  const a = document.createElement('a')
  a.download = name
  a.href = URL.createObjectURL(file)
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 5000)
}
let timer
function notify(text) {
  clearTimeout(timer)
  $('#toast').textContent = text
  $('#toast').hidden = false
  timer = setTimeout(() => ($('#toast').hidden = true), 4000)
}
function mini(action, name, tip, extra = '') {
  return `<button type="button" class="mini" data-act="${action}" title="${tip}" aria-label="${tip}" ${extra}>${icon(name)}</button>`
}
function modal(title, content, wide = false) {
  dialog.className = wide ? 'wide' : ''
  dialog.innerHTML = `<div class="modal-head"><h2 id="dialog-title">${esc(title)}</h2>${mini('close', 'close', 'Close')}</div>
    <div id="error" role="alert" hidden></div>${content}`
  if (!dialog.open) dialog.showModal()
  dialog.scrollTop = 0
}
function failure(error) {
  if (dialog.open) {
    $('#error').hidden = false
    $('#error').textContent = error.message
    dialog.scrollTop = 0
  } else notify(error.message)
}
function notice(title, text, symbol = 'alert') {
  main.innerHTML = `<section class="guest"><div class="symbol">${icon(symbol, 26)}</div><h1>${esc(title)}</h1><p>${esc(text)}</p></section>`
}
const canvas = document.createElement('canvas').getContext('2d')
function boxWidth(box, text) {
  canvas.font = `${box.face === 'Bold' ? 700 : 400} ${box.size}px "DM Sans"`
  canvas.fontKerning = 'none'
  return canvas.measureText(text).width
}
function art(layout, team, field, mark = true) {
  const { w, h, background, boxes } = layout
  const values = { team_id: team.team_id, title: team.title, label: team.label || team.title }
  return `<svg class="art" role="img" aria-label="${field === 'label' ? 'Table card' : 'Finalist slide'} preview" viewBox="0 0 ${w} ${h}">
    <image href="data:image/${background.startsWith('/9j/') ? 'jpeg' : 'png'};base64,${background}" width="${w}" height="${h}" preserveAspectRatio="none"/>
    ${boxes
      .map((b) => {
        const text = values[b.field] ?? b.text
        const flagged = mark && field === b.field && boxWidth(b, text) > b.w + 0.01
        const edge = b.x + b.w
        return `<text x="${b.x}" y="${b.y + b.size}" font-size="${b.size}" font-weight="${b.face === 'Bold' ? 700 : 400}" fill="#${b.color}">${esc(text)}</text>
      ${flagged ? `<path d="M${edge} ${b.y - 5}v${b.size * 1.68}" stroke="#d74726" stroke-width="1.15"/><path d="M${edge} ${b.y + b.size + 4}h${boxWidth(b, text) - b.w}" stroke="#d74726" stroke-width="1.6"/>` : ''}`
      })
      .join('')}</svg>`
}
function metric(check) {
  const diff = check.used - check.limit
  return `<span class="measure">${pt(check.used)} <span>/ ${check.limit} pt</span></span><span class="badge ${check.fits ? 'good' : 'warn'}">${icon(check.fits ? 'check' : 'alert', 14)}${check.fits ? 'Fits' : `${pt(diff)} pt over`}</span>`
}
function livePreview(layout, team, field, elem) {
  const box = layout.boxes.find((b) => b.field === field)
  const used = boxWidth(box, team[field] || team.title)
  elem.innerHTML =
    art(layout, team, field) +
    `<div class="caption">${metric({ used, limit: box.w, fits: used <= box.w + 0.01 })}</div>`
  return used <= box.w + 0.01
}
export {
  $,
  main,
  dialog,
  guest,
  esc,
  date,
  icon,
  labelFor,
  pt,
  api,
  download,
  notify,
  mini,
  modal,
  failure,
  notice,
  art,
  metric,
  livePreview,
}
