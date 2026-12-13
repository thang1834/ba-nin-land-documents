// Điền nhanh tờ thửa của trang Nhập đơn (14/12/2026 — components/nhap_don/dien-nhanh.ts): mỗi dòng một thửa "tờ thửa",
// viết "1 2" hoặc "1_2" đều là tờ 1 thửa 2, như bản mobile.
import { describe, expect, it } from 'vitest'
import { docDienNhanh } from '../src/components/nhap_don/dien-nhanh'

describe('đọc dòng điền nhanh (docDienNhanh)', () => {
  it('"1 2" và "1_2" đều là tờ 1 thửa 2; mỗi dòng một thửa', () => {
    expect(docDienNhanh('1 2\n1_2\n236 358')).toEqual([
      { to: '1', thua: '2', dien_tich: '' },
      { to: '1', thua: '2', dien_tich: '' },
      { to: '236', thua: '358', dien_tich: '' },
    ])
  })

  it('diện tích là số thứ ba, dấu chấm thập phân đổi thành phẩy', () => {
    expect(docDienNhanh('12 345 550,2\n12_346 237.8\n12\t347\t520')).toEqual([
      { to: '12', thua: '345', dien_tich: '550,2' },
      { to: '12', thua: '346', dien_tich: '237,8' },
      { to: '12', thua: '347', dien_tich: '520' },
    ])
  })

  it('bỏ số thứ tự đầu dòng, dòng tiêu đề, dòng Tổng, dòng trống và chữ xứ đồng', () => {
    expect(docDienNhanh('STT Tờ Thửa Diện tích\n1. 12 345 550,2 Đồng Dù\n2) 12_346\n\nTổng 2 thửa')).toEqual([
      { to: '12', thua: '345', dien_tich: '550,2' },
      { to: '12', thua: '346', dien_tich: '' },
    ])
  })

  it('dòng thiếu tờ hoặc thửa bị bỏ qua', () => {
    expect(docDienNhanh('12\nabc\n12 345')).toEqual([{ to: '12', thua: '345', dien_tich: '' }])
  })
})
