// Tab Báo cáo ngày (khung "BÁO CÁO CÔNG VIỆC" 12/11/2026): kiểu dữ liệu của GET /api/bao-cao-ngay/bao-cao và phần thuần của form số
// nhập tay (phân khai 2026 / 2027, đã bàn giao VPĐK theo loại đất) — ô để trống = chưa nhập (null), khác 0. Từ 17/11/2026 Tổng phân
// khai tự tính từ danh sách phân loại theo thôn (tong_phan_khai luôn là số); Phân khai 2026 / 2027 nhập tay không còn cộng vào tổng;
// dòng mã 'ngoai' của bảng thôn = thửa trên hồ sơ chưa khớp danh sách phân khai (không có Tổng phải làm / Còn lại), ở bảng Tổng hợp tách
// thành khối riêng `ngoai`.
import type { Cot } from '../chung/bang'
import { chu as chuNN, dinhDangSo, ngonNgu, type KhoaChu } from '../../ngon-ngu'
import { nhanCanhBaoBanGiao } from './nhan-tien-do'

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

// Giá trị dòng ba bảng phụ (#1046 đợt 73): nhãn + giải thích bảng Lưu ý (nhom_luu_y + LY_DO_CHUA_KHOP phía máy
// chủ) và "(chưa khai)"/"(cả địa bàn)" hai bảng kia. Chữ thôn theo cấp địa bàn (#1677: thôn / TDP / thôn / TDP)
// dịch qua {thon}/{thons}/{Thons}; tên thôn, danh sách tờ và số giữ nguyên cách ghi máy chủ;
// nhãn/câu lạ hiện nguyên văn, giá trị gốc không đổi, chỉ chữ hiện.
const KHOA_DONG_PHU: Record<string, KhoaChu> = {
  '(chưa khai)': 'bcn.chua_khai', '(cả địa bàn)': 'bcn.ca_dia_ban',
}
const KHOA_LUU_Y: Record<string, KhoaChu> = {
  'Thửa trên hồ sơ chưa khớp danh sách phân khai': 'bcn.luu_y_chua_khop',
  'Chưa có tờ / thửa bản đồ địa chính': 'bcn.luu_y_thieu',
  'Số thửa không có trên tờ đó của danh sách': 'bcn.luu_y_lech_thua',
  'Tờ không có trong danh sách': 'bcn.luu_y_lech_to',
  'Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi': 'bcn.luu_y_quy_doi_don',
  'Không có lưu ý': 'bcn.luu_y_khong_co',
  'Hồ sơ đã thu nhưng thửa chưa khớp được với danh sách phân loại Bước 1 — chưa chắc nằm ngoài phân khai, xem ba lý do bên dưới. Tính riêng ở dòng / khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm.': 'bcn.giai_thich_chua_khop',
  'Ô tờ / thửa bản đồ địa chính của dòng rà soát còn trống (hồ sơ GCN: cột V, W; đơn: cột T, U) nên chưa có gì để so với danh sách — điền ở trang Rà soát OCR rồi cập nhật lại.': 'bcn.giai_thich_thieu',
  'Tờ có trong danh sách phân loại nhưng số thửa thì không — thường do số thửa ghi trên GCN cũ không trùng số thửa của bản đồ hiện hành; cần đối chiếu từng hồ sơ.': 'bcn.giai_thich_lech_thua',
  'Cả tờ bản đồ đó không có trong danh sách phân loại — có thể nằm ngoài phân khai, hoặc số tờ chưa quy đổi về tờ hiện hành.': 'bcn.giai_thich_lech_to',
}

/** Mệnh đề khai tờ lồng trong giải thích tờ chưa gán thôn (cau_khai_dia_ban('to') phía máy chủ: chữ thôn/TDP theo
 *  cấp địa bàn, bản quản trị / bản đóng gói); lạ → null để giữ nguyên cả câu. */
function nhanCauKhaiTo(v: string): string | null {
  const m = v.match(/^(?:nhờ quản trị viên )?gán tờ bản đồ cho từng (thôn \/ TDP|TDP|thôn)( ở trang Quản trị| rồi gửi lại bản cài)$/)
  if (!m) return null
  const thon = chuThonGhiChu(m[1]!).thon
  const viec = chuNN('chung.khai_to', { thon })
  if (m[2] === ' ở trang Quản trị' && !v.startsWith('nhờ')) return chuNN('chung.khai_o_quan_tri', { viec })
  if (m[2] === ' rồi gửi lại bản cài' && v.startsWith('nhờ')) return chuNN('bcn.khai_nho_gui_lai', { viec })
  return null
}

function nhanO_LuuY(v: string): string {
  if (KHOA_LUU_Y[v]) return chuNN(KHOA_LUU_Y[v]!)
  const T = '(thôn \\/ TDP|TDP|thôn)'
  let m = v.match(new RegExp(`^Thửa ở tờ chưa gán ${T}$`))
  if (m) return chuNN('bcn.luu_y_chua_gan', chuThonGhiChu(m[1]!))
  m = v.match(new RegExp(`^Thửa ở tờ chung của nhiều ${T}$`))
  if (m) return chuNN('bcn.luu_y_chung', chuThonGhiChu(m[1]!))
  m = v.match(new RegExp(`^Trùng thửa của danh sách nhưng ở tờ của ${T} khác$`))
  if (m) return chuNN('bcn.luu_y_thon_khac', chuThonGhiChu(m[1]!))
  m = v.match(new RegExp(`^Thửa trên hồ sơ không xác định được ${T}$`))
  if (m) return chuNN('bcn.luu_y_khong_thon', chuThonGhiChu(m[1]!))
  m = v.match(/^(Thôn \/ TDP|TDP|Thôn) chưa có số liệu$/)
  if (m) return chuNN('bcn.luu_y_thon_chua_so', chuThonGhiChu(m[1]!))
  const mChuaGan = v.match(new RegExp(`^Tờ (.+?) chưa gán cho ${T} nào nên thửa ở các tờ này không tính vào Tổng phân khai của \\2 nào và không nằm trong dòng TỔNG CỘNG\\. Cách xử lý: (.+?) rồi cập nhật lại báo cáo\\.$`))
  if (mChuaGan) {
    const cau = nhanCauKhaiTo(mChuaGan[3]!)
    if (cau) return chuNN('bcn.giai_thich_chua_gan', { ds: mChuaGan[1]!, cau, ...chuThonGhiChu(mChuaGan[2]!) })
    return v
  }
  const mChung = v.match(new RegExp(`^Tính cho mọi ${T} có tờ đó \\(như Bước 1 chế độ Tách theo thôn\\): cộng Tổng phân khai các \\1 ra (.+?), dòng TỔNG CỘNG ghi số thửa không trùng (.+?)\\.$`))
  if (mChung) return chuNN('bcn.giai_thich_chung', { a: mChung[2]!, b: mChung[3]!, ...chuThonGhiChu(mChung[1]!) })
  const mThonKhac = v.match(new RegExp(`^Số tờ \\+ số thửa trên hồ sơ trùng một thửa của danh sách, nhưng tờ đó thuộc ${T} khác với \\1 đã thu hồ sơ \\(không phải tờ chung với \\1 ấy\\) — thường do giấy ghi số tờ theo xã cũ, trùng số với tờ hiện hành của \\1 khác; chưa coi là khớp, cần đối chiếu từng hồ sơ\\.$`))
  if (mThonKhac) return chuNN('bcn.giai_thich_thon_khac', chuThonGhiChu(mThonKhac[1]!))
  const mQuyDoi = v.match(new RegExp(`^Ô tờ của đơn \\(cột T\\) ghi số tờ theo bản đồ xã cũ; quy đổi theo bảng quy đổi tờ của địa bàn ra đúng một thửa của danh sách phân loại thuộc ${T} đã thu đơn nên đã tính là khớp\\. Nên sửa ô T, U ở trang Rà soát OCR về số tờ / thửa hiện hành\\.$`))
  if (mQuyDoi) return chuNN('bcn.giai_thich_quy_doi_don', chuThonGhiChu(mQuyDoi[1]!))
  const mKhongThon = v.match(new RegExp(`^Tờ chưa gán ${T} và phiên OCR không mang tên \\1: không tính vào báo cáo\\.$`))
  if (mKhongThon) return chuNN('bcn.giai_thich_khong_thon', chuThonGhiChu(mKhongThon[1]!))
  const mChuaSo = v.match(new RegExp(`^(.+) — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet của ${T} giữ nguyên\\.$`))
  if (mChuaSo) return chuNN('bcn.giai_thich_thon_chua_so', { ds: mChuaSo[1]!, ...chuThonGhiChu(mChuaSo[2]!) })
  const mTo = v.match(/^Tờ (.+)$/)
  if (mTo) return chuNN('bcn.luu_y_to', { to: mTo[1]! })
  return v
}

export const nhanDongBangPhu = (b: BangPhu): Record<string, string>[] => {
  const laLuuY = b.ten === 'Lưu ý' || b.ten === 'LƯU Ý'
  return b.dong.map(d => Object.fromEntries(Object.entries(d).map(([k, v]) =>
    [k, KHOA_DONG_PHU[v] ? chuNN(KHOA_DONG_PHU[v]!) : laLuuY ? nhanO_LuuY(v) : v])))
}

const KHOA_LY_DO: Record<string, KhoaChu> = {
  'chưa có tờ / thửa bản đồ địa chính': 'bcn.ly_do_thieu',
  'có số thửa không có trên tờ đó của danh sách': 'bcn.ly_do_lech_thua',
  'ở tờ không có trong danh sách': 'bcn.ly_do_lech_to',
  'trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)': 'bcn.ly_do_thon_khac',
  'trùng thửa của danh sách nhưng ở tờ của TDP khác (có thể là số tờ xã cũ)': 'bcn.ly_do_thon_khac',
  'trùng thửa của danh sách nhưng ở tờ của thôn / TDP khác (có thể là số tờ xã cũ)': 'bcn.ly_do_thon_khac',
}

/** Chữ thôn của câu ghi chú / bảng Lưu ý theo cấp địa bàn (#1677: thôn / TDP / thôn / TDP, đầu nhãn Thôn / TDP /
 *  Thôn / TDP) → dạng số ít + số nhiều, thường + đầu câu, theo ngôn ngữ đang chọn. */
function chuThonGhiChu(tu: string): { thon: string; thons: string; Thon: string; Thons: string } {
  const goc = tu === 'Thôn' ? 'thôn' : tu === 'Thôn / TDP' ? 'thôn / TDP' : tu
  const thon = goc === 'TDP' ? (ngonNgu.value === 'vi' ? 'TDP' : chuNN('cap.tdp').toLowerCase())
    : goc === 'thôn / TDP' ? (ngonNgu.value === 'vi' ? goc : chuNN('cap.thon_tdp').toLowerCase())
    : chuNN('cap.thon').toLowerCase()
  const thons = chuNN(goc === 'TDP' ? 'bcn.chu_tdp' : goc === 'thôn / TDP' ? 'bcn.chu_thon_tdp' : 'bcn.chu_thon')
  const Thon = goc === 'TDP' ? (ngonNgu.value === 'vi' ? 'TDP' : chuNN('cap.tdp'))
    : goc === 'thôn / TDP' ? chuNN('cap.thon_tdp') : chuNN('cap.thon')
  const Thons = chuNN(goc === 'TDP' ? 'bcn.chu_tdp_dau' : goc === 'thôn / TDP' ? 'bcn.chu_thon_tdp_dau' : 'bcn.chu_thon_dau')
  return { thon, thons, Thon, Thons }
}

/** Câu ghi chú phân khai máy chủ ghép: câu đầu cố định kèm số, hai vế tùy chọn ngăn '; ', câu chưa khớp tùy chọn
 *  kèm chi tiết lý do. Khớp hết mẫu mới dịch, lệch một chỗ giữ nguyên cả câu. */
export function nhanGhiChuPhanKhai(v: string): string {
  const m = v.match(/^Tổng phân khai 2026-2027 là số thửa của danh sách phân loại \(Bước 1\) chia theo (thôn \/ TDP|TDP|thôn) dựa trên tờ bản đồ của \1 \(Phân khai 2026 \/ 2027 nhập tay nếu chia theo năm, không cộng vào tổng\)\. Danh sách có (.+?) thửa(?:; (.+?) thửa ở tờ chung của nhiều \1 tính cho mọi \1 có tờ đó nên cộng các \1 ra (.+?) — dòng TỔNG CỘNG ghi số thửa không trùng: (.+?))?(?:; (.+?) thửa ở tờ chưa gán \1 chưa tính cho \1 nào)?\.(?: (.+?) thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai(?:: (.+?))?\. Các thửa này tính riêng ở khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm \(chi tiết ở sheet LƯU Ý\)\.)?$/)
  if (!m) return v
  const { thon, thons } = chuThonGhiChu(m[1]!)
  let ra = chuNN('bcn.ghi_chu_dau', { n: m[2]!, thon })
  if (m[3]) ra += `; ${chuNN('bcn.ghi_chu_chung', { a: m[3], b: m[4]!, c: m[5]!, thon, thons })}`
  if (m[6]) ra += `; ${chuNN('bcn.ghi_chu_chua_gan', { n: m[6], thon })}`
  ra += '.'
  if (m[7]) {
    let them = ''
    if (m[8]) {
      const phan: string[] = []
      for (const muc of m[8].split(', ')) {
        const mm = muc.match(/^(.+?) thửa (.+)$/)
        if (!mm || !KHOA_LY_DO[mm[2]!]) return v
        const tu = mm[2]!.match(/tờ của (thôn \/ TDP|TDP|thôn) khác/)?.[1] ?? 'thôn'
        phan.push(chuNN('bcn.ghi_chu_ly_do_so', { n: mm[1]!, ly_do: chuNN(KHOA_LY_DO[mm[2]!]!, { thon: chuThonGhiChu(tu).thon }) }))
      }
      them = `: ${phan.join(', ')}`
    }
    ra += ` ${chuNN('bcn.ghi_chu_ngoai', { n: m[7], them })}`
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

// Câu kết quả/lỗi/cảnh báo Báo cáo ngày máy chủ trả (routers/tien_do_bao_cao_ngay tao-file / cap-nhat / nhap-tay / trang-thai,
// tom_tat.canh_bao của scripts/bao_cao_ngay — #1046 đợt 86, 90, 92):
// tên thôn/danh sách giữ nguyên, số định dạng theo ngôn ngữ; câu lạ/mới hiện nguyên văn.
const chuThonBaoCao = (v: string): string =>
  v === 'TDP' ? chuNN('bcn.chu_tdp') : v === 'thôn / TDP' ? chuNN('bcn.chu_thon_tdp') : chuNN('bcn.chu_thon')

export function nhanCauBaoCaoNgay(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: (\d+) (thôn \/ TDP|thôn|TDP) \((.+)\)\. Bấm \*\*▶ Cập nhật hôm nay\*\* để ghi số liệu\.$/)
  if (m) return chuNN('bcn.cau_tao_file', { so: dinhDangSo(Number(m[1])), thon: chuThonBaoCao(m[2]!), ds: m[3]! })
  m = v.match(/^Đã cập nhật báo cáo: (\d+) (thôn \/ TDP|thôn|TDP) có số liệu\.$/)
  if (m) return chuNN('bcn.cau_cap_nhat', { so: dinhDangSo(Number(m[1])), thon: chuThonBaoCao(m[2]!) })
  m = v.match(/^Đã lưu số nhập tay của (.+)\.$/)
  if (m) return chuNN('bcn.cau_luu_nhap_tay', { thon: m[1]! })
  if (v === 'Đã lưu kỳ theo dõi.') return chuNN('bcn.da_luu_ky')
  m = v.match(/^Không đọc được file báo cáo trên máy chủ \((.+)\) — báo quản trị viên\.$/)
  if (m) return chuNN('bcn.loi_file_hong', { loi: nhanLoiDocFile(m[1]!) })
  if (v === 'Không đọc được thông tin lần cập nhật gần nhất — bấm **▶ Cập nhật hôm nay** để ghi lại.')
    return chuNN('bcn.loi_tom_tat')
  m = v.match(/^sheet "(.+)" trùng thôn \/ TDP với sheet "(.+)" — bỏ qua$/)
  if (m) return chuNN('bcn.cb_sheet_trung', { ten: m[1]!, truoc: m[2]! })
  m = v.match(/^thôn "(.+)" chưa có sheet trong file báo cáo — đổi tên file để chương trình tạo lại theo mẫu \(số nhập tay phải nhập lại\)$/)
  if (m) return chuNN('bcn.cb_thon_chua_sheet', { thon: m[1]! })
  m = v.match(/^(\d+) thửa ở tờ chưa gán thôn \((.+)\) không tính cho thôn nào — (.+)$/)
  if (m) {
    const cau = nhanCauKhaiTo(m[3]!)
    if (cau) return chuNN('bcn.cb_to_chua_gan', { so: dinhDangSo(Number(m[1])), ds: m[2]!, cau })
    return v
  }
  m = v.match(/^(\d+) thửa trên hồ sơ đã thu không xác định được thôn \(tờ chưa gán thôn, phiên OCR không mang tên thôn\) — không tính vào báo cáo$/)
  if (m) return chuNN('bcn.cb_khong_thon', { so: dinhDangSo(Number(m[1])) })
  m = v.match(/^(.+) — cột Đã bàn giao VPĐK lượt này không tự đếm$/)
  if (m) return chuNN('bcn.cb_khong_tu_dem', { loi: nhanCanhBaoBanGiao(m[1]!) })
  return v
}

/** Vế lỗi đọc file lồng trong câu file hỏng / không lưu được (_cau_loi_doc phía máy chủ — #1046 đợt 140):
 *  hai câu cố định dịch theo khóa, câu của script (ValueError đã cắt phần xử lý trên máy) giữ nguyên văn. */
function nhanLoiDocFile(v: string): string {
  if (v === 'file không phải Excel (.xlsx) hoặc bị hỏng') return chuNN('bcn.loi_doc_file_excel')
  if (v === 'không đọc được file') return chuNN('bcn.loi_khong_doc_file')
  return v
}

const KHOA_LOI_BCN: Record<string, KhoaChu> = {
  'Không có địa bàn này.': 'std.loi_khong_co_dia_ban',
  'Chưa có file báo cáo.': 'bcn.loi_chua_co_file',
  'Chưa có file báo cáo của địa bàn — người có quyền sửa địa bàn mở tab này thì file được tạo theo mẫu.': 'bcn.loi_chua_tao_file',
  'File báo cáo đã có.': 'bcn.loi_da_co_file',
  'Máy chủ chưa đặt thư mục kho tệp nên chưa lưu được file báo cáo — báo quản trị viên.': 'bcn.loi_chua_kho_luu',
  'Máy chủ hết quyền vào Google Drive (token tài khoản kho hết hiệu lực) — báo quản trị viên.': 'bcn.loi_drive_het_quyen',
  'Google Drive chưa trả lời — thử lại sau ít phút.': 'bcn.loi_drive_chua_tra_loi',
  'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.': 'std.loi_chua_drive_sheet',
  'File báo cáo không còn trong kho tệp của máy chủ — báo quản trị viên.': 'bcn.loi_tep_khong_con',
  'Địa chỉ Gmail không hợp lệ.': 'std.loi_gmail',
  'Không cập nhật được báo cáo.': 'bcn.loi_khong_cap_nhat',
}

/** Câu lỗi máy chủ Báo cáo ngày hiện theo ngôn ngữ (#1046 đợt 140): routers/tien_do_bao_cao_ngay.py; nơi gọi
 *  khớp câu gốc LoiApi.loiGoc (English trước đây chỉ còn câu chung theo mã), câu lạ hiện nguyên văn. Câu kết
 *  quả/cảnh báo đã có nhanCauBaoCaoNgay ở trên nên helper này cũng thử qua đó trước khi giữ nguyên. */
export function nhanLoiBaoCaoNgay(v: string | null | undefined): string {
  if (!v) return ''
  if (KHOA_LOI_BCN[v]) return chuNN(KHOA_LOI_BCN[v])
  let m = v.match(/^Chưa có (thôn \/ TDP|thôn|TDP) nào — (.+) rồi mở lại trang\.$/)
  if (m) {
    const thon = m[1] === 'TDP' ? (ngonNgu.value === 'vi' ? 'TDP' : chuNN('cap.tdp').toLowerCase())
      : m[1] === 'thôn / TDP' ? chuNN('qtth.chu_thon_tdp') : chuNN('cap.thon').toLowerCase()
    const khai = m[2]!
    const mauKhai = khai.match(/^(nhờ quản trị viên )?khai danh sách (thôn \/ TDP|thôn|TDP)( ở trang Quản trị| rồi gửi lại bản cài)?$/)
    if (mauKhai && mauKhai[2] === m[1]) {
      const cau = mauKhai[1] && mauKhai[3] === ' ở trang Quản trị'
        ? chuNN('bcn.khai_thon_quan_tri', { thon })
        : mauKhai[1] && mauKhai[3] === ' rồi gửi lại bản cài'
          ? chuNN('bcn.khai_nho_gui_lai', { viec: chuNN('chung.khai_thon', { thon }) })
          : !mauKhai[1] && mauKhai[3] === ' ở trang Quản trị'
            ? chuNN('chung.khai_o_quan_tri', { viec: chuNN('chung.khai_thon', { thon }) })
            : null
      if (cau) return chuNN('bcn.chua_thon', { thon, cau })
    }
    return v
  }
  m = v.match(/^Không lưu được: (.+)$/)
  if (m) return chuNN('bcn.loi_khong_luu_duoc', { loi: nhanLoiDocFile(m[1]!) })
  m = v.match(/^Loại đất không có trong mẫu: (.+)$/)
  if (m) return chuNN('bcn.loi_loai_dat_la', { ds: m[1]! })
  m = v.match(/^(\S+) không có trong danh sách chia sẻ\.$/)
  if (m) return chuNN('std.loi_email_khong_co', { email: m[1]! })
  return nhanCauBaoCaoNgay(v)
}
