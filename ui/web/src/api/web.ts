// Bản web (GĐ9 — docs/ban-web.md): cùng bản dựng giao diện, máy chủ trung tâm phục vụ ở /lam-viec/ (trung_tam/routers/web.py) với
// <base href="/lam-viec/">. Trang chạy dưới /lam-viec/ → CHẾ ĐỘ WEB:
// - không có máy chủ giao diện trên máy (8501): khung trang không gọi /api/… của máy (client.ts từ chối ngay bằng câu CHI_TRONG_APP),
//   danh sách trang cố định (TRANG_WEB), ô Địa bàn lấy danh sách địa bàn được cấp trên máy chủ trung tâm, ô Thôn / TDP lấy thôn của
//   địa bàn đang chọn ở đó (17/11/2026 — nhớ thôn mở lần trước theo từng địa bàn trên máy này);
// - Nơi làm luôn = Máy chủ trung tâm (noi-lam.ts);
// - đăng nhập bằng Google Identity Services trên trang (DangNhapWeb.vue) → ID token → POST /api/v1/dang-nhap/google (thiết bị loại
//   `web`, hạn 7 ngày tính từ lần dùng cuối — máy chủ tự gia hạn). Chuỗi phiên giữ trong localStorage của máy (19/11/2026, người dùng:
//   "Nhớ máy, 7 ngày tự gia hạn"): mọi thẻ dùng chung, đóng trình duyệt vẫn còn; Đăng xuất / hết phiên thì bỏ. Đăng nhập bằng mã ghép
//   (trang Điện thoại) vẫn chỉ giữ trong sessionStorage của thẻ. Mọi lời gọi gửi bằng header Authorization (không cookie → không CSRF).
//   Hết phiên (401) → về màn đăng nhập.
// - TRONG APP Bá Nin 0.7.0 (cửa sổ app mở /lam-viec/ — `trongAppWeb`): không nút Google (Google chặn đăng nhập trong webview nhúng);
//   phiên là phiên của app (trung-tam.ts → lệnh phien_trung_tam), đăng nhập / đăng xuất / cập nhật xin trang của app làm (`veVo`).
//   Có thêm trang Cài đặt (khối App Bá Nin: tài khoản, bản app, Kiểm tra bản mới / Cập nhật).
import { reactive } from 'vue'
import { trongApp } from './app-ba-nin'
import { LoiApi } from './client'
import { laWeb } from './la-web'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh, type Trang } from './trang-thai'
import { trungTam, type DiaBanTt } from './trung-tam'

export { CHI_TRONG_APP, GOC_WEB, laWeb } from './la-web'
export const KHOA_PHIEN = 'banin_web_phien'
export const KHOA_NGUOI = 'banin_web_nguoi'
export const KHOA_THIET_BI = 'banin_web_thiet_bi'
export const KHOA_DIA_BAN = 'banin_web_dia_ban'
export const KHOA_THON = 'banin_web_thon'
export const CHUA_BAT_DANG_NHAP = 'Máy chủ chưa bật đăng nhập bản web — báo quản trị viên.'
export const MAT_KET_NOI_WEB = 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'

/** Trạng thái của bản web: AppShell hiện màn đăng nhập khi `canDangNhap`; `dsDiaBan` = địa bàn được cấp trên máy chủ (ô Địa bàn);
 *  `dsThon` = thôn của địa bàn đang chọn trên máy chủ, theo thứ tự khai (ô Thôn / TDP — `napThonWeb`). */
export const web = reactive({ canDangNhap: false, email: '', dsDiaBan: [] as DiaBanTt[], dsThon: [] as string[] })

const doc = (s: Storage | undefined, k: string) => { try { return s?.getItem(k) ?? null } catch { return null } }
const ghi = (s: Storage | undefined, k: string, v: string | null) => {
  try {
    if (v === null) s?.removeItem(k)
    else s?.setItem(k, v)
  } catch { /* trình duyệt chặn lưu */ }
}
const phienTab = () => (typeof sessionStorage === 'undefined' ? undefined : sessionStorage)
const nhoMay = () => (typeof localStorage === 'undefined' ? undefined : localStorage)

/** Bản web đang chạy trong cửa sổ app Bá Nin (app 0.7.0): có lệnh Tauri của app. */
export const trongAppWeb = () => laWeb() && trongApp()

/** Phiên của thẻ (mã ghép) đứng trước phiên nhớ trên máy (đăng nhập Google). */
export function phienWeb(): string | null {
  return doc(phienTab(), KHOA_PHIEN) ?? doc(nhoMay(), KHOA_PHIEN)
}

/** Ghi / bỏ phiên. `nhoMay`: giữ trên máy (localStorage, mọi thẻ) — false: chỉ thẻ này (sessionStorage). Bỏ (hết phiên, đăng xuất)
 *  thì bỏ cả hai nơi → màn đăng nhập. */
export function datPhienWeb(phien: string | null, email = '', nhoMayNay = true) {
  for (const s of [phienTab(), nhoMay()]) {
    const dung = phien !== null && (s === nhoMay()) === nhoMayNay
    ghi(s, KHOA_PHIEN, dung ? phien : null)
    ghi(s, KHOA_NGUOI, dung ? email : null)
  }
  web.email = phien ? email : ''
  web.canDangNhap = !phien
}

export function napNguoiWeb() {
  web.email = (doc(phienTab(), KHOA_PHIEN) ? doc(phienTab(), KHOA_NGUOI) : doc(nhoMay(), KHOA_NGUOI)) ?? ''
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

/** ID token của Google → phiên máy chủ (thiết bị loại web; dùng lại thiết bị lần trước của máy này nếu còn), nhớ trên máy. */
export async function dangNhapGoogle(idToken: string) {
  const tbCu = Number(doc(nhoMay(), KHOA_THIET_BI)) || undefined
  const r = await goiKhongPhien<{ phien: string; thiet_bi_id: number; nguoi: { email: string } }>('POST', '/api/v1/dang-nhap/google', {
    id_token: idToken, thiet_bi: { ten: tenThietBi(), loai: 'web' }, thiet_bi_id: tbCu })
  ghi(nhoMay(), KHOA_THIET_BI, String(r.thiet_bi_id))
  datPhienWeb(r.phien, r.nguoi?.email ?? '')
}

/** Mã ghép trong mã QR của trang Tiếp nhận / Nhập đơn (trang Điện thoại — components/chup) → phiên của CÙNG người tạo mã (thiết bị loại web,
 *  chỉ giữ trong thẻ — điện thoại quét mã không nhớ phiên qua lần mở sau) → địa bàn của mã (null: mã không kèm địa bàn). Mã dùng một lần, hạn 10 phút. */
export async function dangNhapMaGhep(ma: string): Promise<number | null> {
  const tbCu = Number(doc(nhoMay(), KHOA_THIET_BI)) || undefined
  const r = await goiKhongPhien<{ phien: string; thiet_bi_id: number; nguoi: { email: string }; dia_ban_id: number | null }>('POST',
    '/api/v1/dang-nhap/ma-ghep', { ma, thiet_bi: { ten: tenThietBi(), loai: 'web' }, thiet_bi_id: tbCu })
  ghi(nhoMay(), KHOA_THIET_BI, String(r.thiet_bi_id))
  datPhienWeb(r.phien, r.nguoi?.email ?? '', false)
  return r.dia_ban_id ?? null
}

// ------------------------------------------------------------------------------------------------ khung trang của bản web
const trang = (ma: string, tieu_de: string, nhom: string, bieu_tuong: string, duong_dan = `/${ma}`): Trang =>
  ({ ma, tieu_de, nhom, bieu_tuong, duong_dan, mac_dinh: duong_dan === '/', can_dia_ban: true, can_kho: false })

/** Trang có trên bản web — các trang làm đủ trên máy chủ trung tâm (việc nặng ở máy thợ), cùng thứ tự / nhóm với app (ui/api/trang.py).
 *  GĐ9-1: Rà soát OCR, Sổ theo dõi, Bản đồ; GĐ9-2: Chạy bước Excel ('/', Bước 1 ở máy thợ), Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy
 *  bước OCR (Bước 4 ở máy thợ). Trang Quản trị thêm lúc khởi động khi Gmail là quản trị viên (quan-tri-goi.ts themTrangQuanTri).
 *  Nhập đơn đăng ký: phiên GĐ9-3 thêm khi trang chạy được trên web. Hỏi đáp (16/11/2026): nội dung từ máy chủ trung tâm
 *  (/api/v1/hoi-dap). Tiến độ (17/11/2026): số liệu, tab Theo thời gian và tab Báo cáo ngày từ máy chủ trung tâm
 *  (components/tien_do/nguon.ts). Cài đặt chỉ khi chạy trong app (noi-lam.ts themTrangCaiDat). */
export const TRANG_WEB: Trang[] = [
  trang('tien_do', 'Tiến độ', 'Tổng quan', 'monitoring'),
  trang('luong_excel', 'Chạy bước Excel', 'Luồng Excel đất đai', 'table_chart', '/'),
  trang('so_theo_doi', 'Sổ theo dõi', 'Luồng Excel đất đai', 'menu_book'),
  trang('ban_do', 'Bản đồ', 'Luồng Excel đất đai', 'map'),
  trang('nhap_don', 'Nhập đơn đăng ký', 'Luồng hồ sơ quét (OCR)', 'edit_document'),
  trang('tiep_nhan', 'Tiếp nhận hồ sơ', 'Luồng hồ sơ quét (OCR)', 'photo_camera'),
  trang('doi_ten_gcn', 'Đổi tên theo mã GCN', 'Luồng hồ sơ quét (OCR)', 'drive_file_rename_outline'),
  trang('luong_ocr', 'Chạy bước OCR', 'Luồng hồ sơ quét (OCR)', 'document_scanner'),
  trang('ra_soat_ocr', 'Rà soát OCR', 'Luồng hồ sơ quét (OCR)', 'fact_check'),
  { ...trang('huong_dan', 'Hỏi đáp', 'Tài liệu', 'help'), can_dia_ban: false },
]

/** Mục trang Quản trị có trên bản web, đều đọc / ghi máy chủ trung tâm: năm mục địa bàn (Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn /
 *  TDP, Tờ bản đồ — 16/11/2026, /api/v1/quan-tri-dia-ban qua components/quan_tri_dia_ban/nguon.ts), Bộ bản đồ (bộ / .dgn trên máy chủ, đọc
 *  ở máy thợ) và ba mục máy chủ trung tâm (không có Địa chỉ máy chủ — cài đặt của app). Nhóm Kho Drive, Đóng gói đọc / ghi file trên máy →
 *  chỉ ở giao diện trên máy. /quan_tri mở Tổng quan như bản trên máy; mục không có trên web thì về mục đầu danh sách. */
export const MUC_QUAN_TRI_WEB = ['tong_quan', 'tinh', 'xa', 'thon', 'bo_ban_do', 'to', 'tt_nguoi_dung', 'tt_thiet_bi', 'tt_nhat_ky'] as const

export function khoiDongWeb(): KhoiDong {
  return { ma_ban: '', phien_ban: '', ban_phat_hanh: true, chi_ra_soat: false, chi_doi_ten: false, khong_ocr: true, che_do_kho: 'local',
    trang: TRANG_WEB.map(t => ({ ...t })), thu_muc_data: '', nap_lai: '', nap_lai_loi: false, can_khoi_dong_lai: false }
}

/** Ngữ cảnh của bản web: địa bàn đang chọn trong danh sách được cấp trên máy chủ (mã `tinh/xa` — trang ghép địa bàn máy chủ theo mã) và
 *  thôn đang chọn ('' = cả xã; không truyền → thôn mở lần trước của địa bàn đó trên máy này). Như ngữ cảnh của bản trên máy
 *  (ui/api/ngu_canh.py): bản có ô Thôn / TDP, tên thẻ trình duyệt chỉ ghi địa bàn. */
export function nguCanhWeb(db: DiaBanTt | null, tdp = db ? thonDaNho(db.ma) : ''): NguCanh {
  return { dia_ban: db?.ma ?? null, ten_tinh: db?.ten_tinh ?? '', ten_xa: db?.ten_xa ?? '', tdp: db ? tdp : '', co_o_thon: true,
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

// ------------------------------------------------------------------------------------------------ ô Thôn / TDP của bản web
/** Thôn mở lần trước trên máy này, nhớ THEO TỪNG ĐỊA BÀN: {mã địa bàn: tên thôn} (cả xã thì không có dòng). */
function bangThon(): Record<string, string> {
  try {
    const d: unknown = JSON.parse(doc(nhoMay(), KHOA_THON) ?? '{}')
    return d && typeof d === 'object' && !Array.isArray(d) ? d as Record<string, string> : {}
  } catch { return {} }
}

export function thonDaNho(ma: string): string {
  const t = bangThon()[ma]
  return typeof t === 'string' ? t : ''
}

export function nhoThon(ma: string, tdp: string) {
  const b = bangThon()
  if (tdp) b[ma] = tdp
  else delete b[ma]
  ghi(nhoMay(), KHOA_THON, JSON.stringify(b))
}

let lanThon = 0
let maThon: string | null = null
/** Đọc danh sách thôn của địa bàn đang chọn trên máy chủ trung tâm (GET /api/v1/dia-ban/{id}/thon) → `web.dsThon`. Thôn đang chọn không
 *  còn trong danh sách (quản trị viên vừa xóa / đổi tên, hay thôn nhớ từ lần trước đã bỏ) → về cả xã, bỏ nhớ; `doi` như `datNguCanh`. */
export async function napThonWeb(doi = true) {
  const lan = ++lanThon
  const db = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban) ?? null
  if ((db?.ma ?? null) !== maThon) web.dsThon = []          // địa bàn khác: không để danh sách của địa bàn trước
  maThon = db?.ma ?? null
  if (!db) return
  const ds = (await trungTam.get<{ ten: string }[]>(`/api/v1/dia-ban/${db.id}/thon`)).map(t => t.ten)
  if (lan !== lanThon || trangThai.nguCanh?.dia_ban !== db.ma) return       // đã đổi địa bàn trong lúc đọc
  web.dsThon = ds
  const tdp = trangThai.nguCanh.tdp
  if (tdp && !ds.includes(tdp)) {
    nhoThon(db.ma, '')
    datNguCanh(nguCanhWeb(db, ''), doi)
  }
}
