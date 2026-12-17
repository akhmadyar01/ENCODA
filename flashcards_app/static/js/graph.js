/* Knowledge constellation: cards are stars, decks are suns, shared tags are threads.
   Drawn on a plain HTML5 canvas with a small force simulation written for this project:
     - every pair of nodes repels (so stars do not pile up),
     - every link is a spring (tag links short and strong, deck links longer and weak),
     - a weak pull towards the centre keeps everything on screen,
     - a "temperature" (alpha) cools down each step; when it is cold the picture stops moving.
   With prefers-reduced-motion the layout is calculated at once and nothing keeps moving. */
(function () {
  var sky = document.getElementById('sky');
  if (!sky) { return; }
  var canvas = document.getElementById('sky-canvas');
  var ctx = canvas.getContext('2d');
  var message = document.getElementById('sky-message');
  var panel = document.getElementById('sky-panel');
  var T = JSON.parse(sky.getAttribute('data-i18n'));
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var BOX_COLORS = ['#7466c9', '#5a86e0', '#43b6cf', '#4fd39a', '#ffd34d'];  // dim violet -> gold
  document.querySelectorAll('.legend-star').forEach(function (el) {
    el.querySelector('i').style.background = BOX_COLORS[parseInt(el.getAttribute('data-box'), 10) - 1];
  });

  var nodes = [], links = [], byId = {}, neighbours = {};
  var view = { scale: 1, x: 0, y: 0 };
  var width = 0, height = 0, dpr = 1;
  var alpha = 0, selected = null, hovered = null, query = '', activeTag = '';
  var matches = null;          // Set of card node ids matching the filters, or null = everything
  var needsDraw = true, running = false;

  /* ---------------------------------------------------------------- helpers */
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }
  function seeded(seed) {       // small deterministic random numbers: same picture every time
    var s = seed >>> 0;
    return function () { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  }
  function hexToRgba(hex, a) {
    var n = parseInt(hex.slice(1), 16);
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }

  /* ---------------------------------------------------------------- data */
  function build(data) {
    nodes = []; links = []; byId = {}; neighbours = {};
    var rnd = seeded(7);
    var decks = data.decks;
    decks.forEach(function (d, i) {
      var angle = (i / decks.length) * Math.PI * 2;
      var ring = decks.length > 1 ? 160 + decks.length * 12 : 0;
      var node = { id: 'd' + d.id, kind: 'deck', deck: d, color: d.color, r: 20,
                   x: Math.cos(angle) * ring, y: Math.sin(angle) * ring, vx: 0, vy: 0, phase: rnd() * 6.28 };
      nodes.push(node); byId[node.id] = node;
    });
    data.cards.forEach(function (c) {
      var home = byId['d' + c.deck_id];
      var node = { id: 'c' + c.id, kind: 'card', card: c, color: BOX_COLORS[Math.min(Math.max(c.leitner_box, 1), 5) - 1],
                   r: 4 + c.leitner_box * 0.9, deck: home.deck,
                   x: home.x + (rnd() - 0.5) * 120, y: home.y + (rnd() - 0.5) * 120, vx: 0, vy: 0,
                   phase: rnd() * 6.28, search: (c.front + ' ' + c.back + ' ' + c.example + ' ' + c.tags.join(' ')).toLowerCase() };
      nodes.push(node); byId[node.id] = node;
    });
    data.links.forEach(function (l) {
      var a = byId[l.source], b = byId[l.target];
      if (!a || !b) { return; }
      var tag = l.type === 'tag';
      links.push({ a: a, b: b, tag: tag, length: tag ? 38 : 62, k: tag ? Math.min(0.035 + 0.02 * l.weight, 0.1) : 0.012, name: l.tag });
      (neighbours[a.id] = neighbours[a.id] || []).push(b.id);
      (neighbours[b.id] = neighbours[b.id] || []).push(a.id);
    });
  }

  /* ---------------------------------------------------------------- physics */
  function step() {
    var n = nodes.length, i, j, a, b, dx, dy, d2, d, force;
    for (i = 0; i < n; i++) {
      a = nodes[i];
      for (j = i + 1; j < n; j++) {
        b = nodes[j];
        dx = b.x - a.x; dy = b.y - a.y; d2 = dx * dx + dy * dy;
        if (d2 > 90000) { continue; }                       // too far apart to matter
        if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
        d = Math.sqrt(d2);
        force = ((a.kind === 'deck' || b.kind === 'deck' ? 2600 : 520) / d2) * alpha;
        a.vx -= dx / d * force; a.vy -= dy / d * force;
        b.vx += dx / d * force; b.vy += dy / d * force;
      }
    }
    links.forEach(function (l) {
      dx = l.b.x - l.a.x; dy = l.b.y - l.a.y; d = Math.sqrt(dx * dx + dy * dy) || 1;
      force = (d - l.length) * l.k * alpha;
      l.a.vx += dx / d * force; l.a.vy += dy / d * force;
      l.b.vx -= dx / d * force; l.b.vy -= dy / d * force;
    });
    nodes.forEach(function (node) {
      node.vx -= node.x * 0.0009 * alpha; node.vy -= node.y * 0.0009 * alpha;
      if (node.fixed) { node.vx = 0; node.vy = 0; return; }
      node.vx *= 0.82; node.vy *= 0.82;
      node.x += node.vx; node.y += node.vy;
    });
    alpha *= 0.985;
  }

  function settle() {           // reduced motion: lay everything out in one go
    alpha = 1;
    for (var i = 0; i < 450; i++) { step(); }
    alpha = 0;
  }

  /* ---------------------------------------------------------------- view */
  function resize() {
    var rect = sky.getBoundingClientRect();
    dpr = window.devicePixelRatio || 1;
    width = rect.width; height = rect.height;
    canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
    canvas.style.width = width + 'px'; canvas.style.height = height + 'px';
    needsDraw = true;
  }

  function fit() {
    if (!nodes.length) { return; }
    var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    nodes.forEach(function (node) {
      minX = Math.min(minX, node.x - node.r); maxX = Math.max(maxX, node.x + node.r);
      minY = Math.min(minY, node.y - node.r); maxY = Math.max(maxY, node.y + node.r);
    });
    var w = Math.max(maxX - minX, 60), h = Math.max(maxY - minY, 60);
    view.scale = Math.min(width / (w + 90), height / (h + 90), 2.2);
    view.x = width / 2 - ((minX + maxX) / 2) * view.scale;
    view.y = height / 2 - ((minY + maxY) / 2) * view.scale;
    needsDraw = true;
  }

  function zoomAt(factor, cx, cy) {
    var next = Math.min(Math.max(view.scale * factor, 0.15), 6);
    factor = next / view.scale;
    view.x = cx - (cx - view.x) * factor;
    view.y = cy - (cy - view.y) * factor;
    view.scale = next;
    needsDraw = true;
  }

  function toWorld(px, py) { return { x: (px - view.x) / view.scale, y: (py - view.y) / view.scale }; }

  function nodeAt(px, py) {
    var p = toWorld(px, py), best = null, bestD = Infinity;
    for (var i = nodes.length - 1; i >= 0; i--) {         // cards are drawn last, so test them first
      var node = nodes[i];
      if (matches && node.kind === 'card' && !matches.has(node.id)) { continue; }
      var dx = node.x - p.x, dy = node.y - p.y, d = Math.sqrt(dx * dx + dy * dy);
      var reach = node.r + 5 / view.scale;
      if (d < reach && d < bestD) { best = node; bestD = d; }
    }
    return best;
  }

  /* ---------------------------------------------------------------- drawing */
  var backdrop = (function () {
    var rnd = seeded(99), stars = [];
    for (var i = 0; i < 90; i++) { stars.push({ x: rnd(), y: rnd(), r: rnd() * 1.2 + 0.3, a: rnd() * 0.5 + 0.2 }); }
    return stars;
  })();

  function dimmed(node) {
    if (!matches) { return false; }
    if (node.kind === 'deck') { return false; }
    return !matches.has(node.id);
  }

  function draw(time) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    backdrop.forEach(function (s) {
      ctx.fillStyle = 'rgba(255,255,255,' + s.a + ')';
      ctx.beginPath(); ctx.arc(s.x * width, s.y * height, s.r, 0, 6.283); ctx.fill();
    });
    ctx.setTransform(dpr * view.scale, 0, 0, dpr * view.scale, dpr * view.x, dpr * view.y);

    var focus = selected || hovered;
    var near = focus ? (neighbours[focus.id] || []) : [];

    links.forEach(function (l) {
      var faded = dimmed(l.a) || dimmed(l.b);
      var lit = focus && (l.a === focus || l.b === focus);
      ctx.beginPath(); ctx.moveTo(l.a.x, l.a.y); ctx.lineTo(l.b.x, l.b.y);
      if (l.tag) {
        ctx.strokeStyle = 'rgba(190,170,255,' + (faded ? 0.05 : lit ? 0.9 : 0.35) + ')';
        ctx.lineWidth = (lit ? 1.8 : 1) / Math.sqrt(view.scale);
      } else {
        var deckNode = l.a.kind === 'deck' ? l.a : l.b;
        ctx.strokeStyle = hexToRgba(deckNode.color, faded ? 0.03 : lit ? 0.7 : 0.14);
        ctx.lineWidth = (lit ? 1.4 : 0.8) / Math.sqrt(view.scale);
      }
      ctx.stroke();
    });

    var t = time / 1000;
    nodes.forEach(function (node) {
      var twinkle = reduce ? 1 : 0.88 + 0.12 * Math.sin(t * 1.6 + node.phase);
      var faded = dimmed(node);
      var glow = node.kind === 'deck' ? 3.4 : 2.2 + (node.card.leitner_box - 1) * 0.5;
      var alphaNode = (faded ? 0.15 : 1) * twinkle;
      var g = ctx.createRadialGradient(node.x, node.y, 0, node.x, node.y, node.r * glow);
      g.addColorStop(0, hexToRgba(node.color, 0.55 * alphaNode));
      g.addColorStop(1, hexToRgba(node.color, 0));
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(node.x, node.y, node.r * glow, 0, 6.283); ctx.fill();

      ctx.fillStyle = hexToRgba(node.color, alphaNode);
      ctx.beginPath(); ctx.arc(node.x, node.y, node.r, 0, 6.283); ctx.fill();
      ctx.fillStyle = 'rgba(255,255,255,' + 0.75 * alphaNode + ')';
      ctx.beginPath(); ctx.arc(node.x, node.y, node.r * 0.38, 0, 6.283); ctx.fill();

      if (node === selected || node === hovered || (focus && near.indexOf(node.id) !== -1 && view.scale > 0.9)) {
        ctx.strokeStyle = node === selected ? '#ffffff' : 'rgba(255,255,255,0.6)';
        ctx.lineWidth = 1.6 / view.scale;
        ctx.beginPath(); ctx.arc(node.x, node.y, node.r + 3 / view.scale, 0, 6.283); ctx.stroke();
      }
    });

    // Labels: decks always, cards when zoomed in, hovered or matching a search
    ctx.textAlign = 'center';
    nodes.forEach(function (node) {
      var label = null, size = 12;
      if (node.kind === 'deck') { label = node.deck.title; size = 14; }
      else if (node === hovered || node === selected || (matches && matches.has(node.id)) || view.scale > 1.7) {
        if (!dimmed(node)) { label = node.card.front; }
      }
      if (!label) { return; }
      if (label.length > 26) { label = label.slice(0, 25) + '…'; }
      ctx.font = '600 ' + (size / Math.sqrt(view.scale)) + 'px sans-serif';
      ctx.fillStyle = 'rgba(255,255,255,0.92)';
      ctx.fillText(label, node.x, node.y + node.r + (13 / Math.sqrt(view.scale)) + 2);
    });
  }

  function frame(time) {
    var moving = alpha > 0.02 && !reduce;
    if (moving) { step(); }
    if (moving || needsDraw || !reduce) { draw(time); needsDraw = false; }
    if (moving || !reduce || needsDraw) { requestAnimationFrame(frame); } else { running = false; }
  }
  function kick() {
    needsDraw = true;
    if (!running) { running = true; requestAnimationFrame(frame); }
  }
  function reheat(value) {
    if (reduce) { return; }
    alpha = Math.max(alpha, value);
    kick();
  }

  /* ---------------------------------------------------------------- panel */
  function closePanel() { selected = null; panel.hidden = true; kick(); }

  function showPanel(node) {
    selected = node;
    panel.innerHTML = '';
    var close = el('button', 'panel-close', '×');
    close.type = 'button'; close.setAttribute('aria-label', T.close);
    close.addEventListener('click', closePanel);
    panel.appendChild(close);

    if (node.kind === 'deck') {
      panel.appendChild(el('span', 'chip', T.deck));
      panel.appendChild(el('h3', '', node.deck.title));
      if (node.deck.category) { panel.appendChild(el('p', 'muted', node.deck.category)); }
      var count = nodes.filter(function (x) { return x.kind === 'card' && x.deck === node.deck; }).length;
      panel.appendChild(el('p', '', T.cards + ': ' + count));
      var open = el('a', 'btn btn-small', T.open_deck);
      open.href = sky.getAttribute('data-deck-url').replace(/0$/, node.deck.id);
      panel.appendChild(open);
    } else {
      var c = node.card;
      panel.appendChild(el('h3', 'panel-front', c.front));
      panel.appendChild(el('p', 'panel-label muted', T.back));
      panel.appendChild(el('p', 'panel-back', c.back));
      if (c.example) {
        panel.appendChild(el('p', 'panel-label muted', T.example));
        panel.appendChild(el('p', '', c.example));
      }
      if (c.tags.length) {
        var chips = el('div', 'chips');
        c.tags.forEach(function (tag) {
          var chip = el('button', 'chip chip-button', tag);
          chip.type = 'button';
          chip.addEventListener('click', function () { setTag(tag); });
          chips.appendChild(chip);
        });
        panel.appendChild(chips);
      }
      var dots = el('div', 'box-dots');
      for (var i = 1; i <= 5; i++) {
        var dot = el('i', i <= c.leitner_box ? 'on' : '');
        dot.style.background = i <= c.leitner_box ? BOX_COLORS[c.leitner_box - 1] : '';
        dots.appendChild(dot);
      }
      panel.appendChild(dots);
      panel.appendChild(el('p', 'muted small', T.box + ' ' + c.leitner_box + ' ' + T.of + ' 5 · ' + node.deck.title));
      var link = el('a', 'btn btn-small btn-ghost', T.open_deck);
      link.href = sky.getAttribute('data-deck-url').replace(/0$/, node.deck.id);
      panel.appendChild(link);
    }
    panel.hidden = false;
    kick();
  }

  /* ---------------------------------------------------------------- filters */
  var searchBox = document.getElementById('graph-search');
  var tagBox = document.getElementById('graph-tags');
  var listBox = document.getElementById('graph-list-items');

  function applyFilters() {
    var q = query.trim().toLowerCase();
    if (!q && !activeTag) { matches = null; }
    else {
      matches = new Set();
      nodes.forEach(function (node) {
        if (node.kind !== 'card') { return; }
        var okText = !q || node.search.indexOf(q) !== -1;
        var okTag = !activeTag || node.card.tags.indexOf(activeTag) !== -1;
        if (okText && okTag) { matches.add(node.id); }
      });
    }
    message.hidden = !(matches && matches.size === 0);
    if (matches && matches.size === 0) { message.textContent = T.no_match; }
    if (selected && matches && selected.kind === 'card' && !matches.has(selected.id)) { closePanel(); }
    renderList();
    kick();
  }

  function setTag(tag) {
    activeTag = activeTag === tag ? '' : tag;
    Array.prototype.forEach.call(tagBox.children, function (chip) {
      chip.classList.toggle('chip-accent', chip.textContent.replace(/ \d+$/, '') === activeTag);
    });
    applyFilters();
  }

  function renderTags(tags) {
    tagBox.innerHTML = '';
    tags.slice(0, 30).forEach(function (item) {
      var chip = el('button', 'chip chip-button', item.tag + ' ' + item.count);
      chip.type = 'button';
      chip.addEventListener('click', function () { setTag(item.tag); });
      tagBox.appendChild(chip);
    });
  }

  function renderList() {      // a plain list of the same cards: works with keyboard and screen readers
    listBox.innerHTML = '';
    var shown = 0;
    nodes.forEach(function (node) {
      if (node.kind !== 'card' || shown >= 100) { return; }
      if (matches && !matches.has(node.id)) { return; }
      shown++;
      var item = el('li');
      var button = el('button', 'list-link', node.card.front + ' - ' + node.card.back);
      button.type = 'button';
      button.addEventListener('click', function () { showPanel(node); });
      item.appendChild(button);
      listBox.appendChild(item);
    });
  }

  searchBox.addEventListener('input', function () { query = searchBox.value; applyFilters(); });
  document.getElementById('graph-deck').addEventListener('change', function () { this.form.submit(); });

  /* ---------------------------------------------------------------- pointer input */
  var pointers = {}, drag = null, pinch = null;

  function localPoint(event) {
    var rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  canvas.addEventListener('pointerdown', function (event) {
    canvas.setPointerCapture(event.pointerId);
    var p = localPoint(event);
    pointers[event.pointerId] = p;
    var ids = Object.keys(pointers);
    if (ids.length === 2) {                                  // two fingers: pinch zoom
      var a = pointers[ids[0]], b = pointers[ids[1]];
      pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y) };
      drag = null;
      return;
    }
    var node = nodeAt(p.x, p.y);
    drag = { node: node, startX: p.x, startY: p.y, moved: false, lastX: p.x, lastY: p.y };
    if (node) { node.fixed = true; reheat(0.4); }
  });

  canvas.addEventListener('pointermove', function (event) {
    var p = localPoint(event);
    if (pointers[event.pointerId]) { pointers[event.pointerId] = p; }
    if (pinch) {
      var ids = Object.keys(pointers);
      if (ids.length >= 2) {
        var a = pointers[ids[0]], b = pointers[ids[1]];
        var dist = Math.hypot(a.x - b.x, a.y - b.y);
        zoomAt(dist / pinch.dist, (a.x + b.x) / 2, (a.y + b.y) / 2);
        pinch.dist = dist;
      }
      return;
    }
    if (drag) {
      if (Math.hypot(p.x - drag.startX, p.y - drag.startY) > 4) { drag.moved = true; }
      if (drag.node) {
        var w = toWorld(p.x, p.y);
        drag.node.x = w.x; drag.node.y = w.y;
        reheat(0.3); kick();
      } else if (drag.moved) {
        view.x += p.x - drag.lastX; view.y += p.y - drag.lastY;
        needsDraw = true; kick();
      }
      drag.lastX = p.x; drag.lastY = p.y;
      return;
    }
    var over = nodeAt(p.x, p.y);
    if (over !== hovered) {
      hovered = over;
      canvas.style.cursor = over ? 'pointer' : 'grab';
      kick();
    }
  });

  function release(event) {
    delete pointers[event.pointerId];
    if (pinch) { if (Object.keys(pointers).length < 2) { pinch = null; } return; }
    if (!drag) { return; }
    if (drag.node) { drag.node.fixed = false; }
    if (!drag.moved) {
      if (drag.node) { showPanel(drag.node); } else if (selected) { closePanel(); }
    }
    drag = null;
  }
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);
  canvas.addEventListener('pointerleave', function () { if (hovered) { hovered = null; kick(); } });

  canvas.addEventListener('wheel', function (event) {
    event.preventDefault();
    var p = localPoint(event);
    zoomAt(event.deltaY < 0 ? 1.12 : 1 / 1.12, p.x, p.y);
    kick();
  }, { passive: false });

  document.getElementById('zoom-in').addEventListener('click', function () { zoomAt(1.25, width / 2, height / 2); kick(); });
  document.getElementById('zoom-out').addEventListener('click', function () { zoomAt(0.8, width / 2, height / 2); kick(); });
  document.getElementById('zoom-reset').addEventListener('click', function () { fit(); kick(); });
  document.addEventListener('keydown', function (event) { if (event.key === 'Escape' && selected) { closePanel(); } });
  window.addEventListener('resize', function () { resize(); kick(); });

  /* ---------------------------------------------------------------- start */
  message.hidden = false;
  fetch(sky.getAttribute('data-src'), { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
    .then(function (r) { if (!r.ok) { throw new Error('http'); } return r.json(); })
    .then(function (data) {
      resize();
      if (!data.cards.length) { message.textContent = T.empty; return; }
      message.hidden = true;
      build(data);
      renderTags(data.tags);
      renderList();
      if (data.truncated) {
        var note = document.getElementById('graph-note');
        note.textContent = T.truncated; note.hidden = false;
      }
      if (reduce) { settle(); fit(); kick(); }
      else {                         // warm up out of sight so the stars do not burst across the screen
        alpha = 1;
        for (var i = 0; i < 150; i++) { step(); }
        fit();
        alpha = 0.3;                 // then let them drift into their final places
        kick();
      }
      canvas.style.cursor = 'grab';
    })
    .catch(function () { message.hidden = false; message.textContent = T.error; });
  resize();
})();
