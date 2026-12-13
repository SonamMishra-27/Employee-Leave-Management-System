// OPTIONAL real-DOM UI check (runs the page JavaScript in jsdom against the LIVE servers).
//   cd scripts && npm install jsdom@24 && ADMIN_PW="<your admin password>" node ui_check.js
// Requires: both servers running, an admin admin@example.com, and an EMPTY database (it creates alice.ui@/bob.ui@ accounts).
const { JSDOM, CookieJar } = require("jsdom");
const BASE = "http://127.0.0.1:5000";
const sleep = ms => new Promise(r => setTimeout(r, ms));
let failed = 0;
const check = (label, ok, extra = "") => { console.log(`  [${ok ? "PASS" : "FAIL"}] ${label} ${extra}`); if (!ok) failed++; };

async function open(path, jar) {
  const dom = await JSDOM.fromURL(BASE + path, { runScripts: "dangerously", resources: "usable", pretendToBeVisual: true, cookieJar: jar });
  dom.window.requestAnimationFrame = cb => setTimeout(() => cb(dom.window.performance.now() + 700), 0);
  await new Promise(r => dom.window.addEventListener("load", r));
  await sleep(1200);
  return dom;
}
async function login(email, password) {
  const jar = new CookieJar();
  const dom = await JSDOM.fromURL(BASE + "/login", { runScripts: "dangerously", resources: "usable", pretendToBeVisual: true, cookieJar: jar });
  await new Promise(r => dom.window.addEventListener("load", r));
  const $ = dom.window.jQuery;
  const res = await new Promise(resolve => $.ajax({ url: "/login", method: "POST", data: JSON.stringify({ email, password }), contentType: "application/json", dataType: "json",
    headers: { "X-Requested-With": "XMLHttpRequest" } }).always((a, b, c) => resolve({ status: (a && a.status) || (c && c.status), json: a })));
  return { jar, res, dom };
}
const click = (dom, sel) => dom.window.jQuery(sel).trigger("click");
const val = (dom, sel, v) => dom.window.jQuery(sel).val(v).trigger("change");

(async () => {
  console.log("== Login page (real DOM, real scripts)");
  const l = await JSDOM.fromURL(BASE + "/login", { runScripts: "dangerously", resources: "usable", pretendToBeVisual: true });
  await new Promise(r => l.window.addEventListener("load", r));
  check("jQuery + LM helpers loaded", !!l.window.jQuery && !!l.window.LM);
  l.window.jQuery("#login-form").trigger("submit");
  check("empty submit shows inline validation (no request)", l.window.jQuery("#login-form .is-invalid").length === 2);
  l.window.jQuery("#pw-toggle").trigger("click");
  check("password show/hide toggle works", l.window.jQuery("#password").attr("type") === "text");

  console.log("== Admin starts with an EMPTY database (your situation)");
  let a = await login("admin@example.com", process.env.ADMIN_PW);
  check("admin login via AJAX", a.res.status === 200, a.res.json && a.res.json.redirect);
  let dom = await open("/admin/dashboard", a.jar);
  const $a = dom.window.jQuery;
  check("empty state is shown (not a blank table)", /No requests match/.test($a("#leaves-body").text()));
  check("stat cards render 0", $a("[data-stat=Total]").text() === "0");

  console.log("== Admin creates employees from the UI (new feature)");
  dom = await open("/admin/employees", a.jar);
  const $e = dom.window.jQuery;
  check("empty team state shown", /Add employee|No team members|Team members/.test(dom.window.document.body.textContent));
  for (const [name, email] of [["Alice Employee", "alice.ui@example.com"], ["Bob Employee", "bob.ui@example.com"]]) {
    click(dom, "#add-employee-btn");
    val(dom, "#emp_full_name", name); val(dom, "#emp_email", email); val(dom, "#emp_password", "Secret123");
    $e("#employee-form").trigger("submit"); await sleep(1500);
  }
  check("two employees listed with avatars", $e("#employees-body tr .avatar").length >= 3, `(${$e("#employees-body tr").length} rows incl. admin)`);
  click(dom, "#add-employee-btn"); val(dom, "#emp_full_name", "X"); val(dom, "#emp_email", "bad"); val(dom, "#emp_password", "1");
  $e("#employee-form").trigger("submit"); await sleep(1200);
  check("invalid new-employee form shows field errors from API", $e("#employee-form .is-invalid").length >= 2 && $e("#employee-form .invalid-feedback:not(:empty)").length >= 2);

  console.log("== Employee: dashboard, create a request through the form");
  const emp = await login("alice.ui@example.com", "Secret123");
  check("employee login", emp.res.status === 200, emp.res.json && emp.res.json.redirect);
  dom = await open("/employee/dashboard", emp.jar);
  check("greeting rendered by JS", /Good (morning|afternoon|evening), Alice/.test(dom.window.jQuery("#greeting").text()));
  check("empty-state for no requests", /No leave requests yet/.test(dom.window.jQuery("#recent-body").text()));
  dom = await open("/employee/leaves", emp.jar);
  const $m = dom.window.jQuery;
  val(dom, "#new_leave_type", "Annual"); val(dom, "#new_start_date", "2026-12-28"); val(dom, "#new_end_date", "2026-12-31"); val(dom, "#new_reason", "Year end family trip");
  check("live '4 days' pill appears", $m("[data-days-for=new_]").text() === "4 days");
  val(dom, "#new_end_date", "2026-12-20");
  $m("#leave-form").trigger("submit"); await sleep(400);
  check("end-before-start blocked inline", /must not be before/.test($m("#leave-form .invalid-feedback").text()));
  val(dom, "#new_end_date", "2026-12-31");
  $m("#leave-form").trigger("submit"); await sleep(1800);
  check("new request appears in the table WITHOUT page reload", /Annual/.test($m("#leaves-body").text()) && $m("#leaves-body tr").length === 1);
  check("success toast shown", $m("#toast-area .lm-toast.success").length >= 1);
  check("Pending pill + edit/cancel buttons", $m("#leaves-body .pill-Pending").length === 1 && $m("#leaves-body [data-action=edit]").length === 1);
  click(dom, "#leaves-body [data-action=edit]"); await sleep(300);
  val(dom, "#edit_reason", "Year end family trip (edited)"); $m("#edit-form").trigger("submit"); await sleep(1500);
  check("edit saved and list refreshed", /edited/.test($m("#leaves-body .reason-cell").text()));
  check("cache badge visible", /cache: (HIT|MISS)/.test($m("#cache-badge").text()), `(${$m("#cache-badge").text()})`);

  console.log("== Admin: sees it, filters, approves");
  dom = await open("/admin/dashboard", a.jar);
  const $d = dom.window.jQuery;
  check("admin sees the employee's request", /Alice Employee/.test($d("#leaves-body").text()) && /Annual/.test($d("#leaves-body").text()));
  check("stats: Total=1, Pending=1", $d("[data-stat=Total]").text() === "1" && $d("[data-stat=Pending]").text() === "1");
  check("nav shows pending badge", $d("#nav-pending").text() === "1");
  click(dom, "#leaves-body [data-action=decide]"); await sleep(300);
  check("review modal summary filled", /Alice Employee/.test($d("#decision-summary").text()));
  $d("#decision-comment").val("Enjoy the trip!");
  click(dom, "#decision-modal [data-decision=Approved]"); await sleep(1800);
  check("status turns Approved with comment, no reload", $d("#leaves-body .pill-Approved").length === 1 && /Enjoy the trip/.test($d("#leaves-body").text()));
  check("final request has no Review button", $d("#leaves-body [data-action=decide]").length === 0);
  check("stats refreshed (Approved=1, Pending=0)", $d("[data-stat=Approved]").text() === "1" && $d("[data-stat=Pending]").text() === "0");
  check("distribution bar drawn", parseFloat(dom.window.document.querySelector("#dist .seg-Approved").style.width) === 100);
  click(dom, "#quick-status [data-status=Rejected]"); await sleep(1200);
  check("quick filter Rejected -> empty state", /No requests match/.test($d("#leaves-body").text()));

  console.log("== Employee sees the decision");
  dom = await open("/employee/leaves", emp.jar);
  check("employee sees Approved + admin comment, no edit buttons", dom.window.jQuery("#leaves-body .pill-Approved").length === 1 && /Enjoy the trip/.test(dom.window.jQuery("#leaves-body").text()) && dom.window.jQuery("#leaves-body [data-action=edit]").length === 0);

  console.log("== XSS safety");
  const bad = await login("bob.ui@example.com", "Secret123");
  dom = await open("/employee/leaves", bad.jar); const $b = dom.window.jQuery;
  val(dom, "#new_leave_type", "Casual"); val(dom, "#new_start_date", "2026-12-22"); val(dom, "#new_end_date", "2026-12-22"); val(dom, "#new_reason", "<img src=x onerror=window.__pwned=1>");
  $b("#leave-form").trigger("submit"); await sleep(1800);
  check("HTML in reason is shown as text, not executed", !dom.window.__pwned && $b("#leaves-body img").length === 0 && /<img/.test($b("#leaves-body .reason-cell").text()));

  console.log("\nRESULT:", failed ? failed + " FAILED" : "all UI checks passed");
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error("ERROR", e); process.exit(2); });
