// Câu kiểm lô + lý do chuyển hồ sơ tiếp nhận máy chủ trả theo ngôn ngữ (#1046 đợt 80).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'

/** Tên trạng thái trong câu trùng mã (TEN_TRANG_THAI của scripts/may_chu/kho_tam.py) → khóa nhãn sẵn có. */
const TT: Record<string, KhoaChu> = {
  'Chờ chuyển': 'tn.nhom_cho', 'Đã chuyển': 'chup.tt_da_chuyen',
  'Trùng mã': 'chup.tt_trung', 'Lỗi chuyển': 'chup.tt_loi_chuyen',
}

/** Lý do cần kiểm mã (TEN_LY_DO của scripts/may_chu/goi_y_ma.py): mã máy chủ lưu → khóa câu; câu nguyên văn → khóa. */
const LY_DO_KIEM: Record<string, KhoaChu> = {
  trang_noi_dung: 'tn.kl_ld_trang_noi_dung', khong_doc_duoc: 'tn.kl_ld_khong_doc_duoc',
  nhieu_ung_vien: 'tn.kl_ld_nhieu_ung_vien', mot_phieu: 'tn.kl_ld_mot_phieu',
  diem_thap: 'tn.kl_ld_diem_thap', sua_chu_so: 'tn.kl_ld_sua_chu_so',
  tien_to_1_chu: 'tn.kl_ld_tien_to_1_chu', bien_the_loi: 'tn.kl_ld_bien_the_loi',
  trung_ngay: 'tn.kl_ld_trung_ngay', khong_rapidocr: 'tn.kl_ld_khong_rapidocr', bia_doi: 'tn.kl_ld_bia_doi',
}
const CAU_LY_DO_KIEM: Record<string, KhoaChu> = {
  'Trang GCN đầu là trang nội dung — chụp lại bìa trước': 'tn.kl_ld_trang_noi_dung',
  'Không đọc được mã trên ảnh bìa': 'tn.kl_ld_khong_doc_duoc',
  'Đọc ra nhiều mã khác nhau': 'tn.kl_ld_nhieu_ung_vien',
  'Chỉ một lần đọc ra mã': 'tn.kl_ld_mot_phieu',
  'Chữ mờ, máy đọc không chắc': 'tn.kl_ld_diem_thap',
  'Mã có chữ bị đoán thành số (O→0…)': 'tn.kl_ld_sua_chu_so',
  'Mã chỉ có một chữ cái đầu — kiểm lại': 'tn.kl_ld_tien_to_1_chu',
  'Một phần ảnh không đọc được': 'tn.kl_ld_bien_the_loi',
  'Trùng mã với hồ sơ khác trong ngày': 'tn.kl_ld_trung_ngay',
  'Máy chủ không có RapidOCR': 'tn.kl_ld_khong_rapidocr',
  'Trang bìa GCN vừa được thay — mã đọc từ bìa cũ': 'tn.kl_ld_bia_doi',
  'Mã máy đọc chưa chắc': 'tn.kl_ma_chua_chac',
  'Chưa có mã — gõ mã từ ảnh bìa': 'tn.kl_chua_co_ma',
}

/** Câu lý do cần kiểm mã từ mã máy chủ lưu (ly_do_kiem của hồ sơ — trang Điện thoại hiện); mã lạ hiện nguyên văn. */
export function nhanLyDoKiemMa(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = LY_DO_KIEM[v]
  return khoa ? chu(khoa) : v
}

/** Lý do không chuyển được (chuyen.ly_do / ghi_chu kết quả chuyển — chuyen/_da_co_ma của trung_tam/tiep_nhan.py):
 *  mẫu quen qua khóa tn.ly_do_*, mã/phiên/ngày/lỗi hệ thống giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanLyDoChuyen(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại') return chu('tn.ly_do_chua_ma')
  let m = v.match(/^Mã (.+) đã OCR ở phiên (.+) — hồ sơ chụp trùng hoặc đọc sai mã$/)
  if (m) return chu('tn.ly_do_ma_da_ocr', { ma: m[1]!, phien: m[2]! })
  m = v.match(/^Trùng mã với hồ sơ đã chuyển ngày (\d{2}\/\d{2}\/\d{4})$/)
  if (m) return chu('tn.ly_do_trung_ngay_chuyen', { ngay: m[1]! })
  m = v.match(/^Không dựng được hồ sơ: (.+)$/)
  if (m) return chu('tn.ly_do_khong_dung', { loi: m[1] === 'thiếu ảnh trang trong kho tệp' ? chu('tn.ly_do_thieu_anh') : m[1]! })
  return v
}

/** Lời nhắc chất lượng ảnh của một trang (anh.nhan_anh) nối ', ' — thay từng cụm quen, cụm lạ giữ nguyên.
 *  Trang Tiếp nhận hiện từng lời nhắc của trang đang xem qua đây (#1046 đợt 83). */
export function nhanCanhBaoTrang(v: string): string {
  return v
    .replace('ít điểm ảnh, đưa máy lại gần', chu('tn.kl_it_diem_anh'))
    .replace('ảnh mờ', chu('tn.kl_anh_mo'))
    .replace('ảnh tối', chu('tn.kl_anh_toi'))
}

/** Một câu kiểm lô (kiem[].cau — kiem_ho_so/kiem_lo của scripts/may_chu/kiem_lo.py): mẫu quen qua khóa tn.kl_*,
 *  giờ/thôn/mã/số trang giữ nguyên (số định dạng theo ngôn ngữ); câu lạ hiện nguyên văn. */
export function nhanCauKiemLo(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Chưa có trang GCN') return chu('tn.kl_chua_gcn')
  if (v === 'Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)') return chu('tn.kl_ma_sai_dang')
  if (v === 'Chưa có GT') return chu('tn.kl_chua_gt')
  const khoaLyDo = CAU_LY_DO_KIEM[v]
  if (khoaLyDo) return chu(khoaLyDo)
  let m = v.match(/^Trùng mã với hồ sơ chụp lúc (\d{2}:\d{2}) \((.*), (Chờ chuyển|Đã chuyển|Trùng mã|Lỗi chuyển)\) — kiểm lại mã hoặc xóa hồ sơ chụp trùng$/)
  if (m) return chu('tn.kl_trung_ngay', { gio: m[1]!, thon: m[2]!, trang_thai: chu(TT[m[3]!]!) })
  m = v.match(/^(Trùng mã|Lỗi chuyển)(?:: (.+))? — sửa mã hoặc thôn rồi chuyển lại$/)
  if (m) return chu('tn.kl_sua_lai', { trang_thai: chu(TT[m[1]!]!), ly_do: m[2] ? `: ${nhanLyDoChuyen(m[2])}` : '' })
  m = v.match(/^GCN có (\d+) trang \(thường 2: mặt ngoài và mặt trong\)$/)
  if (m) return chu('tn.kl_gcn_trang', { n: dinhDangSo(Number(m[1])) })
  m = v.match(/^GT có (\d+) trang \(thường chẵn: hai mặt mỗi thẻ\)$/)
  if (m) return chu('tn.kl_gt_trang', { n: dinhDangSo(Number(m[1])) })
  m = v.match(/^(GCN|GT) (\d+): (.+)$/)
  if (m) return chu('tn.kl_trang_canh_bao', { loai: m[1]!, stt: dinhDangSo(Number(m[2])), canh_bao: nhanCanhBaoTrang(m[3]!) })
  return v
}
