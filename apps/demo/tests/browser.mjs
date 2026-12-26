import assert from "node:assert/strict";
import { readFileSync, mkdirSync } from "node:fs";
import { createServer } from "node:http";
import { once } from "node:events";
import { chromium } from "playwright-core";
import axe from "axe-core";

const assets = new Map([
  ["/portfolio/", ["index.html", "text/html"]],
  ["/portfolio/style.css", ["style.css", "text/css"]],
  ["/portfolio/demo.js", ["demo.js", "text/javascript"]],
]);
// Keep deployment checks independent of the developer's environment and credentials.
for (const [name] of assets.values()) {
  const file = readFileSync("dist/" + name, "utf8");
  const restricted = /(?:sk-[\w-]{15,}|sb_(?:publishable|secret)_|eyJ[\w-]{10,}\.|PRIVATE KEY|_API_KEY|_PASSWORD|NEXT_PUBLIC_|\.supabase\.co|api\.openai\.com|\/api\/v1|localhost|127\.0\.0\.1|[\w.+-]+@[\w.-]+\.\w+|https?:\/\/(?!www\.w3\.org\/2000\/svg))/i;
  assert(!restricted.test(file), "Review potential sensitive or service content in " + name);
}
const server = createServer((req, res) => {
  if (!assets.has(req.url)) return res.writeHead(404).end();
  const [name, type] = assets.get(req.url);
  res.writeHead(200, {"Content-Type": type + "; charset=utf-8"});
  res.end(readFileSync("dist/" + name));
});
server.listen(0,"127.0.0.1");
await once(server, "listening");
const origin = "http://127.0.0.1:" + server.address().port;
const errors = [];
const requests = [];
let browser;
try {
  browser = await chromium.launch({channel: "chrome", headless: true});
  const context = await browser.newContext({serviceWorkers: "block"});
  await context.route("**/*", route => {
    const request = route.request();
    const url = new URL(request.url());
    requests.push(url.pathname);
    if (url.origin !== origin || !assets.has(url.pathname) || url.search || request.method() !== "GET") {
      errors.push("Unexpected network request");
      return route.abort();
    }
    return route.continue();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(4500);
  page.on("pageerror", err => errors.push(err.message));
  page.on("console", msg => { if(msg.type() === "error") errors.push(msg.text()); });
  page.on("websocket", () => errors.push("Unexpected socket"));
  await page.goto(origin + "/portfolio/");
  await page.evaluate(axe.source);
  const button = name => page.getByRole("button", {name, exact:true});
  async function audit(name) {
    assert(await page.evaluate(()=> document.documentElement.scrollWidth <= innerWidth), name+" overflows");
    const violations = await page.evaluate(async () => {
      const report = await window.axe.run(document, {runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}});
      return report.violations.map(v=>[v.id, v.nodes.map(n=>n.target)]);
    });
    if(violations.length) errors.push([name,violations]);
  }
  const shot = async name => {
    if(!process.env.DEMO_SHOTS) return;
    mkdirSync(process.env.DEMO_SHOTS,{recursive:true});
    await page.mouse.move(1,1);
    await page.evaluate(()=>document.activeElement.blur());
    await page.screenshot({path:process.env.DEMO_SHOTS+"/"+name+".png",fullPage:true});
  };
  for (const width of [1440,390,320]) {
    await page.setViewportSize({width,height:940});
    await button("Career review").click();
    const citation=page.getByText("View citation · Page 2");
    await citation.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    assert(await citation.evaluate(el=>getComputedStyle(el).outlineStyle !== "none" && document.activeElement===el));
    await page.keyboard.press("Enter");
    assert(await page.getByText("“Built a Python test suite”").isVisible());
    await page.evaluate(()=>scrollTo(0,0));
    await audit("career "+width);
    if(width!==320) await shot("career-"+width);
    for(const name of ["Read the full passage","Sample résumé","View posting","Architecture","About the project"]) {
      await button(name).click();
      const dialog = page.getByRole("dialog");
      await dialog.waitFor();
      assert(await dialog.evaluate(d=>d.contains(document.activeElement)));
      await audit(name+" "+width);
      if(name==="Sample résumé") await page.keyboard.press("Escape");
      else await dialog.getByRole("button").click();
      assert(!await dialog.isVisible());
    }
    await citation.click();
    await button("Explore interview prep").click();
    assert(await page.getByText(/How would you use SQL/).isVisible());
    await audit("interview "+width);
    if(width===1440) await shot("interview-"+width);
    await button("Open preparation checklist").click();
    const boxes=page.getByRole("checkbox");
    assert.equal(await boxes.count(),6);
    for(const box of await boxes.all()) { await box.focus(); await page.keyboard.press("Space"); }
    assert(await page.getByText("6 of 6 complete").isVisible());
    await boxes.last().uncheck();
    await button("Interview prep").click();
    await button("Checklist").click();
    assert(await page.getByText("5 of 6 complete").isVisible());
    await audit("checklist "+width);
    if(width!==320) await shot("checklist-"+width);
    await button("Reset checklist").click();
    assert(await button("Reset checklist").isDisabled());
    assert.equal(await page.locator("input:checked").count(),0);
    const trace=page.getByText("Agent activity");
    await trace.click();
    assert(!await page.getByText("3,479 ms").isVisible());
    await trace.click();
    assert(await page.getByText("3,479 ms").isVisible());
    console.log("Interaction checks passed at",width);
  }
  assert.equal(await page.locator("input:not([type=checkbox]), form, iframe").count(),0);
  assert(await page.evaluate(()=>!localStorage.length && !sessionStorage.length && !document.cookie));
  assert.deepEqual(requests.sort(),[...assets.keys()].sort());
  assert.deepEqual(errors,[]);
  console.log("24 axe checks passed. Only index, local CSS and local JS requested.");
} finally {
  await browser?.close();
  server.close();
}
