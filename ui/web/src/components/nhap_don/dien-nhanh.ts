// Điền nhanh tờ thửa của trang Nhập đơn (14/12/2026 — người dùng: như bản mobile, mỗi tờ thửa một dòng, viết "1 2" hoặc
// "1_2" là tờ 1 thửa 2). Hộp gõ/dán nhiều dòng ở lưới Nông nghiệp nhiều thửa (pages/nhap_don.vue); dòng đọc được áp vào
// bảng bằng apDungPhieu (phieu-ke-thua.ts) như phiếu kê thửa: điền dòng trống trước, thiếu thì thêm dòng, bỏ thửa đã có.
export interface DongDienNhanh { to: string; thua: string; dien_tich: string }

export const NUT_DIEN_NHANH = 'Điền nhanh tờ thửa'
export const GOI_Y_DIEN_NHANH = 'Mỗi dòng một thửa: tờ thửa (vd 1 2 hoặc 1_2), thêm diện tích nếu có (vd 1 2 550,2). Dán cả cột từ Excel cũng được.'

/** Đọc các dòng gõ/dán nhanh: mỗi dòng một thửa "tờ thửa [diện tích]", ngăn bằng dấu cách, tab, "_", ";" hoặc "|".
 *  Số thứ tự đầu dòng ("1.", "1)") bị bỏ; dòng tiêu đề, dòng Tổng/Cộng, dòng thiếu tờ hoặc thửa bị bỏ qua;
 *  chữ khác trong dòng (xứ đồng chép theo) bị bỏ qua. Diện tích nhận "550,2" / "550.2" / "550", dấu chấm đổi thành phẩy. */
export function docDienNhanh(chu: string): DongDienNhanh[] {
  const ds: DongDienNhanh[] = []
  for (const dongTho of chu.split(/\r?\n/)) {
    const dong = dongTho.trim()
    if (!dong) continue
    const thuong = dong.toLowerCase()
    if (thuong.startsWith('tổng') || thuong.startsWith('cộng')) continue
    if (!/\d/.test(dong)) continue                                  // dòng tiêu đề / chữ thuần
    const o = dong.replace(/^\d+[.)]\s+/, '').split(/[\s;|_]+/).filter(Boolean)
    const so = o.filter(x => /^\d+(?:[.,]\d+)?$/.test(x))
    const [to, thua, dienTich] = so
    if (!to || !thua || /[.,]/.test(to) || /[.,]/.test(thua)) continue
    ds.push({ to, thua, dien_tich: dienTich ? dienTich.replace('.', ',') : '' })
  }
  return ds
}
