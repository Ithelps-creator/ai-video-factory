// Host acceptance only. Uses normal editor submissions and leaves the project untouched.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const origin = process.env.STUDIO_ORIGIN || "http://127.0.0.1:8765";
  assert.equal(new URL(origin).hostname, "127.0.0.1");
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({viewport:{width:1440,height:960}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const api = async (path="") => (await page.request.get(origin+"/api/physics"+path)).json();
    const data = await api();
    const project = data.projects.find(p => process.env.STUDIO_PROJECT
      ? p.id===process.env.STUDIO_PROJECT : p.sections?.length && p.asset && p.sections.at(-1).effect==="spacious");
    assert(project,"Select a saved arrangement with STUDIO_PROJECT");
    await page.goto(origin+"/#physics");
    await page.locator("#ps-projects").selectOption(project.id);
    await page.locator("#ps-final-clearance").check();
    let hash;
    for(const kind of ["directed-preview","directed"]) {
      const response = page.waitForResponse(r => r.url().endsWith("/api/physics/submit"));
      await page.locator('[data-ps-job="'+kind+'"]').click();
      const submitted = await (await response).json();
      assert(submitted.id, JSON.stringify(submitted));
      const path = "/jobs/"+submitted.id;
      let job;
      const deadline = Date.now()+30*60*1000;
      do {
        assert(Date.now()<deadline, "Timed out during "+kind);
        await page.waitForTimeout(1000);
        job = await api(path);
      } while(["running","queued"].includes(job.status));
      assert.equal(job.status,"completed",job.error);
      assert.equal(job.offset,project.start);
      assert.equal(job.simulation.remaining,0);
      assert(job.simulation.agreement>=.99 && job.simulation.penetration<=.01);
      assert.equal(job.simulation.encoded_transition_times.length,job.simulation.actual.length);
      if(hash) assert.equal(hash,job.simulation.trajectory_sha256);
      hash = job.simulation.trajectory_sha256;
      await page.waitForFunction(id=>{
        const video = document.querySelector("#ps-video");
        return video.src.includes(id) && video.readyState>=2 && video.videoWidth>0;
      },job.id);
      console.log(kind,job.id,job.output,job.simulation);
    }
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
