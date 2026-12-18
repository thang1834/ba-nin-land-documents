// Ngôn ngữ giao diện vi/en (15/12/2026 — #1046, đợt 3 ui-review): nền tảng i18n tự viết, không thêm thư viện.
// Chuỗi hiển thị tách thành khóa trong bảng CHU dưới đây; tiếng Việt là mặc định và là bản gốc (khóa mới thêm ở vi trước,
// en thiếu khóa thì TypeScript báo ngay vì en phải đủ mọi khóa của vi). Lựa chọn lưu ở localStorage của trình duyệt này
// (gtdd_ngon_ngu); đổi ngôn ngữ không tải lại trang — chu() đọc ref ngonNgu nên chỗ nào gọi trong template/computed
// tự vẽ lại. Phạm vi: vỏ ứng dụng (AppShell) + nút chuyển + thanh bên + trang 404; các trang còn lại chuyển dần theo khóa, thông báo
// lỗi máy chủ có mã `ma` ổn định được dịch ở cauLoiMayChu (#1046); mã chưa có bản dịch giữ câu gốc tiếng Việt.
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
  // lỗi máy chủ theo mã ổn định `ma` (api/client.ts LoiApi; câu gốc tiếng Việt giữ nguyên ở bản vi)
  'loi.chua_dang_nhap': 'Chưa đăng nhập hoặc hết phiên — đăng nhập lại.',
  'loi.token_sai': 'Phiên đăng nhập không hợp lệ — đăng nhập lại.',
  'loi.chua_duoc_cap': 'Tài khoản chưa được cấp quyền — hỏi quản trị viên.',
  'loi.khong_du_quyen': 'Bạn không có quyền với địa bàn này — hỏi quản trị viên.',
  'loi.khac_nguon': 'Yêu cầu bị chặn vì không gửi từ trang của máy chủ — tải lại trang rồi thử lại.',
  'loi.can_cap_nhat': 'Ứng dụng đã cũ — cập nhật rồi thử lại.',
  'loi.csdl_loi': 'Không tới được cơ sở dữ liệu — đợi một lát rồi thử lại.',
  'loi.qua_tai': 'Máy chủ đang bận — đợi vài giây rồi thử lại.',
  'loi.kho_chua_tai_duoc': 'Tệp đang ở kho lưu trữ nhưng lúc này chưa tải về được — thử lại sau.',
  'loi.loi_chuong_trinh': 'Máy chủ gặp lỗi không lường trước — mã lỗi {ma_loi}',
  'loi.du_lieu_sai': 'Dữ liệu gửi lên thiếu hoặc sai kiểu{truong}',
  'loi.khong_co': 'Không có địa chỉ này trên máy chủ.',
  'loi.sai_phuong_thuc': 'Địa chỉ này không nhận kiểu yêu cầu đó.',
  'loi.du_lieu_doi': 'Dữ liệu đã bị người khác sửa — tải lại rồi thử lại.',
  'loi.da_co': 'Dữ liệu này đã có.',
  'loi.qua_lon': 'Tệp hoặc nội dung gửi lên quá lớn.',
  'loi.qua_nhieu_lan': 'Thao tác quá nhanh — đợi {giay} rồi thử lại.',
  'loi.mat_ket_noi': 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.',
  'loi.loi_trinh_duyet': 'Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.',
  'loi.chua_co_dia_ban': 'Máy chủ chưa có địa bàn nào — hỏi quản trị viên.',
  'loi.chua_cap_dia_ban': 'Tài khoản chưa được cấp địa bàn — hỏi quản trị viên.',
  'loi.chua_chon_dia_ban': 'Chưa chọn địa bàn.',
  'loi.thieu_thon': 'Chọn thôn / tổ dân phố trước.',
  'loi.thieu_ma': 'Nhập mã hồ sơ.',
  'loi.chua_dang_xuat': 'Chưa đăng xuất được — máy chủ chưa xác nhận. Kiểm mạng rồi bấm Đăng xuất lại.',
  'loi.may_chu_ban': 'Máy chủ đang bận hoặc đang cập nhật — đợi một lát rồi thử lại.',
  'loi.khac': 'Máy chủ trung tâm báo lỗi — thử lại.',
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
  'loi.chua_dang_nhap': 'Not signed in or session expired — sign in again.',
  'loi.token_sai': 'Invalid sign-in session — sign in again.',
  'loi.chua_duoc_cap': 'This account has not been granted access — ask an administrator.',
  'loi.khong_du_quyen': 'You do not have access to this locality — ask an administrator.',
  'loi.khac_nguon': 'Request blocked because it did not come from the server page — reload and try again.',
  'loi.can_cap_nhat': 'The app is out of date — update it and try again.',
  'loi.csdl_loi': 'Cannot reach the database — wait a moment and try again.',
  'loi.qua_tai': 'The server is busy — wait a few seconds and try again.',
  'loi.kho_chua_tai_duoc': 'The file is in storage but cannot be downloaded right now — try again later.',
  'loi.loi_chuong_trinh': 'Unexpected server error — error code {ma_loi}',
  'loi.du_lieu_sai': 'Submitted data is missing or has the wrong type{truong}',
  'loi.khong_co': 'This address does not exist on the server.',
  'loi.sai_phuong_thuc': 'This address does not accept that request type.',
  'loi.du_lieu_doi': 'Someone else changed this data — reload and try again.',
  'loi.da_co': 'This data already exists.',
  'loi.qua_lon': 'The uploaded file or content is too large.',
  'loi.qua_nhieu_lan': 'Too many attempts — wait {giay} and try again.',
  'loi.mat_ket_noi': 'Cannot connect to the server — check the network and try again.',
  'loi.loi_trinh_duyet': 'Browser error — reload the page (F5) and try again.',
  'loi.chua_co_dia_ban': 'The server has no locality yet — ask an administrator.',
  'loi.chua_cap_dia_ban': 'This account has not been assigned a locality — ask an administrator.',
  'loi.chua_chon_dia_ban': 'No locality selected.',
  'loi.thieu_thon': 'Select a village / residential group first.',
  'loi.thieu_ma': 'Enter the dossier code.',
  'loi.chua_dang_xuat': 'Could not sign out — the server has not confirmed. Check the network and sign out again.',
  'loi.may_chu_ban': 'The server is busy or updating — wait a moment and try again.',
  'loi.khac': 'The central server reported an error — try again.',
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


const KHOA_THEO_MA_LOI: Record<string, KhoaChu> = {
  chua_dang_nhap: 'loi.chua_dang_nhap',
  token_sai: 'loi.token_sai',
  chua_duoc_cap: 'loi.chua_duoc_cap',
  khong_du_quyen: 'loi.khong_du_quyen',
  khac_nguon: 'loi.khac_nguon',
  can_cap_nhat: 'loi.can_cap_nhat',
  csdl_loi: 'loi.csdl_loi',
  qua_tai: 'loi.qua_tai',
  kho_chua_tai_duoc: 'loi.kho_chua_tai_duoc',
  loi_chuong_trinh: 'loi.loi_chuong_trinh',
  du_lieu_sai: 'loi.du_lieu_sai',
  khong_co: 'loi.khong_co',
  sai_phuong_thuc: 'loi.sai_phuong_thuc',
  du_lieu_doi: 'loi.du_lieu_doi',
  da_co: 'loi.da_co',
  qua_lon: 'loi.qua_lon',
  tep_qua_lon: 'loi.qua_lon',
  qua_nhieu_lan: 'loi.qua_nhieu_lan',
  mat_ket_noi_trung_tam: 'loi.mat_ket_noi',
  loi_trinh_duyet: 'loi.loi_trinh_duyet',
  chua_co_dia_ban_trung_tam: 'loi.chua_co_dia_ban',
  chua_cap_dia_ban_trung_tam: 'loi.chua_cap_dia_ban',
  chua_chon_dia_ban: 'loi.chua_chon_dia_ban',
  thieu_thon: 'loi.thieu_thon',
  thieu_ma: 'loi.thieu_ma',
  chua_dang_xuat: 'loi.chua_dang_xuat',
}

/**
 * Câu lỗi hiển thị theo mã máy ổn định (#1046). Tiếng Việt giữ nguyên câu gốc của máy chủ để không mất chi tiết nghiệp vụ;
 * English dùng bản dịch theo `ma`, mã chưa dịch thì suy theo HTTP status, cuối cùng mới giữ câu gốc.
 */
export function cauLoiMayChu(
  ma: string,
  status: number,
  loiGoc: string,
  than: Record<string, unknown> = {},
  doi: number | null = null,
): string {
  if (ngonNgu.value === 'vi') return loiGoc
  const giayDoi = doi ?? (typeof than.thu_lai_sau === 'number' ? than.thu_lai_sau : null)
  const truong = Array.isArray(than.truong) && than.truong.length ? `: ${than.truong.join(', ')}` : ''
  const thamSo = {
    ma_loi: String(than.ma_loi || status),
    truong,
    giay: giayDoi ? `${giayDoi} seconds` : 'a moment',
  }
  const khoa = KHOA_THEO_MA_LOI[ma]
  if (khoa) return chu(khoa, thamSo)
  if (status === 401) return chu('loi.chua_dang_nhap')
  if (status === 403) return chu('loi.khong_du_quyen')
  if (status === 404) return chu('loi.khong_co')
  if (status === 405) return chu('loi.sai_phuong_thuc')
  if (status === 409) return chu('loi.du_lieu_doi')
  if (status === 413) return chu('loi.qua_lon')
  if (status === 422) return chu('loi.du_lieu_sai', thamSo)
  if (status === 429) return chu('loi.qua_nhieu_lan', thamSo)
  if (status === 502 || status === 503 || status === 504) return chu('loi.may_chu_ban')
  if (status >= 500) return chu('loi.loi_chuong_trinh', thamSo)
  return loiGoc || chu('loi.khac')
}
