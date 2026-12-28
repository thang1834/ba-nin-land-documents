// Nhãn máy chủ dựng của GET nhap-don/mac-dinh hiện theo ngôn ngữ đang chọn (#1046 đợt 117): nhãn 3 mẫu đơn
// (mau[].nhan — FORM_TYPES của ui/core/don_dang_ky.py), tên loại đất cạnh mã ở ô Mục đích sử dụng
// (loai_dat — land_types: ONT/ODT + nhóm NNP của land-classification-codes.json) và câu gợi ý quy đổi tờ ở dấu ?
// cạnh ô Tờ bản đồ số (goi_y_to — sheet_conversion_hint, nhiều dòng). Chỉ khớp mẫu đã biết: mã/nhãn/dòng lạ giữ
// nguyên văn máy chủ trả; mã loại đất, giá trị gửi máy chủ và chữ in trên đơn không đổi.
import { chu, type KhoaChu } from '../../ngon-ngu'

/** Khóa nhãn mẫu đơn theo mã mẫu; nhãn trùng khóa sẵn có (ndt.dat_o, ls.gt_mau_*) dùng lại khóa đó. */
const KHOA_MAU: Record<string, KhoaChu> = { dat_o: 'ndt.dat_o', nn1: 'ls.gt_mau_nn1', nnN: 'ls.gt_mau_nnn' }

/** Nhãn một mẫu đơn (mau[].nhan) theo ngôn ngữ; mã lạ giữ nguyên nhãn máy chủ. */
export const nhanMauDon = (ma: string, nhan: string) => (KHOA_MAU[ma] ? chu(KHOA_MAU[ma]) : nhan)

/** Khóa tên loại đất theo mã (đúng danh sách land_types trả: đất ở ONT/ODT rồi nhóm nông nghiệp NNP). */
const KHOA_LOAI_DAT: Record<string, KhoaChu> = {
  ONT: 'nd.loai_dat_ont', ODT: 'nd.loai_dat_odt', CHN: 'nd.loai_dat_chn', LUA: 'nd.loai_dat_lua',
  LUC: 'nd.loai_dat_luc', LUK: 'nd.loai_dat_luk', HNK: 'nd.loai_dat_hnk', CLN: 'nd.loai_dat_cln',
  LNP: 'nd.loai_dat_lnp', RDD: 'nd.loai_dat_rdd', RPH: 'nd.loai_dat_rph', RSX: 'nd.loai_dat_rsx',
  NTS: 'nd.loai_dat_nts', CNT: 'nd.loai_dat_cnt', LMU: 'nd.loai_dat_lmu', NKH: 'nd.loai_dat_nkh',
}

/** Tên loại đất (phần phụ cạnh mã, tooltip thẻ mã, tooltip cột Mục đích lưới nhiều thửa) theo ngôn ngữ; mã lạ giữ tên máy chủ. */
export const nhanLoaiDat = (ma: string, ten: string) => (KHOA_LOAI_DAT[ma] ? chu(KHOA_LOAI_DAT[ma]) : ten)

/** Một khoảng tờ trong câu gợi ý ("tờ 1–9 giữ số", "tờ 10 trở lên giữ số", "tờ 1–9 cộng 2 (thành 3–11)") → theo ngôn ngữ; lạ giữ nguyên. */
function nhanKhoangTo(s: string): string {
  let m = /^tờ (\d+)–(\d+) giữ số$/.exec(s)
  if (m) return chu('nd.goi_y_to_giu', { tu: m[1]!, den: m[2]! })
  m = /^tờ (\d+) trở lên giữ số$/.exec(s)
  if (m) return chu('nd.goi_y_to_giu_tu', { tu: m[1]! })
  m = /^tờ (\d+)–(\d+) cộng (\d+) \(thành (\d+)–(\d+)\)$/.exec(s)
  if (m) return chu('nd.goi_y_to_cong', { tu: m[1]!, den: m[2]!, cong: m[3]!, tu_moi: m[4]!, den_moi: m[5]! })
  return s
}

/** Một dòng câu gợi ý quy đổi tờ (goi_y_to) theo ngôn ngữ; tên xã cũ / thôn giữ nguyên, dòng lạ giữ nguyên văn. */
function nhanDongGoiYTo(dong: string): string {
  if (dong === 'Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.')
    return chu('nd.goi_y_to_dau')
  if (dong === 'Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.') return chu('nd.goi_y_to_chua_co_bang')
  if (dong === 'Quy đổi từ tờ cũ:') return chu('nd.goi_y_to_quy_doi')
  let m = /^• Thôn (.+) thuộc (.+) cũ\.$/.exec(dong)
  if (m) return chu('nd.goi_y_to_thon', { thon: m[1]!, xa: m[2]! })
  m = /^ {3}\(tờ (.+) đã đánh lại số thửa — kiểm số thửa trên bản đồ\)$/.exec(dong)
  if (m) return chu('nd.goi_y_to_danh_lai', { to: m[1]! })
  m = /^• (.+) cũ: (tờ .+)$/.exec(dong)
  if (m) return chu('nd.goi_y_to_xa_cu', { xa: m[1]!, khoang: nhanKhoangTo(m[2]!) })
  m = /^• (tờ .+)$/.exec(dong)
  if (m) return `• ${nhanKhoangTo(m[1]!)}`
  return dong
}

/** Câu gợi ý quy đổi tờ nhiều dòng (goi_y_to) theo ngôn ngữ đang chọn; rỗng giữ rỗng. */
export const nhanGoiYTo = (cau: string) => (cau ? cau.split('\n').map(nhanDongGoiYTo).join('\n') : cau)
