(() => {
const el=id=>document.getElementById("rv-"+id);
const panel=el("panel"), host=window.physicsReverbHost;
const labels={mix:"Dry/Wet mix",intensity:"Intensity",decay:"Decay (s)",size:"Room size",predelay:"Pre-delay (s)",early:"Early reflections",diffusion:"Diffusion",hf_damp:"High decay ratio",lf_damp:"Low decay ratio",low_cut:"Low-cut (Hz)",high_cut:"High-cut (Hz)",width:"Stereo width",gain:"Output gain (dB)",attack:"Opening (s)",release:"Closing (s)",persistence:"Tail persistence (s)"};
let library, project, other=null, config=null, metadata, buffers, context, sources={}, gains={}, slot="A", origin=0, position=0, playing=false, token=0, loaded=false, nameId;
const warn=e=>host.notice(e.message);
const handle=fn=>async e=>{try{await fn(e);}catch(err){warn(err);}};
const copy=x=>structuredClone(x);
function options(select,entries){select.replaceChildren(...entries.map(([value,label])=>new Option(label,value)));}
async function libraryRefresh(){
 library=await host.json("/reverb");
 const groups=new Map();
 for(const [name,preset] of Object.entries(library.presets)){
  if(!groups.has(preset.category)){
   const group=document.createElement("optgroup");group.label=preset.category;groups.set(preset.category,group);
  }
  const option=new Option(name+(preset.supported?"":" (unsupported)"),name);
  if(!preset.supported){option.disabled=true;option.title=preset.reason;}
  groups.get(preset.category).append(option);
 }
 el("preset").replaceChildren(...groups.values());
 options(el("custom"),[["","Saved presets"],...library.custom.map(p=>[p.id,p.name])]);
 options(el("ir"),[["","Synthetic impulse"],...library.impulses.map(x=>[x.id,x.name])]);
 paint();
}
function buildFields(){
 el("basic").replaceChildren();el("advanced").replaceChildren();
 for(const [key,range] of Object.entries(library.limits)){
  const label=document.createElement("label"), input=document.createElement("input");
  input.type="number";input.min=range[0];input.max=range[1];input.step=range[2];
  if(config)input.value=Number(config[key].toFixed(4));
  input.disabled=!config||(config.model==="dry"&&!["gain","attack","release","persistence"].includes(key));
  input.onchange=()=>{if(input.value&&input.reportValidity()){config[key]=Number(input.value);commit(false);}};
  label.append(labels[key],input);
  el(["mix","decay","intensity","width"].includes(key)?"basic":"advanced").append(label);
 }
}
function paint(){
 if(!library)return;
 el("preset").value=config?.preset||"Current production";
 el("curve").value=config?.curve||"cosine";el("curve").disabled=!config;
 el("ir").value=config?.ir||"";el("ir").disabled=!config;
 el("note").textContent=config?
  "The selected preset is saved with the project. Shimmer is unavailable because octave-shifted feedback is not implemented.":
  "Current production hall. Choose a preset to edit the revealed path.";
 el("b-label").textContent="B: "+(other?.preset||"Current production");
 buildFields();
}
function commit(repaint=true){
 host.set(copy(config));
 if(repaint)paint();
}
function updateClips(){
 const select=el("clip"), previous=select.value;
 const jobs=host.jobs.filter(i=>i.status==="completed"&&i.output?.endsWith(".mp4")&&i.verification);
 options(select,[["reference","Approved V14 crossing excerpt"],...jobs.slice(0,30).map(i=>[i.id,i.output+" · "+i.duration.toFixed(2)+"s"])]);
 if([...select.options].some(o=>o.value===previous))select.value=previous;
}
window.reverbStudio={
 refresh(p){if(project!==p){project=p;config=copy(p.reverb??null);other=null;nameId=null;invalidate();}if(loaded){paint();updateClips();}},
 pause, invalidate,
 result:handle(async id=>{
  panel.open=true;
  const revision=++token;
  pause();
  const result=await host.json("/jobs/"+id+"/reverb");
  if(!context)context=new AudioContext();
  const loadedBuffers={};
  await Promise.all(["A","B","Dry"].map(async key=>{
   const response=await fetch("/api/physics/jobs/"+id+"/reverb-"+key);
   if(!response.ok)throw Error("Audition audio is unavailable.");
   loadedBuffers[key]=await context.decodeAudioData(await response.arrayBuffer());
  }));
  if(revision!==token)return;
  metadata=result;buffers=loadedBuffers;slot="A";position=0;
  el("seek").max=result.duration;el("seek").value=0;
  const video=el("video");video.hidden=!result.video;
  if(result.video){video.src=result.video;video.currentTime=result.video_start;}else{video.removeAttribute("src");video.load();}
  for(const key of ["play","A","B","Dry"])el(key).disabled=false;
  draw();mark();
 })
};
panel.addEventListener("toggle",handle(async()=>{
 if(panel.open&&!loaded){await libraryRefresh();loaded=true;updateClips();}
}));
el("preset").onchange=()=>{config=copy(library.presets[el("preset").value].settings);nameId=null;el("custom").value="";commit();};
el("curve").onchange=()=>{config.curve=el("curve").value;commit(false);};
el("ir").onchange=()=>{config.ir=el("ir").value||null;commit(false);};
el("reset").onclick=()=>{config=copy(library.presets[el("preset").value].settings);commit();};
el("default").onclick=()=>{config=null;other=null;nameId=null;el("custom").value="";commit();};
el("snapshot").onclick=()=>{other=copy(config);invalidate();paint();el("b-label").textContent="B snapshot: "+(other?.preset||"Current production");};
el("custom").onchange=()=>{
 const saved=library.custom.find(p=>p.id===el("custom").value);
 if(!saved)return;
 nameId=saved.id;el("name").value=saved.name;config=copy(saved.settings);commit();
};
async function savePreset(id=null,settings=config,name=el("name").value){
 const saved=await host.json("/reverb-save",{id,name,settings});await libraryRefresh();
 el("custom").value=saved.id;nameId=saved.id;el("name").value=saved.name;
}
el("save").onclick=handle(()=>savePreset());
el("update").onclick=handle(()=>{if(!nameId)throw Error("Select a saved preset first.");return savePreset(nameId);});
el("rename").onclick=handle(()=>{
 const saved=library.custom.find(x=>x.id===nameId);
 if(!saved)throw Error("Select a saved preset first.");
 return savePreset(saved.id,saved.settings);
});
el("duplicate").onclick=handle(()=>{
 const saved=library.custom.find(x=>x.id===nameId);
 if(!saved)throw Error("Select a saved preset first.");
 return savePreset(null,saved.settings,saved.name+" copy");
});
el("delete").onclick=handle(async()=>{
 if(nameId&&confirm("Delete this saved reverb preset? Existing projects keep their settings.")){
  await host.json("/reverb-delete",{id:nameId});nameId=null;await libraryRefresh();
 }
});
el("export").onclick=handle(()=>{
 if(!config)throw Error("Choose a reverb preset first.");
 const a=document.createElement("a"), url=URL.createObjectURL(new Blob([JSON.stringify({name:el("name").value||config.preset,settings:config},null,2)],{type:"application/json"}));
 a.href=url;a.download="reverb-preset.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
el("import").onchange=handle(async()=>{
 const file=el("import").files[0];if(!file||file.size>32768)throw Error("Choose a small exported preset JSON.");
 const imported=JSON.parse(await file.text());await savePreset(null,imported.settings,imported.name);
 config=copy(library.custom.find(x=>x.id===nameId).settings);commit();
});
el("ir-upload").onchange=handle(async()=>{
 const file=el("ir-upload").files[0];if(!file)return;
 const response=await fetch("/api/physics/impulse",{method:"POST",headers:{"X-File-Name":encodeURIComponent(file.name)},body:file});
 const result=await response.json();if(!response.ok)throw Error(result.error);
 if(!config||config.model==="dry")config=copy(library.presets["Custom Reverb"].settings);
 config.ir=result.id;await libraryRefresh();commit();
});
el("mode").onchange=()=>{
 el("clip").disabled=el("mode").value!=="sync";invalidate();
};
el("clip").onchange=()=>{invalidate();};
el("start").onchange=el("end").onchange=invalidate;
el("render").onclick=handle(async()=>{
 invalidate();
 await host.preview({mode:el("mode").value,clip:el("clip").value,alternate:other,
                     preview_start:Number(el("start").value),preview_end:Number(el("end").value)});
 el("state").textContent="Preparing an audition from the existing audio and simulation.";
});
function invalidate(){
 ++token;pause();metadata=null;buffers=null;position=0;
 const video=el("video");video.pause();video.removeAttribute("src");video.load();video.hidden=true;
 for(const key of ["play","A","B","Dry"])el(key).disabled=true;
 el("seek").value=0;el("state").textContent="Prepare an audition to hear these settings.";
}
function now(){return playing?Math.min(metadata.duration,context.currentTime-origin):position;}
function volume(key){
 if(!el("match").checked)return 1;
 const values=Object.values(metadata.tracks).map(v=>v.lufs);
 return 10**(Math.max(-8,Math.min(...values)-metadata.tracks[key].lufs)/20);
}
function switchTo(key){
 slot=key;
 if(playing)for(const [name,gain] of Object.entries(gains)){
  if(gain.gain.cancelAndHoldAtTime)gain.gain.cancelAndHoldAtTime(context.currentTime);
  else gain.gain.cancelScheduledValues(context.currentTime);
  gain.gain.setTargetAtTime(name===slot?volume(name):0,context.currentTime,.012);
 }
 draw();mark();
}
for(const key of ["A","B","Dry"])el(key).onclick=()=>switchTo(key);
el("match").onchange=()=>switchTo(slot);
function stopSources(){
 for(const node of Object.values(sources)){try{node.stop();}catch{}node.disconnect();}
 for(const node of Object.values(gains))node.disconnect();
 sources={};gains={};playing=false;
}
function pause(){
 if(playing)position=now();
 stopSources();el("video").pause();el("play").textContent="Play";
}
const play=async()=>{
 if(!buffers)return;
 const revision=token;
 host.stop();
 await context.resume();
 if(revision!==token)return;
 if(position>=metadata.duration-.025)position=0;
 const video=el("video");
 if(metadata.video){
  if(video.readyState===0)await new Promise((resolve,reject)=>{
   video.addEventListener("loadedmetadata",resolve,{once:true});
   video.addEventListener("error",()=>reject(Error("Preview video could not be loaded.")),{once:true});
   setTimeout(()=>reject(Error("Preview video is unavailable.")),4000);
  });
  if(revision!==token)return;
  video.currentTime=metadata.video_start+position;
  await video.play();
  if(revision!==token){video.pause();return;}
 }
 const at=context.currentTime+.012;
 origin=at-position;
 for(const key of ["A","B","Dry"]){
  const node=context.createBufferSource(), gain=context.createGain();
  node.buffer=buffers[key];gain.gain.value=key===slot?volume(key):0;
  node.connect(gain);gain.connect(context.destination);node.start(at,position,metadata.duration-position);
  sources[key]=node;gains[key]=gain;
 }
 playing=true;el("play").textContent="Pause";requestAnimationFrame(tick);
};
el("play").onclick=handle(()=>playing?pause():play());
el("seek").oninput=handle(async()=>{
 const resume=playing;pause();position=Number(el("seek").value);
 if(metadata.video)el("video").currentTime=metadata.video_start+position;
 if(resume)await play();else mark();
});
function tick(){
 if(!playing)return;
 const t=now();
 if(t>=metadata.duration-.015){position=metadata.duration;pause();mark();return;}
 if(metadata.video&&Math.abs((el("video").currentTime-metadata.video_start)-t)>.045)
  el("video").currentTime=metadata.video_start+t;
 mark();requestAnimationFrame(tick);
}
function mark(){
 if(!metadata)return;
 const t=now(), track=metadata.tracks[slot], gain=track.blend?.[Math.min(Math.floor(t*100),track.blend.length-1)]??1;
 const event=metadata.crossings.filter(e=>e.time<=t).at(-1);
 el("seek").value=t;
 el("state").textContent=(metadata.mode==="hall"?"Hall-only":event?.outside?"Outside":"Enclosed")
   +" · "+Math.round(gain*100)+"% open · "+slot+" · "+t.toFixed(2)+" / "+metadata.duration.toFixed(2)+" s";
 for(const key of ["A","B","Dry"])el(key).setAttribute("aria-pressed",String(key===slot));
}
function canvas(id,fn){
 const c=el(id);c.width=c.clientWidth||400;
 const ctx=c.getContext("2d");ctx.fillStyle="#16151a";ctx.fillRect(0,0,c.width,c.height);fn(ctx,c.width,c.height);
}
function draw(){
 if(!buffers)return;
 canvas("wave",(ctx,w,h)=>{
  const data=buffers[slot].getChannelData(0);
  ctx.strokeStyle="#d989b5";ctx.beginPath();
  for(let x=0;x<w;x++){
   const start=Math.floor(x*data.length/w), end=Math.floor((x+1)*data.length/w);
   let v=0;for(let i=start;i<end;i+=3)v=Math.max(v,Math.abs(data[i]));
   ctx.moveTo(x,h/2-v*h*.46);ctx.lineTo(x,h/2+v*h*.46);
  }
  ctx.stroke();
 });
 canvas("decay",(ctx,w,h)=>{
  const points=metadata.tracks[slot].decay; if(!points.length)return;
  const max=Math.max(.05,points.at(-1)[0]);ctx.strokeStyle="#e2bd66";ctx.beginPath();
  points.forEach(([time,db],i)=>{const x=time/max*w,y=Math.min(1,-db/80)*h;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
 });
}
})();
