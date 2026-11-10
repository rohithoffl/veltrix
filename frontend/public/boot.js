// A gym's link (/g/<code> or /join/<code>) installs as that gym's app and opens on its sign-in page.
// Kept as its own file so the page can run under a strict Content-Security-Policy (no inline scripts).
(function () {
  var m = location.pathname.match(/^\/(?:g|join)\/([a-z0-9-]{2,40})\/?$/i);
  if (!m) return;
  var tag = document.querySelector('meta[name="veltrix-api"]');
  var api = tag ? tag.getAttribute('content') : '';
  if (!api || api.charAt(0) === '%') api = 'http://localhost:8000';
  document.getElementById('manifest').href = api.replace(/\/$/, '') + '/auth/gym/' + m[1].toLowerCase() + '/manifest.webmanifest';
})();
