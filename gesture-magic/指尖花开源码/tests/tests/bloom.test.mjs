import test from 'node:test';
import assert from 'node:assert/strict';
import {flowerData,handOpenness,palmOnScreen,damp} from '../dist/bloom-math.js';

test('all 80,000 particles have finite bud and bloom positions, with distinct petal geometry',()=>{
  const d=flowerData(80000);
  assert.equal(d.open.length,240000);
  assert.ok([...d.open,...d.closed,...d.info].every(Number.isFinite));
  let budWidth=0,bloomWidth=0;
  for(let i=0;i<64000;i++) {budWidth=Math.max(budWidth,Math.abs(d.closed[i*3]));bloomWidth=Math.max(bloomWidth,Math.abs(d.open[i*3]));}
  assert.ok(bloomWidth>budWidth*4);
  // A flower unfolds; the open and closed positions are not a uniform scaling.
  const ratios=[];
  for(let i=100;i<200;i++) if(Math.abs(d.closed[i*3])>1)ratios.push(d.open[i*3]/d.closed[i*3]);
  assert.ok(Math.max(...ratios)-Math.min(...ratios)>2);
});
function sampleHand(open){
  const hand=Array.from({length:21},()=>({x:.5,y:.57,z:0}));
  hand[0]={x:.5,y:.75};hand[9]={x:.5,y:.58};
  for(const [j,id] of [8,12,16,20].entries())hand[id]={x:.38+j*.08,y:open?.35:.65};
  hand[4]={x:open?.25:.39,y:open?.52:.65};
  return hand;
}
test('open palm blooms, closed fist contracts, and camera distance does not change openness',()=>{
  const open=sampleHand(true),closed=sampleHand(false);
  assert.ok(handOpenness(open,16/9)>.9);
  assert.ok(handOpenness(closed,16/9)<.1);
  const scaled=open.map(p=>({x:(p.x-.5)*.5+.5,y:(p.y-.5)*.5+.5}));
  assert.ok(Math.abs(handOpenness(open,16/9)-handOpenness(scaled,16/9))<1e-6);
});
test('mirrored object-fit cover keeps the palm aligned on landscape and portrait screens',()=>{
  assert.deepEqual(palmOnScreen({x:.5,y:.5},960,540,1920,1080),{x:.5,y:.5});
  assert.ok(Math.abs(palmOnScreen({x:.25,y:.5},960,540,1920,1080).x-.75)<1e-6);
  const screen=palmOnScreen({x:.5,y:.5},960,540,390,844);
  assert.ok(Math.abs(screen.x-.5)<1e-6);
  assert.ok(Math.abs(screen.y-.5)<1e-6);
});
test('smoothing has the same response at different refresh rates',()=>{
  let a=0,b=0;
  for(let i=0;i<30;i++)a=damp(a,1,6,1/30);
  for(let i=0;i<120;i++)b=damp(b,1,6,1/120);
  assert.ok(Math.abs(a-b)<1e-10);
});
