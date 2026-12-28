// Trang Tiếp nhận trên máy chủ trung tâm (TiepNhanTrungTam.vue): kiểu dữ liệu của /api/v1/…/tiep-nhan (trung_tam/routers/
// tiep_nhan.py — docs/may-chu-trung-tam.md mục 5m) và phần tính thuần (nhãn ngày, dấu hàng, câu khối Chuyển) để Vitest thử không cần
// máy chủ. Dấu và câu theo đúng chữ trang Tiếp nhận trên máy (tiep_nhan.dau_hieu, kiem_lo) để người kiểm không phải học lại.
import { trungTam } from '../../api/trung-tam'
import { chu, type KhoaChu } from '../../ngon-ngu'
import type { TrangAnh } from '../chung/ImageViewer.vue'

export interface TrangTt {
  id: number; loai: 'GCN' | 'GT'; stt: number; rong: number; cao: number; xoay: number; canh_bao: string[]
  /** Chỉnh 4 góc: góc theo ảnh gốc (goc) và theo ảnh đang hiện (goc_hien) — null khi chưa nắn. */
  goc?: [number, number][] | null; goc_hien?: [number, number][] | null
}
export interface KiemTt { muc: 'loi' | 'kiem' | 'canh_bao'; cau: string }
export interface HoSoTt {
  id: number; ngay: string; thon: string; ma: string | null; can_kiem: boolean; ly_do_kiem: string; ma_nguon: string
  trang_thai: string; ten_trang_thai: string; rev: number; mo_lai: boolean; thieu: string; so_trang: { GCN: number; GT: number }
  trang: TrangTt[]; thiet_bi: { ten: string }; gio: string
  chuyen: { ly_do?: string; viec_id?: number; don_anh?: string; thu_hoi?: { phien: { phien: string; so_dong: number }[] } } | null
  /** Mã máy chủ đọc từ bìa (RapidOCR) + các ứng viên — gợi ý cho người kiểm khi cần kiểm. */
  ma_goi_y?: string | null; ma_ung_vien?: string[]
  kiem?: KiemTt[]; muc?: '' | 'loi' | 'kiem' | 'canh_bao'; cua_toi?: boolean
  /** Hủy / Thu hồi được không — chỉ người gửi + quản trị viên (24/11/2026: cùng địa bàn sửa hồ sơ của nhau, không xóa). */
  xoa_duoc?: boolean
  /** Hồ sơ đang chụp vừa nhận trang trong 2 phút — điện thoại có thể còn gửi tiếp, chưa chuyển (bỏ bước Hoàn tất 20/11/2026). */
  dang_nhan?: boolean
  /** Tên người gửi hồ sơ (24/11/2026 — cùng địa bàn xem hồ sơ của nhau; trước đó chỉ quản trị viên nhận). */
  nguoi_lam?: string
}
export interface DsTt {
  hom_nay: string; ngay: string; cac_ngay: { ngay: string; so: number }[]; ho_so: HoSoTt[]
  kiem: { dat: number; kiem: number; canh_bao: number; loi: number }; chuyen_ngay: number; chuyen_khi_tich: number
  tong: { ho_so: number; trang: number; dang_chup: number }; thon: string[]; su_kien_id: number
  /** Thấy hồ sơ của mọi người ở địa bàn (máy chủ từ 24/11/2026 luôn true); nguoi_lam = những người có hồ sơ + số của ngày đang xem. */
  xem_tat_ca?: boolean; nguoi_lam?: { id: number; ten: string; so: number }[]
}
export interface KetQuaChuyen { ket_qua: { id: number; ma: string; thon: string; ket_qua: string; ghi_chu: string }[]; viec: { id: number; thon: string; so_ho_so: number }[] }

export const CHO = ['cho_chuyen', 'trung', 'loi_chuyen']

/** '2026-11-15' → '15.11.26' (như cột Theo ngày của trang trên máy). */
export function nhanNgay(iso: string): string {
  const [y, m, d] = iso.split('-')
  return y && m && d ? `${d}.${m}.${y.slice(2)}` : iso
}

/** Chữ ở chỗ mã của hàng: mã thật, hoặc lý do chưa có mã. */
export function maHien(h: HoSoTt): string {
  if (h.ma) return h.ma
  if (h.trang_thai === 'dang_chup' && !h.so_trang.GCN) return chu('tn.cho_gcn')
  return chu('tn.chua_co_ma_hang')
}

const KHOA_THIEU_TRANG: Record<string, KhoaChu> = {
  'thiếu GCN': 'tn.thieu_gcn', 'GCN mới 1 trang': 'tn.gcn_mot_trang',
  'thiếu GT': 'tn.thieu_gt', 'GT lẻ mặt': 'tn.gt_le_mat',
}
/** Nhãn thiếu trang máy chủ dựng (`thieu` của hồ sơ tiếp nhận — kho_tam.thieu + Rust parity, 4 mẫu nối ' · ')
 *  theo ngôn ngữ (#1046 đợt 102): mẫu đã biết qua khóa tn.*, phần lạ giữ nguyên văn. */
export function nhanThieuTrang(v: string): string {
  return v.split(' · ').map(p => (KHOA_THIEU_TRANG[p] ? chu(KHOA_THIEU_TRANG[p]!) : p)).join(' · ')
}

/** Dấu đầu hàng: biểu tượng + màu + lời nhắc (như StatusBadge của Bá Nin Quét / tiep_nhan.dau_hieu). */
export function dauHoSo(h: HoSoTt): { bieu_tuong: string; mau: string; chu: string } {
  if (h.trang_thai === 'huy') return { bieu_tuong: 'block', mau: 'text-muted', chu: chu('tn.dau_huy') }
  if (h.trang_thai === 'da_chuyen') return { bieu_tuong: 'done_all', mau: 'text-muted', chu: chu('tn.dau_da_chuyen') }
  if (h.trang_thai === 'trung') return { bieu_tuong: 'content_copy', mau: 'text-warning', chu: chu('tn.dau_trung') }
  if (h.dang_nhan) return { bieu_tuong: 'photo_camera', mau: 'text-muted', chu: chu('tn.dau_dang_nhan') }
  if (h.muc === 'loi') return { bieu_tuong: 'error', mau: 'text-error', chu: chu('tn.dau_loi') }
  if (h.muc === 'kiem') return { bieu_tuong: 'help', mau: 'text-warning', chu: chu('tn.dau_kiem') }
  if (h.muc === 'canh_bao') return { bieu_tuong: 'warning', mau: 'text-warning', chu: chu('tn.dau_canh_bao') }
  return { bieu_tuong: 'check_circle', mau: 'text-success', chu: chu('tn.dau_cho') }
}

// ---- nút lọc trên danh sách hồ sơ (20/11/2026, kế hoạch UI/UX trang Tiếp nhận: dòng "Đang chụp · Kiểm: … đạt · … cảnh báo …" thành nút
// bấm lọc). Nhóm theo đúng thứ tự dấu đầu hàng (dauHoSo) để nút và dấu luôn khớp nhau. Bỏ nhóm Đang chụp (20/11/2026, người dùng: "bỏ
// cái trạng thái đang chụp đi … chụp xong kiểm tra không vấn đề là xong rồi"): hồ sơ chưa Hoàn tất vào nhóm theo kiểm lô như hồ sơ đã
// Hoàn tất; chỉ hồ sơ vừa nhận ảnh trong 2 phút ở nhóm Đang nhận ảnh.
export type NhomHs = 'dang_nhan' | 'kiem' | 'loi' | 'canh_bao' | 'cho' | 'trung' | 'da_chuyen' | 'huy'
export const TEN_NHOM: Record<NhomHs, KhoaChu> = {
  dang_nhan: 'tn.nhom_dang_nhan', kiem: 'tn.nhom_kiem', loi: 'tn.nhom_loi', canh_bao: 'tn.nhom_canh_bao', cho: 'tn.nhom_cho', trung: 'tn.nhom_trung',
  da_chuyen: 'tn.nhom_da_chuyen', huy: 'tn.nhom_huy',
}
const THU_TU_NHOM: NhomHs[] = ['dang_nhan', 'kiem', 'loi', 'canh_bao', 'cho', 'trung', 'da_chuyen', 'huy']
/** Nhóm của một hồ sơ cho nút lọc. */
export function nhomHoSo(h: HoSoTt): NhomHs {
  if (h.trang_thai === 'huy') return 'huy'
  if (h.trang_thai === 'da_chuyen') return 'da_chuyen'
  if (h.trang_thai === 'trung') return 'trung'
  if (h.dang_nhan) return 'dang_nhan'
  if (h.muc === 'loi' || h.muc === 'kiem' || h.muc === 'canh_bao') return h.muc
  return 'cho'
}
/** Các nút lọc: nhóm có ít nhất một hồ sơ, theo thứ tự cố định, kèm số. */
export function demNhom(ds: readonly HoSoTt[]): { nhom: NhomHs; ten: string; so: number }[] {
  const dem = new Map<NhomHs, number>()
  for (const h of ds) dem.set(nhomHoSo(h), (dem.get(nhomHoSo(h)) ?? 0) + 1)
  return THU_TU_NHOM.filter(n => dem.get(n)).map(n => ({ nhom: n, ten: chu(TEN_NHOM[n]), so: dem.get(n)! }))
}
/** Danh sách hồ sơ của ngày đang hiện. Không lọc: hồ sơ Trùng mã gom vào thư mục Trùng ở đầu cột (22/11/2026, người dùng: "để vào 1 folder
 *  trùng đi") — `trung` là ruột thư mục, chỉ vào `hien` (↑ ↓, Enter đi theo) khi thư mục mở. Đang lọc một nhóm: không có thư mục. */
export function danhSachHien(ds: readonly HoSoTt[], loc: NhomHs | '', moTrung: boolean): { trung: HoSoTt[]; hien: HoSoTt[] } {
  if (loc) return { trung: [], hien: ds.filter(h => nhomHoSo(h) === loc) }
  const trung = ds.filter(h => nhomHoSo(h) === 'trung')
  return { trung, hien: [...(moTrung ? trung : []), ...ds.filter(h => nhomHoSo(h) !== 'trung')] }
}

/** Số trang lạ (tô cam, trừ hồ sơ đang nhận ảnh): GCN khác 2 trang; GT 0 trang hoặc lẻ. */
export function trangLa(h: HoSoTt): { gcn: boolean; gt: boolean } {
  if (h.dang_nhan) return { gcn: false, gt: false }
  return { gcn: h.so_trang.GCN !== 2, gt: h.so_trang.GT === 0 || h.so_trang.GT % 2 === 1 }
}

/** Địa chỉ ảnh một trang (GET …/trang/{id}/anh, máy chủ dựng JPEG đã nắn + xoay). Máy chủ cho trình duyệt nhớ ảnh một ngày theo địa chỉ,
 *  nên địa chỉ mang phiên bản `v` = độ xoay + góc nắn (19/11/2026 — trước đó Xoay trái / phải, Chỉnh 4 góc, Lấy lại ảnh gốc đã lưu ở
 *  máy chủ mà ảnh vẫn hiện bản cũ trong bộ nhớ trình duyệt, trông như nút không chạy). chuaNan: ảnh chưa nắn cho khung Chỉnh 4 góc. */
export function duongAnhTrang(hoSoId: number, t: TrangTt, canh: number, chuaNan = false): string {
  const v = `${t.xoay}${chuaNan || !t.goc ? '' : `_${t.goc.flat().join('_')}`}`
  return `/api/v1/tiep-nhan/${hoSoId}/trang/${t.id}/anh?canh=${canh}${chuaNan ? '&nan=false' : ''}&v=${encodeURIComponent(v)}`
}

/** Chữ nhỏ dưới mã ở danh sách hồ sơ: thôn · giờ, thêm người gửi khi quản trị viên xem mọi người (đang lọc một người thì thôi). */
export function nhanPhuHoSo(h: HoSoTt, dangLocNguoi: boolean): string {
  return [h.thon, h.gio, dangLocNguoi ? '' : h.nguoi_lam ?? ''].filter(Boolean).join(' · ')
}

/** Khóa ảnh một trang đã tải: theo trang + góc xoay + góc nắn; `chuaNan` = ảnh chưa nắn cho khung Chỉnh 4 góc. */
export function khoaAnh(t: TrangTt, chuaNan = false): string {
  return `${t.id}:${t.xoay}:${chuaNan ? 'goc' : JSON.stringify(t.goc ?? null)}`
}

/** Trang cho khung ảnh components/chung/ImageViewer.vue (19/11/2026, như Rà soát OCR — nút "GCN · n trang" / "GT (thẻ) · n trang" của
 *  khung lấy từ `kind`). `anh` / `co`: URL blob và cỡ thật (đã xoay / nắn) của ảnh đã tải, theo khoaAnh. Ảnh chưa về: url rỗng, k riêng
 *  (ảnh về thì k đổi → khung vừa lại), cỡ gốc máy chủ ghi (đổi chiều khi xoay 90° / 270°). */
export function trangChoKhung(trang: readonly TrangTt[], anh: Record<string, string>, co: Record<string, [number, number]>): TrangAnh[] {
  return trang.map(t => {
    const khoa = khoaAnh(t), url = anh[khoa]
    const [w, h] = co[khoa] ?? (Math.abs(t.xoay) % 180 ? [t.cao, t.rong] : [t.rong, t.cao])
    return { k: url ? khoa : `${t.id}:dang-tai`, kind: t.loai.toLowerCase(), label: `${t.loai} ${t.stt}/${trang.filter(x => x.loai === t.loai).length}`,
      w: w || 1000, h: h || 1400, text: '', text_focus: '', url: url ?? '' }
  })
}

/** Câu dưới nút Chuyển: vì sao khóa, hoặc sẽ chuyển bao nhiêu. */
export function cauChuyen(ds: DsTt, tich: boolean): { duoc: number; cau: string } {
  const cho = ds.ho_so.filter(h => (CHO.includes(h.trang_thai) || h.trang_thai === 'dang_chup') && !h.dang_nhan).length
  const duoc = tich ? ds.chuyen_khi_tich : ds.chuyen_ngay
  const dangNhan = ds.tong.dang_chup
  const them = dangNhan ? chu('tn.chuyen_dang_nhan', { so: dangNhan }) : ''
  if (!cho) return { duoc: 0, cau: chu('tn.chuyen_chua_co') + them }
  if (!duoc) {
    return { duoc: 0, cau: ds.kiem.kiem && !tich
      ? chu('tn.chuyen_con_kiem', { so: ds.kiem.kiem }) + them
      : chu('tn.chuyen_deu_loi') + them }
  }
  const de = cho - duoc
  return { duoc, cau: chu('tn.chuyen_so', { so: duoc }) + (de ? chu('tn.chuyen_de_lai', { so: de }) : '.') + them }
}

/** Nhãn kết quả chuyển của một hồ sơ. */
export function nhanKetQua(kq: string): string {
  return kq === 'da_chuyen' ? chu('tn.kq_da_chuyen') : kq === 'trung' ? chu('tn.kq_trung') : chu('tn.kq_loi')
}

/** GET /api/v1/dia-ban/{id}/tripod (trung_tam/routers/tripod.py) — điện thoại tripod của chính tài khoản này. */
export interface TripodTt { san_sang: boolean; thiet_bi: { id: number; ten: string } | null; anh: { rong?: number; cao?: number; kieu?: string }; dang_chup: boolean }
/** Đọc trạng thái đó cho vòng hỏi 4 giây một lần của trang Tiếp nhận / Nhập đơn: lượt hỏi kế là lần thử lại, nên tắt thử lại của lớp
 *  gọi chung (thử lại chồng thử lại làm dồn yêu cầu khi máy chủ bận). */
export const docTripodTt = (diaBanId: number) => trungTam.get<TripodTt>(`/api/v1/dia-ban/${diaBanId}/tripod`, undefined, { thuLai: false })

/** Điện thoại tripod sẵn sàng theo khuôn components/tiep_nhan/tripod.ts (nhanTripod, cauDaChup) — chưa sẵn sàng → null. */
export function tripodTuMayChu(d: TripodTt | null | undefined): { san_sang: boolean; ten: string; rong: number; cao: number; kieu: string } | null {
  if (!d?.san_sang) return null
  return { san_sang: true, ten: d.thiet_bi?.ten ?? '', rong: d.anh.rong ?? 0, cao: d.anh.cao ?? 0, kieu: d.anh.kieu ?? 'khung' }
}

/** Mã máy chủ đọc từ bìa để người kiểm bấm chọn (chỉ khi hồ sơ cần kiểm): mã gợi ý rồi các ứng viên, không trùng, bỏ mã đang có. */
export function goiYMa(h: HoSoTt): string[] {
  if (!h.can_kiem) return []
  return [...new Set([h.ma_goi_y, ...(h.ma_ung_vien ?? [])].filter((x): x is string => !!x && x !== h.ma))]
}

// ---- phím tắt (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn" → làm cả ba đợt)
/** Hồ sơ đứng trên (−1) / dưới (1) hồ sơ `id` trong danh sách đang hiện; chưa chọn → hồ sơ đầu; hết danh sách → null. */
export function hoSoBen(ds: readonly HoSoTt[], id: number | null, huong: 1 | -1): HoSoTt | null {
  const i = ds.findIndex(h => h.id === id)
  if (i < 0) return ds[0] ?? null
  return ds[i + huong] ?? null
}

/** Hồ sơ còn phải gõ mã: chưa chuyển / chưa hủy, đã có trang GCN, chưa có mã hoặc máy đọc chưa chắc (cần kiểm mã). */
export const conThieuMa = (h: HoSoTt): boolean =>
  !['da_chuyen', 'huy'].includes(h.trang_thai) && h.so_trang.GCN > 0 && (!h.ma || h.muc === 'kiem' || h.can_kiem)

/** Sau khi lưu mã của hồ sơ `id`: hồ sơ kế tiếp còn thiếu mã — tìm xuống dưới hồ sơ đó rồi vòng lên đầu danh sách; không còn → null. */
export function hoSoThieuMaKe(ds: readonly HoSoTt[], id: number): HoSoTt | null {
  const i = ds.findIndex(h => h.id === id)
  const thu = [...ds.slice(i + 1), ...ds.slice(0, Math.max(0, i))]
  return thu.find(h => h.id !== id && conThieuMa(h)) ?? null
}

/** Phần tử tự dùng phím mũi tên / chữ (ô gõ, ô chọn, danh sách xổ, menu, hộp thoại): phím của trang không nhận khi con trỏ ở đó. Trừ danh
 *  sách hồ sơ của cột trái (UListbox lớp `dl-listbox`, 29/11/2026): ← → R vẫn của trang như khi hàng còn là nút; ↑ ↓ danh sách đã nhận
 *  (defaultPrevented) — trang chọn hồ sơ trên / dưới ở keydown của danh sách. */
const DANG_GO = 'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="combobox"], [role="listbox"]:not(.dl-listbox), '
  + '[role="slider"], [role="radiogroup"], [role="menu"], [role="dialog"], [role="alertdialog"], [aria-haspopup="menu"]'
export type PhimTn = '' | 'tren' | 'duoi' | 'trang_truoc' | 'trang_sau' | 'xoay_phai' | 'xoay_trai'
/** Phím tắt của trang Tiếp nhận khi KHÔNG đang gõ trong ô và không có hộp thoại: ↑ ↓ hồ sơ trên / dưới, ← → trang trước / sau của hồ sơ,
 *  R xoay phải, Shift + R xoay trái. Kèm Ctrl / ⌘ / Alt, phím đã có nơi xử lý → ''. */
export function phimTiepNhan(e: Pick<KeyboardEvent, 'key' | 'shiftKey' | 'ctrlKey' | 'metaKey' | 'altKey' | 'defaultPrevented' | 'target'>,
  coHopThoai = false): PhimTn {
  if (coHopThoai || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return ''
  const t = e.target as Element | null
  if (t && typeof t.closest === 'function' && t.closest(DANG_GO)) return ''
  if (e.key === 'r' || e.key === 'R') return e.shiftKey ? 'xoay_trai' : 'xoay_phai'
  if (e.shiftKey) return ''
  return ({ ArrowUp: 'tren', ArrowDown: 'duoi', ArrowLeft: 'trang_truoc', ArrowRight: 'trang_sau' } as Record<string, PhimTn>)[e.key] ?? ''
}

/** Câu sau khi thu hồi hồ sơ đã chuyển. */
export function cauThuHoi(h: HoSoTt | null | undefined): string {
  const ph = h?.chuyen?.thu_hoi?.phien ?? []
  if (!ph.length) return chu('tn.thu_hoi_xong')
  return chu('tn.thu_hoi_dong', { so: ph.reduce((n, p) => n + p.so_dong, 0) })
}
