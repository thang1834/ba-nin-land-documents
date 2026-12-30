// Trang Điện thoại của bản web (TrangChup.vue): điện thoại quét mã QR Ghép điện thoại bằng camera thường → /lam-viec/chup?ghep=<mã>
// (trung_tam/routers/dang_nhap.py). Trang không có vỏ (App.vue rẽ sang đây): đổi mã lấy phiên của cùng người rồi làm việc như app Bá Nin
// Quét, chia năm mục: Hồ sơ (chụp GCN / GT cho trang Tiếp nhận — 19/11/2026, iPhone chưa có app), CCCD + ký vào đơn đang mở của trang
// Nhập đơn (18/11/2026), Chỉ in CCCD không cần đơn (30/12/2026, #1767), Ký bù đơn đã lưu, Tripod (máy tính bấm chụp). Mã của trang Tiếp nhận mở ở mục Hồ sơ (?muc=ho_so), của trang
// Nhập đơn ở mục CCCD + ký.
// Phần thuần để Vitest thử: nhận trang, đọc mã / mục trên địa chỉ, nhãn trạng thái từng ảnh, dòng tóm tắt hồ sơ, toạ độ ký khi khung
// quay 90°, co giãn nét.
import { GOC_WEB } from '../../api/web'
import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanThieuTrang, type HoSoTt, type TrangTt } from '../tiep_nhan/trung-tam'
import { DAY_NET_KY_TOI_DA, DAY_NET_KY_TOI_THIEU, MAU_SO_CAO_NET_KY } from '../../kich-thuoc'

export type MucChup = 'ho_so' | 'don' | 'chi_in' | 'ky_bu' | 'tripod'
export const KHOA_MUC_CHUP = 'banin_chup_muc'
export const KHOA_THON_CHUP = 'banin_chup_thon'
export const CAC_MUC: { value: MucChup; label: KhoaChu }[] = [
  { value: 'ho_so', label: 'chup.muc_ho_so' }, { value: 'don', label: 'chup.muc_cccd_ky' },
  { value: 'chi_in', label: 'chup.muc_chi_in' },
  { value: 'ky_bu', label: 'chup.muc_ky_bu' }, { value: 'tripod', label: 'chup.muc_tripod' },
]
/** Nhãn năm mục theo ngôn ngữ giao diện (#1046) — gọi trong computed để đổi ngôn ngữ vẽ lại ngay. */
export const cacMucChup = (): { value: MucChup; label: string }[] => CAC_MUC.map(m => ({ value: m.value, label: chu(m.label) }))

/** Mục mở sẵn ghi trên địa chỉ (?muc=…) — mục lạ / không có → null. */
export function mucTuUrl(tim: string): MucChup | null {
  const m = new URLSearchParams(tim).get('muc') ?? ''
  return CAC_MUC.some(x => x.value === m) ? (m as MucChup) : null
}

// ------------------------------------------------------------------------------------------------ mục Hồ sơ (Tiếp nhận)
/** Trang của một nhóm (GCN / GT) theo thứ tự. */
export function trangNhom(h: HoSoTt | null, loai: 'GCN' | 'GT'): TrangTt[] {
  return (h?.trang ?? []).filter(t => t.loai === loai).sort((a, b) => a.stt - b.stt)
}

/** Dòng phụ của một hồ sơ trong danh sách: thôn · số trang · trạng thái (· thiếu gì). */
const KHOA_TT_HO_SO: Record<string, KhoaChu> = { da_chuyen: 'chup.tt_da_chuyen', huy: 'chup.tt_huy', trung: 'chup.tt_trung', loi_chuyen: 'chup.tt_loi_chuyen' }

/** Nhãn trạng thái hồ sơ theo ngôn ngữ (#1046 đợt 66): mã đã biết qua khóa chup.tt_*, mã lạ giữ tên máy chủ trả. */
export function nhanTrangThaiHoSo(h: Pick<HoSoTt, 'trang_thai' | 'ten_trang_thai'>): string {
  return KHOA_TT_HO_SO[h.trang_thai] ? chu(KHOA_TT_HO_SO[h.trang_thai]!) : h.ten_trang_thai
}
export function dongHoSo(h: Pick<HoSoTt, 'thon' | 'so_trang' | 'trang_thai' | 'ten_trang_thai' | 'thieu'>): string {
  // bỏ chữ Đang chụp (20/11/2026 — bỏ bước Hoàn tất): chỉ ghi trạng thái khi hồ sơ đã chuyển / hủy / trùng / lỗi chuyển;
  // nhãn theo mã trạng thái qua khóa chup.tt_* (#1046), mã lạ giữ tên máy chủ trả
  const tt = h.trang_thai === 'dang_chup' || h.trang_thai === 'cho_chuyen' ? ''
    : nhanTrangThaiHoSo(h)
  const phan = [h.thon, `GCN ${h.so_trang.GCN} · GT ${h.so_trang.GT}`, tt]
  if (h.thieu) phan.push(nhanThieuTrang(h.thieu))
  return phan.filter(Boolean).join(' · ')
}

/** Khóa ảnh xem trước của một trang: đổi khi trang được xoay / nắn lại ở máy tính → tải lại ảnh. */
export const khoaAnh = (t: TrangTt): string => `${t.id}:${t.xoay}:${JSON.stringify(t.goc ?? null)}`

/** Câu trên thanh gửi ảnh khi chọn nhiều ảnh một lượt; `cat`: đang cắt ảnh trên máy trước khi gửi (cat_anh/gui_anh.ts). */
export function cauDangGui(xong: number, tong: number, cat = false): string {
  const so = Math.min(xong + 1, tong)
  if (tong > 1) return chu(cat ? 'chup.dang_cat_anh_so' : 'chup.dang_gui_anh_so', { so, tong })
  return chu(cat ? 'chup.dang_cat_anh' : 'chup.dang_gui_anh')
}

// ------------------------------------------------------------------------------------------------ mục Tripod
/** Khung hình lớn nhất mà camera trả (video) — chụp ở cỡ thật của luồng, không theo cỡ hiện trên màn hình. */
export function coKhung(v: { videoWidth: number; videoHeight: number }): { rong: number; cao: number } | null {
  return v.videoWidth > 0 && v.videoHeight > 0 ? { rong: v.videoWidth, cao: v.videoHeight } : null
}

export type LoaiAnh = 'truoc' | 'sau' | 'chu_ky'
export const KHOA_DIA_BAN_CHUP = 'banin_chup_dia_ban'
export const tenLoai = (loai: LoaiAnh): string => chu(loai === 'truoc' ? 'chup.mat_truoc' : loai === 'sau' ? 'chup.mat_sau' : 'chup.chu_ky')

/** Đơn đang mở trên máy chủ: GET /api/v1/dia-ban/{id}/don-mo ({id: null} khi không có) hoặc trả lời của POST …/nhap-don/anh (id chuỗi). */
export interface DonMoDt {
  id: number | null
  rev?: number
  anh?: Partial<Record<LoaiAnh, { cat: boolean; canh_bao?: string[]; cho?: boolean }>>
  cccd?: { so?: string; ho_ten?: string }
}

/** Trang đang mở là trang Chụp (dưới /lam-viec/ của máy chủ trung tâm). */
export function laTrangChup(duong = typeof location === 'undefined' ? '' : location.pathname): boolean {
  return duong.replace(/\/+$/, '') === `${GOC_WEB}chup`
}

/** Bật viewport-fit=cover trên thẻ meta viewport trong lúc trang Chụp mở (trang phủ cả vùng tai thỏ / vạch Home rồi tự đệm bằng
 *  env(safe-area-inset-*)); trả hàm đưa thẻ về giá trị cũ. Chỉ trang Chụp bật — các trang còn lại để trình duyệt tự chừa vùng an toàn. */
export function batPhuVungAnToan(taiLieu: Document = document): () => void {
  const the = taiLieu.querySelector<HTMLMetaElement>('meta[name="viewport"]')
  const cu = the?.getAttribute('content') ?? ''
  if (!the || /viewport-fit\s*=/.test(cu)) return () => {}
  the.setAttribute('content', cu ? `${cu}, viewport-fit=cover` : 'viewport-fit=cover')
  return () => the.setAttribute('content', cu)
}

/** Mã ghép trên địa chỉ (?ghep=…) — cùng khuôn mã máy chủ phát (secrets.token_urlsafe); không có / lạ → null. */
export function maGhepTuUrl(tim: string): string | null {
  const ma = new URLSearchParams(tim).get('ghep')?.trim() ?? ''
  return /^[A-Za-z0-9_-]{20,100}$/.test(ma) ? ma : null
}

/** Trả lời của máy chủ → DonMoDt (id chuỗi của nhap-don/anh thành số). */
export function chuanDon(r: { id: number | string | null } & Omit<DonMoDt, 'id'>): DonMoDt {
  return { ...r, id: r.id === null || r.id === '' ? null : Number(r.id) }
}

const KHOA_CB_ANH_THE: Record<string, KhoaChu> = {
  'ảnh mờ': 'chup.cb_anh_mo', 'lóa đèn trên thẻ': 'chup.cb_loa_den',
  'thẻ nhỏ quá, đưa máy lại gần': 'chup.cb_the_nho', 'thẻ chạm mép ảnh, chụp lùi ra': 'chup.cb_cham_mep',
  'ảnh tối': 'chup.cb_anh_toi',
  'Ảnh đã lưu của đơn không mở được — chọn lại ảnh.': 'chup.cb_anh_luu_hong',
}
/** Cảnh báo ảnh thẻ CCCD máy chủ dựng (cccd.danh_gia + ảnh đã lưu hỏng của nhap_don.py) theo ngôn ngữ (#1046 đợt 101):
 *  sáu mẫu đã biết qua khóa chup.cb_*, câu lạ hiện nguyên văn. */
export function nhanCanhBaoAnhThe(v: string): string {
  return KHOA_CB_ANH_THE[v] ? chu(KHOA_CB_ANH_THE[v]!) : v
}

/** Nhãn lệnh tripod máy chủ dựng (routers/tripod.py _ra_lenh — #1046 đợt 127): CCCD mặt trước/sau,
 *  mã hồ sơ · GCN/GT trang N, chụp lại trang; mã hồ sơ giữ nguyên, nhãn lạ hiện nguyên văn. */
export function nhanLenhTripod(v: string): string {
  if (v === 'CCCD mặt trước') return chu('chup.lenh_cccd_truoc')
  if (v === 'CCCD mặt sau') return chu('chup.lenh_cccd_sau')
  let m = v.match(/^(.+) · chụp lại (GCN|GT) trang (\d+)$/)
  if (m) return chu('chup.lenh_chup_lai', { ma: m[1] === 'Hồ sơ chưa có mã' ? chu('chup.lenh_ho_so_chua_ma') : m[1]!, loai: m[2]!, n: m[3]! })
  m = v.match(/^(.+) · (GCN|GT) trang (\d+)$/)
  if (m) return chu('chup.lenh_trang', { ma: m[1] === 'Hồ sơ chưa có mã' ? chu('chup.lenh_ho_so_chua_ma') : m[1]!, loai: m[2]!, n: m[3]! })
  return v
}

export interface TrangThaiMuc { co: boolean; mau: 'neutral' | 'success' | 'warning'; nhan: string; canhBao: string[] }
/** Nhãn của một ảnh: chưa có / đã cắt thẻ / cần chụp lại (lời nhắc của máy chủ) / đã ký. */
export function trangThaiMuc(don: DonMoDt | null, loai: LoaiAnh): TrangThaiMuc {
  const a = don?.anh?.[loai]
  if (!a) return { co: false, mau: 'neutral', nhan: chu('chup.chua_co'), canhBao: [] }
  const canhBao = (a.canh_bao ?? []).map(nhanCanhBaoAnhThe)
  if (loai === 'chu_ky') return { co: true, mau: canhBao.length ? 'warning' : 'success', nhan: chu('chup.da_ky'), canhBao }
  if (a.cat && !canhBao.length) return { co: true, mau: 'success', nhan: chu('chup.da_cat_the'), canhBao }
  return { co: true, mau: 'warning', nhan: a.cat ? chu('chup.da_cat_the') : chu('chup.chua_cat_the'), canhBao }
}

/** Câu báo sau khi gửi một ảnh. */
export function cauDaGui(don: DonMoDt, loai: LoaiAnh): { cau: string; muc: 'success' | 'warning' } {
  const t = trangThaiMuc(don, loai)
  if (loai === 'chu_ky') return { cau: chu('chup.da_gui_chu_ky'), muc: t.mau === 'warning' ? 'warning' : 'success' }
  return t.mau === 'success' ? { cau: chu('chup.loai_da_cat', { loai: tenLoai(loai) }), muc: 'success' }
    : { cau: t.canhBao[0] ?? chu('chup.loai_chua_cat', { loai: tenLoai(loai) }), muc: 'warning' }
}

// ------------------------------------------------------------------------------------------------ khung ký toàn màn hình
export type Diem = [number, number]
export interface Net { r: number; d: Diem[] }

/** Chạm trên màn hình → điểm ảnh của canvas (rong × cao). Khung đang quay 90° (điện thoại cầm dọc): trục ngang của canvas chạy dọc màn
 *  hình từ trên xuống, gốc ở góc trên phải của hình chữ nhật bao. */
export function diemKy(x: number, y: number, hop: { left: number; top: number; right: number; width: number; height: number },
  xoay: boolean, rong: number, cao: number): Diem {
  const u = xoay ? (y - hop.top) / (hop.height || 1) : (x - hop.left) / (hop.width || 1)
  const v = xoay ? (hop.right - x) / (hop.width || 1) : (y - hop.top) / (hop.height || 1)
  return [Math.round(u * rong * 10) / 10, Math.round(v * cao * 10) / 10]
}

/** Khung đổi cỡ (xoay máy, thanh địa chỉ ẩn / hiện): nét đã ký co giãn đều vừa khung mới, ở giữa — không méo, không mất nét. */
export function coGianNet(cac: Net[], cu: [number, number], moi: [number, number]): Net[] {
  if (!cu[0] || !cu[1]) return cac
  const k = Math.min(moi[0] / cu[0], moi[1] / cu[1])
  const dx = (moi[0] - cu[0] * k) / 2, dy = (moi[1] - cu[1] * k) / 2
  return cac.map(n => ({ r: n.r * k, d: n.d.map(([x, y]) => [x * k + dx, y * k + dy] as Diem) }))
}

/** Bề dày nét theo cao khung (điểm ảnh CSS) × tỉ lệ điểm ảnh — khung lớn nét dày hơn đôi chút. */
export function doDayNet(caoCss: number, tiLe: number): number {
  return Math.min(DAY_NET_KY_TOI_DA, Math.max(DAY_NET_KY_TOI_THIEU, caoCss / MAU_SO_CAO_NET_KY)) * tiLe
}
