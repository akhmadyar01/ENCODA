/* Read cards aloud with the browser's own speech engine (window.speechSynthesis).
   No external service. Buttons with class .speak-btn carry data-speak (text), data-lang
   (chosen by the server, see speech.py) and optionally data-rate (speed).
   If the browser cannot speak, the buttons simply stay hidden. */
(function () {
  var supported = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  window.Encoda = window.Encoda || {};
  window.Encoda.speechSupported = supported;
  if (!supported) {
    var warn = document.getElementById('listen-unsupported');
    if (warn) { warn.hidden = false; }
    return;
  }

  document.querySelectorAll('.speak-btn[hidden]').forEach(function (button) { button.hidden = false; });

  var voices = [];
  function loadVoices() { voices = window.speechSynthesis.getVoices() || []; }
  loadVoices();
  if (window.speechSynthesis.addEventListener) {
    window.speechSynthesis.addEventListener('voiceschanged', loadVoices);
  }

  function pickVoice(lang) {
    var wanted = lang.replace('_', '-').toLowerCase();
    var prefix = wanted.slice(0, 2);
    var exact = voices.filter(function (v) { return v.lang.replace('_', '-').toLowerCase() === wanted; })[0];
    if (exact) { return exact; }
    return voices.filter(function (v) { return v.lang.toLowerCase().indexOf(prefix) === 0; })[0] || null;
  }

  /* handlers: { start, end, error } (all optional) */
  function speak(text, lang, rate, handlers) {
    handlers = handlers || {};
    window.speechSynthesis.cancel();
    var utterance = new SpeechSynthesisUtterance(text);
    var voice = pickVoice(lang);
    var used = lang;
    if (!voice && lang.toLowerCase().indexOf('kk') === 0) {   // no Kazakh voice: Russian reads Cyrillic
      voice = pickVoice('ru-RU');
      used = 'ru-RU';
    }
    if (voice) { utterance.voice = voice; utterance.lang = voice.lang; } else { utterance.lang = used; }
    utterance.rate = rate || 1;
    utterance.onstart = handlers.start || null;
    utterance.onend = handlers.end || null;
    utterance.onerror = handlers.error || null;
    window.speechSynthesis.speak(utterance);
  }
  window.Encoda.speak = speak;

  // Capture phase: a click on the speaker must not flip the card underneath it.
  document.addEventListener('click', function (event) {
    var button = event.target.closest && event.target.closest('.speak-btn');
    if (!button) { return; }
    event.stopPropagation();
    event.preventDefault();
    button.classList.add('speaking');
    var done = function () { button.classList.remove('speaking'); };
    speak(button.getAttribute('data-speak'), button.getAttribute('data-lang') || 'en-US',
          parseFloat(button.getAttribute('data-rate')) || 1, { end: done, error: done });
  }, true);

  // Listening mode: say the word when the card appears. Browsers may refuse until the
  // page has been touched; then a hint asks the learner to press the button.
  var listen = document.getElementById('listen');
  if (listen) {
    var started = false;
    var hint = document.getElementById('listen-blocked');
    var showHint = function () { if (!started && hint) { hint.hidden = false; } };
    speak(listen.getAttribute('data-text'), listen.getAttribute('data-lang'), 1, {
      start: function () { started = true; if (hint) { hint.hidden = true; } },
      error: showHint
    });
    setTimeout(showHint, 1500);
  }
})();
