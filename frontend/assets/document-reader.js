/* Render published corpus material as readable Markdown rather than a raw
 * text dump. Tables remain tables, which is essential for the D1 ledger. */
(() => {
  'use strict';
  const markdown = (text, entityIds) => {
    const lines = String(text || '').split(/\r?\n/), html = [];
    const mark = value => markText(value, entityIds || []);
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i += 1; continue; }
      if (line.startsWith('# ')) { html.push(`<h2>${mark(line.slice(2))}</h2>`); i += 1; continue; }
      if (/^\|.*\|\s*$/.test(line) && /^\|[-| :]+\|\s*$/.test(lines[i + 1] || '')) {
        const fields = row => row.split('|').slice(1, -1).map(cell => cell.trim());
        const header = fields(line), rows = []; i += 2;
        while (i < lines.length && /^\|.*\|\s*$/.test(lines[i])) { rows.push(fields(lines[i])); i += 1; }
        html.push(`<div class="source-table-scroll"><table class="source-table"><thead><tr>${header.map(value => `<th>${mark(value)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(value => `<td>${mark(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
        continue;
      }
      const paragraph = [line]; i += 1;
      while (i < lines.length && lines[i].trim() && !lines[i].startsWith('# ') && !/^\|.*\|\s*$/.test(lines[i])) paragraph.push(lines[i++]);
      html.push(`<p>${mark(paragraph.join(' '))}</p>`);
    }
    return html.join('');
  };
  renderDocs = () => {
    if (!result?.documents) return;
    const list = $('#doc-list');
    list.innerHTML = result.documents.map((doc, index) => `<div class="doc-row ${index === currentDoc ? 'selected' : ''}" data-doc="${index}"><span class="doc-count">${doc.chunks.length} sections</span><b>${esc(doc.title)}</b><small>${esc(doc.id)} · ${esc(doc.type)} · ${esc(doc.date || 'curated corpus')}</small></div>`).join('');
    list.onclick = event => { const row = event.target.closest('[data-doc]'); if (row) { currentDoc = Number(row.dataset.doc); renderDocs(); } };
    const doc = result.documents[currentDoc];
    $('#reader-title').textContent = doc.title;
    $('#reader-type').textContent = doc.type.toUpperCase();
    $('#reader-id').textContent = `${doc.id} · ${doc.date || ''}`;
    $('#reader-content').innerHTML = doc.chunks.map(chunk => `<div class="reader-chunk" id="${esc(chunk.id)}"><div class="chunk-meta"><span>${esc(chunk.id)}</span><span>${chunk.entities.length} entity mentions · ${chunk.relations.length} relationships</span></div>${markdown(chunk.text, chunk.entities)}</div>`).join('');
  };
  if (result) renderDocs();
})();
