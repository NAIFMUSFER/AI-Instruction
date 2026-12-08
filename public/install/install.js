// صفحة تثبيت ACS (PWA): زرّ تثبيت بضغطة حيث يدعمه المتصفح (Chrome وEdge وSamsung على
// أندرويد والكمبيوتر)، وخطوات Safari على آيفون. لا عامل خدمة ولا تخزين: التطبيق هو الموقع.
(function () {
  'use strict';
  var root = document.documentElement;
  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  root.setAttribute('data-platform', ios ? 'ios' : android ? 'android' : 'desktop');
  var oneTap = document.getElementById('oneTap');
  var button = document.getElementById('installBtn');
  var installed = document.getElementById('installed');
  var offer = null;
  function done() { oneTap.hidden = true; installed.hidden = false; }
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  if (standalone) done();
  window.addEventListener('beforeinstallprompt', function (event) {
    event.preventDefault();
    offer = event;
    if (installed.hidden) oneTap.hidden = false;
  });
  button.addEventListener('click', function () {
    if (!offer) return;
    var asked = offer; offer = null;
    asked.prompt();
    asked.userChoice.then(function (choice) {
      if (choice && choice.outcome === 'accepted') done();
    }, function () {});
  });
  window.addEventListener('appinstalled', done);
})();
