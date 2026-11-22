// Nhãn mục của các ô chọn phiên ở trang Chạy bước OCR (12/11/2026): trước chỉ hiện mã trần `ocr_<thôn>`, phải chọn từng mục mới biết
// phiên của thôn nào, đã chạy bước nào. Nhãn ghép từ dữ liệu máy chủ đã trả kèm danh sách phiên (luong_ocr.py `phien5_tt[].don_vi /
// da_co`); thiếu phần nào bỏ phần đó. GIÁ TRỊ gửi máy chủ vẫn là mã phiên.

/** Thông tin kèm một phiên OCR: thôn / TDP và số các bước đã có kết quả. */
export interface TtNhanPhien { don_vi?: string; da_co?: number[] }

/** "ocr_an_duc · An Đức · đã có B4, B5" — không có thông tin thì chỉ còn mã. */
export function nhanPhien(ma: string, tt?: TtNhanPhien | null): string {
  const phan = [ma]
  if (tt?.don_vi) phan.push(tt.don_vi)
  if (tt?.da_co?.length) phan.push(`đã có ${tt.da_co.map(s => `B${s}`).join(', ')}`)
  return phan.join(' · ')
}

/** Mục của USelect: nhãn đủ thông tin, giá trị là mã phiên. */
export function mucPhien(ma: string, tt?: TtNhanPhien | null): { label: string; value: string } {
  return { label: nhanPhien(ma, tt), value: ma }
}

/** Danh sách thả của ô chọn phiên rộng theo nhãn dài nhất (không hẹp hơn ô) — nhãn dài không bị cắt "…" trong ô hẹp. */
export const UI_O_PHIEN = { content: 'w-auto min-w-(--reka-select-trigger-width)' }
