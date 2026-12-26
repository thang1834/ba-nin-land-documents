// Tab Báo cáo ngày (khung "BÁO CÁO CÔNG VIỆC" 12/11/2026): kiểu dữ liệu của GET /api/bao-cao-ngay/bao-cao và phần thuần của form số
// nhập tay (phân khai 2026 / 2027, đã bàn giao VPĐK theo loại đất) — ô để trống = chưa nhập (null), khác 0. Từ 17/11/2026 Tổng phân
// khai tự tính từ danh sách phân loại theo thôn (tong_phan_khai luôn là số); Phân khai 2026 / 2027 nhập tay không còn cộng vào tổng;
// dòng mã 'ngoai' của bảng thôn = thửa trên hồ sơ chưa khớp danh sách phân khai (không có Tổng phải làm / Còn lại), ở bảng Tổng hợp tách
// thành khối riêng `ngoai`.
import type { Cot } from '../chung/bang'
import { dinhDangSo } from '../../ngon-ngu'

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
