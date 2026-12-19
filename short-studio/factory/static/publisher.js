"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const pane = $("publisher");
  const tz = new Intl.DateTimeFormat("en-IN", {timeZone:"Asia/Kolkata", dateStyle:"medium", timeStyle:"short"});
  const labels = {youtube:"YouTube", instagram:"Instagram"};
  const metrics = {views:"Views", likes:"Likes", comments:"Comments", shares:"Shares",
    watch_minutes:"Watch minutes", watch_ms:"Watch time (ms)", average_watch_ms:"Average watch (ms)",
    average_view_percent:"Average viewed (%)", engagement_percent:"Engagement (%)"};
  let data, libraryVersion="", pending=false;
  function node(tag,text) { const x=document.createElement(tag); if(text!=null)x.textContent=text; return x; }
  function message(text, error=false) {
    const status=$("pub-message");
    status.setAttribute("role",error?"alert":"status");
    status.textContent=text;
    if(error && !pane.hidden)status.scrollIntoView({block:"nearest"});
  }
  async function api(action, body) {
    const response=await fetch("/api/publisher"+(action?"/"+action:""),{cache:"no-store", ...(action?{
      method:"POST",headers:{"Content-Type":"application/json","X-Factory-Publisher":"1"},body:JSON.stringify(body)}:{})});
    const result=await response.json().catch(()=>({error:"Publisher returned HTTP "+response.status+" without a JSON response. Check the local dashboard server."}));
    if(!response.ok)throw new Error(result.error||"Publisher request failed");
    return result;
  }
  function button(text, action) {
    const b=node("button",text); b.type="button";b.className="secondary";
    b.onclick=async()=>{b.disabled=true;try{await action();}catch(error){message(error.message,true);}finally{b.disabled=false;}};
    return b;
  }
  function field(form,label,name,value,kind="input",choices) {
    const wrapper=node("label",label),control=node(kind);
    if(choices)for(const [key,title] of choices)control.add(new Option(title,key));
    control.name=name;control.value=value??"";wrapper.append(control);form.append(wrapper);return control;
  }
  function renderLibrary(videos) {
    const list=$("pub-videos"),version=JSON.stringify(videos.map(v=>[v.id,v.meta,v.category,v.info]));
    if(libraryVersion===version)return;
    libraryVersion=version;
    const selected=new Set([...list.querySelectorAll("input[type=checkbox]:checked")].map(x=>x.value));
    list.replaceChildren();
    if(!videos.length)list.append(node("p","Scanning completed exports between factory jobs."));
    for(const video of videos){
      const details=node("details"),summary=node("summary"),check=node("input");
      check.type="checkbox";check.value=video.id;check.disabled=!video.info.eligible.length;check.checked=selected.has(video.id);
      check.setAttribute("aria-label","Select "+video.title);check.onclick=e=>e.stopPropagation();
      summary.append(check," ",node("strong",video.title)," ",node("small",[video.category,
        Math.round(video.info.duration)+" s",video.info.width+"×"+video.info.height].join(" · ")));
      details.append(summary,node("p",video.info.eligible.length?"Media checks passed for "+video.info.eligible.map(p=>labels[p]).join(", "):video.info.error));
      const preview=node("video");
      preview.controls=true;preview.preload="none";preview.playsInline=true;preview.src="/publisher-media/"+video.id;
      details.append(preview);
      if(video.narration){
        const spoken=node("details");spoken.append(node("summary","Narration"),node("p",video.narration));details.append(spoken);
      }
      const form=node("form"),meta=video.meta;
      form.className="publisher-metadata";
      field(form,"YouTube title","title",meta.title).maxLength=100;
      field(form,"YouTube description","description",meta.description,"textarea").maxLength=5000;
      field(form,"Instagram caption","caption",meta.caption,"textarea").maxLength=2200;
      field(form,"YouTube tags, comma separated","tags",meta.tags.join(", "));
      field(form,"YouTube visibility","privacy",meta.privacy,"select",[["private","Private"],["unlisted","Unlisted"],["public","Public"]]);
      field(form,"Made for kids (YouTube)","kids",meta.kids,"select",[["","Choose"],["false","No"],["true","Yes"]]);
      field(form,"Disclose realistic altered or synthetic content (YouTube)","synthetic",meta.synthetic,"select",
        [["","Choose"],["false","No"],["true","Yes"]]);
      const cover=field(form,"Instagram cover offset (ms)","cover_ms",meta.cover_ms);
      cover.type="number";cover.min=0;cover.max=Math.max(0,Math.ceil(video.info.duration*1000)-1);
      form.append(button("Use preview position for Instagram cover",async()=>{
        cover.value=Math.min(Number(cover.max),Math.round(preview.currentTime*1000));
      }));
      form.append(button("Save metadata",async()=>{
        const value=Object.fromEntries(new FormData(form));value.tags=value.tags.split(",").map(x=>x.trim()).filter(Boolean);
        for(const name of ["kids","synthetic"])value[name]=value[name]===""?null:value[name]==="true";
        value.cover_ms=Number(value.cover_ms);
        await api("metadata",{id:video.id,metadata:value});
        message("Metadata saved. Existing approvals retain their original settings.");await refresh();
      }));
      details.append(form);list.append(details);
    }
  }
  function stats(entry) {
    return Object.entries(metrics).filter(([k])=>k in entry).map(([k,title])=>title+": "+(entry[k]??"Unavailable")).join(" · ");
  }
  function renderQueue(payload) {
    $("pub-accounts").replaceChildren(...Object.entries(labels).map(([key,label])=>{
      const profile=payload.accounts.find(a=>a.platform===key);
      const health=profile?.health;
      const dataExpiry=health?.data_access_expires_at;
      const summary=node("p",profile?[label,profile.label,profile.id,profile.status,
        health?.valid===false?"Meta reports invalid credential":"",
        dataExpiry?("Data access expires "+tz.format(dataExpiry*1000)+" IST"):"",
        health?.warning].filter(Boolean).join(" · "):label+" · Connect in Terminal");
      if(key==="instagram"&&profile)summary.append(" ",button("Check connection",async()=>{
        const result=await api("health",{});
        message(result.warning||"Instagram credential check passed.",result.valid!==true);
        await refresh();
      }));
      return summary;
    }));
    $("pub-policy").textContent=payload.scheduling?"Scheduling enabled":"Scheduling disabled";
    $("pub-policy").setAttribute("aria-pressed",String(payload.scheduling));
    const jobs=$("pub-jobs"),byId=new Map(payload.videos.map(v=>[v.id,v]));
    jobs.replaceChildren();
    if(!payload.jobs.length)jobs.append(node("p","No approved jobs."));
    for(const record of payload.jobs){
      const row=node("article");
      row.append(node("strong",byId.get(record.video_id)?.title||"Export"),
        node("p",[labels[record.platform],record.account_label,record.state.replaceAll("_"," "),record.phase].filter(Boolean).join(" · ")));
      if(record.progress>0 && !["published","uploaded"].includes(record.state)){
        const progress=node("progress");progress.max=1;progress.value=record.progress;row.append(progress);
      }
      if(record.state==="queued")row.append(node("p","Next attempt "+tz.format(record.next_at*1000)+" IST"));
      if(record.actual_visibility)row.append(node("p","Visibility: "+record.actual_visibility));
      if(record.error)row.append(node("p",record.error));
      if(record.remote_url){
        const a=node("a","View on platform");a.href=record.remote_url;a.rel="noopener noreferrer";a.target="_blank";row.append(a," ");
      }
      const job={id:record.video_id,platform:record.platform};
      if(["failed","needs_review","auth"].includes(record.state))row.append(button("Retry or reconcile",async()=>{
        await api("reconcile",job);await refresh();
      }));
      if(record.state==="queued" && !record.phase && record.tries===0)row.append(button("Withdraw",async()=>{
        await api("withdraw",job);await refresh();
      }));
      if(["uploaded","published"].includes(record.state))row.append(button("Refresh analytics",async()=>{
        await api("analytics",job);await refresh();
      }));
      if(record.history.length)row.append(node("p",stats(record.history[0])));
      if(record.history.length>1){
        const history=node("details");history.append(node("summary","Metric history"));
        for(const entry of record.history)history.append(node("p",tz.format(entry.at*1000)+" IST · "+stats(entry)));
        row.append(history);
      }
      jobs.append(row);
    }
    const top=$("pub-top");top.replaceChildren();
    for(const [p,label] of Object.entries(labels)){
      const most=payload.jobs.filter(j=>j.platform===p && j.history[0]?.views!=null)
        .sort((a,b)=>b.history[0].views-a.history[0].views)[0];
      if(most)top.append(node("p",label+" · Most viewed: "+byId.get(most.video_id)?.title+" · "+most.history[0].views));
    }
    $("pub-discovery").textContent=payload.discovery_error||(payload.last_scan
      ?"Discovered exports · last scanned "+tz.format(payload.last_scan*1000)+" IST":"Looking for completed exports…");
  }
  async function refresh(){
    if(pending)return;
    pending=true;
    try{data=await api();renderLibrary(data.videos);renderQueue(data);}
    catch(error){message(error.message,true);}
    finally{pending=false;}
  }
  $("pub-policy").onclick=async()=>{
    if(!data)return;
    const enabled=!data.scheduling;
    if(enabled&&!confirm("Enable publishing of explicitly approved schedules while the dashboard server runs?"))return;
    try{await api("schedule",{enabled});await refresh();}catch(error){message(error.message,true);}
  };
  $("pub-approve").onclick=async()=>{
    if(!data){message("Publishing status has not loaded. Refresh status before approving.",true);return;}
    const approve=$("pub-approve");
    approve.disabled=true;
    try {
      const ids=[...$("pub-videos").querySelectorAll("input[type=checkbox]:checked")].map(x=>x.value);
      const platforms=[...$("pub-destinations").querySelectorAll("input:checked")].map(x=>x.value);
      if(!ids.length||!platforms.length)throw new Error("Select videos and platforms to approve");
      const confirmations={approved:true,archive:$("pub-archive").checked,visible:$("pub-visible").checked};
      const destinations=platforms.map(platform=>{
        const a=data.accounts.find(a=>a.platform===platform&&a.status==="connected");
        if(!a)throw new Error("Connect "+labels[platform]+" before approval");
        confirmations[platform]=a.id;
        return labels[platform]+": "+a.label+" ("+a.id+")";
      });
      const due=$("pub-due").value;
      if(!confirm("Approve "+ids.length+" export(s) for "+destinations.join(", ")+(due?" at "+due+" IST":" as soon as possible")+"?"))return;
      const result=await api("approve",{ids,platforms,confirmations,due});
      message(result.queued+" approved platform jobs queued");await refresh();
    }catch(error){message(error.message,true);}
    finally{approve.disabled=false;}
  };
  $("pub-refresh").onclick=refresh;
  document.querySelector('[data-view="publisher"]').addEventListener("click",refresh);
  setInterval(()=>{if(!pane.hidden&&!document.hidden)refresh();},8000);
})();
