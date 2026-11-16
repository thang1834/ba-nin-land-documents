// Bản web (GĐ9 — docs/ban-web.md): cùng bản dựng giao diện, máy chủ trung tâm phục vụ ở /lam-viec/ (trung_tam/routers/web.py) với
// <base href="/lam-viec/">. Trang chạy dưới /lam-viec/ → CHẾ ĐỘ WEB:
// - không có máy chủ giao diện trên máy (8501): khung trang không gọi /api/… của máy (client.ts từ chối ngay bằng câu CHI_TRONG_APP),
//   danh sách trang cố định (TRANG_WEB), ô Địa bàn lấy danh sách địa bàn được cấp trên máy chủ trung tâm;
// - Nơi làm luôn = Máy chủ trung tâm (noi-lam.ts);
// - đăng nhập bằng Google Identity Services trên trang (DangNhapWeb.vue) → ID token → POST /api/v1/dang-nhap/google (thiết bị loại
//   `web`, phiên 12 giờ). Chuỗi phiên giữ trong sessionStorage của thẻ: F5 còn, đóng thẻ là hết; mọi lời gọi gửi bằng header
//   Authorization (không cookie → không CSRF). Hết phiên (401) → về màn đăng nhập.
import { reactive } from 'vue'
import { LoiApi } from './client'
import type { KhoiDong, NguCanh, Trang } from './trang-thai'
import type { DiaBanTt } from './trung-tam'

export { CHI_TRONG_APP, GOC_WEB, laWeb } from './la-web'
export const KHOA_PHIEN = 'banin_web_phien'
export const KHOA_NGUOI = 'banin_web_nguoi'
export const KHOA_THIET_BI = 'banin_web_thiet_bi'
export const KHOA_DIA_BAN = 'banin_web_dia_ban'
export const CHUA_BAT_DANG_NHAP = 'Máy chủ chưa bật đăng nhập bản web — báo quản trị viên.'
export const MAT_KET_NOI_WEB = 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'

/** Trạng thái đăng nhập của bản web: AppShell hiện màn đăng nhập khi `canDangNhap`. */
export const web = reactive({ canDangNhap: false, email: '' })

const doc = (s: Storage | undefined, k: string) => { try { return s?.getItem(k) ?? null } catch { return null } }
const ghi = (s: Storage | undefined, k: string, v: string | null) => {
  try {
    if (v === null) s?.removeItem(k)
    else s?.setItem(k, v)
  } catch { /* trình duyệt chặn lưu */ }
}
const phienTab = () => (typeof sessionStorage === 'undefined' ? undefined : sessionStorage)
const nhoMay = () => (typeof localStorage === 'undefined' ? undefined : localStorage)

export function phienWeb(): string | null {
  return doc(phienTab(), KHOA_PHIEN)
}

/** Ghi / bỏ phiên của thẻ. Bỏ (hết phiên, đăng xuất) → màn đăng nhập. */
export function datPhienWeb(phien: string | null, email = '') {
  ghi(phienTab(), KHOA_PHIEN, phien)
  ghi(phienTab(), KHOA_NGUOI, phien ? email : null)
  web.email = phien ? email : ''
  web.canDangNhap = !phien
}

export function napNguoiWeb() {
  web.email = doc(phienTab(), KHOA_NGUOI) ?? ''
}

// ------------------------------------------------------------------------------------------------ gọi máy chủ không cần phiên
let fetchHam: typeof fetch = (...a) => fetch(...a)
/** Chỉ cho test. */
export function _datFetchWeb(f: typeof fetch) {
  fetchHam = f
}

async function goiKhongPhien<T>(method: string, duong: string, than?: unknown): Promise<T> {
  let r: Response
  try {
    r = await fetchHam(duong, { method, headers: { Accept: 'application/json', ...(than ? { 'Content-Type': 'application/json' } : {}) },
      body: than ? JSON.stringify(than) : undefined })
  } catch {
    throw new LoiApi(0, 'mat_ket_noi_trung_tam', MAT_KET_NOI_WEB)
  }
  let tra: Record<string, unknown> = {}
  try {
    tra = await r.json()
  } catch { /* không phải JSON */ }
  if (!r.ok) throw new LoiApi(r.status, String(tra.ma ?? 'loi_http'), String(tra.loi ?? 'Máy chủ báo lỗi — thử lại.'), tra)
  return tra as T
}

/** Client OAuth Web cho nút Đăng nhập bằng Google ('' = máy chủ chưa bật đăng nhập web). */
export async function clientGoogle(): Promise<string> {
  return (await goiKhongPhien<{ google_client_id: string }>('GET', '/api/v1/web/cau-hinh')).google_client_id ?? ''
}

/** Tên thiết bị máy chủ ghi (trang Quản trị → Thiết bị): "Trình duyệt · Windows". */
export function tenThietBi(ua = typeof navigator === 'undefined' ? '' : navigator.userAgent): string {
  const he = /Android/i.test(ua) ? 'Android' : /iPhone|iPad/i.test(ua) ? 'iPhone' : /Windows/i.test(ua) ? 'Windows'
    : /Mac OS/i.test(ua) ? 'Mac' : /Linux/i.test(ua) ? 'Linux' : ''
  return he ? `Trình duyệt · ${he}` : 'Trình duyệt'
}

/** ID token của Google → phiên máy chủ (thiết bị loại web; dùng lại thiết bị lần trước của máy này nếu còn). */
export async function dangNhapGoogle(idToken: string) {
  const tbCu = Number(doc(nhoMay(), KHOA_THIET_BI)) || undefined
  const r = await goiKhongPhien<{ phien: string; thiet_bi_id: number; nguoi: { email: string } }>('POST', '/api/v1/dang-nhap/google', {
    id_token: idToken, thiet_bi: { ten: tenThietBi(), loai: 'web' }, thiet_bi_id: tbCu })
  ghi(nhoMay(), KHOA_THIET_BI, String(r.thiet_bi_id))
  datPhienWeb(r.phien, r.nguoi?.email ?? '')
}

// ------------------------------------------------------------------------------------------------ khung trang của bản web
const trang = (ma: string, tieu_de: string, nhom: string, bieu_tuong: string): Trang =>
  ({ ma, tieu_de, nhom, bieu_tuong, duong_dan: `/${ma}`, mac_dinh: false, can_dia_ban: true, can_kho: false })

/** Trang có trên bản web (GĐ9-1): các trang đã làm đủ trên máy chủ trung tâm. Trang đầu tiên là trang mở khi vào /lam-viec/. */
export const TRANG_WEB: Trang[] = [
  trang('ra_soat_ocr', 'Rà soát OCR', 'Luồng hồ sơ quét (OCR)', 'fact_check'),
  trang('so_theo_doi', 'Sổ theo dõi', 'Luồng Excel đất đai', 'menu_book'),
  trang('ban_do', 'Bản đồ', 'Luồng Excel đất đai', 'map'),
]

export function khoiDongWeb(): KhoiDong {
  return { ma_ban: '', phien_ban: '', ban_phat_hanh: true, chi_ra_soat: false, chi_doi_ten: false, khong_ocr: true, che_do_kho: 'local',
    trang: TRANG_WEB.map(t => ({ ...t })), thu_muc_data: '', nap_lai: '', nap_lai_loi: false, can_khoi_dong_lai: false }
}

/** Ngữ cảnh của bản web: địa bàn đang chọn trong danh sách được cấp trên máy chủ (mã `tinh/xa` — trang ghép địa bàn máy chủ theo mã). */
export function nguCanhWeb(db: DiaBanTt | null): NguCanh {
  return { dia_ban: db?.ma ?? null, ten_tinh: db?.ten_tinh ?? '', ten_xa: db?.ten_xa ?? '', tdp: '', co_o_thon: false,
    co_o_dia_ban: true, tieu_de_tab: db ? `Bá Nin · ${db.ten_xa}` : 'Bá Nin', dang_chay: false }
}

/** Địa bàn mở lần trước trên máy này (theo mã), không có / không còn được cấp thì địa bàn đầu danh sách. */
export function chonDiaBanDau(ds: DiaBanTt[]): DiaBanTt | null {
  const ma = doc(nhoMay(), KHOA_DIA_BAN)
  return ds.find(d => d.ma === ma) ?? ds[0] ?? null
}

export function nhoDiaBan(ma: string) {
  ghi(nhoMay(), KHOA_DIA_BAN, ma)
}
