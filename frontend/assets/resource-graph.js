/* Bounded resource projections. The complete graph remains searchable. */
((root)=>{
  'use strict';
  // Graph API properties are literal facts (time, value, status), while
  // ontology types are carried in class_uris.  Older payloads may still
  // place a class on a property, so accept both without treating a fact
  // record as a class URI.
  const classes=n=>[
    ...(n.properties||[]).map(p=>p?.class).filter(c=>typeof c==='string'&&c),
    ...(n.class_uris||[]).filter(c=>typeof c==='string'&&c),
  ].map(c=>c.split('#').pop().replace(/^demo10_/,''));
  const detail=n=>classes(n).some(c=>['Observation','ResponseAction','WaterSample','CalibrationSample','RecordStatement','SourceDocument'].includes(c));
  const value=n=>n.kind==='Value'||classes(n).some(c=>['ValueEntity','NumericValue','TimeInstant','BooleanValue','TravelTime'].includes(c));
  function projection(graph,revealed=new Set(),limits={}){
    const nodes=graph.nodes||[],links=graph.links||[],map=new Map(nodes.map(n=>[n.id,n]));
    const business=nodes.filter(n=>!value(n)&&!detail(n));
    const businessIds=new Set(business.map(n=>n.id));
    // A total-degree ranking promotes entities that only point to hidden
    // values or record rows.  Compute degree only across business entities,
    // so the default view contains complete operational, ownership and
    // river-network components instead of a cloud of disconnected labels.
    const structuralDegree=new Map(business.map(n=>[n.id,0]));
    for(const edge of links){
      if(!businessIds.has(edge.source)||!businessIds.has(edge.target))continue;
      structuralDegree.set(edge.source,(structuralDegree.get(edge.source)||0)+1);
      structuralDegree.set(edge.target,(structuralDegree.get(edge.target)||0)+1);
    }
    const ranked=business.filter(n=>(structuralDegree.get(n.id)||0)>0).sort((a,b)=>(structuralDegree.get(b.id)||0)-(structuralDegree.get(a.id)||0)||a.label.localeCompare(b.label));
    // The present corpus has fewer than 96 connected business entities, so
    // every connected component is shown.  Explicitly revealed entities are
    // preserved even when they have no current business-to-business edge.
    const keep=new Set([...ranked.slice(0,limits.business||96).map(n=>n.id),...revealed]);
    const shown=nodes.filter(n=>keep.has(n.id)),out=links.filter(e=>keep.has(e.source)&&keep.has(e.target));
    const groups=new Map();
    for(const edge of links){
      const owner=keep.has(edge.source)&&!keep.has(edge.target)?edge.source:keep.has(edge.target)&&!keep.has(edge.source)?edge.target:null;
      if(!owner)continue;
      const hidden=map.get(owner===edge.source?edge.target:edge.source);if(!hidden)continue;
      const kind=value(hidden)?'Property values':detail(hidden)?'Observations & records':'Related entities';
      if(!groups.has(owner))groups.set(owner,{members:new Set(),kinds:new Map()});
      const group=groups.get(owner);group.members.add(hidden.id);
      if(!group.kinds.has(kind))group.kinds.set(kind,new Set());group.kinds.get(kind).add(hidden.id);
    }
    for(const [owner,group] of groups){const ids=group.members,id='GROUP:'+owner;
      shown.push({id,label:'More relationships',kind:'Aggregate',aggregate:true,owner,memberIds:[...ids],breakdown:[...group.kinds].map(([kind,items])=>({kind,count:items.size})),degree:ids.size,properties:[]});
      out.push({id:'edge-'+id,source:owner,target:id,property:'aggregate',label:`Grouped ${ids.size} records`,aggregate:true});
    }
    return {
      nodes:shown,
      links:out,
      totalNodes:nodes.length,
      totalLinks:links.length,
      visibleBusinessNodes:[...keep].length,
      aggregateCount:groups.size,
      hiddenNodes:nodes.length-keep.size,
    };
  }
  function expandTwoHops(graph,start,revealed=new Set(),limit=28){
    const links=graph.links||[],map=new Map(graph.nodes.map(n=>[n.id,n])),seen=new Set([start]),queue=[start];
    let frontier=queue;
    for(let hop=0;hop<2;hop++){const next=[];for(const id of frontier)for(const e of links){const peer=e.source===id?e.target:e.target===id?e.source:null;if(peer&&!seen.has(peer)){seen.add(peer);next.push(peer);}}frontier=next;}
    const candidates=[...seen].filter(id=>id!==start&&!revealed.has(id)).sort((a,b)=>Number(value(map.get(a)))-Number(value(map.get(b)))||Number(detail(map.get(a)))-Number(detail(map.get(b)))||a.localeCompare(b));
    const result=new Set(revealed);result.add(start);candidates.slice(0,limit).forEach(id=>result.add(id));
    return {revealed:result,remaining:Math.max(0,candidates.length-limit),added:Math.min(limit,candidates.length)};
  }
  function layout(graph,previous=new Map()){
    const nodes=graph.nodes,links=graph.links,positions=new Map(),business=nodes.filter(n=>!n.aggregate),centers=new Map();
    const names={DO_WARNING:'Dissolved-oxygen alert',SEVERE_LOW_DO:'Severe low dissolved oxygen',ALGAL_BLOOM_RISK:'Algal-bloom risk',RECOVERY:'Monitoring recovery'};
    const width=n=>{const label=(names[n.label]||n.label).slice(0,20);return Math.max(68,[...label].reduce((sum,c)=>sum+(c.charCodeAt(0)>255?20:11),0)+16);};
    const adjacency=new Map(business.map(n=>[n.id,new Set()]));
    for(const e of links)if(adjacency.has(e.source)&&adjacency.has(e.target)){adjacency.get(e.source).add(e.target);adjacency.get(e.target).add(e.source);}
    const visited=new Set(),components=[];
    for(const n of business)if(!visited.has(n.id)){const component=[],q=[n.id];visited.add(n.id);while(q.length){const id=q.shift();component.push(id);for(const p of adjacency.get(id))if(!visited.has(p)){visited.add(p);q.push(p);}}components.push(component);}
    components.sort((a,b)=>b.length-a.length);
    components.forEach((component,i)=>{const angle=i*2.39996,r=i?140+Math.sqrt(i)*80:0,c={x:430+Math.cos(angle)*r*1.2,y:270+Math.sin(angle)*r};
      component.forEach((id,k)=>{const a=k*2.39996,rr=component.length===1?0:38+Math.sqrt(k)*39;centers.set(id,c);positions.set(id,previous.has(id)?{...previous.get(id)}:{x:c.x+Math.cos(a)*rr,y:c.y+Math.sin(a)*rr});});});
    // Fixed number of force iterations; no square boundary clamping.
    for(let tick=0;tick<90;tick++){const alpha=1-tick/90,forces=new Map(business.map(n=>[n.id,{x:0,y:0}]));
      for(let i=0;i<business.length;i++)for(let k=i+1;k<business.length;k++){const a=positions.get(business[i].id),b=positions.get(business[k].id),dx=a.x-b.x||.5,dy=a.y-b.y||.5,d=Math.max(12,Math.hypot(dx,dy)),f=Math.min(5,4000/(d*d))*alpha;forces.get(business[i].id).x+=dx/d*f;forces.get(business[i].id).y+=dy/d*f;forces.get(business[k].id).x-=dx/d*f;forces.get(business[k].id).y-=dy/d*f;}
      for(const e of links){const a=positions.get(e.source),b=positions.get(e.target);if(!a||!b)continue;const dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy)||1,f=(d-150)*.025*alpha;forces.get(e.source).x+=dx/d*f;forces.get(e.source).y+=dy/d*f;forces.get(e.target).x-=dx/d*f;forces.get(e.target).y-=dy/d*f;}
      for(const n of business){const p=positions.get(n.id),c=centers.get(n.id),f=forces.get(n.id);p.x+=f.x+(c.x-p.x)*.003*alpha;p.y+=f.y+(c.y-p.y)*.003*alpha;}
    }
    // Separate complete circle-and-label bounds, including long Chinese names.
    // Counts stay attached to their owner instead of becoming another cloud.
    for(let pass=0;pass<180;pass++){let overlaps=0;
      for(let i=0;i<business.length;i++)for(let k=i+1;k<business.length;k++){
        const a=positions.get(business[i].id),b=positions.get(business[k].id),dx=b.x-a.x,dy=b.y-a.y;
        const ox=(width(business[i])+width(business[k]))/2-Math.abs(dx),oy=110-Math.abs(dy);
        if(ox<=0||oy<=0)continue;overlaps++;
        if(ox<oy){const shift=(ox+1)*.51*(dx<0?-1:1);a.x-=shift;b.x+=shift;}
        else{const shift=(oy+1)*.51*(dy<0?-1:1);a.y-=shift;b.y+=shift;}
      }
      if(!overlaps)break;
    }
    for(const n of nodes.filter(n=>n.aggregate)){const p=positions.get(n.owner)||{x:430,y:250};positions.set(n.id,{x:p.x+25,y:p.y-24});}
    return positions;
  }
  const api={projection,expandTwoHops,layout};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.UniViewResources=api;
})(typeof window!=='undefined'?window:this);
