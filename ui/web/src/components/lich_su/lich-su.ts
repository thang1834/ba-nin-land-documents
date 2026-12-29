// Nút Lịch sử (23/11/2026, chỉ máy chủ trung tâm — trung_tam/routers/lich_su.py): kiểu dữ liệu, lời gọi và phần thuần của LichSu.vue
// (gộp trang, lọc, chữ hiển thị) cùng dấu "ô đã sửa" của trang Rà soát OCR.
import { trungTam } from '../../api/trung-tam'
import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanInLai, nhanTrangThaiDon } from '../chung/ban-do/nhan-trang-thai'
import { nhanTenCotRs } from '../ra_soat_ocr/ra-soat'
import { KHOA_NGUON } from './nhan-nguon'

export interface OLs { cot: string; ten: string; cu: string; moi: string }
export interface DongLs {
  lich_su_id: number; viec: 'them' | 'sua' | 'xoa'; ma_dong: string; ma_ho_so: string; ban_ghi_id: number | null; nhom: string
  phien_ocr_id: number | null; o: OLs[]
}
export interface LuotLs { luot: string; luc: string; email: string; ten: string; nguon: string; thiet_bi: string; cac_dong: DongLs[] }
export interface TrangLs { luot: LuotLs[]; truoc_id: number | null; duoc_sua: boolean }
export interface DongDaXoa {
  lich_su_id: number; luc: string; email: string; ten: string; nguon: string; ma_dong: string; ma_ho_so: string; ho_ten: string; o: OLs[]
}
/** Lần sửa cuối (không phải máy đọc) của một ô. */
export interface DauO { luc: string; ai: string; nguon: string; cu: string }
export type DauDong = Record<string, DauO>               // {cột: dấu}
export type DauBang = Record<string, DauDong>            // {mã dòng: {cột: dấu}}

/** Một phạm vi xem (thẻ) của LichSu.vue: dòng thời gian (`nap`) hoặc danh sách dòng đã xóa (`napXoa`). */
export interface PhamVi {
  ma: string; nhan: string
  nap?: (truocId: number | null) => Promise<TrangLs>
  napXoa?: () => Promise<{ dong: DongDaXoa[]; duoc_sua: boolean }>
  /** Nhiều dòng trong phạm vi: hiện mã dòng ở từng dòng và nút khôi phục cả lượt. */
  nhieuDong?: boolean
}
/** Các lệnh khôi phục của trang Rà soát OCR (trang khác chỉ xem: không truyền). Mỗi lệnh trả câu báo. */
export interface KhoiPhuc {
  /** Dòng của lần sửa còn trong bảng đang xem. */
  conDong(d: Pick<DongLs, 'ban_ghi_id' | 'ma_dong'>): boolean
  o(d: DongLs, cot: string[] | null, dongY: boolean): Promise<string>
  luot(luot: string): Promise<string>
  dong(lichSuId: number): Promise<string>
}

export { KHOA_NGUON }
export const tenNguon = (n: string) => (KHOA_NGUON[n] ? chu(KHOA_NGUON[n]) : n)
export const mauNguon = (n: string) => (n === 'khoi_phuc' ? 'info' : n === 'thu_hoi' || n === 'khac' ? 'warning' : 'neutral') as 'info' | 'warning' | 'neutral'
export const tenNguoi = (l: Pick<LuotLs, 'ten' | 'nguon'>) => l.ten || chu(l.nguon === 'ocr' ? 'ls.may_tho' : 'ls.may_chu')

/** '2026-11-23T08:05:09' (giờ Việt Nam) → '08:05 23/11/2026'. */
export function gioLs(luc: string): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(luc)
  return m ? `${m[4]} ${m[3]}/${m[2]}/${m[1]}` : luc
}
/** Khóa tên ô đơn ĐKĐĐ + ô phụ rà soát theo mã cột `cot` (TEN_DON/TEN_RA_SOAT của trung_tam/lich_su_doc.py — #1046 đợt 106);
 *  nhãn trùng khóa sẵn có thì dùng lại khóa đó. */
export const KHOA_TEN_O_LS: Record<string, KhoaChu> = {
  ma: 'qthl.ma_ho_so', thon: 'cap.thon', ho_ten: 'rsfd.cot_h', mau: 'nd.mau_don', so_thua: 'tht.so_thua',
  ngay_luu: 'qtnk.o_ngay_luu', ky_bu_luc: 'qtnk.o_ky_bu_luc', trang_thai: 'rsgb.cot_trang_thai', nguon: 'ls.noi_lam',
  tep_don_id: 'ls.tep_don', tep_cccd_id: 'ls.tep_cccd', tep_chu_ky_id: 'chup.chu_ky',
  tep_truoc_id: 'ls.anh_truoc_the', tep_sau_id: 'ls.anh_sau_the', ghi_chu: 'rs.ghi_chu_nguoi_kiem',
}
/** Khóa tên trường form đơn theo khóa con (APPLICATION_FIELD_LABELS của lich_su_doc.py); `parcel` máy chủ bỏ tên nên không có khóa. */
export const KHOA_TRUONG_DON_LS: Record<string, KhoaChu> = {
  ho_ten: 'rsfd.cot_h', nam_sinh: 'nd.nam_sinh', cccd: 'ls.cccd', dia_chi: 'nd.dia_chi', dien_thoai: 'nd.dien_thoai',
  email: 'ls.email', giay_to: 'ls.giay_to_kem', thua: 'nd.cot_thua', to: 'nd.cot_to', dia_chi_thua: 'ls.dia_chi_thua',
  dien_tich: 'qc.cot_dien_tich', dt_chung: 'ls.dt_chung', loai_dat: 'qc.cot_loai_dat', thoi_diem: 'ls.thoi_diem_sd',
  thoi_diem_ngay: 'ls.thoi_diem_sd_ngay', thoi_han: 'nd.cot_thoi_han', nguon_goc: 'nd.cot_nguon_goc',
  cac_thua: 'ls.dong_thua', so: 'ls.so_dinh_danh', ngay_sinh: 'rsfd.cot_j', gioi_tinh: 'rsfd.cot_k',
  nguon: 'ls.doc_tu', mau: 'nd.mau_don', ngay_don: 'ls.ngay_tren_don',
  fullName: 'rsfd.cot_h', idNumber: 'ls.cccd', address: 'nd.dia_chi', phone: 'nd.dien_thoai',
  attachments: 'ls.giay_to_kem', parcels: 'ls.dong_thua', number: 'nd.cot_thua', sheet: 'nd.cot_to',
  area: 'qc.cot_dien_tich', landUse: 'qc.cot_loai_dat', term: 'nd.cot_thoi_han', origin: 'nd.cot_nguon_goc',
  since: 'ls.thoi_diem_sd', template: 'nd.mau_don', year: 'nd.nam', month: 'td.thang', day: 'nd.ngay',
}
/** Khóa tên cột sổ theo dõi / quy chủ theo tên cột máy chủ trả (cot = ten; cột của 2_gcn_tracker + COT_QUY_CHU). */
export const KHOA_COT_SO_LS: Record<string, KhoaChu> = {
  'Mã tờ-thửa': 'tt.ma_to_thua', 'Xã 2 cấp': 'ls.cot_xa_2', 'Xã 3 cấp': 'ls.cot_xa_3',
  'Số tờ bản đồ': 'ls.cot_so_to', 'Số thứ tự thửa đất': 'ls.cot_so_thua_tt',
  'Số tờ bản đồ (3 cấp)': 'ls.cot_so_to_3', 'Số thứ tự thửa đất (3 cấp)': 'ls.cot_so_thua_3',
  'Loại đất': 'qc.cot_loai_dat', 'Mã loại đất': 'ls.cot_ma_loai_dat', 'Diện tích': 'qc.cot_dien_tich',
  'Thông tin chủ': 'tt.db_cot_chu', 'Địa chỉ thửa đất chi tiết': 'ls.cot_dia_chi_ct', 'Sheet nguồn': 'ls.cot_sheet_nguon',
  'Chủ sử dụng xác minh': 'tt.chu_xac_minh', 'Xác minh chủ': 'ls.cot_xac_minh_chu',
  'Tình trạng cấp GCN': 'ls.cot_tt_cap_gcn', 'Tình trạng giấy': 'ls.cot_tt_giay',
  'Đã thu CCCD': 'ls.cot_da_thu_cccd', 'Đã thu GCN': 'td.cot_da_thu_gcn', 'Lý do chưa thu': 'ls.cot_ly_do_chua_thu',
  'Tên file CCCD': 'ls.cot_ten_file_cccd', 'Tên file GCN': 'ls.cot_ten_file_gcn',
  'Hồ sơ GCN/GT': 'std.ho_so_gcn', 'Phiên GCN/GT': 'ls.cot_phien_gcn',
  'Đơn ĐKĐĐ': 'std.don_dkdd', 'Phiên ĐKĐĐ': 'ls.cot_phien_dkdd', 'Ghi chú': 'rsbc.cot_ghi_chu',
  'Tên chủ': 'tt.cot_ten_chu', 'Trạng thái đơn': 'tt.trang_thai_don', 'In lại': 'tt.in_lai', 'Ghi chú đơn': 'tt.ghi_chu_don',
}
/** Tên trường form đơn dựng lại từ đường dẫn `cot` (`form.than.du_lieu.cac_thua.2.to` → 'Dòng thửa 2 · Tờ' như máy chủ;
 *  nhánh thẻ CCCD thêm tiền tố, khóa lạ giữ nguyên, `parcel` bỏ tên, số thứ tự gắn vào phần trước). */
function tenTruongDonLs(cot: string): string {
  const phan = cot.split('.')
  const duong = phan.length > 2 ? phan.slice(2) : phan.slice(1)
  const ra: string[] = []
  for (const p of duong) {
    if (p === 'du_lieu' || p === 'parcel') continue
    if (/^\d+$/.test(p)) {
      if (ra.length) ra[ra.length - 1] = `${ra[ra.length - 1]} ${p}`
      else ra.push(chu('ls.muc_n', { n: p }))
    }
    else ra.push(KHOA_TRUONG_DON_LS[p] ? chu(KHOA_TRUONG_DON_LS[p]!) : p)
  }
  const ten = ra.join(' · ')
  return ten && phan[1] === 'cccd' ? chu('ls.the_cccd_tien', { ten }) : ten
}
/** Tên ô theo ngôn ngữ đang chọn: cột Excel của bảng rà soát kèm chữ cột ('H · Họ và tên' qua nhanTenCotRs),
 *  ô đơn/form đơn qua khóa theo `cot`, cột sổ theo dõi/quy chủ qua khóa theo tên cột; ô lạ giữ tên máy chủ. */
export function tenO(o: Pick<OLs, 'cot' | 'ten'>): string {
  if (/^[A-Z]{1,2}$/.test(o.cot)) return `${o.cot} · ${nhanTenCotRs(o.ten)}`
  if (KHOA_TEN_O_LS[o.cot]) return chu(KHOA_TEN_O_LS[o.cot]!)
  if (o.cot.startsWith('form.')) return tenTruongDonLs(o.cot) || o.ten
  return KHOA_COT_SO_LS[o.ten] ? chu(KHOA_COT_SO_LS[o.ten]!) : o.ten
}

/** Khóa giá trị ô Lịch sử máy chủ dựng theo cột + giá trị tiếng Việt (lich_su_doc.py APPLICATION_VALUE_LABELS/_text +
 *  DROPDOWNS của 2_gcn_tracker + trạng thái rà soát/quy chủ — #1046 đợt 109); nhãn trùng khóa sẵn có thì dùng lại. */
const KHOA_GT_THEO_COT: Record<string, Record<string, KhoaChu>> = {
  trang_thai: { 'Đã lưu': 'nd.da_luu', 'Đã chuyển vào OCR': 'ls.gt_da_chuyen', 'Đã hủy': 'chup.tt_huy',
    'Chưa kiểm': 'rsfd.tt_chua', 'Đã kiểm': 'rsfd.tt_da', 'Loại bỏ': 'rsfd.tt_loai' },
  nguon: { 'Máy tính': 'ls.gt_may_tinh', 'Điện thoại': 'nd.dien_thoai' },
  mau: { 'Đất ở': 'ndt.dat_o', 'Nông nghiệp 1 thửa': 'ls.gt_mau_nn1', 'Nông nghiệp nhiều thửa': 'ls.gt_mau_nnn' },
  template: { 'Đất ở': 'ndt.dat_o', 'Nông nghiệp 1 thửa': 'ls.gt_mau_nn1', 'Nông nghiệp nhiều thửa': 'ls.gt_mau_nnn' },
  gioi_tinh: { Nam: 'rsfd.nam', 'Nữ': 'rsfd.nu' },
  'Xác minh chủ': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh' },
  'Chủ sử dụng xác minh': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh' },
  'Tình trạng cấp GCN': { 'Chưa xác minh': 'ls.gt_chua_xac_minh', 'Đã cấp': 'ls.gt_da_cap', 'Chưa cấp': 'ls.gt_chua_cap' },
  'Tình trạng giấy': { 'Chưa rõ': 'ls.gt_chua_ro', 'Còn giữ': 'ls.gt_con_giu', 'Báo mất': 'ls.gt_bao_mat', 'Hư hỏng': 'ls.gt_hu_hong' },
  'Đã thu CCCD': { 'Chưa': 'ls.gt_chua', 'Đã thu CCCD': 'ls.gt_da_thu_cccd' },
  'Đã thu GCN': { 'Chưa': 'ls.gt_chua', 'Đã thu GCN': 'td.cot_da_thu_gcn', 'Không áp dụng': 'ls.gt_khong_ap_dung' },
}
/** Giá trị cũ/mới của một ô Lịch sử theo ngôn ngữ đang chọn: chỉ khớp mẫu đã biết theo đúng cột (trạng thái đơn/rà soát,
 *  nơi làm, mẫu đơn, giới tính, ô chọn sổ theo dõi, trạng thái đơn/In lại của quy chủ, tệp đơn Có/Đã thay, ô form
 *  đúng/sai Có/Không); giá trị người dùng nhập và giá trị lạ giữ nguyên văn. */
export function nhanGiaTriO(o: Pick<OLs, 'cot'>, v: string): string {
  if (!v) return v
  if (o.cot === 'Trạng thái đơn') return nhanTrangThaiDon(v)
  if (o.cot === 'In lại') return nhanInLai(v)
  if (/^tep_\w+_id$/.test(o.cot)) {
    if (v === 'Có') return chu('ls.gt_co')
    if (v === 'Đã thay') return chu('ls.gt_da_thay')
    return v
  }
  const khoa = KHOA_GT_THEO_COT[o.cot]?.[v] ?? KHOA_GT_THEO_COT[o.cot.split('.').at(-1)!]?.[v]
  if (khoa) return chu(khoa)
  if (o.cot.startsWith('form.')) {
    if (v === 'Có') return chu('ls.gt_co')
    if (v === 'Không') return chu('ls.gt_khong')
  }
  return v
}

/** Nối trang sau vào các lượt đang có: lượt bị cắt giữa hai trang (cùng mã) gộp lại. */
export function noiTrang(cu: LuotLs[], moi: LuotLs[]): LuotLs[] {
  const ra = cu.map(l => ({ ...l, cac_dong: [...l.cac_dong] }))
  const theoMa = new Map(ra.map(l => [l.luot, l]))
  for (const l of moi) {
    const co = theoMa.get(l.luot)
    if (co) co.cac_dong.push(...l.cac_dong)
    else ra.push(l)
  }
  return ra
}

export const TAT_CA = '(tất cả)'                        // ô chọn không nhận giá trị rỗng
export function locLuot(ds: LuotLs[], nguoi: string, nguon: string): LuotLs[] {
  return ds.filter(l => (nguoi === TAT_CA || tenNguoi(l) === nguoi) && (nguon === TAT_CA || l.nguon === nguon))
}
export function dsNguoi(ds: LuotLs[]) {
  return [{ label: chu('ls.moi_nguoi'), value: TAT_CA }, ...[...new Set(ds.map(tenNguoi))].sort().map(t => ({ label: t, value: t }))]
}
export function dsNguon(ds: LuotLs[]) {
  return [{ label: chu('ls.moi_nguon'), value: TAT_CA }, ...[...new Set(ds.map(l => l.nguon))].map(n => ({ label: tenNguon(n), value: n }))]
}

/** Chú thích của ô đã sửa: 'An · 08:05 23/11/2026 · cũ: NGUYỄN VĂN A'. */
export function cauDau(d: DauO): string {
  return `${d.ai || tenNguon(d.nguon)} · ${gioLs(d.luc)} · ${chu('ls.cu', { cu: d.cu || chu('ls.trong') })}`
}
/** Dấu của các dòng đang hiện → {'ID|cột': chú thích} cho lưới. Trạng thái không đánh dấu (dòng nào kiểm xong cũng đổi); ghi chú là cột _gc. */
export function dauLuoi(dau: DauBang, ids: string[]): Map<string, string> {
  const ra = new Map<string, string>()
  for (const id of ids) {
    for (const [c, d] of Object.entries(dau[id] ?? {})) if (c !== 'trang_thai') ra.set(`${id}|${c === 'ghi_chu' ? '_gc' : c}`, cauDau(d))
  }
  return ra
}


/** Câu thông báo khôi phục máy chủ trả (`thong_bao` của khoi-phuc/khoi-phuc-dong/khoi-phuc-luot,
 *  trung_tam/routers/lich_su.py) theo ngôn ngữ (#1046 đợt 126): mẫu đã biết qua khóa ls.tb_*,
 *  mã dòng/số giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanThongBaoKhoiPhuc(v: string): string {
  if (v === 'Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.') return chu('ls.tb_khong_doi')
  let m = v.match(/^Đã khôi phục (\d+) ô của ([^,;.]+)$/)
  if (m) return chu('ls.tb_khoi_phuc_o', { so: m[1]!, ma: m[2]! })
  m = v.match(/^Đã thêm lại dòng (.+)$/)
  if (m) return chu('ls.tb_them_lai_dong', { ma: m[1]! })
  m = v.match(/^(Đã|Không có ô nào để khôi phục)(?: (.+?))?(?:; (.+))?\.$/)
  if (!m) return v
  const phan: string[] = [], con: string[] = []
  const dau = m[2] ?? ''
  if (m[1] === 'Không có ô nào để khôi phục') phan.push(chu('ls.tb_khong_co_o'))
  for (const x of dau ? dau.split(', ') : []) {
    let n = x.match(/^khôi phục (\d+) ô của (\d+) dòng$/)
    if (n) { phan.push(chu('ls.tb_luot_khoi_phuc', { so_o: n[1]!, so_dong: n[2]! })); continue }
    n = x.match(/^thêm lại (\d+) dòng$/)
    if (n) { phan.push(chu('ls.tb_luot_them_lai', { so: n[1]! })); continue }
    return v
  }
  for (const x of m[3] ? m[3].split('; ') : []) {
    let n = x.match(/^(\d+) ô đã được sửa tiếp, giữ nguyên$/)
    if (n) { con.push(chu('ls.tb_luot_bo_qua_o', { so: n[1]! })); continue }
    n = x.match(/^(\d+) dòng bỏ qua \(dòng không còn, hoặc mã dòng đã có\)$/)
    if (n) { con.push(chu('ls.tb_luot_bo_qua_dong', { so: n[1]! })); continue }
    n = x.match(/^(\d+) dòng lượt đó thêm vẫn để lại$/)
    if (n) { con.push(chu('ls.tb_luot_dong_giu', { so: n[1]! })); continue }
    return v
  }
  if (!phan.length) return v
  return chu(m[1] === 'Đã' ? 'ls.tb_luot_da' : 'ls.tb_luot_khong', { phan: phan.join(', ') + (con.length ? '; ' + con.join('; ') : '') })
}

// ------------------------------------------------------------------------------------------------ lời gọi
type Tham = Record<string, string | number | null>
export const lichSuPhien = (phienId: number, tham: Tham) => trungTam.get<TrangLs>(`/api/v1/phien-ocr/${phienId}/lich-su`, tham)
export const dongDaXoa = (phienId: number, bang: string) =>
  trungTam.get<{ dong: DongDaXoa[]; duoc_sua: boolean }>(`/api/v1/phien-ocr/${phienId}/dong-da-xoa`, { bang })
export const oDaSua = (phienId: number, bang: string) => trungTam.get<DauBang>(`/api/v1/phien-ocr/${phienId}/o-da-sua`, { bang })
export const khoiPhucO = (dongId: number, than: { phien_ban: number; lich_su_id: number; o: string[] | null; dong_y: boolean }) =>
  trungTam.post<{ thong_bao: string }>(`/api/v1/ra-soat-dong/${dongId}/khoi-phuc`, than)
export const khoiPhucLuot = (phienId: number, luot: string) => trungTam.post<{ thong_bao: string }>(`/api/v1/phien-ocr/${phienId}/khoi-phuc-luot`, { luot })
export const khoiPhucDong = (phienId: number, lichSuId: number) =>
  trungTam.post<{ thong_bao: string }>(`/api/v1/phien-ocr/${phienId}/khoi-phuc-dong`, { lich_su_id: lichSuId })

/** Phạm vi chỉ xem của một thửa sổ theo dõi / thẻ quy chủ / đơn đã lưu. */
export function phamViDiaBan(diaBan: number, tham: { loai: 'theo_doi' | 'quy_chu' | 'don'; ma: string; tab?: string; don_id?: number }): PhamVi[] {
  return [{ ma: tham.loai, nhan: '', nap: truoc_id => trungTam.get<TrangLs>(`/api/v1/dia-ban/${diaBan}/lich-su`, { ...tham, truoc_id }) }]
}
