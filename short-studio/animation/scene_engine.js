// Original local SceneLab prototype. Deterministic affine model shared with plate rendering.
(function(root){
'use strict';
const W=540,H=960,clamp=x=>Math.max(0,Math.min(1,x));
const fail=m=>{throw Error(m)};
const num=(n,min=-4000,max=4000)=>typeof n==='number'&&Number.isFinite(n)&&n>=min&&n<=max;
const vec=(a,n=2)=>Array.isArray(a)&&a.length===n&&a.every(v=>num(v));
const color=c=>typeof c==='string'&&/^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(c);

function keys(o,allowed){
if(!o||typeof o!=='object'||Array.isArray(o)||Object.keys(o).some(k=>!allowed.includes(k)))fail('Unexpected object keys');
}

function paint(p){
if(color(p))return;
if(!p)fail('Invalid paint');
keys(p,['kind','from','to','radius','stops']);
if(!['linear','radial'].includes(p.kind)||!vec(p.from)||!vec(p.to)||p.kind==='radial'&&!num(p.radius,1,3000)||!Array.isArray(p.stops)||p.stops.length<2||p.stops.length>8)fail('Invalid gradient');
let prev=-1;
for(const s of p.stops){
if(!Array.isArray(s)||s.length!==2||!num(s[0],0,1)||s[0]<prev||!color(s[1]))fail('Invalid stop');
prev=s[0];
}
}

const properties={x:v=>num(v),y:v=>num(v),rotation:v=>num(v,-7200,7200),sx:v=>num(v,.01,20),sy:v=>num(v,.01,20),opacity:v=>num(v,0,1)};
const defaults={x:0,y:0,rotation:0,sx:1,sy:1,opacity:1};

function track(t,valid){
if(!Array.isArray(t)||t.length<2||t.length>60)fail('Invalid track');
let prev=-1;
for(const k of t){
keys(k,['at','value','ease']);
if(!num(k.at,0,1)||k.at<=prev||!valid(k.value)||k.ease!==undefined&&!['linear','smooth','hold'].includes(k.ease))fail('Invalid keyframe');
prev=k.at;
}
if(t[0].at!==0||t.at(-1).at!==1)fail('Tracks need endpoints 0 and 1');
}

function validate(scene){
keys(scene,['version','name','duration','background','nodes','links']);
if(scene.version!==1||typeof scene.name!=='string'||scene.name.length>80||!num(scene.duration,1,60)||!Array.isArray(scene.nodes)||!scene.nodes.length||scene.nodes.length>180)fail('Invalid scene');
paint(scene.background);
let ids=new Set(),active=0;
for(const n of scene.nodes){
keys(n,['id','parent','kind','transform','tracks','fill','stroke','width','r','rx','ry','w','h','points','text','size','closed']);
if(typeof n.id!=='string'||!/^[a-zA-Z0-9_-]{1,40}$/.test(n.id)||ids.has(n.id)||n.parent!==undefined&&!ids.has(n.parent))fail('Invalid IDs');
ids.add(n.id);
if(!['group','ellipse','rect','polygon','line','text'].includes(n.kind))fail('Invalid shape');
if(n.transform){
keys(n.transform,Object.keys(properties));
for(const [p,v] of Object.entries(n.transform))if(!properties[p](v))fail('Invalid transform');
}
if(n.tracks){
keys(n.tracks,Object.keys(properties));
for(const [p,t] of Object.entries(n.tracks)){
track(t,properties[p]);
if(p!=='opacity'&&t.some(k=>k.value!==t[0].value))active++;
}
}
if(n.fill!==undefined)paint(n.fill);
if(n.stroke!==undefined)paint(n.stroke);
if(n.width!==undefined&&!num(n.width,.1,80))fail('Invalid width');
if(n.kind==='ellipse'&&(!num(n.rx,.5,2000)||!num(n.ry,.5,2000)))fail('Invalid ellipse');
if(n.kind==='rect'&&(!num(n.w,1,3000)||!num(n.h,1,3000)||n.r!==undefined&&!num(n.r,0,Math.min(n.w,n.h)/2)))fail('Invalid rect');
if(['polygon','line'].includes(n.kind)&&(!Array.isArray(n.points)||n.points.length<2||n.points.length>250||!n.points.every(p=>vec(p))))fail('Invalid path');
if(n.kind==='text'&&(typeof n.text!=='string'||n.text.length>100||!num(n.size,8,70)))fail('Invalid label');
}
const links=scene.links??[];
if(!Array.isArray(links)||links.length>80)fail('Invalid links');
for(const l of links){
keys(l,['from','to','color','width','layer']);
for(const a of [l.from,l.to]){
keys(a,['id','point']);
if(!ids.has(a.id)||!vec(a.point))fail('Invalid anchor');
}
if(!color(l.color)||!num(l.width,.1,80)||!['behind','front'].includes(l.layer))fail('Invalid link');
}
if(!active)fail('No geometric animation');
return scene;
}

function value(t,p){
if(!t)return undefined;
if(p<=0)return t[0].value;
if(p>=1)return t.at(-1).value;
for(let i=1;i<t.length;i++){
if(p<=t[i].at){
const a=t[i-1],b=t[i],u=clamp((p-a.at)/(b.at-a.at)),e=b.ease==='hold'?(u===1?1:0):b.ease==='smooth'?u*u*(3-2*u):u;
return a.value+(b.value-a.value)*e;
}
}
return t.at(-1).value;
}

function mul(a,b){
return [a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5]];
}

function state(scene,p){
p=clamp(p);
let states=new Map();
for(const n of scene.nodes){
let t={...defaults,...n.transform};
for(const [k,tr] of Object.entries(n.tracks??{}))t[k]=value(tr,p);
let a=t.rotation*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
let m=[c*t.sx,s*t.sx,-s*t.sy,c*t.sy,t.x,t.y];
let parent=states.get(n.parent);
states.set(n.id,{m:parent?mul(parent.m,m):m,opacity:t.opacity*(parent?.opacity??1)});
}
return states;
}

function anchor(states,a){
const m=states.get(a.id).m,[x,y]=a.point;
return [m[0]*x+m[2]*y+m[4],m[1]*x+m[3]*y+m[5]];
}

function style(ctx,p){
if(typeof p==='string')return p;
let g=p.kind==='linear'?ctx.createLinearGradient(...p.from,...p.to):ctx.createRadialGradient(...p.from,0,...p.to,p.radius);
for(const [at,c] of p.stops)g.addColorStop(at,c);
return g;
}

function render(ctx,scene,p){
const states=state(scene,p);
ctx.save();
ctx.globalAlpha=1;
ctx.fillStyle=style(ctx,scene.background);
ctx.fillRect(0,0,W,H);

const links=layer=>{
for(const l of scene.links??[]){
if(l.layer!==layer)continue;
const a=anchor(states,l.from),b=anchor(states,l.to);
ctx.save();
ctx.strokeStyle=l.color;
ctx.lineWidth=l.width;
ctx.lineCap='round';
ctx.beginPath();
ctx.moveTo(...a);
ctx.lineTo(...b);
ctx.stroke();
ctx.restore();
}
};
links('behind');

for(const n of scene.nodes){
if(n.kind==='group')continue;
const s=states.get(n.id);
ctx.save();
ctx.transform(...s.m);
ctx.globalAlpha=s.opacity;
ctx.lineJoin='round';
ctx.lineCap='round';
if(n.fill)ctx.fillStyle=style(ctx,n.fill);
if(n.stroke)ctx.strokeStyle=style(ctx,n.stroke);
ctx.lineWidth=n.width??1;
ctx.beginPath();

switch(n.kind){
case'ellipse':ctx.ellipse(0,0,n.rx,n.ry,0,0,Math.PI*2);break;
case'rect':ctx.roundRect(-n.w/2,-n.h/2,n.w,n.h,n.r??0);break;
case'polygon':
case'line':
ctx.moveTo(...n.points[0]);
for(const pt of n.points.slice(1))ctx.lineTo(...pt);
if(n.kind==='polygon'||n.closed)ctx.closePath();
break;
case'text':
ctx.font=`600 ${n.size}px sans-serif`;
ctx.textAlign='center';
ctx.textBaseline='middle';
if(n.fill)ctx.fillText(n.text,0,0);
if(n.stroke)ctx.strokeText(n.text,0,0);
break;
}
if(n.kind!=='text'){
if(n.fill)ctx.fill();
if(n.stroke)ctx.stroke();
}
ctx.restore();
}
links('front');
ctx.restore();
return states;
}

const api={W,H,validate,state,anchor,render};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.SceneLab=api;
})(typeof globalThis!=='undefined'?globalThis:this);
