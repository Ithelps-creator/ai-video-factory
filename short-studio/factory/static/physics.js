(() => {
const g=id=>document.getElementById("ps-"+id), root=document.getElementById("physics"), url="/api/physics";
const cameraNames={"reference-matched":"Reference Matched","15-percent-closer":"15% Closer","30-percent-closer":"30% Closer"};
const names={rings:"Ring count",seed:"Seed",pellet:"Ball radius",pitch:"Ring spacing",stroke:"Ring thickness",spin:"Rotation speed",gap:"Gap half-angle",vx:"Initial horizontal velocity",vy:"Initial vertical velocity",low:"First cutoff (Hz)",high:"Second cutoff (Hz)",trapped:"Trapped gain",transition:"One-off audition fade (s)",attack:"Outside attack (s)",release:"Inside return (s)",hall:"Hall intensity",volume:"Music volume"};
let data,p,id,active,revision=0,timer,frameURL,drag,loading=false, activeRevision, videoRevision;
function syncInputs(project){
 const orderedPhysics=Object.entries(project.physics).sort(([a],[b])=>a.localeCompare(b));
 const markers=(project.markers||[]).map(m=>[m.kind,m.time,m.priority,m.tolerance]).sort((a,b)=>a[1]-b[1]);
 return JSON.stringify([project.id||null,project.engine,orderedPhysics,project.asset,project.start,project.end,
  project.tail,project.fps,project.seed_locked,markers,project.allow_offset_search===true,(project.sections||[]).filter((part,index,list)=>part.effect!==(list[index+1]?.effect||part.effect)).map(part=>[part.end,part.effect]),project.sections?.[0]?.effect||"muffled"]);
}
let sectionRange, rangeDrag, sectionIndex=0, undoSections=[], redoSections=[], copiedSection, reverbBank;
const players=["source","video","result-audio","gallery-video"];
function stopOthers(keep){
 for(const key of players)if(key!==keep)g(key).pause();
}
function clearResult(){
 for(const key of ["video","result-audio"]){
  const player=g(key);player.pause();player.removeAttribute("src");player.load();player.hidden=true;
 }
 g("still").hidden=false;
}
for(const key of players)g(key).addEventListener("play",()=>{
 stopOthers(key);window.reverbStudio?.pause();
});
document.querySelectorAll("nav button").forEach(b=>b.addEventListener("click",()=>{
 if(b.dataset.view!=="physics"){stopOthers();window.reverbStudio?.pause();}
}));
const asset=()=>data.assets.find(a=>a.id===p.asset);
const status=s=>g("status").textContent=s;
const handle=fn=>async e=>{try{await fn(e);}catch(error){status(error.message);}};
async function api(route="",body){
 const response=await fetch(url+route,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 if(!response.ok)throw Error((await response.json()).error);
 return response;
}
const json=async(route,body)=>(await api(route,body)).json();
function options(node,entries,blank){
 node.replaceChildren();if(blank)node.add(new Option(blank,""));
 for(const [value,label] of entries)node.add(new Option(label,value));
}
function button(text,action){
 const b=document.createElement("button");b.textContent=text;b.onclick=handle(action);return b;
}
function field(parent,key,value,bounds,onchange){
 const label=document.createElement("label"), i=document.createElement("input");
 i.type="number";i.min=bounds[0];i.max=bounds[1];i.step="any";i.value=value;
 i.onchange=()=>{if(i.value&&i.reportValidity())onchange(Number(i.value));};
 label.append(names[key]||key.replaceAll("_"," "),i);parent.append(label);
}
function edit(still=true){
 revision++;window.reverbStudio?.invalidate();
 if((g("video").getAttribute("src")||g("result-audio").getAttribute("src")) && videoRevision!==revision){
  clearResult();status("Settings changed. Generate a fresh preview to review them.");
 }
 if(still){clearTimeout(timer);timer=setTimeout(handle(draw),250);}
}
async function draw(){
 const token=revision,result=await api("/still",{project:p});
 const next=URL.createObjectURL(await result.blob());
 if(token!==revision){URL.revokeObjectURL(next);return;}
 if(frameURL)URL.revokeObjectURL(frameURL);
 frameURL=next;g("still").src=next;
}
const bound=["name","engine","tail","height","fps","filename","start","end","climax","sync","effects","profile","collection"];
function acoustic(){
 const container=g("audio-controls");container.replaceChildren();
 for(const [key,bounds] of Object.entries(data.audio_limits))
  field(container,key,p.audio[key]??data.profiles[p.profile][key],bounds,value=>{p.audio[key]=value;edit(false);});
}
function paint(){
 g("final-clearance").checked=p.final_clearance===true;
 g("directed-time").value=p.directed_time??"";
 g("directed-time").disabled=!g("final-clearance").checked;
 for(const key of bound)g(key).value=p[key]??"";
 g("offset-search").checked=p.allow_offset_search===true;g("projects").value=id||"";g("assets").value=p.asset||"";g("lock").checked=p.seed_locked;
 g("scale").value=g("range").value=p.camera;
 g("camera").value=Object.keys(data.cameras).find(k=>data.cameras[k]===p.camera)||"custom";
 g("camera-note").textContent=p.camera>=data.cameras["30-percent-closer"]?"Approved seed crops the ball on four frames at 30% Closer.":"";
 g("basic").replaceChildren();g("advanced").replaceChildren();
 for(const [key,bounds] of Object.entries(data.fields)){
  const fallback=key==="vx"?data.baseline.balls[0][2]:key==="vy"?data.baseline.balls[0][3]:data.baseline[key];
  field(g(["rings","seed","pellet"].includes(key)?"basic":"advanced"),key,p.physics[key]??fallback,bounds,value=>{p.physics[key]=value;p.marker_offset=null;edit();});
 }
 const arrangement=document.createElement("select");
 options(arrangement,[["bands","Banded openings"],["aligned","Aligned openings"]]);
 arrangement.value=p.physics.gap_distribution||data.baseline.gap_distribution;
 arrangement.onchange=()=>{p.physics.gap_distribution=arrangement.value;p.marker_offset=null;edit();};
 const gapLabel=document.createElement("label");gapLabel.append("Gap arrangement",arrangement);g("advanced").append(gapLabel);
 g("colors").replaceChildren();
 for(const [key,text] of [["arc_color","Ring color"],["background_color","Background color"],["pellet_colors","Ball color"]]){
  const label=document.createElement("label"), i=document.createElement("input"), rgb=p.style[key]??data.baseline[key];
  i.type="color";i.value="#"+(key==="pellet_colors"?rgb[0]:rgb).map(x=>x.toString(16).padStart(2,"0")).join("");
  i.oninput=()=>{const v=i.value.slice(1).match(/../g).map(x=>parseInt(x,16));p.style[key]=key==="pellet_colors"?[v,...rgb.slice(1)]:v;edit();};
  label.append(text,i);g("colors").append(label);
 }
 acoustic();source();history();drawMarkers();drawSections();window.reverbStudio?.refresh(p,data.jobs);
}
function refresh(){
 options(g("projects"),data.projects.map(x=>[x.id,x.name]),"Unsaved project");
 options(g("assets"),data.assets.map(x=>[x.id,x.name]),"Choose uploaded music");
}
function load(project,key){
 stopOthers();clearResult();p=structuredClone(project);id=key;sectionRange=null;sectionIndex=0;undoSections=[];redoSections=[];g("marker-results").replaceChildren();g("length").value="";
 g("video").hidden=g("result-audio").hidden=true;g("still").hidden=false;
 status("");paint();edit();
}
function source(){
 const a=asset(), player=g("source"), src=a?url+"/assets/"+a.id+"/media":"";
 if((player.getAttribute("src")||"")!==src){if(src)player.src=src;else{player.removeAttribute("src");player.load();}}
 g("info").textContent=a?a.name+" · "+a.duration.toFixed(2)+" s · "+a.rate+" Hz":"";
 waveform();
}
function waveform(){
 const canvas=g("wave"), width=canvas.clientWidth,a=asset(), h=canvas.height;
 const media=!g("video").hidden?g("video"):!g("result-audio").hidden&&g("result-audio").dataset.kind==="arrangement-audition"?g("result-audio"):g("source");
 const ms=Math.round(media.currentTime*1000);
 const pad=(n,w=2)=>String(n).padStart(w,"0");
 g("playback-time").textContent=pad(Math.floor(ms/60000))+":"+pad(Math.floor(ms/1000)%60)+"."+pad(ms%1000,3);
 if(!width)return;
 canvas.width=width;const ctx=canvas.getContext("2d");ctx.fillStyle="#16151a";ctx.fillRect(0,0,width,h);
 if(!a){g("duration").textContent="";return;}
 const px=t=>t/a.duration*width,x1=px(p.start),x2=px(p.end??a.duration);
 ctx.fillStyle="#39334b";ctx.fillRect(x1,0,x2-x1,h);
 ctx.strokeStyle="#d989b5";ctx.beginPath();
 a.waveform.forEach((v,i)=>{const x=i/a.waveform.length*width,y=Math.min(v,1)*h*.45;ctx.moveTo(x,h/2-y);ctx.lineTo(x,h/2+y);});
 ctx.stroke();
 for(const [x,color] of [[x1,"#ffbad9"],[x2,"#ffbad9"],[px(g("source").currentTime),"#fff"],[p.climax===null?-4:px(p.climax),"#e2bd66"]]){
  ctx.fillStyle=color;ctx.fillRect(x-1,0,3,h);
 }
 for(const marker of p.markers||[]){
  const x=px(marker.time);
  ctx.fillStyle=marker.kind==="outward"?"#80ebcd":marker.kind==="inward"?"#ff9c83":"#eac676";
  ctx.fillRect(x-1,0,3,14);
 }
 g("duration").textContent=((p.end??a.duration)-p.start).toFixed(3)+" s selected";
 const segment=g("segment-wave"),sw=segment.clientWidth,sh=segment.height;
 if(sw){
  segment.width=sw;
  const view=segment.getContext("2d");view.fillStyle="#16151a";view.fillRect(0,0,sw,sh);
  view.beginPath();view.strokeStyle="#b6afff";
  for(let x=0;x<sw;x++){
   const sample=Math.floor((p.start+sectionLength()*x/sw)/a.duration*a.waveform.length);
   const peak=(a.waveform[sample]||0)*sh*.45;
   view.moveTo(x,sh/2-peak);view.lineTo(x,sh/2+peak);
  }
  view.stroke();
  const relative=media===g("source")?media.currentTime-p.start:media.currentTime;
  if(relative>=0&&relative<=sectionLength()){
   view.fillStyle="#fff";view.fillRect(relative/sectionLength()*sw,0,1,sh);
  }
 }
}
function sectionLength(){return (p.end??asset()?.duration??p.start)-p.start;}
function currentSections(){
 return p.sections?.length?p.sections:[{end:sectionLength(),effect:"muffled",reverb:null}];
}
function resizeSections(){
 sectionRange=null;
 if(!p.sections?.length)return;
 const length=sectionLength();
 if(length<.02){p.sections=[];drawSections();return;}
 p.sections=p.sections.filter((part,index)=>index===0||p.sections[index-1].end<=length-.02);
 p.sections.at(-1).end=length;
 undoSections=[];redoSections=[];drawSections();
}
function sectionEdit(next){
 undoSections.push(structuredClone(p.sections||[]));redoSections=[];
 const state=parts=>JSON.stringify([parts[0]?.effect||"muffled",
  parts.filter(({effect},index)=>index+1<parts.length&&effect!==parts[index+1].effect)
   .map(({end,effect})=>[end,effect])]);
 if(state(next)!==state(currentSections())){
  p.marker_offset=null;
  if(p.sync_receipt)status("Crossings changed. Generate a directed preview or find a new match.");
 }
 p.sections=next;edit(false);drawSections();
}
function drawSections(){
 const box=g("sections");box.replaceChildren();
 const length=sectionLength();
 const ruler=g("ruler");ruler.replaceChildren();
 g("section-end").disabled=true;g("section-end").value="";
 if(!(length>=.02))return;
 const ticks=Math.max(1,Math.min(12,Math.ceil(length/5)));
 for(let i=0;i<=ticks;i++){
  const label=document.createElement("span");label.textContent=(i/ticks*length).toFixed(i===0?0:1);
  ruler.append(label);
 }
 showSectionRange();
 const parts=currentSections();
 sectionIndex=Math.min(sectionIndex,parts.length-1);
 let start=0;
 for(const [i,part] of parts.entries()){
  const block=document.createElement("div");
  block.className="ps-section "+part.effect;
  block.style.flexBasis=((part.end-start)/length*100)+"%";
  const select=button(part.effect==="muffled"?"Muffled":part.reverb?.preset||"Spacious",()=>{
   sectionIndex=i;drawSections();
  });
  select.setAttribute("aria-pressed",String(sectionIndex===i));
  select.title=start.toFixed(3)+"–"+part.end.toFixed(3)+" s";
  block.append(select);
  if(i<parts.length-1){
   const grip=button("",()=>{});grip.className="ps-section-grip";
   grip.setAttribute("aria-label","Resize acoustic boundary "+(i+1));
   const move=(x,commit)=>{
    const before=i?parts[i-1].end:0, after=parts[i+1].end;
    const end=Math.max(before+.02,Math.min(after-.02,x));
    if(commit){
     const next=structuredClone(parts);next[i].end=end;sectionEdit(next);
    }else{
     block.style.flexBasis=((end-before)/length*100)+"%";
     block.nextElementSibling.style.flexBasis=((after-end)/length*100)+"%";
    }
   };
   const pointerTime=e=>{const r=box.getBoundingClientRect();return (e.clientX-r.left)/r.width*length;};
   grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId);
   grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))move(pointerTime(e),false);};
   grip.onpointerup=e=>move(pointerTime(e),true);
   grip.onpointercancel=()=>drawSections();
   grip.onkeydown=e=>{
    if(!["ArrowLeft","ArrowRight"].includes(e.key))return;
    e.preventDefault();move(part.end+(e.key==="ArrowLeft"?-1:1)/p.fps,true);
   };
   block.append(grip);
  }
  box.append(block);start=part.end;
 }
 g("section-end").value=parts[sectionIndex].end;
 g("section-end").disabled=sectionIndex===parts.length-1;
 g("section-preset").value=parts[sectionIndex].reverb?.preset||(parts[sectionIndex].effect==="spacious"?"Current production":"");
 g("section-undo").disabled=!undoSections.length;g("section-redo").disabled=!redoSections.length;
}
function showSectionRange(){
 const marker=g("section-range"),length=sectionLength();
 marker.hidden=!sectionRange||length<=0;
 if(marker.hidden)return;
 marker.style.left=(sectionRange[0]/length*100)+"%";
 marker.style.width=((sectionRange[1]-sectionRange[0])/length*100)+"%";
}
g("timeline-zoom").value=localStorage.getItem("physics.timelineZoom")||"1";
function timelineZoom(){
 const zoom=Number(g("timeline-zoom").value);
 g("section-edit").style.width=zoom*100+"%";
 localStorage.setItem("physics.timelineZoom",zoom);
 if(p)waveform();
}
g("timeline-zoom").oninput=timelineZoom;
timelineZoom();
const ruler=g("ruler");
function rangeTime(event){
 const r=ruler.getBoundingClientRect(),length=sectionLength();
 return Math.max(0,Math.min(length,Math.round((event.clientX-r.left)/r.width*length*p.fps)/p.fps));
}
ruler.onpointerdown=event=>{
 if(!asset())return;
 const t=rangeTime(event);
 rangeDrag=t;sectionRange=null;
 const active=[g("video"),g("result-audio")].find(player=>!player.hidden&&!player.paused);
 if(active)active.currentTime=t;
 g("source").currentTime=p.start+t;
 ruler.setPointerCapture(event.pointerId);showSectionRange();
};
ruler.onpointermove=event=>{
 if(rangeDrag==null)return;
 sectionRange=[rangeDrag,rangeTime(event)].sort((a,b)=>a-b);showSectionRange();
};
ruler.onpointerup=ruler.onpointercancel=()=>{
 if(sectionRange && sectionRange[1]-sectionRange[0]<.02)sectionRange=null;
 rangeDrag=null;showSectionRange();
};
function paintRange(parts,from,to,fill){
 const edges=[0,...parts.map(part=>part.end)];
 from=edges.find(edge=>Math.abs(edge-from)<.02)??from;
 to=edges.find(edge=>Math.abs(edge-to)<.02)??to;
 if(to-from<.02)return parts;
 const next=[];
 let start=0;
 for(const part of parts){
  if(part.end<=from || start>=to)next.push(part);
  else{
   if(start<from)next.push({...part,end:from});
   next.push({...fill,end:Math.min(to,part.end)});
   if(part.end>to)next.push(part);
  }
  start=part.end;
 }
 return next.reduce((result,part)=>{
  if(result.length && result.at(-1).effect===part.effect &&
     JSON.stringify(result.at(-1).reverb)===JSON.stringify(part.reverb))result.at(-1).end=part.end;
  else result.push(part);
  return result;
 },[]);
}
function assignSection(effect,reverb){
 const next=structuredClone(currentSections());
 if(sectionLength()<.02)throw Error("Select a music segment first.");
 if(sectionRange){
  const [from,to]=sectionRange;sectionRange=null;
  sectionEdit(paintRange(next,from,to,{effect,reverb}));
 }else{
  Object.assign(next[sectionIndex],{effect,reverb});sectionEdit(next);
 }
}
g("section-end").onchange=handle(()=>{
 const next=structuredClone(currentSections()), end=g("section-end").valueAsNumber;
 const previous=next[sectionIndex-1]?.end??0, following=next[sectionIndex+1]?.end;
 if(!Number.isFinite(end)||following===undefined||end-previous<.019999||following-end<.019999){
  drawSections();throw Error("Leave at least 20 ms on both sides of the boundary.");
 }
 next[sectionIndex].end=end;sectionRange=null;sectionEdit(next);
});
g("section-split").onclick=handle(()=>{
 const t=g("source").currentTime-p.start;
 const next=structuredClone(currentSections());
 const i=next.findIndex(part=>part.end>t);
 if(i<0||t-(next[i-1]?.end||0)<.02||next[i].end-t<.02)throw Error("Seek inside an acoustic section to split it.");
 next.splice(i,0,{...next[i],end:t});sectionIndex=i+1;sectionEdit(next);
});
g("section-move").onclick=handle(()=>{
 const next=structuredClone(currentSections());
 const start=next[sectionIndex-1]?.end||0, part=next[sectionIndex];
 const from=g("source").currentTime-p.start, to=from+part.end-start;
 if(from<0 || to>sectionLength()+.000001)throw Error("This section does not fit at the playhead.");
 sectionRange=null;
 sectionEdit(paintRange(paintRange(next,start,part.end,{effect:"muffled",reverb:null}),from,to,part));
});
g("section-delete").onclick=handle(()=>assignSection("muffled",null));
g("section-copy").onclick=()=>{copiedSection=structuredClone(currentSections()[sectionIndex]);};
g("section-paste").onclick=handle(()=>{if(copiedSection)assignSection(copiedSection.effect,copiedSection.reverb);});
for(const [control,from,to] of [["undo",()=>undoSections,()=>redoSections],["redo",()=>redoSections,()=>undoSections]]){
 g("section-"+control).onclick=()=>{
  if(!from().length)return;
  to().push(p.sections);p.sections=from().pop();p.marker_offset=null;edit(false);drawSections();
 };
}
g("section-preset").onchange=handle(()=>{
 const choice=g("section-preset").value;
 assignSection(choice?"spacious":"muffled",choice?structuredClone(reverbBank[choice].settings):null);
});
fetch(url+"/reverb").then(response=>response.json()).then(library=>{
 reverbBank=library.presets;
 options(g("section-preset"),Object.entries(reverbBank).filter(([,value])=>value.supported).map(([k])=>[k,k]),"Muffled");
 if(p)drawSections();
}).catch(()=>status("Could not load section reverb presets."));

function setSegment(start,end){
 p.start=start;p.end=end;p.marker_offset=null;resizeSections();g("start").value=start.toFixed(3);g("end").value=end.toFixed(3);edit(false);waveform();
}
function time(e){const r=g("wave").getBoundingClientRect();return Math.min(asset().duration,Math.max(0,(e.clientX-r.left)/r.width*asset().duration));}
g("wave").onpointerdown=e=>{
 if(!asset())return;
 const t=time(e), margin=asset().duration*12/g("wave").clientWidth;
 const marker=(p.markers||[]).findIndex(m=>Math.abs(t-m.time)<margin);
 if(marker>=0&&e.clientY-g("wave").getBoundingClientRect().top<25)drag={marker};
 else if(Math.abs(t-p.start)<margin)drag="start";
 else if(Math.abs(t-(p.end??asset().duration))<margin)drag="end";
 else{g("source").currentTime=t;waveform();return;}
 g("wave").setPointerCapture(e.pointerId);
};
g("wave").onpointermove=e=>{
 if(!drag||!asset())return;
 const t=time(e),fixed=Number(g("length").value),duration=asset().duration;
 if(typeof drag==="object"){
  p.markers[drag.marker].time=Math.round(t*1000)/1000;
  p.marker_offset=null;waveform();return;
 }
 if(drag==="start"){
  const start=Math.min(t,fixed?duration-fixed:Math.max(0,(p.end??duration)-.01));setSegment(start,fixed?start+fixed:p.end??duration);
 }else{
  const end=Math.min(duration,Math.max(t,fixed||p.start+.01));setSegment(fixed?end-fixed:p.start,end);
 }
};
g("wave").onpointerup=g("wave").onpointercancel=()=>{
 if(drag&&typeof drag==="object"){drawMarkers();edit(false);}
 drag=null;
};
g("source").ontimeupdate=()=>{if(p?.end!=null&&g("source").currentTime>=p.end)g("source").pause();if(p)waveform();};
g("source").onplay=()=>{if(g("source").currentTime<p.start||g("source").currentTime>=(p.end??Infinity))g("source").currentTime=p.start;};
g("video").ontimeupdate=()=>{if(p)waveform();};
g("video").onloadstart=()=>{g("video").playbackRate=1;};
g("result-audio").ontimeupdate=()=>{if(p)waveform();};
g("result-audio").onloadstart=()=>{g("result-audio").playbackRate=1;};
g("volume").oninput=()=>g("source").volume=Number(g("volume").value);
g("length").onchange=handle(()=>{
 const n=Number(g("length").value),a=asset();if(!n||!a)return;
 if(n>a.duration){g("length").value="";throw Error("The track is shorter than that selection.");}
 const start=Math.min(p.start,a.duration-n);setSegment(start,start+n);
});
function choose(key){p.sections=[];undoSections=[];redoSections=[];p.markers=[];p.marker_offset=null;p.asset=key||null;p.start=0;p.end=asset()?.duration??null;p.climax=null;g("length").value="";paint();edit(false);}
async function upload(file){
 if(!file)return;
 status("Reading local music…");
 const r=await fetch(url+"/upload",{method:"POST",headers:{"X-File-Name":encodeURIComponent(file.name)},body:file});
 const a=await r.json();if(!r.ok)throw Error(a.error);
 data.assets.push(a);refresh();choose(a.id);status("Music ready.");
}
g("upload").onchange=handle(()=>upload(g("upload").files[0]));
g("drop").ondragover=e=>e.preventDefault();
g("drop").ondrop=handle(e=>{e.preventDefault();return upload(e.dataTransfer.files[0]);});
g("assets").onchange=()=>choose(g("assets").value);
for(const key of bound)g(key).onchange=()=>{
 const input=g(key);if(!input.reportValidity())return;
 const numeric=["tail","height","fps","start","end","climax","effects"].includes(key);
 p[key]=numeric?(input.value===""&&["end","climax"].includes(key)?null:Number(input.value)):input.value;
 if(["start","end","fps","tail"].includes(key))p.marker_offset=null;
 if(["start","end"].includes(key))resizeSections();
 if(key==="profile"){p.audio={};acoustic();}
 if(key==="start"&&asset()&&Number(g("length").value)){
  const n=Number(g("length").value),start=Math.min(p.start,asset().duration-n);setSegment(start,start+n);
 }
 if(key==="end")g("length").value="";
 if(key==="sync"&&p.sync==="search"&&p.climax!==null)g("target").value=(p.climax-p.start).toFixed(3);
 edit(false);waveform();
};
g("climax-now").onclick=()=>{p.climax=g("source").currentTime;g("climax").value=p.climax.toFixed(3);waveform();edit(false);};
g("audio-reset").onclick=()=>{p.audio={};acoustic();edit(false);};
g("lock").onchange=()=>p.seed_locked=g("lock").checked;
function camera(value){p.camera=value;paint();edit();}
g("camera").onchange=()=>{const v=data.cameras[g("camera").value];if(v)camera(v);};
for(const key of ["scale","range"])g(key).oninput=()=>{
 const i=g(key);if(!i.value||!i.checkValidity())return;
 p.camera=Number(i.value);g(key==="scale"?"range":"scale").value=p.camera;g("camera").value="custom";edit();
};
g("camera-reset").onclick=()=>camera(data.cameras["reference-matched"]);
g("compare").onclick=handle(async()=>{
 const box=g("comparison");box.hidden=false;box.replaceChildren();
 for(const [key,scale] of Object.entries(data.cameras)){
  const f=document.createElement("figure"),i=document.createElement("img"),cap=document.createElement("figcaption");
  const res=await api("/still",{project:{...p,camera:scale}});
  const src=URL.createObjectURL(await res.blob());i.onload=()=>URL.revokeObjectURL(src);i.alt=cap.textContent=cameraNames[key];i.src=src;f.append(i,cap);box.append(f);
 }
});
g("projects").onchange=()=>{const x=data.projects.find(v=>v.id===g("projects").value);load(x||data.defaults,x?.id);};
g("new").onclick=()=>load(data.defaults,null);
g("reset").onclick=()=>load(data.defaults,id);
async function save(copy=false){
 const x=await json("/save",{project:copy?{...p,name:p.name+" copy"}:p,id:copy?null:id});
 data.projects=data.projects.filter(v=>v.id!==x.id).concat(x);p=x;id=x.id;refresh();paint();status("Project saved.");
}
g("save").onclick=handle(()=>save());g("duplicate").onclick=handle(()=>save(true));
g("delete").onclick=handle(async()=>{if(id&&confirm("Delete this project? Exports are kept.")){await json("/delete",{id});data.projects=data.projects.filter(x=>x.id!==id);refresh();load(data.defaults,null);}});
function play(item){
 clearResult();stopOthers();videoRevision=revision;
 const video=item.output.endsWith(".mp4");
 g("video").hidden=!video;g("still").hidden=video;g("result-audio").hidden=video;
 g(video?"video":"result-audio").dataset.kind=item.kind;
 g(video?"video":"result-audio").src=url+"/jobs/"+item.id+"/media";
}
function candidates(item){
 const list=g("candidates");list.replaceChildren();
 for(const c of item.candidates){
  const row=document.createElement("p");
  row.textContent=c.cleared?"Seed "+c.seed+" · "+c.escape.toFixed(3)+" s · Δ "+c.difference.toFixed(3)+" s · "+c.duration.toFixed(3)+" s total":"Seed "+c.seed+" · "+c.error;
  if(c.cleared)row.append(button("Use seed",()=>{p.physics.seed=c.seed;if(p.sync==="search")p.sync="natural";paint();edit();}));
  list.append(row);
 }
}
function history(){
 const list=g("history");list.replaceChildren();
 for(const item of data.jobs.slice(0,60)){
  if((g("filter").value&&item.status!==g("filter").value)||(g("current").checked&&item.project_id!==id))continue;
  const row=document.createElement("div"), label=document.createElement("span");row.className="ps-record";
  label.textContent=item.kind+" · "+item.status
   +(item.simulation?.exact===false?" · timing mismatch":"")
   +(Number.isFinite(item.simulation?.final_escape)?" · escape "+item.simulation.final_escape.toFixed(3)+" s":"")
   +(item.duration?" · "+item.duration.toFixed(2)+" s":"")
   +(item.trapped_frames_cropped?" · ball cropped on "+item.trapped_frames_cropped+" frames":"")
   +(item.error?" · "+item.error:"");row.append(label);
  if(item.output){
   const link=document.createElement("a");link.href=url+"/jobs/"+item.id+"/media";link.download=item.output;link.textContent="Download";
   row.append(button("Play",()=>play(item)),link,button("Reveal in Finder",()=>json("/reveal",{id:item.id})));
   if(item.verification){
    const metadata=document.createElement("a");metadata.href=url+"/jobs/"+item.id+"/metadata";
    metadata.download="render-settings.json";metadata.textContent="Settings";row.append(metadata);
   }
  }
  const request=async()=>(await json("/jobs/"+item.id)).request;
  row.append(button("Reuse settings",async()=>load((await request()).project,null)));
  if(item.reverb_preview)row.append(button("Open A/B",()=>{
   if(window.reverbStudio)window.reverbStudio.result(item.id);
  }));
  if(item.kind!=="search")row.append(button("Render again",async()=>{
   const job=await json("/repeat",{id:item.id});active=job.id;activeRevision=revision;g("cancel").disabled=false;status(job.stage);
  }));
  if(item.candidates)row.append(button("Compare seeds",()=>candidates(item)));
  if(item.marker_candidates)row.append(button("Compare marker matches",async()=>{
   const job=await json("/jobs/"+item.id);
   document.querySelector('[data-ps-tab="sync"]').click();showMatches(item.marker_candidates,job.request.project,item.id,item.search_diagnostics);g("marker-results").scrollIntoView({block:"nearest"});
  }));
  list.append(row);
 }
}
g("final-clearance").onchange=()=>{p.final_clearance=g("final-clearance").checked;g("directed-time").disabled=!p.final_clearance;edit(false);};
g("directed-time").onchange=()=>{p.directed_time=g("directed-time").value===""?null:g("directed-time").valueAsNumber;edit(false);};
async function submit(kind,project={...p,id}){
 let acceptApproximate=false;
 if(kind==="render" && project.sections?.length && project.sync_receipt){
  const source=await json("/jobs/"+project.sync_receipt.job);
  const candidate=source.marker_candidates[project.sync_receipt.candidate];
  if(candidate.exact!==true){
   acceptApproximate=confirm("Export this approximate match? The music will respond to the actual ball crossings, including the mismatches shown in Synchronization.");
   if(!acceptApproximate)return;
  }
 }
 const item=await json("/submit",{kind,project,final_clearance:g("final-clearance").checked,accept_approximate:acceptApproximate,target:Number(g("target").value),attempts:Number(g("attempts").value)});
 active=item.id;activeRevision=revision;g("cancel").disabled=false;status(item.stage);
}
root.querySelectorAll("[data-ps-job]").forEach(b=>b.onclick=handle(()=>submit(b.dataset.psJob)));
g("variation").onclick=handle(()=>{
 if(p.seed_locked)throw Error("Unlock the seed to generate a variation.");
 p.physics.seed=crypto.getRandomValues(new Uint32Array(1))[0];paint();edit();return submit("search");
});
g("cancel").onclick=handle(()=>json("/cancel",{id:active}));
g("filter").onchange=g("current").onchange=history;
g("clear").onclick=handle(async()=>{await json("/clear-temporary",{});status("Failed-job temporary files cleared.");});
async function poll(){
 if(!data||root.hidden)return;
 const fresh=await json();data.jobs=fresh.jobs;
 if(!active)active=data.jobs.find(x=>["queued","running"].includes(x.status))?.id;
 const item=data.jobs.find(x=>x.id===active);
 if(item){
  status(item.stage+(item.frames_total?" · "+item.frames_done+"/"+item.frames_total:"")+(item.error?" · "+item.error:""));
  if(["completed","failed","canceled","interrupted"].includes(item.status)){
   active=null;
   if(activeRevision===revision){
    if(item.output)play(item);
    if(item.kind.startsWith("directed") && item.simulation){
     const m=item.simulation;
     status((m.exact===true?"Verified":"Motion review only · timing mismatch")+" · "+(m.within_frame??0)+"/"+m.requested.length+" matched · "+(100*m.agreement).toFixed(3)+"% agreement · "+m.removals+" rings cleared");
    }
    if(item.reverb_preview)window.reverbStudio?.result(item.id);
    if(item.candidates)candidates(item);
    if(item.marker_candidates){document.querySelector('[data-ps-tab="sync"]').click();showMatches(item.marker_candidates,{...p,id},item.id,item.search_diagnostics);}
   }else if(item.output||item.reverb_preview||item.marker_candidates)status("An earlier settings snapshot finished. Open it from render history.");
   activeRevision=undefined;
  }
 }
 g("cancel").disabled=!active;history();
}
async function init(){
 if(data||loading)return;
 loading=true;
 try{
  data=await json();refresh();options(g("engine"),data.engines.map(x=>[x.id,x.title]));
  options(g("camera"),Object.keys(data.cameras).map(k=>[k,cameraNames[k]]).concat([["custom","Custom"]]));
  options(g("profile"),Object.keys(data.profiles).map(k=>[k,k]));load(data.defaults,null);await poll();loadGallery(true);
 }finally{loading=false;}
}
window.physicsReverbHost={
 get project(){return p;}, get jobs(){return data?.jobs||[];},
 set(config){p.reverb=config;edit(false);},
 stop:stopOthers, notice:status, json,
 async preview(settings){
  stopOthers();
  const item=await json("/submit",{kind:"reverb-preview",project:{...p,id},...settings});
  active=item.id;activeRevision=revision;g("cancel").disabled=false;status(item.stage);
 }
};
const directions=[["outward","Outward · opens"],["inward","Inward · closes"],
 ["final","Final escape"],["beat","Beat"],["climax","Climax"]];
function drawMarkers(){
 const box=g("marker-list");box.replaceChildren();
 for(const [i,m] of (p.markers||[]).entries()){
  const row=document.createElement("div");row.className="ps-tools ps-record";
  const kind=document.createElement("select");options(kind,directions);kind.value=m.kind;
  const invalidate=()=>{p.marker_offset=null;g("marker-results").replaceChildren();edit(false);waveform();};
  kind.onchange=()=>{m.kind=kind.value;invalidate();};row.append(kind);
  for(const [key,label,min,max] of [["time","Song time (s)",0,7200],["priority","Priority",.1,5],["tolerance","Tolerance (s)",.001,1]]){
   const group=document.createElement("label"),input=document.createElement("input");input.type="number";
   input.step="any";input.min=min;input.max=max;input.value=m[key];
   input.onchange=()=>{if(input.reportValidity()){m[key]=Number(input.value);invalidate();}};
   group.append(label,input);row.append(group);
  }
  row.append(button("Delete marker",()=>{p.markers.splice(i,1);invalidate();drawMarkers();}));
  box.append(row);
 }
}
g("marker-add").onclick=handle(()=>{
 if(!asset())throw Error("Select music first.");
 p.markers??=[];
 if(p.markers.length>=16)throw Error("Use up to 16 markers.");
 p.markers.push({kind:"outward",time:Number(g("source").currentTime.toFixed(3)),priority:1,tolerance:.04});
 p.marker_offset=null;drawMarkers();waveform();edit(false);
});
g("offset-search").onchange=()=>{p.allow_offset_search=g("offset-search").checked;p.marker_offset=null;edit(false);};
const searchTargets=handle(async budget=>{
 if(p.sections?.length && g("offset-search").checked)
  throw Error("Acoustic arrangement search uses the locked song segment. Turn off nearby music starts.");

 p.allow_offset_search=g("offset-search").checked;
 const item=await json("/submit",{kind:"marker-search",project:{...p,id,allow_offset_search:g("offset-search").checked},budget});
 active=item.id;activeRevision=revision;g("cancel").disabled=false;status(item.stage);
});
g("marker-search").onclick=()=>searchTargets(Number(g("marker-budget").value));
g("search-quick").onclick=()=>searchTargets(16);
g("search-deep").onclick=()=>searchTargets(64);
g("search-stop").onclick=()=>g("cancel").click();
function showMatches(matches,project={...p,id},job,diagnostics){
 const originatingInputs=syncInputs(project);
 const box=g("marker-results");box.replaceChildren();
 if(diagnostics?.attempts){
  const summary=document.createElement("p");
  summary.textContent=diagnostics.valid+" valid of "+diagnostics.attempts+" tested · "+diagnostics.new_attempts+" new · "+diagnostics.seconds.toFixed(1)+" s";
  box.append(summary);
 }
 if(!matches.length){box.append("No valid candidate fits this segment.");return;}
 for(const [index,m] of matches.entries()){
  const row=document.createElement("section");row.className="ps-record";
  const title=document.createElement("span");
  title.textContent="Seed "+m.seed+" · "+m.within_frame+"/"+m.markers.length+" within one frame · offset "+m.offset.toFixed(3)+" s";
  if(m.duration_error!=null) title.textContent+=" · segment duration difference "+m.duration_error.toFixed(3)+" s";
  if(m.state_agreement!=null) title.textContent+=" · "+Math.round(m.state_agreement*100)+"% state agreement · "+m.unexpected.length+" unexpected crossings";
  if(m.ending_hold!=null)title.textContent+=" · "+m.ending_hold.toFixed(2)+" s ending · "+
    (m.exact?"Meets sync target":m.export_ready?"Approximate match":"Duration incompatible");
  row.append(title,button(m.exact===false?"Use approximate trajectory":"Use trajectory",()=>{
   if(p.sections?.length && (m.export_ready===false || Math.abs(m.duration_error??Infinity)>1/p.fps+1e-7))
    throw Error("This animation does not span the locked segment. Adjust the ending duration or try another result.");
   if(originatingInputs!==syncInputs({...p,id})){
    throw Error("This match belongs to earlier settings. Find matching animation again.");
   }
   p.physics=copyObject(m.physics);p.marker_offset=m.offset;p.sync_receipt={job,candidate:index};p.sync="markers";paint();edit(false);
   status("Trajectory selected. Generate a full preview or render MP4.");
  }));
  const list=document.createElement("ul");
  for(const item of m.markers){
   const entry=document.createElement("li");
   entry.textContent=item.kind+" · target "+item.time.toFixed(3)+" s · "+
    (item.actual===null?(item.nearest?"unmatched · nearest "+item.nearest.error_ms.toFixed(1)+" ms":"no matching crossing"):"actual "+item.actual.toFixed(3)+" s · "+item.error_ms.toFixed(1)+" ms");
   list.append(entry);
  }
  if(m.lanes){
   const lanes=document.createElement("div");lanes.className="ps-sync-lanes";
   const length=m.lanes.at(-1).end;
   for(const [label,key] of [["Requested","requested"],["Actual","actual"]]){
    const name=document.createElement("span");name.textContent=label;
    const lane=document.createElement("div");lane.className="ps-sync-lane";
    for(const span of m.lanes){
     const cell=document.createElement("span");cell.style.flexBasis=((span.end-span.start)/length*100)+"%";
     cell.dataset.state=span[key]===null?"missing":span[key]?"spacious":"muffled";
     cell.dataset.mismatch=key==="actual" && span.actual!==span.requested;
     cell.title=span.start.toFixed(3)+"–"+span.end.toFixed(3)+" s · "+cell.dataset.state;
     lane.append(cell);
    }
    lanes.append(name,lane);
   }
   row.append(lanes);
  }
  if(m.events){
   const crossings=document.createElement("details");
   const label=document.createElement("summary");
   label.textContent="Actual crossings · longest spacious interval "+m.longest_spacious.toFixed(2)+" s";
   const track=document.createElement("div");track.className="ps-crossing-track";
   for(const event of m.events){
    const tick=document.createElement("span");tick.dataset.kind=event.kind;
    tick.style.left=(event.time/m.duration*100)+"%";
    tick.title=event.kind+" · "+event.time.toFixed(3)+" s";
    track.append(tick);
   }
   crossings.append(label,track);row.append(crossings);
  }
  row.append(list);box.append(row);
 }
}
function copyObject(value){return structuredClone(value);}
let gallery=[];
const loadGallery=handle(async(force)=>{
 if(force!==true&&!g("gallery").open){g("gallery-video").pause();return;}
 const result=await json("/reverb-gallery");gallery=result.samples;
 const select=g("gallery-select");select.replaceChildren();
 for(const category of [...new Set(gallery.map(x=>x.category))]){
  const group=document.createElement("optgroup");group.label=category;
  for(const x of gallery.filter(x=>x.category===category))group.append(new Option(x.name,x.id));
  select.append(group);
 }
 g("gallery-play").disabled=!gallery.length;
 g("gallery-note").textContent=gallery.length+" samples available. Shimmer is unavailable.";
});
g("gallery").addEventListener("toggle",loadGallery);
g("gallery-refresh").onclick=loadGallery;
g("gallery-play").onclick=handle(()=>{
 const item=gallery.find(x=>x.id===g("gallery-select").value);
 if(!item)return;
 stopOthers();window.reverbStudio?.pause();
 const media=url+"/reverb-gallery/"+encodeURIComponent(item.id);
 const player=g("gallery-video");player.src=media;player.hidden=false;player.preload="metadata";player.load();
 const download=g("gallery-download");download.href=media;download.download=item.id+".mp4";download.hidden=false;
 g("gallery-note").textContent=item.name+" · "+item.category+" · "+item.duration.toFixed(2)+" s";
});
window.addEventListener("hashchange",()=>{if(location.hash==="#physics")document.querySelector('[data-view="physics"]').click();});
const nav=document.querySelector('[data-view="physics"]');
nav.addEventListener("click",handle(init));
if(location.hash==="#physics")nav.click();
window.addEventListener("resize",()=>{if(data&&!root.hidden)waveform();});
setInterval(handle(poll),1800);
})();

(() => {
  const studio = document.querySelector("#physics");
  const theme = studio.querySelector("#ps-theme");
  const system = matchMedia("(prefers-color-scheme: dark)");
  function appearance() {
    studio.dataset.theme = theme.value === "system" ? (system.matches ? "dark" : "light") : theme.value;
  }
  theme.value = localStorage.getItem("physics.appearance") || "dark";
  theme.addEventListener("change", () => {
    localStorage.setItem("physics.appearance", theme.value);
    appearance();
  });
  system.addEventListener("change", appearance);
  appearance();

  const tabs = [...studio.querySelectorAll("[data-ps-tab]")];
  const panels = [...studio.querySelectorAll("[data-ps-panel]")];
  for (const button of tabs) {
    button.addEventListener("click", () => {
      if (button.dataset.psTab !== "library") studio.querySelector("#ps-gallery-video").pause();
      if (button.dataset.psTab !== "effects") window.reverbStudio?.pause();
      for (const item of tabs) item.setAttribute("aria-pressed", String(item === button));
      for (const panel of panels) {
        panel.hidden = panel.dataset.psPanel !== button.dataset.psTab;
        if (!panel.hidden && panel instanceof HTMLDetailsElement) panel.open = true;
      }
      window.dispatchEvent(new Event("resize"));
    });
  }
  const divider = studio.querySelector("#ps-timeline-divider");
  const resize = value => {
    const height = Math.round(Math.max(180, Math.min(value, 480, studio.clientHeight*.65)));
    studio.style.setProperty("--timeline-height", height+"px");
    divider.setAttribute("aria-valuenow", height);
    return height;
  };
  if (localStorage.getItem("physics.timelineHeight")) resize(Number(localStorage.getItem("physics.timelineHeight")));
  const setHeight = value => localStorage.setItem("physics.timelineHeight", resize(value));
  divider.addEventListener("pointerdown", event => divider.setPointerCapture(event.pointerId));
  divider.addEventListener("pointermove", event => {
    if (divider.hasPointerCapture(event.pointerId)) resize(studio.getBoundingClientRect().bottom-event.clientY);
  });
  divider.addEventListener("pointerup", () => setHeight(Number(divider.getAttribute("aria-valuenow"))));
  divider.addEventListener("keydown", event => {
    if (!["ArrowUp","ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    const height = studio.querySelector(".ps-bottom").getBoundingClientRect().height;
    setHeight(height+(event.key==="ArrowUp"?20:-20));
  });
  document.addEventListener("keydown", event => {
    if (studio.hidden || studio.querySelector("dialog[open]") || event.defaultPrevented ||
        event.target.closest("input, textarea, select, button, summary, a, video, audio, [contenteditable], [role=separator]")) return;
    const key=event.key.toLowerCase(), command=event.metaKey||event.ctrlKey;
    const sectionAction=command?({z:event.shiftKey?"redo":"undo",c:"copy",v:"paste"})[key]:
      ({s:"split",m:"delete",delete:"delete",backspace:"delete"})[key];
    if(sectionAction && studio.querySelector('[data-ps-tab="timeline"]').getAttribute("aria-pressed")==="true"){
      event.preventDefault();
      studio.querySelector("#ps-section-"+sectionAction).click();
      return;
    }
    if ((event.metaKey||event.ctrlKey) && event.key.toLowerCase()==="s") {
      event.preventDefault();
      studio.querySelector("#ps-save").click();
      return;
    }
    const media = [...studio.querySelectorAll(".ps-stage video, .ps-stage audio")]
      .find(player=>!player.hidden && player.getAttribute("src")) || studio.querySelector("#ps-source");
    if (!media.getAttribute("src")) return;
    if (event.code==="Space") {
      event.preventDefault();
      if (media.paused) media.play().catch(()=>{});
      else media.pause();
    }
    if (media.tagName==="VIDEO" && Number.isFinite(media.duration) && ["ArrowLeft","ArrowRight"].includes(event.key)) {
      event.preventDefault();
      media.pause();
      media.currentTime=Math.max(0,Math.min(media.duration,media.currentTime+
        (event.key==="ArrowRight"?1:-1)/Number(studio.querySelector("#ps-fps").value)));
    }
  });
  studio.querySelector("#ps-export-open").addEventListener("click", () => studio.querySelector("#ps-export").showModal());
})();
