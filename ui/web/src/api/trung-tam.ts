// Lời gọi MÁY CHỦ TRUNG TÂM (trung_tam/, docs/may-chu-trung-tam.md) từ trang giao diện — khác src/api/client.ts (máy chủ giao diện
// trên máy): địa chỉ tuyệt đối, đăng nhập bằng chuỗi phiên trong header Authorization, không có ngữ cảnh địa bàn / TDP.
// - Phiên do APP Bá Nin trao: cửa sổ giao diện của app gọi lệnh `phien_trung_tam` (vo_app, capabilities/giao-dien.json) → địa chỉ máy
//   chủ + chuỗi phiên + mã bản app. Mở giao diện bằng trình duyệt thường thì không có lệnh đó → `layPhien()` trả null, trang không hiện
//   phần làm trên máy chủ trung tâm. Chuỗi phiên chỉ nằm trong bộ nhớ của trang, không ghi localStorage.
// - Bản web (web.ts — trang dưới /lam-viec/ của chính máy chủ trung tâm): phiên do trang đăng nhập web ghi (localStorage của máy; mã ghép:
//   sessionStorage của thẻ), địa chỉ máy chủ = nguồn gốc của trang; 401 → bỏ phiên, vỏ hiện lại màn đăng nhập.
// - Bản web TRONG APP Bá Nin 0.7.0 (cửa sổ app mở thẳng /lam-viec/): phiên lấy từ app bằng `phien_trung_tam` như trên — không đăng
//   nhập Google trên trang, không ghi localStorage / sessionStorage; địa chỉ vẫn là nguồn gốc của trang (cùng máy chủ, không cần CORS).
// - Lệnh ghi mang Idempotency-Key (mỗi thao tác một khóa): mạng chập chờn gửi lại không ghi hai lần.
// - Header X-BaNin-Ban-Web của mọi trả lời → so với mã bản của trang (ban-web.ts; chỉ bản web có mã, app trên máy bỏ qua).
// - Lỗi thành LoiApi như client.ts — câu `loi` do máy chủ dựng; 401 → bỏ phiên đang nhớ (lần gọi sau hỏi lại app).
import { datPhienQuanTri, LoiApi, luuFile } from './client'
import { goiYBanWeb, HEADER_BAN } from './ban-web'
import { laWeb } from './la-web'
import { docBanLuu, duongLuu, luuLoiDap, ngoaiTuyen } from './ngoai-tuyen'
import { datPhienWeb, phienWeb } from './web'

export interface PhienTrungTam { may_chu: string; phien: string; ban: string }
/** Địa bàn của GET /api/v1/dia-ban; cap_tinh / cap_xa: chữ cấp thật ('Thành phố', 'Xã'… — '' chưa biết; máy chủ cũ không trả). */
export interface DiaBanTt { id: number; ma: string; ten_tinh: string; ten_xa: string; cap_tinh?: string; cap_xa?: string }

type Tham = Record<string, string | number | boolean | undefined | null>
type HamInvoke = (lenh: string) => Promise<unknown>

export const MAT_KET_NOI = 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'
// app chỉ vào giao diện khi đã đăng nhập — hết phiên giữa chừng thì đăng nhập lại ở trang Cài đặt (khối App Bá Nin, nút Đăng nhập lại)
export const CHUA_DANG_NHAP = 'Chưa đăng nhập hoặc hết phiên — vào trang Cài đặt, bấm Đăng nhập lại.'

let fetchHam: typeof fetch = (...a) => fetch(...a)
let invokeHam: (() => HamInvoke | null) = () =>
  (globalThis as { __TAURI_INTERNALS__?: { invoke?: HamInvoke } }).__TAURI_INTERNALS__?.invoke ?? null
let nho: Promise<PhienTrungTam | null> | null = null

/** Chỉ cho test: thay fetch và cách gọi lệnh của app; xóa phiên đang nhớ. */
export function _datMoiTruong(f: typeof fetch, invoke: HamInvoke | null) {
  fetchHam = f
  invokeHam = () => invoke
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
  if (laWeb() && !invoke) {
    const phien = phienWeb()
    return phien ? { may_chu: location.origin, phien, ban: '' } : null
  }
  if (!invoke) return null
  try {
    const v = await invoke('phien_trung_tam')
    if (!laPhien(v)) return null
    // bản web trong app: gọi chính máy chủ đang phục vụ trang (app lưu tên của app — app.banin.id.vn — còn trang ở banin.id.vn)
    return { may_chu: laWeb() ? location.origin : v.may_chu.replace(/\/+$/, ''), phien: v.phien, ban: String(v.ban ?? '') }
  } catch {
    return null                                          // trang không được cấp lệnh (mở ngoài cửa sổ giao diện của app)
  }
}

/** Phiên máy chủ trung tâm do app trao; null khi không chạy trong app, chưa đặt máy chủ hoặc chưa đăng nhập. Nhớ trong bộ nhớ của trang;
 *  `lamMoi` hỏi lại app (vừa đăng nhập / đăng xuất ở cửa sổ vỏ). Có phiên thì client.ts gửi kèm các lời gọi quản trị của máy chủ giao
 *  diện (datPhienQuanTri). */
export function layPhien(lamMoi = false): Promise<PhienTrungTam | null> {
  if (lamMoi || !nho) {
    nho = hoiApp()
    void nho.then(p => datPhienQuanTri(p?.phien ?? null))
  }
  return nho
}

function dungUrl(goc: string, duong: string, tham?: Tham) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(tham ?? {})) if (v !== undefined && v !== null) q.set(k, String(v))
  const s = q.toString()
  return goc + duong + (s ? (duong.includes('?') ? '&' : '?') + s : '')
}

type TuyChonGoi = { tham?: Tham; than?: unknown; tho?: Uint8Array | Blob; form?: FormData }

async function goiTho(method: string, duong: string, tc: TuyChonGoi = {}): Promise<Response> {
  const p = await layPhien()
  if (!p) throw new LoiApi(401, 'chua_dang_nhap', CHUA_DANG_NHAP)
  const h: Record<string, string> = { Authorization: `Bearer ${p.phien}`, Accept: 'application/json' }
  if (p.ban) h['X-BaNin-Ban'] = p.ban
  if (tc.than !== undefined) h['Content-Type'] = 'application/json'
  if (tc.tho !== undefined) h['Content-Type'] = 'application/octet-stream'
  if (method !== 'GET') h['Idempotency-Key'] = crypto.randomUUID()
  let r: Response
  try {
    const body = tc.form ?? (tc.tho !== undefined ? (tc.tho as BodyInit) : tc.than !== undefined ? JSON.stringify(tc.than) : undefined)
    r = await fetchHam(dungUrl(p.may_chu, duong, tc.tham), { method, headers: h, body })
  } catch {
    throw new LoiApi(0, 'mat_ket_noi_trung_tam', MAT_KET_NOI)
  }
  goiYBanWeb(r.headers.get(HEADER_BAN))                  // bản web: mã lệch (có thể từ bộ đệm) → hỏi lại máy chủ, khác thật mới là bản mới
  if (r.ok) return r
  let than: Record<string, unknown> = {}
  try {
    than = await r.json()
  } catch { /* trả lời lỗi không phải JSON */ }
  if (r.status === 401) {
    nho = null                                           // phiên hết / thiết bị bị thu hồi: lần sau hỏi lại app
    if (laWeb()) datPhienWeb(null)                       // bản web: về màn đăng nhập
    throw new LoiApi(401, String(than.ma ?? 'chua_dang_nhap'), CHUA_DANG_NHAP, than)
  }
  throw new LoiApi(r.status, String(than.ma ?? 'loi_http'), String(than.loi ?? 'Máy chủ trung tâm báo lỗi — thử lại.'), than)
}

async function goi<T>(method: string, duong: string, tc: TuyChonGoi = {}): Promise<T> {
  if (method === 'GET' && duongLuu(duong)) return goiCoLuu<T>(duong, tc.tham ?? {})
  const r = await goiTho(method, duong, tc)
  return (r.status === 204 ? undefined : await r.json()) as T
}

/** GET trang Bản đồ / khung trang trong cửa sổ app (ngoai-tuyen.ts): đọc được thì lưu; mất mạng thì trả bản đã lưu (có thì — `docLuu`
 *  false: không, ném lỗi như thường — tải sẵn cần biết tờ có thật vừa đọc được không). */
async function goiCoLuu<T>(duong: string, tham: Tham, docLuu = true): Promise<T> {
  let r: Response
  try {
    r = await goiTho('GET', duong, { tham })
  } catch (e) {
    const luu = docLuu && e instanceof LoiApi && e.status === 0 ? await docBanLuu(duong, tham) : null
    if (!luu) throw e
    ngoaiTuyen.luc = luu.luc || new Date().toISOString()
    return luu.du_lieu as T
  }
  ngoaiTuyen.luc = ''
  const than = await r.text()
  void luuLoiDap(duong, tham, than)
  return JSON.parse(than) as T
}

export const trungTam = {
  get: <T>(duong: string, tham?: Tham) => goi<T>('GET', duong, { tham }),
  /** GET đọc từ máy chủ, không bao giờ trả bản lưu khi mất mạng (vẫn lưu lời đáp nếu là đường được lưu) — tải sẵn bản đồ. */
  getMoi: <T>(duong: string, tham?: Tham) => (duongLuu(duong) ? goiCoLuu<T>(duong, tham ?? {}, false) : goi<T>('GET', duong, { tham })),
  post: <T>(duong: string, than?: unknown) => goi<T>('POST', duong, { than }),
  patch: <T>(duong: string, than?: unknown) => goi<T>('PATCH', duong, { than }),
  put: <T>(duong: string, than?: unknown) => goi<T>('PUT', duong, { than }),
  del: <T>(duong: string, tham?: Tham) => goi<T>('DELETE', duong, { tham }),
  /** PUT thân là nội dung một file (tải file lên). */
  guiTep: <T>(duong: string, tep: Blob, tham?: Tham) => goi<T>('PUT', duong, { tham, tho: tep }),
  /** GET nội dung nhị phân (ảnh trang): thẻ ảnh không gửi được header Authorization nên trang tải bằng fetch rồi dựng URL blob. */
  async blob(duong: string): Promise<Blob> {
    return (await goiTho('GET', duong)).blob()
  },
  /** PUT nội dung tệp nguyên byte (tải tệp đơn lên kho theo sha256 — PUT /api/v1/dia-ban/{id}/tep/{sha256}). */
  taiTep: <T>(duong: string, du_lieu: Uint8Array) => goi<T>('PUT', duong, { tho: du_lieu }),
  /** POST multipart (ảnh trang chọn từ máy tính) — trình duyệt tự đặt Content-Type kèm ranh giới. */
  guiForm: <T>(duong: string, form: FormData) => goi<T>('POST', duong, { form }),
  /** GET một file rồi lưu bằng tên máy chủ đặt (Content-Disposition), không có thì `macDinh`. */
  async taiFile(duong: string, macDinh = 'tai_ve') {
    await luuFile(await goiTho('GET', duong), macDinh)
  },
  /** POST thân JSON, trả file rồi lưu bằng tên máy chủ đặt — đơn Word / PDF dựng trên máy chủ từ form (bản web: dữ liệu không lên URL). */
  async taiFilePost(duong: string, than: unknown, macDinh = 'tai_ve') {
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
    for (let hong = 0; !huy.signal.aborted;) {
      const p = await layPhien()
      if (huy.signal.aborted) return
      if (!p) { hetLuong(false); return }
      const noi = new AbortController()                  // một lần nối: bỏ khi luồng bị dừng hoặc im quá lâu
      const boNoi = () => noi.abort()
      huy.signal.addEventListener('abort', boNoi)
      let canh: ReturnType<typeof setTimeout> | undefined
      const conSong = () => { clearTimeout(canh); canh = setTimeout(boNoi, IM_TOI_DA_MS) }
      try {
        const h: Record<string, string> = { Authorization: `Bearer ${p.phien}`, Accept: 'text/event-stream' }
        if (p.ban) h['X-BaNin-Ban'] = p.ban
        conSong()
        const r = await fetchHam(`${p.may_chu}/api/v1/su-kien${conTroLuong === null ? '' : `?tu=${conTroLuong}`}`, { headers: h, signal: noi.signal })
        if (huy.signal.aborted) return
        if (r.status === 401) {
          nho = null
          hetLuong(true)
          return
        }
        if (!r.ok || !r.body) throw new Error('luồng sự kiện không mở được')
        baoNoi(true)
        hong = 0
        const doc = r.body.getReader(), giai = new TextDecoder()
        let dem = ''
        for (;;) {
          const { done, value } = await doc.read()
          if (huy.signal.aborted) return
          if (done) break
          conSong()
          dem += giai.decode(value, { stream: true })
          for (let i = dem.indexOf('\n\n'); i >= 0; i = dem.indexOf('\n\n')) {
            const sk = docKhoi(dem.slice(0, i))
            dem = dem.slice(i + 2)
            if (sk === 'het_phien') {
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
 *  kiện cũ phát lại và tự đọc lại dữ liệu mỗi lần `ketNoi(true)`). Thẻ EventSource không gửi được header Authorization nên đọc luồng bằng
 *  fetch. Đứt kết nối thì tự nối lại từ sự kiện cuối đã nhận — không mất, không lặp. Phiên hết hiệu lực (máy chủ gửi `het_phien` hoặc trả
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
