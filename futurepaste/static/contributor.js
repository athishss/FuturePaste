import { $, main, esc, date, icon, api, notice, livePreview } from './common.js'

export async function contribution() {
  const t = await api('/contribution')
  const label = t.field === 'label'
  document.title = 'FuturePaste · ' + t.team_id
  main.innerHTML = `<section class="guest"><div class="eyebrow">Team ${esc(t.team_id)} · Correction request</div>
    <h1>${label ? 'Choose your card label' : 'Submit your demo link'}</h1>
    <p>${label ? `The full title <b>${esc(t.title)}</b> stays on the slide. Choose the wording for your table card.` : `Where should the demo button on your slide take visitors?`}</p>
    <div class="solo"></div><form id="reply">
    <label>${label ? 'Table card label' : 'HTTPS demo link'}<input id="answer" required maxlength="${label ? 160 : 1024}" type="${label ? 'text' : 'url'}"
     placeholder="${label ? 'Enter a display label' : 'https://example.org/demo'}" value="${esc(t.label || '')}" autocomplete="off"></label>
    <p id="hint" role="status"></p>
    <button class="primary full" type="submit" disabled>${icon('check')}${label ? 'Approve label and submit' : 'Submit link for review'}</button>
    </form><small>Single use · Expires ${date(t.expires)} on this computer.</small></section>`
  const input = $('#answer'),
    button = $('form button')
  function preview() {
    const value = input.value.trim()
    const fits = livePreview(
      t.layout,
      { ...t, label: label ? value : '' },
      label ? 'label' : 'title',
      $('.solo'),
    )
    $('#hint').textContent = label
      ? fits
        ? 'The label fits the card.'
        : 'Shorten the label until it fits the marked area.'
      : 'Only the organiser can apply your change.'
    button.disabled = !value || (label && (!fits || value === t.label))
  }
  input.oninput = preview
  preview()
  $('#reply').onsubmit = async (e) => {
    e.preventDefault()
    button.disabled = true
    try {
      await api('/contribution', { value: input.value.trim() })
      notice('Sent for review', 'The organiser will review your correction. You can close this tab.', 'ready')
    } catch (error) {
      if (error.status === 410) notice('Link unavailable', error.message)
      else {
        $('#hint').textContent = error.message
        button.disabled = false
      }
    }
  }
}
