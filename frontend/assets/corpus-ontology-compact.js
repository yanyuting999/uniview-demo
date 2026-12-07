/* Compact, expandable corpus ontology browser.  The detail stays available
 * without forcing users to scroll through every schema entry at once. */
(()=>{
  const safe=v=>esc(v??'');
  const entries=(items,render)=>items?.length?items.map(render).join(''):'';
  const tags=item=>(item?.view_tags||[]).length?`<span class="ontology-view-tags">${item.view_tags.map(tag=>`<i>${safe(tag)}</i>`).join('')}</span>`:'';
  const ontologyItem=(title,id,detail,kind='',item={})=>`<details class="ontology-entry ${kind}"><summary><b>${safe(title)}</b><code>${safe(id)}</code>${tags(item)}</summary><p>${safe(detail)}</p></details>`;
  renderOntology=()=>{
    if(!result?.ontology)return;
    const catalog=result.ontology_catalog||{},edges=result.edges||[],nodeById=new Map((result.nodes||[]).map(node=>[node.id,node]));
    const relationById=new Map([...(catalog.relations||[]),...(catalog.attributes||[])].map(x=>[x.id,x]));
    const examples=[...new Map(edges.map(edge=>[edge.property,edge])).values()];
    const atomicItems=entries(catalog.atomic_classes,x=>ontologyItem(x.label,x.id,`${x.description}. Parent concept: ${x.parent||'Root class'}`,'atomic',x));
    const definedItems=entries(catalog.defined_classes,x=>ontologyItem(x.label,x.id,x.definition,'defined',x));
    const relationItems=entries(catalog.relations,x=>ontologyItem(x.label,x.id,`${(x.domain||[]).join(' / ')} → ${(x.range||[]).join(' / ')}`,'relation',x));
    const attributeItems=entries(catalog.attributes,x=>ontologyItem(x.label,x.id,`${(x.domain||[]).join(' / ')} · ${x.datatype||''}${x.unit?` · ${x.unit}`:''}`,'attribute',x));
    const constraintItems=entries(catalog.constraints,x=>ontologyItem(x.label,x.id,x.rule,'constraint'));
    const group=(label,count,color,content)=>count?`<details class="ontology-category"><summary><span><i class="${color}"></i>${safe(label)}</span><b>(${count})</b></summary><div class="ontology-entry-list">${content}</div></details>`:'';
    $('#corpus-ontology').innerHTML=`<div class="ontology-browser">${group('Atomic classes',catalog.atomic_classes?.length||0,'organization',atomicItems)}${group('Defined classes',catalog.defined_classes?.length||0,'knowledge',definedItems)}${group('Relations',catalog.relations?.length||0,'source',relationItems)}${group('Attributes & units',catalog.attributes?.length||0,'facility',attributeItems)}${group('Constraints',catalog.constraints?.length||0,'knowledge',constraintItems)}</div>`;
  };
  if(result)renderOntology();
})();
