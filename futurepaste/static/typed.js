import { $, dialog, api, modal, esc, notify } from './common.js'

export function editAnswer({ match, reservation, did, versions, location, groupDetails, run, refresh }) {
  const original = {
    id: match.id,
    version: versions[did],
    versions,
    revisions: { [match.id]: match.revision },
  }
  const endpoint = '/api/documents/' + did + '/review'
  const evidence = `<h3>${esc(reservation.instruction)}</h3>
    <p>${esc(match.name)} · ${esc(match.state)} · ${esc(match.reason)}</p>
    ${match.quotes.map((q) => '<blockquote>' + esc(q) + '</blockquote>').join('')}`
  const shared = (key) => (key.includes(':') ? key : reservation.doc + ':' + key)
  const fields = match.editableGroups.map((keys, i) => {
    const item = reservation.targets.find((t) => t.anchor === shared(keys[0]))
    const label = item.comparison ? 'Comparison sentence' : item.format || 'Your text'
    return `<label>${esc(label)} · ${keys.length} ${keys.length === 1 ? 'place' : 'places'}
       <input required maxlength="400" autocomplete="off" name="typed${i}" placeholder="Enter the value to use">
       <small>${esc(keys.map((k) => location(shared(k))).join(' · '))}</small></label>`
  })
  const form = (values = []) => {
    modal(
      'Type your own answer',
      evidence +
        `<form id="typed-form">
      <p>These edits stay local. Check the quote yourself. Your answer will be labelled “Typed by you”.</p>
      ${fields.join('')}
      <label class="tick"><input type="checkbox" required id="read-quote">I reviewed the source and any warnings.</label>
      <div class="footer"><button class="primary" type="submit">Preview my answer</button></div></form>`,
    )
    const inputs = [...dialog.querySelectorAll('input[name]')]
    inputs.forEach((el, i) => (el.value = values[i] || ''))
    $('#typed-form').onsubmit = (e) => {
      e.preventDefault()
      run(async () => {
        const values = inputs.map((el) => el.value)
        const preview = await api(endpoint, { ...original, action: 'preview-typed', values })
        const changes = Object.fromEntries(Object.entries(preview.changes).map(([k, v]) => [shared(k), v]))
        const labels = Object.fromEntries(
          Object.keys(changes).map((k) => [k, { label: 'Typed by you', quotes: [] }]),
        )
        modal(
          'Typed by you',
          evidence +
            `<p>Check every change. This replaces the suggestion for this source.</p>
          ${groupDetails({ ...match, changes, labels })}
          <div class="footer"><button id="revise">Edit</button><button class="primary" id="commit-typed">Approve my answer</button></div>`,
          true,
        )
        $('#revise').onclick = () => form(values)
        $('#commit-typed').onclick = () =>
          run(async () => {
            await api(endpoint, {
              ...original,
              action: 'apply-typed',
              values,
              readQuote: true,
              review: preview.review,
            })
            dialog.close()
            await refresh()
            notify('Your answer was applied.')
          })
      })
    }
  }
  form()
}
