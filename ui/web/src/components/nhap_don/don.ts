// Logic form trang Nhập đơn đăng ký (tách khỏi nhap_don.vue để test không cần Nuxt UI): trạng thái form, nạp mặc định theo địa bàn
// (đánh số lượt — đổi địa bàn A → B → C nhanh, mặc định của B về muộn không đè C), xem trước trễ 250 ms (bỏ kết quả lượt cũ), chuẩn bị
// in (ND-02: chỉ in khi bản xem trước của ĐÚNG trạng thái form lúc bấm về thành công — lời gọi cùng thân đang bay thì chờ chính nó,
// không gửi lại để khỏi bị ApiClient bỏ vì "đang gửi"; lỗi / ngữ cảnh đổi → không in), Đơn mới (ND-21), đổi địa bàn (Q9, ND-04).
// PR #158: Kính gửi, địa danh dòng ký, ngày làm đơn không còn ô (máy chủ theo địa bàn + hôm nay). Phiên đơn điện thoại:
// một phiên mỗi lần mở trang, Đơn mới → phiên mới; hỏi phiên theo nhipHoiPhien (hoiPhien) — rev đổi thì thân xem trước đổi (don_rev) nên bản
// xem trước tự lấy lại kèm chữ ký + trang CCCD; họ tên / số CCCD đọc được MỚI thì điền hai ô (một lần cho mỗi lần đọc — sửa tay sau đó
// giữ). Phản hồi về muộn không ghi đè / không gắn ảnh nhầm đơn: chụp id phiên + thế hệ (tăng ở Đơn mới, đổi địa bàn) trước await, lệch
// thì bỏ; thân xem trước mang don_id nên bản của đơn cũ về muộn đã bị bỏ theo lượt.
// 11/11/2026 — đơn đã lưu: moDaLuu(id) nạp một đơn đã Lưu vào hồ sơ vào form (trạng thái ô nhập máy chủ giữ lúc lưu) + phiên đơn mới chép
// sẵn ảnh đã lưu; `sua` = đơn đang sửa (Lưu vào hồ sơ gửi sua_id → thay hồ sơ đó); chupForm() = trạng thái form gửi kèm lúc lưu. Đơn mới /
// đổi địa bàn → thôi sửa.
import { computed, getCurrentScope, onScopeDispose, reactive, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { dauPhien, type PhienTrungTam } from '../../api/trung-tam'
import { khoaGhiNho, moGhiNho } from '../chung/nho-nguoi'

export type MaMau = 'dat_o' | 'nn1' | 'nnN'
export interface MacDinh {
  dia_ban: string; mau: { ma: MaMau; nhan: string }[]; hom_nay: string; dia_chi_thon: string[]
  dia_chi_mac_dinh: string                   // địa chỉ của thôn đang chọn ở thanh bên (một phần tử của dia_chi_thon); '' = cả xã (11/11/2026)
  loai_dat: Record<MaMau, [string, string][]>; loai_dat_mac_dinh: Record<MaMau, string>; thoi_han: string[]
  nguon_goc: string[]; giay_to_mac_dinh: string[]; dien_thoai: boolean
  goi_y_to: string                           // câu ở dấu ? cạnh ô Tờ bản đồ số: cách quy đổi số tờ của địa bàn (11/11/2026)
}
/** Trạng thái phiên đơn điện thoại (máy chủ: nhap_don.trang_thai_don — không đường dẫn). */
export interface PhienDon {
  // cho: thẻ trình duyệt cắt sẵn, máy chủ đã đọc QR, còn chờ máy thợ làm rõ / đọc chữ in (việc anh_don — 02/12/2026)
  id: string; rev: number; anh: Record<string, { cat: boolean; canh_bao?: string[]; cho?: boolean }>
  cccd: { so: string; ho_ten: string; nguon: string; ngay_sinh?: string }     // ngay_sinh: dd/mm/yyyy của mã QR thẻ (16/11/2026)
  dang_mo: boolean; du: boolean; co_cccd: boolean; chua_doc: boolean
  /** Chỉ có khi một mặt thẻ đang chờ việc anh_don: có máy thợ đang chạy nhận việc đó (máy chủ — may_tho.co_may_tho_nhan). */
  may_tho?: boolean
}
/** Một dòng bảng mẫu nhiều thửa. Ô chọn (địa chỉ, mục đích, thời hạn, nguồn gốc) nhận cả chữ gõ tay ngoài danh sách (OChon). */
export interface DongThua {
  thua: string; to: string; dia_chi: string; dien_tich: string; loai_dat: string; thoi_han: string; nguon_goc: string
}
/** Một người sử dụng chung thửa đất — một dòng bảng Mẫu số 15a (27/11/2026, máy chủ: nhap_don_form.ThanhVien): cột (2)–(8) của mẫu. */
export interface ThanhVien {
  ho_ten: string; nam_sinh: string; loai_giay_to: string; so_giay_to: string; ngay_cap: string; noi_cap: string; dia_chi: string
}
/** Số dòng thành viên tối đa — cùng số với máy chủ (nhap_don_form.SO_THANH_VIEN_TOI_DA; quá thì xem trước / Word bị từ chối 422). */
export const SO_THANH_VIEN_TOI_DA = 50
/** Thêm được một người nữa không (nút ＋ Thêm người khóa ở trần). */
export const themDuocNguoi = (ds: readonly ThanhVien[]): boolean => ds.length < SO_THANH_VIEN_TOI_DA
export const tvTrong = (): ThanhVien => ({ ho_ten: '', nam_sinh: '', loai_giay_to: '', so_giay_to: '', ngay_cap: '', noi_cap: '', dia_chi: '' })
/** Dòng thành viên có chữ ở ít nhất một ô (máy chủ: DD.cac_thanh_vien — dòng trống không vào trang 15a). */
export const tvCoChu = (t: ThanhVien): boolean => Object.values(t).some(v => v.trim() !== '')
/** Bật ô "Có chung quyền" lần đầu (danh sách còn trống): dòng 1 là người sử dụng đất đang kê khai (họ tên, năm sinh, CCCD, địa chỉ của mục
 *  1), thêm một dòng trống cho người tiếp theo; danh sách đã có chữ giữ nguyên. */
export function dsChungQuyen(cu: ThanhVien[], chu: { ho_ten: string; nam_sinh: string; cccd: string; dia_chi: string }): ThanhVien[] {
  if (cu.some(tvCoChu)) return cu
  const toi = { ...tvTrong(), ho_ten: chu.ho_ten, nam_sinh: chu.nam_sinh, so_giay_to: chu.cccd, dia_chi: chu.dia_chi,
    loai_giay_to: chu.cccd.trim() ? 'CCCD' : '' }
  return tvCoChu(toi) ? [toi, tvTrong()] : [tvTrong(), tvTrong()]
}
/** Kết quả tra một tờ / thửa trong danh sách phân loại Bước 1 (máy chủ POST /api/nhap-don/thua): co null = thiếu tờ / thửa hay địa bàn
 *  chưa có Bước 1. */
export interface KetQuaThua {
  to: string; thua: string; co: boolean | null; tdp: string; sheet: string; chu: string
  dien_tich: string; loai_dat: string          // từ danh sách phân loại — tự điền ô Diện tích / Mục đích khi có (11/11/2026)
}
export interface TraThua { co_buoc1: boolean; loi: string; thua: KetQuaThua[] }
/** Đơn đã lưu đang sửa (sổ đơn đã lưu của máy chủ — core/so_don). co_chu_ky: đơn đã lưu có chữ ký chưa (chưa → nút Ký bù, 12/11/2026);
 *  ngay_don: ngày in trên đơn đã lưu (dd/mm/yyyy) — ký bù giữ ngày này. Bản web (17/11/2026 — đơn đã lưu trên máy chủ trung tâm):
 *  ma_khach + phien_ban của đơn lúc nạp, trang gửi lại khi lưu để máy chủ cập nhật đúng đơn đó (don-tt.ts: thanLuuDon). Đơn điện thoại
 *  gửi chưa sửa trên máy tính (tu_dien_thoai): ô nhập máy chủ đổi từ bản ghi của app; canh_bao = câu hiện ở dải Đơn đã lưu. */
export interface DonDangSua {
  id: string; ma: string; thon: string; luu_luc: string; co_chu_ky: boolean; ngay_don: string; ma_khach?: string; phien_ban?: number
  tu_dien_thoai?: boolean; canh_bao?: string[]
}
/** POST /api/nhap-don/da-luu/mo (bản web: POST …/nhap-don/mo-da-luu của máy chủ trung tâm — thêm ma_khach, phien_ban, tu_dien_thoai,
 *  canh_bao). */
export interface MoDaLuu {
  id: string; ma: string; thon: string; mau: string; form: Record<string, unknown> | null; luu_luc: string; phien: PhienDon
  co_chu_ky?: boolean; ngay_don?: string; ma_khach?: string; phien_ban?: number; tu_dien_thoai?: boolean; canh_bao?: string[]
}
export const CAU_KHONG_FORM = 'Đơn này lưu không kèm nội dung ô nhập — không nạp lại để sửa được; xóa rồi nhập lại nếu cần.'
export interface Goi {
  get: <T>(url: string, tham?: Record<string, string>) => Promise<T>
  post: <T>(url: string, than?: unknown) => Promise<T>
}

/** Mục "Khác — gõ tay…" của ô chọn bản cũ (bỏ 11/11/2026 — người dùng: "ko có chọn khác gõ tay, cho phép gõ tay ở đó luôn"): ô chọn nay
 *  nhận thẳng chữ gõ tay. Chỉ còn dùng để đọc form của đơn đã lưu trước đó (doiFormCu): ô đang chọn mục này → lấy chữ ở ô gõ tay kèm. */
export const KHAC_CU = 'Khác — gõ tay…'
/** Form của đơn đã lưu bằng bản có mục "Khác — gõ tay…" → dạng hiện nay: ô = KHAC_CU thì nhận chữ của ô "<tên>_go" đi kèm (mã loại đất:
 *  loaiGo theo mẫu), bỏ mã rỗng. Form bản mới đi qua không đổi. Trả bản sao, không sửa đối số. */
export function doiFormCu(form: Record<string, unknown>): Record<string, unknown> {
  const g = JSON.parse(JSON.stringify(form)) as Record<string, unknown>
  const chu = (v: unknown) => typeof v === 'string' ? v : ''
  const doi = (o: Record<string, unknown>, ten: string) => { if (o[ten] === KHAC_CU) o[ten] = chu(o[`${ten}_go`]).trim() }
  for (const ten of ['dia_chi', 'dia_chi_thua', 'thoi_han', 'nguon_goc']) doi(g, ten)
  if (Array.isArray(g.bang)) {
    for (const r of g.bang as Record<string, unknown>[]) if (r && typeof r === 'object') { doi(r, 'thoi_han'); doi(r, 'nguon_goc') }
  }
  const loai = g.loai as Record<string, unknown> | undefined
  const go = (g.loaiGo ?? {}) as Record<string, unknown>
  if (loai && typeof loai === 'object') {
    for (const m of Object.keys(loai)) {
      if (Array.isArray(loai[m])) loai[m] = (loai[m] as unknown[]).map(x => x === KHAC_CU ? chu(go[m]).trim() : x).filter(Boolean)
    }
  }
  return g
}
/** Giấy đang xem / in / xuất (16/11/2026, Phụ lục 01): đơn đăng ký hay Thông báo kết quả đăng ký đất đai (UBND xã gửi người đăng ký,
 *  dựng từ cùng các ô của đơn + bốn ô riêng `f.tb`). Lưu vào hồ sơ luôn lưu đơn. */
export type Giay = 'don' | 'tb'
export interface OThongBao { so: string; ngay: string; xac_nhan: string; noi_nhan: string }
export const tbTrong = (): OThongBao => ({ so: '', ngay: '', xac_nhan: '', noi_nhan: '' })
/** Năm sinh từ ngày sinh đọc trên thẻ (dd/mm/yyyy) → 'yyyy'; không đúng dạng → ''. */
/** Thời hạn / nguồn gốc tự điền khi thửa đã có tờ + thửa (20/11/2026 — chữ đúng danh sách chọn Nguồn gốc của BIEU 01,
 *  ocr/validate.NGUON_GOC_MAU mẫu sổ hồng). */
export const THOI_HAN_MAC_DINH = 'Lâu dài'
export const NGUON_GOC_DAT_O = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'
export const NGUON_GOC_NONG_NGHIEP = 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất'
export const nguonGocMacDinh = (mau: MaMau): string => (mau === 'dat_o' ? NGUON_GOC_DAT_O : NGUON_GOC_NONG_NGHIEP)
export const namTuNgaySinh =(ns: string | undefined): string => /(\d{4})$/.exec((ns ?? '').trim())?.[1] ?? ''
export const CHI_NAM: string = 'Chỉ năm'
export const NGAY_THANG_NAM: string = 'Ngày tháng năm'
/** Các năm của ô chọn kiểu Chỉ năm: từ năm nay (ngày của máy chủ, yyyy-mm-dd) lùi về 1900 — cùng mốc dưới với ô lịch. */
export function dsNam(homNay: string): string[] {
  const nay = Number(homNay.slice(0, 4))
  return Array.from({ length: nay - 1899 }, (_, i) => String(nay - i))
}
/** Ba tab mẫu đơn. Đang sửa đơn đã lưu (12/11/2026, người dùng: "đơn đã hoàn thành … được phép chỉnh sửa nhưng không chuyển loại
 * đơn"): tab của loại khác khóa — máy chủ cũng từ chối Lưu thay đổi khác mẫu. */
export function mucMau(ds: { ma: MaMau; nhan: string }[], hien: MaMau, dangSua: boolean): { label: string; value: MaMau; disabled: boolean }[] {
  return ds.map(m => ({ label: m.nhan, value: m.ma, disabled: dangSua && m.ma !== hien }))
}
export const CAU_KHOA_MAU = 'Đang sửa đơn đã lưu — không đổi được loại đơn'
export const CAU_DOI_DIA_BAN ='Địa bàn vừa đổi: địa chỉ theo thôn và mã loại đất đã đặt lại theo địa bàn mới (Kính gửi, địa danh dòng ký '
  + 'tự theo địa bàn) — kiểm lại trước khi in.'
export const CAU_CHUA_DOC = 'Chưa đọc được họ tên / số CCCD từ ảnh — gõ tay, hoặc chụp lại mặt trước rõ hơn (đủ mã QR, không lóa).'
/** Chưa đọc được mã QR, thẻ đang chờ việc nền anh_don và có máy thợ đang chạy nhận việc đó. */
export const CAU_CHO_MAY_THO = 'Chưa đọc được mã QR — máy thợ đang đọc chữ in trên thẻ, họ tên / số CCCD tự điền khi xong '
  + '(hoặc gõ tay ngay).'
/** Chưa đọc được mã QR, thẻ đang chờ việc anh_don mà KHÔNG máy thợ nào đang chạy nhận việc đó — không có gì tự điền. */
export const CAU_CHUA_CO_MAY_THO = 'Chưa đọc được mã QR và chưa có máy thợ nào đang chạy để đọc chữ in trên thẻ — gõ tay họ tên / '
  + 'số CCCD, hoặc chụp lại mặt trước rõ hơn (đủ mã QR, không lóa).'
/** Phiên còn mặt thẻ chờ máy thợ làm rõ / đọc chữ in. */
export const choMayTho = (p: Pick<PhienDon, 'anh'> | null | undefined): boolean => !!p && Object.values(p.anh).some(a => a.cho)
/** Câu nhắc khi chưa đọc được họ tên / số CCCD từ ảnh (phiên có `chua_doc`): thẻ chờ máy thợ → có / chưa có máy thợ nhận việc. */
export function cauChuaDoc(p: Pick<PhienDon, 'anh' | 'may_tho'> | null | undefined): string {
  if (!choMayTho(p)) return CAU_CHUA_DOC
  return p?.may_tho ? CAU_CHO_MAY_THO : CAU_CHUA_CO_MAY_THO
}
export const CAU_DIEN_QR = 'Đã điền họ tên, số CCCD từ mã QR trên thẻ'
export const CAU_DIEN_CHU = 'Đã điền họ tên, số CCCD từ chữ in trên thẻ'
export const CAU_SO_LAI = 'Ô tô vàng đọc từ chữ in trên thẻ (không có mã QR) — so lại với ảnh thẻ.'
const TRE_MS = 250

// Phiên đơn điện thoại của tab, nhớ ở mức module (sau soát #161): rời trang Nhập đơn rồi quay lại trong SPA thì gắn lại đúng phiên —
// ảnh CCCD / chữ ký vừa chụp không mất (như nd_don_id của trang Streamlit sống qua chuyển trang). Không dùng sessionStorage: F5 là form
// trống, phải là phiên mới — gắn lại thì ảnh của người trước hiện trên đơn trống. Nhớ kèm địa bàn (soát #163): rời trang, đổi địa bàn ở
// thanh bên rồi quay lại thì KHÔNG gắn lại (lần nạp đầu không có hộp vàng đổi địa bàn — CCCD của người ở địa bàn cũ có thể bị lưu vào
// hồ sơ thôn của địa bàn mới) mà mở phiên mới. Thôn / TDP không tính: Lưu vào hồ sơ chọn thôn trong hộp thoại. Nhớ kèm người đăng nhập
// (28/11/2026): đăng xuất rồi người khác đăng nhập trên cùng thẻ (trang không tải lại) thì không gắn lại đơn đang mở của người trước.
let donNho: { id: string; dia_ban: string; nguoi: string } | null = null
/** Quên phiên đã nhớ (test). */
export function quenDonNho() { donNho = null }

// ---- nhịp hỏi phiên đơn (18/11/2026 — trước đó mỗi 2 giây suốt lúc tab hiện, mỗi lượt máy chủ trung tâm đọc CSDL + tệp): dày chỉ khi đang
// chờ ảnh — tab có tiêu điểm, phiên chưa đủ mặt trước + mặt sau + chữ ký, vừa có động (mở trang / đơn mới, ảnh mới về, gõ / bấm trên
// trang, quay lại tab) trong HOI_DAY_TRONG_MS; còn lại thưa (ảnh điện thoại gửi lúc đó hiện chậm nhất HOI_THUA_MS, rồi lại dày); tab ẩn
// → không hỏi (hiện lại thì trang hỏi ngay).
export const HOI_DAY_MS = 2000
export const HOI_THUA_MS = 20_000
export const HOI_DAY_TRONG_MS = 3 * 60_000
/** Chờ bao lâu tới lượt hỏi phiên kế tiếp; null = tab ẩn, thôi hỏi. tuLanDong: mili giây từ lần có động gần nhất. */
export function nhipHoiPhien(o: { an: boolean; tieuDiem: boolean; du: boolean; tuLanDong: number }): number | null {
  if (o.an) return null
  return o.tieuDiem && !o.du && o.tuLanDong < HOI_DAY_TRONG_MS ? HOI_DAY_MS : HOI_THUA_MS
}

/** Bản web, rời / tải lại trang (pagehide — 18/11/2026): đóng đơn đang mở `id` trên máy chủ trung tâm (POST /don-mo/{id}/dong), trước đó
 *  chỉ đóng ở Đơn mới / Thôi sửa / lưu xong nên mỗi lần F5 hay đóng tab để lại một đơn mở. KHÔNG đóng khi: bản nháp đang giữ đơn (`giu` —
 *  đơn mới đã gõ / có ảnh: F5 mở lại nháp gắn lại đúng đơn kèm ảnh; máy chủ tự coi hết hạn sau 24 giờ không đổi, bằng hạn nháp), trang
 *  vào bộ nhớ đệm lùi / tới (`persisted` — quay lại vẫn dùng đơn đó; không quay lại thì hết hạn như trên), chưa có phiên đăng nhập.
 *  fetch keepalive (sendBeacon không gửi được header Authorization của app) bằng phiên đọc sẵn từ trước — lúc pagehide không chờ được gì.
 *  → đã gửi lời đóng chưa. */
export function dongDonKhiRoi(o: { id: string; persisted: boolean; giu: boolean; phien: PhienTrungTam | null },
  goi: typeof fetch = (...a) => fetch(...a)): boolean {
  const p = o.phien
  if (!o.id || o.persisted || o.giu || !p) return false
  const h: Record<string, string> = { ...dauPhien(p), 'Idempotency-Key': crypto.randomUUID() }   // trình duyệt: cookie phiên tự đi kèm
  if (p.ban) h['X-BaNin-Ban'] = p.ban
  void goi(`${p.may_chu}/api/v1/don-mo/${encodeURIComponent(o.id)}/dong`, { method: 'POST', keepalive: true, headers: h }).catch(() => undefined)
  return true
}

export const dongTrong = (): DongThua => ({ thua: '', to: '', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: '', nguon_goc: '' })
/** Số dòng mở sẵn của lưới nhiều thửa (11/11/2026, người dùng: "cho mặc định 10 dòng sẵn đi, điền ít hơn thì đơn tự fit" — trước là 2).
 *  Dòng để trống không vào đơn: máy chủ bỏ dòng không có ô nào (don_dang_ky.cac_thua), tổng số thửa đếm theo dòng đã điền. */
// ---- Bản nháp đơn đang nhập (14/11/2026, học từ CamScan_v2 — người dùng chọn "Tự lưu bản nháp"): các ô của đơn MỚI đang gõ dở nhớ ở
// trình duyệt (localStorage, theo địa bàn) để F5 / đóng nhầm tab mở lại vẫn còn; kèm id phiên đơn điện thoại (ảnh CCCD + chữ ký nằm ở máy
// chủ, giữ 24 giờ) để gắn lại. Không giữ ảnh. Đơn đã lưu đang sửa ghi nháp riêng theo id đơn (KHOA_NHAP_SUA, 18/11/2026 — bên dưới).
// Đơn mới / lưu xong / mở đơn đã lưu → xóa nháp. Nháp cũ hơn NHAP_HAN_MS bỏ.
// 28/11/2026 (chung/nho-nguoi.ts — nháp mang họ tên, số CCCD, địa chỉ mà máy dùng chung nhiều người): nháp kèm Gmail người ghi (`nguoi`),
// chỉ đúng người đó đọc lại được (nháp của người khác, nháp khuôn cũ không có `nguoi` không bao giờ được nạp); đăng xuất / hết phiên 401
// thì bỏ cả hai nháp (donNhoNguoi) và trang còn đang mở không ghi lại được. Với đúng người đó nháp vẫn còn qua F5, đóng / mở trình duyệt.
export const KHOA_NHAP = 'gtdd_nd_nhap'
export const NHAP_HAN_MS = 24 * 3600 * 1000
export interface BanNhap { nguoi: string; dia_ban: string; form: Record<string, unknown>; don_id: string; luc: number }
type KhoNhap = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
function khoNhap(): KhoNhap | null {
  try { return localStorage } catch { return null }
}
/** Nháp hợp lệ của người `nguoi` (Gmail đang đăng nhập) ở địa bàn `diaBan` (còn hạn, đúng dạng) hoặc null. */
export function docNhap(nguoi: string, diaBan: string, bay = Date.now(), kho: KhoNhap | null = khoNhap()): BanNhap | null {
  try {
    const v = JSON.parse(kho?.getItem(KHOA_NHAP) ?? 'null') as Partial<BanNhap> | null
    if (!v || typeof v !== 'object' || v.nguoi !== nguoi || v.dia_ban !== diaBan || typeof v.luc !== 'number' || bay - v.luc > NHAP_HAN_MS
      || bay < v.luc || !v.form || typeof v.form !== 'object' || Array.isArray(v.form)) return null
    return { nguoi, dia_ban: v.dia_ban, form: v.form, don_id: typeof v.don_id === 'string' ? v.don_id : '', luc: v.luc }
  } catch { return null }
}
/** Ghi nháp; đã đăng xuất / hết phiên (trang sắp bị gỡ) thì không ghi. */
export function ghiNhap(b: BanNhap, kho: KhoNhap | null = khoNhap()): void {
  if (khoaGhiNho()) return
  try { kho?.setItem(KHOA_NHAP, JSON.stringify(b)) } catch { /* trình duyệt chặn lưu / đầy: thôi */ }
}
export function xoaNhap(kho: KhoNhap | null = khoNhap()): void {
  try { kho?.removeItem(KHOA_NHAP) } catch { /* trình duyệt chặn lưu */ }
}
// ---- Bản nháp của đơn ĐÃ LƯU đang sửa (18/11/2026): khóa riêng, một đơn — các ô đang sửa dở nhớ theo id đơn + bản gốc lúc nạp (`goc`:
// giờ lưu + phiên bản trên máy chủ). F5 / đóng nhầm tab rồi bấm lại đúng đơn đó ở cột đơn đã lưu thì các ô sửa dở về lại form. Không giữ
// ảnh (mở lại là phiên đơn mới chép ảnh đã lưu — ảnh / chữ ký vừa thay phải chọn lại). Đơn đã lưu đổi từ lúc đó (đã lưu lại, người khác
// sửa) hay mở đơn khác → bỏ nháp; Thôi sửa, Đơn mới, lưu xong → xóa.
export const KHOA_NHAP_SUA = 'gtdd_nd_nhap_sua'
export interface BanNhapSua { nguoi: string; dia_ban: string; id: string; goc: string; form: Record<string, unknown>; luc: number }
/** Nháp sửa hợp lệ của đơn `id` (đúng người, đúng địa bàn, đúng bản gốc, còn hạn) hoặc null. */
export function docNhapSua(nguoi: string, diaBan: string, id: string, goc: string, bay = Date.now(),
  kho: KhoNhap | null = khoNhap()): BanNhapSua | null {
  try {
    const v = JSON.parse(kho?.getItem(KHOA_NHAP_SUA) ?? 'null') as Partial<BanNhapSua> | null
    if (!v || typeof v !== 'object' || v.nguoi !== nguoi || v.dia_ban !== diaBan || v.id !== id || v.goc !== goc || typeof v.luc !== 'number'
      || bay - v.luc > NHAP_HAN_MS || bay < v.luc || !v.form || typeof v.form !== 'object' || Array.isArray(v.form)) return null
    return { nguoi, dia_ban: v.dia_ban, id: v.id, goc: v.goc, form: v.form, luc: v.luc }
  } catch { return null }
}
export function ghiNhapSua(b: BanNhapSua, kho: KhoNhap | null = khoNhap()): void {
  if (khoaGhiNho()) return
  try { kho?.setItem(KHOA_NHAP_SUA, JSON.stringify(b)) } catch { /* trình duyệt chặn lưu / đầy: thôi */ }
}
export function xoaNhapSua(kho: KhoNhap | null = khoNhap()): void {
  try { kho?.removeItem(KHOA_NHAP_SUA) } catch { /* trình duyệt chặn lưu */ }
}
/** Bản chụp đơn MỚI đang gõ lúc bị bỏ (Đơn mới, bấm một đơn đã lưu — 18/11/2026: thay hộp "Bỏ đơn đang nhập?"): trang giữ một bản để nút
 *  Hoàn tác của thông báo trả lại form + phiên đơn (ảnh CCCD / chữ ký vẫn ở máy chủ). */
export interface BanBo { form: Record<string, unknown>; don_id: string; da_dien: string; dien_chu: { ho_ten: string; cccd: string } }

export const SO_DONG_SAN = 10
/** Bảng đủ ít nhất SO_DONG_SAN dòng: giữ các dòng đã có, thêm dòng trống cho đủ. */
export const bangTrong = (co: DongThua[] = []): DongThua[] =>
  [...co, ...Array.from({ length: Math.max(0, SO_DONG_SAN - co.length) }, dongTrong)]
/** Ô trang điền sẵn cho mọi dòng: địa chỉ thôn, thời hạn + nguồn gốc mặc định (20/11/2026) — như máy chủ: DD.O_DIEN_SAN. */
const O_DIEN_SAN: readonly (keyof DongThua)[] = ['dia_chi', 'thoi_han', 'nguon_goc']
/** Dòng đã nhập: có chữ ở ít nhất một ô NGOÀI các ô điền sẵn (như máy chủ: DD.cac_thua). */
export const dongCoChu = (r: DongThua): boolean => (Object.keys(r) as (keyof DongThua)[]).some(k => !O_DIEN_SAN.includes(k) && r[k].trim() !== '')
/** Bảng thửa của đơn đã lưu nạp lại để sửa (12/11/2026, người dùng: "đơn hoàn thành chỉ có 6 thửa … thì loại bỏ dòng trống bên dưới đi,
 * nếu chỉnh sửa thì sẽ tự thêm"): bỏ các dòng chưa nhập ở CUỐI bảng (chỉ có địa chỉ điền sẵn — như máy chủ: DD.cac_thua), giữ dòng
 * trống nằm giữa các thửa; không còn dòng nào → một dòng trống. Thêm thửa: ＋ Thêm dòng hoặc Enter ở dòng cuối. */
export function boDongTrongCuoi(bang: DongThua[]): DongThua[] {
  let n = bang.length
  while (n > 0 && !dongCoChu(bang[n - 1]!)) n--
  return n ? bang.slice(0, n) : [dongTrong()]
}

// ---- sắp thửa (27/11/2026, người dùng: "khi lưu mặc định sort theo tờ, thửa. Ở table cũng có sort luôn"): lưới nhiều thửa sắp theo Tờ
// rồi Thửa khi Lưu; bấm tiêu đề cột Thửa / Tờ / Địa chỉ / DT / Mục đích sắp theo cột đó (bấm lại: giảm dần). So như số ("12" < "100",
// "5" < "5a"); ô trống và dòng chưa nhập luôn xuống cuối.
export type CotSap = 'to' | 'thua' | 'dia_chi' | 'dien_tich' | 'loai_dat'
export const COT_SAP: readonly CotSap[] = ['to', 'thua', 'dia_chi', 'dien_tich', 'loai_dat']
/** Chữ một ô → số để so: tờ / thửa / diện tích ("1436,3", "1.436,3", "5a" → 5); không có số ở đầu → null. */
export function soCuaO(v: string): number | null {
  let t = v.trim().replace(/\s+/g, '')
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.')
  const m = /^\d+(\.\d+)?/.exec(t)
  return m ? Number(m[0]) : null
}
/** So hai ô (tăng dần): ô trống sau ô có chữ; hai số thì so số, bằng nhau thì so phần chữ ("5" < "5a"); số trước chữ; chữ so kiểu tiếng
 *  Việt có số trong chữ. */
export function soSanhO(a: string, b: string): number {
  const x = a.trim(), y = b.trim()
  if (!x || !y) return (x ? 0 : 1) - (y ? 0 : 1)
  const nx = soCuaO(x), ny = soCuaO(y)
  if (nx !== null && ny !== null && nx !== ny) return nx - ny
  if ((nx === null) !== (ny === null)) return nx === null ? 1 : -1
  return x.localeCompare(y, 'vi', { numeric: true })
}
/** Thứ tự mới của bảng (chỉ số dòng cũ) khi sắp theo cột `cot` (mặc định Tờ, rồi Thửa): dòng chưa nhập (dongCoChu) giữ thứ tự ở cuối;
 *  ô trống của cột xuống cuối cả khi giảm dần; bằng nhau thì theo Tờ, Thửa, rồi thứ tự cũ. */
export function thuTuSap(bang: readonly DongThua[], cot: CotSap = 'to', giam = false): number[] {
  const so = (i: number, j: number): number => {
    const a = bang[i]!, b = bang[j]!
    const ca = dongCoChu(a), cb = dongCoChu(b)
    if (ca !== cb) return ca ? -1 : 1
    if (!ca) return i - j
    const trong = (a[cot].trim() ? 0 : 1) - (b[cot].trim() ? 0 : 1)
    if (trong) return trong
    const r = soSanhO(a[cot], b[cot])
    if (r) return giam ? -r : r
    return soSanhO(a.to, b.to) || soSanhO(a.thua, b.thua) || i - j
  }
  return bang.map((_, i) => i).sort(so)
}

/** Số dòng nhiều nhất một lần bấm ＋ Thêm dòng (12/11/2026, người dùng: "thêm 1 ô input để có thể thêm N dòng. Mặc định là 1"). */
export const SO_DONG_THEM_MAX = 200
/** Số dòng sẽ thêm theo ô số cạnh nút ＋ Thêm dòng: số nguyên 1–SO_DONG_THEM_MAX; ô trống / không phải số / nhỏ hơn 1 → 1. */
export function soDongThem(v: unknown): number {
  const n = Math.floor(Number(v))
  return Number.isFinite(n) && n >= 1 ? Math.min(n, SO_DONG_THEM_MAX) : 1
}

/** Khóa một ô tờ / thửa trong kết quả tra (máy chủ trả lại to / thua đúng như gửi). */
export const khoaThua = (to: string, thua: string) => `${to.trim()}|${thua.trim()}`

/** Câu ở dấu ✓ / ✗ (tooltip): có → TDP, sheet phân loại, tên chủ; không → thửa còn phải xử lý. co null → ''. */
export function cauPhanLoai(k: KetQuaThua): string {
  if (k.co === null) return ''
  if (!k.co) return `Không có trong danh sách phân loại (Bước 1) — tờ ${k.to.trim()} thửa ${k.thua.trim()}: còn phải xử lý`
  return 'Có trong danh sách phân loại (Bước 1)' + [k.tdp, k.sheet, k.chu ? `chủ: ${k.chu}` : ''].filter(Boolean).map(x => ` — ${x}`).join('')
}

export function macDinhLoai(d: MacDinh): Record<MaMau, string[]> {
  return { dat_o: d.loai_dat_mac_dinh.dat_o ? [d.loai_dat_mac_dinh.dat_o] : [], nn1: d.loai_dat_mac_dinh.nn1 ? [d.loai_dat_mac_dinh.nn1] : [],
    nnN: [] }
}

// Ký tự XML / JSON không nhận khi dán từ nơi khác: surrogate lẻ (máy chủ từ chối cả yêu cầu), U+FFFE / U+FFFF → dấu cách trước khi gửi
const KY_TU_LA = /[\uFFFE\uFFFF]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g
export function lamSach<T>(v: T): T {
  if (typeof v === 'string') return v.replace(KY_TU_LA, ' ') as T
  if (Array.isArray(v)) return v.map(x => lamSach(x)) as T
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, lamSach(x)])) as T
  return v
}

export function taoDon(goi: Goi, tuyChon: { baoDien?: (cau: string) => void; baoNhap?: (luc: number) => void; kho?: KhoNhap | null;
  /** 18/11/2026: mở lại một đơn đã lưu mà còn nháp sửa dở (docNhapSua) — trang báo */
  baoNhapSua?: (luc: number) => void;
  /** 16/11/2026: luôn giữ phiên đơn (cả khi dien_thoai false) — trang trên máy chủ trung tâm nạp ảnh điện thoại gửi máy chủ vào phiên */
  luonPhien?: () => boolean;
  /** 28/11/2026: Gmail đang đăng nhập — nháp và đơn đang mở đã nhớ chỉ về lại với đúng người này */
  nguoi?: () => string } = {}) {
  const kho = tuyChon.kho === undefined ? khoNhap() : tuyChon.kho
  // chụp một lần lúc dựng trang: lượt ghi bắn muộn của trang này (người khác đã đăng nhập) vẫn mang đúng người đã gõ
  const nguoi = tuyChon.nguoi?.() ?? ''
  moGhiNho()                                // trang vừa được dựng (đã có phiên đăng nhập): nháp được ghi lại
  const md = ref<MacDinh | null>(null)
  const baoDoi = ref('')
  const loiNap = ref('')                    // lần nạp mặc định lỗi (mất kết nối, 500): hiện cả khi chưa có md
  const f = reactive({
    mau: 'dat_o' as MaMau, ho_ten: '', nam_sinh: '', cccd: '', dia_chi: '', dien_thoai: '',
    email: '', thua: '', to: '', dien_tich: '', dt_chung: '', dia_chi_thua: '',
    loai: { dat_o: [], nn1: [], nnN: [] } as Record<MaMau, string[]>,          // mã loại đất theo thứ tự chọn; nhận cả chữ gõ tay
    thoi_diem: '', thoi_diem_ngay: '', thoi_diem_kieu: CHI_NAM, thoi_han: '', nguon_goc: '',
    gt: ['CCCD', '', ''], bang: bangTrong(),
    chung_quyen: false, cq: [] as ThanhVien[],                              // Mẫu số 15a (27/11/2026): ô tick + danh sách thành viên
    tb: tbTrong(),                                                            // ô riêng của Thông báo kết quả (16/11/2026)
  })
  const giay = ref<Giay>('don')

  // ---- phiên đơn điện thoại (PR #158): trạng thái — hàm ở dưới
  const don = reactive({ id: '', rev: 0, tt: null as PhienDon | null })
  const sua = ref<DonDangSua | null>(null)       // đơn đã lưu đang sửa (11/11/2026)
  let theHe = 0                                  // tăng ở Đơn mới / đổi địa bàn / bỏ phiên: phản hồi của lúc trước bị bỏ
  let lanHoi = 0
  let daDien = ''                                // lần đọc họ tên / số đã điền (mỗi lần đọc mới điền một lần)
  /** Ô Họ và tên / Số CCCD vừa điền từ CHỮ IN trên thẻ (không phải mã QR): giá trị đã điền. Ô còn đúng giá trị đó → tô vàng, nhắc so
   *  lại với ảnh thẻ (học từ CamScan_v2, 14/11/2026); sửa ô hoặc bấm Đã so khớp thì thôi. */
  const dienChu = reactive({ ho_ten: '', cccd: '' })
  const canSoLai = (k: 'ho_ten' | 'cccd'): boolean => !!dienChu[k] && f[k] === dienChu[k]
  function daSoLai() { Object.assign(dienChu, { ho_ten: '', cccd: '' }) }

  // ---- địa chỉ theo thôn đang chọn ở thanh bên (11/11/2026, người dùng: "địa bàn có chọn thôn rồi thì tự fill"): máy chủ trả sẵn địa
  // chỉ 2 cấp của thôn đó (dia_chi_mac_dinh — đúng một phần tử của dia_chi_thon, '' = cả xã). Không bao giờ đè chữ người đã chọn / gõ.
  const diaChiMacDinh = computed(() => md.value?.dia_chi_mac_dinh ?? '')
  let diaChiDaDien = ''                          // địa chỉ máy điền lần gần nhất: ô còn đúng chữ này là ô máy điền (đổi thôn → điền lại)
  /** Điền hai ô địa chỉ (người sử dụng đất, thửa đất) và ô Địa chỉ của MỌI dòng bảng nhiều thửa bằng địa chỉ của thôn đang chọn: chỉ ô
   *  còn trống hoặc còn đúng chữ máy điền lần trước (người dùng 11/11/2026: "sao cột địa chỉ vẫn chưa tự fill vào vậy" — trước chỉ điền
   *  khi bắt đầu gõ Thửa / Tờ; dòng chỉ có địa chỉ máy chủ vẫn coi là chưa nhập — don_dang_ky.cac_thua).
   *  Đang sửa đơn đã lưu → không điền; không có thôn (cả xã) → giữ nguyên các ô. */
  function dienDiaChiMacDinh() {
    const moi = diaChiMacDinh.value
    if (!moi || sua.value) return
    const cu = diaChiDaDien
    if (f.dia_chi === '' || f.dia_chi === cu) f.dia_chi = moi
    if (f.dia_chi_thua === '' || f.dia_chi_thua === cu) f.dia_chi_thua = moi
    for (const r of f.bang) if (r.dia_chi === '' || r.dia_chi === cu) r.dia_chi = moi
    diaChiDaDien = moi
  }
  /** Một dòng bảng nhiều thửa: ô địa chỉ còn trống → địa chỉ của thôn đang chọn (giá trị là đúng chuỗi trong dia_chi_thon, như ô chọn
   *  của dòng); true khi đã điền. Trang gọi lúc người dùng gõ Thửa / Tờ của dòng (dòng của đơn đã lưu đang sửa, dòng đã xóa địa chỉ). */
  function dienDiaChiDong(r: DongThua): boolean {
    const moi = diaChiMacDinh.value
    if (!moi || r.dia_chi.trim() !== '') return false
    r.dia_chi = moi
    diaChiDaDien = moi
    return true
  }

  /** Thêm `n` dòng cuối bảng nhiều thửa (nút ＋ Thêm dòng với ô số cạnh nút; Enter ở dòng cuối thêm một): ô Địa chỉ điền sẵn như các
   *  dòng mở sẵn. `n` qua soDongThem (1–SO_DONG_THEM_MAX). Trả dòng cuối vừa thêm. */
  function themDong(n = 1): DongThua {
    for (let k = soDongThem(n); k > 0; k--) {
      f.bang.push(dongTrong())
      if (!sua.value) dienDiaChiDong(f.bang[f.bang.length - 1]!)      // bản reactive của dòng vừa thêm
    }
    return f.bang[f.bang.length - 1]!
  }

  // ---- mặc định theo địa bàn
  let lanMd = 0
  async function napMacDinh(doiDiaBan: boolean) {
    const so = ++lanMd
    try {
      const d = await goi.get<MacDinh>('/api/nhap-don/mac-dinh')
      if (so !== lanMd) return
      loiNap.value = ''
      const cu = md.value
      md.value = d
      let nhapId = ''
      if (!cu) {
        f.gt = [...d.giay_to_mac_dinh]
        f.loai = macDinhLoai(d)
        nhapId = khoiPhucNhap(d.dia_ban)
      } else if (doiDiaBan && cu.dia_ban !== d.dia_ban) {
        const thonCu = new Set(cu.dia_chi_thon)                   // Q9: mọi thứ theo địa bàn đặt lại; ô đã gõ khác giữ nguyên
        theHe++                                                    // lời hỏi phiên đang bay của lúc trước bị bỏ
        sua.value = null                                           // đơn đang sửa thuộc địa bàn cũ
        diaChiDaDien = ''                                          // địa chỉ máy điền thuộc địa bàn cũ (ô đó bị xóa ngay dưới)
        if (thonCu.has(f.dia_chi)) f.dia_chi = ''
        if (thonCu.has(f.dia_chi_thua)) f.dia_chi_thua = ''
        for (const r of f.bang) if (thonCu.has(r.dia_chi)) r.dia_chi = ''
        f.loai = macDinhLoai(d)
        baoDoi.value = CAU_DOI_DIA_BAN
      }
      dienDiaChiMacDinh()                                                  // sau nhánh đổi địa bàn: ô vừa xóa nhận địa chỉ thôn mới
      tuDienMacDinh()                                                      // thời hạn / nguồn gốc điền sẵn (20/11/2026)
      if (!d.dien_thoai && !tuyChon.luonPhien?.()) boPhien()               // không có điện thoại (trừ máy chủ trung tâm)
      else if (!don.id) {                 // lần nạp đầu: gắn lại phiên đã nhớ khi quay lại trang CÙNG địa bàn, không thì mở mới;
        const nho = donNho?.dia_ban === d.dia_ban && donNho.nguoi === nguoi ? donNho.id : nhapId  // phiên đã bị dọn → máy chủ trả phiên mới
        don.id = nho
        void moPhien(nho)
      }
    } catch (e) {
      if (so !== lanMd) return
      loiNap.value = e instanceof LoiApi ? e.loi : 'Không nạp được trang — tải lại trang (F5).'
    }
  }

  // ---- dữ liệu gửi máy chủ
  const loaiGhep = computed(() => f.loai[f.mau].map(m => m.trim()).filter(Boolean).join('+'))
  const duLieu = computed(() => {
    const d: Record<string, unknown> = {
      ho_ten: f.ho_ten, nam_sinh: f.nam_sinh, cccd: f.cccd, dia_chi: f.dia_chi,
      dien_thoai: f.dien_thoai, email: f.email, giay_to: [...f.gt],
    }
    if (f.mau === 'nnN') {
      d.cac_thua = f.bang.map(r => ({ thua: r.thua, to: r.to, dia_chi: r.dia_chi, dien_tich: r.dien_tich, loai_dat: r.loai_dat,
        thoi_han: r.thoi_han, nguon_goc: r.nguon_goc }))
    } else {
      Object.assign(d, { thua: f.thua, to: f.to, dien_tich: f.dien_tich, dt_chung: f.dt_chung, dia_chi_thua: f.dia_chi_thua,
        loai_dat: loaiGhep.value, thoi_diem: f.thoi_diem_kieu === CHI_NAM ? f.thoi_diem : '',
        thoi_diem_ngay: f.thoi_diem_kieu === NGAY_THANG_NAM ? f.thoi_diem_ngay : '', thoi_han: f.thoi_han,
        nguon_goc: f.nguon_goc })
    }
    if (f.chung_quyen) d.chung_quyen = f.cq.map(t => ({ ...t }))   // không tick: không gửi (máy chủ: None — đơn như cũ)
    // ngay_dk: ngày đăng ký trong nội dung xác nhận mặc định của thông báo = ngày đơn đã lưu đang mở ('' = ngày ký thông báo)
    return { mau: f.mau, du_lieu: lamSach(d), don_id: don.id, don_rev: don.rev, giay: giay.value,
      tb: lamSach({ ...f.tb, ngay_dk: sua.value?.ngay_don ?? '' }) }
  })

  // ---- xem trước
  const html = ref('')
  const tenFile = ref('')
  const loiMau = ref('')
  const loiXem = ref('')
  let lan = 0
  const dangBay = new Map<string, Promise<{ html: string; ten_file: string }>>()   // thân gửi → lời gọi máy chủ đang bay
  let hen: ReturnType<typeof setTimeout> | undefined

  /** Lấy bản xem trước của trạng thái form hiện tại → true khi bản đó đã về và đang hiện. Thân y hệt một lời gọi đang bay (kể cả lời
   *  cũ hơn, ví dụ gõ rồi xóa trong lúc máy chủ chậm) → dùng lại chính lời đó, không gửi POST thứ hai (ApiClient từ chối lệnh ghi trùng
   *  đang chờ — "Đang gửi yêu cầu vừa bấm", 11/11/2026); kết quả về được áp cho lời gọi mới nhất. */
  function xemTruoc(): Promise<boolean> {
    if (!md.value) return Promise.resolve(false)
    const than = duLieu.value
    const khoa = JSON.stringify(than)
    const so = ++lan
    let p = dangBay.get(khoa)
    if (!p) {
      p = goi.post<{ html: string; ten_file: string }>('/api/nhap-don/xem-truoc', than).finally(() => dangBay.delete(khoa))
      dangBay.set(khoa, p)
    }
    return p.then(d => {
      if (so !== lan) return false
      html.value = d.html
      tenFile.value = d.ten_file
      loiMau.value = ''
      loiXem.value = ''
      return true
    }, e => {
      if (so !== lan) return false
      if (e instanceof LoiApi && e.ma === 'mau_loi') { loiMau.value = e.loi; html.value = '' }
      else if (!(e instanceof LoiApi && e.ma === 'ngu_canh_doi')) loiXem.value = e instanceof LoiApi ? e.loi : 'Không lấy được bản xem trước.'
      return false
    })
  }
  watch([duLieu, md], () => {
    clearTimeout(hen)
    hen = setTimeout(() => { void xemTruoc() }, TRE_MS)
  }, { deep: true })

  // ---- tờ / thửa có trong danh sách phân loại Bước 1? (11/11/2026): các ô đã gõ đủ tờ + thửa → hỏi máy chủ trễ 250 ms sau lần đổi
  // cuối, kết quả của lượt cũ về muộn bị bỏ; lỗi (mất kết nối, ngữ cảnh đổi) giữ kết quả đang có, lần đổi ô sau hỏi lại.
  const cacToThua = computed(() => (f.mau === 'nnN' ? f.bang.map(r => ({ to: r.to, thua: r.thua })) : [{ to: f.to, thua: f.thua }])
    .filter(t => t.to.trim() && t.thua.trim()))
  const phanLoai = reactive({ co_buoc1: true, loi: '', thua: {} as Record<string, KetQuaThua> })
  let lanTra = 0
  let henTra: ReturnType<typeof setTimeout> | undefined
  async function traThua() {
    const ds = cacToThua.value
    const so = ++lanTra
    if (!ds.length) { phanLoai.thua = {}; return }
    try {
      const d = await goi.post<TraThua>('/api/nhap-don/thua', { thua: ds })
      if (so !== lanTra) return
      phanLoai.co_buoc1 = d.co_buoc1
      phanLoai.loi = d.loi
      phanLoai.thua = Object.fromEntries(d.thua.map(t => [khoaThua(t.to, t.thua), t]))
      tuDienTheoPhanLoai()
    } catch { /* lần đổi ô sau hỏi lại */ }
  }
  // Thửa có trong danh sách → tự điền Diện tích + Mục đích (mã loại đất) từ danh sách (người dùng 11/11/2026: "nếu có sửa thì sửa tay
  // sau"): chỉ điền ô còn trống, ô vẫn mang giá trị máy điền lần trước (đổi thửa → điền lại) hay — mẫu một thửa — mã loại đất còn là mặc
  // định của địa bàn; ô người đã gõ / sửa giữ nguyên.
  const tuDien: Record<string, string> = {}
  // Đơn đã lưu vừa nạp (12/11/2026): dòng → tờ|thửa lúc nạp. Dòng còn đúng tờ / thửa đó thì KHÔNG tự điền — ô người đã để trống (hay
  // loại đất bằng mã mặc định) là ô đã chốt lúc lưu, mở ra xem không được lặng lẽ thành giá trị khác; đổi tờ / thửa của dòng thì điền lại.
  const daNap: Record<string, string> = {}
  function dien(khoa: string, hienTai: string, moi: string, dat: (v: string) => void) {
    if (!moi || !(hienTai.trim() === '' || hienTai === tuDien[khoa])) return
    // 20/11/2026 (người dùng: "tôi chỉ đơn giản là xem nội dung các đơn, chưa chỉnh gì sao lại có alert này"): đơn đã lưu đang mở mà người
    // dùng chưa sửa gì → máy điền ô trống không tính là thay đổi (dời mốc so sánh theo), bấm đơn khác / Đơn mới không hỏi lại; giá trị điền
    // vẫn hiện và vào đơn nếu bấm Lưu. Trước đó (cùng ngày) đơn mở ra có ô được điền thì tính là đã đổi.
    const sach = !!sua.value && chupSoSanh() === gocSua
    dat(moi)
    tuDien[khoa] = moi
    if (sach) gocSua = chupSoSanh()
  }
  const maLoai = (s: string) => s.split('+').map(x => x.trim().toUpperCase()).filter(Boolean)   // "ont + cln" → ['ONT', 'CLN']
  // 20/11/2026, người dùng: "nếu có trong danh sách phân khai mà trong đơn chưa điền diện tích thì tự fill vào đơn luôn" — ô Diện tích
  // còn trống nhận diện tích của danh sách cả ở đơn đã lưu / đơn điện thoại vừa nạp (daNap chỉ còn chặn ô Mục đích)
  function tuDienTheoPhanLoai() {
    if (f.mau === 'nnN') {
      f.bang.forEach((r, i) => {
        const k = dauThua(r.to, r.thua)
        if (!k?.co) return
        dien(`dt|${i}`, r.dien_tich, k.dien_tich, v => { r.dien_tich = v })
        if (daNap[i] === khoaThua(r.to, r.thua)) return
        dien(`ld|${i}`, r.loai_dat, maLoai(k.loai_dat).join('+'), v => { r.loai_dat = v })
      })
      return
    }
    const k = dauThua(f.to, f.thua)
    if (!k?.co) return
    dien('dt', f.dien_tich, k.dien_tich, v => { f.dien_tich = v })
    if (daNap.mot === khoaThua(f.to, f.thua)) return
    const hien = f.loai[f.mau].join('+')
    const macDinh = md.value ? macDinhLoai(md.value)[f.mau].join('+') : ''
    dien('ld', hien === macDinh ? '' : hien, maLoai(k.loai_dat).join('+'), v => { f.loai[f.mau] = maLoai(v) })
  }
  watch([cacToThua, md], () => {
    clearTimeout(henTra)
    henTra = setTimeout(() => { void traThua() }, TRE_MS)
  }, { deep: true })
  // Nguồn gốc + thời hạn mặc định (20/11/2026, người dùng: "đơn đất ở thì nguồn gốc tự điền …có thu tiền…, đơn đất nông nghiệp …không thu
  // tiền…; thời hạn của các đơn thì cứ để là lâu dài"; rồi "phần nguồn gốc sử dụng sao chưa thấy điền sẵn"): ô còn trống (hay còn giá trị
  // máy điền — đổi mẫu thì đổi theo) → điền; ô người đã gõ / chọn giữ nguyên. Đơn một thửa: điền sẵn ngay cả form trống (daGo không tính
  // giá trị máy điền); bảng nhiều thửa: mọi dòng (20/11/2026, người dùng: "bên nhiều thửa chưa điền sẵn thời hạn…" — trước chỉ dòng đã có
  // tờ + thửa; dòng chỉ có các ô điền sẵn vẫn là dòng chưa nhập: dongCoChu / DD.cac_thua bỏ qua địa chỉ, thời hạn, nguồn gốc).
  function tuDienMacDinh() {
    const ng = nguonGocMacDinh(f.mau)
    if (f.mau === 'nnN') {
      f.bang.forEach((r, i) => {
        dien(`ng|${i}`, r.nguon_goc, ng, v => { r.nguon_goc = v })
        dien(`th|${i}`, r.thoi_han, THOI_HAN_MAC_DINH, v => { r.thoi_han = v })
      })
      return
    }
    dien('ng', f.nguon_goc, ng, v => { f.nguon_goc = v })
    dien('th', f.thoi_han, THOI_HAN_MAC_DINH, v => { f.thoi_han = v })
  }
  watch([cacToThua, () => f.mau], tuDienMacDinh, { deep: true })
  // 17/11/2026: dọn hẹn giờ khi phạm vi tạo đơn bị dọn (rời trang — các watch ở trên tự dừng theo phạm vi, hẹn giờ thì không): không còn một
  // lượt xem trước / tra thửa trễ gửi đi sau khi đã rời trang (test: lời gọi trễ của ca trước lọt vào danh sách lời gọi của ca sau)
  if (getCurrentScope()) onScopeDispose(() => { clearTimeout(hen); clearTimeout(henTra) })
  // 12/11/2026: menu chuột phải ở ô STT của lưới nhiều thửa (Chèn dòng phía trên / Xóa dòng — thay nút × cuối dòng, bấm trúng là mất
  // dòng). Ghi nhớ theo SỐ DÒNG (tuDien 'dt|i' / 'ld|i', daNap[i]) dời theo dòng: không dời thì các dòng phía dưới bị so với ghi nhớ của
  // dòng khác — ô người đã sửa tay / đã chốt lúc lưu có thể bị tự điền đè theo danh sách phân loại.
  function doiSoDong(tai: number, buoc: 1 | -1) {
    for (const [o, dau] of [[tuDien, 'dt|'], [tuDien, 'ld|'], [daNap, '']] as const) {
      const cu = Object.entries(o).filter(([k]) => k.startsWith(dau) && /^\d+$/.test(k.slice(dau.length)))
      for (const [k] of cu) delete o[k]
      for (const [k, v] of cu) {
        const i = Number(k.slice(dau.length))
        if (i < tai) o[k] = v
        else if (buoc === 1 || i > tai) o[dau + (i + buoc)] = v
      }
    }
  }
  /** Chèn một dòng trống phía trên dòng `i` của bảng nhiều thửa: ô Địa chỉ điền sẵn như themDong. Trả dòng vừa chèn. */
  function chenDong(i: number): DongThua {
    f.bang.splice(i, 0, dongTrong())
    doiSoDong(i, 1)
    if (!sua.value) dienDiaChiDong(f.bang[i]!)               // bản reactive của dòng vừa chèn
    return f.bang[i]!
  }
  /** Sắp lưới nhiều thửa (thuTuSap) → true khi thứ tự đổi. Ghi nhớ theo số dòng (tự điền 'dt|i', 'ld|i', 'ng|i', 'th|i'; daNap[i])
   *  đi theo dòng như doiSoDong. */
  function sapBang(cot: CotSap = 'to', giam = false): boolean {
    const thu = thuTuSap(f.bang, cot, giam)
    if (thu.every((v, i) => v === i)) return false
    const moi = new Map(thu.map((cu, j) => [cu, j]))
    f.bang = thu.map(i => f.bang[i]!)
    for (const [o, dau] of [[tuDien, 'dt|'], [tuDien, 'ld|'], [tuDien, 'ng|'], [tuDien, 'th|'], [daNap, '']] as const) {
      const cu = Object.entries(o).filter(([k]) => k.startsWith(dau) && /^\d+$/.test(k.slice(dau.length)))
      for (const [k] of cu) delete o[k]
      for (const [k, v] of cu) {
        const j = moi.get(Number(k.slice(dau.length)))
        if (j !== undefined) o[dau + j] = v
      }
    }
    return true
  }
  /** Khi Lưu: đơn nhiều thửa sắp theo Tờ rồi Thửa (đơn đã in rồi mở lại thì thứ tự như đã lưu). */
  function sapKhiLuu() {
    if (f.mau === 'nnN') sapBang()
  }
  /** Ô "Có chung quyền" vừa bật / tắt: bật lần đầu → dòng 1 là người kê khai (dsChungQuyen); tắt giữ danh sách (bật lại vẫn còn). */
  function batChungQuyen(bat: boolean) {
    f.chung_quyen = bat
    if (bat) f.cq = dsChungQuyen(f.cq, f)
  }
  /** Xóa dòng `i` của bảng nhiều thửa. */
  function xoaDong(i: number) {
    f.bang.splice(i, 1)
    doiSoDong(i, -1)
  }

  /** Kết quả tra của một ô (chưa gõ đủ tờ + thửa, chưa hỏi xong → undefined). */
  const dauThua = (to: string, thua: string): KetQuaThua | undefined => phanLoai.thua[khoaThua(to, thua)]

  /** 🖨 In đơn: true khi đã có bản xem trước đúng trạng thái form lúc bấm (gọi hộp in sau đó); false → không in. */
  async function chuanBiIn(): Promise<boolean> {
    clearTimeout(hen)
    const ok = await xemTruoc()
    return ok && !loiMau.value && !!html.value
  }

  // ---- phiên đơn điện thoại (PR #158)
  function boPhien() {
    theHe++
    Object.assign(don, { id: '', rev: 0, tt: null })
    daDien = ''
    daSoLai()
    donNho = null
  }

  function apPhien(r: PhienDon) {
    Object.assign(don, { id: r.id, rev: r.rev, tt: r })
    // 17/11/2026: phiên của đơn đã lưu đang sửa KHÔNG nhớ qua lần rời trang — quay lại trang là form trống (không còn `sua`), gắn lại
    // phiên đó thì chữ ký + CCCD của đơn đã lưu hiện trên đơn mới, họ tên tự điền theo thẻ; quay lại → phiên mới
    donNho = sua.value ? null : { id: r.id, dia_ban: md.value?.dia_ban ?? '', nguoi }
    const { so, ho_ten: ten, nguon } = r.cccd
    const khoa = so + '|' + ten
    // năm sinh in sau họ tên (PL01 (2)): mã QR thẻ, hay chữ in mặt trước / dòng MRZ mặt sau (20/11/2026) có ngày sinh
    const nam = namTuNgaySinh(r.cccd.ngay_sinh)
    if ((so || ten) && khoa !== daDien) {
      daDien = khoa
      if (ten) f.ho_ten = ten
      if (so) f.cccd = so
      if (nam) f.nam_sinh = nam
      Object.assign(dienChu, nguon === 'qr' ? { ho_ten: '', cccd: '' } : { ho_ten: ten, cccd: so })
      tuyChon.baoDien?.(nguon === 'qr' ? CAU_DIEN_QR : CAU_DIEN_CHU)
    } else if (nam && !f.nam_sinh) {
      f.nam_sinh = nam                                       // ngày sinh đọc được sau họ tên / số (mặt sau gửi sau mặt trước)
    }
  }

  /** Mở / nhận lại phiên: id '' → phiên mới; id còn → lại là đơn đang mở của máy. Bỏ kết quả nếu thế hệ đã đổi trong lúc chờ. */
  async function moPhien(id: string) {
    const he = theHe
    try {
      const r = await goi.post<PhienDon>('/api/nhap-don/dien-thoai/phien', { id })
      if (he !== theHe || id !== don.id) return
      lanHoi++                                                   // lần hỏi đang bay (trước lúc mở lại) về sau: bỏ
      apPhien(r)
    } catch { /* bấm đúp / mất kết nối / ngữ cảnh đổi: lần hỏi sau tự thử lại */ }
  }

  /** Hỏi phiên (trang tự hẹn theo nhipHoiPhien): rev đổi → thân xem trước đổi; phiên đã đóng → mở phiên mới; tab khác đã giữ đơn mà tab này
   *  đang dùng (coTieuDiem) → lấy lại. Kết quả của id / thế hệ cũ hoặc của lần hỏi cũ hơn: bỏ. */
  async function hoiPhien(coTieuDiem = false) {
    if (!md.value?.dien_thoai && !tuyChon.luonPhien?.()) return
    if (!don.id) { await moPhien(''); return }
    const id = don.id
    const he = theHe
    const so = ++lanHoi
    try {
      const r = await goi.get<PhienDon>('/api/nhap-don/dien-thoai/phien', { id })
      if (he !== theHe || id !== don.id || so !== lanHoi) return
      apPhien(r)
      if (!r.dang_mo && coTieuDiem) await moPhien(id)
    } catch (e) {
      if (he !== theHe || id !== don.id || so !== lanHoi) return
      if (e instanceof LoiApi && e.ma === 'khong_co') { boPhien(); await moPhien('') }
    }
  }

  /** Trạng thái các ô nhập (bản sao) — gửi kèm Lưu vào hồ sơ để máy chủ giữ, nạp lại khi sửa đơn đã lưu. */
  function chupForm(): Record<string, unknown> {
    return JSON.parse(JSON.stringify(f)) as Record<string, unknown>
  }

  /** Đặt form theo trạng thái đã lưu: chỉ nhận khóa form hiện có với đúng kiểu (bản lưu của phiên bản cũ thiếu / thừa khóa không làm
   *  hỏng form); dòng bảng thiếu ô được bù ô trống. */
  function apForm(formLuu: Record<string, unknown>) {
    const form = doiFormCu(formLuu)                                   // đơn lưu bằng bản có mục "Khác — gõ tay…"
    Object.assign(f, { nam_sinh: '', dt_chung: '', chung_quyen: false, cq: [] })    // ô thêm 16/11, 27/11/2026: đơn lưu trước đó không có → trống
    f.tb = tbTrong()
    const hien = f as unknown as Record<string, unknown>
    for (const k of Object.keys(hien)) {
      const moi = form[k]
      if (moi === undefined || moi === null || typeof moi !== typeof hien[k] || Array.isArray(moi) !== Array.isArray(hien[k])) continue
      hien[k] = JSON.parse(JSON.stringify(moi))
    }
    if (!['dat_o', 'nn1', 'nnN'].includes(f.mau)) f.mau = 'dat_o'
    const khoaDong = Object.keys(dongTrong()) as (keyof DongThua)[]              // chỉ giữ các ô hiện có của dòng (bỏ ô gõ tay bản cũ)
    f.bang = boDongTrongCuoi(f.bang.map(r => Object.fromEntries(khoaDong.map(k => [k, typeof r[k] === 'string' ? r[k] : ''])) as unknown as DongThua))
    const khoaTv = Object.keys(tvTrong()) as (keyof ThanhVien)[]
    f.cq = f.cq.filter(t => t && typeof t === 'object')
      .map(t => Object.fromEntries(khoaTv.map(k => [k, typeof t[k] === 'string' ? t[k] : ''])) as unknown as ThanhVien)
    // nháp / đơn đã lưu (bản sửa tay, bản cũ) quá trần máy chủ nhận: bỏ dòng trống trước, vẫn quá thì cắt ở trần — không để form kẹt 422
    if (f.cq.length > SO_THANH_VIEN_TOI_DA) f.cq = f.cq.filter(tvCoChu).slice(0, SO_THANH_VIEN_TOI_DA)
    for (const m of ['dat_o', 'nn1', 'nnN'] as MaMau[]) {
      if (!Array.isArray(f.loai[m])) f.loai[m] = []
    }
    f.tb = { ...tbTrong(), ...Object.fromEntries(Object.entries(f.tb ?? {}).filter(([, v]) => typeof v === 'string')) }
    while (f.gt.length < 3) f.gt.push('')
    for (const k of Object.keys(tuDien)) delete tuDien[k]             // ô đã lưu là ô người đã chốt: không tự điền đè theo phân loại
    for (const k of Object.keys(daNap)) delete daNap[k]
    f.bang.forEach((r, i) => { daNap[i] = khoaThua(r.to, r.thua) })
    daNap.mot = khoaThua(f.to, f.thua)
  }

  // ---- bản nháp (14/11/2026): trang gọi luuNhap sau mỗi lần form đổi (chờ một nhịp); lần nạp đầu khôi phục nháp cùng địa bàn
  let coNhap = false                            // đã qua lần nạp đầu (khôi phục xong) — trước đó không ghi đè nháp bằng form trống
  /** Khôi phục nháp của địa bàn (khi form còn trống) → id phiên đơn của nháp ('' khi không có). */
  function khoiPhucNhap(diaBan: string): string {
    coNhap = true
    const b = docNhap(nguoi, diaBan, Date.now(), kho)
    if (!b || sua.value || daGo()) return ''
    apForm(b.form)
    f.bang = bangTrong(f.bang)
    tuyChon.baoNhap?.(b.luc)
    return b.don_id
  }
  /** Ghi nháp đơn mới đang gõ (đơn chưa gõ gì → xóa nháp); đơn đã lưu đang sửa → nháp sửa theo id đơn (18/11/2026; chưa sửa gì → xóa);
   *  chưa nạp xong: thôi. */
  function luuNhap() {
    if (!coNhap || !md.value) return
    if (sua.value) {
      if (!daGo()) xoaNhapSua(kho)
      else ghiNhapSua({ nguoi, dia_ban: md.value.dia_ban, id: sua.value.id, goc: gocNap, form: chupForm(), luc: Date.now() }, kho)
      return
    }
    if (!daGo()) { xoaNhap(kho); return }
    ghiNhap({ nguoi, dia_ban: md.value.dia_ban, form: chupForm(), don_id: don.id, luc: Date.now() }, kho)
  }

  // ---- form đã có thứ người dùng nhập chưa (12/11/2026)? Trang hỏi lại trước khi bỏ form: bấm đơn khác ở cột Theo ngày, Đơn mới, Thôi
  // sửa, rời trang. Đơn mới: có chữ ở ô người / thửa (không tính địa chỉ, giấy tờ, loại đất — máy điền sẵn) hoặc phiên đang có ảnh CCCD /
  // chữ ký (17/11/2026: xét ảnh của phiên, trước đó xét rev > 0 — phiên của bản web là đơn đang mở trên máy chủ, rev bắt đầu từ 1 nên
  // form trống cũng bị coi là đã gõ: bấm Đơn mới / bấm một đơn đã lưu luôn bị hỏi, form trống cũng ghi nháp). Đang sửa đơn đã lưu: form
  // hoặc ảnh của phiên khác lúc vừa nạp (dòng trống cuối bảng không tính).
  let gocSua = ''
  let gocNap = ''                                // bản gốc của đơn đã lưu đang sửa (giờ lưu | phiên bản) — khóa nháp sửa
  const chupSoSanh = () => JSON.stringify({ ...f, bang: boDongTrongCuoi(f.bang) }) + '|' + don.rev
  function daGo(): boolean {
    if (sua.value) return chupSoSanh() !== gocSua
    const goTay = (khoa: string, v: string) => (v === tuDien[khoa] ? '' : v)     // thời hạn / nguồn gốc máy điền sẵn không tính là đã gõ
    return [f.ho_ten, f.nam_sinh, f.cccd, f.dien_thoai, f.email, f.thua, f.to, f.dien_tich, f.dt_chung, f.thoi_diem, f.thoi_diem_ngay,
      goTay('th', f.thoi_han), goTay('ng', f.nguon_goc)]
      .some(v => v.trim() !== '') || f.bang.some(dongCoChu) || (f.chung_quyen && f.cq.some(tvCoChu))
      || Object.keys(don.tt?.anh ?? {}).length > 0
  }

  /** Nạp một đơn đã lưu vào form để sửa → true khi đã nạp. Máy chủ mở phiên đơn mới chép sẵn ảnh đã lưu (thành đơn đang mở của máy);
   *  họ tên / số CCCD của form là bản đã lưu — kết quả đọc thẻ của phiên không điền đè. Phản hồi về sau Đơn mới / đổi địa bàn / lần
   *  mở khác: bỏ. Lỗi máy chủ ném ra cho bên gọi báo. */
  async function moDaLuu(id: string): Promise<boolean> {
    const he = ++theHe
    const r = await goi.post<MoDaLuu>('/api/nhap-don/da-luu/mo', { id })
    if (he !== theHe) return false
    if (!r.form) throw new LoiApi(422, 'khong_co_form', CAU_KHONG_FORM)
    lanHoi++
    xoaNhap(kho)
    apForm(r.form)
    daDien = r.phien.cccd.so + '|' + r.phien.cccd.ho_ten
    daSoLai()
    Object.assign(don, { id: r.phien.id, rev: r.phien.rev, tt: r.phien })
    donNho = null                                              // như apPhien: phiên của đơn đang sửa không nhớ qua lần rời trang
    sua.value = { id: r.id, ma: r.ma, thon: r.thon, luu_luc: r.luu_luc, co_chu_ky: r.co_chu_ky !== false, ngay_don: r.ngay_don ?? '',
      ...(r.ma_khach ? { ma_khach: r.ma_khach, phien_ban: r.phien_ban } : {}),
      ...(r.tu_dien_thoai ? { tu_dien_thoai: true } : {}), ...(r.canh_bao?.length ? { canh_bao: r.canh_bao } : {}) }
    gocSua = chupSoSanh()
    // 18/11/2026: còn nháp sửa dở của đúng đơn này, đúng bản đã lưu (F5 / đóng nhầm tab giữa lúc sửa) → các ô về như lúc đó
    gocNap = `${r.luu_luc}|${r.phien_ban ?? ''}`
    const ns = docNhapSua(nguoi, md.value?.dia_ban ?? '', r.id, gocNap, Date.now(), kho)
    if (ns) {
      apForm(ns.form)
      tuyChon.baoNhapSua?.(ns.luc)
    } else xoaNhapSua(kho)
    return true
  }

  /** Bản chụp form đơn MỚI để Hoàn tác sau khi bỏ (trang gọi trước Đơn mới / mở đơn đã lưu). */
  function chupBo(): BanBo {
    return { form: chupForm(), don_id: don.id, da_dien: daDien, dien_chu: { ...dienChu } }
  }
  /** Hoàn tác lần bỏ đơn mới: form về như bản chụp, thôi sửa đơn đã lưu vừa mở, gắn lại phiên đơn cũ (ảnh CCCD / chữ ký vẫn ở máy chủ;
   *  phiên đã bị dọn thì máy chủ trả phiên mới). Lời gọi đang bay của đơn vừa mở bị bỏ (thế hệ mới). */
  function hoanTacBo(b: BanBo) {
    theHe++
    sua.value = null
    apForm(b.form)
    f.bang = bangTrong(f.bang)
    if (md.value?.dien_thoai || tuyChon.luonPhien?.()) {
      lanHoi++
      Object.assign(don, { id: b.don_id, rev: 0, tt: null })
      void moPhien(b.don_id)
    }
    daDien = b.da_dien                                       // kết quả đọc thẻ đã điền lúc trước không điền đè lần nữa
    Object.assign(dienChu, b.dien_chu)
  }

  function donMoi() {
    const d = md.value
    sua.value = null
    xoaNhap(kho)
    xoaNhapSua(kho)
    // điện thoại tự sang đơn mới; ảnh / chữ ký người trước không còn. 17/11/2026: cả khi trang luôn giữ phiên (bản web, dien_thoai
    // false): trước đó Đơn mới / Thôi sửa giữ nguyên phiên, ảnh của đơn trước dính sang đơn sau
    if (d?.dien_thoai || tuyChon.luonPhien?.()) { boPhien(); void moPhien('') }
    Object.assign(f, { ho_ten: '', nam_sinh: '', cccd: '', dien_thoai: '', email: '', thua: '', to: '', dien_tich: '', dt_chung: '',
      thoi_diem: '', thoi_diem_ngay: '', thoi_han: '', nguon_goc: '', chung_quyen: false, cq: [] })
    f.gt = ['CCCD', '', '']
    f.tb = tbTrong()
    f.loai = d ? macDinhLoai(d) : { dat_o: [], nn1: [], nnN: [] }
    f.bang = bangTrong()
    for (const k of Object.keys(tuDien)) delete tuDien[k]
    for (const k of Object.keys(daNap)) delete daNap[k]
    dienDiaChiMacDinh()                                      // hai ô địa chỉ giữ như cũ (ND-21); ô còn trống nhận địa chỉ thôn đang chọn
    tuDienMacDinh()
  }

  return { md, baoDoi, loiNap, f, giay, loaiGhep, duLieu, html, tenFile, loiMau, loiXem, napMacDinh, xemTruoc, chuanBiIn, donMoi, don,
    moPhien, hoiPhien, phanLoai, dauThua, traThua, sua, chupForm, moDaLuu, diaChiMacDinh, dienDiaChiDong, themDong, chenDong, xoaDong, daGo,
    canSoLai, daSoLai, luuNhap, chupBo, hoanTacBo, batChungQuyen, sapBang, sapKhiLuu }
}
