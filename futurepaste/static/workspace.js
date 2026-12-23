import { $, main, dialog, esc, date, icon, api, download, notify, modal, failure, notice } from './common.js'

let data,
  page = 'Documents',
  current = 0,
  selected = [],
  draft = '',
  formats = {},
  sharing = {},
  busy = false
let active = Number(sessionStorage.getItem('currentDocument') || 0)
let linkTo = null
const btn = (action, title, symbol = '', cls = '', v = '', more = '') =>
  `<button type="button" data-do="${action}" data-val="${esc(v)}" class="${cls}" ${more}>${symbol ? icon(symbol) : ''}${title}</button>`
const counts = () => data.pendingTotal || 0
const pending = (m) =>
  m.live && m.watching && ['ready', 'conflict', 'uncertain', 'partial', 'draft', 'error'].includes(m.state)
const instruction = (id) => data.reservations.find((r) => r.id === id)
const fileCache = new Map()
let editingFrom = null
let draftVersions = {}
let stamp = ''
const versions = () => Object.fromEntries(data.documents.map((d) => [d.id, d.version]))
const fileName = (id) => data.documents.find((d) => d.id === id)?.name || 'Document ' + id
const keyOf = (did, local) => did + ':' + local
const locationText = (t) =>
  t.slide ? 'Slide ' + t.slide + ' · ' + (t.line !== undefined ? t.name : t.kind) : t.name
const fingerprint = (workspace) =>
  JSON.stringify(workspace, (name, value) => (name === 'structure' ? null : value))
function indexWorkspace(payload) {
  stamp = fingerprint(payload)
  if (!payload.doc) return payload
  const keep = new Set([
    payload.doc.id,
    ...payload.related.map((d) => d.id),
    ...selected.map((k) => Number(k.split(':')[0])),
  ])
  for (const key of fileCache.keys()) if (!keep.has(key)) fileCache.delete(key)
  for (const doc of [payload.doc, ...payload.related]) {
    doc.elements = new Map()
    const sections = doc.structure.blocks ?? doc.structure.slides
    for (const block of sections)
      for (const item of block.items) {
        if (!item.anchor) continue
        item.local = item.anchor
        item.anchor = keyOf(doc.id, item.local)
        item.doc = doc.id
        item.slide = block.number
        doc.elements.set(item.anchor, item)
      }
    doc.overlay = Object.fromEntries(Object.entries(doc.overlay).map(([key, v]) => [keyOf(doc.id, key), v]))
    fileCache.set(doc.id, doc)
  }
  for (const r of payload.reservations) {
    for (const t of r.targets) if (!t.local) t.anchor = keyOf(r.doc, t.anchor)
  }
  for (const m of payload.matches) {
    const primary = payload.reservations.find((r) => r.id === m.reservation).doc
    m.labels = Object.fromEntries(
      Object.entries(m.labels).map(([k, v]) => [k.includes(':') ? k : keyOf(primary, k), v]),
    )
    m.changes = Object.fromEntries(
      Object.entries(m.changes).map(([k, v]) => [k.includes(':') ? k : keyOf(primary, k), v]),
    )
  }
  return payload
}
const docOf = (key) => fileCache.get(Number(key.split(':')[0]))
const find = (key) => docOf(key).elements.get(key)
const value = (t) => (t.kind === 'Picture' ? t.name : (fileCache.get(t.doc)?.overlay[t.anchor] ?? t.text))
function captureVersions() {
  for (const key of selected) {
    const doc = docOf(key)
    draftVersions[doc.id] ??= doc.version
  }
}
const previews = new Map()
function pictureTag(digest, original = '') {
  if (!digest) return original ? `<img src="${esc(original)}" alt="Original picture">` : 'Picture frame'
  if (!/^[a-f0-9]{64}$/.test(digest)) return 'Unavailable'
  if (!previews.has(digest)) {
    previews.set(digest, null)
    api('/api/pictures/' + digest)
      .then(({ preview }) => {
        if (!preview.startsWith('data:image/png;base64,')) throw Error('Invalid preview')
        previews.set(digest, preview)
        if (previews.size > 60) previews.delete(previews.keys().next().value)
        document.querySelectorAll(`img[data-picture="${digest}"]`).forEach((img) => (img.src = preview))
      })
      .catch(() => {
        previews.delete(digest)
        notify('Image preview unavailable')
      })
  }
  const url = previews.get(digest)
  return `<img data-picture="${digest}" ${url ? 'src="' + esc(url) + '"' : ''} alt="Source picture">`
}
function difference(key, v, proof) {
  const t = find(key)
  const title = `<small>${t.slide ? 'Slide ' + t.slide + ' · ' : ''}${esc(t.name)}</small>`
  if (t.kind === 'Picture')
    return `<div class="difference">${title}<div class="picture-diff">${pictureTag(docOf(key).overlay[key]?.picture, t.picture)}${icon('chevron')}${pictureTag(v.picture)}</div></div>`
  const label = proof
    ? proof.label + ' · Evidence ' + proof.quotes.map((i) => i + 1).join(', ')
    : 'Review evidence'
  return `<div class="difference">${title}<div><del>${esc(value(t) || 'Empty')}</del>${icon('chevron')}<strong>${esc(v)}</strong></div><small>${esc(label)}</small></div>`
}
const owner = (key) => data.reservations.find((r) => r.active && r.targets.some((t) => t.anchor === key))
const status = () =>
  data.privacy.provider === 'test.invalid' && data.folders.some((f) => f.cloud)
    ? 'Offline test'
    : !data.configured
      ? 'AI not configured'
      : !data.privacy.cloud
        ? 'Cloud AI off'
        : !data.folders.some((f) => f.cloud)
          ? 'No AI folders'
          : data.processing
            ? 'Matching…'
            : 'Cloud AI on'
const reset = () => {
  selected = []
  draft = ''
  formats = {}
  sharing = {}
  linkTo = null
  editingFrom = null
  draftVersions = {}
}
function heading(title, actions = '') {
  return `<div class="intro"><h1>${esc(title)}</h1><div class="actions">${actions}</div></div>`
}
function nav() {
  $('#nav').innerHTML = [
    ['Documents', 'workspace'],
    ['Inbox', 'exports'],
    ['Review', 'check'],
    ['AI activity', 'activity'],
  ]
    .map(([name, s]) =>
      btn(
        'page',
        name + (name === 'Review' && counts() ? ` <i class="count">${counts()}</i>` : ''),
        s,
        page === name ? 'current' : '',
        name,
      ),
    )
    .join('')
  $('#cloud').innerHTML =
    `<i class="dot ${data.privacy.cloud ? 'ready' : 'off'}"></i>${status()} ${icon('down', 14)}`
}
async function refresh() {
  try {
    data = await api('/api/workspace/' + active)
  } catch (e) {
    if (e.status !== 404 || !active) throw e
    active = 0
    data = await api('/api/workspace/0')
  }
  indexWorkspace(data)
  if (data.doc) {
    active = data.doc.id
    sessionStorage.setItem('currentDocument', active)
  }
  render()
}
function render() {
  nav()
  if (page === 'Inbox') return inbox()
  if (page === 'Review') return review()
  if (page === 'AI activity') return activity()
  if (!data.doc) return welcome()
  return editor()
}
function welcome() {
  main.innerHTML =
    heading('Your documents', btn('upload', 'Open file', 'upload', 'primary')) +
    `<div class="welcome"><div class="drop" id="drop"><div class="bigicon">${icon('slide', 34)}</div>
    <h2>Open a PowerPoint or Word file</h2><p>Drop a file here. Select where future information belongs, then link it to another document.</p>
    ${btn('upload', 'Choose a .pptx or .docx file', 'plus', 'primary')}<small>Up to 50 MB · Your original stays untouched</small></div>
    <section class="explore"><div class="example-graphic"><div class="demo-frame"><small>RESEARCH &nbsp; / &nbsp; MODEL EVALUATION</small>
    <b>Final test results</b><div><span>MODEL A<strong>91%</strong></span><span>MODEL B<strong>Pending</strong></span></div>
    <i>${icon('link', 15)} Request here</i></div></div>
    <div><h2>Try a reservation</h2><p>Use the synthetic slides and report to try a linked update, or reserve a picture frame.</p>
    <div class="actions">${btn('example', 'Linked results', 'chevron', 'text secondary')}${btn('example', 'Word report', 'chevron', 'text secondary', 'word')}${btn('example', 'Picture frame', 'chevron', 'text secondary', 'picture')}</div></div></section></div>
    <div class="foot"><span>${icon('exports')} Local inbox · ${data.sources.filter((s) => s.active).length} files</span><a href="/showcase">Campus showcase demo ${icon('chevron', 14)}</a></div>`
}
function slideMap(s, thumbnail = false, overrides = {}, doc = data.doc) {
  const { w, h } = doc.structure
  return `<div class="surface" style="aspect-ratio:${w}/${h};background:${s.background}">${s.items
    .map((t) => {
      if (!t.rect) return ''
      const [x, y, bw, bh] = t.rect
      const style = `left:${(x / w) * 100}%;top:${(y / h) * 100}%;width:${(bw / w) * 100}%;height:${(bh / h) * 100}%;background:${t.fill || 'transparent'};color:${t.ink || '#273d37'};font-size:${((t.size || 14) / w) * 100}cqw;font-weight:${t.bold ? 700 : 400};text-align:${t.align || 'left'}`
      const content =
        t.kind === 'Picture'
          ? pictureTag((overrides[t.anchor] ?? doc.overlay[t.anchor])?.picture, t.picture)
          : (t.bullet ? esc(t.bullet) + ' ' : '') + esc(overrides[t.anchor] ?? value(t) ?? '')
      const mark = Object.hasOwn(overrides, t.anchor)
        ? 'proposed'
        : selected.includes(t.anchor)
          ? 'picked'
          : owner(t.anchor)
            ? 'linked'
            : ''
      const inner = `<span class="${t.kind === 'Picture' ? 'picture-frame' : ''}">${content || (['Chart', 'Picture'].includes(t.kind) ? t.kind : t.editable ? '＋' : '')}</span>`
      if (!thumbnail && t.editable)
        return `<button class="element slot ${mark}" type="button" data-do="select" data-val="${esc(t.anchor)}" style="${style}" aria-label="${esc(t.kind + ' · ' + (value(t) || t.name))}" title="${esc(t.name)}">${inner}</button>`
      return `<div class="element ${mark}" style="${style}">${inner}</div>`
    })
    .join('')}</div>`
}
function wordPage(doc, preview = false, overrides = {}) {
  function renderPart(t) {
    const mark = Object.hasOwn(overrides, t.anchor)
      ? 'proposed'
      : selected.includes(t.anchor)
        ? 'picked'
        : owner(t.anchor)
          ? 'linked'
          : ''
    const content = esc(overrides[t.anchor] ?? value(t) ?? '') || '<span class="blank">Empty</span>'
    const style =
      'word-part ' +
      (t.kind === 'Heading' ? 'word-heading ' : '') +
      (t.style === 'Title' ? 'word-title ' : '') +
      mark
    if (!preview && t.editable)
      return `<button class="${style} slot" type="button" data-do="select" data-val="${t.anchor}" title="${esc(t.name)}">${content}</button>`
    return `<div class="${style} ${t.editable ? '' : 'readonly'}" title="${t.editable ? '' : 'Read-only'}">${content}</div>`
  }
  return (
    '<article class="paper">' +
    doc.structure.blocks
      .map((b, i) => {
        if (b.kind === 'table')
          return `<div class="word-table"><table>${b.rows.map((row) => '<tr>' + row.map((n) => '<td>' + renderPart(b.items[n]) + '</td>').join('') + '</tr>').join('')}</table></div>`
        if (!b.items.length) return '<small class="readonly">Embedded content · Read-only</small>'
        return `<div data-block="${i}">${renderPart(b.items[0])}</div>`
      })
      .join('') +
    '</article>'
  )
}
function wordEditor(doc) {
  const oldTop = $('.word-board')?.scrollTop || 0
  const outline = doc.structure.blocks
    .map((b, i) =>
      b.items[0]?.kind === 'Heading'
        ? btn('jump', esc(value(b.items[0]) || 'Heading'), '', 'chapter', i)
        : '',
    )
    .join('')
  main.innerHTML =
    toolbar(doc) +
    `<div class="work">
    <aside class="strip"><h3>Outline</h3>${outline || '<small>No headings</small>'}</aside>
    <section class="board"><div class="row"><strong>Word document</strong><small>Working copy · v${doc.version}</small></div>
    <div class="word-board">${wordPage(doc)}</div>
    <div class="legend"><span><i></i>Selectable</span><span><i></i>Reserved</span><small>Text and table preview</small></div>
    </section><aside class="requests" id="requests"></aside></div>
    <div class="foot"><span>Original preserved · ${data.reservations.filter((r) => r.active).length} active reservations</span></div>`
  $('.word-board').scrollTop = oldTop
  panel()
}
function toolbar(doc) {
  return `<div class="intro">
    <button data-do="switch" class="text title">${icon('slide', 23)} ${esc(doc.name)} ${icon('down')}</button>
    <div class="actions">${selected.length ? btn('switch', 'Link file', 'link') : btn('upload', 'Open file', 'upload') + btn('latest', 'Bring in latest version', 'copy')}${btn('download', 'Download copy', 'download', 'primary')}</div></div>`
}
function editor() {
  const doc = data.doc
  if (doc.adapter === 'docx') return wordEditor(doc)
  const slides = doc.structure.slides
  const s = slides[current] || slides[0]
  const oldScroll = $('.strip')?.scrollTop
  main.innerHTML =
    toolbar(doc) +
    `
    <div class="work">
    <aside class="strip"><h3>Slides <small>${slides.length}</small></h3>${slides.map((sl, i) => `<button class="thumb ${i === current ? 'on' : ''}" data-do="slide" data-val="${i}"><b>${i + 1}</b>${slideMap(sl, true)}</button>`).join('')}</aside>
    <section class="board"><div class="row"><strong>Slide ${current + 1} <small>of ${slides.length}</small></strong>
    <div class="actions"><small>Working copy · v${doc.version}</small>${btn('prev', '', 'back', 'mini', '', current === 0 ? 'disabled aria-label="Previous slide"' : 'aria-label="Previous slide"')}${btn('next', '', 'chevron', 'mini', '', current === slides.length - 1 ? 'disabled aria-label="Next slide"' : 'aria-label="Next slide"')}</div></div>
    <div class="canvas">${slideMap(s)}</div>
    <div class="legend"><span><i></i>Selectable</span><span><i></i>Reserved</span><small>Approximate layout</small></div>
    <details class="element-list"><summary>Slide elements ${icon('down', 14)}</summary>${s.items
      .map((t) =>
        t.editable
          ? btn('select', esc(`${t.kind} · ${value(t) || t.name}`), '', 'batch', t.anchor)
          : `<p>${esc(t.name)} · Read-only</p>`,
      )
      .join('')}</details>
    </section>
    <aside class="requests" id="requests"></aside></div>
    <div class="foot"><span>Original preserved · ${data.reservations.filter((r) => r.active).length} active reservations</span><a href="/showcase">Campus showcase demo ${icon('chevron', 14)}</a></div>`
  $('.strip').scrollTop = oldScroll || 0
  panel()
}
function panel() {
  const list = data.reservations.filter((r) => r.active)
  const disabled = !data.privacy.cloud || !data.configured
  const empty = `<div class="empty-dest">${icon('plus', 25)}<b>Select a destination</b><p>Select a paragraph, picture, text box or cell. Add more destinations across slides and files.</p></div>`
  const hasPictures = selected.some((k) => find(k).kind === 'Picture')
  const edit = `<form id="reserve"><label>What should appear here?
    <textarea required maxlength="1200" rows="4" id="prompt" placeholder="${hasPictures ? 'When the approved Atlas chart arrives, place it here.' : 'When the final test results arrive, show Model B’s accuracy as a percentage.'}">${esc(draft)}</textarea></label>
    <div class="row"><b>Destinations · ${selected.length}</b>${btn('clear', 'Clear', '', 'text secondary')}</div>
    ${selected
      .map((k) => {
        const t = find(k)
        if (t.kind === 'Picture')
          return `<div class="destination"><div class="row"><small>${esc(fileName(t.doc))} · ${esc(locationText(t))}</small>${btn('select', '', 'close', 'mini', k, 'aria-label="Remove picture"')}</div>
         <b>${esc(t.name)}</b><small>Fit the full image inside this frame. Pixels stay on this computer.</small></div>`
        return `<div class="destination"><div class="row"><small>${esc(fileName(t.doc))} · ${esc(locationText(t))}</small>${btn('select', '', 'close', 'mini', k, 'aria-label="Remove destination"')}</div>
      <b>${esc(value(t) || t.name)}</b>
      <input aria-label="Output format" data-format="${k}" maxlength="240" placeholder="Optional format or transformation" value="${esc(formats[k] || '')}">
      <label class="tick"><input type="checkbox" data-share="${k}" ${sharing[k] ? 'checked' : ''}>Include current text as AI context</label>
      </div>`
      })
      .join('')}
    ${hasPictures ? `<div class="info">Matching uses a PNG or JPEG description or locally recognised text. Check the picture before approval. ${data.folders.some((f) => f.image_cloud) ? '' : 'Allow image text in Inbox to start matching.'}</div>` : ''}
    <p class="note">Keep selecting elements across slides and files. Only checked destination text can be shared, up to 300 characters each.</p>
    <div class="save-request">${btn('switch', 'Link another file', 'link', 'text secondary full')}
    <button class="primary full" type="submit">${icon('check')}${linkTo ? 'Update reservation' : 'Create reservation'}</button></div></form>`
  $('#requests').innerHTML = `<h2>${icon('link', 19)} Request here</h2>${selected.length ? edit : empty}
    ${disabled ? `<div class="info"><b>${status()}</b><p>Save reservations locally. AI interpretation, matching and suggested updates are paused.</p>${btn('privacy', 'AI settings', 'chevron', 'text secondary')}</div>` : !data.folders.some((f) => f.cloud) ? `<div class="info">Authorise a folder in the inbox to start matching.</div>` : ''}
    <h3 class="r-head">Reservations <span class="count">${list.length}</span></h3>
    ${
      list
        .map((r) => {
          const n = data.matches.filter((m) => pending(m) && m.reservation === r.id).length
          const phase = r.error
            ? 'Check settings'
            : n
              ? `${n} to review`
              : disabled
                ? 'Saved locally'
                : !r.plan
                  ? 'Interpreting…'
                  : 'Waiting for evidence'
          return `<button class="saved" data-do="reservation" data-val="${r.id}"><b>${esc(r.plan?.subject || r.instruction)}</b><small>${r.targets.length} linked · ${phase}</small></button>`
        })
        .join('') || '<p class="note">Your future requests will appear here.</p>'
    }`
  if (!selected.length) return
  $('#prompt').oninput = (e) => (draft = e.target.value)
  document
    .querySelectorAll('[data-format]')
    .forEach((el) => (el.oninput = () => (formats[el.dataset.format] = el.value)))
  document
    .querySelectorAll('[data-share]')
    .forEach((el) => (el.onchange = () => (sharing[el.dataset.share] = el.checked)))
  $('#reserve').onsubmit = (e) => {
    e.preventDefault()
    run(async () => {
      const primary = find(selected[0]).doc
      const result = await api('/api/documents/' + primary + '/reserve', {
        version: draftVersions[primary],
        versions: draftVersions,
        instruction: draft,
        replaces: linkTo,
        editingFrom,
        targets: selected.map((anchor) => ({
          doc: find(anchor).doc,
          anchor: find(anchor).local,
          format: formats[anchor] || '',
          share: !!sharing[anchor],
        })),
      })
      const count = selected.length
      reset()
      await choose(primary)
      notify('Reservation saved · ' + count + ' destinations')
    })
  }
}
function reservation(id) {
  const r = instruction(id)
  modal(
    'Reservation',
    `<p>${esc(r.instruction)}</p>
    ${r.plan ? `<h3>AI interpretation</h3><p>${esc(r.plan.subject)}</p><ul>${r.plan.requirements.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
    <h3>Linked destinations</h3>${r.targets.map((t) => btn('locate', esc(`${fileName(find(t.anchor).doc)} · ${locationText(find(t.anchor))} · ${value(find(t.anchor)) || find(t.anchor).name}`), 'chevron', 'batch', t.anchor) + `<small>${esc(t.format || 'Use the main instruction')} · ${t.kind === 'picture' ? 'Local picture' : t.context !== undefined ? 'Context authorised' : 'Context private'}</small>`).join('')}
    ${r.error ? `<p>${esc(r.error)}</p>${btn('retry', 'Retry interpretation', '', '', id)}` : ''}
    <p>Updating or stopping a reservation keeps approved edits and closes pending suggestions. An update checks eligible sources again.</p>
    <div class="footer">${btn('cancel', 'Stop', '', '', id)}${btn('extend', 'Edit & link', 'plus', '', id)}${btn('page', 'Review', 'check', 'primary', 'Review')}</div>`,
  )
}
function privacy() {
  const p = data.privacy
  modal(
    'Cloud AI settings',
    `<div class="info"><b>${esc(p.provider)}</b><p>${esc(p.model)}</p>
    ${data.configured ? 'API key configured locally.' : 'Run Configure TokenRouter.cmd to set a new key, then restart FuturePaste.'}</div>
    <form id="policy"><label class="tick"><input id="enable" type="checkbox" ${p.cloud ? 'checked' : ''} ${!data.configured ? 'disabled' : ''}>Allow cloud AI for this workspace</label>
    <p>Enabling this sends saved instructions, output formats and any checked destination context for interpretation. Each folder needs separate permission. Provider charges may apply.</p>
    <label>Maximum user content per request, in characters<input type="number" id="budget" min="500" max="12000" required value="${p.budget}"></label>
    <p>Turning this off revokes all folder permissions. Already transmitted data cannot be recalled. The AI activity log is stored locally.</p>
    <div class="footer">${btn('close', 'Cancel')}<button class="primary" type="submit">Save settings</button></div></form>`,
  )
  $('#policy').onsubmit = (e) => {
    e.preventDefault()
    run(() =>
      settings({ action: 'privacy', budget: Number($('#budget').value), cloud: $('#enable').checked }),
    )
  }
}
async function settings(body) {
  await api('/api/settings', body)
  await refresh()
  dialog.close()
  notify('Settings saved')
}
function inbox() {
  main.innerHTML =
    heading('Inbox', btn('add', 'Add local folder', 'plus', 'primary')) +
    `
 <div class="info"><b>${esc(status())}</b><p>FuturePaste monitors the files directly inside each enabled folder while running. It reads text files, CSV, JSON, text PDFs and PNG or JPEG images locally. Picture matching uses descriptions or Windows text recognition. Image pixels stay local. Cloud matching requires both global and folder permission.</p>
 ${btn('privacy', 'AI settings', 'chevron', 'text secondary')}</div>
 ${data.watcherError ? `<p class="error">${esc(data.watcherError)}</p>` : ''}
 ${data.processorError ? `<p class="error">${esc(data.processorError)}</p>` : ''}
 <section class="panel block"><h2>Monitored folders</h2>${data.folders
   .map(
     (f) => `
 <div class="item"><div><b>${esc(f.path.split(/[\\/]/).pop())}</b><small>${esc(f.path)}</small></div>
 <div class="actions">${btn('watch', f.enabled ? 'Pause' : 'Resume', '', '', f.id)}
 ${f.cloud ? btn('consent', f.image_cloud ? 'Image text allowed' : 'Allow image text', '', '', f.id) + btn('revoke', 'Revoke AI access', '', '', f.id) : btn('consent', 'Allow cloud AI', 'link', '', f.id, !f.enabled ? 'disabled' : '')}</div></div>`,
   )
   .join('')}</section>
 <section class="panel block"><h2>Checked but not matched</h2>
 <p>Latest 100 checks for active files and reservations. A local skip means no excerpt was sent for that check.</p>
 ${data.skipped.map((s) => `<details class="log"><summary>${icon('down')}${esc(s.name)} · ${esc(s.reason || 'No semantic match')}</summary><p>${esc(s.instruction)}</p><small>${date(s.created)} · SHA-256 ${s.digest.slice(0, 12)}</small></details>`).join('') || '<p>No skipped matches.</p>'}</section>
 <section class="panel block"><h2>Source history</h2>
 ${
   data.sources
     .map(
       (
         x,
       ) => `<div class="item"><div><b>${esc(x.name)}</b> ${x.method ? `<small>${esc(x.method)}</small>` : ''}${x.active && x.method === 'Needs a description' && folder(x.folder).enabled ? btn('describe', 'Describe picture', 'edit', 'text secondary', x.id) : ''}<small>${esc(folder(x.folder).path)} · ${date(x.seen)} · SHA-256 ${x.digest.slice(0, 12)}</small></div>
 <span class="badge ${x.error ? 'warn' : x.active ? 'good' : ''}">${esc(x.error || (!x.active ? 'Previous version' : folder(x.folder).cloud && (!x.method || folder(x.folder).image_cloud) ? 'Eligible for matching' : 'Local only'))}</span></div>`,
     )
     .join('') || '<p class="empty">No files yet. Save a file in a monitored folder to begin.</p>'
 }</section>`
}
const folder = (id) => data.folders.find((f) => f.id === id)
async function activity() {
  const { log } = await api('/api/activity')
  main.innerHTML =
    heading('AI activity', btn('privacy', 'AI settings', 'activity')) +
    `<section class="panel block"><p>This local log shows the last 200 attempted transmissions. Expand an entry to see the exact user content. A failed request may still have reached the provider.</p>
 ${
   log
     .map(
       (
         row,
       ) => `<details class="log"><summary>${icon('down')}<span>${row.operation === 'match' ? 'Match & transform' : 'Interpret reservation'} · ${esc(row.provider)} · ${date(row.sent)} · ${esc(row.outcome)}</span></summary>
 <small>Model ${esc(row.model)} · Reservation ${row.reservation} ${row.source ? ' · Source revision ' + row.source : ''}${row.method ? ' · ' + esc(row.method) : ''}</small><pre>${esc(JSON.stringify(JSON.parse(row.payload), null, 2))}</pre></details>`,
     )
     .join('') || '<p class="empty">No requests have been sent.</p>'
 }</section>`
}
function changeGroups(m) {
  const grouped = new Map()
  for (const [key, v] of Object.entries(m.changes)) {
    const id = find(key).doc
    if (!grouped.has(id)) grouped.set(id, [])
    grouped.get(id).push([key, v])
  }
  return [...grouped.entries()]
}
function previewChange(m) {
  const content = changeGroups(m)
    .map(([id, edits]) => {
      const doc = fileCache.get(id)
      const title = `<h3 class="file-heading">${esc(doc.name)} · v${doc.version}</h3>`
      if (doc.adapter === 'docx') {
        return (
          title +
          `<div class="comparison word-compare"><div>Current${wordPage(doc, true)}</div><div>Proposed${wordPage(doc, true, m.changes)}</div></div>`
        )
      }
      return (
        title +
        [...new Set(edits.map(([key]) => find(key).slide))]
          .map((n) => {
            const slide = doc.structure.slides[n - 1]
            return `<h3>Slide ${n}</h3><div class="comparison"><div>Current${slideMap(slide, true, {}, doc)}</div><div>Proposed${slideMap(slide, true, m.changes, doc)}</div></div>`
          })
          .join('')
      )
    })
    .join('')
  modal(
    'Preview changes',
    content + '<p>Preview is approximate. Verify the downloaded files in Word or PowerPoint.</p>',
    true,
  )
}
function groupDetails(m) {
  return changeGroups(m)
    .map(
      ([id, edits]) =>
        `<h4 class="file-heading">${esc(fileName(id))} · v${fileCache.get(id).version}</h4>${edits.map(([k, v]) => difference(k, v, m.labels[k])).join('')}`,
    )
    .join('')
}
function downloadLinked(ids) {
  return ids.map((id) => btn('download', esc(fileName(id)), 'download', 'batch', id)).join('')
}
function review() {
  if (!data.doc) {
    main.innerHTML = heading('Review') + '<p class="empty">Open a document to review its updates.</p>'
    return
  }
  const rows = data.matches.filter(pending)
  const groups = [...new Set(rows.map((m) => m.source))]
  const last = data.history.find((x) => !x.undone)
  const canUndo = last && !last.sealed
  const archived = data.matches.filter((m) => !pending(m))
  // A linked proposal is already visible here. Keep independent reviews in each other file discoverable.
  const visible = new Map()
  for (const m of rows) {
    const request = instruction(m.reservation)
    const ids = new Set(request.targets.map((t) => t.doc ?? request.doc))
    for (const id of ids) visible.set(id, (visible.get(id) || 0) + 1)
  }
  const others = data.documents.filter((d) => d.id !== active && d.pending > (visible.get(d.id) || 0))
  main.innerHTML =
    heading(
      'Review',
      btn('switch', esc(data.doc.name), 'down') + btn('download', 'Download copy', 'download', 'primary'),
    ) +
    `${others.length ? '<section class="panel block"><h3>Also ready for review</h3>' + others.map((d) => btn('openReview', esc(d.name) + ' · ' + d.pending + ' to review', 'chevron', 'batch', d.id)).join('') + '</section>' : ''}` +
    `<div class="info"><b>${esc(data.doc.name)} · version ${data.doc.version}</b>
 <p>Only approved proposals change the working copy. Compare each quote with the source and check how the change fits.</p></div>
 ${
   groups
     .map((id) => {
       const group = rows.filter((x) => x.source === id),
         s = group[0]
       const ready = group.filter((x) => x.state === 'ready' && x.enabled)
       return `<section class="panel block"><div class="item"><div><h2>${esc(s.name)}</h2><small>${esc(folder(s.folder).path)} · ${date(s.seen)} · SHA-256 ${s.digest.slice(0, 12)}</small></div>
   ${ready.length > 1 ? btn('all', 'Approve ' + ready.length + ' requests', 'check', 'primary', ready.map((x) => x.id).join(',')) : ''}</div>
   ${group
     .map((m) => {
       const actionable = Object.keys(m.changes).length > 0 && m.enabled
       const label =
         m.state === 'ready' ? (m.evidence_type === 'corrected' ? 'Correction' : 'Ready for review') : m.state
       return `<div class="proposal">
       <span class="badge ${m.state === 'ready' ? 'good' : 'warn'}">${esc(label)}</span>
       <h3>${esc(instruction(m.reservation).instruction)}</h3><p>${esc(m.reason)}</p>
       ${m.method ? `<p><b>${esc(m.method)}</b> · The model received text only. Check the image yourself before approval.</p>` : ''}
       ${m.quotes.map((q, i) => `<blockquote><small>Evidence ${i + 1}</small>${esc(q)}</blockquote>`).join('')}
       ${groupDetails(m)}
       ${!m.enabled ? '<p>Resume folder monitoring before applying changes.</p>' : ''}
       ${!actionable && m.state !== 'error' ? '<p>Save a clearer or complete revision in the folder to continue.</p>' : ''}
       <div class="footer">${btn('decline', 'Dismiss', '', '', m.id)}${m.state === 'error' ? btn('retry', 'Retry', '', '', m.reservation) : ''}
       ${actionable ? btn('preview', 'Preview', 'slide', '', m.id) + btn(m.state === 'conflict' ? 'resolve' : 'apply', m.state === 'conflict' ? 'Choose this source' : changeGroups(m).length > 1 ? (changeGroups(m).length === 2 ? 'Approve both files' : 'Approve all ' + changeGroups(m).length + ' files') : 'Approve & apply', 'check', 'primary', m.id) : ''}</div>
     </div>`
     })
     .join('')}</section>`
     })
     .join('') ||
   '<div class="panel block center"><h2>No changes to review</h2><p>New proposals for this document will appear here.</p></div>'
 }
 <section class="panel block"><div class="row"><h2>Document history</h2>${canUndo ? btn('undo', 'Undo last change', 'undo') : ''}</div>
 ${last?.sealed ? '<p>Undo stops here because a file in this change was refreshed.</p>' : ''}
 ${data.backups.map((b) => btn('backup', 'Previous working copy · ' + esc(b.name) + ' · v' + b.version + ' · ' + date(b.created), 'download', 'batch', b.id)).join('')}
 ${data.history.map((h) => `<div class="item"><b>Version ${h.version} · ${JSON.parse(h.approvals).length} approved request${JSON.parse(h.approvals).length === 1 ? '' : 's'}</b><small>${date(h.created)} ${h.undone ? ' · Undone ' + date(h.undone) : ''}</small></div>${h.members.length > 1 ? `<details class="log"><summary>Linked files · ${h.members.length}</summary><p>Download current working copies</p>${downloadLinked(h.members)}</details>` : ''}`).join('') || '<p>No approved changes yet.</p>'}
 ${archived
   .map(
     (
       m,
     ) => `<details class="log"><summary>${icon('down')}${esc(m.name)} · ${esc(m.state)} · ${date(m.seen)}</summary>
 <p>${esc(instruction(m.reservation).instruction)}</p><small>${esc(m.digest)}</small>
 ${m.quotes.map((q) => `<blockquote>${esc(q)}</blockquote>`).join('')}${Object.entries(m.changes)
   .map(
     ([k, v]) =>
       `<p>${m.archived || !find(k) ? 'Earlier location · ' + esc(k) : esc(fileName(find(k).doc)) + ' · ' + esc(locationText(find(k)))} · ${v.picture ? 'Picture · ' + esc(v.picture.slice(0, 12)) : esc(v)}</p>`,
   )
   .join('')}</details>`,
   )
   .join('')}</section>`
}
async function run(fn) {
  if (busy) return
  busy = true
  try {
    await fn()
  } catch (e) {
    if (e.status === 409) {
      dialog.close()
      await refresh()
    }
    failure(e)
  } finally {
    busy = false
  }
}
async function choose(id, view = 'Documents', keep = false) {
  dialog.close()
  active = id
  page = view
  current = 0
  if (!keep) reset()
  await refresh()
}
async function upload(file) {
  if (!file) return
  if (file.size > 49_900_000) throw Error('Choose a .docx or .pptx smaller than 50 MB.')
  const form = new FormData()
  form.set('file', file)
  const { id } = await api('/api/documents', form)
  await choose(id, 'Documents', selected.length > 0)
}
async function decide(action, ids = [], resolve = false) {
  await api(`/api/documents/${active}/review`, {
    action,
    ids,
    resolve,
    id: ids[0],
    version: data.doc.version,
    versions: versions(),
  })
  dialog.close()
  await refresh()
  notify(
    action === 'undo'
      ? 'Change undone'
      : action === 'apply'
        ? 'Approved changes applied'
        : 'Suggestion dismissed',
  )
}
async function handle(action, v) {
  const id = Number(v)
  if (action === 'close') dialog.close()
  if (action === 'page') {
    dialog.close()
    page = v
    await refresh()
  }
  if (action === 'switch')
    modal(
      selected.length ? 'Link another file' : 'Your documents',
      data.documents
        .map((d) => btn('open', esc(d.name) + ' · v' + d.version, 'slide', 'batch', d.id))
        .join('') +
        `<div class="footer">${btn('example', 'Linked results')}${btn('example', 'Word report', '', '', 'word')}${btn('example', 'Picture frame', '', '', 'picture')}${btn('upload', 'Open file', 'plus', 'primary')}</div>`,
    )
  if (action === 'open') await choose(id, 'Documents', selected.length > 0)
  if (action === 'openReview') await choose(id, 'Review')
  if (action === 'example')
    await choose((await api('/api/example', { kind: v })).id, 'Documents', selected.length > 0)
  if (action === 'upload') $('#pptx').click()
  if (action === 'latest') {
    $('#latest').accept = '.' + data.doc.adapter
    $('#latest').click()
  }
  if (action === 'backup') {
    const previous = data.backups.find((b) => b.id === id)
    await download(
      `/api/documents/${active}/backups/${id}`,
      previous.name.slice(0, -5) + ' - v' + previous.version + previous.name.slice(-5),
    )
  }
  if (action === 'download') {
    const which = id || active
    const name = fileName(which)
    await download(`/api/documents/${which}/download`, name.slice(0, -5) + ' - FuturePaste' + name.slice(-5))
  }
  if (action === 'jump')
    document.querySelector('[data-block="' + id + '"]')?.scrollIntoView({ block: 'center' })
  if (action === 'locate' && find(v).doc !== active) await choose(find(v).doc, 'Documents', !!selected.length)
  if (['prev', 'next', 'slide', 'locate'].includes(action)) {
    current =
      action === 'prev'
        ? current - 1
        : action === 'next'
          ? current + 1
          : action === 'slide'
            ? id
            : (find(v).slide || 1) - 1
    dialog.close()
    editor()
    $('.thumb.on')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    if (action === 'locate') document.querySelector(`.slot[data-val="${v}"]`)?.focus()
  }
  if (action === 'select') {
    const reserved = owner(v)
    if (reserved && reserved.id !== linkTo) return reservation(reserved.id)
    if (selected.includes(v)) {
      selected = selected.filter((k) => k !== v)
      delete formats[v]
      delete sharing[v]
      const removedFrom = find(v).doc
      if (!selected.some((key) => find(key).doc === removedFrom)) delete draftVersions[removedFrom]
    } else {
      selected.push(v)
      captureVersions()
    }
    editor()
    if (selected.length === 1 && !draft) $('#prompt')?.focus()
  }
  if (action === 'clear') {
    reset()
    editor()
  }
  if (action === 'reservation') reservation(id)
  if (action === 'extend') {
    const r = instruction(id)
    reset()
    linkTo = id
    editingFrom = active
    selected = r.targets.map((t) => t.anchor)
    captureVersions()
    formats = Object.fromEntries(r.targets.map((t) => [t.anchor, t.format]))
    draft = r.instruction
    dialog.close()
    editor()
    $('#requests').scrollTop = 0
    notify('Select any additional destinations, then save. Reconfirm shared context.')
  }
  if (action === 'cancel' || action === 'retry') {
    await api('/api/reservations/' + id, { action })
    dialog.close()
    await refresh()
  }
  if (action === 'privacy') privacy()
  if (action === 'add') {
    modal(
      'Monitor a local folder',
      `<form id="folderform"><label>Full folder path<input required id="folderpath" placeholder="C:\\Documents\\Results"></label>
    <p>FuturePaste reads supported files in this folder locally, including existing files. Subfolders are excluded. Cloud processing starts off.</p>
    <div class="footer"><button class="primary">Start monitoring</button></div></form>`,
    )
    $('#folderform').onsubmit = (e) => {
      e.preventDefault()
      run(() => settings({ action: 'add', path: $('#folderpath').value.trim() }))
    }
  }
  if (action === 'describe') {
    const src = data.sources.find((s) => s.id === id)
    modal(
      'Describe picture',
      `<div class="describe-picture">${pictureTag(src.digest)}</div><p>${esc(src.name)}</p>
      <form id="describe"><label>What does this image show?<textarea id="caption" rows="3" required maxlength="1000"></textarea></label>
      <p>Your description can match requests automatically when image text sharing is enabled for this folder. Leave out sensitive details.</p>
      <div class="footer"><button class="primary">Save description</button></div></form>`,
    )
    $('#describe').onsubmit = (e) => {
      e.preventDefault()
      run(async () => {
        await api('/api/sources/' + id + '/describe', { description: $('#caption').value })
        dialog.close()
        await refresh()
      })
    }
  }
  if (action === 'watch') await settings({ action: 'watch', folder: id, enabled: !folder(id).enabled })
  if (action === 'revoke' || action === 'authorise')
    await settings({
      action: 'consent',
      folder: id,
      cloud: action === 'authorise',
      images: action === 'authorise' && !!$('#allow-images')?.checked,
    })
  if (action === 'consent') {
    if (!data.privacy.cloud) return privacy()
    modal(
      'Allow cloud AI for this folder?',
      `<p><b>${esc(folder(id).path)}</b></p><p>Existing and future files can match any active reservation. Semantic matching may send excerpts from unrelated files to ${esc(data.privacy.provider)}.</p>
    <label class="tick"><input id="allow-images" type="checkbox" ${folder(id).image_cloud ? 'checked' : ''}>Also allow PNG and JPEG descriptions and locally recognised text</label>
    <p>Image pixels stay local. Descriptions and recognised text may include sensitive details.</p>
    <p>Local filtering reduces exposure. It cannot detect every secret. Use a dedicated folder. Review transmissions in AI activity and revoke access here at any time.</p>
    <div class="footer">${btn('close', 'Cancel')}${btn('authorise', folder(id).cloud ? 'Save permissions' : 'Allow this folder', 'check', 'primary', id)}</div>`,
    )
  }
  if (action === 'preview') previewChange(data.matches.find((m) => m.id === id))
  if (action === 'decline') await decide(action, [id])
  if (action === 'all') await decide('apply', v.split(',').map(Number))
  if (action === 'apply' || action === 'confirmed') await decide('apply', [id], action === 'confirmed')
  if (action === 'resolve')
    modal(
      'Use this source?',
      `<p>This replaces the current value and closes competing proposals for this reservation. Check the source first.</p><div class="footer">${btn('close', 'Cancel')}${btn('confirmed', 'Approve this source', 'check', 'primary', id)}</div>`,
    )
  if (action === 'undo') {
    const last = data.history.find((h) => !h.undone)
    if (last?.members.length > 1) {
      modal(
        'Undo linked update?',
        `<p>Restore all of these working copies together. Previously downloaded files stay unchanged.</p><ul>${last.members.map((d) => '<li>' + esc(fileName(d)) + '</li>').join('')}</ul>
        <div class="footer">${btn('close', 'Cancel')}${btn('undoLinked', last.members.length === 2 ? 'Undo both files' : 'Undo all ' + last.members.length + ' files', 'undo', 'primary')}</div>`,
      )
    } else await decide('undo')
  }
  if (action === 'undoLinked') await decide('undo')
}
async function bringLatest(file) {
  const id = active
  const endpoint = '/api/documents/' + id + '/refresh'
  const form = new FormData()
  form.set('file', file)
  const preview = await api(endpoint, form)
  const options = new Map(preview.options.map((o) => [o.key, o]))
  modal(
    'Review the latest version',
    `<form id="refresh-form">
    <p>Replace <b>${esc(data.doc.name)} · v${preview.version}</b> with <b>${esc(file.name)}</b>. The incoming file keeps its own text and pictures.</p>
    <div class="info">Check every suggested match. Old proposals close, shared destination context resets for this file, and earlier linked changes can no longer be undone. Download the previous working copy in Review.</div>
    ${
      preview.rows
        .map(
          (r, i) => `<section class="mapping"><b>${esc(r.instruction)}</b>
    <small>Previous · ${esc(r.label)}</small>
    ${r.picture ? pictureTag(r.digest, r.preview) : ''}
    <label>${r.suggested ? 'Suggested match · verify' : 'Choose a destination'}<select required data-map="${i}">
    <option value="">Choose a location</option>${preview.options
      .filter((o) => o.picture === r.picture)
      .map(
        (o) =>
          `<option value="${esc(o.key)}" ${o.key === r.suggested ? 'selected' : ''}>${esc(o.label.slice(0, 180))}</option>`,
      )
      .join('')}</select></label>
    <div class="incoming"></div></section>`,
        )
        .join('') || '<p>No active reservations to transfer.</p>'
    }
    <p id="map-note" role="status"></p>
    <div class="footer">${btn('close', 'Cancel')}<button class="primary" type="submit">Confirm latest version</button></div></form>`,
    true,
  )
  const fields = [...dialog.querySelectorAll('[data-map]')]
  const checkMap = () => {
    const values = fields.map((s) => s.value)
    for (const field of fields) {
      const o = options.get(field.value)
      field.closest('.mapping').querySelector('.incoming').innerHTML = o
        ? esc(o.label) + (o.picture ? pictureTag(null, o.preview) : '')
        : ''
    }
    const message = values.includes('')
      ? 'Choose a destination for each unresolved item.'
      : new Set(values).size !== values.length
        ? 'Choose a different destination for each item.'
        : ''
    $('#map-note').textContent = message
    $('#refresh-form button[type=submit]').disabled = !!message
  }
  checkMap()
  $('#refresh-form').onchange = checkMap
  $('#refresh-form').onsubmit = (e) => {
    e.preventDefault()
    run(async () => {
      const mapping = Object.fromEntries(fields.map((field, i) => [preview.rows[i].key, field.value]))
      form.set('decision', JSON.stringify({ review: preview.review, mapping }))
      await api(endpoint, form)
      await choose(id)
      notify('Latest version saved. The previous copy is in Review.')
    })
  }
}
$('#latest').onchange = (e) => {
  const file = e.target.files[0]
  e.target.value = ''
  if (file) run(() => bringLatest(file))
}
$('#pptx').onchange = (e) => {
  const file = e.target.files[0]
  e.target.value = ''
  run(() => upload(file))
}
document.addEventListener('dragover', (e) => e.preventDefault())
document.addEventListener('drop', (e) => {
  e.preventDefault()
  if (!dialog.open) run(() => upload(e.dataTransfer.files[0]))
})
document.addEventListener('click', (e) => {
  const button = e.target.closest('[data-do]')
  if (button) run(() => handle(button.dataset.do, button.dataset.val))
  else if (e.target.closest('[data-act=close]')) dialog.close()
})
async function sync() {
  if (
    busy ||
    dialog.open ||
    document.hidden ||
    document.activeElement?.matches('input,textarea') ||
    page === 'AI activity'
  )
    return
  const old = data
  if (!old) return
  try {
    const next = await api('/api/workspace/' + active + (old.doc ? '?poll=1' : ''))
    if (busy || dialog.open || data !== old || document.activeElement?.matches('input,textarea')) return
    if (fingerprint(next) !== stamp) await refresh()
  } catch {}
}
window.addEventListener('focus', sync)
setInterval(sync, 4500)
refresh().catch((e) => notice('Workspace unavailable', e.message))
