// Service worker của bản web trong CỬA SỔ APP Bá Nin (19/11/2026 — bản đồ không cần mạng, src/api/ngoai-tuyen.ts). Trang chỉ đăng ký
// khi chạy trong app; phạm vi = thư mục của tệp này (/lam-viec/). Chỉ lo KHUNG TRANG, dữ liệu do trang tự lưu / đọc:
// - mở trang (navigate) trong /lam-viec/: đọc máy chủ như thường; mất mạng → index.html đã lưu (mọi đường của router trang dùng chung);
// - assets/* (tên có băm, không đổi): có bản lưu thì dùng, không thì tải rồi lưu.
// Không đụng /api/*, tệp khác nguồn gốc (ảnh nền bản đồ), hay lời gọi không phải GET.
const KHO_VO = 'banin-ngoai-tuyen-vo'

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()))

self.addEventListener('fetch', e => {
  const r = e.request
  if (r.method !== 'GET') return
  const u = new URL(r.url)
  const goc = new URL(self.registration.scope).pathname
  if (u.origin !== self.location.origin || !u.pathname.startsWith(goc)) return
  if (r.mode === 'navigate') {
    e.respondWith(fetch(r).catch(async () => (await caches.match(goc, { cacheName: KHO_VO })) || Response.error()))
  } else if (u.pathname.startsWith(goc + 'assets/')) {
    e.respondWith((async () => {
      // ignoreVary (29/11/2026, kiểm đầu-cuối PC-6): máy chủ trả `Vary: Origin`; luuVo lưu bằng fetch không có Origin, còn script module
      // của trang gửi Origin → không bỏ qua Vary thì không khớp bản lưu nào, mất mạng là trang trắng. Tên có băm nên Vary không cần
      const luu = await caches.match(r, { cacheName: KHO_VO, ignoreVary: true })
      if (luu) return luu
      const moi = await fetch(r)
      if (moi.ok) {
        const ban = moi.clone()
        e.waitUntil(caches.open(KHO_VO).then(c => c.put(r, ban)).catch(() => {}))
      }
      return moi
    })())
  }
})
