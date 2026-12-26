import type { KhoaChu } from '../../ngon-ngu'

/** Khóa chữ của nhãn nguồn một dòng nhật ký / lịch sử — khóa = NGUON của trung_tam/lich_su.py, chữ vi = TEN_NGUON của trung_tam/nhat_ky_xem.py (ngon-ngu.ts, ls.nguon_*). */
export const KHOA_NGUON: Record<string, KhoaChu> = {
  tay: 'ls.nguon_tay',
  ocr: 'ls.nguon_ocr',
  gop: 'ls.nguon_gop',
  nhap_don: 'ls.nguon_nhap_don',
  thu_hoi: 'ls.nguon_thu_hoi',
  day_len: 'ls.nguon_day_len',
  khoi_phuc: 'ls.nguon_khoi_phuc',
  tu_dong: 'ls.nguon_tu_dong',
  khac: 'ls.nguon_khac',
}
