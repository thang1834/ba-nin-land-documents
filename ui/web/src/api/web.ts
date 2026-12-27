// Bản web (GĐ9 — docs/ban-web.md): máy chủ trung tâm phục vụ giao diện ở /lam-viec/ (trung_tam/routers/web.py) với
// <base href="/lam-viec/">. Từ 24/11/2026 đây là giao diện DUY NHẤT (giao diện cục bộ 8501 trên máy đã gỡ):
// - danh sách trang cố định (TRANG_WEB), ô Địa bàn lấy danh sách địa bàn được cấp trên máy chủ trung tâm, ô Thôn / TDP lấy thôn của
//   địa bàn đang chọn ở đó (17/11/2026 — nhớ thôn mở lần trước theo từng địa bàn trên máy này);
// - đăng nhập bằng Google Identity Services trên trang (DangNhapWeb.vue) → ID token → POST /api/v1/dang-nhap/google (thiết bị loại
//   `web`, hạn 7 ngày tính từ lần dùng cuối — máy chủ tự gia hạn, tối đa 30 ngày từ lúc đăng nhập; mỗi 24 giờ máy chủ đổi chuỗi phiên).
//   Từ 01/12/2026 (BM-8 bước hai) chuỗi phiên nằm trong cookie HttpOnly máy chủ đặt (`cookie: true` lúc đăng nhập — trung_tam/xac_thuc.py):
//   script của trang không đọc được, mọi thẻ dùng chung, lời gọi cùng tên miền tự mang cookie; máy chủ đổi chuỗi bằng Set-Cookie. Trang chỉ
//   nhớ một DẤU ĐĂNG NHẬP (chuỗi ngẫu nhiên của trang, không phải chuỗi phiên) + Gmail trong localStorage để biết có hiện màn đăng nhập
//   không (19/11/2026, người dùng: "Nhớ máy, 7 ngày tự gia hạn"). Đăng nhập bằng mã ghép (trang Điện thoại) là cookie của phiên trình
//   duyệt (đóng trình duyệt là hết). Đăng xuất: máy chủ xóa cookie. Hết phiên (401) → về màn đăng nhập. Chuỗi phiên giao diện cũ còn
//   trong localStorage / sessionStorage → đổi sang cookie một lần (chuyenPhienCu).
// - TRONG APP Bá Nin (cửa sổ app mở /lam-viec/ — `trongApp`): không nút Google (Google chặn đăng nhập trong webview nhúng);
//   phiên là phiên của app (trung-tam.ts → lệnh phien_trung_tam), đăng nhập / đăng xuất / cập nhật xin trang của app làm (`veVo`).
//   Có thêm trang Cài đặt (khối App Bá Nin: tài khoản, bản app, Kiểm tra bản mới / Cập nhật).
import { reactive } from 'vue'
import { donKhiDangNhap } from '../components/chup/hang-doi-gui'
import { donNhoNguoi } from '../components/chung/nho-nguoi'
import { trongApp } from './app-ba-nin'
import { LoiApi } from './client'
import { xoaDuLieuNgoaiTuyen } from './ngoai-tuyen'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh, type Trang } from './trang-thai'
import { trungTam, type DiaBanTt } from './trung-tam'
import { chu, type KhoaChu } from '../ngon-ngu'

/** Gốc đường dẫn của bản web trên máy chủ trung tâm (khung trang lưu cho bản đồ không cần mạng — ngoai-tuyen.ts). */
export const GOC_WEB = '/lam-viec/'
/** Dấu đăng nhập của trình duyệt (localStorage) — chuỗi ngẫu nhiên mỗi lần đăng nhập, không phải chuỗi phiên. */
export const KHOA_DAU = 'banin_web_dau'
/** Chuỗi phiên của giao diện trước 01/12/2026 (localStorage: Google; sessionStorage: mã ghép) — chỉ còn để đổi sang cookie. */
export const KHOA_PHIEN_CU = 'banin_web_phien'
export const KHOA_NGUOI = 'banin_web_nguoi'
export const KHOA_THIET_BI = 'banin_web_thiet_bi'
export const KHOA_DIA_BAN = 'banin_web_dia_ban'
export const KHOA_THON = 'banin_web_thon'

/** Trạng thái của bản web: AppShell hiện màn đăng nhập khi `canDangNhap`; `dsDiaBan` = địa bàn được cấp trên máy chủ (ô Địa bàn);
 *  `dsThon` = thôn của địa bàn đang chọn trên máy chủ, theo thứ tự khai (ô Thôn / TDP — `napThonWeb`). */
export const web = reactive({ canDangNhap: false, email: '', dsDiaBan: [] as DiaBanTt[], dsThon: [] as string[] })

/** Cấp của địa bàn đang chọn ở ô Địa bàn làm việc ('Xã' / 'Phường' / 'Đặc khu'; '' chưa biết) — chữ Thôn / TDP theo cấp
 *  (components/chung/cap-don-vi.ts `chuThon`, 27/11/2026). Đọc trạng thái reactive: dùng trong computed / template. */
export const capXaDangChon = (): string => web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.cap_xa ?? ''

const doc = (s: Storage | undefined, k: string) => { try { return s?.getItem(k) ?? null } catch { return null } }
const ghi = (s: Storage | undefined, k: string, v: string | null) => {
  try {
    if (v === null) s?.removeItem(k)
    else s?.setItem(k, v)
  } catch { /* trình duyệt chặn lưu */ }
}
const phienTab = () => (typeof sessionStorage === 'undefined' ? undefined : sessionStorage)
const nhoMay = () => (typeof localStorage === 'undefined' ? undefined : localStorage)

/** Dấu đăng nhập của trình duyệt (không phải chuỗi phiên — chuỗi nằm trong cookie HttpOnly, trang không đọc được); null: chưa đăng nhập.
 *  Chỉ để biết có hiện màn đăng nhập không: máy chủ mới là nơi quyết phiên còn hay hết (401). */
export function phienWeb(): string | null {
  return doc(nhoMay(), KHOA_DAU)
}

/** Ghi / bỏ dấu đăng nhập (localStorage — mọi thẻ dùng chung, như cookie). Bỏ (hết phiên, đăng xuất) → màn đăng nhập, và bỏ luôn các
 *  bản nhớ mang dữ liệu hồ sơ của người đó (chung/nho-nguoi.ts: ô đang gõ dở của Rà soát OCR / Sổ theo dõi, đơn đang nhập dở — họ tên,
 *  số định danh) cùng bản đồ đã lưu trong app (ngoai-tuyen.ts) — không để lại cho người đăng nhập sau. Chuỗi phiên giao diện cũ (nếu
 *  còn) bị bỏ ở cả hai lần. */
export function datPhienWeb(dau: string | null, email = '') {
  if (dau === null) {
    donNhoNguoi()
    void xoaDuLieuNgoaiTuyen()
  }
  ghi(nhoMay(), KHOA_DAU, dau)
  ghi(nhoMay(), KHOA_NGUOI, dau === null ? null : email)
  for (const s of [phienTab(), nhoMay()]) ghi(s, KHOA_PHIEN_CU, null)
  ghi(phienTab(), KHOA_NGUOI, null)
  web.email = dau ? email : ''
  web.canDangNhap = !dau
  // ảnh chờ gửi của trang Điện thoại (IndexedDB): người khác đăng nhập trên trình duyệt này → bỏ ảnh của người trước. Hết phiên (401)
  // không bỏ — cùng người quét mã mới thì gửi tiếp; Đăng xuất bỏ hết (TaiKhoanWeb.vue).
  if (dau && email) void donKhiDangNhap(email)
}

/** Dấu đăng nhập mới (mỗi lần đăng nhập một dấu — trung-tam.ts nhận ra thẻ khác vừa đăng nhập lại khi 401). */
const dauMoi = () => crypto.randomUUID()

export function napNguoiWeb() {
  web.email = phienWeb() ? doc(nhoMay(), KHOA_NGUOI) ?? '' : ''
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
    throw new LoiApi(0, 'mat_ket_noi_trung_tam', chu('loi.mat_ket_noi'))
  }
  let tra: Record<string, unknown> = {}
  try {
    tra = await r.json()
  } catch { /* không phải JSON */ }
  if (!r.ok) throw new LoiApi(r.status, String(tra.ma ?? 'loi_http'), String(tra.loi ?? chu('loi.may_chu_bao_loi')), tra)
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
  return he ? chu('api.trinh_duyet_he', { he }) : chu('api.trinh_duyet')
}

/** ID token của Google → phiên máy chủ trong cookie HttpOnly (thiết bị loại web; dùng lại thiết bị lần trước của máy này nếu còn). */
export async function dangNhapGoogle(idToken: string) {
  const tbCu = Number(doc(nhoMay(), KHOA_THIET_BI)) || undefined
  const r = await goiKhongPhien<{ thiet_bi_id: number; nguoi: { email: string } }>('POST', '/api/v1/dang-nhap/google', {
    id_token: idToken, thiet_bi: { ten: tenThietBi(), loai: 'web' }, thiet_bi_id: tbCu, cookie: true })
  ghi(nhoMay(), KHOA_THIET_BI, String(r.thiet_bi_id))
  datPhienWeb(dauMoi(), r.nguoi?.email ?? '')
}

/** Mã ghép trong mã QR của trang Tiếp nhận / Nhập đơn (trang Điện thoại — components/chup) → phiên của CÙNG người tạo mã (thiết bị loại web,
 *  cookie của phiên trình duyệt — điện thoại quét mã không nhớ phiên qua lần mở trình duyệt sau) → địa bàn của mã (null: mã không kèm địa
 *  bàn). Mã dùng một lần, hạn 10 phút. Trình duyệt đang đăng nhập Google thì phiên ghép mã thay phiên đó (một trình duyệt một cookie). */
export async function dangNhapMaGhep(ma: string): Promise<number | null> {
  const tbCu = Number(doc(nhoMay(), KHOA_THIET_BI)) || undefined
  const r = await goiKhongPhien<{ thiet_bi_id: number; nguoi: { email: string }; dia_ban_id: number | null }>('POST',
    '/api/v1/dang-nhap/ma-ghep', { ma, thiet_bi: { ten: tenThietBi(), loai: 'web' }, thiet_bi_id: tbCu, cookie: true })
  ghi(nhoMay(), KHOA_THIET_BI, String(r.thiet_bi_id))
  datPhienWeb(dauMoi(), r.nguoi?.email ?? '')
  return r.dia_ban_id ?? null
}

/** Giao diện trước 01/12/2026 giữ chuỗi phiên trong localStorage (đăng nhập Google) / sessionStorage của thẻ (mã ghép). Còn chuỗi đó →
 *  xin máy chủ đổi sang cookie HttpOnly (POST /api/v1/phien-web/cookie bằng header — máy chủ đổi chuỗi, chuỗi cũ hết sau 10 phút), rồi
 *  bỏ chuỗi khỏi bộ nhớ trình duyệt: người đang đăng nhập không phải đăng nhập lại. Thẻ khác của máy vừa đổi cùng chuỗi đó (409
 *  da_chuyen_cookie — cookie mới đã về trình duyệt) → chỉ bỏ chuỗi cũ, giữ đăng nhập (không xóa bản nháp, không về màn đăng nhập; cookie
 *  thật ra không có thì lời gọi sau 401 như thường). Chuỗi đã hết (401) → bỏ (không còn dấu đăng nhập nào thì về màn đăng nhập). Mất mạng / máy chủ lỗi → ném LoiApi, giữ chuỗi cho lần mở sau. Trong app không gọi. */
export async function chuyenPhienCu(): Promise<void> {
  const tab = doc(phienTab(), KHOA_PHIEN_CU)
  const cu = tab ?? doc(nhoMay(), KHOA_PHIEN_CU)
  if (!cu) return
  const email = doc(tab ? phienTab() : nhoMay(), KHOA_NGUOI) ?? ''
  let r: Response
  try {
    r = await fetchHam('/api/v1/phien-web/cookie', { method: 'POST', headers: { Authorization: `Bearer ${cu}`, Accept: 'application/json' } })
  } catch {
    throw new LoiApi(0, 'mat_ket_noi_trung_tam', chu('loi.mat_ket_noi'))
  }
  let tra: Record<string, unknown> = {}
  try {
    tra = await r.json()
  } catch { /* không phải JSON */ }
  if (r.ok) {
    const nguoi = tra.nguoi as { email?: string } | undefined
    datPhienWeb(dauMoi(), nguoi?.email ?? email)
  } else if (r.status === 409 && tra.ma === 'da_chuyen_cookie') {
    datPhienWeb(phienWeb() ?? dauMoi(), doc(nhoMay(), KHOA_NGUOI) || email)
  } else if (r.status === 401 || r.status === 422) {
    if (phienWeb()) for (const s of [phienTab(), nhoMay()]) ghi(s, KHOA_PHIEN_CU, null)    // thẻ khác đã đổi sang cookie
    else datPhienWeb(null)
  } else {
    throw new LoiApi(r.status, String(tra.ma ?? 'loi_http'), String(tra.loi ?? chu('loi.may_chu_bao_loi')), tra)
  }
}

// ------------------------------------------------------------------------------------------------ khung trang của bản web
const trang = (ma: string, tieu_de: string, nhom: string, bieu_tuong: string, duong_dan = `/${ma}`): Trang =>
  ({ ma, tieu_de, nhom, khoa_tieu_de: `vo.trang_${ma}` as KhoaChu,
    khoa_nhom: ({ 'Tổng quan': 'vo.nhom_tong_quan', 'Luồng Excel đất đai': 'vo.nhom_luong_excel',
      'Luồng hồ sơ quét (OCR)': 'vo.nhom_luong_ocr', 'Tài liệu': 'vo.nhom_tai_lieu' } as Record<string, KhoaChu>)[nhom],
    bieu_tuong, duong_dan, mac_dinh: duong_dan === '/', can_dia_ban: true })

/** Trang có trên bản web — các trang làm đủ trên máy chủ trung tâm (việc nặng ở máy thợ), thứ tự / nhóm cố định.
 *  GĐ9-1: Rà soát OCR, Sổ theo dõi, Bản đồ; GĐ9-2: Chạy bước Excel ('/', Bước 1 ở máy thợ), Tiếp nhận hồ sơ, Đổi tên theo mã GCN, Chạy
 *  bước OCR (Bước 4 ở máy thợ). Trang Quản trị thêm lúc khởi động khi Gmail là quản trị viên (quan-tri-goi.ts themTrangQuanTri).
 *  Nhập đơn đăng ký: phiên GĐ9-3 thêm khi trang chạy được trên web. Hỏi đáp (16/11/2026): nội dung từ máy chủ trung tâm
 *  (/api/v1/hoi-dap). Tiến độ (17/11/2026): số liệu, tab Theo thời gian và tab Báo cáo ngày từ máy chủ trung tâm
 *  (components/tien_do/nguon.ts). Cài đặt chỉ khi chạy trong app (themTrangCaiDat). */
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

/** Trang Cài đặt (khối App Bá Nin) — chỉ khi chạy trong app; trình duyệt thường đã có Gmail + Đăng xuất ở thanh bên. */
export const TRANG_CAI_DAT: Trang = { ma: 'cai_dat', tieu_de: 'Cài đặt', nhom: 'Cài đặt', khoa_tieu_de: 'vo.trang_cai_dat',
  khoa_nhom: 'vo.trang_cai_dat', bieu_tuong: 'settings', duong_dan: '/cai_dat',
  mac_dinh: false, can_dia_ban: false }

/** Gọi một lần lúc vỏ khởi động (sau khi có danh sách trang): trong app thì thêm trang Cài đặt vào cuối danh sách. */
export function themTrangCaiDat() {
  const ds = trangThai.khoiDong?.trang
  if (!ds || ds.some(t => t.ma === TRANG_CAI_DAT.ma)) return
  if (trongApp()) ds.push({ ...TRANG_CAI_DAT })
}

export function khoiDongWeb(): KhoiDong {
  return { trang: TRANG_WEB.map(t => ({ ...t })) }
}

/** Ngữ cảnh của bản web: địa bàn đang chọn trong danh sách được cấp trên máy chủ (mã `tinh/xa` — trang ghép địa bàn máy chủ theo mã) và
 *  thôn đang chọn ('' = cả xã; không truyền → thôn mở lần trước của địa bàn đó trên máy này). Có ô Thôn / TDP, tên thẻ trình duyệt chỉ
 *  ghi địa bàn. */
export function nguCanhWeb(db: DiaBanTt | null, tdp = db ? thonDaNho(db.ma) : ''): NguCanh {
  return { dia_ban: db?.ma ?? null, ten_tinh: db?.ten_tinh ?? '', ten_xa: db?.ten_xa ?? '', tdp: db ? tdp : '', co_o_thon: true,
    co_o_dia_ban: true, tieu_de_tab: db ? `Bá Nin · ${db.ten_xa}` : 'Bá Nin' }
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
