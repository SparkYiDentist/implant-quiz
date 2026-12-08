const { chromium } = require("../tools/node_modules/playwright-core");
const path = require("path");

const FILE = "file:///" + path.resolve(__dirname, "dist/口腔种植学600题.html").replace(/\\/g, "/");
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";

const log = [];
function ok(name, cond, extra = "") {
  log.push((cond ? "PASS " : "FAIL ") + name + (extra ? "  [" + extra + "]" : ""));
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({ executablePath: EDGE, headless: true });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.on("pageerror", (e) => log.push("PAGEERROR " + e.message));
  await page.goto(FILE);
  await sleep(300);
  if (await page.isVisible("#entry-mask")) await page.click("#entry-later");

  ok("questions=600", (await page.evaluate("QUESTIONS.length")) === 600);
  ok("home visible", await page.isVisible("#screen-home"));
  ok("stat done=0", (await page.textContent("#st-done")) === "0");
  await page.screenshot({ path: "pdf_preview/ui_home.png" });

  // scope chips
  await page.click('#scope-chips .chip[data-scope="2"]');
  ok("scope exam2 count", (await page.textContent("#n-seq")) === "100 题");
  await page.click('#scope-chips .chip[data-scope="6"]');
  ok("scope exam6 count", (await page.textContent("#n-seq")) === "100 题");
  await page.click('#scope-chips .chip[data-scope="all"]');
  ok("scope all count", (await page.textContent("#n-seq")) === "600 题");

  // sequence session
  await page.click('.mode[data-mode="seq"]');
  await sleep(200);
  ok("quiz visible", await page.isVisible("#screen-quiz"));
  ok("opt count 5", (await page.locator("#q-opts .opt").count()) === 5);
  const stem = await page.textContent("#q-stem");
  ok("stem non-empty", stem.trim().length > 5);
  ok("no explain initially", !(await page.isVisible("#q-explain")));
  await page.screenshot({ path: "pdf_preview/ui_quiz.png" });

  // answer wrong: click option not equal to answer
  const q1 = await page.evaluate("byId[ses.pool[ses.idx]]");
  const wrongKey = ["A", "B", "C", "D", "E"].find((k) => !q1.answer.includes(k) && q1.options.some((o) => o.k === k));
  await page.click(`#q-opts .opt[data-k="${wrongKey}"]`);
  await sleep(150);
  ok("explain shown", await page.isVisible("#q-explain"));
  ok("verdict wrong", (await page.textContent("#q-verdict")) === "回答错误");
  ok("answer badge", (await page.textContent("#q-ans")).replace(/\s/g, "") === "答案" + q1.answer.split("").join(""));
  ok("record saved wrong", await page.evaluate((id) => store.records[id] && store.records[id].ok === false, q1.id));
  await page.screenshot({ path: "pdf_preview/ui_wrong.png" });

  // fav
  await page.click("#q-fav");
  ok("fav saved", await page.evaluate((id) => store.favs.includes(id), q1.id));

  // next / prev restore
  await page.click("#btn-next");
  await sleep(150);
  ok("counter=2", (await page.textContent("#quiz-counter")).startsWith("2"));
  ok("fresh question no explain", !(await page.isVisible("#q-explain")));
  await page.click("#btn-prev");
  await sleep(150);
  ok("restored explain", await page.isVisible("#q-explain"));
  ok("restored wrong class", (await page.locator(`#q-opts .opt[data-k="${wrongKey}"].wrong`).count()) === 1);

  // correct answer on q2
  await page.click("#btn-next");
  await sleep(100);
  const q2 = await page.evaluate("byId[ses.pool[ses.idx]]");
  await page.click(`#q-opts .opt[data-k="${q2.answer[0]}"]`).catch(() => {});
  if (q2.answer.length === 1) {
    await sleep(150);
    ok("verdict correct", (await page.textContent("#q-verdict")) === "回答正确");
  }

  // X-type multi flow
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>byId[id].type==='X'); renderQuestion();");
  await sleep(150);
  ok("multi badge visible", await page.isVisible("#q-multi"));
  ok("submit btn visible", await page.isVisible("#submit-wrap"));
  const qx = await page.evaluate("byId[ses.pool[ses.idx]]");
  for (const k of qx.answer.split("")) await page.click(`#q-opts .opt[data-k="${k}"]`);
  ok("submit enabled", await page.isEnabled("#btn-submit"));
  await page.click("#btn-submit");
  await sleep(150);
  ok("multi verdict correct", (await page.textContent("#q-verdict")) === "回答正确");

  // 4-option question renders 4 buttons
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>byId[id].id==='E1-039'); renderQuestion();");
  await sleep(100);
  ok("4-option question renders 4", (await page.locator("#q-opts .opt").count()) === 4);

  // case-prefixed stem contains newline
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>byId[id].id==='E1-065'); renderQuestion();");
  const stemCase = await page.evaluate("byId['E1-065'].stem");
  ok("case stem has newline", stemCase.includes("\n"));

  // docx papers: shared-option (B1) and shared-case (A3) questions
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>byId[id].id==='E4-076'); renderQuestion();");
  await sleep(100);
  ok("B1 badge", (await page.textContent("#q-type")) === "B1型题");
  ok("B1 renders shared options", (await page.locator("#q-opts .opt").count()) === 5);
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>byId[id].id==='E4-036'); renderQuestion();");
  await sleep(100);
  ok("A3 badge", (await page.textContent("#q-type")) === "A3型题");
  ok("A3 stem shows case", (await page.textContent("#q-stem")).includes("患者男，30岁"));

  // finish session (must answer last question first; next is blocked otherwise)
  await page.evaluate("ses.idx = ses.pool.length-1; renderQuestion();");
  await sleep(100);
  const lastQ = await page.evaluate("byId[ses.pool[ses.idx]]");
  await page.click(`#q-opts .opt[data-k="${lastQ.answer[0]}"]`);
  await sleep(150);
  if (await page.locator("#btn-submit").isVisible()) { await page.click("#btn-submit"); await sleep(150); }
  await page.click("#btn-next");
  await sleep(200);
  ok("result visible", await page.isVisible("#screen-result"));
  ok("ring pct text", /\d+/.test(await page.textContent("#res-pct")));
  await page.screenshot({ path: "pdf_preview/ui_result.png" });

  // home stats + wrong book + fav list
  await page.click("#btn-home");
  await sleep(100);
  ok("home stat done>0", parseInt(await page.textContent("#st-done")) >= 3);
  ok("wrong-mode count text", /题/.test(await page.textContent("#n-wrong")));
  const wrongN = await page.evaluate("wrongIds().length");
  ok("wrongIds non-empty", wrongN >= 1);

  await page.click('.mode[data-mode="wrong"]');
  await sleep(150);
  ok("wrong session opens", await page.isVisible("#screen-quiz"));
  await page.click("#btn-quiz-back");
  await sleep(100);

  // study mode shows answers instantly
  await page.click('.mode[data-mode="study"]');
  await sleep(150);
  ok("study explain visible", await page.isVisible("#q-explain"));
  ok("study verdict", (await page.textContent("#q-verdict")) === "答案与解析");
  ok("study right marks", (await page.locator("#q-opts .opt.right").count()) >= 1);
  await page.screenshot({ path: "pdf_preview/ui_study.png" });
  await page.click("#btn-quiz-back");
  await sleep(100);

  // resume card
  ok("resume card visible", await page.isVisible("#resume-card"));
  await page.click("#resume-card");
  await sleep(150);
  ok("resume opens quiz", await page.isVisible("#screen-quiz"));
  await page.click("#btn-quiz-back");
  await sleep(100);

  // persistence across reload
  await page.reload();
  await sleep(300);
  if (await page.isVisible("#entry-mask")) await page.click("#entry-later");
  ok("persist stats", parseInt(await page.textContent("#st-done")) >= 3);

  // fav mode with empty-scope guard & toast
  await page.click('.mode[data-mode="fav"]');
  await sleep(150);
  ok("fav session opens", await page.isVisible("#screen-quiz"));
  ok("fav session count", await page.evaluate("ses.pool.length") >= 1);
  await page.click("#btn-quiz-back");
  await sleep(100);

  // next allowed even when unanswered
  await page.click('#scope-chips .chip[data-scope="all"]');
  await page.click('.mode[data-mode="seq"]');
  await sleep(200);
  await page.evaluate("ses.idx = ses.pool.findIndex(id=>!store.records[id]); renderQuestion();");
  await sleep(100);
  const beforeIdx = await page.evaluate("ses.idx");
  await page.click("#btn-next");
  await sleep(250);
  ok("next allowed when unanswered", (await page.evaluate("ses.idx")) === beforeIdx + 1);

  // answer card: full-screen grid, jump
  await page.click("#btn-overview");
  await sleep(250);
  ok("card screen visible", await page.isVisible("#screen-card"));
  ok("card cells = pool", (await page.locator(".card-cell").count()) === 600);
  ok("card foot stats", (await page.textContent("#card-foot")).includes("正确率"));
  await page.locator(".card-cell").nth(9).click();
  await sleep(250);
  ok("card jump", (await page.evaluate("ses.idx")) === 9);
  ok("card closed after jump", !(await page.isVisible("#screen-card")));

  // share copies question text (desktop falls back to clipboard)
  await page.click("#q-share");
  await sleep(350);
  ok("share toast", (await page.textContent("#toast")).includes("复制"));

  // deep link opens the shared question
  await page.goto(FILE + "?q=E4-036");
  await sleep(400);
  ok("deep link opens quiz", await page.isVisible("#screen-quiz"));
  ok("deep link at question", (await page.textContent("#q-stem")).includes("患者男，30岁"));
  ok("deep link unanswered", await page.evaluate("!submitted"));

  await browser.close();
  console.log(log.join("\n"));
  const fails = log.filter((l) => l.startsWith("FAIL") || l.startsWith("PAGEERROR"));
  console.log(fails.length ? "\nFAILURES:\n" + fails.join("\n") : "\nALL PASS");
})().catch((e) => { console.error("TEST CRASH", e); process.exit(1); });
