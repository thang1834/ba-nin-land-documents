// Câu lỗi đọc tờ bản đồ máy chủ/máy thợ dựng (`loi` của tờ trong JSON tờ — scripts/xuat_ban_do.py) theo ngôn ngữ
// (#1046 đợt 122): bốn mẫu cố định qua khóa bdo.loi_doc_*, số đo/tọa độ/khung/kinh tuyến giữ nguyên cách ghi
// máy chủ; câu lạ hiện nguyên văn. Dùng ở trang Bản đồ (nhanLoiTo) và bảng file .dgn Quản trị (nhanLoiFileDgn).
import { chu } from '../../ngon-ngu'

const TRONG = 'Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải bản đồ địa chính'

export function nhanLoiDocTo(v: string): string {
  if (!v) return v
  if (v === TRONG) return chu('bdo.loi_doc_trong')
  let m = v.match(/^Khung bao thửa ([\d.]+)×([\d.]+) km, tổng diện tích ([\d,.]+) ha — khổng lồ so với một tờ địa chính \(tờ 167 hỏng: 18,1×16,2 km, 21\.911,7 ha do level quy hoạch HTKT_GT_\* \+ level 0 bị lấy làm ranh\): kiểm tra level ranh, xuất lại với --level chỉ gồm level ranh thật$/)
  if (m) return chu('bdo.loi_doc_khung', { rong: m[1]!, cao: m[2]!, ha: m[3]! })
  m = v.match(/^(\d+)\/(\d+) đa giác cùng số thửa (\S+) — tờ hỏng \(nhãn số tờ cũ \/ level nhãn sai như Bích Động tờ 100: 183\/194 đa giác cùng số 19\): kiểm tra số tờ trong tên file và level nhãn, đọc lại \.dgn rồi đẩy lại$/)
  if (m) return chu('bdo.loi_doc_trung_so', { n: m[1]!, tong: m[2]!, so: m[3]! })
  m = v.match(/^Tọa độ WGS84 (\([^)]*\)) nằm ngoài khung (\([^)]*\)): kiểm tra VN2000_KINH_TUYEN_TRUC \(đang (\S+)\) trong scripts\/config\.py$/)
  if (m) return chu('bdo.loi_doc_toa_do', { tam: m[1]!, khung: m[2]!, kinh_tuyen: m[3]! })
  return v
}
