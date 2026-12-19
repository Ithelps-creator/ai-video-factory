const assert = require("node:assert/strict");
const { mkdir } = require("node:fs/promises");
const { chromium } = require("playwright");

(async () => {
  const folder = process.env.STUDIO_SCREENSHOTS || ".scratch/studio-pro";
  await mkdir(folder, { recursive: true });
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("response", response => {
      if (response.status() >= 400 && /\/api\/physics|physics\.(js|css)/.test(response.url()))
        errors.push(response.status() + " " + response.url());
    });
    await page.goto("http://127.0.0.1:8765/#physics");
    await page.locator("#ps-still").waitFor({ state: "visible" });
    await page.waitForFunction(() => document.querySelector("#ps-still").naturalWidth > 0);
    for (const [width, height] of [[1280,800],[1440,900],[1920,1080]]) {
      await page.setViewportSize({width,height});
      assert(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight));
      await page.screenshot({path: folder + "/after-" + width + ".png"});
    }
    const divider = page.getByRole("separator", {name:"Timeline height"});
    await divider.focus();
    await page.keyboard.press("ArrowUp");
    const timelineHeight = await divider.getAttribute("aria-valuenow");
    await page.locator("#ps-theme").selectOption("light");
    assert.equal(await page.locator("#physics").getAttribute("data-theme"), "light");
    await page.screenshot({path: folder + "/after-light.png"});
    await page.locator("#ps-export-open").click();
    assert(await page.locator("#ps-export").isVisible());
    await page.keyboard.press("Escape");
    assert(!(await page.locator("#ps-export").isVisible()));
    await page.getByRole("button", {name:"Samples", exact:true}).click();
    await page.waitForFunction(() => !document.querySelector("#ps-gallery-play").disabled);
    assert.equal(await page.locator("#ps-gallery-select option").count(), 29);
    await page.locator("#ps-gallery-play").click();
    await page.waitForFunction(() => document.querySelector("#ps-gallery-video").readyState >= 1);
    await page.locator("#ps-gallery-video").evaluate(player => Promise.race([
      player.play(), new Promise((_, reject) => setTimeout(() => reject(Error("Sample playback did not start")), 5000))
    ]));
    await page.waitForFunction(() => document.querySelector("#ps-gallery-video").currentTime > .1);
    await page.reload();
    await page.getByRole("button", {name:"Samples", exact:true}).click();
    await page.waitForFunction(() => !document.querySelector("#ps-gallery-play").disabled);
    assert.equal(await page.locator("#physics").getAttribute("data-theme"), "light");
    assert.equal(await divider.getAttribute("aria-valuenow"), timelineHeight);
    assert.deepEqual(errors, []);
    console.log("Passed viewport sizing, light mode and persistence, export dialog, gallery playback and reload.");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
