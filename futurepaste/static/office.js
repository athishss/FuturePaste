// The workspace asks for sections, a location label and a before/after preview.
export const office = {
  docx: {
    sections: (doc) => doc.structure.blocks,
    location: (item) => item.name,
    preview(doc, edits, changes, { wordPage }) {
      return `<div class="comparison word-compare"><div>Current${wordPage(doc, true)}</div><div>Proposed${wordPage(doc, true, changes)}</div></div>`
    },
  },
  pptx: {
    sections: (doc) => doc.structure.slides,
    location: (t) => 'Slide ' + t.slide + ' · ' + (t.line !== undefined ? t.name : t.kind),
    preview(doc, edits, changes, { slideMap }) {
      return [...new Set(edits.map(([key]) => doc.elements.get(key).slide))]
        .map((n) => {
          const slide = doc.structure.slides[n - 1]
          return `<h3>Slide ${n}</h3><div class="comparison"><div>Current${slideMap(slide, true, {}, doc)}</div><div>Proposed${slideMap(slide, true, changes, doc)}</div></div>`
        })
        .join('')
    },
  },
}
