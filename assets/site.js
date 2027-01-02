/* Six small jobs: the theme toggle, the language toggle, the research
   staircase's dots and band, the publication filters, the enlarged prints, and
   the essays' side notes.

   Everything degrades: with no script the site is light, the notes are in
   English, every paper in the staircase is still a link to its entry, and
   the publication list shows everything. */
(function () {
  "use strict";

  var root = document.documentElement;

  function remember(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {
      /* private mode: the choice just won't outlive the tab */
    }
  }

  function wire(selector, attribute, values, describe) {
    var buttons = document.querySelectorAll(selector);
    if (!buttons.length) return;

    function next() {
      return root.getAttribute(attribute) === values[1] ? values[0] : values[1];
    }

    function relabel() {
      for (var i = 0; i < buttons.length; i++) {
        buttons[i].setAttribute("aria-label", describe(next()));
      }
    }

    for (var i = 0; i < buttons.length; i++) {
      buttons[i].addEventListener("click", function () {
        var value = next();
        root.setAttribute(attribute, value);
        remember(attribute.replace("data-", ""), value);
        relabel();
      });
    }

    relabel();
  }

  wire(".theme-toggle", "data-theme", ["light", "dark"], function (to) {
    return "Switch to the " + to + " theme";
  });

  wire(".lang-toggle", "data-lang", ["en", "tr"], function (to) {
    return to === "tr" ? "Yazıları Türkçe oku" : "Read the essays in English";
  });

  /* Research staircase. Each row is a paper and says, in data-q, which of
     the questions in the head it works on, and in data-year its year. The
     year cells and the dots are written here, a hidden line tells screen
     readers the questions, and the pale band runs through the middle of each
     row's dots, averaged over its neighbours, so it follows where the work
     sits. Pointing at a question lights its papers; a click or tap keeps it
     lit until the next one. */
  var stair = document.querySelector(".st");
  if (stair) {
    var heads = [].slice.call(stair.querySelectorAll(".st-q"));
    var rows = [].slice.call(stair.querySelectorAll(".st-row"));
    var names = heads.map(function (h) { return h.textContent.trim(); });
    var last = null;
    rows.forEach(function (row) {
      var qs = (row.getAttribute("data-q") || "").split(" ").filter(Boolean).map(Number);
      var year = row.getAttribute("data-year");
      var cells = document.createDocumentFragment();
      var y = document.createElement("span");
      y.className = "st-year";
      if (year !== last) {
        y.textContent = year;
        if (last !== null) row.classList.add("st-row--first");
        last = year;
      }
      cells.appendChild(y);
      names.forEach(function (name, i) {
        var c = document.createElement("span");
        c.className = "st-c";
        c.setAttribute("aria-hidden", "true");
        if (qs.indexOf(i) >= 0) {
          c.appendChild(document.createElement("i"));
          row.classList.add("has-" + i);
        }
        cells.appendChild(c);
      });
      row.insertBefore(cells, row.firstChild);
      var said = document.createElement("span");
      said.className = "vh";
      said.textContent = ", " + (row.classList.contains("st-row--wip") ? "in progress" : year) + (qs.length ? ": " + qs.map(function (i) { return names[i]; }).join(", ") : "");
      row.querySelector(".st-label").appendChild(said);
    });

    var svg = stair.querySelector(".st-thread");
    var drawn = "";
    function band() {
      var box = stair.getBoundingClientRect();
      var pts = [];
      rows.forEach(function (row) {
        var dots = row.querySelectorAll(".st-c i");
        if (!dots.length) return;
        var x = 0, r = row.getBoundingClientRect();
        [].forEach.call(dots, function (d) { var b = d.getBoundingClientRect(); x += b.left + b.width / 2; });
        pts.push([x / dots.length - box.left, r.top + r.height / 2 - box.top]);
      });
      if (pts.length < 2) return;
      var sm = pts.map(function (p, i) {
        var s = 0, w = 0;
        for (var j = Math.max(0, i - 4); j <= Math.min(pts.length - 1, i + 4); j++) {
          var k = Math.exp(-((j - i) * (j - i)) / 8);
          s += k * pts[j][0]; w += k;
        }
        return [s / w, p[1]];
      });
      var d = "M" + sm[0][0].toFixed(1) + " " + sm[0][1].toFixed(1);
      for (var i = 0; i < sm.length - 1; i++) {
        var p0 = sm[Math.max(i - 1, 0)], p1 = sm[i], p2 = sm[i + 1], p3 = sm[Math.min(i + 2, sm.length - 1)];
        d += " C" + (p1[0] + (p2[0] - p0[0]) / 6).toFixed(1) + " " + (p1[1] + (p2[1] - p0[1]) / 6).toFixed(1) +
             " " + (p2[0] - (p3[0] - p1[0]) / 6).toFixed(1) + " " + (p2[1] - (p3[1] - p1[1]) / 6).toFixed(1) +
             " " + p2[0].toFixed(1) + " " + p2[1].toFixed(1);
      }
      if (d === drawn) return;
      drawn = d;
      svg.setAttribute("viewBox", "0 0 " + box.width.toFixed(1) + " " + box.height.toFixed(1));
      svg.innerHTML = '<path d="' + d + '"/>';
    }
    band();
    if (window.ResizeObserver) new ResizeObserver(band).observe(stair);
    else window.addEventListener("resize", band);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(band);

    var kept = -1;
    function light(q) {
      stair.classList.toggle("is-lit", q >= 0);
      heads.forEach(function (h, i) {
        h.classList.toggle("is-on", i === q);
        h.setAttribute("aria-pressed", i === q && i === kept ? "true" : "false");
      });
      rows.forEach(function (row) {
        row.classList.toggle("is-dim", q >= 0 && !row.classList.contains("has-" + q));
        [].forEach.call(row.querySelectorAll(".st-c"), function (c, i) { c.classList.toggle("is-col", i === q); });
      });
    }
    var hover = window.matchMedia("(hover: hover)").matches;
    heads.forEach(function (h, i) {
      if (hover) {
        h.addEventListener("mouseenter", function () { light(i); });
        h.addEventListener("mouseleave", function () { light(kept); });
      }
      h.addEventListener("click", function (ev) {
        ev.stopPropagation();
        kept = kept === i ? -1 : i;
        light(kept);
      });
    });
    document.addEventListener("click", function (ev) {
      if (kept >= 0 && !ev.target.closest(".st-q")) { kept = -1; light(-1); }
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && kept >= 0) { kept = -1; light(-1); }
    });
  }

  /* Publication filters: show one kind of paper, and hide the years left
     with nothing in them. */
  var filters = document.querySelectorAll(".filter");
  if (filters.length) {
    var pubs = document.querySelectorAll(".pub");
    var years = document.querySelectorAll(".year");

    function show(type) {
      for (var i = 0; i < filters.length; i++) {
        filters[i].setAttribute("aria-pressed", filters[i].getAttribute("data-type") === type ? "true" : "false");
      }
      for (var j = 0; j < pubs.length; j++) {
        pubs[j].hidden = type !== "all" && pubs[j].getAttribute("data-type") !== type;
      }
      for (var k = 0; k < years.length; k++) {
        var list = document.querySelector('.pubs[data-year="' + years[k].getAttribute("data-year") + '"]');
        years[k].hidden = !list.querySelector(".pub:not([hidden])");
      }
    }

    for (var f = 0; f < filters.length; f++) {
      filters[f].addEventListener("click", function () { show(this.getAttribute("data-type")); });
    }
  }

  /* The prints beside the bio open larger on click, in a native <dialog>:
     Esc, a click anywhere or the close button shuts it. A modified click
     (new tab) is left to the browser, and without script the link opens
     the larger photo on its own. */
  var opens = document.querySelectorAll(".print-open");
  if (opens.length && typeof HTMLDialogElement === "function") {
    var box = document.createElement("dialog");
    box.className = "lightbox";
    box.setAttribute("aria-label", "Photo");
    box.innerHTML =
      '<figure class="lightbox-print" tabindex="-1" autofocus><img alt="">' +
      '<figcaption><span class="lightbox-caption"></span><span class="lightbox-credit"></span></figcaption>' +
      '<button class="lightbox-close" type="button" aria-label="Close">\u00d7</button></figure>';
    document.body.appendChild(box);
    var big = box.querySelector("img");
    var caption = box.querySelector(".lightbox-caption");
    var credit = box.querySelector(".lightbox-credit");

    for (var o = 0; o < opens.length; o++) {
      opens[o].addEventListener("click", function (event) {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        var figure = this.closest("figure");
        var small = this.querySelector("img");
        var cap = figure.querySelector("figcaption");
        big.src = this.getAttribute("href");
        big.alt = small.alt;
        caption.textContent = cap ? cap.textContent : "";
        var who = figure.getAttribute("title") || "";
        var from = figure.getAttribute("data-source");
        credit.textContent = "";
        if (who && from) {
          var link = document.createElement("a");
          link.href = from;
          link.rel = "external noopener";
          link.textContent = who;
          credit.appendChild(link);
        } else {
          credit.textContent = who;
        }
        box.showModal();
      });
    }
    box.addEventListener("click", function (event) {
      if (!event.target.closest("a")) box.close();
    });
    box.addEventListener("close", function () { big.removeAttribute("src"); });
  }

  /* Gallery frames on /seen open in a native <dialog> at full resolution,
     with caption, date, EXIF metadata, keyboard arrows and touch swipe.
     Without script each frame is still a plain link to its full-size JPEG. */
  var gLinks = [].slice.call(document.querySelectorAll(".frame-open"));
  if (gLinks.length && typeof HTMLDialogElement === "function") {
    var gBox = document.createElement("dialog");
    gBox.className = "lightbox lightbox--gallery";
    gBox.setAttribute("aria-label", "Photograph");
    gBox.innerHTML =
      '<div class="gallery-stage">' +
        '<figure class="gallery-figure" tabindex="-1"><img alt="">' +
          '<figcaption class="gallery-bar">' +
            '<span class="gallery-caption"></span>' +
            '<span class="gallery-sub"><span class="gallery-meta"></span><span class="gallery-count"></span></span>' +
          '</figcaption>' +
        '</figure>' +
        '<button class="gallery-btn gallery-btn--prev" type="button" aria-label="Previous photograph">\u2039</button>' +
        '<button class="gallery-btn gallery-btn--next" type="button" aria-label="Next photograph">\u203a</button>' +
        '<button class="gallery-btn gallery-btn--close" type="button" aria-label="Close">\u00d7</button>' +
      '</div>';
    document.body.appendChild(gBox);

    var gStage = gBox.querySelector(".gallery-stage");
    var gFig = gBox.querySelector(".gallery-figure");
    var gImg = gBox.querySelector("img");
    var gCap = gBox.querySelector(".gallery-caption");
    var gMeta = gBox.querySelector(".gallery-meta");
    var gCount = gBox.querySelector(".gallery-count");
    var current = -1;

    function preload(idx) {
      var n = gLinks.length;
      var target = gLinks[(idx + n) % n];
      if (!target) return;
      var pre = new Image();
      pre.src = target.getAttribute("href");
    }

    function showFrame(idx) {
      var n = gLinks.length;
      current = (idx + n) % n;
      var link = gLinks[current];
      var fig = link.closest("figure");
      var thumb = link.querySelector("img");
      var cap = fig.querySelector("figcaption");
      gImg.src = link.getAttribute("href");
      gImg.alt = thumb ? thumb.alt : "";
      gCap.textContent = cap ? cap.textContent : "";
      var bits = [];
      var dt = fig.getAttribute("data-date");
      var ex = fig.getAttribute("data-exif");
      if (dt) bits.push(dt);
      if (ex) bits.push(ex);
      gMeta.textContent = bits.join(" \u00b7 ");
      gCount.textContent = (current + 1) + " / " + n;
      preload(current + 1);
      preload(current - 1);
    }

    gLinks.forEach(function (link, idx) {
      link.addEventListener("click", function (event) {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        showFrame(idx);
        if (!gBox.open) gBox.showModal();
        gFig.focus();
      });
    });

    gBox.querySelector(".gallery-btn--prev").addEventListener("click", function () { showFrame(current - 1); });
    gBox.querySelector(".gallery-btn--next").addEventListener("click", function () { showFrame(current + 1); });
    gBox.querySelector(".gallery-btn--close").addEventListener("click", function () { gBox.close(); });

    gBox.addEventListener("click", function (event) {
      if (event.target === gBox || event.target === gStage) gBox.close();
    });

    gBox.addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight") { event.preventDefault(); showFrame(current + 1); }
      else if (event.key === "ArrowLeft") { event.preventDefault(); showFrame(current - 1); }
    });

    var touchX = null;
    gStage.addEventListener("touchstart", function (event) {
      if (event.touches.length === 1) touchX = event.touches[0].clientX;
    }, { passive: true });
    gStage.addEventListener("touchend", function (event) {
      if (touchX === null || event.changedTouches.length !== 1) return;
      var dx = event.changedTouches[0].clientX - touchX;
      touchX = null;
      if (Math.abs(dx) > 42) showFrame(current + (dx < 0 ? 1 : -1));
    }, { passive: true });

    gBox.addEventListener("close", function () { gImg.removeAttribute("src"); });
  }

  /* Side notes. Where the page has a margin, each note moves beside the
     sentence that carries its number, or just under the note before it when
     the two would touch. The hidden language has no positions to measure, so
     switching languages places the notes again. */
  var asides = [].slice.call(document.querySelectorAll(".sidenotes"));
  if (asides.length) {
    var article = asides[0].closest(".article");
    var roomy = window.matchMedia("screen and (min-width: 1280px)");
    function beside() {
      var top = article.getBoundingClientRect().top;
      asides.forEach(function (aside) {
        aside.classList.toggle("is-beside", roomy.matches);
        if (!roomy.matches || !aside.getClientRects().length) return;
        var floor = 0;
        [].forEach.call(aside.querySelectorAll("li"), function (note) {
          var ref = document.getElementById(note.id.replace("note-", "ref-"));
          var y = Math.max(ref.getBoundingClientRect().top - top - 4, floor);
          note.style.top = y.toFixed(1) + "px";
          floor = y + note.offsetHeight + 20;
        });
      });
    }
    beside();
    window.addEventListener("resize", beside);
    new MutationObserver(beside).observe(root, { attributes: true, attributeFilter: ["data-lang"] });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(beside);
  }
})();
