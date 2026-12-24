import { $, dialog, api, modal, esc, notify } from './common.js'
export async function reviewLatest(file, { id, documentName, btn, pictureTag, run, choose }) {
  const endpoint = '/api/documents/' + id + '/refresh'
  const form = new FormData()
  form.set('file', file)
  const preview = await api(endpoint, form)
  const options = new Map(preview.options.map((o) => [o.key, o]))
  modal(
    'Review the latest version',
    `<form id="refresh-form">
    <p>Replace <b>${esc(documentName)} · v${preview.version}</b> with <b>${esc(file.name)}</b>. Original placeholders keep your approved updates. Choose which version to keep for conflicting edits.</p>
    <div class="info">Check every suggested match. Old proposals close, shared destination context resets for this file, and earlier linked changes can no longer be undone. Download the previous working copy in Review.</div>
    ${
      preview.rows
        .map(
          (r, i) => `<section class="mapping"><b>${esc(r.instruction)}</b>
    <small>Previous · ${esc(r.label)}</small>
    ${r.picture ? pictureTag(r.digest, r.preview) : ''}
    <label>${r.suggested ? 'Suggested match · verify' : 'Choose a destination'}<select required data-map="${i}">
    <option value="">Choose a location</option>${r.stopped ? '<option value="drop">Leave this stopped edit in the backup only</option>' : ''}${preview.options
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
    const values = fields.map((s) => s.value).filter((v) => v !== 'drop')
    for (const field of fields) {
      const r = preview.rows[Number(field.dataset.map)]
      const o = options.get(field.value)
      const display = field.closest('.mapping').querySelector('.incoming')
      if (display.dataset.key === field.value) continue
      display.dataset.key = field.value
      let note = ''
      if (o && r.approved) {
        if (r.comparisonChanged && o.signature !== r.approved)
          note =
            '<label>The comparison table changed. The earlier summary stays in the backup.<select required data-conflict><option value="">Review the comparison</option><option value="incoming">Keep incoming text</option></select></label>'
        else if (r.comparisonChanged) note = '<b>The comparison table changed. Check the existing summary before sharing.</b>'
        else if (o.signature === r.approved) note = '<b>Already up to date</b>'
        else if (o.signature === r.original) note = '<b>Keeping your approved update</b>'
        else
          note =
            '<label>Conflicting edit<select required data-conflict><option value="">Choose which version to keep</option><option value="approved">Keep approved value</option><option value="incoming">Keep incoming edit</option></select></label>'
      }
      display.innerHTML = o
        ? esc(o.label) + (o.picture ? pictureTag(null, o.preview) : '') + '<div>' + note + '</div>'
        : ''
    }
    const message = values.includes('')
      ? 'Choose a destination for each unresolved item.'
      : new Set(values).size !== values.length
        ? 'Choose a different destination for each item.'
        : dialog.querySelector('[data-conflict]:invalid')
          ? 'Resolve the conflicting edits above.'
          : ''
    $('#map-note').textContent = message
    $('#refresh-form button[type=submit]').disabled = !!message
  }
  checkMap()
  $('#refresh-form').onchange = checkMap
  $('#refresh-form').onsubmit = (e) => {
    e.preventDefault()
    run(async () => {
      const mapping = {},
        choices = {}
      fields.forEach((field, i) => {
        const key = preview.rows[i].key
        mapping[key] = field.value === 'drop' ? null : field.value
        const choice = field.closest('.mapping').querySelector('[data-conflict]')
        if (choice) choices[key] = choice.value
      })
      form.set('decision', JSON.stringify({ review: preview.review, mapping, choices }))
      const result = await api(endpoint, form)
      await choose(id)
      notify(
        (result.carried ? 'Kept ' + result.carried + ' approved updates.' : 'Latest version saved.') +
          ' The previous copy is in Review.',
      )
    })
  }
}
