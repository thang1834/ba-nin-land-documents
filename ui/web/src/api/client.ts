// ApiClient: MỌI lời gọi máy chủ của SPA đi qua đây (10-tong-hop.md mục 2).
// - Gắn X-GTDD: 1 và ngữ cảnh ĐANG HIỂN THỊ (X-GTDD-Dia-Ban, X-GTDD-TDP mã hóa phần trăm) cho mọi yêu cầu.
// - 409 ngu_canh_doi xử lý ở MỘT chỗ: cập nhật ngữ cảnh, hiện dải cảnh báo, tăng lanDoiNguCanh để trang nạp lại; KHÔNG tự gửi lại.
// - Chống bấm đúp: cùng một lệnh ghi (phương thức + url + thân) đang chờ thì lần thứ hai bị từ chối ngay.
// - Header X-GTDD-Ma-Ban khác mã bản lúc tải trang → cờ banMoi (nhắc tải lại trang).
// - Lỗi luôn thành LoiApi {status, ma, loi} — câu `loi` do máy chủ dựng (tiếng Việt, không lộ code); trang hiện nguyên văn.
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
export const MA_CONG = ['chua_dang_nhap_kho', 'dia_ban_chua_chia_se', 'chua_co_dia_ban', 'chi_che_do_may'] as const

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

function header(coThan: boolean): Record<string, string> {
  const h: Record<string, string> = { 'X-GTDD': '1', Accept: 'application/json' }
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
  const ghi = method !== 'GET'
  const coThan = tc.than !== undefined
  const khoa = ghi ? `${method} ${url} ${tc.form ? '<form>' : coThan ? JSON.stringify(tc.than) : ''}` : ''
  if (khoa && dangGui.has(khoa)) throw new LoiApi(0, 'dang_gui', 'Đang gửi yêu cầu vừa bấm — chờ xong.')
  if (khoa) dangGui.add(khoa)
  let r: Response
  try {
    r = await fetchHam(dungUrl(url, tc.tham), {
      method,
      headers: header(coThan),
      body: tc.form ?? (coThan ? JSON.stringify(tc.than) : undefined),
      credentials: 'same-origin',
    })
  } catch {
    throw new LoiApi(0, 'mat_ket_noi', 'Không kết nối được máy chủ giao diện — kiểm cửa sổ đen / khay còn chạy, rồi tải lại trang (F5).')
  } finally {
    if (khoa) dangGui.delete(khoa)
  }
  const maBan = r.headers.get('X-GTDD-Ma-Ban')
  const goc = trangThai.khoiDong?.ma_ban
  if (maBan && goc && maBan !== goc) trangThai.banMoi = true
  if (!r.ok) {
    let than: Record<string, unknown> = {}
    try {
      than = await r.json()
    } catch {
      /* phản hồi lỗi không phải JSON (hiếm) */
    }
    const loi = new LoiApi(r.status, String(than.ma ?? 'loi_http'), String(than.loi ?? 'Máy chủ giao diện báo lỗi — thử lại.'), than)
    if (r.status === 409 && loi.ma === 'ngu_canh_doi') {
      if (than.ngu_canh) datNguCanh(than.ngu_canh as NguCanh)
      trangThai.canhBaoDoi = loi.loi
      trangThai.lanDoiNguCanh++
    }
    throw loi
  }
  return r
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
  /** POST multipart (tải file lên) — cùng header ngữ cảnh, 409 / chống bấm đúp như mọi lệnh ghi. */
  taiLen: <T>(url: string, form: FormData) => goi<T>('POST', url, { form }),
  /** Tải file (GET, mang header ngữ cảnh như mọi yêu cầu) rồi lưu bằng tên máy chủ đặt. Nội dung đọc lúc bấm. */
  async taiFile(url: string, macDinh = 'tai_ve', tham?: Tham) {
    const r = await goiTho('GET', url, { tham })
    const blob = await r.blob()
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = tenTuHeader(r.headers.get('Content-Disposition'), macDinh)
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  },
}
