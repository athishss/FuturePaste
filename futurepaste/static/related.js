import { api, esc } from './common.js'

// Only the selected address and instruction go to the local workspace. Destination
// labels are used for display here and are never used as model output instructions.
export function discovery() {
  let timer,
    sequence = 0,
    enabled = true
  const excluded = new Set()
  function reset() {
    clearTimeout(timer)
    sequence++
    excluded.clear()
    enabled = true
  }
  function payload() {
    return { discover: enabled, exclude: [...excluded] }
  }
  const markup = () => `<div class="discovery">
    <label class="tick"><input id="include-related" type="checkbox" ${enabled ? 'checked' : ''}>Find related places in my files</label>
    <div id="related" role="status"></div></div>`
  function update(root, seed, instruction, version) {
    if (!root) return
    const id = ++sequence
    clearTimeout(timer)
    const toggle = root.querySelector('input')
    const panel = root.querySelector('#related')
    toggle.onchange = () => {
      enabled = toggle.checked
      update(root, seed, instruction, version)
    }
    panel.textContent = enabled
      ? instruction.trim()
        ? 'Checking imported copies locally…'
        : 'Only imported working copies are checked.'
      : 'Only this destination will be updated.'
    if (!enabled || !instruction.trim()) return
    timer = setTimeout(async () => {
      if (!panel.isConnected) return
      try {
        const { links } = await api('/api/documents/' + seed.doc + '/discover', {
          anchor: seed.local,
          instruction,
          version,
        })
        if (id !== sequence || !panel.isConnected) return
        if (!links.length) {
          panel.textContent = 'No clear matches. You can still select more places.'
          return
        }
        const total = () => links.filter((link) => !excluded.has(link.id)).length
        const summary = () =>
          total() + ' more ' + (total() === 1 ? 'place' : 'places') + ' included · Review links'
        panel.innerHTML = `<details><summary>${summary()}</summary>${links
          .map(
            (link) => `
          <label class="tick"><input type="checkbox" data-related="${esc(link.id)}" ${excluded.has(link.id) ? '' : 'checked'}>
          <span><b>${esc(link.name)}</b> · ${link.slide ? 'Slide ' + link.slide + ' · ' : ''}${esc(link.location)}<small>${esc(link.reason)}</small></span></label>`,
          )
          .join('')}</details>`
        panel.onchange = (e) => {
          const key = e.target.dataset.related
          if (!key) return
          if (e.target.checked) excluded.delete(key)
          else excluded.add(key)
          panel.querySelector('summary').textContent = summary()
        }
      } catch {
        if (id === sequence) panel.textContent = 'Could not preview links. Saving checks the files again.'
      }
    }, 300)
  }
  return { reset, markup, update, payload }
}
