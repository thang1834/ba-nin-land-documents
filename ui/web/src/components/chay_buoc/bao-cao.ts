// Nhãn dùng chung của Bước 5 (xuất báo cáo, bàn giao): form Bước 5 của trang Chạy bước OCR (FormOcr5.vue — máy này / kho Drive) và hộp
// Báo cáo của trang Rà soát OCR khi làm trên máy chủ trung tâm (ra_soat_ocr/BaoCaoTrungTam.vue). Một họ nhãn: sửa ở đây là đổi cả hai nơi.

export const CHE_DO_XUAT = ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng']
export const HELP_CHE_DO_XUAT = 'Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet "Chưa đạt chuẩn".'

/** Ô "Xuất kèm hồ sơ GCN/GT" (Bước 5 --xuat-ho-so). */
export const XUAT_HO_SO = [{ label: 'Không xuất', value: 'khong' }, { label: 'Mỗi hồ sơ một thư mục', value: 'theo-ho-so' },
  { label: 'Chung một thư mục', value: 'chung' }]

export const PHAM_VI = [
  { label: 'Chỉ hồ sơ chưa bàn giao', value: 'chua-ban-giao' },
  { label: 'Tất cả (xuất lại cả hồ sơ đã bàn giao)', value: 'tat-ca' },
  { label: 'Chỉ hồ sơ sửa sau bàn giao (bản bổ sung)', value: 'sua-sau-ban-giao' },
]
export const HELP_PHAM_VI = 'Hồ sơ của báo cáo đã bấm "Đánh dấu đã bàn giao" (bảng Báo cáo đã xuất bên dưới) không xuất lại — báo cáo mới là đợt '
  + 'bàn giao tiếp theo (tên có _dot2, _dot3…). Bản bổ sung: chỉ hồ sơ đã bàn giao mà bảng rà soát sửa sau đó.'
/** Nhãn nhỏ cạnh tên báo cáo theo phạm vi lúc xuất (mặc định: không nhãn). */
export const NHAN_PHAM_VI: Record<string, string> = { 'chua-ban-giao': '', 'tat-ca': 'tất cả', 'sua-sau-ban-giao': 'bổ sung' }

/** 'YYYY-MM-DD…' → 'dd/mm/yyyy'. */
export const ngayVn = (s: string) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '')
/** 'YYYY-MM-DD hh:mm…' → 'dd/mm/yyyy hh:mm'. */
export const gioVn = (s: string) => (s ? `${ngayVn(s)} ${s.slice(11, 16)}` : '')
