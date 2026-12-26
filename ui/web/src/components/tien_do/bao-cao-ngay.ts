// Tab Báo cáo ngày (khung "BÁO CÁO CÔNG VIỆC" 12/11/2026): kiểu dữ liệu của GET /api/bao-cao-ngay/bao-cao và phần thuần của form số
// nhập tay (phân khai 2026 / 2027, đã bàn giao VPĐK theo loại đất) — ô để trống = chưa nhập (null), khác 0. Từ 17/11/2026 Tổng phân
// khai tự tính từ danh sách phân loại theo thôn (tong_phan_khai luôn là số); Phân khai 2026 / 2027 nhập tay không còn cộng vào tổng;
// dòng mã 'ngoai' của bảng thôn = thửa trên hồ sơ chưa khớp danh sách phân khai (không có Tổng phải làm / Còn lại), ở bảng Tổng hợp tách
// thành khối riêng `ngoai`.
import type { Cot } from '../chung/bang'
import { chu as chuNN, dinhDangSo, type KhoaChu } from '../../ngon-ngu'

export interface Dong {
  ma: string; nhan: string; tong: number; thu_gcn: number; hoan_gcn: number; thu_don: number; hoan_don: number
  giao_gcn: number | null; giao_don: number | null; con: number | null; ngay: string
  /** [H, I] là số tự đếm từ sổ bàn giao (14/11/2026) — ô form để trống = giữ tự đếm; gõ số = số nhập tay (thắng). */
  giao_tu?: [boolean, boolean]
}
export interface Tong { tong: number; thu_gcn: number; hoan_gcn: number; thu_don: number; hoan_don: number; giao_gcn: number; giao_don: number; con: number }
export interface Thon { thon: string; phan_khai_2026: number | null; phan_khai_2027: number | null; dong: Dong[]; tong: Tong }
/** Sáu số triển khai của một phần (trong hoặc chưa khớp danh sách phân khai). */
export interface TrienKhai { thu_gcn: number; hoan_gcn: number; thu_don: number; hoan_don: number; giao_gcn: number; giao_don: number }
/** Mã dòng "Chưa khớp danh sách phân khai" của bảng thôn. */
export const MA_NGOAI = 'ngoai'
/** Một dòng bảng Tổng hợp: sáu số triển khai là phần TRONG danh sách phân khai, `ngoai` là phần ngoài; con = tổng phân khai − đã bàn
 *  giao trong danh sách. */
export interface HangTong extends TrienKhai {
  stt?: number; thon?: string; phan_khai_2026: number | null; phan_khai_2027: number | null; tong_phan_khai: number
  ngoai: TrienKhai; con: number
}
/** Một sheet phụ của file (tờ bản đồ thôn cũ, quy đổi tờ) dạng bảng — bảng của trang tự có cột STT. */
export interface BangPhu { ten: string; chu_thich: string; cot: Cot[]; dong: Record<string, string>[] }
export interface BaoCao {
  ky: string; tong_hop: HangTong[]; tong_cong: HangTong; thon: Thon[]; chua_cap_nhat: boolean
  /** Cách tính Tổng phân khai của lượt cập nhật gần nhất (dòng ghi chú dưới bảng TỔNG HỢP của file); chưa cập nhật → ''. */
  ghi_chu: string
  bang_phu: BangPhu[]
}
// Nhãn máy chủ tab Báo cáo ngày hiện theo ngôn ngữ (#1046 đợt 71): nhãn bảy dòng loại đất của bảng thôn
// (LOAI_DAT phía máy chủ, dòng chưa khớp dùng lại khóa bcn.chua_khop), tên ba bảng phụ cuối file và câu ghi chú
// cách tính Tổng phân khai (cau_phan_khai). Tiếng Việt nguyên văn, số giữ nguyên cách ghi máy chủ, nhãn/câu lạ
// hiện nguyên văn; giá trị gốc không đổi, chỉ chữ hiện.
const KHOA_DONG: Record<string, KhoaChu> = {
  'Đất ở có chủ': 'bcn.dong_o_co', 'Đất ở không chủ': 'bcn.dong_o_khong',
  'Đất NN có chủ': 'bcn.dong_nn_co', 'Đất NN không chủ': 'bcn.dong_nn_khong',
  'Đất khác có chủ': 'bcn.dong_khac_co', 'Đất khác không có chủ': 'bcn.dong_khac_khong',
  'Chưa khớp danh sách phân khai': 'bcn.chua_khop',
}
export const nhanDongLoaiDat = (v: string): string => (KHOA_DONG[v] ? chuNN(KHOA_DONG[v]) : v)

const KHOA_BANG_PHU: Record<string, KhoaChu> = {
  'Tờ bản đồ thôn cũ': 'bcn.bang_phu_thon_cu', 'TỜ BẢN ĐỒ THÔN CŨ': 'bcn.bang_phu_thon_cu',
  'Quy đổi tờ bản đồ': 'bcn.bang_phu_quy_doi', 'QUY ĐỔI TỜ BẢN ĐỒ': 'bcn.bang_phu_quy_doi',
  'Lưu ý': 'bcn.bang_phu_luu_y', 'LƯU Ý': 'bcn.bang_phu_luu_y',
}
export const nhanBangPhu = (v: string): string => (KHOA_BANG_PHU[v] ? chuNN(KHOA_BANG_PHU[v]) : v)

// Chú thích + nhãn cột ba bảng phụ (#1046 đợt 72): chú thích máy chủ ghép cố định (hai vế tùy chọn), cột theo
// danh sách cột của từng sheet phụ; tên thôn/xã, ngày và số giữ nguyên, câu/cột lạ hiện nguyên văn.
export function nhanChuThichBangPhu(v: string): string {
  const thonCu = 'Tờ hiện hành: số tờ bản đồ địa chính đang dùng (2 cấp) — Tổng phân khai của thôn đếm thửa theo các tờ này. Tờ của thôn cũ: số tờ theo xã cũ, trước quy đổi (3 cấp); bảng quy đổi ở sheet QUY ĐỔI TỜ BẢN ĐỒ.'
  if (v === thonCu) return chuNN('bcn.chu_thich_thon_cu')
  if (v === `${thonCu} Địa bàn chưa khai thôn cũ gộp vào thôn.`)
    return chuNN('bcn.chu_thich_thon_cu') + chuNN('bcn.chu_thich_thon_cu_chua_khai')
  const quyDoi = 'Tờ hiện hành = tờ theo xã cũ + số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số.'
  if (v === quyDoi) return chuNN('bcn.chu_thich_quy_doi')
  const mQuyDoi = v.match(/^Tờ hiện hành = tờ theo xã cũ \+ số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số\. Xã cũ mặc định của thôn: (.+)\.$/)
  if (mQuyDoi) return chuNN('bcn.chu_thich_quy_doi') + chuNN('bcn.chu_thich_quy_doi_mac_dinh', { ds: mQuyDoi[1]! })
  const mLuuY = v.match(/^Ghi lại mỗi lượt cập nhật — lượt gần nhất: (.+)\. Dòng "Tờ …" dưới một lưu ý là số thửa của từng tờ\.$/)
  if (mLuuY) return chuNN('bcn.chu_thich_luu_y', { ngay: mLuuY[1]! })
  return v
}

const KHOA_COT_PHU: Record<string, KhoaChu> = {
  'Thôn / TDP': 'chung.nhan_thon', 'Tờ hiện hành của thôn (2 cấp)': 'bcn.cot_to_hien_hanh_thon',
  'Thôn cũ gộp vào': 'bcn.cot_thon_cu_gop', 'Xã cũ': 'bcn.cot_xa_cu',
  'Tờ của thôn cũ (số tờ xã cũ, 3 cấp)': 'bcn.cot_to_thon_cu',
  'Tờ hiện hành tương ứng (sau quy đổi)': 'bcn.cot_to_tuong_ung',
  'Tờ theo xã cũ (3 cấp)': 'bcn.cot_to_xa_cu', 'Cộng thêm': 'bcn.cot_cong_them',
  'Tờ hiện hành (2 cấp)': 'bcn.cot_to_hien_hanh',
  'Tờ đã đánh lại số thửa (số hiện hành)': 'bcn.cot_to_danh_lai',
  'Lưu ý': 'bcn.bang_phu_luu_y', 'Số thửa': 'bcn.cot_so_thua', 'Giải thích': 'bcn.cot_giai_thich',
}
export const nhanCotBangPhu = (cot: Cot[]): Cot[] =>
  cot.map(c => (KHOA_COT_PHU[c.nhan] ? { ...c, nhan: chuNN(KHOA_COT_PHU[c.nhan]!) } : c))

const KHOA_LY_DO: Record<string, KhoaChu> = {
  'chưa có tờ / thửa bản đồ địa chính': 'bcn.ly_do_thieu',
  'có số thửa không có trên tờ đó của danh sách': 'bcn.ly_do_lech_thua',
  'ở tờ không có trong danh sách': 'bcn.ly_do_lech_to',
  'trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)': 'bcn.ly_do_thon_khac',
}

/** Câu ghi chú phân khai máy chủ ghép: câu đầu cố định kèm số, hai vế tùy chọn ngăn '; ', câu chưa khớp tùy chọn
 *  kèm chi tiết lý do. Khớp hết mẫu mới dịch, lệch một chỗ giữ nguyên cả câu. */
export function nhanGhiChuPhanKhai(v: string): string {
  const m = v.match(/^Tổng phân khai 2026-2027 là số thửa của danh sách phân loại \(Bước 1\) chia theo thôn dựa trên tờ bản đồ của thôn \(Phân khai 2026 \/ 2027 nhập tay nếu chia theo năm, không cộng vào tổng\)\. Danh sách có (.+?) thửa(?:; (.+?) thửa ở tờ chung của nhiều thôn tính cho mọi thôn có tờ đó nên cộng các thôn ra (.+?) — dòng TỔNG CỘNG ghi số thửa không trùng: (.+?))?(?:; (.+?) thửa ở tờ chưa gán thôn chưa tính cho thôn nào)?\.(?: (.+?) thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai(?:: (.+?))?\. Các thửa này tính riêng ở khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm \(chi tiết ở sheet LƯU Ý\)\.)?$/)
  if (!m) return v
  let ra = chuNN('bcn.ghi_chu_dau', { n: m[1]! })
  if (m[2]) ra += `; ${chuNN('bcn.ghi_chu_chung', { a: m[2], b: m[3]!, c: m[4]! })}`
  if (m[5]) ra += `; ${chuNN('bcn.ghi_chu_chua_gan', { n: m[5] })}`
  ra += '.'
  if (m[6]) {
    let them = ''
    if (m[7]) {
      const phan: string[] = []
      for (const muc of m[7].split(', ')) {
        const mm = muc.match(/^(.+?) thửa (.+)$/)
        if (!mm || !KHOA_LY_DO[mm[2]!]) return v
        phan.push(chuNN('bcn.ghi_chu_ly_do_so', { n: mm[1]!, ly_do: chuNN(KHOA_LY_DO[mm[2]!]!) }))
      }
      them = `: ${phan.join(', ')}`
    }
    ra += ` ${chuNN('bcn.ghi_chu_ngoai', { n: m[6], them })}`
  }
  return ra
}

/** Form của một thôn: mọi ô là chữ người gõ; giao[mã loại đất] = [đã cấp GCN, đơn đăng ký]. */
export interface Form { pk26: string; pk27: string; giao: Record<string, [string, string]> }

/** Số theo ngôn ngữ đang chọn (vi: dấu chấm ngăn nghìn); null / undefined → '' (ô nhập tay còn trống). */
export const so = (v: number | null | undefined): string => v === null || v === undefined ? '' : dinhDangSo(v)

/** Ô số nhập tay: trống → null; số nguyên không âm (cho phép dấu chấm / phẩy ngăn nghìn) → số; còn lại → undefined (gõ sai). */
export function docSo(chu: string | number | null | undefined): number | null | undefined {
  const s = String(chu ?? '').trim().replace(/[.,\s]/g, '')
  if (!s) return null
  return /^\d{1,7}$/.test(s) ? Number(s) : undefined
}

const chu = (v: number | null) => v === null ? '' : String(v)

/** Số nhập tay đang có của ô H (j = 0) / I (j = 1): ô tự đếm → null (form để trống). */
export const soTay = (d: Dong, j: 0 | 1): number | null => (d.giao_tu?.[j] ? null : j ? d.giao_don : d.giao_gcn)

export function formTu(t: Thon): Form {
  return { pk26: chu(t.phan_khai_2026), pk27: chu(t.phan_khai_2027),
    giao: Object.fromEntries(t.dong.map(d => [d.ma, [chu(soTay(d, 0)), chu(soTay(d, 1))] as [string, string]])) }
}

/** Form có ô gõ sai (không phải số nguyên không âm). */
export function saiForm(f: Form): boolean {
  return [f.pk26, f.pk27, ...Object.values(f.giao).flat()].some(v => docSo(v) === undefined)
}

/** Form khác số đang có trong file (ô gõ sai cũng tính là khác). */
export function khacForm(f: Form, t: Thon): boolean {
  return docSo(f.pk26) !== t.phan_khai_2026 || docSo(f.pk27) !== t.phan_khai_2027
    || t.dong.some(d => docSo(f.giao[d.ma]?.[0]) !== soTay(d, 0) || docSo(f.giao[d.ma]?.[1]) !== soTay(d, 1))
}

/** Thân PUT /api/bao-cao-ngay/nhap-tay; form còn ô gõ sai → null. */
export function thanNhapTay(thon: string, f: Form) {
  if (saiForm(f)) return null
  return { thon, phan_khai_2026: docSo(f.pk26) ?? null, phan_khai_2027: docSo(f.pk27) ?? null,
    ban_giao: Object.fromEntries(Object.entries(f.giao).map(([ma, [a, b]]) => [ma, { giao_gcn: docSo(a) ?? null, giao_don: docSo(b) ?? null }])) }
}

/** Số H (j = 0) / I (j = 1) đang tính của dòng theo form: ô trống mà đang tự đếm → số tự đếm; ô gõ sai coi như 0. */
export function soGiao(d: Dong, f: Form, j: 0 | 1): number {
  const v = docSo(f.giao[d.ma]?.[j])
  if (v === null && d.giao_tu?.[j]) return (j ? d.giao_don : d.giao_gcn) ?? 0
  return v || 0
}

/** Còn lại phải làm của một dòng loại đất theo số đang gõ (C − H − I); ô gõ sai coi như 0, ô trống đang tự đếm lấy số tự đếm. Dòng
 *  Chưa khớp danh sách phân khai không thuộc phân khai → null (ô để trống). */
export function conLai(d: Dong, f: Form): number | null {
  return d.ma === MA_NGOAI ? null : d.tong - soGiao(d, f, 0) - soGiao(d, f, 1)
}
