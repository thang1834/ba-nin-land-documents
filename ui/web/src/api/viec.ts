// Theo dõi việc đang chạy (một bộ hỏi định kỳ cho cả SPA — 10-tong-hop.md mục 4b.8): 1 s khi đang chạy, 3 s khi rảnh, 6 s khi tab ẩn.
// Mọi tab luôn theo dõi (việc do tab khác bấm vẫn hiện). Trang đăng ký onXong để nạp lại dữ liệu khi một việc vừa kết thúc.
import { onScopeDispose, reactive } from 'vue'
import { api } from './client'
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
}

export const viec = reactive({ tt: null as TrangThaiViec | null, loi: '' })

const nghe = new Set<(tt: TrangThaiViec) => void>()
let soNguoi = 0
let hen: ReturnType<typeof setTimeout> | null = null
let dangHoi = false

function nhip() {
  if (typeof document !== 'undefined' && document.hidden) return 6000
  return viec.tt?.dang_chay ? 1000 : 3000
}

export async function hoiNgay() {
  if (dangHoi) return
  dangHoi = true
  try {
    const cu = viec.tt
    const moi = await api.get<TrangThaiViec>('/api/viec/trang-thai')
    viec.tt = moi
    viec.loi = ''
    if (trangThai.nguCanh) trangThai.nguCanh.dang_chay = moi.dang_chay
    const vuaXong = cu && ((cu.dang_chay && !moi.dang_chay) || cu.so_viec_xong !== moi.so_viec_xong)
    if (vuaXong) for (const f of nghe) f(moi)
  } catch (e) {
    viec.loi = (e as Error).message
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
