// Dữ liệu và định nghĩa biểu đồ (Chart — thành phần dùng chung BieuDo.vue). Máy chủ trả dữ liệu đã xếp thứ tự và tô màu (đen – trắng
// – xám); ở đây chỉ dựng định nghĩa TanStack Charts cho UChart (Nuxt UI 4.12, prop `definition`) — UChart tự không có cột ngang nên
// cả ba kiểu đều đi qua definition: cột chồng ngang (barX + stack), cột chồng dọc (barY + stack), đường + điểm (lineY, trục loại hoặc
// trục ngày). Chú giải KHÔNG vẽ trong biểu đồ (TanStack chỉ đặt nó phía trên) — BieuDo.vue vẽ dưới biểu đồ như Altair cũ. Thứ tự trục loại = `thu_tu` (danh sách, không xếp chữ cái; kỳ trống vẫn có), thứ tự chồng / chú giải = `loai`.
import { barX, barY, defineChart, lineY, ruleX, ruleY, stack } from '@tanstack/charts'
import { scaleBand } from '@tanstack/charts/scales/band'
import { scaleLinear } from '@tanstack/charts/scales/linear'
import { scaleOrdinal } from '@tanstack/charts/scales/ordinal'
import { scalePoint } from '@tanstack/charts/scales/point'
import { scaleUtc } from '@tanstack/charts/scales/time'
import { dangToi } from '../../sang-toi'
import { dinhDangSo as dinhDangSoTheoNgonNgu } from '../../ngon-ngu'
import { BANG_MAU_BIEU_DO, MAU_CA_XA_SANG, MAU_CA_XA_TOI, MAU_CHUOI_DEN, MAU_CHUOI_DEN_TOI } from '../../mau-du-lieu'

export type KieuBieuDo = 'cot-ngang' | 'cot-doc' | 'duong'

// Hình học biểu đồ (#1049 đợt 69): TanStack Charts nhận số trực tiếp
// (px / tỉ lệ) nên cao biểu đồ, khe cột, đệm trục, độ dày đường và tỉ
// lệ nhạt màu bản "(đơn)" là hằng số JS đúng giá trị cũ.
export const CAO_COT_NGANG_TOI_THIEU = 220
export const CAO_MOI_HANG_COT_NGANG = 28
export const CAO_BIEU_DO_MAC_DINH = 260
export const KHE_COT = 1
export const DEM_TRUC_BANG = 0.2
export const DEM_TRUC_DIEM = 0.5
export const DO_DAY_DUONG = 2
export const TY_NHAT_BAN_DON = 0.45

/** Một biểu đồ: `dong` dạng dài (mỗi ô một dòng). `nhom` là ngày ISO (yyyy-mm-dd) khi `thoiGian`. */
export interface DuLieuBieuDo {
  truc_nhom?: string
  truc_so?: string
  thu_tu?: string[]
  loai: string[]
  mau: string[]
  dong: { nhom: string; loai: string; so: number }[]
}

// 18/11/2026 (người dùng: "màu của các sơ đồ này khó nhìn quá"): nhiều loại thì không dùng dải đen – xám của máy chủ nữa mà tô bảng màu
// phân biệt được (kiểu Tableau 10). Loại cùng tên gốc ("Trung Tâm" và "Trung Tâm (đơn)") chung một màu, bản "(đơn)" nhạt hơn; "(cả xã)" xám
// đậm. Một loại (đường cộng dồn) giữ màu máy chủ trả.
const tenGoc = (l: string) => l.replace(/\s*\((đơn|don)\)\s*$/i, '').trim()

function nhat(hex: string, ty = TY_NHAT_BAN_DON) {
  const n = Number.parseInt(hex.slice(1), 16)
  const kenh = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(c => Math.round(c + (255 - c) * ty))
  return `#${kenh.map(c => c.toString(16).padStart(2, '0')).join('')}`
}

/** Loại "(cả xã)" — "(cả phường)" / "(cả đặc khu)" theo cấp địa bàn (máy chủ đặt theo cấp, 28/11/2026; đặc khu #1677). */
const laCaXa = (l: string) => l.includes('(cả xã)') || l.includes('(cả phường)') || l.includes('(cả đặc khu)')

/** Màu hiển thị của từng loại (cùng thứ tự `dl.loai`) — dùng cho cả biểu đồ lẫn chú giải. Chế độ tối (#1047
 * đợt 2): chuỗi đen #0d0d0d của máy chủ (một loại) và xám đậm "(cả xã)" chìm trên nền #212121 nên đổi sang
 * bậc sáng tương ứng; bảng màu phân loại giữ nguyên ở cả hai chế độ. Đọc dangToi trong computed của BieuDo
 * nên đổi sáng/tối vẽ lại ngay. */
export function mauHienThi(dl: DuLieuBieuDo): string[] {
  if (dl.loai.length <= 1) return dl.mau.map(m => (dangToi.value && m.toLowerCase() === MAU_CHUOI_DEN ? MAU_CHUOI_DEN_TOI : m))
  const goc: string[] = []
  for (const l of dl.loai) {
    const g = tenGoc(l)
    if (!laCaXa(l) && !goc.includes(g)) goc.push(g)
  }
  return dl.loai.map((l) => {
    if (laCaXa(l)) return dangToi.value ? MAU_CA_XA_TOI : MAU_CA_XA_SANG
    const mau = BANG_MAU_BIEU_DO[goc.indexOf(tenGoc(l)) % BANG_MAU_BIEU_DO.length]!
    return tenGoc(l) === l ? mau : nhat(mau)
  })
}

export const dinhDangSo = (v: number) => dinhDangSoTheoNgonNgu(v)

function ngayUtc(iso: string) {
  return new Date(`${iso}T00:00:00Z`)
}

export function dinhDangNgay(d: Date) {
  return `${String(d.getUTCDate()).padStart(2, '0')}/${String(d.getUTCMonth() + 1).padStart(2, '0')}`
}

/** Cao như 9_tien_do.py: cột ngang max(220, 28 × số hàng) px, còn lại 260 px. */
export function caoBieuDo(kieu: KieuBieuDo, dl: DuLieuBieuDo) {
  return kieu === 'cot-ngang' ? Math.max(CAO_COT_NGANG_TOI_THIEU, CAO_MOI_HANG_COT_NGANG * (dl.thu_tu?.length ?? 0)) : CAO_BIEU_DO_MAC_DINH
}

export function dinhNghia(kieu: KieuBieuDo, dl: DuLieuBieuDo, thoiGian = false) {
  const mau = scaleOrdinal<string, string>().domain(dl.loai).range(mauHienThi(dl))
  const trucSo = { scale: scaleLinear, nice: true, grid: true, axis: { label: dl.truc_so, ticks: { format: dinhDangSo } } }
  const thuTu = dl.thu_tu ?? [...new Set(dl.dong.map(d => d.nhom))]
  if (kieu === 'cot-ngang') {
    return defineChart({
      marks: [barX(dl.dong, { x: 'so', y: 'nhom', z: 'loai', color: 'loai', inset: KHE_COT, layout: stack({ order: dl.loai }) }), ruleX([0])],
      scales: {
        y: { scale: scaleBand<string>().domain(thuTu).padding(DEM_TRUC_BANG), axis: { label: dl.truc_nhom } },
        x: trucSo,
      },
      color: { scale: mau },
      focus: 'group-y',
      maxFocusDistance: Number.POSITIVE_INFINITY,
    })
  }
  if (kieu === 'cot-doc') {
    return defineChart({
      marks: [barY(dl.dong, { x: 'nhom', y: 'so', z: 'loai', color: 'loai', inset: KHE_COT, layout: stack({ order: dl.loai }) }), ruleY([0])],
      scales: {
        x: { scale: scaleBand<string>().domain(thuTu).padding(DEM_TRUC_BANG), axis: { label: dl.truc_nhom, tickLabels: { rotate: 0 } } },
        y: trucSo,
      },
      color: { scale: mau },
      focus: 'group-x',
      maxFocusDistance: Number.POSITIVE_INFINITY,
    })
  }
  if (thoiGian) {
    const dong = dl.dong.map(d => ({ ...d, nhom: ngayUtc(d.nhom) }))
    return defineChart({
      marks: [lineY(dong, { x: 'nhom', y: 'so', z: 'loai', color: 'loai', strokeWidth: DO_DAY_DUONG, points: true })],
      scales: {
        x: { scale: scaleUtc, axis: { label: dl.truc_nhom, ticks: { format: (v: Date) => dinhDangNgay(v) } } },
        y: trucSo,
      },
      color: { scale: mau },
      focus: 'group-x',
      maxFocusDistance: Number.POSITIVE_INFINITY,
    })
  }
  return defineChart({
    marks: [lineY(dl.dong, { x: 'nhom', y: 'so', z: 'loai', color: 'loai', strokeWidth: DO_DAY_DUONG, points: true })],
    scales: {
      x: { scale: scalePoint<string>().domain(thuTu).padding(DEM_TRUC_DIEM), axis: { label: dl.truc_nhom } },
      y: trucSo,
    },
    color: { scale: mau },
    focus: 'group-x',
    maxFocusDistance: Number.POSITIVE_INFINITY,
  })
}
