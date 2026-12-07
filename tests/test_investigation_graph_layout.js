/* Geometry checks for readable relationships, independent of SVG rendering. */
const assert=require('node:assert/strict');
const {routeEdges,box,overlaps,crossesBox,sharesSegment,advanceLayout}=require('../frontend/assets/investigation-graph-layout.js');

function check(nodes,edges,positions,height=500){
  const routes=routeEdges(nodes,edges,positions,{height});
  assert.equal(routes.length,edges.length);
  routes.forEach((route,i)=>{
    assert.ok(!route.fallback,'ordinary river graphs must have an unobstructed route');
    assert.ok(route.points.every(p=>p.x>=0&&p.x<=860&&p.y>=0&&p.y<=height));
    nodes.filter(n=>n.id!==edges[i].source&&n.id!==edges[i].target).forEach(n=>{
      const bounds=box(n,positions.get(n.id));
      for(let k=1;k<route.points.length;k++)assert.ok(!crossesBox(route.points[k-1],route.points[k],bounds),`edge ${i} crossed ${n.label}`);
    });
    if(route.label)nodes.forEach(n=>assert.ok(!overlaps(route.label.rect,box(n,positions.get(n.id))),`edge ${i} label overlaps ${n.label}`));
  });
  for(let i=0;i<routes.length;i++)for(let j=i+1;j<routes.length;j++)if(routes[i].label&&routes[j].label)assert.ok(!overlaps(routes[i].label.rect,routes[j].label.rect));
  for(const route of routes)if(route.label)for(const other of routes)for(let i=1;i<other.points.length;i++)assert.ok(!crossesBox(other.points[i-1],other.points[i],route.label.rect),'a line crossed a relationship label');
  return routes;
}
const nodes=['E-17','S-UP1','R-BEC','S-BEC','O-09','R-HHXG','S-HHXG'].map(id=>({id,label:id}));
const positions=new Map([['E-17',{x:85,y:80}],['S-UP1',{x:85,y:300}],['R-BEC',{x:255,y:190}],['S-BEC',{x:430,y:190}],['O-09',{x:430,y:390}],['R-HHXG',{x:600,y:300}],['S-HHXG',{x:775,y:190}]]);
const edges=[['E-17','R-BEC'],['S-UP1','R-BEC'],['R-BEC','S-BEC'],['S-UP1','S-BEC'],['S-BEC','S-HHXG'],['O-09','R-HHXG'],['R-HHXG','S-HHXG'],['R-BEC','R-HHXG']].map(([source,target])=>({source,target,displayLabel:'位于上游'}));
check(nodes,edges,positions);
const obstacleNodes=['A','B','C','D'].map(id=>({id,label:id}));
check(obstacleNodes,[{source:'A',target:'D',displayLabel:'位于上游'},{source:'A',target:'C',displayLabel:'连接'}],new Map([['A',{x:85,y:200}],['B',{x:315,y:200}],['C',{x:545,y:200}],['D',{x:775,y:200}]]));
const expandedNodes=[{id:'E-17',label:'E-17',investigation:{status:'supported'}},{id:'S-BEC',label:'S-BEC',river_positions:[{river:'R-BEC',position:'下游'}]},{id:'facility',label:'精细化工车间末端调节池'},{id:'R-BEC',label:'R-BEC'},{id:'S-HHXG',label:'S-HHXG',river_positions:[{river:'R-HHXG',position:'下游'}]}];
check(expandedNodes,[['E-17','R-BEC'],['E-17','facility'],['R-BEC','S-BEC'],['S-BEC','S-HHXG']].map(([source,target])=>({source,target,displayLabel:'所属生产设施'})),new Map([['E-17',{x:85,y:70}],['facility',{x:315,y:390}],['R-BEC',{x:315,y:70}],['S-BEC',{x:545,y:230}],['S-HHXG',{x:775,y:550}]]),660);
assert.ok(crossesBox({x:0,y:0},{x:30,y:30},{left:10,right:20,top:10,bottom:20}),'diagonal lead segments must also be checked');
const swapping=[{id:'E-17',label:'E-17',investigation:{status:'supported'}},{id:'O-09',label:'O-09',investigation:{status:'excluded'}}];
const previous=new Map([['E-17',{x:85,y:230}],['O-09',{x:85,y:390}]]),slots=new Map([['E-17',{x:85,y:390}],['O-09',{x:85,y:230}]]);
for(let frame=0;frame<32;frame++)advanceLayout(swapping,previous,slots,frame,32);
assert.ok(!overlaps(box(swapping[0],previous.get('E-17')),box(swapping[1],previous.get('O-09'))),'expanded candidates must not stop overlapping halfway through a row change');
assert.ok(previous.get('E-17').y>previous.get('O-09').y,'the finite settling process must finish the requested row change');
// Audited D5 introduces the upstream branch. Include interval context edges,
// which previously reused another entity's port and hid source/destination.
const auditedNodes=['A-03','E-17','O-09','S-UP1上游支渠','S-UP1','R-BEC','S-BEC','R-HHXG','S-HHXG'].map(id=>({id,label:id,...(['A-03','E-17','O-09'].includes(id)?{investigation:{}}:{})}));
const auditedPositions=new Map([['A-03',{x:85,y:80}],['E-17',{x:85,y:285}],['O-09',{x:85,y:490}],['S-UP1上游支渠',{x:223,y:270}],['S-UP1',{x:361,y:270}],['R-BEC',{x:499,y:270}],['S-BEC',{x:637,y:270}],['R-HHXG',{x:637,y:490}],['S-HHXG',{x:775,y:270}]]);
const auditedEdges=[['A-03','S-UP1上游支渠'],['S-UP1上游支渠','S-UP1'],['E-17','R-BEC'],['S-UP1','R-BEC'],['R-BEC','S-BEC'],['R-BEC','R-HHXG'],['S-BEC','S-HHXG'],['R-HHXG','S-HHXG'],['O-09','R-HHXG'],['S-UP1','S-BEC'],['O-09','S-BEC'],['O-09','S-HHXG']].map(([source,target])=>({source,target,displayLabel:'位于上游'}));
const auditedRoutes=check(auditedNodes,auditedEdges,auditedPositions,620);
for(let i=0;i<auditedRoutes.length;i++)for(let j=i+1;j<auditedRoutes.length;j++){
  const first=auditedRoutes[i].points,second=auditedRoutes[j].points;
  for(let p=1;p<first.length;p++)for(let q=1;q<second.length;q++)assert.ok(!sharesSegment(first[p-1],first[p],second[q-1],second[q]),`audited river edges ${i}/${j} share a segment`);
}
// Two Investigation targets can share their two-hop river context. The
// deterministic hop-column layout must keep every node in a distinct lane.
const dualTargetNodes=[
  {id:'S-BEC',label:'S-BEC',spatial_hops:0,is_seed:true},
  {id:'S-HHXG',label:'S-HHXG',spatial_hops:0,is_seed:true},
  {id:'R-BEC',label:'R-BEC',spatial_hops:1},
  {id:'R-HHXG',label:'R-HHXG',spatial_hops:1},
  {id:'E-17',label:'E-17',spatial_hops:2,investigation:{status:'supported'}},
  {id:'S-UP1',label:'S-UP1',spatial_hops:2},
];
const dualPositions=new Map([
  ['S-BEC',{x:90,y:160}],['S-HHXG',{x:90,y:360}],
  ['R-BEC',{x:390,y:160}],['R-HHXG',{x:390,y:360}],
  ['E-17',{x:690,y:120}],['S-UP1',{x:690,y:370}],
]);
for(let i=0;i<dualTargetNodes.length;i++)for(let j=i+1;j<dualTargetNodes.length;j++){
  assert.ok(!overlaps(box(dualTargetNodes[i],dualPositions.get(dualTargetNodes[i].id)),box(dualTargetNodes[j],dualPositions.get(dualTargetNodes[j].id))),`dual-target nodes ${dualTargetNodes[i].label}/${dualTargetNodes[j].label} overlap`);
}
console.log('Graph geometry: routes and labels avoid nodes, other labels and chart bounds; lines do not cross text.');
