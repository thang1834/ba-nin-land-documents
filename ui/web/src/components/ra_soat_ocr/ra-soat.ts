// Logic phía trình duyệt của trang Rà soát OCR (thuần TS, có test Vitest): lọc, điều hướng theo ID, nhãn ô chọn, thống kê, chuẩn ngày
import { chu, type KhoaChu } from '../../ngon-ngu'
import { SO_MUC_TOM_TAT } from '../../gioi-han'
// khi dán vào ô J, kho nháp theo dòng, phím đặt trạng thái. Quy tắc giá trị ghi bảng do MÁY CHỦ làm (05 rủi ro 2) — ở đây chỉ hiển thị / điều hướng.

export const CHUA = 'Chưa kiểm'
export const DA = 'Đã kiểm'
export const LOAI = 'Loại bỏ'
export const TRANG_THAI = [CHUA, DA, LOAI] as const
export const MAU: Record<string, string> = { do: '🔴', xanh: '🟢', vang: '🟡', '': '⚪' }
const THU_TU_MUC = ['do', 'xanh', 'vang', '']

export interface DongRs {
  _id: string; _ma_ho_so: string; _trang_thai: string; _ghi_chu_kiem: string; _phan_loai: string; _issues: string[]; _yellow: string[]
  muc: string; la_dong_don: boolean; ly_do_khong_xoa: string; _goi_y_D?: string
  [cot: string]: unknown
}

export interface Loc { tt: string[]; ma: string; thieu: boolean }

/** Bản nháp form một dòng: ô theo chữ cột (chữ thô), trạng thái, ghi chú người kiểm. */
export interface NhapForm { o: Record<string, string>; tt: string; gc: string }

// Nhãn trạng thái dòng máy chủ/bảng trả tiếng Việt hiện theo ngôn ngữ (#1046 đợt 65, dùng lại khóa rsfd.tt_* của
// FormDong); giá trị gốc giữ nguyên để lọc/gửi máy chủ, trạng thái lạ hiện nguyên văn.
const KHOA_TT_RS: Record<string, KhoaChu> = { [CHUA]: 'rsfd.tt_chua', [DA]: 'rsfd.tt_da', [LOAI]: 'rsfd.tt_loai' }
export const nhanTrangThaiRs = (v: string): string => (KHOA_TT_RS[v] ? chu(KHOA_TT_RS[v]) : v)

// Nhãn gợi ý cố định của ô chọn form/lưới Rà soát OCR (#1046 đợt 141 — LUA_CHON_CO_DINH của ui/core/ra_soat.py:
// I/R/M/N + nguồn gốc AB/AG/AL, K Nam/Nữ ở lưới, trạng thái ở cột _tt): chỉ nhãn hiện đổi theo ngôn ngữ,
// giá trị chọn/gửi máy chủ/ghi bảng giữ nguyên tiếng Việt; giá trị lạ (địa chỉ, mã loại đất…) hiện nguyên văn.
const KHOA_GOI_Y_RS: Record<string, KhoaChu> = {
  'Chết': 'rsfd.goi_y_chet',
  'Cho/ Tặng': 'rsfd.goi_y_cho_tang', 'Chuyển Nhượng': 'rsfd.goi_y_chuyen_nhuong', 'Thừa Kế': 'rsfd.goi_y_thua_ke',
  'Hộ gia đình': 'rsfd.goi_y_ho_gia_dinh', 'Vợ chồng': 'rsfd.goi_y_vo_chong', 'Đồng sử dụng': 'rsfd.goi_y_dong_su_dung',
  'Cộng đồng dân cư': 'rsfd.goi_y_cong_dong', 'Tổ chức': 'rsfd.goi_y_to_chuc', 'Cá nhân': 'rsfd.goi_y_ca_nhan',
  'Chủ hộ': 'rsfd.goi_y_chu_ho', 'Chồng': 'rsfd.goi_y_chong', 'Vợ': 'rsfd.goi_y_vo',
  'Người đại diện': 'rsfd.goi_y_dai_dien', 'Thành viên': 'rsfd.goi_y_thanh_vien',
  'Nam': 'rsfd.nam', 'Nữ': 'rsfd.nu', ...KHOA_TT_RS,
  'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất': 'nd.ng_cn_co_thu',
  'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất': 'nd.ng_cn_khong_thu',
  'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất': 'nd.ng_nn_cn_co_thu',
  'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất': 'nd.ng_nn_cn_khong_thu',
}
/** Một giá trị gợi ý → mục ô chọn {value giữ nguyên, label theo ngôn ngữ}. */
export const mucGoiYRs = (v: string): { value: string; label: string } =>
  ({ value: v, label: KHOA_GOI_Y_RS[v] ? chu(KHOA_GOI_Y_RS[v]) : v })


// Tên cột máy chủ trả (scripts/ocr/review.py DATA_COLUMNS) hiện theo ngôn ngữ (#1046 đợt 74): nhãn form một dòng +
// tiêu đề lưới Bảng; chữ cột giữ nguyên, tên lạ (máy chủ thêm cột) hiện nguyên văn. Vài dạng ngắn cũ dùng lại khóa.
const KHOA_TEN_COT: Record<string, KhoaChu> = {
  'Số phát hành GCN': 'rsfd.cot_c', 'Ngày cấp GCN': 'rsfd.cot_d', 'Số vào sổ GCN': 'rsfd.cot_e', 'Họ và tên': 'rsfd.cot_h', 'Số định danh / CCCD': 'rsfd.cot_i', 'Ngày sinh': 'rsfd.cot_j', 'Giới tính': 'rsfd.cot_k', 'Địa chỉ thường trú': 'rsfd.cot_l', 'Pháp nhân trên GCN': 'rsfd.cot_m', 'Vai trò pháp nhân': 'rsfd.cot_n', 'Tên người SD hiện tại': 'rsfd.cot_o', 'CCCD người SD hiện tại': 'rsfd.cot_p', 'Địa chỉ người SD hiện tại (2 cấp)': 'rsfd.cot_q', 'Lý do thay đổi': 'rsfd.cot_r', 'Số tờ ghi trên GCN': 'rsfd.cot_t', 'Số thửa ghi trên GCN': 'rsfd.cot_u', 'Số tờ BĐĐC': 'rsfd.cot_v', 'Số thửa BĐĐC': 'rsfd.cot_w', 'Địa chỉ thửa đất': 'rsfd.cot_x', 'Loại đất 1': 'rsfd.cot_z', 'Diện tích 1': 'rsfd.cot_aa', 'Nguồn gốc 1': 'rsfd.cot_ab', 'Loại đất 2': 'rsfd.cot_ae', 'Diện tích 2': 'rsfd.cot_af', 'Nguồn gốc 2': 'rsfd.cot_ag', 'Loại đất 3': 'rsfd.cot_aj', 'Diện tích 3': 'rsfd.cot_ak', 'Nguồn gốc 3': 'rsfd.cot_al', 'Phân loại thửa đất': 'rsfd.cot_ay', 'Số CMND trên GCN': 'rsfd.cot_az',
  'Họ tên': 'rsfd.cot_h', 'Địa chỉ thửa': 'rsfd.cot_x', 'Mã': 'rsfd.cot_c', 'Tờ': 'rsfd.cot_t', 'Thửa': 'rsfd.cot_u',
}
export const nhanTenCotRs = (v: string): string => (KHOA_TEN_COT[v] ? chu(KHOA_TEN_COT[v]) : v)

// Lý do không xóa dòng + cảnh báo phiên Ép chạy lại máy chủ trả tiếng Việt hiện theo ngôn ngữ (#1046 đợt 75,
// ui/core/ra_soat.ly_do_khong_xoa + may_tho.cau_ep_chay_lai); mã dòng/hồ sơ giữ nguyên, câu lạ hiện nguyên văn.
export function nhanLyDoKhongXoaRs(v: string): string {
  if (v === 'Dòng không có ID dòng — xóa bằng Excel.') return chu('rs.khong_xoa_khong_id')
  let m = /^(.+) là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ\.$/.exec(v)
  if (m) return chu('rs.khong_xoa_dong_cho', { id: m[1]! })
  m = /^(.+) là dòng máy đọc cuối cùng của hồ sơ (.+): xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay vì xóa\.$/.exec(v)
  if (m) return chu('rs.khong_xoa_may_cuoi', { id: m[1]!, ma: m[2]! })
  return v
}
export function nhanCanhBaoPhienRs(v: string): string {
  const duoi = ' — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó.'
  if (v === `Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)${duoi}`) return chu('rs.ep_chay_lai_dang')
  if (v === `Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại)${duoi}`) return chu('rs.ep_chay_lai_cho')
  return v
}

/** Trạng thái hiển thị: ngoài danh mục (gõ tay trong Excel) coi là Chưa kiểm (05 mục 9 "Khác"). */
export function ttHien(s: string): string {
  return (TRANG_THAI as readonly string[]).includes(s) ? s : CHUA
}

/** Bộ lọc (05 mục 3.3): trạng thái để trống = mọi trạng thái; thiếu C/D/I/J = phân loại không bắt đầu bằng "Đủ". Trạng thái ngoài
 *  danh mục lọc như Chưa kiểm (khớp thanh trạng thái — quyết định cho D.90). */
export function loc(rows: DongRs[], l: Loc): DongRs[] {
  return rows.filter(r => (!l.tt.length || l.tt.includes(ttHien(r._trang_thai))) && (l.ma === '(tất cả)' || r._ma_ho_so === l.ma)
    && (!l.thieu || !r._phan_loai.startsWith('Đủ')))
}

/** Vị trí dòng theo ID; ID không còn trong danh sách (vừa lưu, rời bộ lọc) → giữ vị trí cũ, kẹp — dòng kế trượt vào đúng chỗ (D.73). */
export function chiSoDong(view: DongRs[], id: string | null, viTriCu = 0): number {
  if (!view.length) return 0
  const i = view.findIndex(r => r._id === id)
  return i >= 0 ? i : Math.min(Math.max(viTriCu, 0), view.length - 1)
}

/** ID dòng kế sau vị trí idx (tính TRƯỚC khi lưu); dòng cuối → null (D.75: kẹp về dòng cuối). */
export function dongKeId(view: DongRs[], idx: number): string | null {
  return idx + 1 < view.length ? view[idx + 1]!._id : null
}

/** "tờ T / thửa U" của dòng cho nhãn ô chọn Dòng: T, U (theo GCN); cả hai trống thì V / W (BĐĐC); trống cả → ''. */
export function toThua(r: DongRs): string {
  const o = (c: string) => String(r[c] ?? '').trim()
  const [to, thua] = o('T') || o('U') ? [o('T'), o('U')] : [o('V'), o('W')]
  return [to && chu('rs.to_so', { to }), thua && chu('rs.thua_so', { thua })].filter(Boolean).join(' / ')
}

// 12/11/2026: nhãn Dòng thêm "tờ T / thửa U" (hồ sơ một người nhiều thửa: các mục hết trùng tên) và hậu tố khi dòng còn nháp chưa lưu
export function nhanDong(r: DongRs, chuaLuu = false): string {
  const tt = toThua(r)
  return `${MAU[r.muc] ?? '⚪'} ${r._id} — ${(r.H as string) || chu('rs.chua_co_ten')} — ${tt ? `${tt} — ` : ''}${nhanTrangThaiRs(r._trang_thai)}${chuaLuu ? chu('rs.chua_luu_hau') : ''}`
}

// 12/11/2026: `daLam` = mã có trong danh sách đã làm (Biểu 1 — Bước 5 không xuất) → hậu tố "· đã làm"; chỉ hiển thị, người kiểm quyết
export function nhanHoSo(ma: string, rows: DongRs[], dangXem: boolean, daLam = false): string {
  const muc = rows.map(r => r.muc).sort((a, b) => THU_TU_MUC.indexOf(a) - THU_TU_MUC.indexOf(b))[0] ?? ''
  const xong = rows.filter(r => ttHien(r._trang_thai) !== CHUA).length
  return `${dangXem ? '👉 ' : ''}${MAU[muc]} ${chu('rs.nhan_ho_so', { ma, n: rows.length, xong })}${daLam ? chu('rs.da_lam_hau') : ''}`
}

/** {mã hồ sơ: [vị trí trong view]} theo thứ tự xuất hiện. */
export function theoHoSo(view: DongRs[]): Map<string, number[]> {
  const m = new Map<string, number[]>()
  view.forEach((r, i) => { const ds = m.get(r._ma_ho_so); if (ds) ds.push(i); else m.set(r._ma_ho_so, [i]) })
  return m
}

/** Thống kê trên MỌI dòng (không theo lọc): trạng thái lạ tính chưa kiểm (D.87). */
export function thongKe(rows: DongRs[]) {
  const n = rows.length
  const da = rows.filter(r => r._trang_thai === DA).length
  const loai = rows.filter(r => r._trang_thai === LOAI).length
  const chua = n - da - loai
  return { n, da, loai, chua, xong: da + loai }
}

/** Ngày dán vào ô J ở cách viết khác → dd/mm/yyyy (khớp ra_soat.doc_ngay / DAN_NGAY_JS — #133); không phải ngày có thật → null. */
export function chuanNgay(s: string): string | null {
  s = (s || '').normalize('NFC').trim()
  let m: RegExpExecArray | null
  let d: number, mo: number, y: number
  if ((m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$/.exec(s))) { y = +m[1]!; mo = +m[2]!; d = +m[3]! }
  else if ((m = /^(\d{1,2})\s*[-/.\s]\s*(\d{1,2})\s*[-/.\s]\s*(\d{4})$/.exec(s) ?? /^(\d{2})(\d{2})(\d{4})$/.exec(s)
    ?? /^ng[àa]y\s*(\d{1,2})\s*th[áa]ng\s*(\d{1,2})\s*n[ăa]m\s*(\d{4})$/i.exec(s))) { d = +m[1]!; mo = +m[2]!; y = +m[3]! }
  else return null
  const t = new Date(y, mo - 1, d)
  const hai = (n: number) => (n > 9 ? '' : '0') + n
  return y >= 1800 && y <= 2100 && t.getFullYear() === y && t.getMonth() === mo - 1 && t.getDate() === d ? `${hai(d)}/${hai(mo)}/${y}` : null
}

/** Ô K: vị trí trong Nam / Nữ của giá trị đang có ('nam', ' NỮ ', 'Nu'…); trống / lạ → '' (chưa chọn — Lưu giữ nguyên). */
export function gioiTinh(v: unknown): string {
  const s = String(v ?? '').normalize('NFC').trim().toLowerCase()
  return s === 'nam' ? 'Nam' : s === 'nữ' || s === 'nu' ? 'Nữ' : ''
}

/** Mặc định ô X (21/11/2026, người dùng: "mặc định làm ở phiên nào thì sẽ chọn thôn đấy cho tôi, nếu có thay đổi tôi tự chọn lại"):
 *  ds = địa chỉ các thôn mới của xã (danh sách ô chọn), phien = địa chỉ thôn của phiên ('' khi phiên không thuộc thôn nào). */
export interface MacDinhX { ds: string[]; phien: string }

/** Form nạp từ dòng trong bảng: mỗi cột của bố cục một ô chữ thô (K giới tính chuẩn hóa Nam / Nữ / trống), trạng thái hiển thị, ghi chú.
 *  x: dòng Chưa kiểm mà X chưa đúng một thôn trong danh sách (trống, chữ máy đọc) → X = thôn của phiên; Lưu ghi giá trị đó.
 *  Dòng đơn chưa kiểm: AB / AG / AL trống → theo sổ hồng × loại đất cùng cặp. */
export function nhapTuDong(d: DongRs, cot: string[], x?: MacDinhX): NhapForm {
  const o: Record<string, string> = {}
  for (const c of cot) o[c] = c === 'K' ? gioiTinh(d[c]) : String(d[c] ?? '')
  if (x?.phien && 'X' in o && ttHien(d._trang_thai) === CHUA && !x.ds.includes(o.X!)) o.X = x.phien
  // dòng đơn chưa kiểm: ô nguồn gốc trống mà đã có loại đất → hiện sẵn theo sổ hồng (21/11/2026); Lưu ghi giá trị đó
  if (d.la_dong_don && ttHien(d._trang_thai) === CHUA)
    for (const [z, ng] of Object.entries(CAP_NGUON_GOC)) if (ng in o && !o[ng]!.trim()) o[ng] = nguonGoc(o[z], '', true)
  // dòng đơn chưa kiểm: V / W trống → tờ / thửa trên đơn (T / U) — đã là bản đồ địa chính (21/11/2026, như validate.ap_dung_dia_chi_bddc)
  if (d.la_dong_don && ttHien(d._trang_thai) === CHUA && 'V' in o && 'W' in o && !o.V!.trim() && !o.W!.trim()) {
    o.V = soToThua(o.T)
    o.W = soToThua(o.U)
  }
  return { o, tt: ttHien(d._trang_thai), gc: d._ghi_chu_kiem }
}

// ---- C của dòng đơn ĐKĐĐ chưa có GCN (19/11/2026, người dùng: "CHUACOGIAY_MASA_SOTOBDDC_SOTHUABDĐC, lấy SOTOBDDC_SOTHUABDĐC ở cột V và W
// tự động cập nhập cột C khi thay đổi"): như máy chủ khi Lưu (don_dkdd.c_dong) — V, W hợp lệ cả hai → theo V/W, thiếu → theo T/U.
export const COT_TINH_C = ['T', 'U', 'V', 'W'] as const
/** validate.so_to_thua: chỉ nhận số tờ / thửa ("70", "02", "152a"); "0", "—", chữ → ''. */
function soToThua(v: string | undefined): string {
  const s = String(v ?? '').trim()
  const m = /^(\d{1,5})([a-zA-Z]?)$/.exec(s)
  return m && Number(m[1]) ? s : ''
}
/** Dòng đơn: sửa T (U) mà V (W) đang trống hay đang chép đúng T (U) cũ → V (W) theo giá trị mới (21/11/2026 — V/W của đơn là tờ / thửa
 *  trên đơn; không theo thì C, tính từ V/W trước, sẽ lệch). */
export const VW_THEO_TU: Record<string, string> = { T: 'V', U: 'W' }
export function vwTheoTu(o: Record<string, string>, cot: string, cu: string): void {
  const vw = VW_THEO_TU[cot]
  if (!vw || !(vw in o)) return
  const hien = String(o[vw] ?? '').trim()
  if (!hien || hien === soToThua(cu)) o[vw] = soToThua(o[cot])
}
export function cDongDon(maXa: string, o: Record<string, string>): string {
  const xa = maXa.trim()
  const v = soToThua(o.V), w = soToThua(o.W)
  const [to, thua] = v && w ? [v, w] : [soToThua(o.T), soToThua(o.U)]
  return xa && to && thua ? `CHUACOGIAY_${xa}_${to}_${thua}` : ''
}

// ---- Nguồn gốc theo loại đất (21/11/2026, người dùng: chọn loại đất thì tự chọn Nguồn gốc). Đúng quy tắc máy ocr/validate.nguon_goc:
// GCN theo ngày cấp D — trước 10/12/2009 sổ đỏ "Công nhận QSDĐ…", từ đó sổ hồng "Nhà nước công nhận…" — × đất ở ONT / ODT (có thu tiền) /
// loại khác (không thu tiền); GCN không có D thì không tự chọn. Dòng đơn ĐKĐĐ (không có GCN): luôn sổ hồng ("đối với đơn dkdd thì mặc
// định chọn nguồn gốc theo quy tắc" sổ hồng).
export const CAP_NGUON_GOC: Record<string, string> = { Z: 'AB', AE: 'AG', AJ: 'AL' }
const NGAY_SO_HONG = '2009-12-10'
const NGUON_GOC = {
  do: ['Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất'],
  hong: ['Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
    'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất'],
}
export function nguonGoc(loai: string | undefined, d: string | undefined, laDon: boolean): string {
  const ma = String(loai ?? '').trim().toUpperCase()
  const ngay = String(d ?? '').trim()
  const coNgay = /^\d{4}-\d{2}-\d{2}$/.test(ngay)
  if (!ma || (!laDon && !coNgay)) return ''
  return NGUON_GOC[laDon || ngay >= NGAY_SO_HONG ? 'hong' : 'do'][ma === 'ONT' || ma === 'ODT' ? 0 : 1]!
}
/** Ô loại đất `cot` vừa đổi trên form `o` → điền ô nguồn gốc cùng cặp; không tính được (loại trống, GCN thiếu D) thì để nguyên. */
export function capNguonGoc(o: Record<string, string>, cot: string, laDon: boolean): void {
  const ng = CAP_NGUON_GOC[cot]
  const v = ng && nguonGoc(o[cot], o.D, laDon)
  if (ng && v && ng in o) o[ng] = v
}

/** Số ô trên form khác dòng trong bảng (chưa Lưu) — kể cả trạng thái và ghi chú; 0 = rời trang không mất gì (rà soát 11/11/2026). */
export function soOChuaLuu(nhap: NhapForm, goc: NhapForm): number {
  let n = 0
  for (const [c, v] of Object.entries(nhap.o)) if (v !== (goc.o[c] ?? '')) n++
  if (nhap.tt !== goc.tt) n++
  if (nhap.gc !== goc.gc) n++
  return n
}

// ---- Kho nháp theo dòng (12/11/2026): đang sửa dở một dòng mà chọn dòng / hồ sơ khác thì phần đã gõ cất vào kho theo khóa dòng
// (phiên|bảng|ID), quay lại là còn nguyên. Kho chỉ giữ Ô ĐÃ GÕ KHÁC BẢNG (không giữ cả form): ô không đụng tới luôn theo bảng mới
// nhất, không ghi đè giá trị người khác vừa sửa. Dòng đang mở giữ nháp ở form (`nhap`), không ở kho.
export interface NhapSua { o: Record<string, string>; tt?: string; gc?: string }
export type KhoNhap = Map<string, NhapSua>

const apSua = (goc: NhapForm, s: NhapSua): NhapForm => ({ o: { ...goc.o, ...s.o }, tt: s.tt ?? goc.tt, gc: s.gc ?? goc.gc })

/** Ô của nháp khác dòng trong bảng (kể cả trạng thái, ghi chú); không khác ô nào → null. */
export function phanSua(nhap: NhapForm, goc: NhapForm): NhapSua | null {
  const s: NhapSua = { o: {} }
  for (const [c, v] of Object.entries(nhap.o)) if (v !== (goc.o[c] ?? '')) s.o[c] = v
  if (nhap.tt !== goc.tt) s.tt = nhap.tt
  if (nhap.gc !== goc.gc) s.gc = nhap.gc
  return Object.keys(s.o).length || s.tt !== undefined || s.gc !== undefined ? s : null
}

/** Rời dòng: cất phần đã gõ khác bảng; không khác gì, hoặc dòng không còn trong bảng (`goc` null) → bỏ mục của dòng. */
export function catNhap(kho: KhoNhap, khoa: string, nhap: NhapForm, goc: NhapForm | null): void {
  const s = goc && phanSua(nhap, goc)
  if (s) kho.set(khoa, s)
  else kho.delete(khoa)
}

/** Mở dòng: form = dòng trong bảng + phần đã gõ cất trong kho; mục được lấy RA khỏi kho (từ đây nháp nằm ở form). */
export function layNhap(kho: KhoNhap, khoa: string, goc: NhapForm): NhapForm {
  const s = kho.get(khoa)
  kho.delete(khoa)
  return s ? apSua(goc, s) : goc
}

/** Dòng (ngoài dòng đang mở) còn nháp chưa lưu → {ID: số ô}, theo thứ tự bảng. Nháp của dòng không còn trong bảng, hay đã trùng
 *  bảng (người khác vừa lưu đúng giá trị đó), không tính. */
export function dongConNhap(kho: KhoNhap, rows: DongRs[], khoa: (d: DongRs) => string, goc: (d: DongRs) => NhapForm): Map<string, number> {
  const out = new Map<string, number>()
  if (!kho.size) return out
  for (const d of rows) {
    const s = kho.get(khoa(d))
    if (!s) continue
    const g = goc(d), n = soOChuaLuu(apSua(g, s), g)
    if (n) out.set(d._id, n)
  }
  return out
}

/** Câu trong hộp hỏi "Rời trang?": tính MỌI dòng còn nháp chưa lưu ([ID, số ô] — dòng đang mở + các dòng trong kho); không còn → ''. */
export function cauRoiTrang(ds: [string, number][]): string {
  if (!ds.length) return ''
  const n = ds.reduce((s, [, k]) => s + k, 0)
  const o = ds.length === 1 ? chu('rs.roi_trang_dong', { id: ds[0]![0] })
    : chu('rs.roi_trang_nhieu', { n: ds.length, ds: ds.slice(0, SO_MUC_TOM_TAT).map(([id]) => id).join(', ') + (ds.length > SO_MUC_TOM_TAT ? ', …' : '') })
  return chu('rs.roi_trang', { n, o })
}

/** Số điều kiện của bộ lọc đang khác mặc định (trạng thái chỉ Chưa kiểm · mọi hồ sơ · không lọc dòng thiếu) → số trên nút Bộ lọc
 *  (12/11/2026). */
export function soLocKhac(l: Loc): number {
  return +!(l.tt.length === 1 && l.tt[0] === CHUA) + +(l.ma !== '(tất cả)') + +l.thieu
}

/** Đã rà soát xong (12/11/2026): bộ lọc trạng thái đang mặc định (chỉ Chưa kiểm), bảng có dòng và không còn dòng chưa kiểm — trang
 *  nói "Đã rà soát xong" thay cho "Không có dòng khớp bộ lọc". `tk` = thongKe(mọi dòng). */
export function raSoatXong(l: Loc, tk: { n: number; chua: number }): boolean {
  return l.tt.length === 1 && l.tt[0] === CHUA && tk.n > 0 && tk.chua === 0
}

/** Phím Alt+1 / 2 / 3 → trạng thái theo thứ tự ba nút trên form (= TRANG_THAI) — 12/11/2026; phím khác, kèm Ctrl / ⌘ / Shift
 *  (AltGr = Ctrl+Alt), đang gõ dấu (isComposing) → null. So `code` (vị trí phím): không lệ thuộc bộ gõ, máy Mac ⌥1 ra '¡'. */
export function ttTuPhim(e: Pick<KeyboardEvent, 'altKey' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'isComposing' | 'code'>): string | null {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.isComposing) return null
  return TRANG_THAI[['Digit1', 'Digit2', 'Digit3'].indexOf(e.code)] ?? null
}

// Phím Alt của trang bắt cả khi đang gõ trong ô (18/11/2026 — "Làm cả 3 đợt"): hồ sơ kế / trước, khung ảnh, Form ↔ Bảng, Thêm dòng, Đồng
// bộ thửa. Theo e.code (bàn phím tiếng Việt / Unikey không đổi). Tránh phím Chrome giữ (Alt+← →, Alt+D/E/F, Ctrl+PgUp/PgDn). Chữ phím hiện
// ở hộp `?`: api/bang-phim.ts PHIM_RA_SOAT / PHIM_RA_SOAT_ANH.
const PHIM_ANH: Record<string, string> = { BracketRight: 'next', BracketLeft: 'prev', Equal: 'in', Minus: 'out', Digit0: 'fit', KeyR: 'rot' }
export type ViecPhimRs = { viec: 'ho_so'; huong: 1 | -1 } | { viec: 'anh'; lam: string } | { viec: 'doi_che_do' } | { viec: 'them_dong' }
  | { viec: 'dong_bo' } | { viec: 'tt'; tt: string } | { viec: 'luu' } | { viec: 'luu_ke' }
/** Phím của trang Rà soát OCR (ngoài khung ảnh, không có hộp thoại) → việc cần làm; null = không phải phím của trang. Bảng: Ctrl/⌘ +
 *  Enter (kèm Shift cũng vậy) = Lưu cả hồ sơ, Alt + N / Alt + S thêm dòng / đồng bộ; Form: Ctrl/⌘ + Enter lưu, thêm Shift = lưu và sang
 *  dòng kế. Alt + 1/2/3 trạng thái (ttTuPhim), Alt + PgDn / PgUp hồ sơ kế / trước, Alt + B Form ↔ Bảng, Alt + ] [ = - 0 R khung ảnh. */
export function phimRaSoat(e: Pick<KeyboardEvent, 'key' | 'code' | 'altKey' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'isComposing' | 'target'>,
  laBang: boolean): ViecPhimRs | null {
  if ((e.target as HTMLElement | null)?.closest?.('.gtdd-anh, [role="dialog"]')) return null
  if (e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.isComposing) {
    if (e.code === 'PageDown' || e.code === 'PageUp') return { viec: 'ho_so', huong: e.code === 'PageDown' ? 1 : -1 }
    if (PHIM_ANH[e.code]) return { viec: 'anh', lam: PHIM_ANH[e.code]! }
    if (e.code === 'KeyB') return { viec: 'doi_che_do' }
    if (laBang && e.code === 'KeyN') return { viec: 'them_dong' }
    if (laBang && e.code === 'KeyS') return { viec: 'dong_bo' }
  }
  const tt = ttTuPhim(e)
  if (tt) return { viec: 'tt', tt }
  if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey)) return null
  return { viec: !laBang && e.shiftKey ? 'luu_ke' : 'luu' }
}

/** Sau khi Lưu / ＋ / 🗑 trả về (soát PR #148): trong lúc chờ người dùng có thể đã tự chọn dòng khác (ô Hồ sơ / Dòng / bộ lọc không
 *  khóa). `idGui` = dòng lúc bấm, `idHien` = dòng đang chọn khi phản hồi về (TRƯỚC khi nạp lại bảng).
 *  - Người dùng vẫn ở dòng đã gửi: ＋ → dòng mới; Lưu-kế (không ô trùng) → dòng kế; Xóa → dòng kế / trước; form nạp lại từ bảng.
 *  - Đã tự sang dòng khác: KHÔNG đổi dòng, KHÔNG nạp lại form — giữ nháp của dòng đang gõ.
 *  → { curId: dòng cần chọn (undefined = giữ), napForm }. */
export function sauThaoTac(p: { kieu: 'luu' | 'ke' | 'them' | 'xoa'; idGui: string; idHien: string | null; keId: string | null
  idMoi?: string | null; coXungDot?: boolean }): { curId: string | null | undefined; napForm: boolean } {
  if (p.idHien !== p.idGui) return { curId: undefined, napForm: false }
  if (p.kieu === 'them' && p.idMoi) return { curId: p.idMoi, napForm: true }
  if (p.kieu === 'ke' && p.keId && !p.coXungDot) return { curId: p.keId, napForm: true }
  if (p.kieu === 'xoa') return { curId: p.keId, napForm: true }
  return { curId: undefined, napForm: true }
}
