// Câu kết quả chia sẻ Google Sheet máy chủ trả (hộp Chia sẻ dùng chung: Sổ theo dõi / Danh sách phân loại ở
// ChiaSeSheet.vue, Báo cáo ngày ở BaoCaoNgay.vue — #1046 đợt 86): mẫu đã biết hiện theo ngôn ngữ, email giữ
// nguyên; câu lạ/mới hiện nguyên văn.
import { chu } from '../../ngon-ngu'

export function nhanCauChiaSe(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^(\S+) đã xem được Google Sheet này\.$/)
  if (m) return chu('cs.cau_da_xem', { email: m[1]! })
  m = v.match(/^Đã chia sẻ Google Sheet cho (\S+) \(quyền xem\) — Google gửi thư kèm link tới địa chỉ này\.$/)
  if (m) return chu('cs.cau_da_chia_se', { email: m[1]! })
  m = v.match(/^Đã bỏ quyền xem của (\S+)\.$/)
  if (m) return chu('cs.cau_da_bo_quyen', { email: m[1]! })
  return v
}
