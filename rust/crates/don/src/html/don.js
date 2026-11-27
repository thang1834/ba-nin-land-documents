(function () {
  var A4 = 210 * 96 / 25.4, A4C = 297 * 96 / 25.4, LAT = 44, k = document.getElementById('khung'), g = document.getElementById('giay'),
      to = [].slice.call(document.querySelectorAll('.to')), z = 1, i = 0, fe = null;
  function coTo(t) { return t && t.classList.contains('ngang') ? [A4C, A4] : [A4, A4C]; }
  try { fe = __TU_IN__ ? null : window.frameElement; } catch (e) {}
  try { z = parseFloat(localStorage.getItem('gtdd_nd_zoom')) || 1; } catch (e) {}
  try { i = parseInt(sessionStorage.getItem('gtdd_nd_trang'), 10) || 0; } catch (e) {}
  function vuaTrang() {
    [].forEach.call(document.querySelectorAll('.to > .noi'), function (n) {
      var cs = getComputedStyle(n.parentNode), co = coTo(n.parentNode)[1] - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 2;
      n.style.zoom = '';
      var h = n.offsetHeight;
      if (h > co && h < co * 1.18) n.style.zoom = (co / h).toFixed(4);
    });
  }
  function caoKhung() {
    return fe && fe.hasAttribute('data-vua-khung') ? window.innerHeight - 1 : 0;      // − 1: #khung làm tròn lên, khỏi thanh cuộn thừa
  }
  function trang() {
    var n = to.length, lat = document.getElementById('lat');
    i = Math.max(0, Math.min(n - 1, i));
    to.forEach(function (t, j) { t.classList.toggle('an', !!fe && j !== i); });
    lat.hidden = !fe || n < 2;
    document.getElementById('lat-so').textContent = (i + 1) + ' / ' + n;
    document.getElementById('lat-truoc').disabled = i === 0;
    document.getElementById('lat-sau').disabled = i === n - 1;
    try { sessionStorage.setItem('gtdd_nd_trang', i); } catch (e) {}
  }
  function vua() {
    var H = caoKhung(), c = fe ? coTo(to[i]) : [to.reduce(function (m, t) { return Math.max(m, coTo(t)[0]); }, A4), A4C];
    var w = document.documentElement.clientWidth, h = H || window.innerHeight,
        rong = (w - 24) / c[0], cao = (h - 24 - (fe && to.length > 1 ? LAT : 0)) / c[1],
        s = (H ? Math.min(rong, cao) : Math.min(1, rong)) * z;
    g.style.width = c[0] === A4 ? '' : c[0] + 'px';
    g.style.transform = 'scale(' + s + ')';
    g.style.marginLeft = Math.max(12, (w - c[0] * s) / 2) + 'px';
    k.style.width = c[0] * s + 24 > w ? Math.ceil(c[0] * s + 24) + 'px' : '';
    k.style.height = Math.ceil(g.offsetHeight * s) + 'px';
  }
  window.ndTrang = function (d) { var cu = i; i += d; trang(); if (i !== cu) { vua(); window.scrollTo(0, 0); } };
  document.getElementById('lat-truoc').addEventListener('click', function () { window.ndTrang(-1); });
  document.getElementById('lat-sau').addEventListener('click', function () { window.ndTrang(1); });
  document.addEventListener('keydown', function (e) {
    var d = { ArrowLeft: -1, ArrowUp: -1, PageUp: -1, ArrowRight: 1, ArrowDown: 1, PageDown: 1 }[e.key];
    if (!d || !fe || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault(); window.ndTrang(d);
  });
  var keo = null;
  function cuonDuoc() {
    var de = document.documentElement;
    return de.scrollWidth > de.clientWidth + 1 || de.scrollHeight > de.clientHeight + 1;
  }
  document.addEventListener('pointerdown', function (e) {
    if (!fe || e.button !== 0 || e.pointerType === 'touch' || (e.target.closest && e.target.closest('#lat'))) return;
    keo = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: window.scrollX, sy: window.scrollY, di: false };
    try { document.documentElement.setPointerCapture(e.pointerId); } catch (e2) {}
    e.preventDefault();
  });
  document.addEventListener('pointermove', function (e) {
    if (!keo || e.pointerId !== keo.id) return;
    var dx = e.clientX - keo.x, dy = e.clientY - keo.y;
    if (!keo.di && Math.abs(dx) + Math.abs(dy) > 3) { keo.di = true; document.documentElement.classList.add('dang-keo'); }
    if (keo.di && cuonDuoc()) window.scrollTo(keo.sx - dx, keo.sy - dy);
  });
  function tha(e) {
    if (!keo || (e && e.pointerId !== keo.id)) return;
    var k = keo;
    keo = null;
    document.documentElement.classList.remove('dang-keo');
    if (e && k.di && !cuonDuoc() && Math.abs(e.clientX - k.x) > 60) window.ndTrang(e.clientX < k.x ? 1 : -1);
  }
  document.addEventListener('pointerup', tha);
  document.addEventListener('pointercancel', tha);
  window.addEventListener('blur', function () { tha(null); });
  var hen = 0;
  document.addEventListener('wheel', function (e) {
    e.preventDefault();
    var dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    z = Math.min(3, Math.max(0.5, z * Math.exp(-Math.max(-50, Math.min(50, dy)) * 0.003)));
    if (hen) return;
    hen = requestAnimationFrame(function () {
      hen = 0; vua();
      try { localStorage.setItem('gtdd_nd_zoom', z); } catch (e2) {}
    });
  }, { passive: false });
  if (fe) document.documentElement.classList.add('trong-trang');
  vuaTrang(); trang(); vua(); window.addEventListener('resize', vua);
  __IN__
})();