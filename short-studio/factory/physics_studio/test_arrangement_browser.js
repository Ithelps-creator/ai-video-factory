const assert = require("node:assert/strict");
const { mkdir, writeFile } = require("node:fs/promises");
const { homedir } = require("node:os");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch();
  const directory = ".scratch/studio-pro";
  await mkdir(directory, {recursive:true});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}});
    const origin = process.env.STUDIO_ORIGIN || "http://127.0.0.1:8767";
    const errors = [];
    page.on("pageerror", error=>errors.push(error.message));
    const set = async (id,value) => {
      await page.locator(id).fill(String(value));
      await page.locator(id).press("Tab");
    };
    let projectId;
    async function waitJob(kind, timeout=120000) {
      const end = Date.now()+timeout;
      while(Date.now()<end){
        const {jobs}=await (await page.request.get(origin+"/api/physics")).json();
        const job=jobs.find(entry=>entry.kind===kind && entry.project_id===projectId);
        if(job && ["completed","failed","canceled"].includes(job.status)){
          assert.equal(job.status,"completed",job.error);
          return job;
        }
        await new Promise(resolve=>setTimeout(resolve,350));
      }
      throw Error("Timed out waiting for "+kind);
    }
    await page.goto(origin+"/#physics");
    await page.locator("#ps-still").waitFor({state:"visible"});
    await page.locator("#ps-new").click();
    await set("#ps-name","Dune | Acoustic timeline acceptance");
    await page.locator("#ps-upload").setInputFiles(homedir()+"/Downloads/Dune-Part-Three-SnapYT.App.mp3");
    await page.getByText("Music ready.",{exact:true}).waitFor();
    await set("#ps-start",35);
    await set("#ps-end",94.266667);
    for (const [i,time] of [8,15,25,35,48].entries()) {
      await page.locator("#ps-source").evaluate((audio,t)=>{audio.currentTime=t;},35+time);
      await page.locator("#ps-section-split").click();
      if(i%2===0)await page.locator("#ps-section-preset").selectOption(["Soft Hall","Large Warm Hall","Dreamy Hall"][i/2]);
      else await page.locator("#ps-section-delete").click();
    }
    assert.equal(await page.locator(".ps-section").count(),6);
    assert.equal(await page.locator(".ps-section.spacious").count(),3);
    const grip=page.getByRole("button",{name:"Resize acoustic boundary 1",exact:true});
    await grip.scrollIntoViewIfNeeded();
    const rect=await grip.boundingBox();
    await page.mouse.move(rect.x+rect.width/2,rect.y+rect.height/2);
    await page.mouse.down();
    await page.mouse.move(rect.x+rect.width/2+7,rect.y+rect.height/2,{steps:4});
    await page.mouse.up();
    await page.locator("#ps-section-undo").click();
    await page.locator("#ps-section-redo").click();
    await page.locator("#ps-section-copy").click();
    await page.locator("#ps-section-paste").click();
    await page.locator("#ps-save").click();
    await page.getByText("Project saved.",{exact:true}).waitFor();
    projectId=await page.locator("#ps-projects").inputValue();
    await page.reload();
    await page.locator("#ps-projects").selectOption(projectId);
    assert.equal(await page.locator(".ps-section.spacious").count(),3);
    await page.locator("[data-ps-job=arrangement-audition]").click();
    const audition=await waitJob("arrangement-audition");
    await page.locator("#ps-result-audio").waitFor({state:"visible"});
    await page.locator("#ps-result-audio").evaluate(audio=>audio.play());
    await page.waitForFunction(()=>document.querySelector("#ps-result-audio").currentTime>.15);
    await page.screenshot({path:directory+"/arrangement-audition.png"});
    await page.getByRole("button",{name:"Synchronization",exact:true}).click();
    await page.locator("#ps-marker-search").click();
    const search=await waitJob("marker-search");
    assert(search.marker_candidates.length>0);
    await page.getByRole("button",{name:"Use trajectory",exact:true}).first().click();
    await page.locator("#ps-save").click();
    await page.getByText("Project saved.",{exact:true}).waitFor();
    const dashboard=await (await page.request.get(origin+"/api/physics")).json();
    const accepted=dashboard.projects.find(project=>project.id===projectId);
    assert.equal(accepted.start,35);
    assert.equal(accepted.end,94.266667);
    const stale=await page.request.post(origin+"/api/physics/submit",{data:{kind:"render",project:{...accepted,tail:5}}});
    assert.equal(stale.status(),400);
    assert.match((await stale.json()).error,/outdated/i);
    await page.screenshot({path:directory+"/arrangement-synchronized.png"});
    let render;
    if(process.env.STUDIO_RENDER==="1"){
      await page.locator("#ps-export-open").click();
      await page.locator("[data-ps-job=render]").click();
      render=await waitJob("render",240000);
      await page.keyboard.press("Escape");
      await page.locator("#ps-video").waitFor({state:"visible"});
      await page.locator("#ps-video").evaluate(video=>video.play());
      await page.waitForFunction(()=>document.querySelector("#ps-video").currentTime>.15);
      await page.screenshot({path:directory+"/arrangement-export.png"});
    }
    assert.deepEqual(errors,[]);
    await writeFile(directory+"/arrangement-acceptance.json",JSON.stringify({projectId,accepted,audition,search,render},null,2));
    console.log(JSON.stringify({projectId,audition:audition.id,search:search.id,render:render?.id,output:render?.output}));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
