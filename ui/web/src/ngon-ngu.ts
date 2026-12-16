// Ngôn ngữ giao diện vi/en (15/12/2026 — #1046, đợt 3 ui-review): nền tảng i18n tự viết, không thêm thư viện.
// Chuỗi hiển thị tách thành khóa trong bảng CHU dưới đây; tiếng Việt là mặc định và là bản gốc (khóa mới thêm ở vi trước,
// en thiếu khóa thì TypeScript báo ngay vì en phải đủ mọi khóa của vi). Lựa chọn lưu ở localStorage của trình duyệt này
// (gtdd_ngon_ngu); đổi ngôn ngữ không tải lại trang — chu() đọc ref ngonNgu nên chỗ nào gọi trong template/computed
// tự vẽ lại. Phạm vi: vỏ ứng dụng (AppShell) + nút chuyển + thanh bên + trang 404; các trang còn lại chuyển dần theo khóa, thông báo
// lỗi từ máy chủ vẫn tiếng Việt (cần mã lỗi dịch được ở máy chủ — việc riêng, ghi ở #1046).
import { ref } from 'vue'

export type NgonNgu = 'vi' | 'en'
export const DS_NGON_NGU: NgonNgu[] = ['vi', 'en']
const KHOA_LUU = 'gtdd_ngon_ngu'

const CHU_VI = {
  // vỏ ứng dụng (components/chung/AppShell.vue)
  'vo.mo_danh_sach_trang': 'Mở danh sách trang',
  'vo.tim_trang': 'Tìm trang',
  'vo.trang_nay': 'Trang này',
  'vo.khong_co_mang': 'Không có mạng',
  'vo.xem_ban_do_luu': 'Đang xem bản đồ lưu trên máy{luc}. Có mạng lại thì bấm F5 để đọc bản mới.',
  'vo.xem_ban_do_luu_luc': ' lúc {luc}',
  'vo.khong_mo_duoc': 'Không mở được giao diện',
  'vo.tai_lai_trang': 'Tải lại trang',
  'vo.dang_mo': 'Đang mở giao diện…',
  'vo.chua_co_dia_ban': 'Máy chủ chưa có địa bàn nào',
  'vo.them_xa_dau': 'Thêm xã / phường đầu tiên ở trang Quản trị.',
  'vo.mo_quan_tri': 'Mở trang Quản trị',
  'vo.tim_trang_mo_ta': 'Gõ tên trang, mã GCN, tên chủ hoặc tờ / thửa rồi Enter',
  'vo.tim_day': 'Tìm trang, mã GCN, tên chủ, tờ / thửa…',
  'vo.tim_ngan': 'Tìm trang…',
  'vo.dang_tim': 'Đang tìm…',
  'vo.khong_thay': 'Không thấy gì khớp “{tu}”',
  'vo.co_ban_moi': 'Có bản mới',
  'vo.co_ban_moi_mo_ta': 'Tải lại trang để dùng bản mới (thao tác chưa lưu sẽ mất).',
  'vo.tai_lai': 'Tải lại',
  'vo.khong_toi_duoc_may_chu': 'Không tới được máy chủ — kiểm mạng rồi tải lại trang (F5).',
  // nút chuyển ngôn ngữ / chế độ sáng tối (components/chung/NutNgonNguCheDo.vue)
  'nut.doi_ngon_ngu': 'Đổi ngôn ngữ sang {ngon_ngu}',
  'nut.ten_ngon_ngu_vi': 'Tiếng Việt',
  'nut.ten_ngon_ngu_en': 'English',
  'nut.che_do': 'Chế độ giao diện: {che_do} (bấm để đổi)',
  'nut.che_do_he_thong': 'theo hệ thống',
  'nut.che_do_sang': 'sáng',
  'nut.che_do_toi': 'tối',
  // thanh bên (components/chung/ThanhBen.vue; tên trang/nhóm + nhãn việc từ máy chủ vẫn tiếng Việt)
  'tb.mo_thanh_ben': 'Mở thanh bên',
  'tb.thu_thanh_ben': 'Thu gọn thanh bên',
  'tb.dang_chay': 'Đang chạy: {nhan} ({thoi_gian})',
  'tb.viec_gan_nhat': 'Việc gần nhất: {nhan} — {ket_qua}',
  'tb.xong': 'xong',
  'tb.dung_loi': 'dừng / có lỗi',
  // trang không có / chưa có giao diện (pages/[...duong_dan].vue)
  'trang404.chua_co_giao_dien': 'Trang này chưa có trên giao diện — báo người bảo trì.',
  'trang404.khong_co_trang': 'Không có trang này',
  'trang404.chon_trang': 'Chọn trang ở thanh bên.',
  'trang404.ve_trang_dau': 'Về trang đầu',
} as const

export type KhoaChu = keyof typeof CHU_VI

const CHU_EN: Record<KhoaChu, string> = {
  'vo.mo_danh_sach_trang': 'Open page list',
  'vo.tim_trang': 'Find page',
  'vo.trang_nay': 'This page',
  'vo.khong_co_mang': 'No network',
  'vo.xem_ban_do_luu': 'Viewing the map saved on this device{luc}. Press F5 when back online to load the latest.',
  'vo.xem_ban_do_luu_luc': ' at {luc}',
  'vo.khong_mo_duoc': 'Could not open the interface',
  'vo.tai_lai_trang': 'Reload page',
  'vo.dang_mo': 'Opening interface…',
  'vo.chua_co_dia_ban': 'The server has no locality yet',
  'vo.them_xa_dau': 'Add the first commune / ward on the Admin page.',
  'vo.mo_quan_tri': 'Open Admin page',
  'vo.tim_trang_mo_ta': 'Type a page name, certificate code, owner name or sheet / parcel, then Enter',
  'vo.tim_day': 'Find page, certificate code, owner name, sheet / parcel…',
  'vo.tim_ngan': 'Find page…',
  'vo.dang_tim': 'Searching…',
  'vo.khong_thay': 'Nothing matches “{tu}”',
  'vo.co_ban_moi': 'New version available',
  'vo.co_ban_moi_mo_ta': 'Reload the page to use the new version (unsaved work will be lost).',
  'vo.tai_lai': 'Reload',
  'vo.khong_toi_duoc_may_chu': 'Cannot reach the server — check the network and reload the page (F5).',
  'nut.doi_ngon_ngu': 'Switch language to {ngon_ngu}',
  'nut.ten_ngon_ngu_vi': 'Tiếng Việt',
  'nut.ten_ngon_ngu_en': 'English',
  'nut.che_do': 'Appearance: {che_do} (click to change)',
  'nut.che_do_he_thong': 'system',
  'nut.che_do_sang': 'light',
  'nut.che_do_toi': 'dark',
  'tb.mo_thanh_ben': 'Open sidebar',
  'tb.thu_thanh_ben': 'Collapse sidebar',
  'tb.dang_chay': 'Running: {nhan} ({thoi_gian})',
  'tb.viec_gan_nhat': 'Latest job: {nhan} — {ket_qua}',
  'tb.xong': 'done',
  'tb.dung_loi': 'stopped / failed',
  'trang404.chua_co_giao_dien': 'This page is not in the interface yet — tell the maintainer.',
  'trang404.khong_co_trang': 'Page not found',
  'trang404.chon_trang': 'Pick a page in the sidebar.',
  'trang404.ve_trang_dau': 'Back to home page',
}

export const CHU: Record<NgonNgu, Record<KhoaChu, string>> = { vi: CHU_VI, en: CHU_EN }

/** Ngôn ngữ đang dùng; mặc định tiếng Việt cho tới khi ganNgonNgu() đọc lựa chọn đã lưu (main.ts gọi trước khi vẽ). */
export const ngonNgu = ref<NgonNgu>('vi')

function laNgonNgu(v: unknown): v is NgonNgu {
  return v === 'vi' || v === 'en'
}

/** Đọc lựa chọn đã lưu (giá trị lạ / không đọc được localStorage → tiếng Việt) và gắn lang cho thẻ html. */
export function ganNgonNgu(): NgonNgu {
  let luu: string | null = null
  try { luu = localStorage.getItem(KHOA_LUU) } catch { /* trình duyệt chặn lưu trữ: dùng mặc định */ }
  ngonNgu.value = laNgonNgu(luu) ? luu : 'vi'
  document.documentElement.lang = ngonNgu.value
  return ngonNgu.value
}

/** Đổi ngôn ngữ ngay (không tải lại trang) và lưu lựa chọn cho lần mở sau. */
export function datNgonNgu(nn: NgonNgu): void {
  ngonNgu.value = nn
  document.documentElement.lang = nn
  try { localStorage.setItem(KHOA_LUU, nn) } catch { /* không lưu được thì chỉ đổi cho phiên này */ }
}

/**
 * Chuỗi hiển thị theo khóa, thay {ten} bằng thamSo.ten (thiếu tham số thì giữ nguyên {ten} để lộ chỗ sót).
 * Gọi trong template/computed thì tự vẽ lại khi đổi ngôn ngữ; gọi trong script thường thì lấy theo ngôn ngữ lúc gọi.
 */
export function chu(khoa: KhoaChu, thamSo?: Record<string, string | number>): string {
  const mau = CHU[ngonNgu.value][khoa] ?? CHU_VI[khoa]
  if (!thamSo) return mau
  return mau.replace(/\{(\w+)\}/g, (ca, ten: string) => (ten in thamSo ? String(thamSo[ten]) : ca))
}
