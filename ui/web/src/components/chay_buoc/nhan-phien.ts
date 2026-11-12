// Nhãn mục của các ô chọn phiên ở hai trang Chạy bước (12/11/2026): trước chỉ hiện mã trần `phien_<ngày>` / `ocr_<thôn>`, phải chọn
// từng mục mới biết phiên của TDP nào, đã chạy bước nào. Nhãn ghép từ dữ liệu máy chủ đã trả kèm danh sách phiên (luong_excel.py
// `phien[].tdp / da_co`, luong_ocr.py `phien5_tt[].don_vi / da_co`); thiếu phần nào bỏ phần đó. GIÁ TRỊ gửi máy chủ vẫn là mã phiên.

/** Thông tin kèm một phiên: TDP của phiên Bước 1 (luồng Excel) hoặc thôn / TDP của phiên OCR, và số các bước đã có kết quả. */
export interface TtNhanPhien { tdp?: string; don_vi?: string; da_co?: number[] }

/** "phien_2026-10-28 · TDP Bích Động · đã có B1, B2" — không có thông tin thì chỉ còn mã. */
export function nhanPhien(ma: string, tt?: TtNhanPhien | null): string {
  const phan = [ma]
  if (tt?.tdp) phan.push(`TDP ${tt.tdp}`)
  else if (tt?.don_vi) phan.push(tt.don_vi)
  if (tt?.da_co?.length) phan.push(`đã có ${tt.da_co.map(s => `B${s}`).join(', ')}`)
  return phan.join(' · ')
}

/** Mục của USelect: nhãn đủ thông tin, giá trị là mã phiên. */
export function mucPhien(ma: string, tt?: TtNhanPhien | null): { label: string; value: string } {
  return { label: nhanPhien(ma, tt), value: ma }
}

/** Danh sách thả của ô chọn phiên rộng theo nhãn dài nhất (không hẹp hơn ô) — nhãn dài không bị cắt "…" trong ô hẹp. */
export const UI_O_PHIEN = { content: 'w-auto min-w-(--reka-select-trigger-width)' }
