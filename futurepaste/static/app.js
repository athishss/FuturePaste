import {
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
} from './common.js'
import { contribution } from './contributor.js'

let data,
  team,
  tab = 'Workspace',
  search = '',
  filter = 'all',
  importing,
  busy = false
let visible = [],
  ordered = [],
  readyCount = 0
const linkCache = new Map()
const keys = ['title', 'label', 'demo_url']
const issueName = {
  label: 'Label too wide',
  title: 'Title too wide',
  demo_url: 'Demo link needed',
  conflict: 'Conflicting responses',
  ready: 'Ready',
  review: 'Review response',
  waiting: 'Awaiting reply',
}
const issue = (t) => t.checks.issues[0] || 'ready'
const status = (t) =>
  t.proposal ? 'review' : t.link && t.link.expires > Date.now() / 1000 ? 'waiting' : issue(t)
const endpoint = () => '/api/projects/' + data.id
const teamButton = (action, title, name, style = '', attr = '') =>
  `<button type="button" class="${style}" data-act="${action}" ${attr}>${name ? icon(name) : ''}${title}</button>`
const titleTag = (t) => `<span class="id">${esc(t.team_id)}</span>`
const toTeam = (id) => data.teams.find((t) => t.team_id === id)

async function refresh(id = data?.id || 0, reset = false) {
  const next = await api('/api/projects/' + id)
  if (!reset && data && (next.id !== data.id || next.revision < data.revision)) return
  data = next
  if (reset) {
    filter = 'all'
    search = ''
    tab = 'Workspace'
    team = null
  }
  const priorities = ['review', 'label', 'demo_url', 'title', 'conflict', 'waiting', 'ready']
  ordered = [...data.teams].sort((a, b) => priorities.indexOf(status(a)) - priorities.indexOf(status(b)))
  readyCount = ordered.filter((t) => issue(t) === 'ready').length
  team = toTeam(team?.team_id) || ordered[0]
  render()
}
function render() {
  const project = data.projects.find((p) => p.id === data.id)
  const oldScroll = $('#rows')?.scrollTop || 0
  $('#nav').innerHTML = ['Workspace', 'Activity', 'Exports']
    .map((name) =>
      teamButton('tab', name, name.toLowerCase(), name === tab ? 'current' : '', `data-name="${name}"`),
    )
    .join('')
  const conflict = ordered.filter((t) => issue(t) === 'conflict').length
  const outstanding = ordered.length - readyCount - conflict
  const counts = [
    ['ready', readyCount],
    ['input', outstanding],
    ['conflict', conflict],
  ]
  main.innerHTML = `<div class="intro">
      <div class="flex"><h1><button class="text title" data-act="projects">${esc(project.name)} ${icon('down', 19)}</button></h1>
      ${project.sample ? '<span class="sample">Sample data</span>' : ''}</div>
      <div class="actions">${teamButton('import', 'Import batch', 'upload')}${teamButton('export', 'Export ready', 'download', 'primary', readyCount ? '' : 'disabled')}</div></div>
    ${
      tab !== 'Workspace'
        ? records()
        : `
    <div class="summary">
      <strong>${readyCount} <span>of</span> ${ordered.length} ready</strong>
      <div class="progress" aria-hidden="true">${counts.map(([state, n]) => `<i class="${state}" style="flex:${n}"></i>`.repeat(n ? 1 : 0)).join('')}</div>
      <span><i class="dot input"></i>${outstanding} need${outstanding === 1 ? 's' : ''} input</span><span><i class="dot conflict"></i>${conflict} conflict${conflict === 1 ? '' : 's'}</span>
    </div>
    <div class="grid">
      <section class="panel roster"><div class="row head"><h2>Teams <span class="count">${ordered.length}</span></h2>
      ${mini('search', 'search', 'Search teams')}</div>
      <div class="search" ${search ? '' : 'hidden'}>${icon('search')}<input id="search" aria-label="Search teams" placeholder="Find a title or ID" value="${esc(search)}">${mini('clear', 'close', 'Clear search')}</div>
      <div class="filters">${[
        ['all', 'All'],
        ['issues', 'Needs attention'],
        ['ready', 'Ready'],
      ]
        .map(([key, title]) =>
          teamButton('filter', title, null, filter === key ? 'selected' : '', `data-name="${key}"`),
        )
        .join('')}</div>
      <div id="rows"></div></section><section class="panel inspector"></section>
    </div>`
    }`
  if (tab === 'Workspace') {
    $('#search').oninput = (e) => {
      search = e.target.value
      list(true)
    }
    list()
    $('#rows').scrollTop = oldScroll
  }
}
function list(pick = false) {
  visible = ordered.filter(
    (t) =>
      (filter === 'all' || (issue(t) === 'ready') === (filter === 'ready')) &&
      (t.title + ' ' + t.team_id + ' ' + t.label).toLowerCase().includes(search.trim().toLowerCase()),
  )
  if (pick && visible.length && !visible.includes(team)) team = visible[0]
  $('#rows').innerHTML =
    visible
      .map(
        (
          t,
        ) => `<button data-act="team" data-id="${esc(t.team_id)}" class="team ${t === team ? 'active' : ''}">
    ${titleTag(t)}<span class="rowname"><b>${esc(t.title)}</b><small class="${status(t)}"><i class="dot ${status(t)}"></i>${issueName[status(t)]}</small></span>${icon('chevron', 15)}</button>`,
      )
      .join('') || '<p class="empty">No matching teams</p>'
  showTeam()
}
function showTeam() {
  const t = team,
    index = visible.indexOf(t)
  const field = issue(t)
  const undo = data.history.some((e) => e.undoable && e.team_id === t.team_id)
  $('.inspector').innerHTML =
    `<div class="row inspector-head"><div class="flex">${titleTag(t)}<h2>${esc(t.title)}</h2>
    ${t.proposal || t.choices.length ? '' : mini('edit', 'edit', 'Edit team details')}</div>
    <div class="arrows">${mini('prev', 'back', 'Previous team', index <= 0 ? 'disabled' : '')}${mini('next', 'chevron', 'Next team', index < 0 || index === visible.length - 1 ? 'disabled' : '')}</div></div>
    <div class="studio">${['title', 'label'].map((f) => preview(t, f)).join('')}</div>
    <div class="under">${actionPanel(t, field)}
    <details><summary>${icon('data', 16)}Field sources ${icon('down', 15)}</summary>
      ${Object.entries(t.sources)
        .map(
          ([k, source]) =>
            `<div class="source"><b>${labelFor[k]}</b><span>${esc(t[k] || (k === 'label' ? t.title : 'Missing'))}</span><small>${esc(source)}</small></div>`,
        )
        .join('')}
    </details>
    ${undo && !t.proposal ? teamButton('undo', 'Undo last change', 'undo', 'text secondary') : ''}</div>`
}
function preview(t, field) {
  const kind = field === 'title' ? 'slide' : 'card'
  const check = t.checks[field]
  return `<div class="preview ${kind}"><div class="caption"><b>${icon(kind)}${kind === 'card' ? 'Table card' : 'Finalist slide'}</b>
    ${mini('zoom', 'expand', `Enlarge ${kind}`, `data-name="${kind}"`)}</div>
    <div class="picture">${art(data.layouts[kind], t, field)}</div><div class="caption bottom">${metric(check)}</div></div>`
}
function actionPanel(t, field) {
  let heading,
    text,
    buttons = '',
    color = 'amber',
    symbol = 'alert'
  if (t.proposal) {
    heading = 'Correction ready for review'
    text = `The team submitted a new ${labelFor[Object.keys(t.proposal)[0]].toLowerCase()}.`
    buttons = teamButton('review', 'Review change', 'check', 'primary')
    color = 'mint'
    symbol = 'ready'
  } else if (field === 'conflict') {
    heading = 'Choose the correct response'
    text = `${t.choices.length} different responses share this ID. The preview shows the first one.`
    buttons = teamButton('resolve', 'Compare responses', null, 'primary')
    color = 'peach'
  } else if (field === 'ready' && status(t) !== 'waiting') {
    heading = 'Ready to export'
    text = 'Both layouts fit and a demo link is present.'
    color = 'mint'
    symbol = 'ready'
    buttons =
      teamButton('edit', 'Edit details', 'edit', 'text') + teamButton('late', 'Request update', 'link')
  } else if (field === 'title') {
    heading = 'Official title too wide'
    text = 'Review the title before requesting any other changes.'
    buttons = teamButton('edit', 'Edit title', 'edit', 'primary')
  } else if (status(t) === 'waiting') {
    heading = 'Request link active'
    text = `${labelFor[t.link.field]} · Expires ${date(t.link.expires)}. ${field === 'ready' ? 'Exports keep the approved version.' : 'Only works on this computer.'}`
    buttons =
      teamButton('revoke', 'Revoke', null, 'text') + teamButton('manage', 'Manage link', 'link', 'primary')
    symbol = 'clock'
  } else {
    const card = field === 'label'
    heading = card ? 'Shorter label needed' : t.demo_url ? 'Check the demo link' : 'Demo link missing'
    text = card
      ? `The label exceeds the card by ${pt(t.checks.label.used - t.checks.label.limit)} pt. The official title stays unchanged.`
      : 'Add an HTTPS link for the demo button on the finalist slide.'
    buttons =
      teamButton('fix', 'Fix myself', null, 'text') + teamButton('request', 'Request here', 'link', 'primary')
  }
  return `<div class="action-box ${color}"><div class="prompt">${icon(symbol, 20)}<div><h3>${heading}</h3><p>${text}</p></div></div>
    <div class="actions">${buttons}</div></div>`
}
function records() {
  const history = tab === 'Activity'
  const rows = history ? data.history : data.exports
  return `<section class="panel records"><h2>${tab}</h2>${
    rows
      .map((r) => {
        const stale = !history && data.version !== r.version
        const diffs = r.before
          ? keys
              .filter((k) => r.before[k] !== r.after[k])
              .map((k) => `<p>${labelFor[k]} · ${esc(r.before[k] || '—')} → ${esc(r.after[k] || '—')}</p>`)
              .join('')
          : ''
        return `<div class="record row"><div>${r.team_id ? titleTag(r) : ''}
      <b>${history ? esc(r.title) : `Export #${r.id} · ${r.count} teams`}</b>
      ${history ? '' : `<span class="badge ${stale ? 'warn' : 'good'}">${stale ? 'Outdated' : 'Current'}</span>`}
      <small>${date(history ? r.time : r.created)}</small>${diffs}</div>
      ${
        history
          ? r.team_id
            ? teamButton('team', 'View team', 'chevron', 'text', `data-id="${esc(r.team_id)}"`)
            : ''
          : teamButton('file', 'Download', 'download', '', `data-id="${r.id}"`)
      }</div>`
      })
      .join('') ||
    `<p class="empty">${history ? 'Changes and requests will appear here.' : 'Export ready teams to save a downloadable copy here.'}</p>`
  }</section>`
}
function compare(before, after) {
  return `<div class="changes"><div class="muted">Current</div><div class="muted">Proposed</div>${keys
    .filter((k) => before[k] !== after[k])
    .map(
      (k) =>
        `<div><small>${labelFor[k]}</small>${esc(before[k] || (k === 'label' ? before.title : 'Missing'))}</div>
     <div><small>${labelFor[k]}</small><b>${esc(after[k] || (k === 'label' ? after.title : 'Missing'))}</b></div>`,
    )
    .join('')}</div>`
}
function edit(only) {
  const fields = only ? [only] : keys
  modal(
    only ? `Update ${labelFor[only].toLowerCase()}` : 'Edit team details',
    `
    <p>${esc(team.team_id)} · ${esc(team.title)}</p>
    <form id="edit-form">${fields
      .map(
        (k) => `<label>${labelFor[k]}
    <input name="${k}" maxlength="${k === 'demo_url' ? 1024 : 160}" ${k === 'label' ? 'placeholder="Use official title"' : ''} value="${esc(team[k])}"></label>`,
      )
      .join('')}
    <div id="live"></div><div class="footer"><button class="primary">Review change</button></div></form>`,
  )
  const form = $('#edit-form')
  function edits() {
    return Object.fromEntries(
      [...new FormData(form)].map(([k, v]) => [k, v.trim()]).filter(([k, v]) => team[k] !== v),
    )
  }
  function update() {
    const changed = { ...team, ...edits() }
    if (only !== 'demo_url') {
      $('#live').innerHTML = '<div></div>'
      const title = document.activeElement?.name === 'title'
      livePreview(
        title ? data.layouts.slide : data.layouts.card,
        changed,
        title ? 'title' : 'label',
        $('#live div'),
      )
    }
    $('#edit-form button').disabled = !Object.keys(edits()).length
  }
  form.oninput = update
  form.onfocusin = update
  update()
  form.onsubmit = (e) => {
    e.preventDefault()
    review(edits())
  }
}
function review(changes) {
  const contributor = !changes
  const delta = changes || team.proposal,
    updated = { ...team, ...delta }
  const field = delta.label !== undefined ? 'label' : 'title'
  modal(
    'Review change',
    `<p>${esc(team.team_id)} · ${esc(team.title)}</p>${compare(team, updated)}
    <div class="solo">${art(data.layouts[field === 'label' ? 'card' : 'slide'], updated, field)}</div>
    <p>${delta.title !== undefined ? (updated.label ? 'The existing card label will be kept.' : 'The title also supplies the table card label.') : field === 'label' ? 'Only the table card changes.' : 'The demo button on the slide will use this link.'}
    ${team.link ? 'The current request link will close.' : ''}</p>
    <div class="footer">${contributor ? teamButton('decline', 'Decline') : teamButton('edit', 'Back')}
    <button class="primary" id="apply">${icon('check')}Approve change</button></div>`,
  )
  $('#apply').onclick = () =>
    run(() =>
      mutate(contributor ? 'accept' : 'edit', contributor ? {} : { edits: changes }, 'Change applied'),
    )
}
async function mutate(action, params = {}, message = '') {
  const response = await api(`${endpoint()}/teams/${team.team_id}`, {
    action,
    revision: team.revision,
    ...params,
  })
  linkCache.delete(`${data.id}/${team.team_id}`)
  dialog.close()
  await refresh()
  if (message) notify(message)
  return response
}
function showLink() {
  const url = linkCache.get(`${data.id}/${team.team_id}`)
  const field = team.link.field
  modal(
    'Request here',
    `<p>${esc(team.team_id)} · ${esc(team.title)}</p>
    <div class="request-label"><b>${field === 'label' ? 'Choose your card label' : 'Submit your demo link'}</b>
    <p>The contributor can only submit a ${field === 'label' ? 'card label' : 'demo link'} for this team. You review the response.</p></div>
    <p>One use · Expires ${date(team.link.expires)}. This link only works on this computer.</p>
    ${
      url
        ? `<label>Private link<input readonly id="url" value="${esc(url)}"></label><div class="footer">
      <a class="btn" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${icon('external')}Open as contributor</a>
      ${teamButton('copy', 'Copy link', 'copy', 'primary')}</div>`
        : `<p>The original link is hidden after a reload. Creating a replacement invalidates it.</p>
      <div class="footer">${teamButton('request', 'Replace link', 'link', 'primary')}</div>`
    }`,
  )
}
function importForm() {
  importing = null
  modal(
    'Import batch',
    `<p>Match a roster and responses by team ID. Use the sample designs or choose two one-slide PowerPoint examples.</p>
    ${teamButton('examples', 'Download sample files', 'download', 'text secondary')}
    <form id="import"><label>Batch name<input name="name" required maxlength="55" placeholder="Student showcase"></label>
    <div class="pair">${[
      ['roster.csv', 'Roster'],
      ['responses.csv', 'Responses'],
      ['slide.pptx', 'Finalist slide'],
      ['card.pptx', 'Table card'],
    ]
      .map(
        ([name, title]) =>
          `<label>${title} <small>${name.endsWith('csv') ? 'CSV' : 'PPTX · optional'}</small><input name="${name}" type="file" accept=".${name.split('.')[1]}" ${name.endsWith('csv') ? 'required' : ''}></label>`,
      )
      .join('')}</div>
    <p>Use UTF-8 CSV files with the sample headers. Each PPTX needs a full-page background picture and simple DM Sans text boxes. Use only synthetic or anonymised data and shared artwork.</p>
    <div class="footer"><button class="primary">Preview mapping ${icon('chevron')}</button></div></form>`,
    true,
  )
  $('#import').onsubmit = (e) => {
    e.preventDefault()
    run(async () => {
      importing = new FormData(e.target)
      for (const [name, file] of [...importing])
        if (file instanceof File && !file.name) importing.delete(name)
      const info = await api('/api/inspect', importing)
      modal(
        'Confirm field mapping',
        `<p>${info.count} teams · Match each field to a text box in your example. Check that unmapped text and artwork are safe for all teams to see.</p>
      <form id="mapping"><div class="pair">${['slide', 'card']
        .map((kind) => {
          const layout = info.layouts[kind]
          return `<div><h3>${kind === 'slide' ? 'Finalist slide' : 'Table card'}</h3>${art(layout, {}, null, false)}
        ${Object.entries(info.mapping[kind])
          .map(
            ([k, n]) => `<label>${labelFor[k]}<select required name="${kind}-${k}">
          <option value="">Choose a text box</option>${layout.boxes
            .map(
              (box, i) =>
                `<option value="${i}" ${i === n ? 'selected' : ''}>${i + 1} · ${esc(box.text)}</option>`,
            )
            .join('')}</select></label>`,
          )
          .join('')}</div>`
        })
        .join(
          '',
        )}</div><div class="footer">${teamButton('import', 'Back')}<button class="primary">Create batch</button></div></form>`,
        true,
      )
      $('#mapping').onsubmit = (event) => {
        event.preventDefault()
        run(async () => {
          const mapping = { card: {}, slide: {} }
          for (const [key, value] of new FormData(event.target)) {
            const [kind, k] = key.split('-')
            mapping[kind][k] = Number(value)
          }
          importing.set('mapping', JSON.stringify(mapping))
          const saved = await api('/api/import', importing)
          importing = null
          dialog.close()
          await refresh(saved.id, true)
        })
      }
    })
  }
}
async function handleAction({ act, id, name }) {
  if (act === 'close') {
    dialog.close()
    return
  }
  if (act === 'tab') {
    tab = name
    render()
    return
  }
  if (act === 'projects') {
    modal(
      'Your batches',
      `${data.projects
        .map(
          (p) => `<button class="batch" data-act="switch" data-id="${p.id}">
    <span>${esc(p.name)} <small> #${p.id}${p.sample ? ' · Sample' : ''}</small></span>${icon(data.id === p.id ? 'check' : 'chevron')}</button>`,
        )
        .join('')}
    <div class="footer">${teamButton('sample', 'New sample', 'plus')}${teamButton('import', 'Import batch', 'upload', 'primary')}</div>`,
    )
  }
  if (act === 'switch' || act === 'sample') {
    const next = act === 'sample' ? (await api('/api/sample', {})).id : id
    dialog.close()
    await refresh(next, true)
  }
  if (act === 'search' || act === 'clear') {
    const open = $('.search').hidden
    $('.search').hidden = !open
    if (open) $('#search').focus()
    else {
      search = ''
      $('#search').value = ''
      list()
    }
  }
  if (act === 'filter') {
    filter = name
    document
      .querySelectorAll('.filters button')
      .forEach((el) => el.classList.toggle('selected', el.dataset.name === filter))
    list(true)
    $('#rows').scrollTop = 0
  }
  if (['team', 'prev', 'next'].includes(act)) {
    team = act === 'team' ? toTeam(id) : visible[visible.indexOf(team) + (act === 'prev' ? -1 : 1)]
    if (tab !== 'Workspace') {
      tab = 'Workspace'
      search = ''
      filter = 'all'
      render()
    } else list()
    $('.team.active')?.scrollIntoView({ block: 'nearest' })
    if (matchMedia('(max-width:840px)').matches)
      $('.inspector').scrollIntoView({ block: 'start', behavior: 'smooth' })
  }
  if (act === 'zoom') {
    const card = name === 'card'
    modal(
      card ? 'Table card' : 'Finalist slide',
      `<div class="zoom">${art(data.layouts[name], team, card ? 'label' : 'title')}</div>
      <div class="caption">${metric(team.checks[card ? 'label' : 'title'])}</div>`,
      true,
    )
  }
  if (act === 'edit' || act === 'fix') edit(act === 'fix' ? issue(team) : null)
  if (act === 'review') review()
  if (act === 'resolve')
    modal(
      'Compare responses',
      `<p>Choose the response to keep for ${esc(team.team_id)}. The other version remains in the undo history.</p>
    ${team.choices
      .map(
        (c) => `<button class="choice" data-act="choose" data-id="${c.row}">
      <small>Responses · row ${c.row}</small><b>${esc(c.title)}</b>${esc(c.demo_url || 'No demo link')}${icon('chevron')}</button>`,
      )
      .join('')}`,
    )
  if (act === 'choose') await mutate('resolve', { row: Number(id) }, 'Response selected')
  if (act === 'decline') await mutate('decline', {}, 'Correction declined')
  if (act === 'undo') {
    const change = data.history.find((e) => e.team_id === team.team_id && e.undoable)
    modal(
      'Undo last change?',
      `<p>${esc(team.team_id)} · ${esc(change.title)}${team.link ? ' · This also closes the current link.' : ''}</p>
    ${compare(team, change.before)}<div class="footer">${teamButton('confirmUndo', 'Undo change', 'undo', 'primary')}</div>`,
    )
  }
  if (act === 'confirmUndo') await mutate('undo', {}, 'Change undone')
  if (act === 'late') {
    modal(
      'Request an update',
      `<p>${esc(team.team_id)} · ${esc(team.title)}</p>
      <p>Choose one field for the team to update. The approved version stays in exports until you accept a change.</p>
      ${['label', 'demo_url'].map((k) => teamButton('request', labelFor[k], k === 'label' ? 'card' : 'link', 'batch', `data-name="${k}"`)).join('')}`,
    )
  }
  if (act === 'request') {
    const result = await mutate('request', { field: name || team.link?.field || issue(team) })
    linkCache.set(`${data.id}/${team.team_id}`, location.origin + '/contribute#' + result.token)
    showLink()
  }
  if (act === 'manage') showLink()
  if (act === 'revoke') await mutate('revoke', {}, 'Request revoked')
  if (act === 'copy') {
    $('#url').select()
    try {
      await navigator.clipboard.writeText($('#url').value)
      $('[data-act=copy]').textContent = 'Copied'
    } catch {
      throw Error('Use Ctrl+C to copy the selected link.')
    }
  }
  if (act === 'import') importForm()
  if (act === 'examples') await download('/api/examples', 'FuturePaste-sample.zip')
  if (act === 'export') {
    modal(
      'Export ready teams',
      `<p><b>${readyCount} of ${ordered.length} teams</b> will be included in roster order. ${ordered.length - readyCount} unresolved teams will be left out.</p>
      <div class="request-label"><b>Finalist slides and table cards</b><p>The ZIP contains two editable PowerPoint decks, PDF proofs with embedded fonts and a list of included IDs.</p></div>
      <p>PowerPoint can render fonts differently. Check the PDF proofs before printing. Earlier downloads must be replaced manually after changes.</p>
      <div class="footer">${teamButton('close', 'Cancel')}${teamButton('generate', 'Download ZIP', 'download', 'primary')}</div>`,
    )
  }
  if (act === 'generate') {
    const button = $('[data-act=generate]')
    button.disabled = true
    button.textContent = 'Preparing files…'
    try {
      const result = await api(endpoint() + '/export', { version: data.version })
      await handleAction({ act: 'file', id: result.id })
      dialog.close()
      await refresh()
      notify('Export saved in Exports')
    } finally {
      button.disabled = false
      button.textContent = 'Download ZIP'
    }
  }
  if (act === 'file') await download('/api/files/' + id, 'FuturePaste-' + id + '.zip')
}
async function run(fn) {
  if (busy) return
  busy = true
  try {
    await fn()
  } catch (err) {
    if (err.status === 409) {
      dialog.close()
      await refresh()
    }
    failure(err)
  } finally {
    busy = false
  }
}
async function sync() {
  if (guest || !data || busy || dialog.open || document.hidden || document.activeElement === $('#search'))
    return
  try {
    const { revision } = await api(endpoint() + '/revision')
    if (
      !busy &&
      !dialog.open &&
      (revision !== data.revision || data.teams.some((t) => t.link && t.link.expires <= Date.now() / 1000))
    )
      await refresh()
  } catch (err) {
    if (err.status === 401) notice('Workspace locked', err.message)
  }
}
document.addEventListener('click', (e) => {
  const button = e.target.closest('[data-act]')
  if (button) run(() => handleAction(button.dataset))
})
dialog.addEventListener('close', () => {
  importing = null
  setTimeout(sync, 150)
})
async function start() {
  await Promise.all(['400', '700'].map((weight) => document.fonts.load(`${weight} 16px "DM Sans"`)))
  if (guest) return contribution()
  await refresh()
  window.addEventListener('focus', sync)
  setInterval(sync, 4500)
}
start().catch((err) => notice(guest ? 'Link unavailable' : 'Workspace unavailable', err.message))
