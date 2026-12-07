/* Scope the corpus workspace to the selected business database. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));
  const API = '/api/demo/business/databases';
  const CURRENT = 'uniview_current';
  let databases = [], activeId = CURRENT, workspace = null, activeDocument = 0, constructionRun = null, ontologyFilter = 'all', operationalGraph = null;
  const VIEW_ORDER = ['spatial', 'time', 'relation', 'metric'];
  const VIEW_LABELS = {spatial: 'Spatial', time: 'Time', relation: 'Relations', metric: 'Indicators'};

  const selected = () => databases.find(item => item.id === activeId);
  const displayTime = document => [document.valid_from, document.valid_to].filter(Boolean).join(' → ') || document.observed_at || document.ingested_at || '';
  const documentTitle = (document, index = 0) => {
    const title = String(document?.title || '').trim();
    return title && title !== 'Uploaded source record' ? title : `Source record ${index + 1}`;
  };
  const signatureFor = candidate => candidate.parent_or_signature || candidate.signature || {};
  const structureFor = candidate => {
    const signature = signatureFor(candidate);
    if (candidate.kind === 'atomic_class' || candidate.kind === 'entity_class') return `subClassOf ${signature.parent || 'Entity'}`;
    if (candidate.kind === 'defined_class') return signature.definition || candidate.definition || 'Defined by registered conditions';
    if (candidate.kind === 'relation') return `${(signature.domain || []).join(' | ')} → ${(signature.range || []).join(' | ')}`;
    if (candidate.kind === 'attribute') return `${(signature.domain || []).join(' | ')} → ${signature.datatype || 'string'}`;
    if (candidate.kind === 'vocabulary_alias') {
      const aliases = signature.aliases || candidate.aliases || [];
      const mapped = signature.mapped_attribute || signature.mapped_class || candidate.mapped_attribute || candidate.mapped_class || 'registered term';
      return `${aliases.slice(0, 3).join(' · ')} → ${mapped}`;
    }
    if (candidate.kind === 'constraint') return signature.expression || signature.rule || candidate.expression || candidate.rule || 'Registered validation rule';
    if (candidate.kind === 'instance_triple') return `${signature.subject_class || 'Entity'} → ${signature.object_class || 'Entity'}`;
    if (candidate.kind === 'attribute_fact') return `${signature.subject_class || 'Entity'} → literal`;
    return '';
  };

  function viewTagsFor(item) {
    const signature = signatureFor(item);
    const raw = (item.suggested_view_tags || item.view_tags || []).map(tag => tag === 'evidence' ? 'relation' : tag);
    const tags = new Set(raw.filter(tag => VIEW_ORDER.includes(tag)));
    const text = `${item.label || ''} ${item.proposed_id || item.id || ''} ${JSON.stringify(signature)}`.toLowerCase();
    if (!tags.size) {
      if (item.kind === 'relation' || item.kind === 'instance_triple') tags.add('relation');
      if (item.kind === 'attribute' || item.kind === 'attribute_fact') {
        if (/(date|time|start|end|window|duration)/.test(text)) tags.add('time');
        if (/(value|flow|volume|level|distance|chainage|rate|nitrogen|ammonia|conductivity|chloride|decimal|integer|metric)/.test(text)) tags.add('metric');
      }
      if (/(river|reach|upstream|downstream|located|chainage|distance|spatial|confluence|gate)/.test(text)) tags.add('spatial');
    }
    return VIEW_ORDER.filter(tag => tags.has(tag));
  }

  function viewTagsMarkup(item) {
    return viewTagsFor(item).map(tag => `<i class="ontology-view-tag ${esc(tag)}">${esc(VIEW_LABELS[tag])}</i>`).join('');
  }

  function publishedSignatureEditors(item, signature) {
    const itemId = item.candidate_id || item.proposed_id || item.id;
    if (item.kind === 'atomic_class' || item.kind === 'entity_class') return `<input data-published-signature="${esc(itemId)}" data-signature-key="parent" value="${esc(signature.parent || 'Entity')}" aria-label="Parent class">`;
    if (item.kind === 'defined_class') return `<input data-published-signature="${esc(itemId)}" data-signature-key="definition" value="${esc(signature.definition || item.definition || '')}" aria-label="Class definition">`;
    if (item.kind === 'relation') return `<input data-published-signature="${esc(itemId)}" data-signature-key="domain" value="${esc((signature.domain || []).join(' | '))}" aria-label="Relation domain"><input data-published-signature="${esc(itemId)}" data-signature-key="range" value="${esc((signature.range || []).join(' | '))}" aria-label="Relation range">`;
    if (item.kind === 'attribute') return `<input data-published-signature="${esc(itemId)}" data-signature-key="domain" value="${esc((signature.domain || []).join(' | '))}" aria-label="Attribute domain"><input data-published-signature="${esc(itemId)}" data-signature-key="datatype" value="${esc(signature.datatype || 'string')}" aria-label="Datatype">`;
    if (item.kind === 'vocabulary_alias') return `<input data-published-signature="${esc(itemId)}" data-signature-key="aliases" value="${esc((signature.aliases || []).join(' | '))}" aria-label="Aliases"><input data-published-signature="${esc(itemId)}" data-signature-key="mapped_class" value="${esc(signature.mapped_class || signature.mapped_attribute || '')}" aria-label="Canonical term">`;
    if (item.kind === 'constraint') return `<input data-published-signature="${esc(itemId)}" data-signature-key="expression" value="${esc(signature.expression || signature.rule || '')}" aria-label="Constraint expression">`;
    return '';
  }

  function schemaCard(item, editable = false) {
    const structure = structureFor(item);
    const tags = viewTagsMarkup(item);
    const itemId = item.candidate_id || item.proposed_id || item.id;
    const signature = signatureFor(item);
    const editor = editable && itemId ? `<details class="ontology-entry-editor"><summary>Edit</summary><div><input data-published-label="${esc(itemId)}" value="${esc(item.label || item.proposed_id || item.id)}" aria-label="Ontology label">${publishedSignatureEditors(item, signature)}<button type="button" data-published-save="${esc(itemId)}">Save</button></div></details>` : '';
    return `<article class="ontology-entry published ${esc(item.kind || '')}"><div><b>${esc(item.label || item.proposed_id || item.id)}</b>${structure ? `<span class="ontology-entry-structure">${esc(structure)}</span>` : ''}${tags ? `<span class="ontology-view-tags">${tags}</span>` : ''}</div>${editor}</article>`;
  }

  function schemaSection(items, heading = 'Published ontology', editable = activeId !== CURRENT) {
    if (!items.length) return '';
    const visibleItems = ontologyFilter === 'all' ? items : items.filter(item => viewTagsFor(item).includes(ontologyFilter));
    const groups = [
      [['atomic_class'], 'Atomic classes'], [['defined_class'], 'Defined classes'], [['entity_class'], 'Classes'],
      [['relation'], 'Relations'], [['attribute'], 'Attributes & units'], [['vocabulary_alias'], 'Vocabulary'], [['constraint'], 'Constraints'],
    ].map(([kinds, label]) => ({label, total: items.filter(item => kinds.includes(item.kind)), items: visibleItems.filter(item => kinds.includes(item.kind))}))
      .filter(group => group.total.length);
    const empty = visibleItems.length ? '' : '<div class="ontology-filter-empty">No items in this view.</div>';
    const countLabel = group => ontologyFilter === 'all'
      ? `${group.total.length}`
      : `${group.items.length} of ${group.total.length}`;
    return `<section class="database-schema ontology-browser"><h3>${heading}</h3>${empty}<div class="database-schema-groups ${visibleItems.length ? '' : 'is-empty'}">${groups.map((group, index) => `<details class="ontology-category" ${index === 0 ? 'open' : ''}><summary><span>${group.label}</span><b>${countLabel(group)}</b></summary>${group.items.length ? `<div class="ontology-entry-list">${group.items.map(item => schemaCard(item, editable)).join('')}</div>` : ''}</details>`).join('')}</div></section>`;
  }

  function candidateSignatureEditors(candidate, signature, ready) {
    if (candidate.kind === 'entity_class') {
      return `<input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="parent" value="${esc(signature.parent || 'Entity')}" aria-label="Parent class">`;
    }
    if (ready) return '';
    if (candidate.kind === 'attribute_fact') {
      return `<input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="subject_class" value="${esc(signature.subject_class || 'Entity')}" aria-label="Subject class">`;
    }
    if (candidate.kind === 'instance_triple') {
      return `<input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="subject_class" value="${esc(signature.subject_class || 'Entity')}" aria-label="Subject class"><input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="object_class" value="${esc(signature.object_class || 'Entity')}" aria-label="Object class">`;
    }
    if (candidate.kind === 'attribute') {
      return `<input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="domain" value="${esc((signature.domain || []).join(' | '))}" aria-label="Attribute domain"><input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="datatype" value="${esc(signature.datatype || 'string')}" aria-label="Datatype">`;
    }
    if (candidate.kind === 'relation') {
      return `<input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="domain" value="${esc((signature.domain || []).join(' | '))}" aria-label="Relation domain"><input data-construction-signature="${esc(candidate.candidate_id)}" data-signature-key="range" value="${esc((signature.range || []).join(' | '))}" aria-label="Relation range">`;
    }
    return '';
  }

  function setState(message, error = false) {
    const node = $('corpus-business-database-state');
    if (!node) return;
    node.textContent = message || '';
    node.classList.toggle('error', error);
  }

  function context() { $('corpus-database-context')?.replaceChildren(); }

  function documentForSource(source, documents = []) {
    const raw = String(source || '').trim();
    if (!raw) return null;
    const index = documents.findIndex(document => {
      const id = String(document.id || '').trim();
      return id === raw || (id && raw.startsWith(`${id} `));
    });
    return index >= 0 ? {document: documents[index], index} : null;
  }

  function factTermsFor(document, documents, facts) {
    const id = String(document?.id || '');
    const values = facts.filter(item => {
      const source = item.evidence?.[0]?.document_id || item.source || '';
      return String(source) === id || String(source).startsWith(`${id} `);
    }).flatMap(item => {
      const signature = signatureFor(item);
      return [signature.subject || item.subject, signature.object || signature.value || item.object];
    });
    return [...new Set(values.map(value => String(value || '').trim())
      .filter(value => value.length > 2 && value.length < 100 && !/^[-+]?\d+(\.\d+)?$/.test(value)))]
      .sort((a, b) => b.length - a.length);
  }

  function markSourceText(text, entityIds = [], terms = []) {
    if (entityIds?.length && typeof markText === 'function') return markText(text, entityIds);
    let html = esc(text);
    [...new Set(terms)].forEach(term => {
      const safe = esc(term);
      html = html.replaceAll(safe, `<span class="marked-entity">${safe}</span>`);
    });
    return html;
  }

  function renderMarkdown(text, entityIds, terms) {
    const lines = String(text || '').split(/\r?\n/), html = [];
    const mark = value => markSourceText(value, entityIds, terms);
    let index = 0;
    while (index < lines.length) {
      const line = lines[index];
      if (!line.trim()) { index += 1; continue; }
      if (line.startsWith('# ')) { html.push(`<h2>${mark(line.slice(2))}</h2>`); index += 1; continue; }
      if (/^\|.*\|\s*$/.test(line) && /^\|[-| :]+\|\s*$/.test(lines[index + 1] || '')) {
        const fields = row => row.split('|').slice(1, -1).map(cell => cell.trim());
        const header = fields(line), rows = [];
        index += 2;
        while (index < lines.length && /^\|.*\|\s*$/.test(lines[index])) { rows.push(fields(lines[index])); index += 1; }
        html.push(`<div class="source-table-scroll"><table class="source-table"><thead><tr>${header.map(value => `<th>${mark(value)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(value => `<td>${mark(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
        continue;
      }
      const paragraph = [line]; index += 1;
      while (index < lines.length && lines[index].trim() && !lines[index].startsWith('# ') && !/^\|.*\|\s*$/.test(lines[index])) paragraph.push(lines[index++]);
      html.push(`<p>${mark(paragraph.join(' '))}</p>`);
    }
    return html.join('');
  }

  function renderScopedDocuments(documents, facts = []) {
    const list = $('doc-list');
    if (!documents.length) {
      list.innerHTML = '<div class="empty-state">No documents</div>';
      $('reader-title').textContent = 'No source document';
      $('reader-type').textContent = 'DATABASE SOURCE';
      $('reader-id').textContent = '—';
      $('reader-content').innerHTML = '';
      return;
    }
    activeDocument = Math.max(0, Math.min(activeDocument, documents.length - 1));
    list.innerHTML = documents.map((document, index) => {
      const sectionCount = document.chunks?.length || 1;
      return `<button class="doc-row ${index === activeDocument ? 'selected' : ''}" type="button" data-business-document="${index}"><span class="doc-count">${sectionCount} section${sectionCount === 1 ? '' : 's'}</span><b>${esc(documentTitle(document, index))}</b><small>${esc(document.document_type || document.type || 'Source document')}${displayTime(document) ? ` · ${esc(displayTime(document))}` : ''}</small></button>`;
    }).join('');
    list.querySelectorAll('[data-business-document]').forEach(button => button.addEventListener('click', () => { activeDocument = Number(button.dataset.businessDocument); renderScopedDocuments(documents, facts); }));
    const document = documents[activeDocument];
    $('reader-title').textContent = documentTitle(document, activeDocument);
    $('reader-type').textContent = (document.document_type || document.type || 'Source document').toUpperCase();
    $('reader-id').textContent = displayTime(document) || 'Source text';
    const terms = factTermsFor(document, documents, facts);
    const chunks = document.chunks?.length ? document.chunks : [{text: document.text || '', entities: [], relations: []}];
    $('reader-content').innerHTML = chunks.map((chunk, index) => {
      const relationships = chunk.relations?.length || 0;
      const entities = chunk.entities?.length || terms.length;
      return `<article class="reader-chunk" id="source-section-${activeDocument}-${index}"><div class="chunk-meta"><span>Section ${index + 1}</span><span>${entities} entity mention${entities === 1 ? '' : 's'} · ${relationships} relationship${relationships === 1 ? '' : 's'}</span></div>${renderMarkdown(chunk.text || '', chunk.entities || [], terms)}</article>`;
    }).join('');
  }

  function renderIsolatedDocuments() { renderScopedDocuments(workspace?.documents || [], buildIsolatedFacts()); }

  function renderOperationalDocuments() {
    const documents = (result?.documents || []).map(document => ({
      id: document.id, title: document.title, document_type: document.type,
      observed_at: document.date, chunks: document.chunks || [], text: (document.chunks || []).map(chunk => chunk.text || '').join('\n\n'),
    }));
    renderScopedDocuments(documents, buildOperationalFacts());
  }

  function candidateCard(candidate) {
    const ready = candidate.validation?.status === 'validated';
    const signature = signatureFor(candidate);
    const structure = structureFor(candidate);
    const signatureEditors = candidateSignatureEditors(candidate, signature, ready);
    const tags = viewTagsMarkup(candidate);
    const selection = ready
      ? `<label class="database-candidate-choice"><input type="checkbox" data-construction-candidate value="${esc(candidate.candidate_id)}" checked aria-label="Include candidate"><span>Include</span></label>`
      : `<span class="database-review-badge">Review</span>`;
    return `<article class="database-candidate ${ready ? 'ready' : 'review'}">
      <div class="database-candidate-summary"><div class="database-candidate-copy"><b>${esc(candidate.label)}</b>${structure ? `<span class="database-candidate-structure">${esc(structure)}</span>` : ''}${tags ? `<span class="ontology-view-tags">${tags}</span>` : ''}</div><div class="database-candidate-actions">${selection}<details class="database-candidate-editor" ${ready ? '' : 'open'}><summary>${ready ? 'Edit' : 'Review & edit'}</summary><div><input data-construction-label="${esc(candidate.candidate_id)}" value="${esc(candidate.label)}" aria-label="Candidate label">${signatureEditors}<button type="button" data-construction-save="${esc(candidate.candidate_id)}">Update</button></div></details></div></div>
    </article>`;
  }

  function candidateSection(candidates) {
    if (!candidates.length) return '';
    const schema = candidates.filter(item => ['entity_class', 'defined_class', 'relation', 'attribute', 'vocabulary_alias', 'constraint'].includes(item.kind));
    const facts = candidates.filter(item => ['instance_triple', 'attribute_fact'].includes(item.kind));
    const group = (title, rows) => rows.length ? `<section><h3>${title}<span>${rows.length}</span></h3><div class="database-candidates">${rows.map(candidateCard).join('')}</div></section>` : '';
    return `<section class="database-schema database-proposed"><div class="database-proposed-head"><h3>Proposed changes</h3><span>${candidates.filter(item => item.validation?.status === 'validated').length} ready</span></div><div class="database-proposal-groups">${group('Ontology candidates', schema)}${group('Extracted facts', facts)}</div><button id="database-publish-ontology" class="primary-button" type="button" ${candidates.some(item => item.validation?.status === 'validated') ? '' : 'disabled'}>Publish selected</button></section>`;
  }

  function lifecycle(items, documents, candidates, sourceDocumentIds, evolution) {
    const counts = VIEW_ORDER.map(tag => ({tag, count: items.filter(item => viewTagsFor(item).includes(tag)).length + candidates.filter(item => viewTagsFor(item).includes(tag)).length}));
    const ready = candidates.filter(item => item.validation?.status === 'validated').length;
    const review = candidates.length - ready;
    const actionLabel = evolution
      ? `Extend ontology · ${sourceDocumentIds.length} new source${sourceDocumentIds.length === 1 ? '' : 's'}`
      : `Construct ontology · ${sourceDocumentIds.length} source${sourceDocumentIds.length === 1 ? '' : 's'}`;
    const action = sourceDocumentIds.length
      ? `<button id="database-build-ontology" class="primary-button" type="button" data-idle-label="${esc(actionLabel)}" data-source-document-ids='${esc(JSON.stringify(sourceDocumentIds))}'>${esc(actionLabel)}</button>`
      : '';
    return `<section class="ontology-lifecycle"><div class="ontology-lifecycle-head"><h3>Ontology workflow</h3>${action}</div><div class="ontology-lifecycle-steps"><div><span>Sources</span><b>${documents.length}</b></div><i>→</i><div><span>Candidate</span><b>${candidates.length || '—'}</b></div><i>→</i><div><span>Review</span><b>${candidates.length ? `${ready}/${candidates.length}` : '—'}</b></div><i>→</i><div><span>Published</span><b>${items.length}</b></div></div>${review ? `<div class="ontology-review-count">${review} need review</div>` : ''}<div class="ontology-view-coverage"><button type="button" data-ontology-filter="all" class="${ontologyFilter === 'all' ? 'selected' : ''}">All <b>${items.length + candidates.length}</b></button>${counts.map(({tag, count}) => `<button type="button" data-ontology-filter="${tag}" class="${ontologyFilter === tag ? 'selected' : ''}">${VIEW_LABELS[tag]} <b>${count}</b></button>`).join('')}</div></section>`;
  }

  function bindConstructionActions(host) {
    host.querySelectorAll('[data-ontology-filter]').forEach(button => button.addEventListener('click', () => {
      ontologyFilter = button.dataset.ontologyFilter || 'all';
      if (activeId === CURRENT) renderOperationalOntology(); else renderIsolatedOntology();
    }));

    host.querySelectorAll('[data-construction-save]').forEach(button => button.addEventListener('click', async () => {
      const candidateId = button.dataset.constructionSave;
      const input = host.querySelector(`[data-construction-label="${CSS.escape(candidateId)}"]`);
      const label = input?.value.trim();
      if (!label || !constructionRun?.run_id) return;
      const candidate = constructionRun.candidates?.find(item => item.candidate_id === candidateId);
      const changes = {label};
      const signature = {...(candidate?.parent_or_signature || candidate?.signature || {})};
      host.querySelectorAll(`[data-construction-signature="${CSS.escape(candidateId)}"]`).forEach(editor => {
        const key = editor.dataset.signatureKey;
        const value = editor.value.trim();
        if (!key || !value) return;
        signature[key] = ['domain', 'range'].includes(key) ? value.split('|').map(item => item.trim()).filter(Boolean) : value;
      });
      if (Object.keys(signature).length) changes.parent_or_signature = signature;
      button.disabled = true;
      try {
        const response = await fetch(`${API}/${encodeURIComponent(activeId)}/runs/${encodeURIComponent(constructionRun.run_id)}/candidates/${encodeURIComponent(candidateId)}`, {
          method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(changes),
        });
        const value = await response.json();
        if (!response.ok) throw new Error(value.detail || 'Unable to update candidate.');
        constructionRun = value;
        renderIsolatedOntology();
      } catch (error) { setState(error.message, true); button.disabled = false; }
    }));

    host.querySelectorAll('[data-published-save]').forEach(button => button.addEventListener('click', async () => {
      const candidateId = button.dataset.publishedSave;
      const input = host.querySelector(`[data-published-label="${CSS.escape(candidateId)}"]`);
      const label = input?.value.trim();
      if (!candidateId || !label) return;
      const changes = {label};
      const signature = {};
      host.querySelectorAll(`[data-published-signature="${CSS.escape(candidateId)}"]`).forEach(editor => {
        const key = editor.dataset.signatureKey;
        const value = editor.value.trim();
        if (!key) return;
        signature[key] = ['domain', 'range', 'aliases'].includes(key) ? value.split('|').map(item => item.trim()).filter(Boolean) : value;
      });
      if (Object.keys(signature).length) changes.parent_or_signature = signature;
      button.disabled = true;
      button.textContent = 'Saving…';
      try {
        const response = await fetch(`${API}/${encodeURIComponent(activeId)}/ontology/${encodeURIComponent(candidateId)}`, {
          method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(changes),
        });
        const value = await response.json();
        if (!response.ok) throw new Error(value.detail || 'Unable to revise published ontology.');
        constructionRun = null;
        await reloadWorkspace();
      } catch (error) {
        setState(error.message, true);
        button.disabled = false;
        button.textContent = 'Save';
      }
    }));

    host.querySelector('#database-build-ontology')?.addEventListener('click', async event => {
      const button = event.currentTarget;
      button.disabled = true;
      button.textContent = 'Building…';
      try {
        const response = await fetch(`${API}/${encodeURIComponent(activeId)}/bootstrap/draft`, {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({document_ids: JSON.parse(button.dataset.sourceDocumentIds || '[]')}),
        });
        const value = await response.json();
        if (!response.ok) throw new Error(value.detail || 'Ontology construction failed.');
        constructionRun = value;
        await reloadWorkspace();
      } catch (error) { setState(error.message, true); button.disabled = false; button.textContent = button.dataset.idleLabel || 'Construct ontology'; }
    });

    host.querySelector('#database-publish-ontology')?.addEventListener('click', async event => {
      const candidateIds = [...host.querySelectorAll('[data-construction-candidate]:checked')].map(input => input.value);
      if (!candidateIds.length || !constructionRun?.run_id) return;
      const button = event.currentTarget;
      button.disabled = true;
      button.textContent = 'Publishing…';
      try {
        const response = await fetch(`${API}/${encodeURIComponent(activeId)}/runs/${encodeURIComponent(constructionRun.run_id)}/publish`, {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({candidate_ids: candidateIds}),
        });
        const value = await response.json();
        if (!response.ok) throw new Error(value.detail || 'Unable to publish ontology.');
        constructionRun = null;
        await reloadWorkspace();
      } catch (error) { setState(error.message, true); button.disabled = false; button.textContent = 'Publish selected'; }
    });
  }

  function renderIsolatedOntology() {
    const host = $('corpus-ontology');
    const ontology = workspace?.ontology || {};
    const documents = workspace?.documents || [];
    const candidates = constructionRun?.candidates || [];
    const published = ontology.published_schema || [];
    const title = `${esc(selected()?.name || 'Database')} ontology`;
    const evolution = !!published.length;
    const awaitingReview = constructionRun && constructionRun.status !== 'experimental_published';
    const sourceDocumentIds = evolution ? (ontology.next_source_document_ids || []) : (awaitingReview ? [] : documents.map(document => document.id));
    const candidateList = candidateSection(candidates);
    const schema = schemaSection(published);
    // The reviewable delta is the immediate next action.  Do not bury it below
    // a long published-schema inventory when new business text is awaiting a
    // human inclusion, edit, or rejection decision.
    host.innerHTML = `<section class="database-ontology"><header><h2>${title}</h2></header>${lifecycle(published, documents, candidates, sourceDocumentIds, evolution)}${candidateList}${schema || (!candidateList ? '<div class="empty-state">No ontology draft</div>' : '')}</section>`;
    bindConstructionActions(host);
  }

  function renderOperationalOntology() {
    const catalog = result?.ontology_catalog || {};
    const published = [
      ...(catalog.atomic_classes || []).map(item => ({...item, kind: 'atomic_class', proposed_id: item.id, parent_or_signature: {parent: item.parent || 'Entity'}})),
      ...(catalog.defined_classes || []).map(item => ({...item, kind: 'defined_class', proposed_id: item.id, parent_or_signature: {definition: item.definition || item.expression || 'Defined class'}})),
      ...(catalog.relations || []).map(item => ({...item, kind: 'relation', proposed_id: item.id, parent_or_signature: {domain: item.domain || [], range: item.range || []}})),
      ...(catalog.attributes || []).map(item => ({...item, kind: 'attribute', proposed_id: item.id, parent_or_signature: {domain: item.domain || [], datatype: item.datatype || 'string'}})),
      ...(catalog.vocabulary_entries || []).map(item => ({...item, kind: 'vocabulary_alias', proposed_id: item.canonical, label: item.canonical, parent_or_signature: {aliases: item.aliases || [], mapped_attribute: item.mapped_attribute, mapped_class: item.mapped_class}})),
      ...(catalog.constraints || []).map(item => ({...item, kind: 'constraint', proposed_id: item.id, parent_or_signature: {expression: item.expression || item.rule}})),
    ];
    const host = $('corpus-ontology');
    if (!host) return;
    const documents = (result?.documents || []);
    host.innerHTML = `<section class="database-ontology"><header><h2>Current UniView ontology</h2></header>${lifecycle(published, documents, [], [], true)}${schemaSection(published) || '<div class="empty-state">No published ontology</div>'}</section>`;
    bindConstructionActions(host);
  }

  function factKey(item) {
    const signature = signatureFor(item);
    return [
      signature.subject || item.subject || '',
      signature.predicate_label || signature.attribute_label || item.predicate || '',
      signature.object || signature.value || item.object || '',
      item.kind || '',
    ].map(value => String(value).trim().toLocaleLowerCase()).join('|');
  }

  function factState(item) {
    if (item.status === 'published') return 'Published';
    if (item.validation?.status === 'validated') return 'Ready';
    return 'Review';
  }

  function sourceLabel(source, documents = []) {
    const raw = String(source || '').trim();
    const match = documentForSource(raw, documents);
    if (match) return {id: raw, label: documentTitle(match.document, match.index), documentId: match.document.id};
    const label = raw.replace(/\.(md|txt)$/i, '').replace(/_/g, ' ').trim() || '—';
    return {id: raw || '—', label};
  }

  function factFields(item) {
    const signature = signatureFor(item);
    return {
      subject: signature.subject || item.subject || '',
      predicate: signature.predicate_label || signature.attribute_label || item.predicate || '',
      object: signature.object || signature.value || item.object || '',
    };
  }

  function factRecord(item) {
    const {subject, predicate, object} = factFields(item);
    const statement = subject || predicate || object
      ? `<div class="fact-statement"><b>${esc(subject || '—')}</b><span class="fact-predicate">${esc(predicate || item.label || 'related to')}</span><strong>${esc(object || '—')}</strong></div>`
      : `<div class="fact-statement"><b>${esc(item.label || 'Extracted fact')}</b></div>`;
    const kind = item.kind === 'instance_triple' ? 'relation' : 'attribute';
    return `<article class="fact-record ${kind}">${statement}<span class="fact-state ${factState(item).toLowerCase()}">${esc(factState(item))}</span></article>`;
  }

  function factGroup(label, facts, kind) {
    if (!facts.length) return '';
    return `<details class="fact-kind"><summary><span>${label}</span><b>${facts.length}</b></summary><div class="fact-records">${facts.map(factRecord).join('')}</div></details>`;
  }

  function renderScopedFacts(facts, documents = []) {
    const host = $('extract-facts');
    const grouped = new Map();
    facts.forEach(item => {
      const source = sourceLabel(item.evidence?.[0]?.document_id || item.source || '—', documents);
      const key = source.documentId || source.id;
      if (!grouped.has(key)) grouped.set(key, {source, facts: []});
      grouped.get(key).facts.push(item);
    });
    const documentOrder = new Map(documents.map((document, index) => [String(document.id), index]));
    const groups = [...grouped.values()].sort((a, b) => {
      const aIndex = documentOrder.get(String(a.source.documentId));
      const bIndex = documentOrder.get(String(b.source.documentId));
      return (aIndex ?? Number.MAX_SAFE_INTEGER) - (bIndex ?? Number.MAX_SAFE_INTEGER) || a.source.label.localeCompare(b.source.label);
    });
    host.innerHTML = groups.map(({source, facts: sourceFacts}) => {
      const relationships = sourceFacts.filter(item => item.kind === 'instance_triple');
      const attributes = sourceFacts.filter(item => item.kind !== 'instance_triple');
      const states = ['Published', 'Ready', 'Review'].map(state => ({state, count: sourceFacts.filter(item => factState(item) === state).length})).filter(item => item.count);
      return `<details class="fact-document"><summary><div class="fact-document-title"><b>${esc(source.label)}</b><span>${sourceFacts.length} fact${sourceFacts.length === 1 ? '' : 's'}</span></div><div class="fact-document-metrics"><span>${relationships.length} relationship${relationships.length === 1 ? '' : 's'}</span><span>${attributes.length} attribute${attributes.length === 1 ? '' : 's'}</span>${states.map(item => `<i class="fact-state ${item.state.toLowerCase()}">${esc(item.state)} ${item.count}</i>`).join('')}</div></summary><div class="fact-document-body">${factGroup('Relationships', relationships, 'relation')}${factGroup('Attributes', attributes, 'attribute')}</div></details>`;
    }).join('') || '<div class="empty-state">No extracted facts</div>';
    const sourceCount = new Set(facts.map(item => item.evidence?.[0]?.document_id || item.source).filter(value => value && value !== '—')).size;
    $('extract-stats').innerHTML = `<div class="stat-line"><span>Facts</span><b>${facts.length}</b></div><div class="stat-line"><span>Sources</span><b>${sourceCount || '—'}</b></div>`;
  }

  function buildIsolatedFacts() {
    const ontology = workspace?.ontology || {};
    const published = [...(ontology.published_triples || []), ...(ontology.published_attribute_facts || [])].map(item => ({...item, status: 'published'}));
    const publishedKeys = new Set(published.map(factKey));
    const proposed = (constructionRun?.candidates || [])
      .filter(item => ['instance_triple', 'attribute_fact'].includes(item.kind))
      .filter(item => !publishedKeys.has(factKey(item)));
    return [...published, ...proposed];
  }

  function renderIsolatedFacts() {
    renderScopedFacts(buildIsolatedFacts(), workspace?.documents || []);
  }

  function buildOperationalFacts() {
    const graph = operationalGraph || (typeof fullGraph !== 'undefined' && fullGraph ? fullGraph : null);
    const nodes = new Map((graph?.nodes || result?.nodes || []).map(item => [item.id, item]));
    const sourceId = value => String(value || '').replace(/\.(md|txt)$/i, '').replace(/_/g, ' ').trim() || '—';
    const links = graph?.links || result?.edges || [];
    const relationshipFacts = links.map(edge => ({
      kind: 'instance_triple', status: 'published', label: edge.label || edge.property,
      source: sourceId(edge.source_title || nodes.get(edge.source)?.source || nodes.get(edge.target)?.source),
      signature: {subject: nodes.get(edge.source)?.label || edge.source, predicate_label: edge.label || edge.property, object: nodes.get(edge.target)?.label || edge.target},
    }));
    const attributeFacts = (graph?.nodes || []).flatMap(node => (node.properties || []).map(property => ({
      kind: 'attribute_fact', status: 'published', label: `${node.label} — ${property.predicate} → ${property.value}`,
      source: sourceId(property.source_title || node.source),
      signature: {subject: node.label || node.id, attribute_label: property.predicate, value: property.value},
    })));
    return [...relationshipFacts, ...attributeFacts];
  }

  function renderOperationalFacts() {
    renderScopedFacts(buildOperationalFacts(), (result?.documents || []));
  }

  async function restoreOperationalWorkspace() {
    workspace = null;
    constructionRun = null;
    $('open-ingestion').disabled = false;
    context();
    try {
      const response = await fetch(`${API}/${CURRENT}/graph`, {cache: 'no-store'});
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Unable to load Current UniView facts.');
      operationalGraph = payload;
    } catch (error) {
      operationalGraph = null;
      setState(error.message, true);
    }
    try { activeDocument = 0; renderOperationalDocuments(); renderOperationalOntology(); renderOperationalFacts(); } catch (_) { /* Base corpus is still loading. */ }
  }

  async function renderSelectedWorkspace() {
    const database = selected();
    if (!database) return;
    $('open-ingestion').disabled = false;
    if (database.id === CURRENT) {
      await restoreOperationalWorkspace();
      return;
    }
    context();
    renderIsolatedDocuments();
    renderIsolatedOntology();
    renderIsolatedFacts();
  }

  async function loadConstructionRun(runId) {
    if (!runId) return null;
    const response = await fetch(`${API}/${encodeURIComponent(activeId)}/runs/${encodeURIComponent(runId)}`);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'Unable to load ontology draft.');
    return payload;
  }

  async function applyDatabase(id) {
    activeId = id;
    ontologyFilter = 'all';
    const select = $('corpus-business-database-select');
    if (select && select.value !== id) select.value = id;
    const database = selected();
    if (!database) return;
    localStorage.setItem('uniview-business-database', id);
    if (id === CURRENT) { await renderSelectedWorkspace(); return; }
    setState('');
    try {
      const response = await fetch(`${API}/${encodeURIComponent(id)}/workspace`);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Unable to load selected database.');
      workspace = payload;
      constructionRun = payload.ontology?.latest_run_status === 'experimental_published'
        ? null
        : await loadConstructionRun(payload.ontology?.latest_run_id).catch(() => null);
      await renderSelectedWorkspace();
    } catch (error) {
      workspace = null;
      constructionRun = null;
      setState(error.message, true);
      await renderSelectedWorkspace();
    }
  }

  async function reloadWorkspace() { await applyDatabase(activeId); }

  async function loadDatabases(preferredId) {
    const select = $('corpus-business-database-select');
    if (!select) return;
    select.innerHTML = '<option>Loading databases…</option>';
    try {
      const response = await fetch(API);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Unable to load databases.');
      databases = payload.databases || [];
      const remembered = preferredId || localStorage.getItem('uniview-business-database') || payload.default_database_id || CURRENT;
      activeId = databases.some(item => item.id === remembered) ? remembered : (payload.default_database_id || databases[0]?.id);
      select.innerHTML = databases.map(item => `<option value="${esc(item.id)}">${esc(item.id === CURRENT ? 'Current UniView' : item.name)} · ${esc(item.database_name)}</option>`).join('') || '<option value="">No database available</option>';
      select.value = activeId || '';
      select.disabled = false;
      await applyDatabase(activeId);
    } catch (error) {
      setState(error.message, true);
      select.innerHTML = '<option value="uniview_current">Current UniView</option>';
      select.disabled = false;
    }
  }

  $('corpus-business-database-select')?.addEventListener('change', event => {
    const id = event.currentTarget.value;
    const querySelect = $('business-database-select');
    if (querySelect && querySelect.value !== id) {
      querySelect.value = id;
      querySelect.dispatchEvent(new Event('change', {bubbles: true}));
      return;
    }
    window.dispatchEvent(new CustomEvent('businessdatabasechange', {detail: {databaseId: id, source: 'corpus'}}));
  });
  $('corpus-business-database-refresh')?.addEventListener('click', () => loadDatabases(activeId));
  $('open-ontology-updates')?.addEventListener('click', () => {
    document.querySelector('[data-view="corpus"]')?.click();
    window.requestAnimationFrame(() => document.querySelector('.work-tabs [data-sub="ontology"]')?.click());
  });
  document.querySelectorAll('.work-tabs button[data-sub]').forEach(button => button.addEventListener('click', () => {
    const section = button.dataset.sub;
    if (section === 'documents') {
      if (activeId === CURRENT) renderOperationalDocuments(); else renderIsolatedDocuments();
    }
    if (section === 'ontology') {
      if (activeId === CURRENT) renderOperationalOntology(); else renderIsolatedOntology();
    }
    if (section === 'triples') {
      if (activeId === CURRENT) renderOperationalFacts(); else renderIsolatedFacts();
    }
  }));
  window.addEventListener('businessdatabasechange', event => {
    const id = event.detail?.databaseId;
    if (id && id !== activeId && databases.some(item => item.id === id)) applyDatabase(id);
  });
  window.addEventListener('businessdatabaseschanged', () => loadDatabases(activeId));

  window.businessDatabaseScope = {
    get: () => ({id: activeId, isCurrent: activeId === CURRENT, database: selected()}),
    installRun: run => { constructionRun = run; renderSelectedWorkspace(); },
    reload: reloadWorkspace,
    activateOntology: () => document.querySelector('.work-tabs [data-sub="ontology"]')?.click(),
  };
  loadDatabases();
})();
