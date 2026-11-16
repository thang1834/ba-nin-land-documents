import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { routes } from 'vue-router/auto-routes'
import ui from '@nuxt/ui/vue-plugin'
import { addAPIProvider } from '@iconify/vue'
import App from './App.vue'
import { laWeb } from './api/la-web'
import { TRANG_WEB } from './api/web'
import './assets/main.css'

// Không tải biểu tượng từ mạng (bản chỉ Rà soát / chỉ Đổi tên chạy không mạng — 02 D.90): mọi biểu tượng đóng gói sẵn (bieu-tuong.ts);
// tên lọt danh sách thì Iconify hỏi địa chỉ cùng máy này (404) thay cho api.iconify.design — hiện trống, không gọi ra ngoài.
addAPIProvider('', { resources: ['/api/he-thong/khong-co-bieu-tuong'] })

// Báo cáo ngày là trang riêng đến 11/11/2026, nay là một tab của trang Tiến độ: url cũ (đánh dấu trang, lịch sử trình duyệt) mở thẳng tab đó
// Hai trang quản trị (Quản trị địa bàn, Quản trị kho) gộp thành một trang /quan_tri (13/11/2026): url cũ chuyển sang. Cùng ngày mục của trang
// thành đường con /quan_tri/<mục> (người dùng: "lẽ ra phải kiểu /quan_tri/tinh chứ"): url cũ ?muc=<mục> chuyển sang đường con (trang đưa
// mục lạ về /quan_tri)
// (chuyển kèm query rỗng: đích chuỗi thì vue-router giữ nguyên ?muc= cũ trên địa chỉ)
const duongQuanTri = (muc: unknown) => ({ path: typeof muc === 'string' && muc ? `/quan_tri/${muc}` : '/quan_tri', query: {} })
// Gốc của router = <base href> của trang: '/' ở máy chủ giao diện trên máy, '/lam-viec/' ở bản web của máy chủ trung tâm (api/web.ts)
const router = createRouter({ history: createWebHistory(new URL(document.baseURI).pathname), routes: [
  { path: '/bao_cao_ngay', redirect: { path: '/tien_do', query: { tab: 'bao_cao_ngay' } } },
  { path: '/quan_tri_dia_ban', redirect: den => duongQuanTri(den.query.muc) },
  { path: '/quan_tri_kho', redirect: duongQuanTri('kho_thanh_vien') }, ...routes] })
router.beforeEach(den => (den.path === '/quan_tri' && den.query.muc !== undefined ? { ...duongQuanTri(den.query.muc), replace: true } : true))
// bản web không có trang Chạy bước Excel ('/'): mở /lam-viec/ là vào trang đầu của danh sách trang web
if (laWeb()) router.beforeEach(den => (den.path === '/' ? { path: TRANG_WEB[0].duong_dan, replace: true } : true))
createApp(App).use(router).use(ui).mount('#app')
