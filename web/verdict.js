/* ============================================================
   verdict.js — the only place the UI touches checker output.
   ------------------------------------------------------------
   Everything on the page is driven by the object below. When the
   Python pipeline lands and CONTRACT.md fixes the real JSON shape,
   change `SAMPLE` (or point `loadVerdict()` at the real payload)
   and nothing else in the page needs to move.

   Placeholder shape this file renders:

   {
     document:  string            // what was photographed
     page:      number
     verdict:   "green" | "amber" | "red"
     confidence:number            // 0..1
     stages: [ { id, label, status: "pass"|"warn"|"fail"|"skipped", detail } ]
     reasons:[ { level: "pass"|"warn"|"fail", label, detail } ]
     fields: [ { label, value, ok } ]
     privacy: { on_device: bool, bytes_uploaded: number }
   }
   ============================================================ */
(function (global) {
  "use strict";

  var SAMPLE = {
    document: "Ration card",
    page: 1,
    verdict: "green",
    confidence: 0.94,
    stages: [
      { id: "quality",  label: "Quality gate",   status: "pass", detail: "Sharp enough, no glare" },
      { id: "ocr",      label: "Read text",      status: "pass", detail: "24 lines read" },
      { id: "template", label: "Template match", status: "pass", detail: "18 of 18 fields in place" },
      { id: "tamper",   label: "Tamper check",   status: "pass", detail: "No patches found" },
      { id: "verdict",  label: "Verdict",        status: "pass", detail: "Green" }
    ],
    reasons: [
      { level: "pass", label: "Layout matches the reference form", detail: "18 of 18 fields in place" },
      { level: "pass", label: "Seal is present and centred",       detail: "Ring complete, 4 marks read" },
      { level: "pass", label: "Text is clean under the print",     detail: "No erased or pasted regions" }
    ],
    fields: [
      { label: "Name",      value: "Sunita Devi", ok: true },
      { label: "Scheme",    value: "PMGKAY",      ok: true },
      { label: "Household", value: "4",           ok: true },
      { label: "Issued",    value: "14 / 08 / 2019", ok: true }
    ],
    privacy: { on_device: true, bytes_uploaded: 0 }
  };

  var COPY = {
    green: { label: "Authentic",            sub: "Layout, fields and seal all match the reference form." },
    amber: { label: "Needs a second look",  sub: "One check could not settle on its own. Read the reasons." },
    red:   { label: "Not authentic",        sub: "A hard failure was found on the page." }
  };

  var ICON = { pass: "i-check", warn: "i-alert", fail: "i-x", skipped: "i-clock" };

  /* Swap this for the pipeline's output when CONTRACT.md exists. */
  function loadVerdict() {
    return SAMPLE;
  }

  function icon(name) {
    return '<svg class="i" aria-hidden="true"><use href="#' + name + '"/></svg>';
  }

  function esc(value) {
    return String(value).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function renderVerdictCard(root, v) {
    if (!root || !v) return;
    var tone = v.verdict === "amber" ? "amber" : v.verdict === "red" ? "red" : "green";
    var copy = COPY[tone];
    var pct = Math.round((v.confidence || 0) * 100);

    root.dataset.verdict = tone;
    var badge = root.querySelector(".verdict-badge use");
    if (badge) badge.setAttribute("href", tone === "green" ? "#i-check" : tone === "amber" ? "#i-alert" : "#i-x");
    var label = root.querySelector("#verdictLabel");
    var sub = root.querySelector("#verdictSub");
    var score = root.querySelector("#verdictScore");
    if (label) label.textContent = copy.label;
    if (sub) sub.textContent = copy.sub;
    if (score) score.textContent = pct;

    var list = root.querySelector("#verdictReasons");
    if (list) {
      list.innerHTML = (v.reasons || []).slice(0, 3).map(function (r) {
        return '<li class="' + r.level + '">' + icon(ICON[r.level] || "i-check") +
               "<span>" + esc(r.label) + "</span></li>";
      }).join("");
    }
  }

  function renderReasonList(root, v) {
    if (!root || !v) return;
    root.innerHTML = (v.reasons || []).map(function (r) {
      return '<li class="' + r.level + '">' + icon(ICON[r.level] || "i-check") +
             "<div><b>" + esc(r.label) + "</b><span>" + esc(r.detail || "") + "</span></div></li>";
    }).join("");
  }

  global.Pramaan = {
    SAMPLE: SAMPLE,
    loadVerdict: loadVerdict,
    renderVerdictCard: renderVerdictCard,
    renderReasonList: renderReasonList
  };
})(window);
