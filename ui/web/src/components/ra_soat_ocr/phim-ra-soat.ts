// Phím / lệnh của trang Rà soát OCR khai với sổ phím trang (hộp Phím tắt `?` và Ctrl K — api/phim-trang.ts; tách khỏi
// pages/ra_soat_ocr.vue 01/12/2026, UX-5). Phím bắt thật ở ra-soat.ts phimRaSoat; chữ phím lấy từ api/bang-phim.ts.
// Ctrl/⌘ S = Lưu (Form: dòng đang mở; Bảng: cả hồ sơ).
import type { PhimTrang } from '../../api/phim-trang'
import { PHIM_KHUNG_ANH as KA, PHIM_RA_SOAT as KRS, PHIM_RA_SOAT_ANH as KH, PHIM_RA_SOAT_LUOI as KL } from '../../api/bang-phim'
import { bieuTuong } from '../../bieu-tuong'
import { TRANG_THAI } from './ra-soat'

export const NHOM_LUOI = 'Lưới (chế độ Bảng)', NHOM_ANH = 'Khung ảnh (cả khi đang gõ)', NHOM_ANH_BAM = 'Khung ảnh (bấm vào ảnh trước)'

/** Việc của trang mà lệnh trong hộp Phím tắt / Ctrl K gọi được. `luu` = Lưu dòng (Form) hoặc Lưu cả hồ sơ (Bảng); `anh` = lệnh khung ảnh. */
export interface ViecPhimTrangRs {
  luu: () => void; luuKe: () => void; sangHoSo: (huong: 1 | -1) => void; doiCheDo: () => void; themDong: () => void; dongBo: () => void
  anh: (lam: string) => void
}

/** Danh sách phím của trang theo chế độ (Form / Bảng) và kiểu lưới (Dọc / Ngang). */
export function dsPhimRaSoat(laBang: boolean, doc: boolean, v: ViecPhimTrangRs): PhimTrang[] {
  const chung: PhimTrang[] = [
    { nhan: laBang ? 'Lưu, Đã kiểm cả hồ sơ' : 'Lưu dòng', kbds: KRS.luu, luu: true, icon: bieuTuong('save'), chay: v.luu },
    ...(laBang ? [] : [{ nhan: 'Lưu và sang dòng kế', kbds: KRS.luu_ke, chay: v.luuKe }]),
    ...TRANG_THAI.map((t, i): PhimTrang => ({ nhan: laBang ? `${t} (dòng đang gõ)` : t, kbds: [KRS.tt1, KRS.tt2, KRS.tt3][i] })),
    { nhan: 'Hồ sơ kế', kbds: KRS.ho_so_ke, chay: () => v.sangHoSo(1) },
    { nhan: 'Hồ sơ trước', kbds: KRS.ho_so_truoc, chay: () => v.sangHoSo(-1) },
    { nhan: laBang ? 'Chuyển sang Form' : 'Chuyển sang Bảng', kbds: KRS.doi_che_do, chay: v.doiCheDo, icon: bieuTuong(laBang ? 'edit_document' : 'table_chart') },
  ]
  const bangPhim: PhimTrang[] = laBang ? [
    { nhan: '＋ Thêm dòng (dòng đang mở)', kbds: KRS.them_dong, chay: v.themDong, icon: bieuTuong('add') },
    { nhan: 'Đồng bộ thửa', kbds: KRS.dong_bo, chay: v.dongBo, icon: bieuTuong('swap_vert') },
    // 19/11/2026 kiểu Dọc: Enter / ↑ ↓ sang cột Excel kế, ← → sang dòng hồ sơ bên cạnh, Ctrl + D chép ô bên trái (dòng hồ sơ trước)
    { nhan: doc ? 'Sang cột kế (hàng dưới)' : 'Xuống dòng', kbds: KL.xuong, nhom: NHOM_LUOI },
    { nhan: doc ? 'Về cột trước (hàng trên)' : 'Lên dòng', kbds: KL.len, nhom: NHOM_LUOI },
    { nhan: doc ? 'Sang dòng hồ sơ bên (con trỏ ở mép ô)' : 'Sang ô bên (con trỏ ở mép ô)', kbds: KL.ben, nhom: NHOM_LUOI },
    { nhan: doc ? 'Chép ô bên trái' : 'Chép ô phía trên', kbds: KL.chep_ben, nhom: NHOM_LUOI },
    { nhan: 'Dán khối ô từ Excel', kbds: KL.dan, nhom: NHOM_LUOI },
    { nhan: 'Hoàn tác', kbds: KL.hoan_tac, nhom: NHOM_LUOI },
    { nhan: 'Trả ô về giá trị lúc vào', kbds: KL.tra_o, nhom: NHOM_LUOI },
    { nhan: 'Sửa tiếp (con trỏ về cuối ô)', kbds: KL.sua_tiep, nhom: NHOM_LUOI },
    { nhan: 'Mở danh sách của ô chọn', kbds: KL.mo_ds, nhom: NHOM_LUOI },
    { nhan: 'Ô đầu / ô cuối', kbds: KL.dau_cuoi, nhom: NHOM_LUOI },
    { nhan: 'Chọn dòng đang gõ', kbds: KL.chon_dong, nhom: NHOM_LUOI },
    { nhan: 'Chép các dòng đã chọn (dán vào Excel)', kbds: KL.chep_dong, nhom: NHOM_LUOI },
    { nhan: 'Xóa các dòng đã chọn', kbds: KL.xoa_dong, nhom: NHOM_LUOI },
  ] : [{ nhan: 'Sang ô kế', kbds: KRS.o_ke }]
  const anhPhim: PhimTrang[] = [
    { nhan: 'Trang ảnh kế', kbds: KH.ke, nhom: NHOM_ANH, chay: () => v.anh('next') },
    { nhan: 'Trang ảnh trước', kbds: KH.truoc, nhom: NHOM_ANH, chay: () => v.anh('prev') },
    { nhan: 'Phóng to / thu nhỏ', kbds: KH.phong, nhom: NHOM_ANH },
    { nhan: 'Vừa khung', kbds: KH.vua, nhom: NHOM_ANH, chay: () => v.anh('fit') },
    { nhan: 'Xoay ảnh', kbds: KH.xoay, nhom: NHOM_ANH, chay: () => v.anh('rot') },
    // 19/11/2026: phím khi đã bấm vào ảnh (ImageViewer) — trước chỉ ghi ở bảng của nút ? (đã bỏ)
    { nhan: 'Trang ảnh trước / sau', kbds: KA.lat, nhom: NHOM_ANH_BAM },
    { nhan: 'Trang ảnh trước / sau', kbds: KA.lat_trang, nhom: NHOM_ANH_BAM },
    { nhan: 'Phóng quanh con trỏ (cả lăn chuột)', kbds: KA.phong, nhom: NHOM_ANH_BAM },
    { nhan: 'Vừa khung', kbds: KA.vua, nhom: NHOM_ANH_BAM },
    { nhan: 'Kích thước thật', kbds: KA.that, nhom: NHOM_ANH_BAM },
    { nhan: 'Xoay 90°', kbds: KA.xoay, nhom: NHOM_ANH_BAM },
    { nhan: 'Văn bản máy đọc của trang', kbds: KA.van_ban, nhom: NHOM_ANH_BAM },
    { nhan: 'Mở rộng khung phủ cửa sổ (Esc thu)', kbds: KA.mo_rong, nhom: NHOM_ANH_BAM },
    { nhan: 'Toàn màn hình', kbds: KA.toan_man, nhom: NHOM_ANH_BAM },
  ]
  return [...chung, ...bangPhim, ...anhPhim]
}
