// Câu + lý do hộp hàng loạt / đẩy Drive / xung đột lưu của thẻ thửa máy chủ trả theo ngôn ngữ (#1046 đợt 82, 88, 96;
// đợt 146 thêm lý do kéo sheet TDP về CSDL vào nhanLyDoDiff).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import { nhanInLai, nhanTrangThaiDon } from './ban-do/nhan-trang-thai'

/** Lý do bỏ qua khi đổi hàng loạt (trung_tam/ban_do.chuyen_trang_thai_don_hang_loat) → khóa. */
const LY_DO_HL: Record<string, KhoaChu> = {
  'Không có thửa này trong địa bàn.': 'tt.hl_ly_do_khong_co',
  'Đã đúng giá trị đã chọn — không cần đổi.': 'tt.hl_ly_do_da_dung',
}

/** Tên cột sheet trong lý do diff (trung_tam/dong_bo_tdp.COT_DONG_BO) → khóa. */
const COT: Record<string, KhoaChu> = {
  'Trạng thái': 'tt.db_cot_trang_thai', 'In lại': 'tt.db_cot_in_lai', 'Thông tin chủ': 'tt.db_cot_chu',
}
const nhanCot = (cot: string) => (COT[cot] ? chu(COT[cot]) : cot)

/** Tên cột sheet trong dòng diff đẩy Drive (`chi_tiet_ghi[].cot` — COT_DONG_BO, #1046 đợt 137); cột lạ nguyên văn. */
export const nhanCotDiff = nhanCot

/** Giá trị ô trong dòng diff đẩy Drive (`tren_sheet`/`phia_csdl`, #1046 đợt 137): cột Trạng thái / In lại qua nhãn
 *  trạng thái đơn / In lại, cột Thông tin chủ (tên người) và giá trị lạ giữ nguyên; trống → '' (trang hiện "(trống)"). */
export function nhanGiaTriDiff(cot: string, v: string | null | undefined): string {
  if (!v) return ''
  return cot === 'Trạng thái' ? nhanTrangThaiDon(v) : cot === 'In lại' ? nhanInLai(v) : v
}

/** Câu kết quả đổi hàng loạt: số thửa định dạng theo ngôn ngữ, giá trị trong mô tả qua nhãn trạng thái. */
export function nhanCauHangLoat(v: string | null | undefined): string {
  if (!v) return ''
  const m = v.match(/^Đã đổi (\d+) thửa \((.*)\)(?:, bỏ qua (\d+) thửa)?$/)
  if (!m) return v
  const moTa = [...m[2].matchAll(/(Trạng thái đơn|In lại) = "([^"]*)"/g)].map(([, cot, giaTri]) => {
    const nhan = !giaTri || giaTri === 'chưa đánh dấu' ? chu('tt.chua_danh_dau_ngan')
      : cot === 'In lại' ? nhanInLai(giaTri) : nhanTrangThaiDon(giaTri)
    return chu(cot === 'In lại' ? 'tt.hl_mo_ta_in_lai' : 'tt.hl_mo_ta_trang_thai', { v: nhan })
  })
  if (!moTa.length) return v
  return chu('tt.hl_da_doi', { n: dinhDangSo(Number(m[1])), mo_ta: moTa.join(', ') })
    + (m[3] ? chu('tt.hl_bo_qua', { n: dinhDangSo(Number(m[3])) }) : '')
}

/** Lý do bỏ qua một thửa khi đổi hàng loạt; lý do lạ hiện nguyên văn. */
export function nhanLyDoHangLoat(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = LY_DO_HL[v]
  return khoa ? chu(khoa) : v
}

/** Lý do bỏ qua một ô/mục trong diff đẩy Drive (trung_tam/dong_bo_tdp.ke_hoach_dong_bo); mã/tên TDP/sheet/giá trị giữ nguyên. */
export function nhanLyDoDiff(v: string | null | undefined): string {
  if (!v) return ''
  let m: RegExpMatchArray | null
  if (v === 'Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.')
    return chu('tt.db_ly_do_khong_ro_tdp')
  if (v === 'Phía CSDL trống/chưa quy chủ — giữ giá trị sẵn có trên sheet, không xóa.')
    return chu('tt.db_ly_do_chua_danh_dau')
  if ((m = v.match(/^TDP (.+) chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ\.$/)))
    return chu('tt.db_ly_do_chua_co_file', { tdp: m[1] })
  if ((m = v.match(/^Chưa cung cấp bản sao \.xlsx của TDP (.+) \(--tep\) để đối chiếu\.$/)))
    return chu('tt.db_ly_do_chua_cung_cap', { tdp: m[1] })
  if ((m = v.match(/^Không thấy thửa (.+) ở sheet nguồn của TDP (.+)\.$/)))
    return chu('tt.db_ly_do_khong_thay', { ma: m[1], tdp: m[2] })
  if ((m = v.match(/^Thửa (.+) có (\d+) dòng nguồn \((.+)\) — không đoán dòng nào\.$/))) {
    const noi = m[3].split(', ').map(d => {
      const d2 = d.match(/^(.+) dòng (\d+)$/)
      return d2 ? chu('tt.db_dong', { sheet: d2[1], dong: dinhDangSo(Number(d2[2])) }) : d
    }).join(', ')
    return chu('tt.db_ly_do_trung_dong', { ma: m[1], n: dinhDangSo(Number(m[2])), noi })
  }
  if ((m = v.match(/^Sheet (.+) không có cột (.+) — không biết ghi ô nào\.$/)))
    return chu('tt.db_ly_do_thieu_cot', { sheet: m[1], cot: nhanCot(m[2]) })
  if ((m = v.match(/^Giá trị phía CSDL (.+) ngoài danh mục cột (.+)\.$/)))
    return chu('tt.db_ly_do_gia_tri_la', { v: m[1], cot: nhanCot(m[2]) })
  if ((m = v.match(/^Ô (.+)!(.+) là công thức — không ghi đè\.$/)))
    return chu('tt.db_ly_do_o_cong_thuc', { sheet: m[1], o: m[2] })
  if ((m = v.match(/^Phía CSDL xóa trắng nhưng ô sheet đã sửa tay từ lần đồng bộ trước \(mốc (.+), nay (.+)\) — DB thắng không áp cho lệnh xóa, giữ nguyên xử lý tay\.$/)))
    return chu('tt.db_ly_do_xung_dot_xoa', { moc: m[1], nay: m[2] })
  // lý do kéo sheet TDP về CSDL (ke_hoach_keo_sheet + ap_dung_keo_sheet của dong_bo_tdp/ban_do, Rust parity — #1046 đợt 146)
  if (v === 'Ô sheet là công thức — không kéo.') return chu('tt.db_ly_do_keo_o_cong_thuc')
  if (v === 'Cả sheet và CSDL cùng đổi khác nhau — DB thắng, giữ giá trị trên web.')
    return chu('tt.db_ly_do_keo_ca_hai')
  if ((m = v.match(/^Thửa (.+) có (\d+) dòng nguồn trên sheet — không kéo\.$/)))
    return chu('tt.db_ly_do_keo_trung_dong', { ma: m[1], n: dinhDangSo(Number(m[2])) })
  if ((m = v.match(/^Giá trị trên sheet (.+) ngoài danh mục cột (.+) — không kéo\.$/)))
    return chu('tt.db_ly_do_keo_gia_tri_la', { v: m[1], cot: nhanCot(m[2]) })
  if ((m = v.match(/^Thửa không thuộc TDP (.+) trong danh sách phân loại — không kéo về\.$/)))
    return chu('tt.db_ly_do_keo_khong_thuoc_tdp', { tdp: m[1] })
  return v
}

/** Câu kết quả đẩy Drive (trung_tam/dong_bo_tdp.day_len_drive); tên file giữ nguyên, số ô theo ngôn ngữ. */
export function nhanCauDayDrive(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Sheet (.+) đã khớp CSDL — không có ô nào cần ghi\.$/)
  if (m) return chu('tt.db_da_khop', { file: m[1] })
  m = v.match(/^Đã đẩy (\d+) ô lên sheet (.+) và kiểm chứng đạt\.$/)
  if (m) return chu('tt.db_da_day', { n: dinhDangSo(Number(m[1])), file: m[2] })
  return v
}

/** Câu kết quả lưu thẻ thửa / đồng bộ tự động máy chủ trả (#1046 đợt 88); mã thửa giữ nguyên, số theo ngôn ngữ. */
export function nhanCauTheThua(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Đã lưu trạng thái đơn thửa (.+)$/)
  if (m) return chu('tt.tb_da_luu_trang_thai', { ma: m[1] })
  m = v.match(/^Đã lưu thửa (.+)$/)
  if (m) return chu('tt.tb_da_luu_thua', { ma: m[1] })
  m = v.match(/^Kéo (\d+) thửa từ sheet về, đẩy (\d+) ô lên sheet(?:, (\d+) ô xung đột giữ giá trị trên web)?\.$/)
  if (m) return chu('tt.tb_keo_day', { keo: dinhDangSo(Number(m[1])), day: dinhDangSo(Number(m[2])) })
    + (m[3] ? chu('tt.tb_keo_xung_dot', { n: dinhDangSo(Number(m[3])) }) : '') + '.'
  return v
}

/** Tên cột ô thẻ thửa trong câu 409 xung đột (trung_tam/ban_do O_QUY_CHU + O_TRANG_THAI_DON) → khóa. */
const COT_XD: Record<string, KhoaChu> = {
  'Tên chủ': 'tt.cot_ten_chu', 'Ghi chú': 'tt.ghi_chu', 'Trạng thái đơn': 'tt.trang_thai_don',
  'In lại': 'tt.in_lai', 'Ghi chú đơn': 'tt.ghi_chu_don',
}

/** Câu 409 xung đột lưu thẻ thửa máy chủ dựng (luu_quy_chu/luu_trang_thai_don + Rust parity, một hay nhiều ô
 *  nối '; ') → câu theo ngôn ngữ đang chọn; giá trị hiện tại giữ nguyên, câu lạ hiện nguyên văn. */
export function nhanCauXungDotTheThua(v: string | null | undefined): string {
  if (!v) return ''
  const duoi = '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.'
  if (!v.endsWith(duoi)) return v
  const than = v.slice(0, -duoi.length)
  const mau = /Không lưu "(Tên chủ|Ghi chú đơn|Ghi chú|Trạng thái đơn|In lại)": người khác vừa sửa — giờ là "([\s\S]*?)"(?=; Không lưu "|$)/g
  const phan: string[] = []
  let khop = ''
  for (const m of than.matchAll(mau)) {
    phan.push(chu('tt.xd_khong_luu', { cot: chu(COT_XD[m[1]!]!), hien: m[2]! }))
    khop += (khop ? '; ' : '') + m[0]
  }
  return phan.length && khop === than ? phan.join('; ') + chu('tt.xd_nap_lai') : v
}
