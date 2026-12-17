/* Small helpers: theme toggle, delete confirmation, flash messages, flip cards. */
(function () {
  var isTyping = function (el) {
    return el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable);
  };

  /* Light / dark theme */
  var toggle = document.getElementById('theme-toggle');
  if (toggle) {
    toggle.addEventListener('click', function () {
      var root = document.documentElement;
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) {}
    });
  }

  /* "Are you sure?" before deleting */
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm(form.getAttribute('data-confirm'))) {
        event.preventDefault();
      }
    });
  });

  /* Success messages disappear after a few seconds (errors stay) */
  document.querySelectorAll('.flash-success').forEach(function (box) {
    setTimeout(function () {
      box.classList.add('fade-out');
      setTimeout(function () { box.remove(); }, 450);
    }, 4000);
  });

  /* Study mode: click or Space/Enter flips the card; 1 / 2 or arrows answer */
  var scene = document.getElementById('flip-scene');
  if (scene) {
    var buttons = document.getElementById('answer-buttons');
    var flip = function () {
      scene.classList.toggle('is-flipped');
      if (buttons) { buttons.classList.add('visible'); }
    };
    scene.addEventListener('click', flip);
    document.addEventListener('keydown', function (event) {
      if (isTyping(event.target) || event.ctrlKey || event.metaKey || event.altKey) { return; }
      var revealed = buttons && buttons.classList.contains('visible');
      if (event.key === ' ' || event.key === 'Enter') {
        if (event.target.tagName === 'BUTTON') { return; }
        event.preventDefault();
        flip();
      } else if (revealed && (event.key === '1' || event.key === 'ArrowLeft')) {
        document.getElementById('btn-wrong').click();
      } else if (revealed && (event.key === '2' || event.key === 'ArrowRight')) {
        document.getElementById('btn-right').click();
      }
    });
  }

  /* Landing page demo card: tap to flip on touch screens */
  var hero = document.getElementById('hero-flip');
  if (hero) {
    hero.addEventListener('click', function () { hero.classList.toggle('is-flipped'); });
    hero.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        hero.classList.toggle('is-flipped');
      }
    });
  }

  /* After checking a typed answer, Enter goes to the next card */
  var next = document.getElementById('next-card');
  if (next) { next.focus(); }
})();

/* Statistics page: count up the numbers. */
(function () {
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('[data-count]').forEach(function (el) {
    var target = parseInt(el.getAttribute('data-count'), 10);
    if (reduce || !target) { return; }
    var start = null;
    function step(ts) {
      if (start === null) { start = ts; }
      var p = Math.min((ts - start) / 700, 1);
      el.textContent = Math.round(target * p);
      if (p < 1) { requestAnimationFrame(step); }
    }
    requestAnimationFrame(step);
  });
})();

/* Test page: countdown (starts from the time left according to the server) and auto-submit. */
(function () {
  var bar = document.getElementById('exam-bar');
  var form = document.getElementById('exam-form');
  if (!bar || !form) { return; }
  var timer = document.getElementById('exam-timer');
  var end = Date.now() + parseInt(bar.getAttribute('data-left'), 10) * 1000;
  var sent = false;
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function tick() {
    var left = Math.max(0, Math.round((end - Date.now()) / 1000));
    timer.textContent = pad(Math.floor(left / 60)) + ':' + pad(left % 60);
    timer.classList.toggle('low', left <= 60);
    if (left === 0 && !sent) { sent = true; form.submit(); return; }
    if (!sent) { setTimeout(tick, 250); }
  }
  form.addEventListener('submit', function (event) { if (!event.defaultPrevented) { sent = true; } });
  tick();
})();

/* Delete with "Undo": the item fades out at once, a toast offers to bring it back for 5 s.
   Forms marked data-undo="inline" are sent with fetch(); the server has only hidden the item. */
(function () {
  var box = document.getElementById('toasts');
  if (!box) { return; }
  var SECONDS = 5;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function dismiss(toast) {
    toast.classList.add('toast-out');
    setTimeout(function () { toast.remove(); }, reduce ? 0 : 300);
  }

  function arm(toast) {            // start the countdown bar and the auto-hide timer
    var bar = toast.querySelector('.toast-bar');
    if (bar) { bar.style.animationDuration = SECONDS + 's'; }
    toast._timer = setTimeout(function () { dismiss(toast); }, SECONDS * 1000);
  }

  function makeToast(text, onUndo) {
    var toast = document.createElement('div');
    toast.className = 'toast';
    toast.setAttribute('role', 'status');
    var span = document.createElement('span');
    span.textContent = text;
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'toast-undo';
    button.textContent = box.getAttribute('data-undo-label');
    var bar = document.createElement('div');
    bar.className = 'toast-bar';
    toast.appendChild(span); toast.appendChild(button); toast.appendChild(bar);
    button.addEventListener('click', function () {
      clearTimeout(toast._timer);
      button.disabled = true;
      onUndo(toast);
    });
    box.appendChild(toast);
    arm(toast);
    return toast;
  }

  function changeCount(delta) {
    var counter = document.getElementById('card-count');
    if (counter) { counter.textContent = Math.max(0, parseInt(counter.textContent, 10) + delta); }
  }

  function send(url, token) {
    return fetch(url, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'X-Requested-With': 'fetch', 'X-CSRF-Token': token, 'Accept': 'application/json' }
    }).then(function (r) { return r.json().catch(function () { return { ok: false }; }); });
  }

  document.querySelectorAll('form[data-undo="inline"]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      var item = form.closest(form.getAttribute('data-undo-target'));
      if (!item || !window.fetch) { return; }       // no JavaScript support: normal form post
      event.preventDefault();
      var token = form.querySelector('input[name="csrf_token"]').value;
      send(form.action, token).then(function (data) {
        if (!data.ok) { form.submit(); return; }
        item.classList.add('removing');
        changeCount(-1);
        setTimeout(function () { item.classList.add('is-hidden'); }, reduce ? 0 : 350);
        makeToast(data.message, function (toast) {
          send(data.restore_url, token).then(function (res) {
            if (res.ok) {
              item.classList.remove('is-hidden');
              void item.offsetWidth;                // restart the transition
              item.classList.remove('removing');
              changeCount(1);
              dismiss(toast);
            } else {
              toast.querySelector('span').textContent = res.error || '!';
              toast.querySelector('button').remove();
              arm(toast);
            }
          });
        });
      });
    });
  });

  // The toast rendered by the server after a normal delete
  var server = box.querySelector('.toast');
  if (server) { arm(server); }
})();
