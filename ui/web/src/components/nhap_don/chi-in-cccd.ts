// Chỉ in CCCD (29/12/2026): chụp hai mặt thẻ rồi in một tờ A4, không điền thửa, không tạo đơn — phần thuần của
// components/nhap_don/ChiInCccd.vue và nút Chụp CCCD của trang Nhập đơn. Một nút chụp duy nhất chụp liên tiếp:
// mặt còn thiếu trước (mặt trước → mặt sau), đủ hai mặt thì chụp lại từ mặt trước; xóa một mặt thì nút chụp lại
// đúng mặt đó. Xoay/cắt lại từng mặt trước in: xoay bước 90°, phóng (cắt) + kéo lệch tâm — hộp cắt tính ở đây,
// máy chủ (trung_tam/routers/nhap_don.py chi-in-cccd/pdf) tính cùng công thức khi dựng PDF.

export type MatThe = 'truoc' | 'sau'
export const CAC_MAT: MatThe[] = ['truoc', 'sau']

/** Hình học trang in Chỉ in CCCD (mm): thẻ đúng cỡ thật (cùng số máy chủ THE_RONG_MM/THE_CAO_MM ở
 *  trung_tam/routers/nhap_don.py), tờ A4, khoảng hai mặt; lề trang in 0, ảnh đầy hộp mặt thẻ. */
export const THE_RONG_MM = 85.6
export const THE_CAO_MM = 54
export const TO_A4_RONG_MM = 210
export const TO_A4_CAO_MM = 297
export const KHOANG_HAI_MAT_MM = 12
export const LE_TRANG_IN = 0
export const DAY_KHUNG_PHAN_TRAM = 100

/** Mặt nút Chụp CCCD sẽ chụp ở lần bấm kế tiếp, theo ảnh phiên đang có ({truoc?, sau?}). */
export function matChupTiep(anh: Partial<Record<MatThe, unknown>> | null | undefined): MatThe {
  if (!anh?.truoc) return 'truoc'
  if (!anh.sau) return 'sau'
  return 'truoc'                       // đủ hai mặt: chụp lại từ mặt trước
}

/** Chỉnh một mặt trước in: xoay (độ, bước 90), phóng ≥ 1 (cắt vào giữa), kéo lệch tâm dx/dy (-0,5..0,5 theo bề rộng/cao hộp cắt). */
export interface ChinhMat { xoay: number; phong: number; dx: number; dy: number }
export const CHINH_MAC_DINH = (): ChinhMat => ({ xoay: 0, phong: 1, dx: 0, dy: 0 })

export const PHONG_TOI_DA = 3
const kep = (v: number, thap: number, cao: number) => Math.min(cao, Math.max(thap, Number.isFinite(v) ? v : thap))

/** Chuẩn hóa chỉnh mặt từ trang/máy chủ: xoay về {0,90,180,270}, phóng 1..PHONG_TOI_DA, lệch tâm -0,5..0,5. */
export function chuanChinh(c: Partial<ChinhMat> | null | undefined): ChinhMat {
  const xoay = ((Math.round((c?.xoay ?? 0) / 90) * 90) % 360 + 360) % 360
  return { xoay, phong: kep(c?.phong ?? 1, 1, PHONG_TOI_DA), dx: kep(c?.dx ?? 0, -0.5, 0.5), dy: kep(c?.dy ?? 0, -0.5, 0.5) }
}

/** Hộp cắt (x0, y0, x1, y1 theo điểm ảnh) của ảnh rong×cao khi phóng/kéo: hộp giữ tỉ lệ ảnh, rộng = rong/phong,
 *  tâm hộp lệch dx/dy tính theo bề rộng/cao của chính hộp, hộp luôn nằm trong ảnh. Cùng công thức ở máy chủ. */
export function hopCat(rong: number, cao: number, c: Pick<ChinhMat, 'phong' | 'dx' | 'dy'>): [number, number, number, number] {
  const { phong, dx, dy } = chuanChinh(c)
  const w = rong / phong
  const h = cao / phong
  const x0 = kep(rong / 2 + dx * w - w / 2, 0, rong - w)
  const y0 = kep(cao / 2 + dy * h - h / 2, 0, cao - h)
  return [x0, y0, x0 + w, y0 + h]
}

/** Một người trong danh sách Chỉ in CCCD: phiên đơn đang mở riêng (donId), tên đọc được, ảnh hai mặt, chỉnh từng mặt. */
export interface NguoiIn {
  donId: string
  hoTen: string
  anh: Partial<Record<MatThe, { cat: boolean; canh_bao?: string[]; cho?: boolean }>>
  chinh: Record<MatThe, ChinhMat>
}

export const nguoiMoi = (donId: string): NguoiIn => ({
  donId, hoTen: '', anh: {}, chinh: { truoc: CHINH_MAC_DINH(), sau: CHINH_MAC_DINH() },
})

/** Người in được (có ít nhất một mặt thẻ). */
export const inDuoc = (n: NguoiIn): boolean => CAC_MAT.some(m => n.anh[m])

/** Thân POST chi-in-cccd/pdf: chỉ người in được, mỗi người một trang, chỉnh mặt đã chuẩn hóa. */
export function thanPdf(ds: NguoiIn[]) {
  return {
    trang: ds.filter(inDuoc).map(n => ({
      don_id: n.donId,
      truoc: chuanChinh(n.chinh.truoc),
      sau: chuanChinh(n.chinh.sau),
    })),
  }
}
