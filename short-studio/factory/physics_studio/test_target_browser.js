const assert = require("node:assert/strict");
const {readFile,writeFile} = require("node:fs/promises");
const {chromium} = require("playwright");

(async()=>{
 const root=".scratch/target-sync";
 const projectId=(await readFile(root+"/browser-project-id","utf8")).trim();
 const origin=process.env.STUDIO_ORIGIN||"http://127.0.0.1:8768";
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  const api=async()=> (await (await page.request.get(origin+"/api/physics")).json());
  const wait=async(kind,previous=new Set())=>{
   const deadline=Date.now()+180000;
   while(Date.now()<deadline){
    const job=(await api()).jobs.find(job=>job.project_id===projectId&&job.kind===kind&&!previous.has(job.id));
    if(job&&["completed","failed","canceled"].includes(job.status)){
     assert.equal(job.status,"completed",job.error);
     return job;
    }
    await new Promise(resolve=>setTimeout(resolve,450));
   }
   throw Error("Timed out waiting for "+kind);
  };
  await page.goto(origin+"/#physics");
  await page.locator("#ps-projects").selectOption(projectId);
  assert.equal(await page.locator(".ps-section.spacious").count(),2);
  const original=(await api()).projects.find(p=>p.id===projectId);
  await page.getByRole("button",{name:"Synchronization",exact:true}).click();
  const prior=new Set((await api()).jobs.map(job=>job.id));
  await page.locator("#ps-marker-budget").fill("4");
  await page.locator("#ps-marker-search").click();
  const first=await wait("marker-search",prior);
  await page.locator(".ps-sync-lanes").first().waitFor();
  prior.add(first.id);
  await page.locator("#ps-marker-search").click();
  const continued=await wait("marker-search",prior);
  assert(continued.search_diagnostics.attempts>first.search_diagnostics.attempts);
  assert.equal(continued.search_diagnostics.new_attempts,4);
  await page.getByText(continued.search_diagnostics.valid+" valid of "+continued.search_diagnostics.attempts+" tested",{exact:false}).waitFor();
  const lanes=page.locator(".ps-sync-lanes").first();
  assert(await lanes.locator(".ps-sync-lane").evaluateAll(rows=>rows.every(row=>row.scrollWidth<=row.clientWidth+1)));
  await lanes.scrollIntoViewIfNeeded();
  await page.screenshot({path:root+"/comparison.png"});
  const index=continued.marker_candidates.findIndex(candidate=>candidate.export_ready);
  assert(index>=0,"No duration-compatible preview");
  await page.locator("#ps-marker-results section button").nth(index).click();
  await page.locator("#ps-save").click();
  await page.getByText("Project saved.",{exact:true}).waitFor();
  await page.reload();
  await page.locator("#ps-projects").selectOption(projectId);
  const accepted=(await api()).projects.find(p=>p.id===projectId);
  assert.equal(accepted.start,original.start);
  assert.equal(accepted.end,original.end);
  const blocked=await page.request.post(origin+"/api/physics/submit",{data:{kind:"render",project:accepted}});
  assert.equal(blocked.status(),400);
  assert.match((await blocked.json()).error,/approximate/);
  const stale=await page.request.post(origin+"/api/physics/submit",{data:{kind:"preview",project:{...accepted,tail:5}}});
  assert.equal(stale.status(),400);
  assert.match((await stale.json()).error,/outdated/);
  if(process.env.STUDIO_SKIP_PREVIEW==="1"){
   assert.deepEqual(errors,[]);
   console.log("Verified the current comparison lane layout and protection without regenerating the preview.");
   return;
  }
  const previews=new Set((await api()).jobs.map(job=>job.id));
  await page.locator("[data-ps-job=preview]").click();
  const preview=await wait("preview",previews);
  await page.locator("#ps-video").waitFor({state:"visible"});
  await page.locator("#ps-video").evaluate(video=>video.play());
  await page.waitForFunction(()=>document.querySelector("#ps-video").currentTime>.15);
  await page.screenshot({path:root+"/preview.png"});
  assert.deepEqual(errors,[]);
  await writeFile(root+"/browser-results.json",JSON.stringify({projectId,first,continued,preview},null,2));
  console.log(JSON.stringify({projectId,first:first.id,continued:continued.id,preview:preview.id}));
 } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
