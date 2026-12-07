/* The panoramic graph uses the same bounded projection as the workbench. */
window.UniViewOverview=(()=>{
  let graph,projection,positions=new Map(),targets,revealed=new Set(),selected=null;
  let canvas,ctx,camera={x:0,y:0,scale:1},drag,clickTimer,run=0,observer;
  const names={DO_WARNING:'Dissolved-oxygen alert',SEVERE_LOW_DO:'Severe low dissolved oxygen',ALGAL_BLOOM_RISK:'Algal-bloom risk',RECOVERY:'Monitoring recovery'};
  const label=node=>names[node.label]||node.label;
  function draw(){
    if(!canvas||!projection)return;
    const rect=canvas.getBoundingClientRect();if(!rect.width||!rect.height)return;
    const dpr=window.devicePixelRatio||1;
    canvas.width=Math.round(rect.width*dpr);canvas.height=Math.round(rect.height*dpr);
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,rect.width,rect.height);
    const neighbors=new Set([selected]);
    for(const edge of projection.links)if(edge.source===selected||edge.target===selected){neighbors.add(edge.source);neighbors.add(edge.target);}
    ctx.translate(camera.x,camera.y);ctx.scale(camera.scale,camera.scale);
    for(const edge of projection.links){
      const a=positions.get(edge.source),b=positions.get(edge.target);if(!a||!b)continue;
      ctx.globalAlpha=selected&&!neighbors.has(edge.source)&&!neighbors.has(edge.target)?.12:.7;
      ctx.strokeStyle=edge.aggregate?'#856ea4':'#6ba99d';ctx.lineWidth=edge.aggregate?1:1.8;
      ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
    }
    for(const node of projection.nodes){
      const p=positions.get(node.id),picked=node.id===selected;
      ctx.globalAlpha=selected&&!neighbors.has(node.id)?.2:1;
      ctx.beginPath();ctx.arc(p.x,p.y,node.aggregate?13:25,0,Math.PI*2);
      ctx.fillStyle=node.aggregate?'#e7dcef':picked?'#f5be73':node.kind==='Value'?'#69818e':nodeColor(node);ctx.fill();
      if(picked){ctx.strokeStyle='#fff';ctx.lineWidth=3;ctx.stroke();}
      ctx.textAlign='center';ctx.textBaseline='middle';
      if(node.aggregate){ctx.fillStyle='#60427c';ctx.font='bold 14px Microsoft YaHei';ctx.fillText(String(node.memberIds.length),p.x,p.y);}
      else{ctx.fillStyle='#e5f1ec';ctx.font='19px Microsoft YaHei';ctx.fillText(label(node).slice(0,20),p.x,p.y+45);}
    }
    ctx.globalAlpha=1;
    canvas.dataset.nodeCount=String(projection.nodes.length);
    canvas.dataset.hiddenCount=String(projection.hiddenNodes);
    canvas.dataset.layoutStatus=run?'settling':'stable';
    canvas.nextElementSibling.textContent=`${projection.nodes.filter(n=>!n.aggregate).length} visible entities · ${projection.hiddenNodes} grouped records · drag to pan · scroll to zoom · click to focus · double-click to reveal two hops`;
  }
  function fit(){
    if(!positions.size)return;
    const rect=canvas.getBoundingClientRect();if(!rect.width||!rect.height)return;
    const points=[...(targets||positions).values()],left=Math.min(...points.map(p=>p.x))-110,right=Math.max(...points.map(p=>p.x))+110,top=Math.min(...points.map(p=>p.y))-65,bottom=Math.max(...points.map(p=>p.y))+90;
    const scale=Math.max(.12,Math.min(1.8,(rect.width-32)/(right-left),(rect.height-60)/(bottom-top)));
    camera={x:rect.width/2-(left+right)/2*scale,y:(rect.height-25)/2-(top+bottom)/2*scale,scale};draw();
  }
  function project(){
    const previous=positions;projection=UniViewResources.projection(graph,revealed);
    targets=UniViewResources.layout(projection,previous);positions=new Map();
    for(const node of projection.nodes)positions.set(node.id,{...(previous.get(node.id)||previous.get(node.owner)||targets.get(node.id))});
    const token=++run;fit();let step=0;
    function advance(){
      if(token!==run)return;
      const attraction=Math.max(.13,1/(48-step));
      for(const [id,p] of positions){const t=targets.get(id);p.x+=(t.x-p.x)*attraction;p.y+=(t.y-p.y)*attraction;}
      step++;if(step===48)run=0;draw();if(step<48)requestAnimationFrame(advance);
    }
    requestAnimationFrame(advance);
  }
  function inspect(node){
    if(!node.aggregate){inspectFullNode(node.id);return;}
    const owner=graph.nodes.find(n=>n.id===node.owner);
    document.querySelector('#overview-inspector').innerHTML=`<h3>Related records for ${esc(owner?.label||'entity')}</h3><p>${node.memberIds.length} records are grouped here.</p>${node.breakdown.map(item=>`<p>${esc(item.kind)} (${item.count})</p>`).join('')}<p>Double-click the count marker to reveal this group.</p>`;
  }
  function focus(node){
    selected=node.id;const p=positions.get(node.id),rect=canvas.getBoundingClientRect();
    camera.x=rect.width/2-p.x*camera.scale;camera.y=rect.height/2-p.y*camera.scale;inspect(node);draw();
  }
  function expand(node){
    if(node.aggregate)node.memberIds.slice(0,24).forEach(id=>revealed.add(id));
    else revealed=UniViewResources.expandTwoHops(graph,node.id,revealed).revealed;
    selected=node.aggregate?node.owner:node.id;project();inspect(node);
  }
  function hit(event){
    const rect=canvas.getBoundingClientRect(),x=(event.clientX-rect.left-camera.x)/camera.scale,y=(event.clientY-rect.top-camera.y)/camera.scale;
    return projection.nodes.slice().reverse().find(node=>{const p=positions.get(node.id);return Math.hypot(x-p.x,y-p.y)<(node.aggregate?17:29);});
  }
  function mount(data){
    graph=data;revealed=new Set();selected=null;positions=new Map();observer?.disconnect();
    const host=document.querySelector('#overview-graph');
    host.innerHTML='<canvas class="full-graph-canvas" aria-label="Expandable full knowledge graph"></canvas><div class="full-graph-hint"></div>';
    canvas=host.querySelector('canvas');ctx=canvas.getContext('2d');
    const toolbar=document.querySelector('.graph-tools');
    toolbar.querySelectorAll('[data-layout]').forEach(button=>button.remove());
    if(!document.querySelector('#full-graph-search'))toolbar.insertAdjacentHTML('afterbegin','<input id="full-graph-search" class="full-graph-search" type="search" placeholder="Search entities or IDs" aria-label="Search full knowledge graph"><button id="full-graph-fit" class="tool-button" type="button">Fit</button><button id="full-graph-collapse" class="tool-button" type="button">Collapse details</button>');
    document.querySelector('#full-graph-fit').onclick=fit;
    document.querySelector('#full-graph-collapse').onclick=()=>{revealed=new Set();selected=null;project();document.querySelector('#overview-inspector').textContent='Additional related records are collapsed. Select an entity to focus or double-click to reveal more.';};
    document.querySelector('#full-graph-search').oninput=event=>{
      const q=event.target.value.trim().toLowerCase();if(!q){selected=null;draw();return;}
      const node=graph.nodes.find(n=>n.label.toLowerCase()===q||n.id.toLowerCase()===q)||graph.nodes.find(n=>n.label.toLowerCase().includes(q)||n.id.toLowerCase().includes(q));
      if(!node)return;revealed.add(node.id);revealed=UniViewResources.expandTwoHops(graph,node.id,revealed,12).revealed;project();focus(node);
    };
    canvas.addEventListener('wheel',event=>{event.preventDefault();const rect=canvas.getBoundingClientRect(),mx=event.clientX-rect.left,my=event.clientY-rect.top,next=Math.max(.12,Math.min(5,camera.scale*(event.deltaY<0?1.12:.89))),ratio=next/camera.scale;camera={x:mx-(mx-camera.x)*ratio,y:my-(my-camera.y)*ratio,scale:next};draw();},{passive:false});
    canvas.addEventListener('pointerdown',event=>{if(event.button!==0)return;canvas.setPointerCapture(event.pointerId);drag={x:event.clientX,y:event.clientY,cx:camera.x,cy:camera.y,moved:false};});
    canvas.addEventListener('pointermove',event=>{if(!drag)return;if(Math.hypot(event.clientX-drag.x,event.clientY-drag.y)>4)drag.moved=true;if(drag.moved){clearTimeout(clickTimer);camera.x=drag.cx+event.clientX-drag.x;camera.y=drag.cy+event.clientY-drag.y;draw();}});
    canvas.addEventListener('pointerup',event=>{const active=drag;drag=null;if(!active||active.moved)return;const node=hit(event);if(node){clearTimeout(clickTimer);clickTimer=setTimeout(()=>focus(node),240);}});
    canvas.addEventListener('pointercancel',()=>{drag=null;});
    canvas.addEventListener('dblclick',event=>{event.preventDefault();clearTimeout(clickTimer);const node=hit(event);if(node)expand(node);});
    project();observer=new ResizeObserver(()=>{fit();});observer.observe(host);
  }
  return {mount};
})();
