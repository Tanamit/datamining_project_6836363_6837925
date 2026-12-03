/* Process tracker for the ITCS544 project.
   Four parts: status tracking, countdown, checklist, and four small demos.
   Nothing here talks to a server. Progress is kept in this browser (localStorage). */
(function () {
  "use strict";

  var STORE_KEY = "itcs544-tracker-v1";
  var STATUS_ORDER = ["todo", "doing", "done"];
  var STATUS_LABEL = { todo: "ยังไม่เริ่ม", doing: "กำลังทำ", done: "เสร็จแล้ว" };
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- tiny helpers ---------- */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function fmt(n) { return n.toLocaleString("en-US"); }

  /* ---------- saved state ---------- */
  var state = { status: {}, checks: {} };
  function load() {
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (raw) {
        var parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          state.status = parsed.status || {};
          state.checks = parsed.checks || {};
        }
      }
    } catch (e) { /* storage blocked: the page still works, it just forgets */ }
  }
  function save() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  /* ---------- steps: status chips, open/close ---------- */
  var steps = $all(".step");

  function setStatus(step, s) {
    step.dataset.status = s;
    var chip = $(".chip", step);
    chip.dataset.s = s;
    $(".lbl", chip).textContent = STATUS_LABEL[s];
    chip.setAttribute("aria-label",
      "ขั้นที่ " + step.dataset.step + " สถานะ " + STATUS_LABEL[s] + " กดเพื่อเปลี่ยนสถานะ");
  }

  function applySavedStatus() {
    steps.forEach(function (step) {
      var saved = state.status[step.dataset.step];
      setStatus(step, STATUS_ORDER.indexOf(saved) >= 0 ? saved : step.dataset.status);
    });
  }

  function renderProgress() {
    var done = 0, doing = 0, todo = 0;
    steps.forEach(function (s) {
      var v = s.dataset.status;
      if (v === "done") done++; else if (v === "doing") doing++; else todo++;
    });
    var pct = Math.round(((done + doing * 0.5) / steps.length) * 100);
    $("#pct").textContent = pct + "%";
    $("#pfill").style.width = pct + "%";
    $("#pbar").setAttribute("aria-valuenow", String(pct));
    $("#pnote").textContent =
      "เสร็จแล้ว " + done + " ขั้น กำลังทำ " + doing + " ขั้น ยังไม่เริ่ม " + todo + " ขั้น จากทั้งหมด " + steps.length + " ขั้น (ขั้นที่กำลังทำนับเป็นครึ่งขั้น)";
  }

  function setOpen(step, open) {
    var btn = $(".toggle", step);
    var body = $(".detail", step);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    body.hidden = !open;
  }

  steps.forEach(function (step) {
    $(".toggle", step).addEventListener("click", function () {
      var open = this.getAttribute("aria-expanded") !== "true";
      setOpen(step, open);
    });
    $(".chip", step).addEventListener("click", function () {
      var cur = step.dataset.status;
      var next = STATUS_ORDER[(STATUS_ORDER.indexOf(cur) + 1) % STATUS_ORDER.length];
      setStatus(step, next);
      state.status[step.dataset.step] = next;
      save();
      renderProgress();
    });
  });

  $("#open-all").addEventListener("click", function () { steps.forEach(function (s) { setOpen(s, true); }); });
  $("#close-all").addEventListener("click", function () { steps.forEach(function (s) { setOpen(s, false); }); });
  $("#reset-all").addEventListener("click", function () {
    if (!window.confirm("ล้างสถานะที่เปลี่ยนไว้และเครื่องหมายในรายการงานที่เหลือ กลับเป็นค่าเริ่มต้น?")) return;
    state = { status: {}, checks: {} };
    save();
    steps.forEach(function (s) { setStatus(s, s.getAttribute("data-default") || s.dataset.status); });
    $all("#todo input").forEach(function (i) { i.checked = false; });
    renderProgress();
  });
  // remember the default status written in the HTML, so "reset" can restore it
  steps.forEach(function (s) { s.setAttribute("data-default", s.dataset.status); });

  /* ---------- countdown ---------- */
  var DEADLINES = [
    { what: "ส่งรายงานความคืบหน้า (25%)", when: "วันอังคารที่ 13 ตุลาคม 2026", y: 2026, m: 10, d: 13 },
    { what: "นำเสนอหน้าห้อง (15%)", when: "วันอังคารที่ 17 พฤศจิกายน 2026", y: 2026, m: 11, d: 17 },
    { what: "ส่งรายงานฉบับสมบูรณ์พร้อมโค้ด", when: "วันจันทร์ที่ 30 พฤศจิกายน 2026", y: 2026, m: 11, d: 30 }
  ];

  function renderDays() {
    var list = $("#days");
    list.textContent = "";
    var now = new Date();
    var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    DEADLINES.forEach(function (d) {
      var target = new Date(d.y, d.m - 1, d.d);
      var diff = Math.round((target - today) / 86400000);
      var li = el("li");
      var left = el("div");
      left.appendChild(el("span", "what", d.what));
      left.appendChild(el("span", "when", d.when));
      var text, hot = false;
      if (diff > 1) text = "อีก " + diff + " วัน";
      else if (diff === 1) { text = "พรุ่งนี้"; hot = true; }
      else if (diff === 0) { text = "วันนี้"; hot = true; }
      else text = "ผ่านมาแล้ว";
      var right = el("span", "left" + (hot ? " hot" : ""), text);
      li.appendChild(left);
      li.appendChild(right);
      list.appendChild(li);
    });
  }

  /* ---------- checklist ---------- */
  var TODOS = [
    { id: "spec", text: "ใส่สเปกเครื่องที่ใช้ทดสอบ (CPU, RAM, ดิสก์) ลงช่องสีเหลืองในหัวข้อ IV-B ของรายงาน" },
    { id: "csv", text: "รันคำสั่งนี้แล้วเทียบผลกับ 2 ประโยคในรายงานที่ยังไม่ได้ยืนยัน", code: "Import-Csv results\\benchmark.csv | Format-Table config,query,scan_types,partitions_scanned" },
    { id: "read", text: "อ่านรายงานทั้งฉบับหนึ่งรอบ ให้เล่าแต่ละส่วนด้วยปากตัวเองได้" },
    { id: "demo", text: "ทำสคริปต์รันโชว์สดคำสั่งเดียว แล้วซ้อมอย่างน้อยหนึ่งรอบ" },
    { id: "send", text: "ส่งไฟล์ PDF ก่อนวันอังคารที่ 13 ตุลาคม" },
    { id: "interview", text: "หาผู้ทำงานจริงหนึ่งคนมาสัมภาษณ์ (ใช้ในรายงานฉบับสมบูรณ์)" },
    { id: "advisor", text: "ส่งข้อความหาอาจารย์ที่ปรึกษา เล่าว่าข้อมูลช่องทางและสาขาเราสร้างขึ้นเอง" }
  ];

  function renderTodos() {
    var ul = $("#todo");
    ul.textContent = "";
    TODOS.forEach(function (t) {
      var li = el("li");
      var label = el("label");
      var cb = el("input");
      cb.type = "checkbox";
      cb.checked = !!state.checks[t.id];
      cb.addEventListener("change", function () {
        state.checks[t.id] = cb.checked;
        save();
      });
      var span = el("span");
      span.appendChild(document.createTextNode(t.text));
      if (t.code) {
        span.appendChild(document.createElement("br"));
        span.appendChild(el("code", null, t.code));
      }
      label.appendChild(cb);
      label.appendChild(span);
      li.appendChild(label);
      ul.appendChild(li);
    });
  }

  /* =====================================================
     Demo A: clean the receipts (step 3)
     ===================================================== */
  var CLEAN_DATA = [
    { id: "#1001", ch: "ATM", br: "12" },
    { id: "#1002", ch: "atm", br: "7", prob: "lower", why: "ช่องทางเขียนตัวเล็ก", fix: "เปลี่ยนเป็นตัวใหญ่", set: { ch: "ATM" }, ok: "เปลี่ยนเป็น ATM แล้ว" },
    { id: "#1003", ch: "(ว่าง)", br: "3", prob: "blank", why: "ช่องทางว่าง", fix: "เขียนว่า \"ไม่ทราบ\"", set: { ch: "ไม่ทราบ" }, ok: "ใส่ \"ไม่ทราบ\" แล้ว ใบนี้ยังอยู่ เพราะเงินถูกโอนจริง" },
    { id: "#1001", ch: "ATM", br: "12", prob: "dup", why: "เป็นสำเนาของใบแรก", fix: "เก็บไว้ใบเดียว", set: null, ok: "ทิ้งสำเนาแล้ว" },
    { id: "#1004", ch: "WEB", br: "999", prob: "orphan", why: "ไม่มีสาขา 999 ในรายชื่อ", fix: "ย้ายไปช่อง \"ไม่ทราบสาขา\"", set: { br: "ไม่ทราบสาขา" }, ok: "ย้ายไปช่อง \"ไม่ทราบสาขา\" แล้ว" },
    { id: "#1005", ch: "WEB", br: "41" }
  ];

  function initClean() {
    var list = $("#clean-cards");
    var leftEl = $("#clean-left");
    var result = $("#clean-result");
    var left;

    function build() {
      list.textContent = "";
      left = 0;
      CLEAN_DATA.forEach(function (c) {
        var li = el("li", "rc" + (c.prob ? " sick" : ""));
        li.appendChild(el("div", "id", "ใบเสร็จ " + c.id));
        var f1 = el("div", "f"); f1.appendChild(el("span", null, "ช่องทาง")); var chv = el("span", "v-ch", c.ch); f1.appendChild(chv);
        var f2 = el("div", "f"); f2.appendChild(el("span", null, "สาขา")); var brv = el("span", "v-br", c.br); f2.appendChild(brv);
        li.appendChild(f1); li.appendChild(f2);
        if (c.prob) {
          left++;
          li.appendChild(el("span", "why", c.why));
          var b = el("button", "fix", c.fix);
          b.type = "button";
          b.addEventListener("click", function () {
            if (c.set) {
              if (c.set.ch) chv.textContent = c.set.ch;
              if (c.set.br) brv.textContent = c.set.br;
              li.classList.remove("sick");
              li.classList.add("fixed");
            } else {
              li.classList.remove("sick");
              li.classList.add("fixed", "gone");
            }
            okm.textContent = c.ok;
            left--;
            update();
          });
          li.appendChild(b);
        }
        var okm = el("span", "okmark", "");
        li.appendChild(okm);
        list.appendChild(li);
      });
      update();
    }

    function update() {
      leftEl.textContent = "ปัญหาที่เหลือ: " + left;
      if (left === 0) {
        result.className = "result good";
        result.textContent = "สะอาดแล้ว เหลือใบเสร็จ 5 ใบ ไม่มีใบไหนผิดอีก ในงานจริง เราทำแบบเดียวกันนี้กับ 6 ล้านใบ ด้วยคำสั่งเดียว";
      } else {
        result.className = "result";
        result.textContent = "";
      }
    }

    $("#clean-reset").addEventListener("click", build);
    build();
  }

  /* =====================================================
     Demo B: open the boxes (step 4)
     ===================================================== */
  function initBoxes() {
    var TOTAL = 40, TARGET = 29;
    var grid = $("#boxes");
    var result = $("#bx-result");
    var modeFind = true;
    var timer = null;
    var cells = [];

    for (var i = 1; i <= TOTAL; i++) {
      var c = el("div", "bx" + (i === TARGET ? " target" : ""), String(i));
      grid.appendChild(c);
      cells.push(c);
    }

    function clear() {
      if (timer) { clearInterval(timer); timer = null; }
      cells.forEach(function (c, idx) {
        c.className = "bx" + (idx + 1 === TARGET ? " target" : "");
      });
    }

    function setMode(find) {
      modeFind = find;
      $("#bx-find").setAttribute("aria-pressed", find ? "true" : "false");
      $("#bx-count").setAttribute("aria-pressed", find ? "false" : "true");
      clear();
      result.className = "result";
      result.textContent = "กดปุ่ม \"ไม่มีสารบัญ\" หรือ \"มีสารบัญ\" ด้านบน";
    }
    $("#bx-find").addEventListener("click", function () { setMode(true); });
    $("#bx-count").addEventListener("click", function () { setMode(false); });

    function finish(opened, msg, good) {
      result.className = "result " + (good ? "good" : "bad");
      result.textContent = "เปิดไป " + opened + " กล่อง " + msg;
    }

    function run(useIndex) {
      clear();
      result.className = "result";
      result.textContent = "กำลังเปิด...";
      var limit, msgDone, good;
      if (modeFind) {
        if (useIndex) {
          cells[TARGET - 1].classList.add("jump", "opened", "found");
          finish(1, "สารบัญบอกว่าของอยู่กล่องที่ 29 เราจึงกระโดดไปเปิดกล่องนั้นเลย", true);
          return;
        }
        limit = TARGET;
        msgDone = "ต้องเปิดไล่ตั้งแต่กล่องแรก กว่าจะเจอ";
        good = false;
      } else {
        limit = TOTAL;
        msgDone = useIndex
          ? "สารบัญช่วยไม่ได้เลย เพราะงานนี้ต้องนับของในทุกกล่อง"
          : "ต้องเปิดให้ครบทุกกล่อง";
        good = false;
      }
      var n = 0;
      function step() {
        cells[n].classList.add("opened");
        n++;
        if (n >= limit) {
          if (modeFind) cells[TARGET - 1].classList.add("found");
          finish(n, msgDone, good);
          return true;
        }
        return false;
      }
      if (reduceMotion) { while (!step()) { /* instant */ } return; }
      timer = setInterval(function () {
        if (step()) { clearInterval(timer); timer = null; }
      }, 80);
    }

    $("#bx-run-no").addEventListener("click", function () { run(false); });
    $("#bx-run-yes").addEventListener("click", function () { run(true); });
  }

  /* =====================================================
     Demo C: find the red dot (step 5)
     ===================================================== */
  function initDots() {
    var N = 1000;
    var grid = $("#dots");
    var result = $("#dt-result");
    var dots = [];
    var bad = 0;

    for (var i = 0; i < N; i++) { var d = el("div", "dt"); grid.appendChild(d); dots.push(d); }

    function reset() {
      bad = Math.floor(Math.random() * N);
      dots.forEach(function (d, idx) { d.className = "dt" + (idx === bad ? " bad" : ""); });
      result.className = "result";
      result.textContent = "กดเรียกนักสืบหนึ่งคน";
    }

    $("#dt-lazy").addEventListener("click", function () {
      reset();
      result.className = "result bad";
      result.textContent = "นักสืบขี้เกียจตอบว่า \"ปกติทั้งหมด\" ถูก 999 จาก 1,000 จุด (99.9%) แต่จับการโกงได้ 0 จาก 1 คะแนนถูกกี่เปอร์เซ็นต์จึงบอกไม่ได้ว่านักสืบเก่ง";
    });

    $("#dt-hasty").addEventListener("click", function () {
      reset();
      dots[bad].classList.add("ring", "bad");
      var picked = 0;
      while (picked < 59) {
        var k = Math.floor(Math.random() * N);
        if (k !== bad && !dots[k].classList.contains("ring")) { dots[k].classList.add("ring", "wrong"); picked++; }
      }
      result.className = "result bad";
      result.textContent = "นักสืบใจร้อนวงกลมไว้ 60 จุด จับการโกงได้ 1 จาก 1 แต่ร้องเตือนผิด 59 ครั้ง ในข้อมูลจริง กฎข้อ 1 ร้องเตือนผิดถึง 176,705 ครั้ง จนคนตรวจทำงานไม่ไหว";
    });

    $("#dt-good").addEventListener("click", function () {
      reset();
      dots[bad].classList.add("ring", "bad");
      result.className = "result good";
      result.textContent = "นักสืบที่ฝึกแล้ววงกลมจุดเดียว จับการโกงได้ 1 จาก 1 ร้องเตือนผิด 0 ครั้ง ในข้อสอบจริง จับได้ 1,226 จาก 1,232 ร้องเตือนผิด 0 ครั้ง";
    });

    $("#dt-again").addEventListener("click", reset);
    reset();
  }

  /* =====================================================
     Demo D: hide the clues (step 6)
     ===================================================== */
  var CLUES = [
    { label: "ใช้เบาะแสครบทุกข้อ", score: 0.9978, miss: 6,
      note: "นี่คือผลปกติของนักสืบฝึกหนัก ข้อสอบมีการโกงทั้งหมด 1,232 ครั้ง" },
    { label: "ซ่อนเบาะแส \"บัญชีผู้ส่งเงินหมดเกลี้ยง\" 1 ข้อ", score: 0.9983, miss: 6,
      note: "คะแนนไม่ตกเลย เพราะนักสืบหาข้อมูลแบบเดียวกันได้จากเบาะแสข้ออื่น เหมือนไม่มีแผนที่ แต่จำทางได้จากป้ายข้างทาง" },
    { label: "ซ่อนเบาะแสเรื่องเงินในบัญชี 5 ข้อ", score: 0.9667, miss: 151,
      note: "คะแนนเริ่มตกชัดเจน จำนวนที่พลาดเพิ่มขึ้นหลายเท่า" },
    { label: "ซ่อนเบาะแสเรื่องเงินในบัญชีทั้ง 9 ข้อ", score: 0.5169, miss: 689,
      note: "คะแนนตกแรง แปลว่านักสืบพึ่งเบาะแสเรื่องเงินในบัญชีมาก และเบาะแสพวกนี้เป็นร่องรอยจากโปรแกรมจำลอง" },
    { label: "สลับเฉลยให้มั่ว แล้วฝึกใหม่", score: 0.0013, miss: null,
      note: "คะแนนเหลือเท่าการเดาสุ่ม แปลว่านักสืบไม่ได้แอบรู้คำตอบ ถ้าเฉลยมั่วแล้วคะแนนยังสูง เราต้องสงสัยว่ามีเฉลยรั่ว" }
  ];

  function initClues() {
    var pick = $("#clue-pick");
    var gauge = $("#gauge");
    var result = $("#clue-result");
    var btns = [];

    function show(i) {
      var c = CLUES[i];
      btns.forEach(function (b, j) { b.setAttribute("aria-pressed", j === i ? "true" : "false"); });
      gauge.style.width = (c.score * 100) + "%";
      gauge.className = "gauge-fill" + (c.score < 0.2 ? " low" : c.score < 0.9 ? " mid" : "");
      var head = "คะแนน " + c.score.toFixed(4);
      if (c.miss != null) head += " พลาด " + c.miss + " จาก 1,232 ครั้ง";
      result.className = "result";
      result.textContent = head + ". " + c.note;
    }

    CLUES.forEach(function (c, i) {
      var b = el("button", null, c.label);
      b.type = "button";
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () { show(i); });
      pick.appendChild(b);
      btns.push(b);
    });
    show(0);
  }

  /* ---------- start ---------- */
  load();
  applySavedStatus();
  renderProgress();
  renderDays();
  renderTodos();
  initClean();
  initBoxes();
  initDots();
  initClues();

  // open the step that is in progress, so the page starts at the current work
  var current = steps.filter(function (s) { return s.dataset.status === "doing"; })[0];
  if (current) setOpen(current, true);
})();
