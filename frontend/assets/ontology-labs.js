/* Database management is intentionally separate from the corpus workspace. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const esc = value => (window.esc ? window.esc(String(value ?? '')) : String(value ?? '').replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch])));
  const api = '/api/demo/business/databases';
  const CURRENT_DATABASE_ID = 'uniview_current';
  let databases = [];

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || 'Request failed.');
    return payload;
  }

  function setState(text, kind = '') {
    const node = $('lab-state');
    if (!node) return;
    node.textContent = text || '';
    node.className = `lab-state ${kind}`;
  }

  function renderShell() {
    const panel = $('corpus-labs');
    if (!panel) return;
    panel.innerHTML = `
      <header class="database-management-head">
        <div><span class="eyebrow">DATABASE MANAGEMENT</span><h2>Databases</h2></div>
        <span id="lab-state" class="lab-state" aria-live="polite"></span>
      </header>
      <div class="lab-grid">
        <form id="lab-create-form" class="lab-create-card">
          <h3>Create database</h3>
          <label>Database name<input id="lab-name" required maxlength="255" placeholder="e.g. Municipal water quality"></label>
          <label>Database ID <input id="lab-db-name" pattern="[a-z][a-z0-9_]{0,62}" placeholder="e.g. water_quality"></label>
          <button class="primary-button" type="submit">Create database</button>
        </form>
        <section class="lab-list-panel" aria-label="Existing databases">
          <div class="lab-list-head"><h3>Existing databases</h3><button id="lab-refresh" class="tool-button" type="button" title="Refresh databases" aria-label="Refresh databases">↻</button></div>
          <div id="lab-list" class="lab-list"><div class="empty-state">Loading databases</div></div>
        </section>
      </div>`;
    const tab = document.querySelector('.work-tabs [data-sub="labs"]');
    if (tab) tab.textContent = 'Database Management';
    $('lab-create-form')?.addEventListener('submit', createDatabase);
    $('lab-refresh')?.addEventListener('click', loadDatabases);
  }

  function renderList() {
    const container = $('lab-list');
    if (!container) return;
    if (!databases.length) {
      container.innerHTML = '<div class="empty-state">No databases yet.</div>';
      return;
    }
    const ordered = [...databases].sort((a, b) => Number(b.id === CURRENT_DATABASE_ID) - Number(a.id === CURRENT_DATABASE_ID));
    container.innerHTML = ordered.map(database => {
      const current = database.id === CURRENT_DATABASE_ID;
      return `<article class="lab-card ${current ? 'current' : ''}"><div><b>${esc(database.name)}</b><code>${esc(database.database_name)}</code></div><div class="lab-card-actions"><em>${current ? 'Current' : 'Database'}</em>${current ? '' : `<button type="button" class="lab-delete" data-lab-delete="${esc(database.id)}" data-lab-name="${esc(database.name)}">Delete</button>`}</div></article>`;
    }).join('');
    container.querySelectorAll('[data-lab-delete]').forEach(button => button.addEventListener('click', async () => {
      const id = button.dataset.labDelete;
      const name = button.dataset.labName || 'this database';
      if (!id || !window.confirm(`Delete ${name}? This permanently removes its documents, ontology versions, and extracted facts.`)) return;
      button.disabled = true;
      button.textContent = 'Deleting…';
      setState('');
      try {
        await request(`${api}/${encodeURIComponent(id)}`, {method: 'DELETE'});
        await loadDatabases();
        window.dispatchEvent(new CustomEvent('businessdatabaseschanged'));
      } catch (error) {
        setState(error.message, 'error');
        button.disabled = false;
        button.textContent = 'Delete';
      }
    }));
  }

  async function loadDatabases() {
    try {
      const payload = await request(api);
      databases = payload.databases || [];
      renderList();
      setState('');
    } catch (error) {
      setState(error.message, 'error');
    }
  }

  async function createDatabase(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button[type="submit"]');
    const name = $('lab-name').value.trim();
    const databaseName = $('lab-db-name').value.trim();
    if (!name) return;
    button.disabled = true;
    button.textContent = 'Creating…';
    setState('');
    try {
      const payload = {name, description: '', documents: []};
      if (databaseName) payload.database_name = databaseName;
      await request(api, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
      form.reset();
      await loadDatabases();
      window.dispatchEvent(new CustomEvent('businessdatabaseschanged'));
    } catch (error) {
      setState(error.message, 'error');
    } finally {
      button.disabled = false;
      button.textContent = 'Create database';
    }
  }

  function switchCorpusSubtab(sub) {
    $$('.work-tabs button').forEach(button => button.classList.toggle('selected', button.dataset.sub === sub));
    ['documents', 'ontology', 'triples', 'labs'].forEach(name => $(`corpus-${name}`)?.classList.toggle('hidden', name !== sub));
    if (sub === 'labs') loadDatabases();
  }

  renderShell();
  $$('.work-tabs button').forEach(button => button.onclick = () => switchCorpusSubtab(button.dataset.sub));
})();
