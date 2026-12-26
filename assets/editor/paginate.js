/* Flows the newsletter body into A4 sheets for the workspace canvas.
 *
 * The markup and stylesheet are the print renderer's own. Break decisions are
 * read from the computed style (break-before / break-after / break-inside), so
 * the canvas follows the same rules as the printed PDF:
 *   - .newpage starts a new sheet; titles and bars stay with what follows;
 *   - table rows never split; table headers repeat; row-spanned dates continue;
 *   - long paragraphs continue on the next sheet (at least two lines each side);
 *   - margins at the top of a sheet after an unforced break are dropped.
 * Geometry: 595.32 x 841.92 pt sheets, body box 36 / 48.8 / 35.88 / 64 pt with
 * Qt's 840.96 pt printable page height. No dependencies; works offline.
 */
(function () {
  "use strict";
  var PT = 96 / 72;
  var BODY_H = (840.96 - 48.8 - 64) * PT;

  function style(el) { return window.getComputedStyle(el); }
  function isEl(n) { return n && n.nodeType === 1; }
  function avoidAfter(el) { return isEl(el) && style(el).breakAfter === "avoid"; }
  function avoidBefore(el) { return isEl(el) && style(el).breakBefore === "avoid"; }
  function avoidInside(el) { return isEl(el) && style(el).breakInside === "avoid"; }
  function outOfFlow(el) {
    if (!isEl(el)) return true;
    var s = style(el);
    return s.position === "absolute" || s.position === "fixed" || s.display === "none";
  }
  function isStructural(el) { return isEl(el) && /^(COLGROUP|COL|THEAD|CAPTION)$/.test(el.tagName); }
  function isReal(el) { return isEl(el) && !outOfFlow(el) && !isStructural(el); }
  function prevReal(el) {
    var p = el.previousElementSibling;
    while (p && !isReal(p)) p = p.previousElementSibling;
    return p;
  }
  function inFlowBlockChildren(el) {
    var n = 0;
    for (var c = el.firstElementChild; c; c = c.nextElementSibling) {
      if (outOfFlow(c)) continue;
      var d = style(c).display;
      if (d !== "inline" && d !== "inline-block" && d !== "contents") n++;
    }
    return n;
  }

  function Paginator(out, options) {
    this.out = out;
    this.options = options || {};
    this.sheets = [];
    this.stack = [];
    this.body = null;
    this.hasContent = false;
  }

  Paginator.prototype.newPage = function () {
    var sheet = document.createElement("div");
    sheet.className = "sheet body-sheet";
    var bg = this.options.background;
    if (bg && bg.uri) {
      var img = document.createElement("img");
      img.className = "sheet-bg ed-print-like";
      img.src = bg.uri;
      if (bg.placement && typeof bg.placement === "object") {
        img.style.cssText = "left:" + bg.placement.left + "pt;top:" + bg.placement.top + "pt;width:" +
          bg.placement.width + "pt;height:" + bg.placement.height + "pt;";
      } else {
        img.style.cssText = "left:0;top:0;width:595.32pt;height:841.92pt;object-fit:cover;";
      }
      sheet.appendChild(img);
    }
    var body = document.createElement("div");
    body.className = "page-body";
    sheet.appendChild(body);
    this.out.appendChild(sheet);
    this.sheets.push(sheet);
    this.body = body;
    this.hasContent = false;
    return body;
  };

  Paginator.prototype.limit = function () {
    return this.body.getBoundingClientRect().top + BODY_H;
  };

  Paginator.prototype.overflows = function (el) {
    var r = el.getBoundingClientRect();
    return r.bottom > this.limit() + 0.75;
  };

  Paginator.prototype.kindOf = function (el) {
    if (el.tagName === "TABLE") return "table";
    if (el.tagName === "TBODY") return "tbody";
    if (avoidInside(el)) return "atom";
    var d = style(el).display;
    if (d === "flex" || d === "grid" || d === "inline-flex") return "atom";
    if (el.tagName === "DIV" && inFlowBlockChildren(el) >= 2) return "container";
    if ((el.tagName === "P" || el.tagName === "DIV") && el.textContent.trim() && !el.querySelector("img,table,ul,ol"))
      return "para";
    return "atom";
  };

  Paginator.prototype.run = function (flow) {
    this.out.innerHTML = "";
    this.newPage();
    var sections = Array.prototype.slice.call(flow.children);
    for (var i = 0; i < sections.length; i++) {
      var sec = sections[i];
      if (sec.classList.contains("newpage") && this.hasContent) this.newPage();
      var shell = sec.cloneNode(false);
      shell.classList.remove("newpage");
      this.body.appendChild(shell);
      this.stack = [{ src: sec, dst: shell }];
      this.placeChildren(0);
      this.stack = [];
    }
    return this.finish();
  };

  Paginator.prototype.dst = function (level) { return this.stack[level].dst; };

  Paginator.prototype.placeChildren = function (level) {
    var nodes = Array.prototype.slice.call(this.stack[level].src.childNodes);
    for (var i = 0; i < nodes.length; i++) this.placeNode(nodes[i], level);
  };

  Paginator.prototype.placeNode = function (node, level) {
    if (node.nodeType === 3) {
      if (node.textContent.trim()) this.dst(level).appendChild(node);
      return;
    }
    if (!isEl(node)) return;
    if (outOfFlow(node) || isStructural(node)) { this.dst(level).appendChild(node); return; }
    var kind = this.kindOf(node);
    if (kind === "table" || kind === "tbody" || kind === "container") return this.placeContainer(node, level, kind);
    if (kind === "para") return this.placePara(node, level);
    return this.placeAtom(node, level);
  };

  Paginator.prototype.markContent = function (el) {
    if (el.getBoundingClientRect().height > 0) this.hasContent = true;
  };

  Paginator.prototype.placeAtom = function (el, level) {
    this.dst(level).appendChild(el);
    if (this.overflows(el)) this.breakBefore(el, level);
    this.markContent(el);
  };

  Paginator.prototype.placeContainer = function (el, level, kind) {
    var shell = el.cloneNode(false);
    if (kind === "table") {
      for (var c = el.firstElementChild; c; c = c.nextElementSibling)
        if (isStructural(c)) shell.appendChild(c.cloneNode(true));
    }
    if (kind === "tbody" || kind === "table") {
      var spans = el.querySelectorAll("td[rowspan]");
      for (var s = 0; s < spans.length; s++)
        if (!spans[s].hasAttribute("data-rs")) spans[s].setAttribute("data-rs", spans[s].rowSpan);
    }
    this.dst(level).appendChild(shell);
    this.stack.push({ src: el, dst: shell, kind: kind });
    var nodes = Array.prototype.slice.call(el.childNodes);
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      if (kind === "table" && isStructural(n)) continue;
      if (kind === "tbody" && isEl(n)) { this.placeAtom(n, level + 1); continue; }
      this.placeNode(n, level + 1);
    }
    this.stack.pop();
  };

  /* Long paragraphs continue on the next sheet, split at a word, keeping two lines on each side. */
  Paginator.prototype.placePara = function (el, level) {
    this.dst(level).appendChild(el);
    if (!this.overflows(el)) { this.markContent(el); return; }
    var lh = parseFloat(style(el).lineHeight);
    var rect = el.getBoundingClientRect();
    var avail = this.limit() - rect.top;
    if (!(lh > 0) || avoidInside(el)) { this.breakBefore(el, level); this.markContent(el); return; }
    var total = Math.round(rect.height / lh), fit = Math.floor((avail + 0.5) / lh);
    if (fit < 2 || total - fit < 2) { this.breakBefore(el, level); this.markContent(el); return; }
    var bounds = this.wordBounds(el);
    var lo = 0, hi = bounds.length - 1, best = -1;
    var parent = el.parentNode;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      var head = this.cut(el, bounds[mid], true);
      head.classList.add("split-head");
      parent.replaceChild(head, el);
      var ok = !this.overflows(head) && Math.round(head.getBoundingClientRect().height / lh) >= 2;
      parent.replaceChild(el, head);
      if (ok) { best = mid; lo = mid + 1; } else { hi = mid - 1; }
    }
    if (best < 0) { this.breakBefore(el, level); this.markContent(el); return; }
    var first = this.cut(el, bounds[best], true), rest = this.cut(el, bounds[best], false);
    first.classList.add("split-head");
    rest.classList.add("split-tail");
    parent.replaceChild(first, el);
    this.hasContent = true;
    parent.appendChild(rest);
    this.breakBefore(rest, level, true);
    if (this.overflows(rest)) this.placeOverflowingTail(rest, level);
  };

  Paginator.prototype.placeOverflowingTail = function (el, level) {
    // A paragraph longer than a whole sheet: split again on the new sheet.
    var parent = el.parentNode;
    parent.removeChild(el);
    var copy = el.cloneNode(true);
    copy.classList.remove("split-tail");
    copy.classList.add("split-tail");
    this.placePara(copy, level);
  };

  Paginator.prototype.wordBounds = function (el) {
    var out = [], walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), n, idx = 0;
    while ((n = walker.nextNode())) {
      var text = n.textContent, re = /\s+/g, m;
      while ((m = re.exec(text))) out.push({ node: idx, offset: m.index });
      idx++;
    }
    return out;
  };

  Paginator.prototype.cut = function (el, bound, keepHead) {
    var copy = el.cloneNode(true), walker = document.createTreeWalker(copy, NodeFilter.SHOW_TEXT, null);
    var n, idx = 0, target = null;
    while ((n = walker.nextNode())) { if (idx === bound.node) { target = n; break; } idx++; }
    var range = document.createRange();
    if (keepHead) {
      range.setStart(target, bound.offset);
      range.setEndAfter(copy.lastChild);
    } else {
      range.setStartBefore(copy.firstChild);
      range.setEnd(target, bound.offset);
    }
    range.deleteContents();
    return copy;
  };

  Paginator.prototype.contShell = function (level) {
    var src = this.stack[level].src, old = this.stack[level].dst, shell = old.cloneNode(false);
    shell.classList.add("cont");
    shell.classList.remove("newpage");
    if (src.tagName === "TABLE")
      for (var c = old.firstElementChild; c; c = c.nextElementSibling)
        if (isStructural(c)) shell.appendChild(c.cloneNode(true));
    return shell;
  };

  function trimTop(el) {
    while (isEl(el)) {
      el.style.marginTop = "0";
      var child = el.firstElementChild;
      while (child && !isReal(child)) child = child.nextElementSibling;
      if (!child || el.tagName === "TABLE" || el.tagName === "TBODY") break;
      el = child;
    }
  }

  /* Move `el` (already appended at `level`) and the siblings that must stay with it to a new sheet. */
  Paginator.prototype.breakBefore = function (el, level, split) {
    var dst = el.parentNode, moving = [el], cur = el;
    if (!split) {
      while (true) {
        var prev = prevReal(cur);
        if (!prev) break;
        if (avoidBefore(cur) || avoidAfter(prev) || avoidInside(dst)) { moving.unshift(prev); cur = prev; }
        else break;
      }
    }
    if (!prevReal(moving[0])) {
      if (level > 0) return this.breakBefore(this.stack[level].dst, level - 1);
      var section = this.stack[0].dst;
      if (section === this.body.firstElementChild || !this.hasEarlierContent(section)) return; // nothing to gain
      this.newPage();
      this.body.appendChild(section);
      trimTop(section);
      this.hasContent = true;
      return;
    }
    var oldBody = this.stack[level].src.tagName === "TBODY" ? this.stack[level].dst : null;
    this.newPage();
    var parent = this.body;
    for (var i = 0; i <= level; i++) {
      var sh = this.contShell(i);
      parent.appendChild(sh);
      this.stack[i].dst = sh;
      parent = sh;
    }
    for (var m = 0; m < moving.length; m++) parent.appendChild(moving[m]);
    if (oldBody) continueRowspans(oldBody, parent);
    trimTop(moving[0]);
    this.hasContent = true;
  };

  Paginator.prototype.hasEarlierContent = function (section) {
    for (var p = section.previousElementSibling; p; p = p.previousElementSibling)
      if (p.getBoundingClientRect().height > 0) return true;
    return false;
  };

  /* A date cell spanning rows that moved to the next sheet continues there, as in print. */
  function continueRowspans(oldBody, newBody) {
    var rows = Array.prototype.slice.call(oldBody.rows);
    for (var r = 0; r < rows.length; r++) {
      var cells = rows[r].querySelectorAll("td[rowspan]");
      for (var c = 0; c < cells.length; c++) {
        var cell = cells[c], span = cell.rowSpan, available = rows.length - r;
        if (span > available) {
          cell.rowSpan = available;
          var first = newBody.rows[0];
          if (!first) continue;
          var clone = cell.cloneNode(true);
          clone.rowSpan = span - available;
          clone.classList.add("ed-continued");
          first.insertBefore(clone, first.firstChild);
        }
      }
    }
  }

  Paginator.prototype.finish = function () {
    var total = this.sheets.length;
    for (var i = 0; i < total; i++) {
      var footer = document.createElement("span");
      footer.className = "sheet-footer";
      footer.textContent = "PAGE " + (i + 2);  // the cover is page 1
      this.sheets[i].appendChild(footer);
      this.sheets[i].setAttribute("data-page", i + 2);
    }
    if (total && !this.sheets[total - 1].querySelector(".page-body").textContent.trim() &&
        !this.sheets[total - 1].querySelector(".page-body img")) {
      this.out.removeChild(this.sheets[total - 1]);
      this.sheets.pop();
    }
    return this.sheets.length;
  };

  window.KoinoniaPaginate = function (flow, out, options) {
    return new Paginator(out, options).run(flow);
  };
})();
