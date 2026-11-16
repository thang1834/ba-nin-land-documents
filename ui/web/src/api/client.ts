// ApiClient: MỌI lời gọi máy chủ của SPA đi qua đây (10-tong-hop.md mục 2).
// - Gắn X-GTDD: 1 và ngữ cảnh ĐANG HIỂN THỊ (X-GTDD-Dia-Ban, X-GTDD-TDP mã hóa phần trăm) cho mọi yêu cầu.
// - 409 ngu_canh_doi xử lý ở MỘT chỗ: cập nhật ngữ cảnh, hiện dải cảnh báo, tăng lanDoiNguCanh để trang nạp lại; KHÔNG tự gửi lại.
// - Chống bấm đúp: cùng một lệnh ghi (phương thức + url + thân) đang chờ thì lần thứ hai bị từ chối ngay.
// - Header X-GTDD-Ma-Ban khác mã bản lúc tải trang → cờ banMoi (nhắc tải lại trang).
// - Lỗi luôn thành LoiApi {status, ma, loi} — câu `loi` do máy chủ dựng (tiếng Việt, không lộ code); trang hiện nguyên văn.
// - Bản web (la-web.ts, trang dưới /lam-viec/ của máy chủ trung tâm): không có máy chủ giao diện trên máy → mọi lời gọi từ chối ngay
//   bằng LoiApi 404 `chi_trong_app` (CHI_TRONG_APP), không gửi đi.
import { CHI_TRONG_APP, laWeb } from './la-web'
import { datNguCanh, trangThai, type NguCanh } from './trang-thai'

export class LoiApi extends Error {
  status: number
  ma: string
  loi: string
  than: Record<string, unknown>

  constructor(status: number, ma: string, loi: string, than: Record<string, unknown> = {}) {
    super(loi)
    this.status = status
    this.ma = ma
    this.loi = loi
    this.than = than
  }
}

/** Mã lỗi là "cổng chặn trang" (BlockedPageNotice hiện câu, không phải lỗi thao tác). */
export const MA_CONG = ['chua_dang_nhap_kho', 'dia_ban_chua_chia_se', 'chua_co_dia_ban', 'chi_che_do_may', 'chi_che_do_kho',
  'khong_du_quyen', 'can_dang_nhap_tai_khoan_kho'] as const

export function laCong(e: unknown): e is LoiApi {
  return e instanceof LoiApi && (MA_CONG as readonly string[]).includes(e.ma)
}

type Tham = Record<string, string | number | boolean | undefined | null>

export interface TuyChon {
  tham?: Tham
  than?: unknown
  /** Thân multipart (tải file lên): trình duyệt tự đặt Content-Type kèm boundary. */
  form?: FormData
}

const dangGui = new Set<string>()
let fetchHam: typeof fetch = (...a) => fetch(...a)

/** Chỉ cho test: thay fetch. */
export function _datFetch(f: typeof fetch) {
  fetchHam = f
  dangGui.clear()
}

// Phiên máy chủ trung tâm (app Bá Nin trao — trung-tam.ts layPhien gọi datPhienQuanTri) gửi kèm các lời gọi /api/quan-tri-…: bản đóng gói
// chỉ cho Gmail quản trị viên máy chủ trung tâm dùng phần quản trị, máy chủ giao diện kiểm bằng phiên này (ui/api/quyen_quan_tri.py, 16/11/2026).
const TUYEN_QUAN_TRI = '/api/quan-tri'
let phienQuanTri: string | null = null
export function datPhienQuanTri(p: string | null) {
  phienQuanTri = p
}

function header(coThan: boolean, url = ''): Record<string, string> {
  const h: Record<string, string> = { 'X-GTDD': '1', Accept: 'application/json' }
  if (phienQuanTri && url.startsWith(TUYEN_QUAN_TRI)) h['X-BaNin-Phien'] = phienQuanTri
  const nc = trangThai.nguCanh
  if (nc) {
    h['X-GTDD-Dia-Ban'] = nc.dia_ban ?? ''
    h['X-GTDD-TDP'] = encodeURIComponent(nc.tdp ?? '')
  }
  if (coThan) h['Content-Type'] = 'application/json'
  return h
}

function dungUrl(url: string, tham?: Tham) {
  if (!tham) return url
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(tham)) if (v !== undefined && v !== null) q.set(k, String(v))
  const s = q.toString()
  return s ? `${url}?${s}` : url
}

async function goiTho(method: string, url: string, tc: TuyChon = {}): Promise<Response> {
  if (laWeb()) throw new LoiApi(404, 'chi_trong_app', CHI_TRONG_APP)
  const ghi = method !== 'GET'
  const coThan = tc.than !== undefined
  const khoa = ghi ? `${method} ${url} ${tc.form ? '<form>' : coThan ? JSON.stringify(tc.than) : ''}` : ''
  if (khoa && dangGui.has(khoa)) throw new LoiApi(0, 'dang_gui', 'Đang gửi yêu cầu vừa bấm — chờ xong.')
  if (khoa) dangGui.add(khoa)
  let r: Response
  try {
    r = await fetchHam(dungUrl(url, tc.tham), {
      method,
      headers: header(coThan, url),
      body: tc.form ?? (coThan ? JSON.stringify(tc.than) : undefined),
      credentials: 'same-origin',
    })
  } catch {
    throw new LoiApi(0, 'mat_ket_noi', 'Không kết nối được máy chủ giao diện — kiểm cửa sổ đen / khay còn chạy, rồi tải lại trang (F5).')
  } finally {
    if (khoa) dangGui.delete(khoa)
  }
  soMaBan(r.headers.get('X-GTDD-Ma-Ban'))
  if (!r.ok) {
    let than: Record<string, unknown> = {}
    try {
      than = await r.json()
    } catch {
      /* phản hồi lỗi không phải JSON (hiếm) */
    }
    throw loiTuPhanHoi(r.status, than)
  }
  return r
}

function soMaBan(maBan: string | null) {
  const goc = trangThai.khoiDong?.ma_ban
  if (maBan && goc && maBan !== goc) trangThai.banMoi = true
}

/** Phản hồi lỗi → LoiApi; 409 ngu_canh_doi xử lý ở một chỗ (dải vàng, cập nhật ngữ cảnh, KHÔNG gửi lại). */
function loiTuPhanHoi(status: number, than: Record<string, unknown>): LoiApi {
  const loi = new LoiApi(status, String(than.ma ?? 'loi_http'), String(than.loi ?? 'Máy chủ giao diện báo lỗi — thử lại.'), than)
  if (status === 409 && loi.ma === 'ngu_canh_doi') {
    if (than.ngu_canh) datNguCanh(than.ngu_canh as NguCanh)
    trangThai.canhBaoDoi = loi.loi
    trangThai.lanDoiNguCanh++
  }
  return loi
}

type HamXhr = () => XMLHttpRequest
let xhrHam: HamXhr = () => new XMLHttpRequest()

/** Chỉ cho test: thay XMLHttpRequest. */
export function _datXhr(f: HamXhr) {
  xhrHam = f
}

/** POST multipart có tiến độ gửi (fetch không báo tiến độ tải lên): cùng header ngữ cảnh, cùng cách đổi lỗi như mọi lời gọi. */
function taiLenTho<T>(url: string, form: FormData, tienDo?: (da: number, tong: number) => void): Promise<T> {
  if (laWeb()) return Promise.reject(new LoiApi(404, 'chi_trong_app', CHI_TRONG_APP))
  const khoa = `POST ${url} <form>`                  // chống bấm đúp như goiTho (các lô của tai-len.ts gửi lần lượt nên không vướng)
  if (dangGui.has(khoa)) return Promise.reject(new LoiApi(0, 'dang_gui', 'Đang gửi yêu cầu vừa bấm — chờ xong.'))
  dangGui.add(khoa)
  return new Promise<T>((xong, hong) => {
    const x = xhrHam()
    x.open('POST', url)
    for (const [k, v] of Object.entries(header(false, url))) x.setRequestHeader(k, v)
    x.withCredentials = true
    if (tienDo) x.upload.onprogress = e => tienDo(e.loaded, e.lengthComputable ? e.total : 0)
    x.onerror = () => hong(new LoiApi(0, 'mat_ket_noi',
      'Không kết nối được máy chủ giao diện — kiểm cửa sổ đen / khay còn chạy, rồi tải lại trang (F5).'))
    x.onload = () => {
      soMaBan(x.getResponseHeader('X-GTDD-Ma-Ban'))
      let than: Record<string, unknown> = {}
      try {
        than = JSON.parse(x.responseText || '{}')
      } catch {
        /* không phải JSON */
      }
      if (x.status >= 200 && x.status < 300) xong(than as T)
      else hong(loiTuPhanHoi(x.status, than))
    }
    x.send(form)
  }).finally(() => dangGui.delete(khoa))
}

async function goi<T>(method: string, url: string, tc: TuyChon = {}): Promise<T> {
  const r = await goiTho(method, url, tc)
  return (r.status === 204 ? undefined : await r.json()) as T
}

function tenTuHeader(cd: string | null, macDinh: string) {
  if (!cd) return macDinh
  const m = /filename\*=utf-8''([^;]+)/i.exec(cd) ?? /filename="?([^";]+)"?/i.exec(cd)
  return m ? decodeURIComponent(m[1]!) : macDinh
}

export const api = {
  get: <T>(url: string, tham?: Tham) => goi<T>('GET', url, { tham }),
  post: <T>(url: string, than?: unknown) => goi<T>('POST', url, { than }),
  put: <T>(url: string, than?: unknown) => goi<T>('PUT', url, { than }),
  del: <T>(url: string, than?: unknown) => goi<T>('DELETE', url, { than }),
  /** Tải file lên (multipart: phần `tep` + trường `duong_dan`), báo tiến độ gửi. Trang dùng qua src/api/tai-len.ts (chia lô). */
  taiLen: <T>(url: string, form: FormData, tienDo?: (da: number, tong: number) => void) => taiLenTho<T>(url, form, tienDo),
  /** Tải file (GET, mang header ngữ cảnh như mọi yêu cầu) rồi lưu bằng tên máy chủ đặt. Nội dung đọc lúc bấm. */
  async taiFile(url: string, macDinh = 'tai_ve', tham?: Tham) {
    await luuFile(await goiTho('GET', url, { tham }), macDinh)
  },
  /** GET trả phản hồi thô (đọc blob + header — ví dụ PDF mở ở thẻ mới để in), cùng header ngữ cảnh và cách đổi lỗi như mọi lời gọi. */
  getTho: (url: string, tham?: Tham) => goiTho('GET', url, { tham }),
  /** Tải file dựng từ thân POST (ví dụ đơn Word từ form — dữ liệu không lên URL). */
  async taiFilePost(url: string, than: unknown, macDinh = 'tai_ve') {
    await luuFile(await goiTho('POST', url, { than }), macDinh)
  },
}

/** Lưu phản hồi tải file bằng tên máy chủ đặt (Content-Disposition), không có thì `macDinh`. Dùng chung với trung-tam.ts. */
export async function luuFile(r: Response, macDinh: string) {
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = tenTuHeader(r.headers.get('Content-Disposition'), macDinh)
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
