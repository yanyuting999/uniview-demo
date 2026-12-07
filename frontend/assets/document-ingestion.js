/* Human-reviewable document-to-ontology publishing for the UniView demo.
 * A draft is never queryable until the user approves the selected facts and
 * any lightweight ontology update. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = value => (window.esc ? window.esc(String(value ?? '')) : String(value ?? '').replace(/[&<>'"]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char])));
  const modal = $('ingestion-modal');
  if (!modal) return;
  const tags = ['spatial', 'time', 'relation', 'metric'];
  let draft = null;

  const setStatus = text => { $('ingestion-status').textContent = text || ''; };
  const selected = selector => [...document.querySelectorAll(selector)].filter(input => input.checked).map(input => input.value);
  const checkedTags = candidateId => [...document.querySelectorAll(`[data-ingestion-view-tag="${candidateId}"]:checked`)].map(input => input.value);
  const titleCase = value => String(value || '').replace(/_/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
  const short = value => String(value || '').replace(/\s+/g, ' ').trim();
    const summary = text => `<small class="ingestion-source">Source: “${esc(short(text))}”</small>`;
  const isAligned = item => item.validation?.status === 'validated';
  const statusPill = item => isAligned(item) ? '<em class="ok">Ready</em>' : '<em class="review">Review</em>';

  function candidateRow(item, type, content) {
    const checked = isAligned(item) ? 'checked' : '';
    return `<label class="ingestion-candidate ${isAligned(item) ? 'ready' : 'needs-review'}"><input type="checkbox" data-ingestion-${type} value="${esc(item.candidate_id)}" ${checked}><span>${content}</span>${statusPill(item)}</label>`;
  }

  function tagControls(item) {
    const proposed = new Set((item.suggested_view_tags || ['relation']).map(tag => tag === 'evidence' ? 'relation' : tag));
    const controls = tags.map(tag => `<label><input type="checkbox" data-ingestion-view-tag="${esc(item.candidate_id)}" value="${tag}" ${proposed.has(tag) ? 'checked' : ''}><span>${titleCase(tag)}</span></label>`).join('');
    return `<div class="ingestion-tag-editor"><b>Available in</b><div>${controls}</div><small>Tags organize planning and view selection. The river-network view still accepts only registered physical-topology relations.</small></div>`;
  }

  function updatePreview() {
    if (!draft) return;
    const entityCount = selected('[data-ingestion-entity]').length;
    const relationCount = selected('[data-ingestion-relation]').length;
    const attributeCount = selected('[data-ingestion-attribute]').length;
    const updateCount = selected('[data-ingestion-update]').length;
    const button = $('ingestion-publish');
    if (button) button.textContent = `Publish ${entityCount + relationCount + attributeCount + updateCount} selected items`;
    const preview = $('ingestion-publication-preview');
    if (preview) preview.innerHTML = `<span><b>${entityCount}</b> entities</span><span><b>${relationCount}</b> relationships</span><span><b>${attributeCount}</b> facts</span><span><b>${updateCount}</b> ontology updates</span>`;
    const chosenAttributes = new Set(selected('[data-ingestion-attribute]'));
    const timeBound = new Set((draft.attribute_candidates || [])
      .filter(item => chosenAttributes.has(item.candidate_id) && isAligned(item) && item.time_anchor)
      .map(item => `${String(item.subject || '').toLowerCase()}|${item.time_anchor}`));
    const missing = (draft.temporal_requirements || []).filter(item => !timeBound.has(`${String(item.entity || '').toLowerCase()}|${item.time_anchor}`));
    const readiness = $('ingestion-publication-readiness');
    if (readiness) {
      readiness.className = `ingestion-publication-readiness ${missing.length ? 'review' : 'ok'}`;
      readiness.textContent = missing.length
        ? `Publication needs ${missing.length} confirmed time-bound fact${missing.length === 1 ? '' : 's'}: ${missing.map(item => `${item.entity} · ${item.time_anchor.replace('T', ' ')}`).join('; ')}.`
        : 'Ready to publish: every explicit operation record has a selected, time-bound fact.';
    }
  }

  function renderDraft(value) {
    draft = value;
    const entities = value.ontology_candidates || [];
    const relations = value.relation_candidates || [];
    const attributes = value.attribute_candidates || [];
    const updates = value.ontology_update_candidates || [];
    if (!relations.length && !attributes.length) {
      $('ingestion-results').innerHTML = `<section class="ingestion-empty-draft"><span>!</span><div><span class="eyebrow">NO PUBLISHABLE FACT TRIPLES</span><h3>This extraction found entity names but no source-grounded triples.</h3><p>It cannot update UniView meaningfully, so isolated entities are not publishable. Create a new semantic draft to retry the ontology-constrained triple extraction.</p><button id="ingestion-retry" class="primary-button">Retry triple extraction</button></div></section>`;
      $('ingestion-results').classList.remove('hidden');
      $('ingestion-retry').onclick = extract;
      setStatus('No source-grounded triples were returned. Nothing can be published from this draft.');
      return;
    }
    const alignedEntities = entities.filter(isAligned);
    const reviewEntities = entities.filter(item => !isAligned(item));
    const entityCards = rows => rows.map(item => candidateRow(item, 'entity', `<b>${esc(item.label)}</b><small>${esc(item.suggested_class)} · ${esc(item.resolution?.status === 'resolved' ? `existing entity: ${item.resolution.canonical_label}` : item.resolution?.status === 'vocabulary_aligned' ? 'matched through task vocabulary' : 'new instance or unresolved type')}</small>${summary(item.source_excerpt)}`)).join('');
    const relationCards = relations.map(item => candidateRow(item, 'relation', `<b>${esc(item.subject)} <i>— ${esc(item.predicate_label)} →</i> ${esc(item.object)}</b><small>Entity-to-entity triple · registered predicate ${esc(item.predicate)}</small>${summary(item.source_excerpt)}`)).join('');
    const attributeCards = attributes.map(item => candidateRow(item, 'attribute', `<b>${esc(item.subject)} <i>— ${esc(item.attribute_label)} →</i> ${esc(item.value)}${item.unit ? ` ${esc(item.unit)}` : ''}</b><small>Entity-to-value triple${item.time_anchor ? ` · ${esc(item.time_anchor.replace('T', ' '))}` : ''}</small>${summary(item.source_excerpt)}`)).join('');
    const updateCards = updates.map(item => `<article class="ingestion-update"><label class="ingestion-candidate needs-review"><input type="checkbox" data-ingestion-update value="${esc(item.candidate_id)}"><span><b>${esc(item.label)}</b><small>${esc(titleCase(item.kind))} · proposed ID ${esc(item.proposed_id)}</small>${summary(item.source_excerpt)}</span><em class="review">Approval needed</em></label>${tagControls(item)}</article>`).join('');
    const temporal = value.temporal_validation || {};
    const temporalRows = (value.temporal_requirements || []).map(item => `<div class="ingestion-temporal ${item.status === 'bound' ? 'ok' : 'review'}"><b>${esc(item.entity)}</b><span>${esc(item.time_anchor.replace('T', ' '))}</span><em>${item.status === 'bound' ? 'Time bound' : 'Needs bound fact'}</em></div>`).join('') || '<p class="ingestion-empty">No dated operation or status record was detected.</p>';
    const engine = String(value.proposal_engine || 'Draft extraction');
    const updatesText = updates.length ? `${updates.length} lightweight update${updates.length === 1 ? '' : 's'} need your approval` : 'All extracted terms align to the current ontology';

    $('ingestion-results').innerHTML = `
      <section class="ingestion-draft-head">
        <div><span class="eyebrow">SEMANTIC DRAFT · NOT PUBLISHED</span><h3>${esc(value.document?.title || 'Untitled source record')}</h3><p>${esc(engine)} proposed candidates against ontology version ${esc(value.validation?.aligned_ontology_version || 'current')}. Nothing below is used by retrieval or investigation until you publish it.</p></div>
        <div class="ingestion-head-metrics"><span><b>${relations.length + attributes.length}</b> fact triples</span><span><b>${relations.length}</b> entity links</span><span><b>${attributes.length}</b> value facts</span></div>
      </section>
      <div class="ingestion-pipeline"><span class="done">1 · Extract</span><i>›</i><span class="done">2 · Align</span><i>›</i><span class="done">3 · Validate</span><i>›</i><b>4 · Confirm & publish</b></div>
      <section class="ingestion-review-grid">
        <article class="ingestion-review-card"><b>Fact triples first</b><span>${relations.length + attributes.length} source-grounded triples will become the reusable graph delta.</span></article>
        <article class="ingestion-review-card"><b>Entity anchors</b><span>${alignedEntities.length} endpoints align to the published ontology; ${reviewEntities.length} need a user decision.</span></article>
        <article class="ingestion-review-card"><b>Becomes reusable</b><span>Published triples appear in documents, source records, query planning, and applicable view groups.</span></article>
      </section>
      <section class="ingestion-section"><header><div><b>1 · Entity alignment</b><small>Keep a matched entity, publish a new instance with the proposed class, or leave an uncertain item unchecked.</small></div><span>${alignedEntities.length} ready · ${reviewEntities.length} review</span></header><div class="ingestion-candidates">${entityCards(alignedEntities) || '<p class="ingestion-empty">No published-ontology entity match was found.</p>'}${reviewEntities.length ? `<details class="ingestion-review-details"><summary>Review ${reviewEntities.length} uncertain entity choice${reviewEntities.length === 1 ? '' : 's'}</summary><div class="ingestion-candidates">${entityCards(reviewEntities)}</div></details>` : ''}</div></section>
      ${relations.length ? `<section class="ingestion-section"><header><div><b>2 · Entity-to-entity triples</b><small>Each selected subject → relation → object triple must satisfy the registered domain and range.</small></div><span>${relations.filter(isAligned).length} ready</span></header><div class="ingestion-candidates">${relationCards}</div></section>` : ''}
      ${attributes.length ? `<section class="ingestion-section"><header><div><b>3 · Entity-to-value triples</b><small>Measurements, states and operations enter the graph as subject → attribute → value triples. Time-bearing facts require a bound event time.</small></div><span>${attributes.filter(isAligned).length} ready</span></header><div class="ingestion-candidates">${attributeCards}</div><div class="ingestion-temporal-list">${temporalRows}</div></section>` : ''}
      <section class="ingestion-section ontology-update-section"><header><div><b>4 · Lightweight ontology updates</b><small>${esc(updatesText)}. Select only terms that have no compatible registered ID, then choose where the approved capability is available.</small></div><span>${updates.length} pending</span></header><div class="ingestion-updates">${updateCards || '<p class="ingestion-empty">No ontology update is required for this document.</p>'}</div></section>
      <section class="ingestion-publication"><div><span class="eyebrow">PUBLICATION PREVIEW</span><h3>Publish a versioned graph delta</h3><p>Selected records receive original-text anchors and become immediately available to the shared evidence state after validation and graph synchronization.</p><p id="ingestion-publication-readiness" class="ingestion-publication-readiness"></p><div id="ingestion-publication-preview" class="ingestion-publication-preview"></div></div><button id="ingestion-publish" class="primary-button">Publish selected items</button></section>`;
    $('ingestion-results').classList.remove('hidden');
    $('ingestion-publish').onclick = publish;
    $('ingestion-results').querySelectorAll('input[type="checkbox"]').forEach(input => input.addEventListener('change', updatePreview));
    updatePreview();
    setStatus((value.temporal_validation || {}).status === 'review_required'
      ? 'Publication is waiting for the time-bound facts shown below.'
      : 'Draft ready. Review the selected facts and publish only what should enter the task ontology.');
  }

  async function extract() {
    const button = $('ingestion-extract');
    const text = $('ingestion-text-input').value.trim();
    if (text.length < 12) { setStatus('Paste a source record or choose a text file first.'); return; }
    const scope = window.businessDatabaseScope?.get?.();
    button.disabled = true;
    button.textContent = scope && !scope.isCurrent ? 'Building…' : 'Creating semantic draft…';
    setStatus('');
    try {
      const file = $('ingestion-file-input').files?.[0];
      if (scope && !scope.isCurrent) {
        const documentResponse = await fetch(`/api/demo/business/databases/${encodeURIComponent(scope.id)}/documents`, {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({documents: [{title: $('ingestion-title-input').value.trim() || 'Source document', document_type: $('ingestion-type-input').value.trim() || 'Source text', text}]}),
        });
        const documentValue = await documentResponse.json();
        if (!documentResponse.ok) throw Error(documentValue.detail || 'Document ingestion failed.');
        const draftResponse = await fetch(`/api/demo/business/databases/${encodeURIComponent(scope.id)}/bootstrap/draft`, {
          method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({}),
        });
        const run = await draftResponse.json();
        if (!draftResponse.ok) throw Error(run.detail || 'Ontology construction failed.');
        window.businessDatabaseScope.installRun(run);
        await window.businessDatabaseScope.reload();
        close();
        window.businessDatabaseScope.activateOntology();
        return;
      }
      setStatus('Extracting candidate entities, relationships, attributes, time bindings, and possible lightweight ontology updates…');
      const response = await fetch('/api/demo/corpus/ingestion/draft', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({title: $('ingestion-title-input').value.trim() || 'Uploaded source record', document_type: $('ingestion-type-input').value.trim() || 'Operational record', source_filename: file?.name || 'pasted-source.md', text}),
      });
      const value = await response.json();
      if (!response.ok) {
        const detail = value.detail || 'Draft extraction failed.';
        if (/ontology-aligned fact triple/i.test(detail)) {
          renderScopeMismatch();
          setStatus('');
          return;
        }
        throw Error(detail);
      }
      renderDraft(value);
    } catch (error) { setStatus(error.message); }
    finally { button.disabled = false; button.textContent = scope && !scope.isCurrent ? 'Ingest document' : 'Create semantic draft'; }
  }

  function renderPublished(value) {
    $('ingestion-results').innerHTML = `<section class="ingestion-success"><span>✓</span><div><span class="eyebrow">PUBLISHED GRAPH DELTA</span><h3>${esc(value.document_id)} is now part of the task corpus</h3><p>Published ${esc(value.published_entity_mentions || 0)} entity mentions, ${esc(value.published_relation_count || 0)} relationships, and ${esc(value.published_attribute_count || 0)} attributes. Ontology version: ${esc(value.ontology_version)}.</p><div class="ingestion-success-actions"><button class="primary-button" id="ingestion-review-published">Review published document</button><button class="secondary-button" id="ingestion-another">Ingest another document</button></div></div></section>`;
    $('ingestion-review-published').onclick = () => { close(); document.querySelector('[data-view="corpus"]')?.click(); };
    $('ingestion-another').onclick = resetForm;
  }

  function renderScopeMismatch() {
    $('ingestion-results').innerHTML = `<section class="ingestion-scope-mismatch"><span class="eyebrow">CHOOSE A BUSINESS DATABASE</span><h3>This source is outside the Current UniView ontology.</h3><p>Use a business database to construct its ontology and facts together from this source.</p><div><button type="button" class="primary-button" id="ingestion-create-database">Create business database</button><button type="button" class="secondary-button" id="ingestion-choose-database">Choose database</button></div></section>`;
    $('ingestion-results').classList.remove('hidden');
    $('ingestion-create-database').onclick = () => {
      close();
      document.querySelector('.work-tabs [data-sub="labs"]')?.click();
      window.setTimeout(() => $('lab-name')?.focus(), 0);
    };
    $('ingestion-choose-database').onclick = () => {
      close();
      $('corpus-business-database-select')?.focus();
    };
  }

  async function publish() {
    if (!draft) return;
    const button = $('ingestion-publish');
    button.disabled = true;
    button.textContent = 'Publishing selected delta…';
    setStatus('Publishing the selected document, ontology-aligned facts, and approved lightweight updates…');
    const ontologyUpdateViewTags = Object.fromEntries(selected('[data-ingestion-update]').map(id => [id, checkedTags(id)]));
    try {
      const response = await fetch(`/api/demo/corpus/ingestion/${encodeURIComponent(draft.draft_id)}/publish`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({entity_candidate_ids: selected('[data-ingestion-entity]'), relation_candidate_ids: selected('[data-ingestion-relation]'), attribute_candidate_ids: selected('[data-ingestion-attribute]'), ontology_update_candidate_ids: selected('[data-ingestion-update]'), ontology_update_view_tags: ontologyUpdateViewTags}),
      });
      const value = await response.json();
      if (!response.ok) throw Error(value.detail || 'Publication failed.');
      if (typeof window.loadOverview === 'function') await window.loadOverview();
      renderPublished(value);
      setStatus('Published and synchronized. The new material can now participate in ontology-guided retrieval and investigation.');
    } catch (error) {
      // A saved draft can be opened across an ontology-signature update.  If
      // the server refreshed its alignment while checking publication, redraw
      // the current review state instead of leaving the user on stale
      // unchecked facts that look like a non-responsive Publish button.
      if (/Publish requires an ontology-aligned, time-bound attribute/i.test(String(error.message || ''))) {
        try {
          const refreshed = await fetch(`/api/demo/corpus/ingestion/${encodeURIComponent(draft.draft_id)}`);
          const current = await refreshed.json();
          if (refreshed.ok) {
            renderDraft(current);
            setStatus('The draft was refreshed against the current ontology. Its verified time-bound facts are selected and ready for your confirmation.');
            return;
          }
        } catch (_) { /* Preserve the original publication error below. */ }
      }
      setStatus(error.message);
      button.disabled = false;
      button.textContent = 'Publish selected items';
    }
  }

  function resetForm() {
    const scope = window.businessDatabaseScope?.get?.();
    const isolated = scope && !scope.isCurrent;
    draft = null;
    $('ingestion-title-input').value = 'Uploaded source record';
    $('ingestion-type-input').value = 'Operational record';
    $('ingestion-text-input').value = '';
    $('ingestion-file-input').value = '';
    $('ingestion-file-name').textContent = 'No file selected';
    $('ingestion-results').classList.add('hidden');
    $('ingestion-results').innerHTML = '';
    $('ingestion-title').textContent = isolated ? 'Ingest document' : 'Create a reviewable semantic draft';
    modal.querySelector('.eyebrow').textContent = isolated ? 'INGEST DOCUMENT' : 'DOCUMENT → TASK ONTOLOGY';
    const subtitle = modal.querySelector('header p');
    if (subtitle) subtitle.hidden = isolated;
    $('ingestion-extract').textContent = isolated ? 'Ingest document' : 'Create semantic draft';
    setStatus('');
    $('ingestion-text-input').focus();
  }

  function open() { resetForm(); modal.classList.remove('hidden'); }
  function close() { modal.classList.add('hidden'); }
  $('open-ingestion')?.addEventListener('click', open);
  $('ingestion-close')?.addEventListener('click', close);
  modal.addEventListener('click', event => { if (event.target === modal) close(); });
  $('ingestion-extract')?.addEventListener('click', extract);
  $('ingestion-file-button')?.addEventListener('click', () => $('ingestion-file-input').click());
  $('ingestion-file-input')?.addEventListener('change', event => {
    const file = event.target.files?.[0];
    if (!file) return;
    $('ingestion-file-name').textContent = file.name;
    const reader = new FileReader();
    reader.onload = () => {
      $('ingestion-text-input').value = String(reader.result || '');
      if (!$('ingestion-title-input').value || $('ingestion-title-input').value === 'Uploaded source record') $('ingestion-title-input').value = file.name.replace(/\.[^.]+$/, '');
      setStatus(`Loaded ${file.name}. Create a semantic draft when ready.`);
    };
    reader.onerror = () => setStatus('The selected text file could not be read.');
    reader.readAsText(file);
  });
})();
