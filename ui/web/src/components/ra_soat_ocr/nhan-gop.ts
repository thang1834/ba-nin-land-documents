// Lý do bỏ qua + cảnh báo so sánh/ghi gộp bảng máy chủ trả theo ngôn ngữ (#1046 đợt 83).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import { nhanLyDoKhongXoaRs, nhanTenCotRs } from './ra-soat'

/** Lý do không nạp một bảng trả về (routers/ra_soat_chia_gop.nap); lỗi đọc file/lý do lạ hiện nguyên văn. */
export function nhanLyDoBoQua(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'không phải file .xlsx') return chu('rsgb.ly_do_khong_xlsx')
  const m = v.match(/^bảng này chia từ phiên (.+), không phải phiên (.+)$/)
  return m ? chu('rsgb.ly_do_phien_khac', { phien: m[1]!, phien_nay: m[2]! }) : v
}

/** Hai cột phụ của nhãn cột Gộp bảng: qua khóa sẵn của FormDong. */
const COT_PHU: Record<string, KhoaChu> = {
  'Trạng thái rà soát': 'rsfd.aria_trang_thai', 'Ghi chú người kiểm': 'rsfd.ghi_chu',
}
/** Nhãn cột ô đổi / dòng thêm hộp Gộp bảng máy chủ dựng (COLUMN_LABELS của chia_gop_ra_soat — #1046 đợt 120):
 *  hai cột phụ qua khóa sẵn, cột dữ liệu dạng 'C · Số phát hành GCN' giữ chữ cột, dịch tên qua nhanTenCotRs,
 *  cột Thời hạn trên GCN qua khóa riêng; nhãn lạ hiện nguyên văn. Cũng dùng cho tên cột trong cảnh báo ghi. */
export function nhanCotGop(v: string | null | undefined): string {
  if (!v) return ''
  if (COT_PHU[v]) return chu(COT_PHU[v])
  if (v === 'Thời hạn trên GCN (ghi chú, không vào báo cáo)') return chu('rsgb.cot_thoi_han_gcn')
  const m = v.match(/^([A-Z]+) · (.+)$/)
  return m ? `${m[1]} · ${nhanTenCotRs(m[2]!)}` : nhanTenCotRs(v)
}
const nhanCot = nhanCotGop

/** Một cảnh báo so sánh (chia_gop_ra_soat.so_sanh) hoặc ghi gộp (routers/ra_soat_chia_gop._ap_dung);
 *  nhãn bản/mã dòng/danh sách rút gọn/giá trị giữ nguyên, số định dạng theo ngôn ngữ, câu lạ hiện nguyên văn. */
export function nhanCanhBaoGop(v: string | null | undefined): string {
  if (!v) return ''
  let m: RegExpMatchArray | null
  if ((m = v.match(/^(.+): có dòng thêm tay không có Mã hồ sơ — bỏ qua\.$/)))
    return chu('rsgb.cb_them_tay_khong_ma', { nhan: m[1]! })
  if ((m = v.match(/^(.+): bỏ qua dòng của hồ sơ không giao cho người này \((.+)\)\.$/)))
    return chu('rsgb.cb_ngoai_giao', { nhan: m[1]!, ds: m[2]! })
  if ((m = v.match(/^(.+): không có (\d+) hồ sơ của bảng chính — coi là chưa làm, giữ nguyên \((.+)\)\.$/)))
    return chu('rsgb.cb_thieu_ho_so', { nhan: m[1]!, n: dinhDangSo(Number(m[2])), ds: m[3]! })
  if ((m = v.match(/^(.+): bỏ qua phần sửa của dòng không còn trong bảng chính \((.+)\)\.$/)))
    return chu('rsgb.cb_dong_khong_con', { nhan: m[1]!, ds: m[2]! })
  if ((m = v.match(/^(.+): bỏ qua dòng có ID không có ở bản gốc \((.+)\)\.$/)))
    return chu('rsgb.cb_id_khong_goc', { nhan: m[1]!, ds: m[2]! })
  if ((m = v.match(/^(.+): ID dòng bị lặp \((.+)\) — chỉ lấy dòng đầu\.$/)))
    return chu('rsgb.cb_id_lap', { nhan: m[1]!, ds: m[2]! })
  if ((m = v.match(/^(.+): (\d+) dòng thêm tay đã có trong bảng chính \(bảng này gộp rồi\?\) — không thêm lần nữa\.$/)))
    return chu('rsgb.cb_them_tay_da_co', { nhan: m[1]!, n: dinhDangSo(Number(m[2])) })
  if ((m = v.match(/^Không sửa (.+) · (.+): dòng vừa bị xóa khỏi bảng\.$/)))
    return chu('rsgb.cb_khong_sua_xoa', { id: m[1]!, cot: nhanCot(m[2]!) })
  if ((m = v.match(/^Không sửa (.+) · (.+): vừa được người khác sửa trên máy chủ — giữ giá trị của họ \(".*"\)\.$/))) {
    const giaTri = v.slice(v.indexOf('("') + 2, -3)
    return chu('rsgb.cb_khong_sua_nguoi_khac', { id: m[1]!, cot: nhanCot(m[2]!), gia_tri: giaTri })
  }
  if ((m = v.match(/^Không sửa (.+) · (.+): "(.*)" không phải trạng thái rà soát\.$/)))
    return chu('rsgb.cb_khong_sua_trang_thai', { id: m[1]!, cot: nhanCot(m[2]!), gia_tri: m[3]! })
  if ((m = v.match(/^Không xóa dòng (.+): vừa được người khác sửa trên máy chủ — giữ giá trị của họ\.$/)))
    return chu('rsgb.cb_khong_xoa_nguoi_khac', { id: m[1]! })
  if ((m = v.match(/^Không xóa dòng (.+): (.+)$/)))
    return chu('rsgb.cb_khong_xoa_ly_do', { id: m[1]!, ly_do: nhanLyDoKhongXoaRs(m[2]!) })
  return v
}

/** Nhãn ứng viên bản gốc ở cột So với hộp Gộp bảng máy chủ dựng (chia_gop.ung_vien_goc + bản sao lưu của
 *  chia_gop_ra_soat.base_candidates, Rust parity tuyen_ghi/chia_gop — #1046 đợt 110): đúng ba mẫu, giờ giữ
 *  nguyên cách ghi máy chủ, nhãn lạ hiện nguyên văn. */
export function nhanUngVienGoc(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Bảng chính hiện tại (so thẳng hai bảng)') return chu('rsgb.uv_chinh')
  let m = v.match(/^Bảng lúc chia (.+)$/)
  if (m) return chu('rsgb.uv_luc_chia', { luc: m[1]! })
  m = v.match(/^Bản sao lưu (.+)$/)
  if (m) return chu('rsgb.uv_sao_luu', { luc: m[1]! })
  return v
}

/** Câu kết quả + cảnh báo chia phiên máy chủ trả (#1046 đợt 84, routers/ra_soat_chia_gop.chia);
 *  tên phiên/danh sách rút gọn giữ nguyên, câu lạ hiện nguyên văn. */
export function nhanCauChia(v: string | null | undefined): string {
  if (!v) return ''
  const m = v.match(/^Đã chia phiên (.+) thành (\d+) phần — bấm Tải ZIP ở từng phần để lấy file gửi đi\.$/)
  return m ? chu('rscp.da_chia', { phien: m[1]!, so: dinhDangSo(Number(m[2])) }) : v
}
export function nhanCanhBaoChia(v: string | null | undefined): string {
  if (!v) return ''
  const m = v.match(/^Máy chủ chưa có hồ sơ của (.+) — file ZIP vẫn có bảng nhưng thiếu ảnh các hồ sơ đó\.$/)
  return m ? chu('rscp.cb_thieu_ho_so', { ds: m[1]! }) : v
}

/** Thông báo kết quả ghi gộp máy chủ trả (#1046 đợt 84, routers/ra_soat_chia_gop.ghi);
 *  tên bảng giữ nguyên, số định dạng theo ngôn ngữ, phần lạ/câu lạ hiện nguyên văn. */
export function nhanThongBaoGop(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Không có gì phải ghi — bảng chính đã đủ.') return chu('rsgb.tb_khong_ghi')
  const m = v.match(/^Đã gộp vào (.+): (.+)\.$/)
  if (!m) return v
  const phan: string[] = []
  for (const p of m[2]!.split(', ')) {
    let x: RegExpMatchArray | null
    if ((x = p.match(/^sửa (\d+) ô của (\d+) dòng$/)))
      phan.push(chu('rsgb.tb_sua', { o: dinhDangSo(Number(x[1])), dong: dinhDangSo(Number(x[2])) }))
    else if ((x = p.match(/^thêm (\d+) dòng$/)))
      phan.push(chu('rsgb.tb_them', { n: dinhDangSo(Number(x[1])) }))
    else if ((x = p.match(/^xóa (\d+) dòng$/)))
      phan.push(chu('rsgb.tb_xoa', { n: dinhDangSo(Number(x[1])) }))
    else return v
  }
  return chu('rsgb.tb_da_gop', { bang: m[1]!, phan: phan.join(', ') })
}
