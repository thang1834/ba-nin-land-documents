// Câu chưa có máy thợ + lý do 9router máy chủ/máy thợ trả theo ngôn ngữ (#1046 đợt 79); lý do bỏ qua file trong ZIP hồ sơ quét (đợt 93).
import { chu } from '../../ngon-ngu'

/** Câu bật máy thợ máy chủ kèm (START_WORKER_MESSAGE của trung_tam/may_tho.py) — khớp nguyên văn mới dịch phần còn lại. */
const BAT_MAY_THO = 'mở PowerShell ở thư mục dự án trên máy này, chạy python -X utf8 -m trung_tam.tho cai-tu-chay '
  + '--may-chu <địa chỉ máy chủ> (lần đầu chạy dang-ky trước — docs/may-chu-trung-tam.md mục Máy thợ)'

/** Câu vì sao chưa có máy thợ nhận việc (TinhTrangMayTho.cau — chon_may_tho của trung_tam/may_tho.py): bốn mẫu quen qua
 *  khóa vmt.chua_may_tho_*, tên máy giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanCauChuaMayTho(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Máy thợ trên máy này \((.+)\) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy này chạy python -X utf8 -m trung_tam\.tho dang-ky --may-chu <địa chỉ máy chủ> \(lấy Gmail đang đăng nhập app\) rồi python -X utf8 -m trung_tam\.tho cai-tu-chay --may-chu <địa chỉ máy chủ> để máy thợ chạy bằng khóa mới\.$/)
  if (m) return chu('vmt.chua_may_tho_gmail', { ten: m[1]! })
  const bat = chu('vmt.bat_may_tho')
  m = v.match(/^Máy thợ trên máy này \((.+)\) không hỏi việc hơn (\d+) phút — bật lại: (.+)\.$/)
  if (m && m[3] === BAT_MAY_THO) return chu('vmt.chua_may_tho_im', { ten: m[1]!, phut: m[2]!, bat })
  m = v.match(/^Máy này \((.+)\) chưa chạy máy thợ — (.+)\.$/)
  if (m && m[2] === BAT_MAY_THO) return chu('vmt.chua_may_tho_may_nay', { ten: m[1]!, bat })
  m = v.match(/^Bạn chưa có máy thợ nào đang chạy — (.+)\.$/)
  if (m && m[1] === BAT_MAY_THO) return chu('vmt.chua_may_tho_chua_co', { bat })
  return v
}

/** Lý do 9router không sẵn sàng máy thợ báo (llm.ly_do — kiem_ket_noi của ocr/llm_ocr.py, kiem_9router của
 *  trung_tam/tho.py): từng mảnh nối '; ' qua khóa vmt.router_*, URL/tên khóa giữ nguyên; mảnh lạ hiện nguyên văn. */
export function nhanLyDoRouter(v: string | null | undefined): string {
  if (!v) return ''
  return v.split('; ').map(phan => {
    let m = phan.match(/^chưa có khóa (.+)$/)
    if (m) return chu('vmt.router_chua_khoa', { khoa: m[1]! })
    m = phan.match(/^không kết nối được (.+)$/)
    if (m) return chu('vmt.router_khong_noi', { url: m[1]! })
    m = phan.match(/^(.+) trả HTTP (\d+)( — khóa sai hoặc không có quyền)?$/)
    if (m) return chu('vmt.router_http', { url: m[1]!, ma: m[2]!, duoi: m[3] ? chu('vmt.router_khoa_sai') : '' })
    m = phan.match(/^không kiểm được \((.+)\)$/)
    if (m) return chu('vmt.router_khong_kiem', { loi: m[1]! })
    return phan
  }).join('; ')
}

/** Lý do bỏ qua một mục trong ZIP hồ sơ quét (bo_qua[].ly_do — giai_nen_zip của trung_tam/ho_so_quet.py, Rust parity):
 *  năm mẫu quen qua khóa dhq.bq_*; câu lạ hiện nguyên văn. */
export function nhanLyDoBoQuaZip(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại') return chu('dhq.bq_zip_long')
  if (v === 'không phải PDF / ảnh') return chu('dhq.bq_khong_pdf')
  const m = v.match(/^lớn hơn (\d+) MB$/)
  if (m) return chu('dhq.bq_qua_lon', { co: m[1]! })
  if (v === 'đường dẫn không hợp lệ') return chu('dhq.bq_duong_dan')
  if (v === 'tổng dung lượng giải nén của ZIP vượt trần') return chu('dhq.bq_tong_tran')
  return v
}
