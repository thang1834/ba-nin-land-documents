import { describe, expect, it } from 'vitest'
import { boDongDaChon, dongMoi, giuDongTrongCuoi, luaChonTo, thanGui } from '../src/components/quan_tri_dia_ban/bang-thon'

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
    expect(thanGui(con, ['Gợi ý'])).toEqual({ dong: [{ ten: 'B mới', to_ban_do: ['2', '3'] }, { ten: 'C', to_ban_do: [] }], them: ['Gợi ý'] })
  })

  it('lựa chọn cột Tờ: tờ đã đọc + tờ đã khai, xếp theo số, tờ chữ sau cùng', () => {
    expect(luaChonTo(['10', '2'], [dongMoi('A', ['234-236', '9'])])).toEqual(['2', '9', '10', '234-236'])
  })
})
