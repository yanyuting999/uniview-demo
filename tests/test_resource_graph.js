const assert=require('node:assert/strict');
const fs=require('node:fs');
const {projection,expandTwoHops,layout}=require('../frontend/assets/resource-graph.js');
const data=JSON.parse(fs.readFileSync(require('node:path').join(__dirname,'../data/demo10_graph.json'),'utf8'));
const graph={nodes:data.entities,links:data.relations};
const initial=projection(graph);
assert.ok(initial.nodes.length<graph.nodes.length/2,'initial view must collapse dense observations and values');
assert.ok(initial.nodes.some(n=>n.aggregate&&n.memberIds.length>5));
const represented=new Set(initial.nodes.filter(n=>!n.aggregate).map(n=>n.id));
for(const n of initial.nodes.filter(n=>n.aggregate)){
  assert.equal(n.memberIds.length,new Set(n.memberIds).size);
  assert.ok(n.memberIds.every(id=>!represented.has(id)),'count includes only hidden members');
}
const station=graph.nodes.find(n=>n.label==='S-BEC');
const expansion=expandTwoHops(graph,station.id,new Set(),20);
assert.ok(expansion.revealed.has(station.id));
assert.ok(expansion.added<=20&&expansion.remaining>0,'dense expansion must remain bounded');
const expanded=projection(graph,expansion.revealed);
assert.ok(expanded.nodes.length>initial.nodes.length);
assert.ok(expanded.nodes.some(n=>!n.aggregate&&n.label.startsWith('S-BEC:')),'two hops reveals actual records');
const positions=layout(initial);
assert.equal(positions.size,initial.nodes.length);
assert.ok([...positions.values()].every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)));
console.log(`Resources: ${graph.nodes.length} stored nodes → ${initial.nodes.length} overview nodes; bounded two-hop expansion and exact aggregation passed.`);
