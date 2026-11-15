// Trang Tiếp nhận khi Nơi làm = Máy chủ trung tâm (TiepNhanTrungTam.vue): kiểu dữ liệu của /api/v1/…/tiep-nhan (trung_tam/routers/
// tiep_nhan.py — docs/may-chu-trung-tam.md mục 5j) và phần tính thuần (nhãn ngày, dấu hàng, câu khối Chuyển) để Vitest thử không cần
// máy chủ. Dấu và câu theo đúng chữ trang Tiếp nhận trên máy (tiep_nhan.dau_hieu, kiem_lo) để người kiểm không phải học lại.

export interface TrangTt { id: number; loai: 'GCN' | 'GT'; stt: number; rong: number; cao: number; xoay: number; canh_bao: string[] }
export interface KiemTt { muc: 'loi' | 'kiem' | 'canh_bao'; cau: string }
export interface HoSoTt {
  id: number; ngay: string; thon: string; ma: string | null; can_kiem: boolean; ly_do_kiem: string; ma_nguon: string
  trang_thai: string; ten_trang_thai: string; rev: number; mo_lai: boolean; thieu: string; so_trang: { GCN: number; GT: number }
  trang: TrangTt[]; thiet_bi: { ten: string }; gio: string; chuyen: { ly_do?: string; viec_id?: number } | null
  kiem?: KiemTt[]; muc?: '' | 'loi' | 'kiem' | 'canh_bao'; cua_toi?: boolean
}
export interface DsTt {
  hom_nay: string; ngay: string; cac_ngay: { ngay: string; so: number }[]; ho_so: HoSoTt[]
  kiem: { dat: number; kiem: number; canh_bao: number; loi: number }; chuyen_ngay: number; chuyen_khi_tich: number
  tong: { ho_so: number; trang: number; dang_chup: number }; thon: string[]; su_kien_id: number
}
export interface KetQuaChuyen { ket_qua: { id: number; ma: string; thon: string; ket_qua: string; ghi_chu: string }[]; viec: { id: number; thon: string; so_ho_so: number }[] }
export interface MaGhep { ma: string; het_han_luc: string; giay: number; lien_ket?: string; qr?: string }

export const CHO = ['cho_chuyen', 'trung', 'loi_chuyen']

/** '2026-11-15' → '15.11.26' (như cột Theo ngày của trang trên máy). */
export function nhanNgay(iso: string): string {
  const [y, m, d] = iso.split('-')
  return y && m && d ? `${d}.${m}.${y.slice(2)}` : iso
}

/** Chữ ở chỗ mã của hàng: mã thật, hoặc lý do chưa có mã. */
export function maHien(h: HoSoTt): string {
  if (h.ma) return h.ma
  if (h.trang_thai === 'dang_chup' && !h.so_trang.GCN) return 'Chờ GCN'
  return 'Chưa có mã'
}

/** Dấu đầu hàng: biểu tượng + màu + lời nhắc (như StatusBadge của Bá Nin Quét / tiep_nhan.dau_hieu). */
export function dauHoSo(h: HoSoTt): { bieu_tuong: string; mau: string; chu: string } {
  if (h.trang_thai === 'huy') return { bieu_tuong: 'block', mau: 'text-muted', chu: 'Đã hủy' }
  if (h.trang_thai === 'da_chuyen') return { bieu_tuong: 'done_all', mau: 'text-muted', chu: 'Đã chuyển' }
  if (h.trang_thai === 'dang_chup') return { bieu_tuong: 'photo_camera', mau: 'text-muted', chu: 'Đang chụp trên điện thoại' }
  if (h.muc === 'loi') return { bieu_tuong: 'error', mau: 'text-error', chu: 'Lỗi — không chuyển' }
  if (h.muc === 'kiem') return { bieu_tuong: 'help', mau: 'text-warning', chu: 'Cần kiểm mã' }
  if (h.muc === 'canh_bao') return { bieu_tuong: 'warning', mau: 'text-warning', chu: 'Chờ chuyển — có cảnh báo' }
  return { bieu_tuong: 'check_circle', mau: 'text-success', chu: 'Đã có mã, chờ chuyển' }
}

/** Số trang lạ (tô cam, chỉ khi đã Hoàn tất): GCN khác 2 trang; GT 0 trang hoặc lẻ. */
export function trangLa(h: HoSoTt): { gcn: boolean; gt: boolean } {
  if (h.trang_thai === 'dang_chup') return { gcn: false, gt: false }
  return { gcn: h.so_trang.GCN !== 2, gt: h.so_trang.GT === 0 || h.so_trang.GT % 2 === 1 }
}

/** Câu dưới nút Chuyển: vì sao khóa, hoặc sẽ chuyển bao nhiêu. */
export function cauChuyen(ds: DsTt, tich: boolean): { duoc: number; cau: string } {
  const cho = ds.ho_so.filter(h => CHO.includes(h.trang_thai)).length
  const duoc = tich ? ds.chuyen_khi_tich : ds.chuyen_ngay
  const dangChup = ds.tong.dang_chup
  const them = dangChup ? ` ${dangChup} hồ sơ đang chụp trên điện thoại (chưa Hoàn tất) không chuyển.` : ''
  if (!cho) return { duoc: 0, cau: 'Chưa có hồ sơ chờ chuyển (điện thoại phải bấm Hoàn tất).' + them }
  if (!duoc) {
    return { duoc: 0, cau: ds.kiem.kiem && !tich
      ? `Còn ${ds.kiem.kiem} hồ sơ cần kiểm mã — sửa mã, hoặc tích ô dưới để chuyển cả hồ sơ chưa kiểm.` + them
      : 'Mọi hồ sơ chờ chuyển đều có lỗi (xem dấu ✗) — sửa rồi chuyển.' + them }
  }
  const de = cho - duoc
  return { duoc, cau: `Chuyển ${duoc} hồ sơ vào OCR (máy thợ chạy Bước 4 cho từng thôn)` + (de ? `; ${de} hồ sơ để lại.` : '.') + them }
}

/** Nhãn kết quả chuyển của một hồ sơ. */
export function nhanKetQua(kq: string): string {
  return kq === 'da_chuyen' ? '✓ Đã chuyển' : kq === 'trung' ? '✗ Trùng — không chuyển' : '✗ Lỗi'
}
