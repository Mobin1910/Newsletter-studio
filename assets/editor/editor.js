/* Newsletter Studio workspace canvas: in-place editing on the rendered issue.
 *
 * The page never writes files or reaches the network. Every change is sent to
 * the application through the local Qt WebChannel bridge as an intent; the
 * application validates and saves it (audited) and sends back the re-rendered
 * issue. Editor controls are separate elements (class ed-only) that the print
 * path never creates.
 */
(function () {
  "use strict";
  var PT = 96 / 72, PW = 595.32, PH = 841.92;
  var bridge = null, payload = null, originals = {}, editing = null, draftTimer = null, lastDraft = "";
  var trackList = [], activeId = "", hoverRec = null, hoverSlot = null, popover = null, renderToken = 0;

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function svg(name) { return (window.ED_ICONS || {})[name] || ""; }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function call(name) {
    var args = Array.prototype.slice.call(arguments, 1), cb = null;
    if (args.length && typeof args[args.length - 1] === "function") cb = args.pop();
    if (!bridge) return;
    args.push(function (result) { if (result) { if (cb) cb(result); else toast(result); } else if (cb) cb(""); });
    bridge[name].apply(bridge, args);
  }
  function toast(text, kind) {
    var t = $("#ed-toast") || document.body.appendChild(el("div", "ed-only", ""));
    t.id = "ed-toast";
    t.className = "ed-only" + (kind === "ok" ? " ok" : "");
    void t.offsetWidth;
    t.classList.add("show");
    t.textContent = text;
    t.style.display = "block";
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.style.display = "none"; }, kind === "ok" ? 1800 : 6000);
  }

  // ------------------------------------------------------------------ rendering
  function render(data) {
    var keepScroll = window.scrollY;
    payload = data;
    selectSlot(null);
    $("#doc-css").textContent = data.css;
    closePopover();
    hideTools();
    // Lay the new pages out off-screen (at 100%: zoom must never change line breaks) and swap them in
    // only when they are complete, so an edit never flashes an empty canvas.
    var wrap = $("#stage-wrap");
    if (!wrap) { wrap = el("div", ""); wrap.id = "stage-wrap"; document.body.appendChild(wrap); }
    wrap.innerHTML = "";
    var stage = el("div", "pages-stage");
    wrap.appendChild(stage);
    stage.appendChild(buildCover(data));
    var flow = $("#flow");
    flow.innerHTML = data.flow;
    originals = {};
    $$("[data-f]", flow).forEach(function (n) {
      var key = n.getAttribute("data-f");
      if (!(key in originals)) originals[key] = { html: n.innerHTML, text: n.innerText };
    });
    var bodies = el("div", "");
    bodies.id = "body-pages";
    stage.appendChild(bodies);
    void flow.offsetHeight;  // lay out once so every typeface in use starts loading
    var token = ++renderToken;
    whenLoaded(flow, stage).then(function () {
      if (token !== renderToken) return;  // a newer update arrived meanwhile
      var count = window.KoinoniaPaginate(flow, bodies, { background: data.background });
      flow.innerHTML = "";
      var pages = $("#pages");
      pages.replaceChildren.apply(pages, Array.prototype.slice.call(stage.childNodes));
      wrap.innerHTML = "";
      afterPaginate(data, count, keepScroll);
    });
  }

  function whenLoaded(root, stage) {
    var waits = [document.fonts ? document.fonts.ready : Promise.resolve()];
    $$("img", root).concat($$("img", stage)).forEach(function (img) {
      if (!img.complete) waits.push(new Promise(function (ok) { img.onload = img.onerror = ok; }));
    });
    return Promise.all(waits).then(function () { return document.fonts ? document.fonts.ready : null; });
  }

  var zoom = 1;
  function applyZoom() {
    var pages = $("#pages"), wrap = $("#zoomwrap");
    pages.style.transform = zoom === 1 ? "none" : "scale(" + zoom + ")";
    wrap.style.width = (pages.offsetWidth * zoom) + "px";
    wrap.style.height = (pages.offsetHeight * zoom) + "px";
  }

  function afterPaginate(data, count, keepScroll) {
    applyZoom();
    applyWarnings();
    document.body.classList.toggle("ed-reduce", !!data.reduce_motion);
    if (data.just_placed) {
      var placed = data.just_placed.split("/")[0] === "app_qr" ? $$("#pages img[data-slot^='app_qr/']").pop()
        : (document.querySelector("#pages img[data-slot='" + data.just_placed + "']") ||
           (data.just_placed === "cover" ? document.querySelector("#pages .cover-sheet .art") : null));
      if (placed) { placed.classList.add("ed-arrived"); setTimeout(function () { placed.classList.remove("ed-arrived"); }, 900); }
    }
    trackList = $$("#pages [data-section], #pages [data-anchor], #pages .cover-sheet");
    var pageMap = {cover: 1};
    $$("#pages .sheet").forEach(function (sheet, i) {
      $$("[data-section], [data-anchor]", sheet).forEach(function (n) {
        var id = n.getAttribute("data-anchor") || n.getAttribute("data-section");
        if (!(id in pageMap)) pageMap[id] = i + 1;
      });
    });
    if (bridge) bridge.pageMap(JSON.stringify(pageMap));
    window.scrollTo(0, keepScroll);
    onScroll();
    if (bridge) bridge.rendered(String(count + 1));
  }

  function buildCover(data) {
    var sheet = el("div", "sheet cover-sheet");
    sheet.setAttribute("data-cover", "1");
    sheet.innerHTML = data.cover;
    var info = data.cover_info || {};
    if (!info.has_art) {
      // two equal ways to supply the artwork: prepare it in ChatGPT, or upload a picture you already have
      var choice = el("div", "ed-only ed-cover-choice");
      choice.innerHTML =
        "<section class='ed-choice ed-choice-prompt'>" + promptCard(false) + "</section>" +
        "<div class='ed-choice-or'><span>or</span></div>" +
        "<section class='ed-choice ed-cover-drop' data-drop-slot='cover'>" +
        "<div class='ed-cover-drop-inner'>" + svg("upload-simple") + "<h3>Upload artwork</h3>" +
        "<p>Drop the picture for this quarter here, or choose it from your computer.</p>" +
        "<div class='ed-choice-actions'><button type='button' class='ed-btn ed-primary' data-act='slot-add' " +
        "data-slot='cover'>Browse…</button></div>" +
        "<small>Portrait image, at least 1241 × 1754 pixels for sharp printing. The title, seal and contact " +
        "details are added by Newsletter Studio.</small></div></section>";
      sheet.appendChild(choice);
    } else {
      var bar = el("div", "ed-only ed-cover-tools");
      var pct = Math.round((info.crop.scale || 1) * 100);
      bar.innerHTML = "<span class='ed-hint'>Drag to position</span>" +
        "<label>Zoom <input type='range' min='100' max='400' step='5' value='" + pct + "' id='ed-zoom'></label>" +
        "<label title='A gentle darkening behind the lower text, for artwork that is too light there. " +
        "The artwork itself is never changed.'><input type='checkbox' id='ed-overlay'" +
        (info.overlay === "subtle" ? " checked" : "") + "> Readability overlay</label>" +
        "<button type='button' class='ed-btn' data-act='crop-reset'>" + svg("frame-corners") + "Reset</button>" +
        "<button type='button' class='ed-btn' data-act='prompt-preview' title='The prompt for creating cover " +
        "artwork in ChatGPT'>" + svg("chat-text") + "ChatGPT prompt</button>" +
        "<button type='button' class='ed-btn' data-act='slot-add' data-slot='cover'>" + svg("upload-simple") + "Replace…</button>" +
        "<button type='button' class='ed-btn' data-act='slot-remove' data-slot='cover'>" + svg("trash") + "Remove</button>";
      sheet.appendChild(bar);
      var warn = (data.warnings || {}).cover || [];
      if (warn.length) {
        var w = el("div", "ed-only ed-cover-warn");
        w.innerHTML = svg("warning-circle") + "<span></span>";
        w.lastChild.textContent = warn.join(" ");
        sheet.appendChild(w);
      }
      setTimeout(function () { setupCrop(sheet, info); }, 0);
    }
    return sheet;
  }

  function applyWarnings() {
    var warnings = payload.warnings || {};
    $$("#pages img[data-slot]").forEach(function (img) {
      var list = warnings[img.getAttribute("data-slot")] || [];
      img.classList.toggle("ed-has-warning", list.length > 0);
    });
  }

  // ------------------------------------------------------------------ cover position and zoom
  function geometry(info, crop) {
    var w = info.width_px, h = info.height_px, s = Math.min(Math.max(crop.scale, 1), 4);
    var scale = Math.max(PW / w, PH / h) * s, W = w * scale, H = h * scale;
    var ox = Math.min(Math.max(crop.offset_x, -1), 1), oy = Math.min(Math.max(crop.offset_y, -1), 1);
    return { left: (PW - W) / 2 - ox * (W - PW) / 2, top: (PH - H) / 2 - oy * (H - PH) / 2, W: W, H: H };
  }
  function setupCrop(sheet, info) {
    var art = $(".art", sheet);
    if (!art || !info.width_px) return;
    var crop = { scale: info.crop.scale, offset_x: info.crop.offset_x, offset_y: info.crop.offset_y };
    function apply() {
      var g = geometry(info, crop);
      art.style.left = g.left + "pt"; art.style.top = g.top + "pt";
      art.style.width = g.W + "pt"; art.style.height = g.H + "pt";
    }
    function commit() { call("cropCover", JSON.stringify(crop)); }
    var page = $(".page", sheet), drag = null;
    page.addEventListener("mousedown", function (ev) {
      if (ev.button !== 0 || ev.target.closest(".ed-only, .seal")) return;
      ev.preventDefault();
      var g = geometry(info, crop);
      drag = { x: ev.clientX, y: ev.clientY, crop: { scale: crop.scale, offset_x: crop.offset_x, offset_y: crop.offset_y }, g: g };
      page.classList.add("ed-dragging");
    });
    window.addEventListener("mousemove", function (ev) {
      if (!drag) return;
      var zoom = sheet.getBoundingClientRect().width / (PW * PT);
      var dx = (ev.clientX - drag.x) / PT / zoom, dy = (ev.clientY - drag.y) / PT / zoom;
      var g = drag.g;
      crop.offset_x = g.W > PW ? Math.min(Math.max(drag.crop.offset_x - 2 * dx / (g.W - PW), -1), 1) : 0;
      crop.offset_y = g.H > PH ? Math.min(Math.max(drag.crop.offset_y - 2 * dy / (g.H - PH), -1), 1) : 0;
      apply();
    });
    window.addEventListener("mouseup", function () {
      if (!drag) return;
      drag = null;
      page.classList.remove("ed-dragging");
      commit();
    });
    var zoom = $("#ed-zoom", sheet);
    if (zoom) {
      zoom.addEventListener("input", function () { crop.scale = zoom.value / 100; apply(); });
      zoom.addEventListener("change", commit);
    }
    var overlay = $("#ed-overlay", sheet);
    if (overlay) overlay.addEventListener("change", function (ev) {
      ev.stopPropagation();
      call("setCoverOverlay", overlay.checked ? "subtle" : "none");
    });
    var reset = $("[data-act=crop-reset]", sheet);
    if (reset) reset.addEventListener("click", function (ev) {
      ev.stopPropagation();
      crop = { scale: 1, offset_x: 0, offset_y: 0 };
      apply(); commit();
    });
  }

  // ------------------------------------------------------------------ in-place text editing
  function fieldParts(path) { return $$("#pages [data-f='" + path.replace(/'/g, "\\'") + "']"); }

  function startEdit(node) {
    if (editing && editing.node === node) return;
    if (editing) finishEdit(true);
    closePopover();
    var path = node.getAttribute("data-f"), kind = node.getAttribute("data-k") || "text";
    var parts = fieldParts(path);
    if (parts.length > 1) {  // a paragraph continued on the next sheet is edited as one
      node = parts[0];
      node.innerHTML = originals[path] ? originals[path].html : node.innerHTML;
      node.classList.remove("split-head");
      for (var i = 1; i < parts.length; i++) parts[i].style.display = "none";
    }
    var start = kind === "rich" ? node.innerHTML : node.innerText;
    node.setAttribute("contenteditable", kind === "rich" ? "true" : "plaintext-only");
    node.setAttribute("spellcheck", "false");
    node.classList.add("ed-editing");
    editing = { node: node, path: path, kind: kind, start: start, split: parts.length > 1 };
    lastDraft = start;
    if (bridge) bridge.editing("1");
    if (kind === "rich") showFormatBar(node);
    clearInterval(draftTimer);
    draftTimer = setInterval(function () {
      if (!editing) return;
      var v = currentValue();
      if (v !== lastDraft) { lastDraft = v; call("draft", editing.path, editing.kind, v); }
    }, 1500);
  }

  function currentValue() {
    if (!editing) return "";
    return editing.kind === "rich" ? editing.node.innerHTML : editing.node.innerText.replace(/\n$/, "");
  }

  function endEdit() {
    if (!editing) return;
    editing.node.removeAttribute("contenteditable");
    if (window.getSelection) window.getSelection().removeAllRanges();
    editing.node.classList.remove("ed-editing");
    editing = null;
    clearInterval(draftTimer);
    hideFormatBar();
    if (bridge) bridge.editing("0");
  }

  function finishEdit(save) {
    if (!editing) return;
    var e = editing, value = currentValue();
    if (!save) {
      if (e.kind === "rich") e.node.innerHTML = e.start; else e.node.innerText = e.start;
      var restore = e.split;
      endEdit();
      call("draft", e.path, e.kind, "");
      if (restore && bridge) bridge.refresh();
      return;
    }
    endEdit();
    if (value === e.start) { call("draft", e.path, e.kind, ""); if (e.split && bridge) bridge.refresh(); return; }
    call("commit", e.path, e.kind, value, function (err) { if (err) toast(err); });
  }

  function caretAtStart(node) {
    var sel = window.getSelection();
    if (!sel.rangeCount || !sel.isCollapsed) return false;
    var r = sel.getRangeAt(0).cloneRange();
    r.setStart(node, 0);
    return r.toString().length === 0 && !r.cloneContents().querySelector("img");
  }

  function splitAtCaret(node) {
    var sel = window.getSelection();
    if (!sel.rangeCount) return null;
    var r = sel.getRangeAt(0);
    r.deleteContents();
    var tail = document.createRange();
    tail.setStart(r.startContainer, r.startOffset);
    tail.setEndAfter(node.lastChild || node);
    var holder = document.createElement("div");
    holder.appendChild(tail.extractContents());
    return [node.innerHTML, holder.innerHTML];
  }

  function onKey(ev) {
    if (!editing) {
      if (ev.key === "Escape") closePopover();
      return;
    }
    var e = editing, mod = ev.ctrlKey || ev.metaKey;
    if (ev.key === "Escape") { ev.preventDefault(); finishEdit(false); return; }
    if (ev.key === "Tab") { ev.preventDefault(); var next = nextField(e.node, ev.shiftKey); finishEdit(true);
      if (next) setTimeout(function () { var n = fieldParts(next)[0]; if (n) { startEdit(n); n.focus(); } }, 350);
      return; }
    if (e.kind !== "rich") {
      if (ev.key === "Enter" && (e.kind === "text" || mod)) { ev.preventDefault(); finishEdit(true); }
      if (mod && /^[biu]$/i.test(ev.key)) ev.preventDefault();  // no formatting in plain fields
      return;
    }
    var isPara = /^vicar_message\/paragraphs\/\d+$/.test(e.path);
    if (ev.key === "Enter" && !ev.shiftKey) {
      var sel = window.getSelection();
      var inList = sel.rangeCount && sel.getRangeAt(0).startContainer.parentElement &&
        sel.getRangeAt(0).startContainer.parentElement.closest("li");
      if (inList) return;
      ev.preventDefault();
      if (!isPara) { document.execCommand("insertLineBreak"); return; }
      var parts = splitAtCaret(e.node);
      if (!parts) return;
      var path = e.path;
      endEdit();
      call("splitParagraph", path, JSON.stringify(parts), function (err) { if (err) toast(err); });
      return;
    }
    if (ev.key === "Enter" && ev.shiftKey) { ev.preventDefault(); document.execCommand("insertLineBreak"); return; }
    if (ev.key === "Backspace" && isPara && !/\/0$/.test(e.path) && caretAtStart(e.node)) {
      ev.preventDefault();
      var html = e.node.innerHTML, p = e.path;
      endEdit();
      call("mergeParagraph", p, html, function (err) { if (err) toast(err); });
      return;
    }
    if (mod && /^[biu]$/i.test(ev.key)) {
      ev.preventDefault();
      document.execCommand({ b: "bold", i: "italic", u: "underline" }[ev.key.toLowerCase()]);
    }
  }

  function nextField(node, back) {
    var all = $$("#pages [data-f]").filter(function (n) { return n.offsetParent !== null; });
    var paths = [];
    all.forEach(function (n) { var p = n.getAttribute("data-f"); if (paths.indexOf(p) < 0) paths.push(p); });
    var i = paths.indexOf(node.getAttribute("data-f"));
    return paths[i + (back ? -1 : 1)] || null;
  }

  function onPaste(ev) {
    if (!editing) return;
    ev.preventDefault();  // only plain text is accepted: no outside fonts, colours or styles
    var text = (ev.clipboardData || window.clipboardData).getData("text/plain");
    document.execCommand("insertText", false, editing.kind === "text" ? text.replace(/\s+/g, " ") : text);
  }

  // ------------------------------------------------------------------ format bar (rich text)
  function showFormatBar(node) {
    var bar = $("#ed-fmt");
    if (!bar) {
      bar = el("div", "ed-only");
      bar.id = "ed-fmt";
      var items = [["bold", "text-b", "Bold  (Ctrl+B)"], ["italic", "text-italic", "Italic  (Ctrl+I)"],
        ["underline", "text-underline", "Underline  (Ctrl+U)"], ["|"],
        ["left", "text-align-left", "Align left"], ["center", "text-align-center", "Centre"],
        ["right", "text-align-right", "Align right"], ["justify", "text-align-justify", "Justify — the template's default"],
        ["|"], ["list", "list-bullets", "Bulleted list (one item per line)"], ["link", "link-simple", "Link"], ["|"],
        ["help", "paragraph", "Enter: new paragraph  ·  Shift+Enter: line break  ·  Esc: cancel"]];
      items.forEach(function (it) {
        if (it[0] === "|") { bar.appendChild(el("span", "sep")); return; }
        var b = el("button", "ed-fmt-" + it[0]);
        b.innerHTML = svg(it[1]);
        b.type = "button"; b.title = it[2]; b.setAttribute("data-fmt", it[0]); b.setAttribute("aria-label", it[2]);
        bar.appendChild(b);
      });
      bar.addEventListener("mousedown", function (ev) { ev.preventDefault(); });
      bar.addEventListener("click", function (ev) {
        var b = ev.target.closest("[data-fmt]");
        if (!b || !editing) return;
        format(b.getAttribute("data-fmt"));
      });
      document.body.appendChild(bar);
    }
    var align = /^vicar_message\/(paragraphs\/\d+|closing)$/.test(editing.path);
    $$("[data-fmt=left],[data-fmt=center],[data-fmt=right],[data-fmt=justify],[data-fmt=list]", bar)
      .forEach(function (b) { b.disabled = !align; });
    bar.style.display = "flex";
    placeFormatBar();
  }

  /* Above the selected text (or the caret), centred, kept inside the window; below it when there is no room. */
  function placeFormatBar() {
    var bar = $("#ed-fmt");
    if (!bar || !editing || bar.style.display === "none") return;
    var sel = window.getSelection(), r = null;
    if (sel.rangeCount && editing.node.contains(sel.getRangeAt(0).commonAncestorContainer)) {
      var rects = sel.getRangeAt(0).getClientRects();
      r = rects.length ? rects[0] : sel.getRangeAt(0).getBoundingClientRect();
      if (r && !r.width && !r.height) r = null;
    }
    r = r || editing.node.getBoundingClientRect();
    var w = bar.offsetWidth, h = bar.offsetHeight;
    var left = Math.min(Math.max(8, r.left + (r.width || 0) / 2 - w / 2), window.innerWidth - w - 8);
    var top = r.top - h - 10;
    if (top < 8) top = r.bottom + 10;
    bar.style.left = (window.scrollX + left) + "px";
    bar.style.top = (window.scrollY + top) + "px";
  }
  function hideFormatBar() { var b = $("#ed-fmt"); if (b) b.style.display = "none"; }

  function format(what) {
    var e = editing;
    if (what === "bold" || what === "italic" || what === "underline") { document.execCommand(what); return; }
    if (what === "help") { toast("Enter starts a new paragraph, Shift+Enter a line break. Esc cancels.", "ok"); return; }
    if (what === "link") {
      var url = window.prompt("Link address (https://… or mailto:…)", "https://");
      if (!url) return;
      if (!/^(https?:\/\/|mailto:)\S+$/i.test(url)) { toast("Use an address starting with https://, http:// or mailto:"); return; }
      document.execCommand("createLink", false, url);
      return;
    }
    if (what === "list") {
      var html = e.node.innerHTML, list = /^\s*<ul>/i.test(html);
      if (list) {
        html = html.replace(/^\s*<ul>|<\/ul>\s*$/gi, "").replace(/<\/li>\s*<li>/gi, "<br>").replace(/<\/?li>/gi, "");
      } else {
        html = "<ul><li>" + html.split(/<br\s*\/?>/i).filter(function (s) { return s.trim(); }).join("</li><li>") + "</li></ul>";
      }
      e.node.innerHTML = html;
      return;
    }
    var path = e.path;
    finishEdit(true);
    setTimeout(function () { call("align", path, what); }, 50);
  }

  // ------------------------------------------------------------------ record tools and record editor
  function recPath(node) { return node.getAttribute("data-rec"); }
  function isListRecord(path) { return /\/\d+$/.test(path); }

  function showRowTools(rec) {
    var tools = $("#ed-rowtools");
    if (!tools) {
      tools = el("div", "ed-only");
      tools.id = "ed-rowtools";
      [["edit", "pencil-simple", "Edit this entry"], ["add_after", "plus", "Add an entry below"],
        ["move_up", "arrow-up", "Move up"], ["move_down", "arrow-down", "Move down"],
        ["delete", "trash", "Remove this entry"]].forEach(function (t) {
        var b = el("button", ""); b.innerHTML = svg(t[1]); b.type = "button"; b.title = t[2]; b.setAttribute("data-row", t[0]);
        tools.appendChild(b);
      });
      tools.addEventListener("click", function (ev) {
        var b = ev.target.closest("[data-row]");
        if (!b || !tools._rec) return;
        var path = recPath(tools._rec), action = b.getAttribute("data-row");
        if (action === "edit") { openRecord(path, tools._rec, "update"); return; }
        if (action === "add_after") { openRecord(path, tools._rec, "add_after", true); return; }
        if (action === "delete" && !window.confirm("Remove this entry from the newsletter?")) return;
        call("recordAction", path, action, "{}", function (err) { if (err) toast(err); });
      });
      document.body.appendChild(tools);
    }
    tools._rec = rec;
    var path = recPath(rec), list = isListRecord(path);
    $$("[data-row]", tools).forEach(function (b) { b.style.display = (b.getAttribute("data-row") === "edit" || list) ? "" : "none"; });
    var r = rec.getBoundingClientRect(), sheet = rec.closest(".sheet").getBoundingClientRect();
    tools.style.display = "flex";
    tools.style.left = (window.scrollX + sheet.left - tools.offsetWidth - 6) + "px";
    tools.style.top = (window.scrollY + r.top) + "px";
    if (sheet.left - tools.offsetWidth - 6 < 0) tools.style.left = (window.scrollX + sheet.left + 2) + "px";
  }
  function hideTools() {
    var t = $("#ed-rowtools"); if (t) t.style.display = "none";
    var s = $("#ed-slotbar"); if (s) s.style.display = "none";
  }

  function closePopover() { if (popover) { popover.remove(); popover = null; } }

  function openRecord(path, anchor, action, blank) {
    closePopover();
    var formPath = action === "add_after" || action === "add" ? path : path;
    call("recordForm", formPath, function (json) {
      var data;
      try { data = JSON.parse(json); } catch (err) { toast(json); return; }
      if (data.error) { toast(data.error); return; }
      var pop = el("div", "ed-only");
      pop.id = "ed-pop";
      pop.appendChild(el("div", "ed-pop-title", (blank ? "New entry · " : "") + data.title));
      if (data.note) pop.appendChild(el("div", "ed-pop-note", data.note));
      var form = el("form", "");
      data.fields.forEach(function (f) {
        var key = f[0], label = f[1], type = f[2];
        var row = el("label", "ed-field");
        row.appendChild(el("span", "", label));
        var multi = /multiline|paragraphs|list/.test(type);
        var input = el(multi ? "textarea" : "input", "");
        input.name = key;
        input.value = blank ? "" : (data.values[key] == null ? "" : String(data.values[key]));
        if (multi) input.rows = type === "paragraphs" ? 10 : 3;
        if (type === "month") input.placeholder = "e.g. January";
        if (type === "day_of_month") input.placeholder = "e.g. 14";
        row.appendChild(input);
        form.appendChild(row);
      });
      var err = el("div", "ed-pop-error", "");
      form.appendChild(err);
      var actions = el("div", "ed-pop-actions");
      var save = el("button", "ed-btn ed-primary", "Save"); save.type = "submit";
      var cancel = el("button", "ed-btn", "Cancel"); cancel.type = "button";
      cancel.addEventListener("click", closePopover);
      actions.appendChild(cancel); actions.appendChild(save);
      form.appendChild(actions);
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        var values = {};
        $$("input,textarea", form).forEach(function (i) { values[i.name] = i.value; });
        call("recordAction", path, action, JSON.stringify(values), function (msg) {
          if (msg) { err.textContent = msg; return; }
          closePopover();
        });
      });
      form.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") { ev.preventDefault(); closePopover(); }
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); form.requestSubmit(); }
      });
      pop.appendChild(form);
      document.body.appendChild(pop);
      popover = pop;
      var r = anchor ? anchor.getBoundingClientRect() : { right: window.innerWidth / 2, top: 80, left: 0 };
      var sheet = anchor && anchor.closest(".sheet") ? anchor.closest(".sheet").getBoundingClientRect() : r;
      var left = sheet.right + 12;  // beside the page when there is room, otherwise over its right edge
      if (left + pop.offsetWidth > window.innerWidth - 12) left = Math.max(12, window.innerWidth - pop.offsetWidth - 12);
      var top = Math.min(Math.max(12, r.top), window.innerHeight - pop.offsetHeight - 12);
      pop.style.left = left + "px";
      pop.style.top = Math.max(12, top) + "px";
      var first = $("input,textarea", pop);
      if (first) first.focus();
    });
  }

  // ------------------------------------------------------------------ ChatGPT prompt for the artwork
  var STEPS = ["Open ChatGPT.", "Start a new conversation and paste the copied prompt.",
               "Answer the questions about the quarterly theme and Bible passage.", "Save the generated image.",
               "Return to Newsletter Studio and upload it."];

  function promptCard(copied) {
    if (copied) {
      return svg("check-circle") + "<h3>Prompt copied</h3>" +
        "<p>The image is created in ChatGPT, not in Newsletter Studio.</p><ol class='ed-steps'>" +
        STEPS.map(function (s) { return "<li>" + s + "</li>"; }).join("") + "</ol>" +
        "<div class='ed-choice-actions'><button type='button' class='ed-btn' data-act='prompt-copy'>" +
        svg("copy") + "Copy again</button><button type='button' class='ed-btn ed-link' " +
        "data-act='prompt-preview'>Preview prompt</button></div>";
    }
    return svg("chat-text") + "<h3>Create your cover artwork</h3>" +
      "<p>Generate a cover image inspired by your quarterly theme and Bible reference. We’ve prepared a " +
      "prompt that guides ChatGPT to create artwork suited to your newsletter layout.</p>" +
      "<div class='ed-choice-actions'><button type='button' class='ed-btn ed-primary' data-act='prompt-copy'>" +
      svg("copy") + "Copy ChatGPT prompt</button><button type='button' class='ed-btn ed-link' " +
      "data-act='prompt-preview'>Preview prompt</button></div>" +
      "<small>Works in a standard ChatGPT conversation. Image generation availability depends on your " +
      "ChatGPT account.</small>";
  }

  function promptCopied() {
    var card = $("#pages .ed-choice-prompt");
    if (card) card.innerHTML = promptCard(true);
    toast("Prompt copied. Paste it into ChatGPT to create your artwork.", "ok");
  }

  function copyPrompt() {
    call("copyArtworkPrompt", function (result) {
      var r = {};
      try { r = JSON.parse(result || "{}"); } catch (e) { r = {}; }
      if (r.ok) promptCopied();  // only after the clipboard really holds the prompt
    });
  }

  // ------------------------------------------------------------------ upload slots
  function showSlotBar(img) {
    var bar = $("#ed-slotbar");
    if (!bar) {
      bar = el("div", "ed-only");
      bar.id = "ed-slotbar";
      bar.addEventListener("click", function (ev) {
        var b = ev.target.closest("[data-sl]");
        if (!b || !bar._slot) return;
        var act = b.getAttribute("data-sl");
        if (act === "replace") call("browseSlot", bar._slot, "");
        if (act === "remove" && window.confirm("Remove this image from the newsletter?")) call("removeSlot", bar._slot);
        if (act === "warn") toast(b.title);
      });
      document.body.appendChild(bar);
    }
    var slot = img.getAttribute("data-slot"), warnings = (payload.warnings || {})[slot] || [];
    var label = ((payload.slots || {})[slot.split("/")[0]] || {}).label || "Image";
    var warnLabel = warnings.length ? (/resolution/i.test(warnings[0]) ? "Low resolution" : "Check image") : "";
    bar.innerHTML = "<span class='ed-slot-label'>" + label + "</span>" +
      "<button type='button' data-sl='replace'>" + svg("upload-simple") + "Replace…</button>" +
      "<button type='button' data-sl='remove'>" + svg("trash") + "Remove</button>" +
      (warnings.length ? "<button type='button' class='warn' data-sl='warn'>" + svg("warning-circle") + warnLabel + "</button>" : "");
    var w = $("[data-sl=warn]", bar);
    if (w) w.title = warnings.join(" ");
    bar._slot = slot;
    var r = img.getBoundingClientRect();
    bar.style.display = "flex";
    var top = r.top - bar.offsetHeight - 8;
    bar.style.left = (window.scrollX + Math.max(8, Math.min(r.left, window.innerWidth - bar.offsetWidth - 8))) + "px";
    bar.style.top = (window.scrollY + (top < 8 ? r.top + 8 : top)) + "px";
  }

  function selectSlot(img) {
    $$("#pages img.ed-selected").forEach(function (n) { if (n !== img) n.classList.remove("ed-selected"); });
    if (!img) { var s = $("#ed-slotbar"); if (s) s.style.display = "none"; return; }
    img.classList.add("ed-selected");
    showSlotBar(img);
  }

  function dropTarget(node) {
    if (!node || !node.closest) return null;
    var t = node.closest("[data-slot], [data-drop-slot], [data-act=slot-add]");
    if (!t) return null;
    var slot = t.getAttribute("data-slot") || t.getAttribute("data-drop-slot");
    if (t.getAttribute("data-act") === "slot-add") slot = t.getAttribute("data-slot");
    return { node: t, slot: slot, label: t.getAttribute("data-label") || "" };
  }
  function onDragOver(ev) {
    ev.preventDefault();  // never let a dropped file replace the page
    var t = dropTarget(ev.target);
    $$(".ed-drop").forEach(function (n) { if (!t || n !== t.node) n.classList.remove("ed-drop"); });
    if (t) { t.node.classList.add("ed-drop"); ev.dataTransfer.dropEffect = "copy"; }
    else ev.dataTransfer.dropEffect = "none";
  }
  function onDrop(ev) {
    ev.preventDefault();
    $$(".ed-drop").forEach(function (n) { n.classList.remove("ed-drop"); });
    var t = dropTarget(ev.target);
    if (!t) { toast("Drop images on a picture, a QR code or an upload button on the page."); return; }
    var file = ev.dataTransfer.files && ev.dataTransfer.files[0];
    if (!file) return;
    if (!/^image\//.test(file.type) && !/\.(png|jpe?g|webp|bmp)$/i.test(file.name)) {
      toast(file.name + " is not an image. Use PNG, JPEG, WebP or BMP.");
      return;
    }
    var reader = new FileReader();
    reader.onload = function () {
      var b64 = String(reader.result).split(",")[1] || "";
      toast("Adding " + file.name + "…", "ok");
      call("uploadSlot", t.slot, t.label, file.name, b64, function (msg) { if (msg) toast(msg); });
    };
    reader.readAsDataURL(file);
  }

  // ------------------------------------------------------------------ navigation and scroll tracking
  function onScroll() {
    if (!trackList.length) return;
    var current = "cover";
    for (var i = 0; i < trackList.length; i++) {
      var n = trackList[i], top = n.getBoundingClientRect().top;
      if (top > window.innerHeight * 0.35) break;
      if (n.classList.contains("cover-sheet")) current = "cover";
      else current = n.getAttribute("data-anchor") || n.getAttribute("data-section");
    }
    if (current !== activeId) {
      activeId = current;
      if (bridge) bridge.activeSection(current);
    }
  }

  window.ED = {
    promptCopied: promptCopied,
    scrollTo: function (id) {
      var target = id === "cover" ? $("#pages .cover-sheet")
        : $("#pages [data-anchor='" + id + "']") || $("#pages [data-section='" + id + "']");
      if (!target) return false;
      var y = window.scrollY + target.getBoundingClientRect().top - 24;
      window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
      $$(".ed-flash").forEach(function (n) { n.classList.remove("ed-flash"); });
      target.classList.add("ed-flash");
      setTimeout(function () { target.classList.remove("ed-flash"); }, 1400);
      return true;
    },
    isEditing: function () { return !!editing; },
    setZoom: function (z) {
      selectSlot(null);
      var before = window.scrollY / Math.max(1, document.body.scrollHeight);
      var pages = $("#pages"), sheet = $("#pages .sheet"), sheetH = sheet ? sheet.offsetHeight : 1123;
      zoom = z === "fit" ? Math.max(0.4, Math.min(2, (window.innerWidth - 40) / pages.offsetWidth))
        : z === "page" ? Math.max(0.3, Math.min(2, (window.innerHeight - 56) / sheetH, (window.innerWidth - 40) / pages.offsetWidth))
        : +z;
      applyZoom();
      window.scrollTo(0, before * document.body.scrollHeight);
      return zoom;
    },
    finishEditing: function () { finishEdit(true); },
    pageCount: function () { return $$("#pages .sheet").length; },
    editField: function (path) { var n = fieldParts(path)[0]; if (n) { startEdit(n); n.focus(); return true; } return false; },
  };

  // ------------------------------------------------------------------ wiring
  function onMouseDown(ev) {
    if (ev.target.closest("#ed-fmt, #ed-pop, #ed-rowtools, #ed-slotbar")) return;
    var field = ev.target.closest("#pages [data-f]");
    if (field && !ev.target.closest(".ed-only")) {
      if (!editing || editing.node !== field) startEdit(field);
      return;
    }
    if (editing && !ev.target.closest(".ed-editing")) finishEdit(true);
  }

  function onClick(ev) {
    var act = ev.target.closest("[data-act]");
    if (act) {
      ev.preventDefault();
      ev.stopPropagation();
      var a = act.getAttribute("data-act"), d = act.dataset;
      if (a === "decide") call("decide", d.key, d.decision);
      else if (a === "record-new") openRecord(d.path, act, "add", true);
      else if (a === "attach") call("attachDocument", d.section);
      else if (a === "resolve") call("resolveConflict", d.section, d.choice);
      else if (a === "profile") call("openProfile", d.section);
      else if (a === "reviewed") call("markReviewed", d.category);
      else if (a === "slot-add") call("browseSlot", d.slot, d.label || "");
      else if (a === "prompt-copy") copyPrompt();
      else if (a === "prompt-preview") call("previewArtworkPrompt");
      else if (a === "slot-remove" && window.confirm("Remove the cover artwork?")) call("removeSlot", d.slot);
      return;
    }
    var slotImg = ev.target.closest("#pages img[data-slot]");
    if (slotImg && !ev.target.closest(".cover-sheet .art")) { ev.preventDefault(); selectSlot(slotImg); return; }
    if (!ev.target.closest("#ed-slotbar")) selectSlot(null);
    if (ev.target.closest("#ed-pop, #ed-fmt, #ed-rowtools, #ed-slotbar, [data-f], .ed-only")) return;
    var rec = ev.target.closest("#pages [data-rec]");
    if (rec) openRecord(recPath(rec), rec, "update");
  }

  function onMouseOver(ev) {
    if (ev.target.closest("#ed-rowtools, #ed-slotbar, #ed-pop")) return;
    var rec = ev.target.closest("#pages [data-rec]");
    if (rec && rec !== hoverRec && !editing) { hoverRec = rec; showRowTools(rec); }
  }

  function init() {
    document.addEventListener("mousedown", onMouseDown, true);
    document.addEventListener("click", onClick);
    document.addEventListener("mouseover", onMouseOver);
    document.addEventListener("keydown", onKey, true);
    document.addEventListener("paste", onPaste, true);
    document.addEventListener("selectionchange", function () { if (editing && editing.kind === "rich") placeFormatBar(); });
    document.addEventListener("dragover", onDragOver);
    document.addEventListener("drop", onDrop);
    document.addEventListener("focusout", function (ev) {
      if (editing && ev.target === editing.node && !(ev.relatedTarget && ev.relatedTarget.closest &&
          ev.relatedTarget.closest("#ed-fmt"))) {
        setTimeout(function () { if (editing && document.activeElement !== editing.node) finishEdit(true); }, 0);
      }
    });
    window.addEventListener("scroll", function () { window.requestAnimationFrame(onScroll); }, { passive: true });
    if (window.qt && window.qt.webChannelTransport) {
      new QWebChannel(window.qt.webChannelTransport, function (channel) {
        bridge = channel.objects.bridge;
        bridge.updated.connect(function (json) { render(JSON.parse(json)); });
        bridge.ready();
      });
    }
  }
  window.ED_render = render;  // for tests without the bridge
  document.addEventListener("DOMContentLoaded", init);
})();
