/** Cột của bảng dùng chung (BangDuLieu; BangChiDoc / BangTinh là vỏ của nó): khóa trường trong dòng, nhãn tiêu đề, `so` = canh phải +
 *  sắp theo số; `loc` = có ô lọc riêng của cột ở thanh công cụ ('chon': chọn trong các giá trị đang có, 'chu': gõ chữ); `an` = ẩn sẵn,
 *  bật lại ở menu Ẩn / hiện cột; `goiY` = chữ hiện khi rê chuột lên tiêu đề; `khongSap` = tiêu đề không bấm để sắp (cột ảnh, nút…).
 *  Ô do trang tự vẽ: slot `#o-<khoa>` của BangDuLieu (nhận `{ dong }`). */
export interface Cot {
  khoa: string
  nhan: string
  so?: boolean
  loc?: 'chon' | 'chu'
  an?: boolean
  goiY?: string
  khongSap?: boolean
}
