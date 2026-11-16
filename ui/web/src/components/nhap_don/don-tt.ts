// Trang Nhập đơn khi Nơi làm = Máy chủ trung tâm (16/11/2026 — thay máy chủ 8510): form nhập đơn vẫn dựng trên máy (mẫu Word, Edge), còn
// ảnh CCCD + chữ ký điện thoại gửi và đơn đã lưu nằm trên máy chủ trung tâm (trung_tam/routers/don_mo.py, don_dkdd.py).
// - taoCauNoi: giữ một "đơn đang mở" trên máy chủ ứng với phiên đơn của tab (POST /dia-ban/{id}/don-mo); điện thoại (ghép bằng mã, cùng
//   tài khoản) gửi ảnh gốc vào đó; trang kéo ảnh mới về phiên đơn trên máy (POST /api/nhap-don/dien-thoai/anh — cắt thẻ, đọc QR như ảnh
//   chọn từ file) rồi ghi kết quả lên máy chủ để điện thoại hiện "cắt được thẻ", họ tên đọc được (PUT /don-mo/{id}/ket-qua).
// - taiTepLen: tải tệp (base64 từ /api/nhap-don/dung-don) lên kho của địa bàn theo sha256 — chỉ tệp máy chủ báo thiếu.
// - Bản web (GĐ9-3, docs/ban-web.md): không có máy chủ giao diện trên máy — giấy dựng trên máy chủ trung tâm
//   (trung_tam/routers/nhap_don.py, cùng khuôn /api/nhap-don/*): goiWeb thay `api` cho don.ts (mặc định, xem trước, tra thửa Bước 1,
//   phiên đơn = đơn đang mở trên máy chủ — điện thoại ghép gửi ảnh vào đó, máy chủ cắt thẻ / đọc thẻ / chuẩn hóa chữ ký); dungDon /
//   taiGiay / napAnhDon (ảnh chọn từ file, Ký trên màn hình) chọn đường theo laWeb().
// Ảnh CCCD là dữ liệu cá nhân: không ghi log, không nhớ ở trình duyệt.
import { api, LoiApi } from '../../api/client'
import { CHI_TRONG_APP, laWeb } from '../../api/la-web'
import { trungTam } from '../../api/trung-tam'
import type { Goi, PhienDon } from './don'

export type LoaiAnh = 'truoc' | 'sau' | 'chu_ky'
export const LOAI_ANH: LoaiAnh[] = ['truoc', 'sau', 'chu_ky']

/** Trạng thái đơn đang mở trên máy chủ (GET /api/v1/don-mo/{id}). */
export interface DonMoTt {
  id: number; rev: number; dong: boolean; dia_ban_id: number
  anh: Record<string, { cat: boolean; canh_bao?: string[] }>
  anh_goc: Record<string, { sha256: string; luc: string }>
}
/** Kết quả /api/nhap-don/dung-don (tệp base64; null = không có). */
export interface DungDon {
  ma: string; thon: string; thon_ds: string[]; mau: string; ho_ten: string; so_thua: number; canh_bao: string[]
  tep: Record<'don' | 'cccd' | 'chu_ky' | 'truoc' | 'sau', string | null>
}
/** Phần trạng thái phiên đơn trên máy mà máy chủ cần (cắt được thẻ chưa, lời nhắc, họ tên / số đọc được). */
export interface KetQuaNap {
  anh: Record<string, { cat: boolean; canh_bao?: string[] }>
  cccd: { so: string; ho_ten: string; nguon: string }
}

export function b64SangByte(s: string): Uint8Array {
  const nhi = atob(s)
  const b = new Uint8Array(nhi.length)
  for (let i = 0; i < nhi.length; i++) b[i] = nhi.charCodeAt(i)
  return b
}

export async function blobSangB64(b: Blob): Promise<string> {
  const u = new Uint8Array(await b.arrayBuffer())
  let s = ''
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000))
  return btoa(s)
}

export async function sha256Hex(b: Uint8Array): Promise<string> {
  const h = new Uint8Array(await crypto.subtle.digest('SHA-256', b as BufferSource))
  return Array.from(h, x => x.toString(16).padStart(2, '0')).join('')
}

/** Tải các tệp (base64) lên kho của địa bàn: hỏi máy chủ thiếu tệp nào rồi chỉ tải phần đó → {loại: sha256} của tệp có. */
export async function taiTepLen(diaBan: number, tep: Partial<Record<string, string | null>>): Promise<Record<string, string>> {
  const byte: Record<string, Uint8Array> = {}
  const sha: Record<string, string> = {}
  for (const [k, v] of Object.entries(tep)) {
    if (!v) continue
    byte[k] = b64SangByte(v)
    sha[k] = await sha256Hex(byte[k])
  }
  const ds = [...new Set(Object.values(sha))]
  if (!ds.length) return sha
  const { thieu } = await trungTam.post<{ thieu: string[] }>(`/api/v1/dia-ban/${diaBan}/tep/thieu`, { sha256: ds })
  for (const s of thieu) {
    const k = Object.keys(sha).find(x => sha[x] === s)
    if (k) await trungTam.taiTep(`/api/v1/dia-ban/${diaBan}/tep/${s}`, byte[k])
  }
  return sha
}

/**
 * Cầu nối đơn đang mở: trang gọi `mo()` khi có phiên đơn (và mỗi lần phiên đổi — Đơn mới, lưu xong), `hoi()` định kỳ / khi có sự
 * kiện `don_mo`, `dong()` khi rời trang. napAnh: nạp một ảnh gốc vào phiên đơn trên máy (trả trạng thái phiên sau khi xử lý).
 */
export function taoCauNoi(o: {
  diaBan: () => number | null
  donId: () => string
  napAnh: (loai: LoaiAnh, anh: Blob) => Promise<KetQuaNap>
  sauNap?: () => void | Promise<void>
}) {
  let ttId: number | null = null
  let phienCua = ''                                  // phiên đơn trên máy ứng với đơn đang mở trên máy chủ
  let diaBanCua: number | null = null
  let daNap: Partial<Record<LoaiAnh, string>> = {}   // loại → sha256 ảnh gốc đã nạp
  let dang = false

  async function dongBo(st: DonMoTt) {
    if (st.dong) { ttId = null; return }
    const kq: Record<string, { sha256: string; cat: boolean; canh_bao: string[] }> = {}
    let cccd: KetQuaNap['cccd'] | undefined
    for (const loai of LOAI_ANH) {
      const goc = st.anh_goc[loai]
      if (!goc || daNap[loai] === goc.sha256) continue
      const blob = await trungTam.blob(`/api/v1/don-mo/${st.id}/anh/${loai}`)
      const r = await o.napAnh(loai, blob)
      daNap[loai] = goc.sha256
      kq[loai] = { sha256: goc.sha256, cat: !!r.anh[loai]?.cat, canh_bao: r.anh[loai]?.canh_bao ?? [] }
      cccd = r.cccd
    }
    if (Object.keys(kq).length) {
      await trungTam.put(`/api/v1/don-mo/${st.id}/ket-qua`, { anh: kq, ...(cccd ? { cccd } : {}) })
      await o.sauNap?.()
    }
  }

  /** Mở (hoặc đặt lại) đơn đang mở trên máy chủ cho phiên đơn hiện tại của tab; phiên / địa bàn đổi → đóng đơn cũ, mở đơn mới. */
  async function mo() {
    const db = o.diaBan()
    const id = o.donId()
    if (db == null || !id || dang) return
    dang = true
    try {
      if (ttId != null && (phienCua !== id || diaBanCua !== db)) {
        const cu = ttId
        ttId = null
        await trungTam.post(`/api/v1/don-mo/${cu}/dong`).catch(() => undefined)
      }
      if (phienCua !== id || diaBanCua !== db) daNap = {}
      const st = await trungTam.post<DonMoTt>(`/api/v1/dia-ban/${db}/don-mo`, { id: ttId })
      ttId = st.id
      phienCua = id
      diaBanCua = db
      await dongBo(st)
    } finally { dang = false }
  }

  /** Hỏi đơn đang mở (định kỳ / có sự kiện): ảnh mới → kéo về. Phiên đã đổi hay chưa mở → mo(). */
  async function hoi() {
    if (ttId == null || phienCua !== o.donId() || diaBanCua !== o.diaBan()) { await mo(); return }
    if (dang) return
    dang = true
    try {
      await dongBo(await trungTam.get<DonMoTt>(`/api/v1/don-mo/${ttId}`))
    } finally { dang = false }
  }

  async function dong() {
    const cu = ttId
    ttId = null
    phienCua = ''
    daNap = {}
    if (cu != null) await trungTam.post(`/api/v1/don-mo/${cu}/dong`).catch(() => undefined)
  }

  return { mo, hoi, dong, id: () => ttId }
}

// ------------------------------------------------------------------------------------------------ bản web: giấy dựng trên máy chủ trung tâm
export const CAU_DOC_DIA_BAN = 'Đang đọc địa bàn trên máy chủ trung tâm…'
const nhapDonTt = (diaBan: number, duoi: string) => `/api/v1/dia-ban/${diaBan}/nhap-don/${duoi}`
function canDiaBan(diaBan: () => number | null): number {
  const id = diaBan()
  if (id == null) throw new LoiApi(0, 'chua_dia_ban', CAU_DOC_DIA_BAN)
  return id
}

/** Đường của don.ts → tuyến cùng tên trên máy chủ trung tâm (bản web). Không có ở đây (đơn đã lưu trên máy…) → CHI_TRONG_APP. */
const TUYEN_WEB: Record<string, string> = {
  'GET /api/nhap-don/mac-dinh': 'mac-dinh', 'POST /api/nhap-don/xem-truoc': 'xem-truoc', 'POST /api/nhap-don/thua': 'thua',
  'POST /api/nhap-don/dien-thoai/phien': 'phien', 'GET /api/nhap-don/dien-thoai/phien': 'phien',
}
function duongWeb(method: string, url: string, diaBan: () => number | null): string {
  const duoi = TUYEN_WEB[`${method} ${url}`]
  if (!duoi) throw new LoiApi(404, 'chi_trong_app', CHI_TRONG_APP)
  return nhapDonTt(canDiaBan(diaBan), duoi)
}

/** Bộ gọi của don.ts khi chạy bản web: mặc định (kèm thôn đang chọn), xem trước, tra thửa Bước 1, phiên đơn → máy chủ trung tâm. */
export function goiWeb(diaBan: () => number | null, thon: () => string): Goi {
  return {
    get: async <T>(url: string, tham?: Record<string, string>): Promise<T> =>
      trungTam.get<T>(duongWeb('GET', url, diaBan), url === '/api/nhap-don/mac-dinh' ? { ...tham, thon: thon() } : tham),
    post: async <T>(url: string, than?: unknown): Promise<T> => trungTam.post<T>(duongWeb('POST', url, diaBan), than),
  }
}

/** Nạp một ảnh (multipart don_id, loai, tep) vào phiên đơn: trong app — phiên trên máy; bản web — đơn đang mở trên máy chủ trung tâm
 *  (máy chủ cắt thẻ, đọc thẻ, chuẩn hóa chữ ký như ảnh điện thoại gửi). */
export async function napAnhDon(diaBan: number | null, form: FormData): Promise<PhienDon> {
  return laWeb() ? trungTam.guiForm<PhienDon>(nhapDonTt(canDiaBan(() => diaBan), 'anh'), form)
    : api.taiLen<PhienDon>('/api/nhap-don/dien-thoai/anh', form)
}

/** Dựng đơn để lưu lên máy chủ (mã, thôn, PDF base64): trong app — máy chủ giao diện trên máy; bản web — máy chủ trung tâm. */
export function dungDon(diaBan: number, than: unknown): Promise<DungDon> {
  return laWeb() ? trungTam.post<DungDon>(nhapDonTt(diaBan, 'dung-don'), than) : api.post<DungDon>('/api/nhap-don/dung-don', than)
}

/** Xuất file Word / PDF của giấy đang xem: trong app — máy chủ giao diện; bản web — máy chủ trung tâm. */
export async function taiGiay(loai: 'word' | 'pdf', diaBan: number | null, than: unknown, macDinh: string) {
  if (laWeb()) await trungTam.taiFilePost(nhapDonTt(canDiaBan(() => diaBan), loai), than, macDinh)
  else await api.taiFilePost(`/api/nhap-don/${loai}`, than, macDinh)
}
