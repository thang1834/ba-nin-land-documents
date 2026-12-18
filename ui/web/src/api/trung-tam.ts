// Lời gọi MÁY CHỦ TRUNG TÂM (trung_tam/, docs/may-chu-trung-tam.md) — mọi lời gọi máy chủ của giao diện đi qua đây (giao diện cục bộ 8501
// đã gỡ 24/11/2026). Trang chạy dưới /lam-viec/ của chính máy chủ trung tâm (web.ts) → địa chỉ máy chủ = nguồn gốc của trang (không cần
// CORS).
// - Trình duyệt (từ 01/12/2026, BM-8 bước hai): chuỗi phiên nằm trong cookie HttpOnly máy chủ đặt lúc đăng nhập — trang không đọc được,
//   không gửi header Authorization; lời gọi cùng tên miền tự mang cookie (máy chủ đổi chuỗi mỗi 24 giờ bằng Set-Cookie, chống CSRF bằng
//   Sec-Fetch-Site / Origin mà trình duyệt tự gắn). Trang chỉ đọc dấu đăng nhập (web.ts phienWeb) ở MỖI lời gọi. 401 → bỏ dấu, vỏ hiện lại
//   màn đăng nhập — trừ khi dấu đã khác lúc gửi (thẻ khác vừa đăng nhập lại): gọi lại một lần.
// - Trong cửa sổ app Bá Nin (app 0.7.0 trở đi mở thẳng /lam-viec/): phiên lấy từ app bằng lệnh `phien_trung_tam` (vo_app,
//   capabilities/giao-dien.json) — không đăng nhập Google trên trang, không ghi localStorage / sessionStorage.
// - Lệnh ghi mang Idempotency-Key (mỗi thao tác một khóa): mạng chập chờn gửi lại không ghi hai lần.
// - Header X-BaNin-Ban-Web của mọi trả lời → so với mã bản của trang (ban-web.ts).
// - Lỗi thành LoiApi như client.ts — câu `loi` do máy chủ dựng; 401 → bỏ phiên đang nhớ (lần gọi sau hỏi lại app). Trả lời lỗi không mang
//   câu (trang HTML của Caddy lúc máy chủ khởi động lại…) → câu theo mã (cauTheoMa).
// - Lệnh ĐỌC (GET) gặp lỗi tạm thời (mất mạng, 502 / 503 / 504) tự thử lại vài lần có giãn cách (28/11/2026 — choThuLai); lệnh ghi thì
//   không (không biết máy chủ đã ghi chưa — nơi gọi tự quyết, vd gửi ảnh ở trang chụp gửi lại cùng `op`).
import { LoiApi, luuFile } from './client'
import { ghiCoAnhDon, HEADER_ANH_DON } from './anh-don'
import { goiYBanWeb, HEADER_BAN } from './ban-web'
import { dauLuu, docBanLuu, duongLuu, luuLoiDap, ngoaiTuyen } from './ngoai-tuyen'
import { datPhienWeb, phienWeb } from './web'
import { cauLoiMayChu } from '../ngon-ngu'

/** `phien`: chuỗi phiên của app (header Authorization); '' ở trình duyệt (cookie HttpOnly) — khi đó `dau` là dấu đăng nhập lúc đọc. */
export interface PhienTrungTam { may_chu: string; phien: string; ban: string; dau?: string }
/** Địa bàn của GET /api/v1/dia-ban; cap_tinh / cap_xa: chữ cấp thật ('Thành phố', 'Xã'… — '' chưa biết; máy chủ cũ không trả). */
export interface DiaBanTt { id: number; ma: string; ten_tinh: string; ten_xa: string; cap_tinh?: string; cap_xa?: string }

type Tham = Record<string, string | number | boolean | undefined | null>
type HamInvoke = (lenh: string) => Promise<unknown>

export const MAT_KET_NOI = 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'
// app chỉ vào giao diện khi đã đăng nhập — hết phiên giữa chừng thì đăng nhập lại ở trang Cài đặt (khối App Bá Nin, nút Đăng nhập lại)
export const CHUA_DANG_NHAP = 'Chưa đăng nhập hoặc hết phiên — vào trang Cài đặt, bấm Đăng nhập lại.'

/** Chờ `ms` — xong sớm khi `huy` báo hủy. */
export function nguHuyDuoc(ms: number, huy?: AbortSignal): Promise<void> {
  return new Promise(xong => {
    if (huy?.aborted) return xong()
    const hen = setTimeout(xong, ms)
    huy?.addEventListener('abort', () => { clearTimeout(hen); xong() }, { once: true })
  })
}

let fetchHam: typeof fetch = (...a) => fetch(...a)
let nguHam = nguHuyDuoc
let invokeHam: (() => HamInvoke | null) = () =>
  (globalThis as { __TAURI_INTERNALS__?: { invoke?: HamInvoke } }).__TAURI_INTERNALS__?.invoke ?? null
let nho: Promise<PhienTrungTam | null> | null = null

/** Chỉ cho test: thay fetch và cách gọi lệnh của app; xóa phiên đang nhớ. `ngu`: cách chờ giữa hai lần thử lại lệnh đọc (mặc định
 *  không chờ — test không phải đợi thật). */
export function _datMoiTruong(f: typeof fetch, invoke: HamInvoke | null, ngu: typeof nguHuyDuoc = async () => {}) {
  fetchHam = f
  invokeHam = () => invoke
  nguHam = ngu
  roiTrang = false
  nho = null
  nguoiNghe.clear()
  dongLuong()
}

function laPhien(v: unknown): v is PhienTrungTam {
  const p = v as PhienTrungTam | null
  return !!p && typeof p.may_chu === 'string' && /^https?:\/\//.test(p.may_chu) && typeof p.phien === 'string' && !!p.phien
}

async function hoiApp(): Promise<PhienTrungTam | null> {
  const invoke = invokeHam()
  if (!invoke) {
    const dau = phienWeb()
    return dau ? { may_chu: location.origin, phien: '', ban: '', dau } : null
  }
  try {
    const v = await invoke('phien_trung_tam')
    if (!laPhien(v)) return null
    // gọi chính máy chủ đang phục vụ trang (app lưu tên của app — app.banin.id.vn — còn trang ở banin.id.vn)
    return { may_chu: location.origin, phien: v.phien, ban: String(v.ban ?? '') }
  } catch {
    return null                                          // app chưa đăng nhập / lệnh lỗi
  }
}

/** Phiên máy chủ trung tâm (trình duyệt: phiên đăng nhập web, đọc lại mỗi lần — thẻ khác có thể vừa ghi chuỗi mới; trong app: phiên app
 *  trao, nhớ trong bộ nhớ của trang); null khi chưa đăng nhập. `lamMoi` hỏi lại app (vừa đăng nhập / đăng xuất). */
export function layPhien(lamMoi = false): Promise<PhienTrungTam | null> {
  if (lamMoi || !nho || !invokeHam()) nho = hoiApp()
  return nho
}

/** Header Authorization của phiên: chỉ trong app (phiên app); trình duyệt đi bằng cookie. */
export const dauPhien = (p: PhienTrungTam): Record<string, string> => (p.phien ? { Authorization: `Bearer ${p.phien}` } : {})

/** Trình duyệt: dấu đăng nhập đã khác lúc gửi `p` (thẻ khác vừa đăng nhập lại — cookie mới) — 401 của lời gọi đó không phải hết phiên. */
const daDoiPhien = (p: PhienTrungTam) => !invokeHam() && (phienWeb() ?? p.dau) !== p.dau

function dungUrl(goc: string, duong: string, tham?: Tham) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(tham ?? {})) if (v !== undefined && v !== null) q.set(k, String(v))
  const s = q.toString()
  return goc + duong + (s ? (duong.includes('?') ? '&' : '?') + s : '')
}

/** Tùy chọn của một lệnh đọc. */
export interface TuyChonDoc {
  /** false: không tự thử lại khi lỗi tạm thời — vòng hỏi theo nhịp (lượt sau là lần thử lại), nơi đã có vòng thử lại riêng. */
  thuLai?: boolean
  /** Hủy lời gọi và lượt chờ thử lại: lời gọi ném nguyên lỗi hủy (AbortError) của trình duyệt. */
  huy?: AbortSignal
}
type TuyChonGoi = TuyChonDoc & { tham?: Tham; than?: unknown; tho?: Uint8Array | Blob; form?: FormData
  /** Mất mạng thì báo ngay, không thử lại: nơi gọi có bản đã lưu để trả (goiCoLuu). */
  matMangBaoNgay?: boolean }

// ------------------------------------------------------------------------------------------------ câu theo mã, thử lại lệnh đọc
export const CAU_KHONG_QUYEN = 'Bạn không có quyền với địa bàn này — hỏi quản trị viên.'
export const CAU_QUA_LON = 'Tệp hoặc nội dung gửi lên quá lớn.'
export const CAU_MAY_CHU_BAN = 'Máy chủ đang bận hoặc đang cập nhật — đợi một lát rồi thử lại.'
export const CAU_LOI_KHAC = 'Máy chủ trung tâm báo lỗi — thử lại.'

/** Câu cho một trả lời lỗi KHÔNG mang câu của máy chủ (thân không phải JSON lỗi chuẩn — trang của Caddy lúc máy chủ khởi động lại,
 *  máy chủ cũ…); có câu của máy chủ thì hiện nguyên câu đó (đã kèm trần cỡ tệp, số giây đợi, mã lỗi). `doi`: số giây của Retry-After. */
export function cauTheoMa(status: number, than: Record<string, unknown> = {}, doi: number | null = null): string {
  let cau = CAU_LOI_KHAC
  if (status === 403) cau = CAU_KHONG_QUYEN
  else if (status === 413) cau = CAU_QUA_LON
  else if (status === 429) cau = `Thao tác quá nhanh — đợi ${doi ? `${doi} giây` : 'một lát'} rồi thử lại.`
  else if (status === 502 || status === 503 || status === 504) cau = CAU_MAY_CHU_BAN
  else if (status >= 500) cau = `Máy chủ gặp lỗi (mã lỗi ${String(than.ma_loi || status)}) — thử lại, còn lỗi thì báo quản trị viên.`
  return cauLoiMayChu('loi_http', status, cau, than, doi)
}

/** Header Retry-After (số giây, hoặc ngày giờ HTTP) → số giây phải đợi; không có / không đọc được → null. */
export function giayDoi(h: string | null, bay = Date.now()): number | null {
  const s = (h ?? '').trim()
  if (!s) return null
  const giay = /^\d+$/.test(s) ? Number(s) : Math.ceil((Date.parse(s) - bay) / 1000)
  return Number.isFinite(giay) && giay >= 0 ? giay : null
}

/** Chờ trước lần thử lại thứ 1, 2, 3 của một lệnh đọc — mỗi lần lệch ngẫu nhiên ±25 % (nhiều tab không dồn về cùng một lúc). */
export const CHO_THU_LAI_MS = [400, 1200, 3000]
/** Trần cho số giây máy chủ bảo đợi (Retry-After): bảo đợi lâu hơn cũng chỉ chờ chừng này rồi thử. */
export const TRAN_DOI_MS = 10_000
// 503 vì một phần của máy chủ chưa được cài đặt: thử lại cũng vậy
const MA_KHONG_TAM = new Set(['chua_co_kho_tep', 'chua_co_drive', 'chua_cau_hinh', 'thieu_trinh_duyet'])
let roiTrang = false                                     // trang đang đóng / tải lại: lời gọi dở hỏng là thường, không thử lại
if (typeof addEventListener === 'function') {
  addEventListener('pagehide', () => { roiTrang = true })
  addEventListener('pageshow', () => { roiTrang = false })  // trở lại từ bộ nhớ đệm lùi / tới
}

/** Lời gọi vừa lỗi `e` ở lần thứ `lan` (0 = lần đầu) có nên thử lại không → số ms chờ trước khi thử; null: thôi, báo lỗi.
 *  Chỉ lệnh đọc, lỗi tạm thời: mất mạng (0 — trừ khi trình duyệt biết chắc đang không có mạng), máy chủ đang khởi động lại / quá tải
 *  (502 / 503 / 504). Chờ = số giây máy chủ bảo đợi (tới TRAN_DOI_MS) + CHO_THU_LAI_MS lệch ngẫu nhiên. */
export function choThuLai(method: string, tc: TuyChonGoi, e: unknown, lan: number): number | null {
  if (method !== 'GET' || tc.thuLai === false || roiTrang || lan >= CHO_THU_LAI_MS.length || !(e instanceof LoiApi)) return null
  if (e.status === 0 ? tc.matMangBaoNgay || navigator.onLine === false : ![502, 503, 504].includes(e.status) || MA_KHONG_TAM.has(e.ma)) return null
  return Math.round(Math.min((e.doi ?? 0) * 1000, TRAN_DOI_MS) + CHO_THU_LAI_MS[lan]! * (0.75 + Math.random() * 0.5))
}

/** Làm `motLan` (trọn một lần gọi), lỗi tạm thời thì thử lại theo choThuLai. */
async function coThuLai<T>(method: string, tc: TuyChonGoi, motLan: () => Promise<T>): Promise<T> {
  for (let lan = 0; ; lan++) {
    try {
      return await motLan()
    } catch (e) {
      const cho = choThuLai(method, tc, e, lan)
      if (cho === null) throw e
      await nguHam(cho, tc.huy)
      if (tc.huy?.aborted) throw tc.huy.reason
      if (roiTrang) throw e
    }
  }
}

/** Trả lời thô (tải tệp, ảnh): nơi gọi tự đọc thân — đứt lúc đọc thân thì không thử lại. */
const goiTho = (method: string, duong: string, tc: TuyChonGoi = {}): Promise<Response> => coThuLai(method, tc, () => goiMotLan(method, duong, tc))

/** Gọi rồi đọc trọn thân thành chữ trong CÙNG một lần thử (null: 204): nhận xong header mà đứt lúc đọc thân cũng là mất mạng — lệnh đọc
 *  được thử lại, đường có bản lưu thì ra bản lưu. Thân đọc đủ mà không phải JSON là việc của nơi gọi (lỗi máy chủ, không thử lại). */
function goiChu(method: string, duong: string, tc: TuyChonGoi): Promise<string | null> {
  return coThuLai(method, tc, async () => {
    const r = await goiMotLan(method, duong, tc)
    if (r.status === 204) return null
    try {
      return await r.text()
    } catch (e) {
      if (tc.huy?.aborted) throw e
      throw new LoiApi(0, 'mat_ket_noi_trung_tam', MAT_KET_NOI)
    }
  })
}

async function goiMotLan(method: string, duong: string, tc: TuyChonGoi, goiLai = false): Promise<Response> {
  const p = await layPhien()
  if (!p) throw new LoiApi(401, 'chua_dang_nhap', CHUA_DANG_NHAP)
  const h: Record<string, string> = { ...dauPhien(p), Accept: 'application/json' }
  if (p.ban) h['X-BaNin-Ban'] = p.ban
  if (tc.than !== undefined) h['Content-Type'] = 'application/json'
  if (tc.tho !== undefined) h['Content-Type'] = 'application/octet-stream'
  if (method !== 'GET') h['Idempotency-Key'] = crypto.randomUUID()
  let r: Response
  try {
    const body = tc.form ?? (tc.tho !== undefined ? (tc.tho as BodyInit) : tc.than !== undefined ? JSON.stringify(tc.than) : undefined)
    r = await fetchHam(dungUrl(p.may_chu, duong, tc.tham), { method, headers: h, body, signal: tc.huy })
  } catch (e) {
    if (tc.huy?.aborted) throw e                         // nơi gọi tự hủy: không phải mất mạng
    throw new LoiApi(0, 'mat_ket_noi_trung_tam', MAT_KET_NOI)
  }
  goiYBanWeb(r.headers.get(HEADER_BAN))                  // bản web: mã lệch (có thể từ bộ đệm) → hỏi lại máy chủ, khác thật mới là bản mới
  ghiCoAnhDon(r.headers.get(HEADER_ANH_DON))             // tuyến nạp ảnh Nhập đơn đang chạy bản Rust? (api/anh-don.ts)
  if (r.ok) return r
  if (r.status === 401 && !goiLai && daDoiPhien(p)) return goiMotLan(method, duong, tc, true)
  let than: Record<string, unknown> = {}
  try {
    const v: unknown = await r.json()
    if (v && typeof v === 'object') than = v as Record<string, unknown>
  } catch { /* trả lời lỗi không phải JSON */ }
  if (r.status === 401) {
    nho = null                                           // phiên hết / thiết bị bị thu hồi: lần sau hỏi lại
    datPhienWeb(null)                                    // về màn đăng nhập
    throw new LoiApi(401, String(than.ma ?? 'chua_dang_nhap'), CHUA_DANG_NHAP, than)
  }
  const doi = giayDoi(r.headers.get('Retry-After'))
  const loi = new LoiApi(r.status, String(than.ma ?? 'loi_http'), typeof than.loi === 'string' && than.loi ? than.loi : cauTheoMa(r.status, than, doi), than)
  loi.doi = doi
  loi.maYeuCau = r.headers.get('X-Request-Id') ?? ''
  throw loi
}

async function goi<T>(method: string, duong: string, tc: TuyChonGoi = {}): Promise<T> {
  if (method === 'GET' && duongLuu(duong)) return goiCoLuu<T>(duong, tc.tham ?? {}, true, tc)
  const than = await goiChu(method, duong, tc)
  return (than === null ? undefined : JSON.parse(than)) as T
}

/** GET trang Bản đồ / khung trang trong cửa sổ app (ngoai-tuyen.ts): đọc được thì lưu; mất mạng thì trả bản đã lưu (có thì — `docLuu`
 *  false: không, ném lỗi như thường — tải sẵn cần biết tờ có thật vừa đọc được không). */
async function goiCoLuu<T>(duong: string, tham: Tham, docLuu = true, tc: TuyChonDoc = {}): Promise<T> {
  let than: string
  const dau = dauLuu()                                   // thế hệ + người giữ bản lưu lúc GỬI: lời đáp về sau một lượt dọn thì không lưu
  try {
    than = (await goiChu('GET', duong, { ...tc, tham, matMangBaoNgay: docLuu })) ?? ''
  } catch (e) {
    const luu = docLuu && e instanceof LoiApi && e.status === 0 ? await docBanLuu(duong, tham) : null
    if (!luu) throw e
    ngoaiTuyen.luc = luu.luc || new Date().toISOString()
    return luu.du_lieu as T
  }
  ngoaiTuyen.luc = ''
  void luuLoiDap(duong, tham, than, undefined, dau)
  return JSON.parse(than) as T
}

export const CAU_CHUA_DANG_XUAT = 'Chưa đăng xuất được — máy chủ chưa xác nhận. Kiểm mạng rồi bấm Đăng xuất lại.'

/** Đăng xuất bản web trong trình duyệt: máy chủ kết thúc phiên và xóa cookie HttpOnly (trang không tự xóa được cookie đó). Chỉ bỏ dấu
 *  đăng nhập khi máy chủ xác nhận, hoặc báo phiên đã hết (401 — máy chủ cũng đã xóa cookie). Lỗi khác (mất mạng, 5xx) → ném LoiApi
 *  CAU_CHUA_DANG_XUAT, vẫn đăng nhập: bỏ dấu lúc đó là để lại cookie + phiên còn sống tới 30 ngày cho người ngồi sau trên máy dùng chung. */
export async function dangXuatWeb(): Promise<void> {
  try {
    await trungTam.post('/api/v1/dang-xuat')
  } catch (e) {
    if (!(e instanceof LoiApi && e.status === 401)) {
      throw new LoiApi(e instanceof LoiApi ? e.status : 0, 'chua_dang_xuat', CAU_CHUA_DANG_XUAT)
    }
  }
  nho = null
  datPhienWeb(null)
}

export const trungTam = {
  get: <T>(duong: string, tham?: Tham, tc?: TuyChonDoc) => goi<T>('GET', duong, { ...tc, tham }),
  /** GET đọc từ máy chủ, không bao giờ trả bản lưu khi mất mạng (vẫn lưu lời đáp nếu là đường được lưu) — tải sẵn bản đồ. */
  getMoi: <T>(duong: string, tham?: Tham) => (duongLuu(duong) ? goiCoLuu<T>(duong, tham ?? {}, false) : goi<T>('GET', duong, { tham })),
  /** `huy`: hủy lời gọi (POST chỉ đọc mà thân mang số định danh — kiểm trùng CCCD; POST không bao giờ tự thử lại). */
  post: <T>(duong: string, than?: unknown, tc?: { huy?: AbortSignal }) => goi<T>('POST', duong, { huy: tc?.huy, than }),
  patch: <T>(duong: string, than?: unknown) => goi<T>('PATCH', duong, { than }),
  put: <T>(duong: string, than?: unknown) => goi<T>('PUT', duong, { than }),
  del: <T>(duong: string, tham?: Tham) => goi<T>('DELETE', duong, { tham }),
  /** PUT thân là nội dung một file (tải file lên). */
  guiTep: <T>(duong: string, tep: Blob, tham?: Tham) => goi<T>('PUT', duong, { tham, tho: tep }),
  /** GET nội dung nhị phân (ảnh trang): tải bằng fetch rồi dựng URL blob (trong app thẻ ảnh không gửi được header Authorization). */
  async blob(duong: string): Promise<Blob> {
    return (await goiTho('GET', duong)).blob()
  },
  /** Như `blob`, kèm header của trả lời (ảnh trang Rà soát: `x-banin-xoay` — trình duyệt tự xoay, ra-soat_ocr/xoay-anh.ts). */
  async blobDau(duong: string): Promise<{ blob: Blob; dau: Headers }> {
    const r = await goiTho('GET', duong)
    return { blob: await r.blob(), dau: r.headers }
  },
  /** PUT nội dung tệp nguyên byte (tải tệp đơn lên kho theo sha256 — PUT /api/v1/dia-ban/{id}/tep/{sha256}). */
  taiTep: <T>(duong: string, du_lieu: Uint8Array) => goi<T>('PUT', duong, { tho: du_lieu }),
  /** POST multipart (ảnh trang chọn từ máy tính) — trình duyệt tự đặt Content-Type kèm ranh giới. */
  guiForm: <T>(duong: string, form: FormData) => goi<T>('POST', duong, { form }),
  /** GET một file rồi lưu bằng tên máy chủ đặt (Content-Disposition), không có thì `macDinh`
   * (mặc định có đuôi `.bin` để file dự phòng không thành file không đuôi — #1041; nơi gọi nên truyền tên có đuôi đúng). */
  async taiFile(duong: string, macDinh = 'tai_ve.bin') {
    await luuFile(await goiTho('GET', duong), macDinh)
  },
  /** POST thân JSON, trả file rồi lưu bằng tên máy chủ đặt — đơn Word / PDF dựng trên máy chủ từ form (bản web: dữ liệu không lên URL). */
  async taiFilePost(duong: string, than: unknown, macDinh = 'tai_ve.bin') {
    await luuFile(await goiTho('POST', duong, { than }), macDinh)
  },
}

// ------------------------------------------------------------------------------------------------ luồng sự kiện (SSE)
/** Một sự kiện của máy chủ trung tâm (GET /api/v1/su-kien — docs/may-chu-trung-tam.md mục 5c). */
export interface SuKien { id: number; loai: string; doi_tuong: string; doi_tuong_id: string; dia_ban_id: number | null; du_lieu: Record<string, unknown> }
export interface TuyChonNghe {
  /** Kết nối đang có (true) hay vừa mất, đang thử nối lại (false). */
  ketNoi?: (co: boolean) => void
  /** Luồng đóng hẳn (hết phiên / chưa đăng nhập): nơi nghe này đã thôi nghe. */
  het?: () => void
  /** Chỉ cho test: thay cách chờ giữa hai lần nối lại. */
  ngu?: (ms: number) => Promise<void>
}
/** Chờ bao lâu trước mỗi lần nối lại (lần sau cùng lặp lại mãi). */
export const CHO_NOI_LAI_MS = [1000, 3000, 10_000, 30_000]
/** Luồng không có byte nào trong khoảng này coi như đứt (máy chủ gửi `: ping` mỗi 15 giây): máy vừa thức dậy, đổi mạng mà không báo lỗi. */
export const IM_TOI_DA_MS = 45_000

/** Một khối SSE ("id: …\nevent: …\ndata: …") → sự kiện; khối chỉ có chú thích (`: ping`) hay thiếu phần → null. */
export function docKhoi(khoi: string): SuKien | 'het_phien' | null {
  let id = 0, loai = '', data = ''
  for (const dong of khoi.split('\n')) {
    if (dong.startsWith('id: ')) id = Number(dong.slice(4))
    else if (dong.startsWith('event: ')) loai = dong.slice(7)
    else if (dong.startsWith('data: ')) data += dong.slice(6)
  }
  if (loai === 'het_phien') return 'het_phien'
  if (!id || !loai || !data) return null
  try {
    return { id, loai, ...(JSON.parse(data) as Omit<SuKien, 'id' | 'loai'>) }
  } catch {
    return null
  }
}

// MỘT luồng cho mọi nơi nghe của trang (22/11/2026): máy chủ đọc CSDL mỗi giây cho mỗi luồng. Nơi nghe đến sau vào chung luồng đang mở;
// cần từ trước con trỏ của luồng thì mở lại luồng từ đó (nơi đã nhận rồi không nhận lặp).
interface NguoiNghe { conTro: number; nhan: (sk: SuKien) => void; tc: TuyChonNghe }
const nguoiNghe = new Set<NguoiNghe>()
let luong: AbortController | null = null                 // luồng đang giữ
let conTroLuong: number | null = null                    // sự kiện cuối luồng đã nhận; null: mở từ sự kiện mới nhất, chưa nhận gì
let dangNoi = false                                      // luồng đang nối
let choNoiLai = false                                    // đứt, đang chờ tới lượt nối lại

function dongLuong() {
  luong?.abort()
  luong = null
  conTroLuong = null
  dangNoi = choNoiLai = false
}
function baoNoi(co: boolean) {
  dangNoi = co
  for (const ng of [...nguoiNghe]) ng.tc.ketNoi?.(co)
}
/** Luồng đóng hẳn (hết phiên / chưa đăng nhập): mọi nơi đang nghe thôi nghe. */
function hetLuong(baoMat: boolean) {
  if (baoMat) baoNoi(false)
  const ds = [...nguoiNghe]
  nguoiNghe.clear()
  dongLuong()
  for (const ng of ds) ng.tc.het?.()
}
function phatSuKien(sk: SuKien) {
  conTroLuong = sk.id
  for (const ng of [...nguoiNghe]) {
    if (sk.id <= ng.conTro) continue
    ng.conTro = sk.id
    try { ng.nhan(sk) } catch (e) { console.error(e) }   // một nơi nghe hỏng không kéo các nơi khác theo
  }
}

function moLuong(ngu: (ms: number) => Promise<void>) {
  luong?.abort()
  const huy = luong = new AbortController()
  dangNoi = choNoiLai = false
  void (async () => {
    noi: for (let hong = 0; !huy.signal.aborted;) {
      const p = await layPhien()
      if (huy.signal.aborted) return
      if (!p) { hetLuong(false); return }
      const noi = new AbortController()                  // một lần nối: bỏ khi luồng bị dừng hoặc im quá lâu
      const boNoi = () => noi.abort()
      huy.signal.addEventListener('abort', boNoi)
      let canh: ReturnType<typeof setTimeout> | undefined
      const conSong = () => { clearTimeout(canh); canh = setTimeout(boNoi, IM_TOI_DA_MS) }
      try {
        const h: Record<string, string> = { ...dauPhien(p), Accept: 'text/event-stream' }
        if (p.ban) h['X-BaNin-Ban'] = p.ban
        conSong()
        const r = await fetchHam(`${p.may_chu}/api/v1/su-kien${conTroLuong === null ? '' : `?tu=${conTroLuong}`}`, { headers: h, signal: noi.signal })
        if (huy.signal.aborted) return
        if (r.status === 401) {
          if (daDoiPhien(p)) continue noi                // thẻ khác vừa đăng nhập lại: nối lại ngay bằng cookie mới
          nho = null
          hetLuong(true)
          return
        }
        if (!r.ok || !r.body) throw new Error('luồng sự kiện không mở được')
        baoNoi(true)
        hong = 0
        const moLuc = Date.now()
        const doc = r.body.getReader(), giai = new TextDecoder()
        let dem = ''
        nhan: for (;;) {
          const { done, value } = await doc.read()
          if (huy.signal.aborted) return
          if (done) break
          conSong()
          dem += giai.decode(value, { stream: true })
          for (let i = dem.indexOf('\n\n'); i >= 0; i = dem.indexOf('\n\n')) {
            const sk = docKhoi(dem.slice(0, i))
            dem = dem.slice(i + 2)
            if (sk === 'het_phien') {
              if (daDoiPhien(p)) continue noi
              // trình duyệt: chuỗi luồng đang dùng hết 10 phút giữ sau lần đổi chuỗi — nối lại, trình duyệt gửi cookie mới; phiên hết thật
              // thì lần nối trả 401 (dừng hẳn bên trên). Luồng vừa mở đã báo hết: nối lại theo nhịp chờ như khi đứt, không dồn.
              if (!invokeHam()) {
                if (Date.now() - moLuc > 60_000) continue noi
                break nhan
              }
              nho = null
              hetLuong(true)
              return
            }
            if (sk) phatSuKien(sk)
            if (huy.signal.aborted) return               // nơi nghe vừa dừng luồng / mở lại luồng từ chỗ khác
          }
        }
      } catch { /* đứt mạng / máy chủ khởi động lại / im quá lâu: nối lại bên dưới */ } finally {
        clearTimeout(canh)
        huy.signal.removeEventListener('abort', boNoi)
        noi.abort()
      }
      if (huy.signal.aborted) return
      choNoiLai = true
      baoNoi(false)
      await ngu(CHO_NOI_LAI_MS[Math.min(hong++, CHO_NOI_LAI_MS.length - 1)]!)
      if (!huy.signal.aborted) choNoiLai = false
    }
  })()
}

/** Nghe sự kiện từ sau sự kiện `tu` (con trỏ `su_kien_id` máy chủ trả kèm dữ liệu vừa đọc; null: từ lúc nối — nơi nghe phải chịu được sự
 *  kiện cũ phát lại và tự đọc lại dữ liệu mỗi lần `ketNoi(true)`). Đọc luồng bằng fetch (trong app thẻ EventSource không gửi được header
 *  Authorization). Đứt kết nối thì tự nối lại từ sự kiện cuối đã nhận — không mất, không lặp. Phiên hết hiệu lực (máy chủ gửi `het_phien` hoặc trả
 *  401) thì báo mất kết nối rồi dừng hẳn. Trả hàm dừng. */
export function ngheSuKien(tu: number | null, nhan: (sk: SuKien) => void, tc: TuyChonNghe = {}): () => void {
  const ng: NguoiNghe = { conTro: tu ?? conTroLuong ?? 0, nhan, tc }
  nguoiNghe.add(ng)
  const luiLai = tu !== null && (conTroLuong === null || tu < conTroLuong)
  if (luiLai) conTroLuong = tu
  if (!luong || luiLai || choNoiLai) moLuong(tc.ngu ?? (ms => new Promise<void>(r => setTimeout(r, ms))))
  else if (dangNoi) queueMicrotask(() => { if (dangNoi && nguoiNghe.has(ng)) tc.ketNoi?.(true) })
  return () => {
    if (nguoiNghe.delete(ng) && !nguoiNghe.size) dongLuong()
  }
}
