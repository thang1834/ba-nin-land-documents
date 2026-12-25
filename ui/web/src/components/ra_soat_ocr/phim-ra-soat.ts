// Phím / lệnh của trang Rà soát OCR khai với sổ phím trang (hộp Phím tắt `?` và Ctrl K — api/phim-trang.ts; tách khỏi
// pages/ra_soat_ocr.vue 01/12/2026, UX-5). Phím bắt thật ở ra-soat.ts phimRaSoat; chữ phím lấy từ api/bang-phim.ts.
// Ctrl/⌘ S = Lưu (Form: dòng đang mở; Bảng: cả hồ sơ).
import type { PhimTrang } from '../../api/phim-trang'
import { PHIM_KHUNG_ANH as KA, PHIM_RA_SOAT as KRS, PHIM_RA_SOAT_ANH as KH, PHIM_RA_SOAT_LUOI as KL } from '../../api/bang-phim'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { TRANG_THAI } from './ra-soat'

/** Việc của trang mà lệnh trong hộp Phím tắt / Ctrl K gọi được. `luu` = Lưu dòng (Form) hoặc Lưu cả hồ sơ (Bảng); `anh` = lệnh khung ảnh. */
export interface ViecPhimTrangRs {
  luu: () => void; luuKe: () => void; sangHoSo: (huong: 1 | -1) => void; doiCheDo: () => void; themDong: () => void; dongBo: () => void
  anh: (lam: string) => void
}

/** Danh sách phím của trang theo chế độ (Form / Bảng) và kiểu lưới (Dọc / Ngang). */
export function dsPhimRaSoat(laBang: boolean, doc: boolean, v: ViecPhimTrangRs): PhimTrang[] {
  const chung: PhimTrang[] = [
    { nhan: laBang ? chu('rsph.luu_ca_ho_so') : chu('rsph.luu_dong'), kbds: KRS.luu, luu: true, icon: bieuTuong('save'), chay: v.luu },
    ...(laBang ? [] : [{ nhan: chu('rsph.luu_ke'), kbds: KRS.luu_ke, chay: v.luuKe }]),
    ...TRANG_THAI.map((t, i): PhimTrang => ({ nhan: laBang ? chu('rsph.dong_dang_go', { trang_thai: t }) : t, kbds: [KRS.tt1, KRS.tt2, KRS.tt3][i] })),
    { nhan: chu('rsph.ho_so_ke'), kbds: KRS.ho_so_ke, chay: () => v.sangHoSo(1) },
    { nhan: chu('rsph.ho_so_truoc'), kbds: KRS.ho_so_truoc, chay: () => v.sangHoSo(-1) },
    { nhan: laBang ? chu('rsph.sang_form') : chu('rsph.sang_bang'), kbds: KRS.doi_che_do, chay: v.doiCheDo, icon: bieuTuong(laBang ? 'edit_document' : 'table_chart') },
  ]
  const bangPhim: PhimTrang[] = laBang ? [
    { nhan: chu('rsph.them_dong'), kbds: KRS.them_dong, chay: v.themDong, icon: bieuTuong('add') },
    { nhan: chu('rsph.dong_bo_thua'), kbds: KRS.dong_bo, chay: v.dongBo, icon: bieuTuong('swap_vert') },
    // 19/11/2026 kiểu Dọc: Enter / ↑ ↓ sang cột Excel kế, ← → sang dòng hồ sơ bên cạnh, Ctrl + D chép ô bên trái (dòng hồ sơ trước)
    { nhan: doc ? chu('rsph.sang_cot_ke') : chu('rsph.xuong_dong'), kbds: KL.xuong, nhom: chu('rsph.nhom_luoi') },
    { nhan: doc ? chu('rsph.ve_cot_truoc') : chu('rsph.len_dong'), kbds: KL.len, nhom: chu('rsph.nhom_luoi') },
    { nhan: doc ? chu('rsph.sang_dong_ben') : chu('rsph.sang_o_ben'), kbds: KL.ben, nhom: chu('rsph.nhom_luoi') },
    { nhan: doc ? chu('rsph.chep_o_trai') : chu('rsph.chep_o_tren'), kbds: KL.chep_ben, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.dan_excel'), kbds: KL.dan, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.hoan_tac'), kbds: KL.hoan_tac, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.tra_o'), kbds: KL.tra_o, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.sua_tiep'), kbds: KL.sua_tiep, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.mo_ds'), kbds: KL.mo_ds, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.dau_cuoi'), kbds: KL.dau_cuoi, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.chon_dong'), kbds: KL.chon_dong, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.chep_dong'), kbds: KL.chep_dong, nhom: chu('rsph.nhom_luoi') },
    { nhan: chu('rsph.xoa_dong'), kbds: KL.xoa_dong, nhom: chu('rsph.nhom_luoi') },
  ] : [{ nhan: chu('rsph.o_ke'), kbds: KRS.o_ke }]
  const anhPhim: PhimTrang[] = [
    { nhan: chu('rsph.trang_ke'), kbds: KH.ke, nhom: chu('rsph.nhom_anh'), chay: () => v.anh('next') },
    { nhan: chu('rsph.trang_truoc'), kbds: KH.truoc, nhom: chu('rsph.nhom_anh'), chay: () => v.anh('prev') },
    { nhan: chu('rsph.phong'), kbds: KH.phong, nhom: chu('rsph.nhom_anh') },
    { nhan: chu('rsph.vua_khung'), kbds: KH.vua, nhom: chu('rsph.nhom_anh'), chay: () => v.anh('fit') },
    { nhan: chu('rsph.xoay'), kbds: KH.xoay, nhom: chu('rsph.nhom_anh'), chay: () => v.anh('rot') },
    // 19/11/2026: phím khi đã bấm vào ảnh (ImageViewer) — trước chỉ ghi ở bảng của nút ? (đã bỏ)
    { nhan: chu('rsph.trang_truoc_sau'), kbds: KA.lat, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.trang_truoc_sau'), kbds: KA.lat_trang, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.phong_con_tro'), kbds: KA.phong, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.vua_khung'), kbds: KA.vua, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.kich_thuoc_that'), kbds: KA.that, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.xoay_90'), kbds: KA.xoay, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.van_ban_may_doc'), kbds: KA.van_ban, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.mo_rong'), kbds: KA.mo_rong, nhom: chu('rsph.nhom_anh_bam') },
    { nhan: chu('rsph.toan_man'), kbds: KA.toan_man, nhom: chu('rsph.nhom_anh_bam') },
  ]
  return [...chung, ...bangPhim, ...anhPhim]
}
