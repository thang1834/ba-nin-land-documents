// Câu kết quả lưu/thêm/xóa dòng + khôi phục lịch sử máy chủ trả ở Rà soát OCR (#1046 đợt 87 —
// trung_tam/routers/ra_soat.py, lich_su.py): mẫu đã biết hiện theo ngôn ngữ, mã dòng giữ nguyên,
// số định dạng theo ngôn ngữ; câu lạ/mới hiện nguyên văn.
import { chu, dinhDangSo } from '../../ngon-ngu'

const so = (v: string) => dinhDangSo(Number(v))

export function nhanThongBaoRaSoat(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Không có gì thay đổi.') return chu('rs.tb_khong_doi')
  if (v === 'Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.') return chu('rs.tb_o_dung_cu')
  let m = v.match(/^Đã lưu (\S+)(?: — C thành (.+))?$/)
  if (m) return m[2] === undefined ? chu('rs.tb_da_luu', { ma: m[1]! })
    : chu('rs.tb_da_luu_c', { ma: m[1]!, c: m[2] === '(trống: thiếu tờ / thửa)' ? chu('rs.tb_c_trong') : m[2]! })
  m = v.match(/^Đã thêm dòng (\S+) \(chép đủ các ô của (\S+)(, ô đã sửa của dòng này cũng đã lưu)?\) — sửa rồi Lưu$/)
  if (m) return chu(m[3] ? 'rs.tb_da_them_sua' : 'rs.tb_da_them', { moi: m[1]!, goc: m[2]! })
  m = v.match(/^Đã xóa dòng (\S+)$/)
  if (m) return chu('rs.tb_da_xoa', { ma: m[1]! })
  m = v.match(/^Đã khôi phục (\d+) ô của (\S+)$/)
  if (m) return chu('rs.tb_da_khoi_phuc_o', { so: so(m[1]!), ma: m[2]! })
  m = v.match(/^Đã thêm lại dòng (\S+)$/)
  if (m) return chu('rs.tb_da_them_lai', { ma: m[1]! })
  // khôi phục cả lượt: các phần nối bằng ', ' / '; ', câu kết thúc '.'
  m = v.match(/^(Đã .+|Không có ô nào để khôi phục(?:; .+)?)\.$/)
  if (m) {
    const phan = m[1]!.split('; ').map(p => {
      let x = p.match(/^Đã khôi phục (\d+) ô của (\d+) dòng(?:, thêm lại (\d+) dòng)?$/)
      if (x) return chu(x[3] ? 'rs.tb_luot_kp_them' : 'rs.tb_luot_kp', { o: so(x[1]!), dong: so(x[2]!), them: x[3] ? so(x[3]) : '' })
      x = p.match(/^Đã thêm lại (\d+) dòng$/)
      if (x) return chu('rs.tb_luot_them', { them: so(x[1]!) })
      if (p === 'Không có ô nào để khôi phục') return chu('rs.tb_luot_khong_o')
      x = p.match(/^(\d+) ô đã được sửa tiếp, giữ nguyên$/)
      if (x) return chu('rs.tb_luot_o_sua_tiep', { so: so(x[1]!) })
      x = p.match(/^(\d+) dòng bỏ qua \(dòng không còn, hoặc mã dòng đã có\)$/)
      if (x) return chu('rs.tb_luot_dong_bo_qua', { so: so(x[1]!) })
      x = p.match(/^(\d+) dòng lượt đó thêm vẫn để lại$/)
      if (x) return chu('rs.tb_luot_dong_giu', { so: so(x[1]!) })
      return null
    })
    if (phan.every(p => p !== null)) return `${phan.join('; ')}.`
  }
  return v
}
