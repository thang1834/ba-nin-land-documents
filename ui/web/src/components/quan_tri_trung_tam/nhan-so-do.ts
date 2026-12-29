// Lý do chẩn đoán số đo máy chủ trả theo ngôn ngữ (#1046 đợt 146): ly_do của GET /api/v1/quan-tri/truy-van-cham
// (routers/so_do.py CAU_CHUA_CAI/CAU_CHUA_NAP/CAU_KHONG_DOC + Rust parity tuyen/so_do.rs) qua khóa qtsd.ly_do_*;
// mã sqlstate giữ nguyên, câu lạ hiện nguyên văn. Tuyến so-do/truy-van-cham chưa có màn riêng trên web —
// helper này để nơi hiện chẩn đoán (khi có) dùng, khớp mẫu câu gốc như các helper nhan-* khác.
import { chu } from '../../ngon-ngu'

/** Lý do truy vấn chậm chưa bật / không đọc được pg_stat_statements; rỗng/null → ''. */
export function nhanLyDoTruyVanCham(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Chưa cài pg_stat_statements trong CSDL này — chạy CREATE EXTENSION pg_stat_statements bằng tài khoản postgres '
    + '(docs/quan-tri-may-chu.md mục 4).') return chu('qtsd.ly_do_chua_cai')
  if (v === 'pg_stat_statements chưa nạp — thêm vào shared_preload_libraries của PostgreSQL rồi khởi động lại PostgreSQL '
    + '(docs/quan-tri-may-chu.md mục 4).') return chu('qtsd.ly_do_chua_nap')
  const m = /^Không đọc được pg_stat_statements: (.+)\.$/.exec(v)
  if (m) return chu('qtsd.ly_do_khong_doc', { ma: m[1] === 'lỗi lạ' ? chu('qtsd.ly_do_loi_la') : m[1]! })
  return v
}
