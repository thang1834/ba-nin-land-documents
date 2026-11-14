// Bảng Đối chiếu chủ của trang Nhập đơn (14/11/2026): thửa chọn hai tên khác nhau, dòng khác cách viết, nhãn ngày, câu toast sau khi lưu.
import { describe, expect, it } from 'vitest'
import { cauLechChu, dongKhacCachViet, nhanNgay, thuaTrungTen, type DongLech } from '../src/components/nhap_don/doi-chieu'

const dong = (id: string, ma: string, ten: string, kieu: DongLech['kieu'] = 'khac_nguoi'): DongLech => ({
  id, ma_thua: ma, to: ma.split('_')[0]!, thua: ma.split('_')[1]!, sheet: 'Đất khác', tdp: 'A', chu_hien: 'X', ten_don: ten, kieu,
  nhan_kieu: '', don_id: id, ma_don: 'M', thon: 'T', ngay: '2026-11-14', ten_khac: [],
})

describe('đối chiếu chủ', () => {
  const ds = [dong('a', '9_8', 'Lê Văn Q', 'nhieu_don'), dong('b', '9_8', 'Hoàng Văn R', 'nhieu_don'), dong('c', '9_6', 'Nguyễn Văn A', 'khac_cach_viet'),
    dong('d', '9_7', 'lê văn q'), dong('e', '9_7', 'Lê Văn Q')]
  it('thửa đang chọn hai tên khác nhau', () => {
    expect(thuaTrungTen(ds, ['a', 'b', 'c'])).toEqual(['9_8'])
    expect(thuaTrungTen(ds, ['a', 'c', 'd', 'e'])).toEqual([])          // cùng tên khác hoa / thường: không tính
    expect(thuaTrungTen(ds, [])).toEqual([])
  })
  it('dòng khác cách viết', () => {
    expect(dongKhacCachViet(ds)).toEqual(['c'])
  })
  it('nhãn ngày và câu toast', () => {
    expect(nhanNgay('2026-11-09')).toBe('09.11.26')
    expect(nhanNgay('')).toBe('')
    expect(cauLechChu(2)).toBe('2 thửa khác tên với danh sách phân loại — xem bảng Đối chiếu chủ (nút ở cột Theo ngày)')
    expect(cauLechChu(0)).toBe('')
  })
})
