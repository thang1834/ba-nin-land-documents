// Nhãn máy chủ của sáu ô số + thanh Tiến độ hiện theo ngôn ngữ (#1046 đợt 67): máy chủ trả chữ tiếng Việt
// (ui/core/tien_do_hien.py o_so/thanh), trang ánh xạ sang khóa td.* — tiếng Việt nguyên văn, nhãn/câu lạ
// giữ nguyên chữ máy chủ. Gợi ý dài (goi_y) + câu chưa có kết quả theo ngôn ngữ từ đợt 68.
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import type { DuLieuBieuDo } from '../chung/bieu-do'
import { chuThon } from '../chung/cap-don-vi'

const KHOA_O_SO: Record<string, KhoaChu> = {
  'Thửa Bước 1': 'td.cot_thua_buoc1', 'Hồ sơ quét': 'td.cot_ho_so_quet', 'Đã OCR': 'td.cot_da_ocr',
  'Dòng đã kiểm': 'td.cot_dong_da_kiem', 'Báo cáo Bước 5': 'td.o_bao_cao_buoc5', 'Đã thu GCN (sổ)': 'td.cot_da_thu_gcn_so',
}

export const nhanOSo = (v: string): string => (KHOA_O_SO[v] ? chu(KHOA_O_SO[v]) : v)

/** Dòng phụ của ô số: 'còn N cần quy chủ' / 'còn N' / 'N hồ sơ đã bàn giao' / '+N ngoài phân loại' (N giữ nguyên cách ghi số máy chủ). */
export function nhanPhuOSo(v: string): string {
  let m = v.match(/^còn (.+) cần quy chủ$/)
  if (m) return chu('td.phu_con_can_quy_chu', { n: m[1]! })
  m = v.match(/^còn (.+)$/)
  if (m) return chu('td.phu_con', { n: m[1]! })
  m = v.match(/^(.+) hồ sơ đã bàn giao$/)
  if (m) return chu('td.phu_da_ban_giao', { n: m[1]! })
  m = v.match(/^\+(.+) ngoài phân loại$/)
  if (m) return chu('td.phu_ngoai_phan_loai', { n: m[1]! })
  return v
}

const KHOA_THANH: Record<string, KhoaChu> = {
  'Quy chủ': 'td.thanh_quy_chu', 'Hồ sơ đã nộp': 'td.thanh_ho_so_da_nop', 'OCR hồ sơ': 'td.thanh_ocr_ho_so',
  'Rà soát OCR': 'td.thanh_ra_soat_ocr', 'Bàn giao': 'td.thanh_ban_giao',
}

/** Chữ thanh 'Nhãn: a/b (p %)' — chỉ dịch nhãn trước dấu hai chấm, số/tỉ lệ giữ nguyên. */
export function nhanChuThanh(v: string): string {
  const m = v.match(/^([^:]+): (.+)$/)
  return m && KHOA_THANH[m[1]!] ? `${chu(KHOA_THANH[m[1]!]!)}: ${m[2]}` : v
}

const KHOA_CHU_THICH: Record<string, KhoaChu> = {
  'thửa cần quy chủ đã có tên chủ': 'td.thanh_chu_thich_quy_chu',
  'thửa có chủ đã thu GCN hoặc nộp đơn ĐKĐĐ (theo sổ)': 'td.thanh_chu_thich_ho_so_da_nop',
  'hồ sơ quét đã có kết quả Bước 4': 'td.thanh_chu_thich_ocr_ho_so',
  'dòng rà soát đã kiểm hoặc loại bỏ': 'td.thanh_chu_thich_ra_soat_ocr',
  'hồ sơ đã kiểm đã đánh dấu bàn giao (sổ bàn giao)': 'td.thanh_chu_thich_ban_giao',
}

export const nhanChuThichThanh = (v: string): string => (KHOA_CHU_THICH[v] ? chu(KHOA_CHU_THICH[v]) : v)

const KHOA_GOI_Y: Record<string, KhoaChu> = {
  'Thửa trong kết quả Bước 1, kể cả thửa UBND': 'td.goi_y_o_thua_buoc1',
  'Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/': 'td.goi_y_o_ho_so_quet',
  'Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)': 'td.goi_y_o_da_ocr',
  'Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát': 'td.goi_y_o_dong_da_kiem',
  'Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu) — chưa có sổ theo dõi': 'td.goi_y_o_da_thu_gcn_chua_so',
}

/** Gợi ý dài của sáu ô số: câu cố định ánh xạ thẳng, câu kèm số tách số giữ nguyên cách ghi máy chủ. */
export function nhanGoiYOSo(v: string): string {
  if (KHOA_GOI_Y[v]) return chu(KHOA_GOI_Y[v])
  let m = v.match(/^Thửa trong kết quả Bước 1, kể cả thửa UBND: (.+) có chủ \(đã xử lý — đi tiếp luồng scan GCN \/ đơn ĐKĐĐ\), (.+) cần quy chủ \(đất ở \/ nông nghiệp chưa có chủ \+ UBND \+ đất khác\)$/)
  if (m) return chu('td.goi_y_o_thua_buoc1_chi_tiet', { co_chu: m[1]!, can: m[2]! })
  m = v.match(/^Số file báo cáo đã xuất; (.+)\/(.+) thôn đã có báo cáo\. Sổ bàn giao: (.+) hồ sơ đã bàn giao, (.+) hồ sơ đã kiểm chờ bàn giao$/)
  if (m) return chu('td.goi_y_o_bao_cao_ban_giao', { a: m[1]!, b: m[2]!, c: m[3]!, d: m[4]! })
  m = v.match(/^Số file báo cáo đã xuất; (.+)\/(.+) thôn đã có báo cáo$/)
  if (m) return chu('td.goi_y_o_bao_cao', { a: m[1]!, b: m[2]! })
  m = v.match(/^Dòng Đã thu GCN trong sheet THEO DÕI của sổ \(danh sách phân loại ban đầu; Bước 5 tự đánh dấu\); sổ (.+) thửa, (.+) đã nộp đơn ĐKĐĐ\. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh sách phân loại, tính riêng: (.+) thửa, (.+) đã thu GCN$/)
  if (m) return chu('td.goi_y_o_da_thu_gcn_chi_tiet', { so_thua: m[1]!, don: m[2]!, ngoai_thua: m[3]!, ngoai_gcn: m[4]! })
  return v
}

/** Câu máy chủ khi địa bàn chưa có kết quả bước nào; câu lạ giữ nguyên. */
export const nhanCauTienDo = (v: string): string => (v.startsWith('Địa bàn chưa có kết quả bước nào —') ? chu('td.cau_chua_co_kq') : v)

// Nhãn biểu đồ + tab Theo thời gian máy chủ trả (#1046 đợt 69): loại/trục/nhóm của bốn biểu đồ Tiến độ,
// nhãn + đơn vị sự kiện, chỉ số mốc, cột bảng tăng theo kỳ, câu một mốc và chú thích kỳ. Tên thôn/nhãn kỳ
// là dữ liệu nên giữ nguyên; nhãn lạ hiện nguyên văn. Giá trị gốc không đổi, chỉ chữ hiện theo ngôn ngữ.
const KHOA_BIEU_DO: Record<string, KhoaChu> = {
  'Nhóm': 'td.cot_nhom', 'Thửa': 'td.cot_thua', 'Hồ sơ quét': 'td.cot_ho_so_quet',
  'Dòng rà soát': 'td.bd_dong_ra_soat', 'Đã kiểm': 'td.cot_da_kiem', 'Loại bỏ': 'td.cot_loai_bo',
  'Chưa kiểm': 'td.cot_chua_kiem', 'Đã OCR': 'td.cot_da_ocr', 'Chưa OCR': 'td.bd_chua_ocr',
  'Có chủ': 'td.cot_co_chu', 'Đã quy chủ': 'td.cot_da_quy_chu', 'Chưa quy chủ': 'td.cot_chua_quy_chu',
  'Đã thu GCN': 'td.cot_da_thu_gcn', 'Đã nộp đơn ĐKĐĐ': 'td.cot_da_nop_don', 'Còn thu hồ sơ / đơn': 'td.cot_con_thu',
  'Đất ở': 'td.nhom_dat_o', 'Đất nông nghiệp': 'td.nhom_dat_nn', 'Đất UBND': 'td.nhom_dat_ubnd',
  'Đất khác': 'td.nhom_dat_khac', 'Tổng': 'td.nhom_tong', '(chưa gán thôn)': 'td.chua_gan_thon',
  'Hồ sơ OCR mới': 'td.sk_ho_so_ocr_moi', 'Lần xuất báo cáo Bước 5': 'td.sk_xuat_bao_cao',
  'Thửa phân loại Bước 1': 'td.sk_thua_phan_loai', 'Dòng đã kiểm': 'td.cot_dong_da_kiem',
  'Thửa đã thu GCN (sổ)': 'td.chi_so_thua_thu_gcn', 'Thửa đã nộp đơn ĐKĐĐ (sổ)': 'td.chi_so_thua_nop_don',
  'Hồ sơ đã OCR': 'td.chi_so_ho_so_da_ocr', 'Thửa đã quy chủ (Bước 1)': 'td.chi_so_thua_quy_chu',
  'Kỳ': 'td.cot_ky',
}
const KHOA_DON_VI: Record<string, KhoaChu> = {
  'hồ sơ': 'td.don_vi_ho_so', 'lần': 'td.don_vi_lan', 'thửa': 'td.don_vi_thua',
}

export const nhanSuKien = (v: string, capXa?: string | null): string =>
  (v === 'Thôn' ? chuThon(capXa) : KHOA_BIEU_DO[v] ? chu(KHOA_BIEU_DO[v]) : v)
export const nhanDonVi = (v: string): string => (KHOA_DON_VI[v] ? chu(KHOA_DON_VI[v]) : v)

/** Nhãn trục số: 'Hồ sơ OCR mới (hồ sơ)' / 'Cộng dồn (hồ sơ)' — dịch cả nhãn lẫn đơn vị trong ngoặc. */
export function nhanTrucSo(v: string | undefined, capXa?: string | null): string | undefined {
  if (!v) return v
  const m = v.match(/^(.+) \(([^()]+)\)$/)
  if (m && KHOA_DON_VI[m[2]!]) {
    if (m[1] === 'Cộng dồn') return chu('td.bd_cong_don_truc', { don_vi: nhanDonVi(m[2]!) })
    if (m[1] === 'Thôn' || KHOA_BIEU_DO[m[1]!]) return `${nhanSuKien(m[1]!, capXa)} (${nhanDonVi(m[2]!)})`
  }
  return nhanSuKien(v, capXa)
}

/** Một biểu đồ máy chủ trả → bản hiện theo ngôn ngữ (trục, thứ tự nhóm, loại, từng dòng); màu/số giữ nguyên. */
export function nhanBieuDoTienDo(dl: DuLieuBieuDo, capXa?: string | null): DuLieuBieuDo {
  return {
    ...dl,
    truc_nhom: dl.truc_nhom ? nhanSuKien(dl.truc_nhom, capXa) : dl.truc_nhom,
    truc_so: nhanTrucSo(dl.truc_so, capXa),
    thu_tu: dl.thu_tu?.map(v => nhanSuKien(v, capXa)),
    loai: dl.loai.map(v => nhanSuKien(v, capXa)),
    dong: dl.dong.map(d => ({ ...d, nhom: nhanSuKien(d.nhom, capXa), loai: nhanSuKien(d.loai, capXa) })),
  }
}

/** Cột bảng tăng theo kỳ: tiêu đề 'Kỳ' + năm chỉ số mốc theo ngôn ngữ; khóa trường giữ nguyên. */
export const nhanCotKy = (cot: Cot[], capXa?: string | null): Cot[] => cot.map(c => ({ ...c, nhan: nhanSuKien(c.nhan, capXa) }))

/** Câu khi mới có một mốc chụp; số/ngày giữ nguyên cách ghi máy chủ, câu lạ giữ nguyên. */
export function nhanCauMotMoc(v: string): string {
  const m = v.match(/^Mới có một mốc \((.+)\): dòng đã kiểm (.+), đã thu GCN (.+), hồ sơ đã OCR (.+)\. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ\.$/)
  return m ? chu('td.cau_mot_moc', { ngay: m[1]!, da_kiem: m[2]!, da_thu_gcn: m[3]!, da_ocr: m[4]! }) : v
}

const KHOA_CHU_THICH_KY: Record<string, KhoaChu> = {
  'Tăng trong tuần (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)': 'td.chu_thich_ky_tuan',
  'Tăng trong tháng (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)': 'td.chu_thich_ky_thang',
}
export const nhanChuThichKy = (v: string): string => (KHOA_CHU_THICH_KY[v] ? chu(KHOA_CHU_THICH_KY[v]) : v)

// Giá trị dòng bốn bảng Tiến độ máy chủ trả (#1046 đợt 70): nhóm đất + Tổng (bảng Phân loại), (chưa gán thôn)
// (bảng Theo thôn/tờ), cột đơn + đạt/chưa đạt + câu việc tiếp theo (bảng Hồ sơ OCR theo thôn), chuỗi kèm số +
// chưa có sổ/dữ liệu (bảng Mọi địa bàn). Tên thôn/địa bàn, số, ngày giờ giữ nguyên; câu lạ hiện nguyên văn.
type Dong = Record<string, unknown>
const chuoi = (v: unknown): string | null => (typeof v === 'string' ? v : null)

export const nhanDongPhanLoai = (dong: Dong[]): Dong[] =>
  dong.map(d => ({ ...d, nhom: chuoi(d.nhom) !== null ? nhanSuKien(d.nhom as string) : d.nhom }))

export const nhanDongTheoTo = (dong: Dong[]): Dong[] =>
  dong.map(d => ({ ...d, thon: chuoi(d.thon) !== null ? nhanSuKien(d.thon as string) : d.thon }))

/** Cột Đơn ĐKĐĐ: 'N hồ sơ, M dòng chưa kiểm' (số giữ nguyên cách ghi máy chủ); trống/lạ giữ nguyên. */
export function nhanDongDon(v: string): string {
  const m = v.match(/^(.+) hồ sơ, (.+) dòng chưa kiểm$/)
  return m ? chu('td.dong_don', { n: m[1]!, m: m[2]! }) : v
}

/** Cột Báo cáo gần nhất: giờ máy chủ + ' · đạt' / ' · chưa đạt' — chỉ dịch đuôi trạng thái. */
export function nhanBaoCaoGanNhat(v: string): string {
  if (v.endsWith(' · chưa đạt')) return `${v.slice(0, -' · chưa đạt'.length)} · ${chu('td.dong_chua_dat')}`
  if (v.endsWith(' · đạt')) return `${v.slice(0, -' · đạt'.length)} · ${chu('td.dong_dat')}`
  return v
}

const KHOA_VIEC: Record<string, KhoaChu> = {
  'Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR': 'td.viec_buoc4_chua_xong',
  'Chưa có hồ sơ quét': 'td.viec_chua_co_ho_so',
  'Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR': 'td.viec_chua_xuat_bao_cao',
  'Đã rà soát xong — xuất báo cáo Bước 5 ở trang Chạy bước OCR': 'td.viec_ra_soat_xong',
  'Báo cáo gần nhất chưa đạt — sửa rồi xuất lại Bước 5': 'td.viec_bao_cao_chua_dat',
  'Bảng rà soát sửa sau lần xuất báo cáo — xuất lại Bước 5 để báo cáo và sổ theo kịp': 'td.viec_ra_soat_sua_sau',
  'Báo cáo đạt — bàn giao file và thư mục hồ sơ': 'td.viec_bao_cao_dat',
}

/** Một câu việc tiếp theo (chưa có dấu chấm cuối); null khi lạ. */
function nhanMotViec(v: string): string | null {
  if (KHOA_VIEC[v]) return chu(KHOA_VIEC[v]).replace(/\.$/, '')
  let m = v.match(/^(.+) hồ sơ chưa OCR — chạy Bước 4 ở trang Chạy bước OCR$/)
  if (m) return chu('td.viec_chua_ocr', { n: m[1]! }).replace(/\.$/, '')
  m = v.match(/^(.+) hồ sơ mới chưa OCR — chạy Bước 4$/)
  if (m) return chu('td.viec_moi_chua_ocr', { n: m[1]! }).replace(/\.$/, '')
  m = v.match(/^Rà soát (.+) dòng Chưa kiểm ở trang Rà soát OCR$/)
  if (m) return chu('td.viec_ra_soat', { n: m[1]! }).replace(/\.$/, '')
  m = v.match(/^Còn (.+) hồ sơ đã kiểm chờ bàn giao — xuất Bước 5 \(Phạm vi: chỉ hồ sơ chưa bàn giao\), mang đi rồi bấm Đánh dấu đã bàn giao ở bảng Báo cáo đã xuất$/)
  if (m) return chu('td.viec_cho_ban_giao', { n: m[1]! }).replace(/\.$/, '')
  m = v.match(/^Đã bàn giao hết (.+) hồ sơ đã kiểm$/)
  if (m) return chu('td.viec_da_ban_giao_het', { n: m[1]! }).replace(/\.$/, '')
  return null
}

/** Câu việc tiếp theo của một thôn: máy chủ ghép nhiều câu bằng '. ' — dịch từng câu, có câu lạ thì giữ nguyên cả chuỗi. */
export function nhanViecTiep(v: string): string {
  if (!v) return v
  const phan = v.replace(/\.$/, '').split('. ')
  const dich = phan.map(nhanMotViec)
  return dich.every(x => x !== null) ? `${dich.join('. ')}.` : v
}

export const nhanDongThon = (dong: Dong[]): Dong[] => dong.map(d => ({
  ...d,
  don: chuoi(d.don) !== null ? nhanDongDon(d.don as string) : d.don,
  bao_cao_gan_nhat: chuoi(d.bao_cao_gan_nhat) !== null ? nhanBaoCaoGanNhat(d.bao_cao_gan_nhat as string) : d.bao_cao_gan_nhat,
  viec: chuoi(d.viec) !== null ? nhanViecTiep(d.viec as string) : d.viec,
}))

/** Bảng Mọi địa bàn: 'N — A có chủ / B cần quy chủ', 'chưa có sổ', 'N thửa, M đã thu GCN', 'chưa có dữ liệu'; còn lại giữ nguyên. */
export const nhanDongDiaBan = (dong: Dong[]): Dong[] => dong.map(d => {
  const thua = chuoi(d.thua_buoc1)
  const mThua = thua?.match(/^(.+) — (.+) có chủ \/ (.+) cần quy chủ$/)
  const ngoai = chuoi(d.ngoai_phan_loai)
  const mNgoai = ngoai?.match(/^(.+) thửa, (.+) đã thu GCN$/)
  return {
    ...d,
    thua_buoc1: mThua ? chu('td.dong_thua_co_chu', { tong: mThua[1]!, co_chu: mThua[2]!, can: mThua[3]! }) : d.thua_buoc1,
    da_thu_gcn: d.da_thu_gcn === 'chưa có sổ' ? chu('td.dong_chua_co_so') : d.da_thu_gcn,
    ngoai_phan_loai: mNgoai ? chu('td.dong_ngoai', { n: mNgoai[1]!, m: mNgoai[2]! }) : d.ngoai_phan_loai,
    cap_nhat: d.cap_nhat === 'chưa có dữ liệu' ? chu('td.dong_chua_co_du_lieu') : d.cap_nhat,
  }
})

/** Cảnh báo sổ bàn giao hỏng máy chủ trả (#1046 đợt 84, scripts/ban_giao.doc_noi_dung qua
 *  tien_do.so_ban_giao); tên file/sheet/loại lỗi giữ nguyên, câu lạ hiện nguyên văn. */
export function nhanCanhBaoBanGiao(v: string | null | undefined): string {
  if (!v) return ''
  const goiY = chu('td.goi_y_sao_luu_so')
  let m = v.match(/^Sổ bàn giao (.+) không đọc được \((.+)\) — lấy bản trong ban_giao\/sao_luu\/ của địa bàn, hoặc đổi tên file hỏng rồi đánh dấu bàn giao lại$/)
  if (m) return chu('td.cb_so_khong_doc', { tep: m[1]!, loi: m[2]!, goi_y: goiY })
  m = v.match(/^Sổ bàn giao (.+) không có sheet "(.+)" — lấy bản trong ban_giao\/sao_luu\/ của địa bàn$/)
  if (m) return chu('td.cb_so_thieu_sheet', { tep: m[1]!, sheet: m[2]!, goi_y: goiY })
  m = v.match(/^Sổ bàn giao (.+) thiếu cột Mã hồ sơ \/ Báo cáo — lấy bản trong ban_giao\/sao_luu\/ của địa bàn$/)
  if (m) return chu('td.cb_so_thieu_cot', { tep: m[1]!, goi_y: goiY })
  return v
}

/** Câu lỗi máy chủ Tiến độ hiện theo ngôn ngữ (#1046 đợt 140): routers/tien_do.py (địa bàn / kỳ theo thời
 *  gian); nơi gọi khớp câu gốc LoiApi.loiGoc, câu lạ hiện nguyên văn để giữ câu chung theo mã. */
export function nhanLoiTienDo(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Không có địa bàn này.') return chu('std.loi_khong_co_dia_ban')
  if (v === 'Kỳ phải là tuan hoặc thang.') return chu('td.loi_ky')
  return v
}
