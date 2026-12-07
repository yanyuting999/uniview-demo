/*
 * The curated demo retains a few legacy renderers.  All published corpus
 * records are English, but old renderer chrome could still leak a Chinese
 * label after an infrequently used legacy view was opened.  Keep the live
 * product surface English while deliberately leaving user-entered questions
 * and source-record quotations untouched.
 */
(() => {
  'use strict';
  const han = /[\u3400-\u9fff]/;
  const dictionary = new Map([
    ['当前语料未登记', 'No entries are registered in this corpus.'],
    ['待验证关系候选', 'Candidate relationships for review'],
    ['原文片段', 'Source excerpt'],
    ['关联文档', 'Source document'],
    ['打开来源文档 →', 'Open source document →'],
    ['读取中…', 'Loading…'],
    ['读取失败', 'Could not load the record'],
    ['调查资源图谱', 'Investigation resource graph'],
    ['全量事实图谱', 'Full knowledge graph'],
    ['全部实体与关系 · 拖动画布平移 · 滚轮缩放 · 点击节点查看事实', 'All entities and relationships · drag to pan · scroll to zoom · click to inspect'],
    ['搜索实体名称或 ID', 'Search entity name or ID'],
    ['适配全图', 'Fit graph'],
    ['选择一个实体', 'Select an entity'],
    ['从图中点击排口、河段、监测断面或文档节点，查看关系与原文来源。', 'Select an outlet, river reach, station, or document node to inspect relationships and source evidence.'],
    ['时间轴等待时间视角返回可验证的时间证据。', 'The timeline will appear when the time view returns verifiable evidence.'],
    ['监测观测', 'Monitoring observation'],
    ['排放开始', 'Discharge begins'],
    ['预测传播窗口', 'Predicted arrival window'],
    ['排放持续时间', 'Discharge duration'],
    ['来源', 'Source'],
    ['目标断面', 'Target station'],
    ['条', 'records'],
    ['项', 'items'],
  ]);
  const excluded = 'textarea,input,pre,blockquote,.reader-content,.uv-document';
  const isExcluded = node => node.parentElement?.closest(excluded);
  const translate = text => {
    const lead = text.match(/^\s*/)?.[0] || '';
    const trail = text.match(/\s*$/)?.[0] || '';
    const value = text.trim();
    if (!han.test(value)) return text;
    if (dictionary.has(value)) return lead + dictionary.get(value) + trail;
    // This only catches stale labels from the retired renderers.  It avoids
    // showing a mixed-language control when one is added in old code.
    return lead + 'Details' + trail;
  };
  const clean = root => {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(node => {
      if (!isExcluded(node) && han.test(node.nodeValue || '')) node.nodeValue = translate(node.nodeValue || '');
    });
  };
  const start = () => {
    clean(document.body);
    new MutationObserver(records => records.forEach(record => record.addedNodes.forEach(node => {
      if (node.nodeType === Node.TEXT_NODE) {
        if (!isExcluded(node) && han.test(node.nodeValue || '')) node.nodeValue = translate(node.nodeValue || '');
      } else if (node.nodeType === Node.ELEMENT_NODE && !node.closest(excluded)) {
        clean(node);
      }
    }))).observe(document.body, {childList: true, subtree: true});
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
  else start();
})();
