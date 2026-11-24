// Trang Nhập đơn khi Nơi làm = Máy chủ trung tâm (16/11/2026 — thay máy chủ 8510): form nhập đơn vẫn dựng trên máy (mẫu Word, Edge), còn
// ảnh CCCD + chữ ký điện thoại gửi và đơn đã lưu nằm trên máy chủ trung tâm (trung_tam/routers/don_mo.py, don_dkdd.py).
// - taoCauNoi: giữ một "đơn đang mở" trên máy chủ ứng với phiên đơn của tab (POST /dia-ban/{id}/don-mo); điện thoại (ghép bằng mã, cùng
//   tài khoản) gửi ảnh gốc vào đó; trang kéo ảnh mới về phiên đơn trên máy (POST /api/nhap-don/dien-thoai/anh — cắt thẻ, đọc QR như ảnh
//   chọn từ file) rồi ghi kết quả lên máy chủ để điện thoại hiện "cắt được thẻ", họ tên đọc được (PUT /don-mo/{id}/ket-qua).
// - taiTepLen: tải tệp (base64 từ /api/nhap-don/dung-don) lên kho của địa bàn theo sha256 — chỉ tệp máy chủ báo thiếu.
// - Bản web (GĐ9-3, docs/ban-web.md): không có máy chủ giao diện trên máy — giấy dựng trên máy chủ trung tâm
//   (trung_tam/routers/nhap_don.py, cùng khuôn /api/nhap-don/*): goiWeb thay `api` cho don.ts (mặc định, xem trước, tra thửa Bước 1,
//   phiên đơn = đơn đang mở trên máy chủ — điện thoại ghép gửi ảnh vào đó, máy chủ cắt thẻ / đọc thẻ / chuẩn hóa chữ ký); dungDon /
//   napAnhDon (ảnh chọn từ file, Ký trên màn hình) chọn đường theo laWeb() (taiGiay — nút Xuất file — bỏ 18/11/2026); luuVaoHoSoTt
//   (hộp Lưu vào hồ sơ đơn ĐKĐĐ, 18/11/2026): lưu lên máy chủ rồi ghi thẳng vào phiên ddk_<thôn> trên máy chủ.
// Ảnh CCCD là dữ liệu cá nhân: không ghi log, không nhớ ở trình duyệt.
import { api, LoiApi } from '../../api/client'
import { CHI_TRONG_APP, laWeb } from '../../api/la-web'
import { MAT_KET_NOI, trungTam } from '../../api/trung-tam'
import type { Goi, PhienDon } from './don'

export type LoaiAnh = 'truoc' | 'sau' | 'chu_ky'
export const LOAI_ANH: LoaiAnh[] = ['truoc', 'sau', 'chu_ky']

/** Trạng thái đơn đang mở trên máy chủ (GET /api/v1/don-mo/{id}). */
export interface DonMoTt {
  id: number; rev: number; dong: boolean; dia_ban_id: number
  anh: Record<string, { cat: boolean; canh_bao?: string[] }>
  anh_goc: Record<string, { sha256: string; luc: string }>
}
/** Đơn đã lưu trên máy chủ (chưa hủy) cùng mã với đơn đang nhập — `da_co` của dung-don chi_kiem trên máy chủ trung tâm (bản web,
 *  17/11/2026): lưu đơn mới trùng mã bị từ chối; đơn đó còn `da_luu` mà thiếu CCCD → nút Bổ sung CCCD. ngay: dd/mm/yyyy. */
export interface DaCoTt { id: number; thon: string; ho_ten: string; ngay: string; co_gt: boolean; trang_thai: string; phien_ban: number
  /** Đơn trùng mã là của NGƯỜI KHÁC (người hỏi không phải quản trị viên): máy chủ chỉ cho biết ngày — không sửa / bổ sung được. */
  cua_nguoi_khac?: boolean
  /** Không có đơn nhưng mã đã OCR ở các phiên này (18/11/2026 — như trên máy): Lưu bị từ chối. */
  phien_ocr?: string[] }
/** Kết quả /api/nhap-don/dung-don (tệp base64; null = không có). ngay: ngày in trên đơn vừa dựng (yyyy-mm-dd — máy chủ trung tâm trả). */
export interface DungDon {
  ma: string; thon: string; thon_ds: string[]; mau: string; ho_ten: string; so_thua: number; canh_bao: string[]; ngay?: string
  tep: Record<'don' | 'cccd' | 'chu_ky' | 'truoc' | 'sau', string | null>
  da_co?: DaCoTt | null
}
/** Một đơn đã lưu trên máy chủ trong cột Theo ngày (GET /api/v1/dia-ban/{id}/don — routers/don_dkdd.ra_don). */
export interface DonTt {
  id: number; ma: string; thon: string; ho_ten: string; mau: string; so_thua: number; ngay_luu: string; ky_bu_luc: string | null
  trang_thai: string; nguon: string; phien_ban: number; gio: string; co_chu_ky: boolean; co_gt: boolean
  tep: { don: string | null; cccd: string | null }
  chu_ky_cho: boolean; chu_ky_cho_boi: string
  /** Tên người đã lưu đơn (24/11/2026 — cùng địa bàn xem đơn của nhau; trước đó chỉ quản trị viên nhận). */
  nguoi_lam?: string
  /** Hủy được không — chỉ người lưu + quản trị viên (24/11/2026: cùng địa bàn sửa đơn của nhau, không xóa). */
  xoa_duoc?: boolean
}
// ---- xem đơn của mọi người ở địa bàn (quản trị viên từ 17/11/2026, mọi người cùng địa bàn từ 24/11/2026): ô Người làm của cột Theo
// ngày — DonTrungTam.vue
/** Giá trị "mọi người" của ô Người làm (ô chọn không nhận giá trị rỗng — Reka SelectItem). */
export const MOI_NGUOI = 'moi_nguoi'
/** Người có đơn ở địa bàn + số đơn của ngày đang xem (GET /api/v1/dia-ban/{id}/don). */
export interface NguoiLam { id: number; ten: string; so: number }
/** Mục của ô Người làm: Mọi người rồi từng người kèm số đơn của ngày. */
export function luaChonNguoiLam(ds: readonly NguoiLam[] | undefined): { label: string; value: string }[] {
  return [{ label: 'Mọi người', value: MOI_NGUOI }, ...(ds ?? []).map(n => ({ label: `${n.ten} (${n.so})`, value: String(n.id) }))]
}
/** Tham số `nguoi` của các tuyến đơn (danh sách, tìm, in, chuyển): id người đang lọc; xem mọi người → undefined (không gửi). */
export const thamNguoiLam = (chon: string): string | undefined => (chon === MOI_NGUOI ? undefined : chon)
/** Đường của In cả ngày: đơn của ngày ở địa bàn; đang lọc một người → chỉ đơn của người đó. */
export function duongInNgay(diaBan: number, ngay: string, chon: string): string {
  const nguoi = thamNguoiLam(chon)
  return `/api/v1/dia-ban/${diaBan}/don/in?ngay=${ngay}${nguoi ? `&nguoi=${nguoi}` : ''}`
}
/** Câu rê chuột của nút In cả ngày: biết đang in đơn của ai. */
export function cauInNgay(xemTatCa: boolean, tenNguoi: string): string {
  const duoi = 'một PDF in hai mặt: đơn rồi CCCD từng đơn'
  return xemTatCa ? `In cả ngày — đơn của ${tenNguoi || 'mọi người'}, ${duoi}` : `In cả ngày — ${duoi}`
}

/** Đơn này nạp được vào form để sửa không (bản web, 17/11/2026): còn `da_luu` (chưa chuyển vào OCR, chưa hủy). Đơn điện thoại gửi
 *  cũng được (lượt ba): máy chủ đổi bản ghi của app Bá Nin Quét sang ô nhập của trang (core/nhap_don_form.form_dien_thoai). Máy chủ
 *  kiểm lại khi nạp và khi lưu. */
export const suaDuocDon = (d: Pick<DonTt, 'trang_thai' | 'nguon'>, web: boolean): boolean => web && d.trang_thai !== 'huy'
/** Dòng cuối của câu rê chuột trên một đơn: bấm thì được gì. */
export function cauBamDon(d: Pick<DonTt, 'trang_thai' | 'nguon' | 'tep'>, web: boolean): string {
  if (suaDuocDon(d, web)) {
    return (d.nguon === 'dien_thoai' ? 'Đơn điện thoại gửi. ' : '') + 'Bấm để nạp vào form và sửa; chuột phải: xem PDF đơn, CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn'
  }
  return (d.tep.don ? 'Bấm để xem PDF đơn; chuột phải: CCCD, xuất Word / PDF, Ghép chữ ký, Hủy đơn' : 'Chưa có PDF đơn')
}
/** Đơn đã lưu trên máy chủ đang sửa (bản web, 17/11/2026): lưu lại đúng đơn đó — ma_khach của nó, phien_ban đã đọc lúc nạp. */
export interface DonSuaTt { ma_khach?: string; phien_ban?: number }

/** Thân POST /api/v1/dia-ban/{id}/don của nút Lưu lên máy chủ. Đơn mới: ma_khach mới theo phiên đơn. Đang sửa đơn đã lưu (`sua` có
 *  ma_khach): gửi lại ma_khach đó + phien_ban đã đọc → máy chủ CẬP NHẬT đúng đơn (giữ ngày lưu), đơn đã đổi từ lúc nạp → 409, không đè.
 *  form giữ thân đã dựng (ký bù dựng lại), ô nhập (nạp lại để sửa) và ngày in trên đơn. Bản web gửi kèm đơn đang mở (don_id): máy chủ
 *  giữ kết quả đọc thẻ của nó kèm đơn — sửa đơn sau này dòng báo cáo không mất ngày sinh, giới tính (22/11/2026). */
export function thanLuuDon(d: DungDon, than: { mau: string; du_lieu: unknown; don_id?: string }, oNhap: Record<string, unknown>,
  sha: Record<string, string>, sua: DonSuaTt | null, web: boolean) {
  return {
    ma_khach: sua?.ma_khach || `${web ? 'web' : 'may'}-${than.don_id || crypto.randomUUID()}`,
    ...(sua?.ma_khach && sua.phien_ban != null ? { phien_ban: sua.phien_ban } : {}),
    ...(web && than.don_id ? { don_id: than.don_id } : {}),
    ma: d.ma, thon: d.thon, ho_ten: d.ho_ten, mau: d.mau, so_thua: d.so_thua, nguon: 'may_tinh',
    form: { than: { mau: than.mau, du_lieu: than.du_lieu }, o_nhap: oNhap, ...(d.ngay ? { ngay_don: d.ngay } : {}) }, tep: sha,
  }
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

/** Đường của don.ts → tuyến cùng tên trên máy chủ trung tâm (bản web). Không có ở đây (sổ đơn đã lưu trên máy…) → CHI_TRONG_APP.
 *  17/11/2026: /da-luu/mo → mo-da-luu — nạp một đơn đã lưu TRÊN MÁY CHỦ vào form để sửa (don.moDaLuu dùng nguyên). */
const TUYEN_WEB: Record<string, string> = {
  'GET /api/nhap-don/mac-dinh': 'mac-dinh', 'POST /api/nhap-don/xem-truoc': 'xem-truoc', 'POST /api/nhap-don/thua': 'thua',
  'POST /api/nhap-don/dien-thoai/phien': 'phien', 'GET /api/nhap-don/dien-thoai/phien': 'phien',
  'POST /api/nhap-don/da-luu/mo': 'mo-da-luu',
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

// ---- Ký bù + Bổ sung CCCD cho đơn đã lưu trên máy chủ (17/11/2026 — bản web làm được ngay tại máy tính như chế độ trên máy)
export const CAU_KY_BU_KHONG_FORM = 'Đơn điện thoại gửi chưa sửa trên máy tính nên chưa dựng lại được để ký bù — bấm đơn ở cột Theo ngày, '
  + 'ký trên màn hình (hoặc chọn ảnh chữ ký) rồi bấm Lưu lên máy chủ; hoặc ký trong đơn trên điện thoại rồi gửi lại lô đơn.'
export const CAU_KY_BU_CHUA_KY = 'Chưa có chữ ký — ký trên màn hình, chọn ảnh chữ ký hoặc cho người dân ký trên điện thoại rồi bấm Ký bù.'
export const CAU_BO_SUNG_CHUA_THE = 'Chưa có ảnh CCCD để bổ sung — chụp bằng điện thoại hoặc chọn file thẻ trước.'

/** Ký bù một đơn đã lưu trên máy chủ: dựng lại đơn bằng dữ liệu ĐÃ LƯU (form.than — ô đang sửa dở trên form không tính) kèm chữ ký, giữ
 *  ngày in trên đơn (form.ngay_don, đơn cũ hơn → ngày lưu), tải PDF đơn + chữ ký lên rồi POST /don/{id}/ky-bu (phien_ban vừa đọc — đơn
 *  đổi giữa chừng → 409 của máy chủ). Chữ ký: `chu_ky` (base64 — chữ ký điện thoại gửi chờ ghép) hoặc chữ ký của phiên đơn `don_id`
 *  (Ký trên màn hình / Chọn ảnh chữ ký / điện thoại ký vào đơn đang mở). → mã, họ tên, ngày giữ (yyyy-mm-dd). */
export async function kyBuDonTt(diaBan: number, id: number | string, nguon: { chu_ky?: string; don_id?: string }):
Promise<{ ma: string; ho_ten: string; ngay: string }> {
  const mot = await trungTam.get<{ form: { than?: { mau: string; du_lieu: unknown }; ngay_don?: string }; phien_ban: number; ngay_luu: string
    thon: string; ma: string; ho_ten: string }>(`/api/v1/don/${id}`)
  if (!mot.form?.than) throw new LoiApi(422, 'khong_co_form', CAU_KY_BU_KHONG_FORM)
  const ngay = mot.form.ngay_don || mot.ngay_luu
  const r = await dungDon(diaBan, { ...mot.form.than, don_id: nguon.don_id ?? '', thon: mot.thon, ngay, ...(nguon.chu_ky ? { chu_ky: nguon.chu_ky } : {}) })
  if (!r.tep.chu_ky) throw new LoiApi(422, 'chua_ky', CAU_KY_BU_CHUA_KY)
  const sha = await taiTepLen(diaBan, { don: r.tep.don, chu_ky: r.tep.chu_ky })
  await trungTam.post(`/api/v1/don/${id}/ky-bu`, { phien_ban: mot.phien_ban, chu_ky: sha.chu_ky, don: sha.don })
  return { ma: mot.ma, ho_ten: mot.ho_ten, ngay }
}

/** Bổ sung CCCD cho đơn đã lưu thiếu thẻ (`dc` — da_co của hộp Lưu lên máy chủ): dựng trang CCCD từ ảnh thẻ của phiên đơn trong thân
 *  `than` (như Bổ sung CCCD trên máy: trang CCCD chỉ gồm ảnh thẻ), tải "GT.pdf" + hai mặt thẻ lên rồi POST /don/{id}/bo-sung-cccd — đơn
 *  và ngày lưu giữ nguyên. Đơn vừa có CCCD / vừa chuyển vào OCR / vừa đổi → câu 409 của máy chủ. */
export async function boSungCccdTt(diaBan: number, dc: DaCoTt, than: object): Promise<DonLuuTt> {
  const d = await dungDon(diaBan, { ...than, thon: dc.thon })
  if (!d.tep.cccd) throw new LoiApi(422, 'chua_co_the', CAU_BO_SUNG_CHUA_THE)
  const sha = await taiTepLen(diaBan, { cccd: d.tep.cccd, truoc: d.tep.truoc, sau: d.tep.sau })
  return await trungTam.post<DonLuuTt>(`/api/v1/don/${dc.id}/bo-sung-cccd`, { phien_ban: dc.phien_ban, ...sha })
}

// ---- Lưu vào hồ sơ đơn ĐKĐĐ trên bản web (18/11/2026 — hộp cùng tên của chế độ trên máy): đơn lưu lên máy chủ như nút Lưu lên máy
// chủ, rồi POST …/nhap-don/luu-ho-so ghi thẳng vào phiên ddk_<thôn> (dòng Biểu 01 "Đã kiểm", không OCR — trung_tam/don_phien.py), đơn
// thành Đã chuyển. Bước hai không ghi được (máy thợ đang OCR thôn đó, mã đã có…) thì đơn vẫn đã lưu — câu báo như loi_phien trên máy.
/** Phần trang dùng của một đơn trả về sau khi lưu (routers/don_dkdd.ra_don). */
export interface DonLuuTt { id: number; phien_ban: number; trang_thai: string; ma: string; lech_chu?: number }
/** Hộp Lưu vào hồ sơ (dạng của POST /api/nhap-don/luu-ho-so/kiem trên máy). */
export interface KiemLuu {
  ma: string; thon: string[]; thon_mac_dinh: string; thieu: string[]
  anh: { chu_ky: boolean; truoc: boolean; sau: boolean }; canh_bao: string[]; da_co: { thon: string; co_gt: boolean } | null
  sua: { id: string; ma: string; thon: string } | null          // đang sửa đơn đã lưu này: Lưu = thay hồ sơ của nó
}
/** Thôn chọn sẵn ở hộp Lưu (phiên ddk_<thôn>): thôn theo địa chỉ thửa đang hiện — cả khi sửa đơn đã lưu (22/11/2026, người dùng đổi địa
 *  chỉ đơn từ Tam Kiệu về Trung Tâm mà cột trái vẫn ghi Tam Kiệu: hộp cứ chọn lại thôn cũ); địa chỉ không khớp thôn nào (gõ tay / trống) →
 *  thôn đang lưu của đơn (`dangLuu`), rồi thôn đầu danh sách. */
export function thonChonSan(ds: readonly string[], theoDiaChi: string, dangLuu?: string | null): string {
  return [theoDiaChi, dangLuu].find(t => !!t && ds.includes(t)) ?? ds[0] ?? ''
}
export const CAU_CHUA_LUU = 'Chưa lưu được: '
/** dung-don chi_kiem của máy chủ trung tâm → nội dung hộp Lưu vào hồ sơ như trên máy (ảnh lấy từ phiên đơn đang mở). */
export function kiemTuDungDon(k: Pick<DungDon, 'ma' | 'thon' | 'thon_ds' | 'canh_bao' | 'da_co'>, anh: Record<string, unknown> | undefined,
  sua: { id: string; ma: string; thon: string } | null): KiemLuu {
  return {
    ma: k.ma, thon: k.thon_ds, thon_mac_dinh: k.thon, thieu: [], canh_bao: k.canh_bao, sua,
    anh: { chu_ky: !!anh?.chu_ky, truoc: !!anh?.truoc, sau: !!anh?.sau },
    da_co: k.da_co ? { thon: k.da_co.thon, co_gt: k.da_co.co_gt } : null,
  }
}
/** Lỗi 422 "Chưa lưu được: a; b." của dung-don (thiếu mã xã / tờ / thửa / thôn) → danh sách điều còn thiếu như hộp trên máy; lỗi
 *  khác → null. */
export function thieuTuLoi(e: unknown): string[] | null {
  if (!(e instanceof LoiApi) || e.status !== 422 || !e.loi.startsWith(CAU_CHUA_LUU)) return null
  return e.loi.slice(CAU_CHUA_LUU.length).replace(/\.$/, '').split('; ').filter(Boolean)
}
export function cauChuaGhiPhien(loi: string): string {
  return `Đã lưu đơn lên máy chủ nhưng chưa ghi được vào phiên đơn ĐKĐĐ: ${loi} — bấm Chuyển vào OCR ở cột Theo ngày để máy thợ OCR đơn này.`
}
/** Ghi đơn đã lưu trên máy chủ vào phiên ddk_<thôn> → '' (đã ghi, hoặc đơn đã ở trong phiên / việc OCR) hay câu báo chưa ghi được. */
export async function ghiVaoHoSoTt(diaBan: number, don: Pick<DonLuuTt, 'id' | 'phien_ban' | 'trang_thai'>, donId: string): Promise<string> {
  if (don.trang_thai !== 'da_luu') return ''
  try {
    await trungTam.post(nhapDonTt(diaBan, 'luu-ho-so'), { id: String(don.id), phien_ban: don.phien_ban, don_id: donId })
    return ''
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_chuyen') return ''
    return cauChuaGhiPhien(e instanceof LoiApi ? e.loi : MAT_KET_NOI)
  }
}
/** Lưu (hay Lưu thay đổi) vào hồ sơ: dựng đơn ở thôn chọn, tải tệp, lưu bản ghi đơn (như nút Lưu lên máy chủ), rồi ghi vào phiên. */
export async function luuVaoHoSoTt(diaBan: number, than: { mau: string; du_lieu: unknown; don_id?: string }, thon: string,
  oNhap: Record<string, unknown>, sua: (DonSuaTt & { id: string }) | null): Promise<{ don: DonLuuTt; loiPhien: string }> {
  const d = await dungDon(diaBan, { ...than, thon, ...(sua ? { sua_id: sua.id } : {}) })
  const sha = await taiTepLen(diaBan, d.tep)
  const don = await trungTam.post<DonLuuTt>(`/api/v1/dia-ban/${diaBan}/don`, thanLuuDon(d, than, oNhap, sha, sua, true))
  return { don, loiPhien: await ghiVaoHoSoTt(diaBan, don, than.don_id ?? '') }
}

/** Câu của hộp Lưu lên máy chủ khi mã đang nhập đã có đơn lưu (như dòng "Hồ sơ … đã lưu ở thôn …" của hộp Lưu vào hồ sơ trên máy).
 *  boSung: đơn đó thiếu CCCD, còn sửa được và phiên đã có ảnh thẻ → nút chính là Bổ sung CCCD. */
export function cauDaCo(ma: string, dc: DaCoTt, boSung: boolean): string {
  if (dc.cua_nguoi_khac) return `Mã ${ma} đã có đơn do người khác lưu ngày ${dc.ngay} — Lưu sẽ bị từ chối, không lưu trùng được; báo quản trị viên.`
  if (dc.phien_ocr?.length) return `Mã ${ma} đã OCR ở phiên ${dc.phien_ocr.join(', ')} — Lưu sẽ bị từ chối, không lưu thành đơn mới được (hồ sơ chụp trùng hoặc đọc sai mã).`
  const dau = `Đơn ${ma} đã lưu ở thôn ${dc.thon} ngày ${dc.ngay}${dc.ho_ten ? ` (${dc.ho_ten})` : ''}`
  if (dc.trang_thai !== 'da_luu') {
    return `${dau} và đã chuyển vào OCR — Lưu sẽ bị từ chối, không đè; muốn sửa${dc.co_gt ? '' : ' hay thêm CCCD'} thì bấm đơn đó ở cột Theo ngày rồi Lưu thay đổi.`
  }
  if (dc.co_gt) return `${dau}, đủ CCCD — Lưu sẽ bị từ chối, không đè; muốn sửa thì bấm đơn đó ở cột Theo ngày.`
  return boSung ? `${dau} nhưng chưa có CCCD — bấm Bổ sung CCCD để thêm trang CCCD vào đơn đó (đơn và ngày lưu giữ nguyên).`
    : `${dau} nhưng chưa có CCCD — nạp ảnh thẻ (điện thoại hoặc file) rồi bấm Bổ sung CCCD.`
}
