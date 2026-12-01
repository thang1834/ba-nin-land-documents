// Ô "cần xem" của trang Rà soát OCR (CN-8 kế hoạch cải thiện, 01/12/2026): Bước 4 bản Rust (cờ DOI_CHIEU_TRUONG trong
// rust/crates/banin/src/buoc_4/khung.rs) đối chiếu giá trị LLM đọc từng ô với khung RapidOCR; ô không thấy ghi thành một vấn đề của dòng
// "Cần xem theo RapidOCR: C, I" — đi qua cột Vấn đề tự phát hiện sẵn có (máy chủ không đổi). Trang đọc câu đó để tô ô.
// TẮT sẵn (TO_O_CAN_XEM) tới khi có số đo tỷ lệ người sửa theo trường (scripts/ty_le_sua.py).
import type { DongRs } from './ra-soat'

/** Cờ tô ô cần xem — bật khi đã chốt ngưỡng từ số đo. */
export const TO_O_CAN_XEM = false
/** Đầu câu vấn đề — trùng `CAN_XEM` của khung.rs. */
export const DAU_CAN_XEM = 'Cần xem theo RapidOCR: '

/** Các cột cần xem ghi trong vấn đề của dòng (không có câu → rỗng). */
export function cotCanXem(issues: readonly string[] | undefined): string[] {
  const cau = (issues ?? []).find(x => x.startsWith(DAU_CAN_XEM))
  return cau ? cau.slice(DAU_CAN_XEM.length).split(',').map(c => c.trim()).filter(Boolean) : []
}

/** Cột cần xem của một dòng để tô; cờ tắt → rỗng. */
export function canXemDong(dong: Pick<DongRs, '_issues'>, bat = TO_O_CAN_XEM): string[] {
  return bat ? cotCanXem(dong._issues) : []
}

/** 'ID|cột' cần xem của các dòng (khóa ô của lưới); cờ tắt → rỗng. */
export function oCanXem(ds: readonly Pick<DongRs, '_id' | '_issues'>[], bat = TO_O_CAN_XEM): Set<string> {
  const out = new Set<string>()
  for (const d of ds) for (const c of canXemDong(d, bat)) out.add(`${d._id}|${c}`)
  return out
}
