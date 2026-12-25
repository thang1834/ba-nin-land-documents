// Nhãn dùng chung của Bước 5 (xuất báo cáo, bàn giao): form Bước 5 của trang Chạy bước OCR (FormOcr5.vue — máy này) và hộp
// Báo cáo của trang Rà soát OCR khi làm trên máy chủ trung tâm (ra_soat_ocr/BaoCaoTrungTam.vue). Một họ nhãn: sửa ở đây là đổi cả hai nơi.
// 25/12/2026 (#1046 đợt 16): nhãn/help là khóa rsbc.* của ngon-ngu.ts (vi nguyên văn, en dịch đủ) — nơi hiện gọi chu() trong
// computed/template nên đổi ngôn ngữ vẽ lại; `value` gửi máy chủ giữ nguyên.
import type { KhoaChu } from '../../ngon-ngu'

export const CHE_DO_XUAT: { label: KhoaChu; value: 'dat-chuan' | 'tach' }[] = [
  { label: 'rsbc.che_do_dat_chuan', value: 'dat-chuan' }, { label: 'rsbc.che_do_tach', value: 'tach' },
]
export const HELP_CHE_DO_XUAT: KhoaChu = 'rsbc.help_che_do'

/** Ô "Xuất kèm hồ sơ GCN/GT" (Bước 5 --xuat-ho-so). */
export const XUAT_HO_SO: { label: KhoaChu; value: string }[] = [{ label: 'rsbc.xuat_ho_so_khong', value: 'khong' },
  { label: 'rsbc.xuat_ho_so_theo', value: 'theo-ho-so' }, { label: 'rsbc.xuat_ho_so_chung', value: 'chung' }]

export const PHAM_VI: { label: KhoaChu; value: string }[] = [
  { label: 'rsbc.pham_vi_chua', value: 'chua-ban-giao' },
  { label: 'rsbc.pham_vi_tat_ca', value: 'tat-ca' },
  { label: 'rsbc.pham_vi_sua', value: 'sua-sau-ban-giao' },
]
export const HELP_PHAM_VI: KhoaChu = 'rsbc.help_pham_vi'
/** Nhãn nhỏ cạnh tên báo cáo theo phạm vi lúc xuất (mặc định: không nhãn). */
export const NHAN_PHAM_VI: Record<string, KhoaChu | ''> = { 'chua-ban-giao': '', 'tat-ca': 'rsbc.nhan_pham_vi_tat_ca', 'sua-sau-ban-giao': 'rsbc.nhan_pham_vi_bo_sung' }

/** 'YYYY-MM-DD…' → 'dd/mm/yyyy'. */
export const ngayVn = (s: string) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '')
/** 'YYYY-MM-DD hh:mm…' → 'dd/mm/yyyy hh:mm'. */
export const gioVn = (s: string) => (s ? `${ngayVn(s)} ${s.slice(11, 16)}` : '')
