// Đơn đã lưu theo ngày của trang Nhập đơn (11/11/2026): kiểu dữ liệu GET /api/nhap-don/da-luu + nhãn một dòng. Tách khỏi DonDaLuu.vue
// để test không cần Nuxt UI.
import type { HoSoDdk } from './ho-so-ddk'

/** Một đơn đã Lưu vào hồ sơ (máy chủ: nhap_don._dong_da_luu). to / thua: thửa đầu của đơn; ngay / nhan_ngay chỉ có ở kết quả tìm;
 * khop / khong_khop: số thửa có / không có trong danh sách phân loại Bước 1 (địa bàn chưa có Bước 1 → null). */
export interface DongDaLuu {
  id: string; ma: string; ho_ten: string; thon: string; mau: string; gio: string; so_thua: number; to: string; thua: string
  khop: number | null; khong_khop: number | null
  co_chu_ky: boolean; co_gt: boolean; da_sua: boolean; ngay: string; nhan_ngay: string
}
/** ho_so (18/11/2026): hồ sơ phiên đơn ddk_<thôn> của ngày đang xem (ho-so-ddk.ts); ngay / cac_ngay có thể là mục gộp 'truoc'. */
export interface TrangDaLuu {
  hom_nay: string; ngay: string; nhan_ngay: string; cac_ngay: { ngay: string; nhan: string; so: number }[]; ds: DongDaLuu[]
  ho_so: HoSoDdk[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number; ho_so: number }
}

// ---- Menu chuột phải của từng đơn ở cột Theo ngày (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút
// xuất file ở trên này đi"; "chuột phải vào đơn để preview đơn, không hiển thị ở đây"): xem / xuất đúng đơn đó, thay nút Xuất file trên
// hàng nút và nút PDF cuối hàng đơn. Dùng chung DonDaLuu.vue (trên máy), DonTrungTam.vue (máy chủ trung tâm), HangHoSoDdk.vue.
export const MUC_XEM_PDF = 'Xem PDF đơn'
export const MUC_XEM_CCCD = 'Xem PDF CCCD'
export const MUC_XUAT_WORD = 'Xuất Word (.docx)'
export const MUC_XUAT_PDF = 'Xuất PDF'

/** Một PDF để trang hiện ngay trong khung bên phải (18/11/2026 — người dùng: "click vào đơn thì hiển thị nội dung đơn chứ sao lại mở
 *  trang mới xem pdf ?"): cột Theo ngày phát `xem` với tiêu đề + cách tải (tuyến cần header ngữ cảnh / Authorization nên tải bằng fetch). */
export interface XemPdf { tieu_de: string; lay: () => Promise<Blob> }
/** Tiêu đề khung xem PDF: họ tên (không có thì mã) — loại giấy. `ca`: bản quét gốc của hồ sơ OCR (đơn nối tiếp CCCD — 18/11/2026). */
export function tieuDeXem(ho_ten: string, ma: string, loai: 'don' | 'cccd' | 'ca'): string {
  return `${ho_ten.trim() || ma} — ${{ don: 'PDF đơn', cccd: 'PDF CCCD', ca: 'Đơn quét + CCCD' }[loai]}`
}

/** Đơn một thửa: "Tờ 23 · thửa 67"; đơn nhiều thửa: '' — không có dòng này (12/11/2026, người dùng: không ghi tờ / thửa đầu vì không
 * ghi đủ được, rồi "không cần hiển thị tổng số thửa" — số thửa đã có ở dòng khớp / không khớp); thiếu tờ / thửa (bản ghi cũ) → mã hồ sơ. */
export function nhanThua(r: Pick<DongDaLuu, 'ma' | 'to' | 'thua' | 'so_thua'>): string {
  if (r.so_thua > 1) return ''
  if (!r.to || !r.thua) return r.ma
  return `Tờ ${r.to} · thửa ${r.thua}`
}

/** Loại đơn của một hàng, viết tắt (12/11/2026, người dùng: "hiển thị loại đơn nữa, có thể viết tắt (Đất Ở, NN, NNNT)"); `day_du` là
 * tên tab mẫu đơn (rê chuột). Bản ghi không ghi mẫu / mẫu lạ → null (không hiện). */
const LOAI_DON: Record<string, { ngan: string; day_du: string }> = {
  dat_o: { ngan: 'Đất ở', day_du: 'Đất ở' },
  nn1: { ngan: 'NN', day_du: 'Nông nghiệp 1 thửa' },
  nnN: { ngan: 'NNNT', day_du: 'Nông nghiệp nhiều thửa' },
}
export function nhanLoaiDon(mau: string): { ngan: string; day_du: string } | null {
  return LOAI_DON[mau] ?? null
}

/** Điều đơn còn thiếu: 'chưa ký' (đơn lưu chưa có chữ ký), 'thiếu CCCD' (hồ sơ chưa có ảnh thẻ) — có thì hàng đơn đổi màu họ tên. */
export function conThieu(r: Pick<DongDaLuu, 'co_chu_ky' | 'co_gt'>): string[] {
  return [r.co_chu_ky ? '' : 'chưa ký', r.co_gt ? '' : 'thiếu CCCD'].filter(Boolean)
}

/** Chữ hiện khi rê chuột vào hàng đơn (12/11/2026, người dùng: rê chuột không hiện câu "bấm để nạp vào form…"; đơn chưa ký, thiếu CCCD
 * đổi màu, "hover vào thì thấy là thiếu gì"; giờ lưu "không cần hiển thị trên ui"): giờ lưu + điều còn thiếu, ví dụ
 * "Lưu lúc 09:05 — chưa ký, thiếu CCCD". Không có giờ và không thiếu gì → '' (không có chữ rê chuột).
 * 12/11/2026: dòng đầu là họ tên đầy đủ (cột hẹp cắt họ tên dài bằng "…" — rê chuột để đọc đủ); đơn chưa có họ tên thì như trước. */
export function cauReChuot(r: Pick<DongDaLuu, 'ho_ten' | 'gio' | 'co_chu_ky' | 'co_gt'>): string {
  const thieu = conThieu(r).join(', ')
  const luu = r.gio ? `Lưu lúc ${r.gio}` : ''
  const sau = !thieu ? luu : luu ? `${luu} — ${thieu}` : thieu.charAt(0).toUpperCase() + thieu.slice(1)
  return [r.ho_ten.trim(), sau].filter(Boolean).join('\n')
}

// ---- Độ rộng cột Theo ngày (12/11/2026): kéo khe ở mép phải cột để đổi, nhấp đúp về mặc định, nhớ theo trình duyệt — như cột của trang
// Tiếp nhận. Cột thu gọn (44 px) và bố cục cửa sổ hẹp (cột nằm trên, rộng hết hàng) không dùng độ rộng này.
export const RONG_COT_MAC_DINH = 250
export const RONG_COT_MIN = 200
export const RONG_COT_MAX = 480
export const KHOA_RONG_COT = 'gtdd_nd_da_luu_rong'

/** Kẹp độ rộng cột (px, làm tròn) vào RONG_COT_MIN–RONG_COT_MAX; không phải số dương → mặc định. */
export function kepRongCot(px: number): number {
  return Number.isFinite(px) && px > 0 ? Math.min(RONG_COT_MAX, Math.max(RONG_COT_MIN, Math.round(px))) : RONG_COT_MAC_DINH
}

function khoMacDinh(): Storage | null {
  try { return localStorage } catch { return null }
}

/** Độ rộng đã nhớ (chưa có / hỏng / trình duyệt chặn lưu → mặc định; giá trị ngoài giới hạn đọc lại vẫn kẹp). */
export function docRongCot(kho: Pick<Storage, 'getItem'> | null = khoMacDinh()): number {
  try { return kepRongCot(parseFloat(kho?.getItem(KHOA_RONG_COT) ?? '')) } catch { return RONG_COT_MAC_DINH }
}

/** Kẹp rồi nhớ; trả độ rộng đã kẹp. */
export function ghiRongCot(px: number, kho: Pick<Storage, 'setItem'> | null = khoMacDinh()): number {
  const v = kepRongCot(px)
  try { kho?.setItem(KHOA_RONG_COT, String(v)) } catch { /* trình duyệt chặn lưu */ }
  return v
}

/** Dòng "khớp danh sách phân loại" của một đơn: nhiều thửa → { co: '12 khớp', khong: '3 không khớp' }; khớp hết thì khong = '' — không
 * ghi "0 không khớp" (12/11/2026, người dùng: "nếu khớp hết thì không cần hiển thị 0 Không khớp"); một thửa → một trong hai câu
 * "Khớp phân loại" / "Không khớp phân loại"; chưa có Bước 1 (null) hay đơn không có thửa → null (không hiện). */
export function nhanKhop(r: Pick<DongDaLuu, 'so_thua' | 'khop' | 'khong_khop'>): { co: string; khong: string; cau: string } | null {
  if (r.khop === null || r.khong_khop === null || !r.so_thua) return null
  const cau = `So với danh sách phân loại (Bước 1): ${r.khop} thửa có trong danh sách, ${r.khong_khop} thửa không có`
    + (r.khong_khop ? ' — còn phải xử lý' : '')
  if (r.so_thua === 1) return { co: r.khop ? 'Khớp phân loại' : '', khong: r.khong_khop ? 'Không khớp phân loại' : '', cau }
  return { co: `${r.khop} khớp`, khong: r.khong_khop ? `${r.khong_khop} không khớp` : '', cau }
}
