"use strict";
const $=id=>document.getElementById(id);
const emptyLog=$("log").textContent;
let active=localStorage.getItem("video-factory-job");
let restoring=Boolean(active);
let view="create", lastStatus="", editorVersion="", libraryVersion="", actionVersion="", requestBusy=false;
let current=null, savedScenes=[];
const pendingSceneMutations=new Set();
const submittedSceneFields=new WeakMap();
let selection=0, pollSequence=0, appliedPoll=0;
let librarySequence=0, appliedLibrary=0;
const modes=["environment","flow","route","structure","timeline","compare"];
function el(name,text,klass){const x=document.createElement(name);if(text!=null)x.textContent=text;if(klass)x.className=klass;return x}
async function api(path,body){
 const response=await fetch(path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 if(!response.ok){
  let message="Request failed";
  try{message=(await response.json()).error||message}catch{}
  throw Object.assign(Error(message),{status:response.status});
 }
 return response.json();
}
function select(v){
 view=v;
 document.querySelectorAll(".view").forEach(x=>x.hidden=x.id!==v);
 document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("selected",x.dataset.view===v));
 $("crumb").textContent="WORKSPACE / "+v.toUpperCase();
 if(v==="library") library().catch(showError);
 if(v==="editor")drawEditor();
}
document.querySelectorAll("nav button").forEach(x=>x.onclick=()=>select(x.dataset.view));
function showError(error){$("notice").textContent=error.message}
function button(label,cb){const b=el("button",label,"secondary");b.type="button";b.onclick=()=>cb().catch(showError);return b}
function link(label,url,download){const a=el("a",label,"link");a.href=url;if(download)a.download=download;return a}
function showJobError(message=""){
 const error=$("job-error");
 if(error.textContent===message)return;
 error.textContent=message;
 error.hidden=!message;
}
function watch(id){
 restoring=false;
 if(id!==active){
  selection++;
  current=null;
  actionVersion="";
  $("stage").textContent="Loading job…";
  $("stats").textContent="";
  $("progress").hidden=true;
  $("assets").textContent="";
  $("notice").textContent="";
  $("log").textContent=emptyLog;
  showJobError();
  $("actions").replaceChildren();
 }
 active=id;
 localStorage.setItem("video-factory-job",id);
 lastStatus="";
 if(view==="editor")drawEditor();
 return poll();
}
$("form").onsubmit=async e=>{
 e.preventDefault();if(requestBusy)return;requestBusy=true;$("generate").disabled=true;$("notice").textContent="";
 try{const data=Object.fromEntries(new FormData(e.target));const {id}=await api("/api/jobs",data);await watch(id)}
 catch(err){showError(err)}finally{requestBusy=false;$("generate").disabled=["running","cancelling"].includes(current?.status)}
};
async function operate(action,body={},successMessage){
 const selected=selection;
 $("notice").textContent="";
 try{
  await api("/api/jobs/"+active+"/"+action,body);
  if(selected!==selection)return;
  await poll();
  if(selected===selection&&successMessage)$("notice").textContent=successMessage;
 }catch(error){
  if(selected===selection)showError(error);
 }
}
async function mutateScene(action,body,successMessage,form){
 const id=active;
 if(!current?.plan||sceneMutationBusy())return;
 pendingSceneMutations.add(id);
 if(form)submittedSceneFields.set(form,body);
 try{
  refreshEditor($("scenes"));
  await operate(action,body,successMessage);
 }finally{
  if(form)submittedSceneFields.delete(form);
  pendingSceneMutations.delete(id);
  if(active===id&&view==="editor")refreshEditor($("scenes"));
 }
}
function sceneMutationBusy(){
 return pendingSceneMutations.has(active)||["running","cancelling"].includes(current?.status);
}
function format(sec){const s=Math.max(0,Math.floor(sec));return Math.floor(s/60)+"m "+String(s%60).padStart(2,"0")+"s"}
async function poll(){
 if(!active)return;
 const selected=selection, sequence=++pollSequence;
 let job;
 try{job=await api("/api/jobs/"+active)}
 catch(error){
  if(selected!==selection||sequence<appliedPoll)return;
  if(!restoring)throw error;
  if(error.status===404){
   selection++;
   restoring=false;
   active=null;
   localStorage.removeItem("video-factory-job");
  }
  return;
 }
 if(selected!==selection||sequence<appliedPoll||job.id!==active)return;
 restoring=false;
 appliedPoll=sequence;
 current=job;const running=["running","cancelling"].includes(job.status);
 $("stage").textContent=job.stage||job.status;
 $("stats").textContent=(job.started?format((job.finished||Date.now()/1000)-job.started)+" elapsed":"")+"  ·  "+job.status;
 $("progress").hidden=false;$("progress").value=job.step||0;
 $("assets").textContent=job.step===2&&job.assetsTotal?job.assetsDone+" / "+job.assetsTotal+" visuals":"";
 showJobError(job.error||"");
 const log=job.log||emptyLog;
 if($("log").textContent!==log){$("log").textContent=log;$("log").scrollTop=$("log").scrollHeight}
 $("generate").disabled=running||requestBusy;
 const action=$("actions"), actionKey=JSON.stringify([job.id,job.status,!!job.plan,job.video,job.preview]);
 if(actionKey!==actionVersion){actionVersion=actionKey;action.replaceChildren();
 if(job.status==="running")action.append(button("Cancel",()=>operate("cancel")));
 if(["error","cancelled"].includes(job.status))action.append(button("Resume job",()=>operate("retry")));
 if(job.plan)action.append(button("Inspect scenes",async()=>select("editor")));
 if(job.video&&job.status==="complete")action.append(button("Watch video",async()=>{select("library");play(job.request.topic,job.video,job.id,job.preview)}));
 }
 if(view==="editor"||pendingSceneMutations.has(active))drawEditor();
 if(lastStatus!==job.status){lastStatus=job.status;if(view==="library")await library()}
}
function play(title,url,id,preview){
 const p=$("player");p.replaceChildren(el("h2",title));
 const v=el("video");v.controls=true;v.playsInline=true;v.preload="metadata";v.src=preview||url;
 p.append(v,link("Export MP4",url,(id||"video")+".mp4"));
}
async function library(){
 const sequence=++librarySequence;
 let data;
 try{data=await api("/api/jobs")}
 catch(error){
  if(sequence<appliedLibrary)return;
  throw error;
 }
 if(sequence<appliedLibrary)return;
 appliedLibrary=sequence;
 const key=JSON.stringify(data);
 if(key===libraryVersion)return;
 libraryVersion=key;
 const root=$("videos");root.replaceChildren();
 for(const item of [...data.jobs,...data.legacy]){
   const row=el("div",null,"job");
   const art=item.thumb?el("img"):el("span",null,"thumb");
   if(item.thumb){art.src=item.thumb;art.alt=""}
   const label=el("div");label.append(el("strong",item.request?.topic||item.title),el("small",item.qa?item.qa.duration.toFixed(1)+" s · Ready":item.status||"Prior production"));
   const actions=el("div");
   if(item.video)actions.append(button("Play",async()=>play(item.request?.topic||item.title,item.video,item.id,item.preview)));
   if(item.id)actions.append(button("Open job",async()=>{const detail=watch(item.id);select("editor");await detail}));
   row.append(art,label,actions);root.append(row);
 }
 if(!root.children.length)root.append(el("p","No productions yet.","lede"));
}
function field(label,value,name,kind="textarea"){
 const l=el("label",label,"field"), control=el(kind);
 control.name=name;
 if(kind==="select"){for(const m of modes){const option=el("option",m);control.append(option)}}
 control.value=value;l.append(control);return l;
}
function drawEditor(){
 const host=$("scenes"), key=JSON.stringify([active,Boolean(current?.plan),current?.sources,current?.plan?.editorial_review?.status]);
 if(key!==editorVersion){
  editorVersion=key;host.replaceChildren();savedScenes=[];
  if(!current?.plan){host.append(el("p","Select a job that has a scene plan."));return}
  const rerender=button("Re-render video",()=>mutateScene("rerender"));
  rerender.dataset.sceneMutation="";
  const configuration=link("Download video scene configuration","","motion-timeline.json");
  configuration.id="scene-configuration";
  host.append(rerender," ",configuration);
  if(current.sources?.length){const refs=el("p","Research: ","source-list");for(const s of current.sources){const a=el("a",s.title);a.href=s.url;a.target="_blank";a.rel="noopener";refs.append(a,"  ")}host.append(refs)}
  const review=current.plan.editorial_review?.status;
  if(review){
   const label={reviewed:"Gemini editorial review complete",unreviewed:"Groq draft. Gemini editorial review unavailable.",
                edited_after_generation:"Edited after generation. Current text has no new editorial review."}[review];
   if(label)host.append(el("p",label,"source-list"));
  }
  const forms=el("div");forms.id="scene-forms";host.append(forms);
 }
 if(!current?.plan)return;
 const forms=$("scene-forms"), scenes=current.plan.scenes;
 const versions=scenes.map(scene=>JSON.stringify(scene));
 scenes.forEach((scene,index)=>{
  if(versions[index]===savedScenes[index])return;
  const previous=forms.children[index];
  const detail=sceneEditor(scene,index);
  if(previous){
   detail.open=previous.open;
   const oldForm=previous.querySelector("form");
   const submitted=submittedSceneFields.get(oldForm);
   if(submitted){
    const newForm=detail.querySelector("form");
    for(const [name,value] of new FormData(oldForm)){
     if(value!==submitted[name])newForm.elements[name].value=value;
    }
   }
   previous.replaceWith(detail);
  }else forms.append(detail);
 });
 while(forms.children.length>scenes.length)forms.lastElementChild.remove();
 savedScenes=versions;
 refreshEditor(host);
}
function sceneEditor(s,index){
 const detail=el("details",null,"scene");
 detail.append(el("summary",String(index+1).padStart(2,"0")+"  "+(s.label||s.motion)));
 const img=el("img");img.alt="Generated scene";img.hidden=true;
 img.loading="lazy";img.dataset.scenePreview=index;img.onerror=()=>{img.hidden=true};
 const form=el("form");
 form.append(field("Narration",s.narration,"narration"),field("Visual direction",s.image,"image"),field("Motion",s.motion,"motion","select"),field("Label",s.label,"label","input"));
 const save=el("button","Save scene","secondary");
 save.type="submit";
 form.onsubmit=e=>{
  e.preventDefault();
  if(save.disabled)return;
  return mutateScene("scene",{index,...Object.fromEntries(new FormData(form))},"Scene saved.",form);
 };
 const rebuild=button("Regenerate scene and render",()=>mutateScene("scene",{index,regenerate:true,...Object.fromEntries(new FormData(form))},undefined,form));
 save.dataset.sceneMutation=rebuild.dataset.sceneMutation="";
 form.append(save," ",rebuild);detail.append(img,form);
 return detail;
}
function refreshEditor(host){
 if(!current?.plan)return;
 const busy=sceneMutationBusy();
 for(const control of host.querySelectorAll("button[data-scene-mutation]"))control.disabled=busy;
 const configuration=$("scene-configuration");
 configuration.hidden=!current.configuration;
 if(current.configuration)configuration.href=current.configuration;
 else configuration.removeAttribute("href");
 refreshScenePreviews(host);
}
function refreshScenePreviews(host){
 for(const image of host.querySelectorAll("img[data-scene-preview]")){
  const url=current?.scenePreviews?.[image.dataset.scenePreview]||null;
  if(url===image.getAttribute("src"))continue;
  image.hidden=!url;
  if(url)image.src=url;
  else image.removeAttribute("src");
 }
}
setInterval(()=>poll().catch(()=>{}),1700);
poll().catch(showError);
