// Theo dõi việc đang chạy (một bộ hỏi định kỳ cho cả SPA — 10-tong-hop.md mục 4b.8): 1 s khi đang chạy, 3 s khi rảnh, 6 s khi tab ẩn.
// Mọi tab luôn theo dõi (việc do tab khác bấm vẫn hiện). Trang đăng ký onXong để nạp lại dữ liệu khi một việc vừa kết thúc.
// Bộ hỏi này cũng là nhịp dò kết nối của cả SPA (ketNoi): NHIP_BAO_MAT lần hỏi liên tiếp không tới được máy chủ → vỏ ứng dụng hiện dải
// "Mất kết nối với máy chủ — đang thử lại…" (AppShell), hỏi được lại thì dải tự mất; việc đang chạy trước đó mà máy chủ nay là tiến
// trình khác (đã tắt / khởi động lại — trường `may_chu` đổi) → báo một lần việc đã bị ngắt, cần chạy lại.
import { onScopeDispose, reactive } from 'vue'
import { api, LoiApi } from './client'
import { laWeb } from './la-web'
import { trangThai } from './trang-thai'

export interface DongLog {
  so: number
  chu: string
  lop: string
  /** dòng nhiễu (UserWarning, site-packages…) — LogView ẩn */
  an?: boolean
  /** dòng thuộc một hồ sơ Bước 4 (logview._ma_cua_dong): mã + loại dòng — LogView gom khối theo hồ sơ */
  ma?: string
  nhom?: 'done' | 'err' | 'start' | 'page' | 'page_loi'
  err_tail?: string
  err_k?: number
  tong?: number
}

export interface TrangThaiViec {
  dang_chay: boolean
  nhan: string
  ma_viec: string
  da_chay: string
  ket_qua: 'xong' | 'loi' | 'dung' | null
  so_viec_xong: number
  bat_dau_luc: string
  ket_thuc_luc: string
  loai: string
  du_lieu: Record<string, unknown>
  tong_dong: number
  dau_vet: string
  tien_do?: { i: number | null; n: number | null; thong_diep: string; eta_giay: number | null; pha_kho: string | null; pha: string
    thanh_pha?: string }
  dong_loi?: string[]
  /** (luồng, bước, đơn vị OCR) đọc từ lệnh của việc — null khi không phải một bước (Bản đồ, Báo cáo ngày…) */
  buoc?: { luong: 'excel' | 'ocr' | null; so: number; don_vi: string | null } | null
  /** dấu của tiến trình máy chủ — đổi khi máy chủ giao diện khởi động lại (không đổi khi nạp lại code sau F5) */
  may_chu?: string
  /** mã trang của việc (api/chay_buoc.trang_cua_viec) — '' khi máy chủ không xác định được; xem api/bao-viec.ts (12/11/2026) */
  trang?: string
  /** bản web (api/viec-web.ts): đường dẫn cụ thể trong trang của việc khi khác đường dẫn của trang (Đọc bản đồ → /quan_tri/bo_ban_do) */
  duong_dan?: string
}

export const viec = reactive({ tt: null as TrangThaiViec | null, loi: '' })

/** Số lần hỏi trạng thái liên tiếp không tới được máy chủ thì coi là mất kết nối (1 s / 3 s / 6 s một lần — xem nhip()). */
export const NHIP_BAO_MAT = 3
export const CAU_MAT_KET_NOI = 'Mất kết nối với máy chủ — đang thử lại…'
export const CAU_MAT_KET_NOI_GIAI_THICH = 'Nút bấm tạm chưa có tác dụng — kiểm chay_giao_dien.bat còn chạy không.'
export const CAU_VIEC_NGAT = 'Máy chủ giao diện tắt giữa lúc việc đang chạy — chạy lại việc này.'

/** hong: số lần hỏi hỏng liên tiếp; mat: đang hiện dải mất kết nối; viecNgat: nhãn việc vừa bị ngắt ('' = không có, đóng dải thì xóa). */
export const ketNoi = reactive({ hong: 0, mat: false, viecNgat: '' })

/** Việc đang chạy ở lần hỏi trước đã bị ngắt: lần hỏi này do một tiến trình máy chủ KHÁC trả lời (máy chủ đã tắt / khởi động lại —
 * việc chạy trong cây tiến trình của máy chủ nên chết theo). Việc xong / lỗi / bị dừng bình thường thì máy chủ vẫn là tiến trình cũ. */
export function viecBiNgat(cu: TrangThaiViec | null, moi: TrangThaiViec) {
  return !!cu && cu.dang_chay && !!cu.may_chu && !!moi.may_chu && cu.may_chu !== moi.may_chu
}

export function tieuDeViecNgat(nhan: string) {
  return `Việc «${nhan}» đã bị ngắt`
}

const nghe = new Set<(tt: TrangThaiViec) => void>()
let soNguoi = 0
let hen: ReturnType<typeof setTimeout> | null = null
let dangHoi = false

function nhip() {
  if (typeof document !== 'undefined' && document.hidden) return 6000
  return viec.tt?.dang_chay ? 1000 : 3000
}

export async function hoiNgay() {
  if (dangHoi || laWeb()) return                         // bản web: không có việc chạy trên máy để hỏi — xem api/viec-web.ts
  dangHoi = true
  try {
    const cu = viec.tt
    const moi = await api.get<TrangThaiViec>('/api/viec/trang-thai')
    viec.tt = moi
    viec.loi = ''
    ketNoi.hong = 0
    ketNoi.mat = false
    if (viecBiNgat(cu, moi)) ketNoi.viecNgat = cu!.nhan || 'đang chạy'
    if (trangThai.nguCanh) trangThai.nguCanh.dang_chay = moi.dang_chay
    const vuaXong = cu && ((cu.dang_chay && !moi.dang_chay) || cu.so_viec_xong !== moi.so_viec_xong)
    if (vuaXong) for (const f of nghe) f(moi)
  } catch (e) {
    viec.loi = (e as Error).message
    // chỉ đếm khi KHÔNG TỚI ĐƯỢC máy chủ; máy chủ trả lời bằng một lỗi (4xx / 5xx) thì kết nối vẫn còn
    if (e instanceof LoiApi && e.ma === 'mat_ket_noi' && ++ketNoi.hong >= NHIP_BAO_MAT) ketNoi.mat = true
  } finally {
    dangHoi = false
  }
}

function lich() {
  if (hen) clearTimeout(hen)
  if (soNguoi <= 0) return
  hen = setTimeout(async () => {
    await hoiNgay()
    lich()
  }, nhip())
}

/** Dùng trong setup(): bắt đầu theo dõi (một bộ hỏi cho mọi component), dừng khi không còn ai dùng. */
export function useViec(onXong?: (tt: TrangThaiViec) => void) {
  soNguoi++
  if (onXong) nghe.add(onXong)
  if (soNguoi === 1) void hoiNgay().then(lich)
  onScopeDispose(() => {
    soNguoi--
    if (onXong) nghe.delete(onXong)
    if (soNguoi <= 0 && hen) clearTimeout(hen)
  })
  return viec
}

/** Gọi ngay sau khi bấm chạy / dừng để trạng thái đổi không phải chờ nhịp. */
export async function capNhatViec() {
  await hoiNgay()
  lich()
}
