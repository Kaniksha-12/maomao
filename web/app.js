/* ============================================================
   app.js — page behaviour. No dependencies, no build step.
   Matches the reference's restraint: nothing reveals on scroll,
   only the nav progress, the counters, the tabs and the accordion
   actually move.
   ============================================================ */
(function () {
  "use strict";

  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ── nav: scroll progress + solid state ─────────────────── */
  var progress = document.getElementById("navProgress");
  var nav = document.querySelector(".navbar");

  function onScroll() {
    var doc = document.documentElement;
    var max = doc.scrollHeight - window.innerHeight;
    var p = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    if (progress) progress.style.transform = "scaleX(" + p + ")";
    if (nav) {
      var solid = window.scrollY > 12;
      nav.style.background = solid ? "rgba(255,255,255,.99)" : "rgba(255,255,255,.96)";
      nav.style.boxShadow = solid
        ? "0 20px 44px -30px rgba(10,27,61,.65), 0 1px 0 rgba(255,255,255,.9)"
        : "";
    }
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* ── mobile menu ────────────────────────────────────────── */
  var menuBtn = document.getElementById("menuBtn");
  var menu = document.getElementById("mobileMenu");
  if (menuBtn && menu) {
    menuBtn.addEventListener("click", function () {
      var open = menuBtn.getAttribute("aria-expanded") === "true";
      menuBtn.setAttribute("aria-expanded", String(!open));
      menu.hidden = open;
    });
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) {
        menuBtn.setAttribute("aria-expanded", "false");
        menu.hidden = true;
      }
    });
  }

  /* ── console tabs ───────────────────────────────────────── */
  var tabs = Array.prototype.slice.call(document.querySelectorAll(".console-tab"));
  var panels = {
    scan: document.getElementById("panel-scan"),
    verdict: document.getElementById("panel-verdict"),
    reasons: document.getElementById("panel-reasons"),
    offline: document.getElementById("panel-offline")
  };

  function showPanel(name) {
    tabs.forEach(function (t) {
      var on = t.dataset.panel === name;
      t.classList.toggle("is-active", on);
      t.setAttribute("aria-selected", String(on));
    });
    Object.keys(panels).forEach(function (k) {
      if (panels[k]) panels[k].hidden = k !== name;
    });
  }

  tabs.forEach(function (t) {
    t.addEventListener("click", function () { showPanel(t.dataset.panel); });
  });

  /* ── verdict content from the single wiring module ──────── */
  var verdictCard = document.getElementById("verdictCard");
  var reasonList = document.getElementById("reasonList");
  if (window.Pramaan) {
    var current = window.Pramaan.loadVerdict();
    window.Pramaan.renderVerdictCard(verdictCard, current);
    window.Pramaan.renderReasonList(reasonList, current);
  }

  /* ── the demo: run the five stages, then show the verdict ─ */
  var runBtn = document.getElementById("runCheck");
  var strip = document.getElementById("stageStrip");
  var fieldText = document.getElementById("fieldText");
  var running = false;

  function resetStages() {
    if (!strip) return;
    Array.prototype.forEach.call(strip.children, function (li) {
      li.classList.remove("is-running", "is-done");
    });
  }

  function runDemo() {
    if (running || !strip) return;
    running = true;
    showPanel("scan");
    resetStages();

    var items = Array.prototype.slice.call(strip.children);
    var i = 0;
    if (fieldText) fieldText.textContent = "Ration card · page 1";

    function step() {
      if (i > 0) {
        items[i - 1].classList.remove("is-running");
        items[i - 1].classList.add("is-done");
      }
      if (i >= items.length) {
        running = false;
        var v = window.Pramaan ? window.Pramaan.loadVerdict() : null;
        if (v) {
          window.Pramaan.renderVerdictCard(verdictCard, v);
          window.Pramaan.renderReasonList(reasonList, v);
        }
        setTimeout(function () { showPanel("verdict"); }, reduced ? 0 : 180);
        return;
      }
      items[i].classList.add("is-running");
      i += 1;
      setTimeout(step, reduced ? 40 : 380);
    }
    step();
  }

  if (runBtn) runBtn.addEventListener("click", runDemo);

  /* ── counters ───────────────────────────────────────────── */
  var counters = Array.prototype.slice.call(document.querySelectorAll(".stat-num"));
  function countUp(el) {
    var target = parseFloat(el.dataset.count || "0");
    if (reduced || !target) { el.textContent = String(target); return; }
    el.textContent = "0";
    var start = performance.now();
    var dur = 1100;
    function frame(now) {
      var t = Math.min(1, (now - start) / dur);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = String(Math.round(target * eased));
      if (t < 1) requestAnimationFrame(frame);
      else el.textContent = String(target);
    }
    requestAnimationFrame(frame);
  }
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          countUp(entry.target);
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.6 });
    counters.forEach(function (c) { io.observe(c); });
  } else {
    counters.forEach(countUp);
  }

  /* ── gauge: fill when it enters view ────────────────────── */
  var ring = document.querySelector(".gauge-ring");
  if (ring) {
    var full = 314;
    var pct = 0.94;
    ring.style.strokeDashoffset = String(full);
    if ("IntersectionObserver" in window) {
      var io2 = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) {
            ring.style.strokeDashoffset = String(full * (1 - pct));
            io2.unobserve(ring);
          }
        });
      }, { threshold: 0.5 });
      io2.observe(ring);
    } else {
      ring.style.strokeDashoffset = String(full * (1 - pct));
    }
  }

  /* ── FAQ accordion (single open, animated height) ───────── */
  var faqItems = Array.prototype.slice.call(document.querySelectorAll(".faq-item"));
  faqItems.forEach(function (item) {
    var btn = item.querySelector(".faq-q");
    var body = item.querySelector(".faq-a");
    if (!btn || !body) return;

    btn.addEventListener("click", function () {
      var open = item.classList.contains("is-open");
      faqItems.forEach(function (other) {
        if (other === item) return;
        other.classList.remove("is-open");
        var ob = other.querySelector(".faq-a");
        var obtn = other.querySelector(".faq-q");
        if (ob) ob.style.height = "0px";
        if (obtn) obtn.setAttribute("aria-expanded", "false");
      });
      if (open) {
        item.classList.remove("is-open");
        body.style.height = "0px";
        btn.setAttribute("aria-expanded", "false");
      } else {
        item.classList.add("is-open");
        body.style.height = body.firstElementChild.offsetHeight + "px";
        btn.setAttribute("aria-expanded", "true");
      }
    });
  });
  window.addEventListener("resize", function () {
    faqItems.forEach(function (item) {
      if (!item.classList.contains("is-open")) return;
      var body = item.querySelector(".faq-a");
      if (body) body.style.height = body.firstElementChild.offsetHeight + "px";
    });
  });

  /* ── nav link highlight follows the section in view ─────── */
  var sections = ["how", "verdicts", "offline", "who", "faq"]
    .map(function (id) { return document.getElementById(id); })
    .filter(Boolean);
  var navLinks = Array.prototype.slice.call(document.querySelectorAll(".nav-link"));

  if ("IntersectionObserver" in window && sections.length) {
    var io3 = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        navLinks.forEach(function (l) {
          l.classList.toggle("is-current", l.getAttribute("href") === "#" + entry.target.id);
        });
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    sections.forEach(function (s) { io3.observe(s); });
  }
})();
