// Chấm điểm lên ảnh trang ở khung chi tiết của trang Tiếp nhận (14/11/2026, học CamScan): khoanh vùng đọc mã trên ảnh bìa và chỉnh 4
// góc trang. Toạ độ gửi máy chủ luôn 0–1 theo ảnh ĐANG HIỆN; phần tính (thuần) nằm ở đây, ChamAnh.vue chỉ đo khung và vẽ.
// Kiểm tứ giác giống hệt máy chủ (scripts/may_chu/nan.py kiem_goc) để nút Nắn phẳng chỉ bật khi máy chủ sẽ nhận.

export type Diem = [number, number]
/** Chỗ của ảnh (đã co vừa khung, giữa khung) trong khung chứa, px. */
export interface Khung { trai: number; tren: number; rong: number; cao: number }

export const NHAN_GOC = ['trái trên', 'phải trên', 'phải dưới', 'trái dưới'] as const
export const DIEN_TICH_TOI_THIEU = 0.05            // như nan.DIEN_TICH_TOI_THIEU

/** Ảnh `anhRong` × `anhCao` co vừa (không phóng quá cỡ thật) và nằm giữa khung `khungRong` × `khungCao` chừa `le` px mỗi bên. */
export function vuaKhung(anhRong: number, anhCao: number, khungRong: number, khungCao: number, le = 0): Khung {
  const r = Math.max(0, khungRong - 2 * le)
  const c = Math.max(0, khungCao - 2 * le)
  if (!(anhRong > 0 && anhCao > 0) || !r || !c) return { trai: le, tren: le, rong: 0, cao: 0 }
  const k = Math.min(r / anhRong, c / anhCao, 1)
  const rong = anhRong * k
  const cao = anhCao * k
  return { trai: le + (r - rong) / 2, tren: le + (c - cao) / 2, rong, cao }
}

/** Vị trí con trỏ (px, tính từ góc trên trái khung chứa) → điểm 0–1 trên ảnh, kẹp trong ảnh. */
export function diemChuan(x: number, y: number, k: Khung): Diem {
  const kep = (v: number) => Math.min(1, Math.max(0, v))
  return [kep(k.rong ? (x - k.trai) / k.rong : 0), kep(k.cao ? (y - k.tren) / k.cao : 0)]
}

/** Điểm 0–1 → px trong khung chứa. */
export function diemPx(p: Diem, k: Khung): Diem {
  return [k.trai + p[0] * k.rong, k.tren + p[1] * k.cao]
}

/** Hai góc bất kỳ (kéo hay bấm hai điểm, theo hướng nào cũng được) → [x0, y0, x1, y1] đã xếp. */
export function vungTuHaiDiem(a: Diem, b: Diem): [number, number, number, number] {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]
}

/** Vùng đủ để gửi: không phải một cái chấm (máy chủ cũng chặn vùng dưới 1 % × 0,5 %). */
export function vungDuoc(v: [number, number, number, number] | null): boolean {
  return !!v && v[2] - v[0] >= 0.01 && v[3] - v[1] >= 0.005
}

/** Diện tích tứ giác (phần của ảnh). */
export function dienTich(d: Diem[]): number {
  let s = 0
  for (let i = 0; i < d.length; i++) {
    const a = d[i]!
    const b = d[(i + 1) % d.length]!
    s += a[0] * b[1] - b[0] * a[1]
  }
  return Math.abs(s) / 2
}

/** '' khi 4 góc dùng được; không thì câu nói vì sao (như máy chủ): chưa đủ 4 góc, sai thứ tự / không lồi, quá nhỏ. */
export function loiGoc(d: Diem[]): string {
  if (d.length < 4) return `Bấm góc ${NHAN_GOC[d.length]} của tờ giấy.`
  for (let i = 0; i < 4; i++) {
    const a = d[i]!
    const b = d[(i + 1) % 4]!
    const c = d[(i + 2) % 4]!
    if ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0)
      return 'Các góc chưa đúng thứ tự trái trên, phải trên, phải dưới, trái dưới — kéo lại hoặc bấm Chấm lại.'
  }
  if (dienTich(d) < DIEN_TICH_TOI_THIEU) return 'Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy.'
  return ''
}

/** Góc gần (x, y) px nhất trong bán kính `banKinh` px → chỉ số, không có → -1 (để kéo góc đã chấm). */
export function gocGanNhat(d: Diem[], x: number, y: number, k: Khung, banKinh = 22): number {
  let tot = -1
  let min = banKinh
  d.forEach((p, i) => {
    const [px, py] = diemPx(p, k)
    const kc = Math.hypot(px - x, py - y)
    if (kc <= min) { min = kc; tot = i }
  })
  return tot
}
