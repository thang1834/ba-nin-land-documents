import { describe, expect, it } from 'vitest'
import { boDongDaChon, chuoiThonCu, docThonCu, dongMoi, giuDongTrongCuoi, luaChonTo, thanGui } from '../src/components/quan_tri_dia_ban/bang-thon'

describe('bảng thôn (hộp Danh sách thôn / TDP)', () => {
  it('luôn có đúng một dòng trống cuối', () => {
    let ds = giuDongTrongCuoi([dongMoi('An Đức', ['232'], 3)])
    expect(ds.map(d => d.ten)).toEqual(['An Đức', ''])
    ds[1]!.ten = 'Chợ Sa'
    ds = giuDongTrongCuoi(ds)
    expect(ds.map(d => d.ten)).toEqual(['An Đức', 'Chợ Sa', ''])
    ds[1]!.ten = ''
    expect(giuDongTrongCuoi(ds).map(d => d.ten)).toEqual(['An Đức', ''])
    expect(giuDongTrongCuoi([]).length).toBe(1)
  })

  it('tích ô rồi bỏ; đổi tên giữ tờ; thân gửi bỏ dòng không tên', () => {
    const ds = giuDongTrongCuoi([dongMoi('A', ['1']), dongMoi('B', ['2', '3']), dongMoi('C')])
    ds[0]!.chon = true
    const con = boDongDaChon(ds)
    expect(con.map(d => d.ten)).toEqual(['B', 'C', ''])
    con[0]!.ten = 'B mới'
    expect(thanGui(con, ['Gợi ý'])).toEqual({ dong: [{ ten: 'B mới', to_ban_do: ['2', '3'], thon_cu: [] }, { ten: 'C', to_ban_do: [], thon_cu: [] }], them: ['Gợi ý'] })
  })

  it('lựa chọn cột Tờ: tờ đã đọc + tờ đã khai, xếp theo số, tờ chữ sau cùng', () => {
    expect(luaChonTo(['10', '2'], [dongMoi('A', ['234-236', '9'])])).toEqual(['2', '9', '10', '234-236'])
  })

  it('thôn cũ gộp vào: một ô chữ "Triệu: 26, 27; Bưởi" ↔ danh sách gửi máy chủ; dòng chỉ có thôn cũ chưa tính là dòng trống', () => {
    const ds = [{ ten: 'Triệu', to: ['26', '27'] }, { ten: 'Bưởi', to: [] }]
    expect(chuoiThonCu(ds)).toBe('Triệu: 26, 27; Bưởi')
    expect(docThonCu('Triệu: 26, 27; Bưởi')).toEqual(ds)
    expect(docThonCu('  Thôn  Cũ :30-32 5 ;; : 9 ; ')).toEqual([{ ten: 'Thôn Cũ', to: ['30-32', '5'] }, { ten: '', to: ['9'] }])
    expect(docThonCu('')).toEqual([])
    const d = dongMoi('An Đức', ['193'], 0, 'Triệu: 26')
    expect(thanGui([d], []).dong[0]).toEqual({ ten: 'An Đức', to_ban_do: ['193'], thon_cu: [{ ten: 'Triệu', to: ['26'] }] })
    expect(giuDongTrongCuoi([dongMoi('', [], 0, 'Triệu')]).length).toBe(2)
  })
})
