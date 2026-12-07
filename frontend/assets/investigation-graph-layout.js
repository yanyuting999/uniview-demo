/* Smooth, low-bend routing for the investigation graph. */
((root)=>{
  'use strict';
  const textWidth=(text,size)=>[...text].reduce((sum,c)=>sum+size*(c.charCodeAt(0)>255?1:.56),0);
  function box(node,p){const lines=node.label.match(/.{1,8}/gu)||[''],width=Math.max(72,...lines.map(s=>textWidth(s,16)+16));return {left:p.x-width/2,right:p.x+width/2,top:p.y-33,bottom:p.y+49+18*(lines.length-1+Number(!!node.investigation))};}
  function overlaps(a,b,pad=0){return a.left<b.right+pad&&a.right>b.left-pad&&a.top<b.bottom+pad&&a.bottom>b.top-pad;}
  function sharesSegment(a,b,c,d){
    const dx=b.x-a.x,dy=b.y-a.y,length=Math.hypot(dx,dy);
    if(length<.01)return false;
    if(Math.abs(dx*(c.y-a.y)-dy*(c.x-a.x))>.01*length||Math.abs(dx*(d.y-a.y)-dy*(d.x-a.x))>.01*length)return false;
    const first=((c.x-a.x)*dx+(c.y-a.y)*dy)/length,last=((d.x-a.x)*dx+(d.y-a.y)*dy)/length;
    return Math.min(length,Math.max(first,last))-Math.max(0,Math.min(first,last))>.5;
  }
  function crossesBox(a,b,rect,pad=0){
    const bounds={left:rect.left-pad,right:rect.right+pad,top:rect.top-pad,bottom:rect.bottom+pad};
    let lo=0,hi=1;
    for(const [axis,low,high] of [['x',bounds.left,bounds.right],['y',bounds.top,bounds.bottom]]){
      const delta=b[axis]-a[axis];
      if(!delta){if(a[axis]<=low||a[axis]>=high)return false;continue;}
      const first=(low-a[axis])/delta,last=(high-a[axis])/delta;
      lo=Math.max(lo,Math.min(first,last));hi=Math.min(hi,Math.max(first,last));
      if(lo>=hi)return false;
    }
    return true;
  }
  function segmentCrosses(a,b,c,d){
    const abx=b.x-a.x,aby=b.y-a.y,cdx=d.x-c.x,cdy=d.y-c.y,denom=abx*cdy-aby*cdx;
    if(Math.abs(denom)<1e-6)return false;
    const acx=c.x-a.x,acy=c.y-a.y,t=(acx*cdy-acy*cdx)/denom,u=(acx*aby-acy*abx)/denom;
    return t>.08&&t<.92&&u>.08&&u<.92;
  }
  function curvePoint(a,c,b,t){const u=1-t;return {x:u*u*a.x+2*u*t*c.x+t*t*b.x,y:u*u*a.y+2*u*t*c.y+t*t*b.y};}
  function sampleCurve(a,c,b,steps=20){return Array.from({length:steps+1},(_,i)=>curvePoint(a,c,b,i/steps));}
  function advanceLayout(nodes,positions,targets,step,ticks){
    const alpha=1-step/ticks,forces=new Map(nodes.map(n=>[n.id,{x:0,y:0}]));
    for(let i=0;i<nodes.length;i++)for(let k=i+1;k<nodes.length;k++){
      const a=positions.get(nodes[i].id),b=positions.get(nodes[k].id),dx=a.x-b.x||.5,dy=a.y-b.y||.5,d=Math.hypot(dx,dy),f=Math.max(0,120-d)/Math.max(1,d)*.12*alpha;
      forces.get(nodes[i].id).x+=dx*f;forces.get(nodes[i].id).y+=dy*f;
      forces.get(nodes[k].id).x-=dx*f;forces.get(nodes[k].id).y-=dy*f;
    }
    // A fixed movement cap could stop two changing rows halfway through a swap.
    // The spring converges within the finite animation and reaches its safe slots.
    const attraction=Math.max(.2,1/(ticks-step));
    for(const node of nodes){
      const p=positions.get(node.id),target=targets.get(node.id),force=forces.get(node.id);
      p.x+=(target.x-p.x)*attraction+force.x*alpha;
      p.y+=(target.y-p.y)*attraction+force.y*alpha;
      if(step===ticks-1){p.x=target.x;p.y=target.y;}
    }
  }
  function routeEdges(nodes,edges,positions,options={}){
    const height=options.height||500,width=options.width||860;
    const boxes=new Map(nodes.filter(n=>positions.has(n.id)).map(n=>[n.id,box(n,positions.get(n.id))])),routes=new Array(edges.length),placedLabels=[];
    const distance=edge=>{const a=positions.get(edge.source),b=positions.get(edge.target);return !a||!b?Infinity:Math.hypot(b.x-a.x,b.y-a.y);};
    const ordered=[...edges.keys()].sort((i,j)=>Number(!!edges[i].context_only)-Number(!!edges[j].context_only)||distance(edges[i])-distance(edges[j]));
    for(const index of ordered){
      const edge=edges[index],a=positions.get(edge.source),b=positions.get(edge.target);
      if(!a||!b){routes[index]={path:'',label:null,points:[],fallback:true};continue;}
      const dx=b.x-a.x,dy=b.y-a.y,length=Math.hypot(dx,dy)||1,ux=dx/length,uy=dy/length,nx=-uy,ny=ux;
      const start={x:a.x+ux*Math.min(29,length*.24),y:a.y+uy*Math.min(29,length*.24)};
      const end={x:b.x-ux*Math.min(32,length*.24),y:b.y-uy*Math.min(32,length*.24)};
      const preferred=Number.isFinite(edge.curveOffset)?edge.curveOffset:0;
      const candidates=[preferred,0,-20,20,-38,38,-56,56,-78,78,-102,102,-128,128,-156,156,-184,184]
        .filter((value,index,all)=>all.indexOf(value)===index);let best=null;
      for(const offset of candidates){
        const control={x:(start.x+end.x)/2+nx*offset,y:(start.y+end.y)/2+ny*offset},points=sampleCurve(start,control,end),otherNodes=[...boxes].filter(([id])=>id!==edge.source&&id!==edge.target).map(([,rect])=>rect);
        let nodeHits=0,lineCrossings=0,labelHits=0,outOfBounds=0;
        for(let p=1;p<points.length;p++){
          const first=points[p-1],last=points[p];
          if(first.x<4||first.x>width-4||first.y<4||first.y>height-4)outOfBounds++;
          for(const rect of otherNodes)if(crossesBox(first,last,rect,2)){nodeHits++;break;}
          for(const route of routes)if(route?.points)for(let q=1;q<route.points.length;q++)if(segmentCrosses(first,last,route.points[q-1],route.points[q]))lineCrossings++;
          for(const rect of placedLabels)if(crossesBox(first,last,rect,2))labelHits++;
        }
        const score=nodeHits*6000+labelHits*5000+outOfBounds*3000+lineCrossings*110+Math.abs(offset-preferred)*.42;
        if(!best||score<best.score)best={control,points,score,offset};
      }
      const route={path:`M${start.x},${start.y} Q${best.control.x},${best.control.y} ${end.x},${end.y}`,label:null,points:best.points,fallback:false};
      const label=edge.displayLabel||'',labelWidth=Math.max(42,textWidth(label,11)),labelHeight=18,labelChoices=[];
      for(const t of [.42,.5,.58]){
        const point=curvePoint(start,best.control,end,t),tx=2*((1-t)*(best.control.x-start.x)+t*(end.x-best.control.x)),ty=2*((1-t)*(best.control.y-start.y)+t*(end.y-best.control.y)),tl=Math.hypot(tx,ty)||1,lnx=-ty/tl,lny=tx/tl;
        for(const offset of [-18,18,-30,30,-42,42]){
          const x=point.x+lnx*offset,y=point.y+lny*offset,rect={left:x-labelWidth/2-4,right:x+labelWidth/2+4,top:y-labelHeight/2,bottom:y+labelHeight/2};
          if(rect.left<4||rect.right>width-4||rect.top<4||rect.bottom>height-4)continue;
          if([...boxes.values(),...placedLabels].some(bounds=>overlaps(rect,bounds,3)))continue;
          if(best.points.some((p,i)=>i&&crossesBox(best.points[i-1],p,rect,2)))continue;
          if(routes.some(other=>other?.points?.some((p,i)=>i&&crossesBox(other.points[i-1],p,rect,2))))continue;
          labelChoices.push({x,y,rect,score:Math.abs(offset)+Math.abs(t-.5)*20});
        }
      }
      labelChoices.sort((x,y)=>x.score-y.score);route.label=labelChoices[0]||null;
      if(route.label)placedLabels.push(route.label.rect);
      routes[index]=route;
    }
    // A later edge can have no clear detour around an earlier label. In that
    // case keep the relationship line readable and omit the conflicting label.
    for(const route of routes){
      if(!route?.label)continue;
      if(routes.some(other=>other?.points?.some((p,i)=>i&&crossesBox(other.points[i-1],p,route.label.rect,2))))route.label=null;
    }
    return routes;
  }
  const api={routeEdges,box,overlaps,crossesBox,sharesSegment,advanceLayout};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.UniViewGraphLayout=api;
})(typeof window!=='undefined'?window:this);
