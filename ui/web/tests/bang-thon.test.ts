// Bảng thôn của trang Quản trị (mục Thôn / TDP): bảng chỉ đọc, sửa / thêm / bỏ qua hộp — form của hộp ↔ dòng, thân gửi cả bảng.
import { describe, expect, it } from 'vitest'
import { apForm, chuoiThonCu, docThonCu, formThon, luaChonTo, thanGui, type DongThon } from '../src/components/quan_tri_dia_ban/bang-thon'

const thon = (ten: string, to: string[] = [], soHoSo = 0, cu: DongThon['thon_cu'] = []): DongThon => ({ ten, to_ban_do: to, thon_cu: cu, so_ho_so: soHoSo })

describe('bảng thôn (mục Thôn / TDP)', () => {
  const ds = [thon('An Đức', ['193', '196', '197'], 693, [{ ten: 'Triệu', to: ['26', '27', '34'] }, { ten: 'Bưởi', to: [] }]), thon('Chợ Sa', ['70'])]

  it('form của hộp sửa lấy từ dòng; thêm mới là form trống (kèm tên gợi ý)', () => {
    expect(formThon(ds, 0)).toEqual({ vi_tri: 0, ten: 'An Đức', to_ban_do: ['193', '196', '197'], thon_cu: 'Triệu: 26-27, 34; Bưởi' })
    expect(formThon(ds, -1)).toEqual({ vi_tri: -1, ten: '', to_ban_do: [], thon_cu: '' })
    expect(formThon(ds, -1, 'Tứ Sơn').ten).toBe('Tứ Sơn')
    const f = formThon(ds, 0)
    f.to_ban_do.push('250')
    expect(ds[0]!.to_ban_do).toEqual(['193', '196', '197'])                 // form là bản sao, bảng chưa đổi cho tới khi lưu
  })

  it('áp form: sửa đúng dòng (đổi tên giữ số hồ sơ của dòng), thêm cuối bảng; form chưa có tên thì bảng giữ nguyên', () => {
    const sua = apForm(ds, { vi_tri: 1, ten: 'Chợ Sa mới', to_ban_do: ['70', '71-73'], thon_cu: 'Hòn Tròn: 70' })
    expect(sua.map(d => d.ten)).toEqual(['An Đức', 'Chợ Sa mới'])
    expect(sua[1]).toEqual({ ten: 'Chợ Sa mới', to_ban_do: ['70', '71-73'], thon_cu: [{ ten: 'Hòn Tròn', to: ['70'] }], so_ho_so: 0 })
    expect(apForm(ds, { vi_tri: 0, ten: 'An Đức', to_ban_do: [], thon_cu: '' })[0]!.so_ho_so).toBe(693)
    const them = apForm(ds, { vi_tri: -1, ten: 'Tứ Sơn', to_ban_do: ['2'], thon_cu: '' })
    expect(them.map(d => d.ten)).toEqual(['An Đức', 'Chợ Sa', 'Tứ Sơn'])
    expect(apForm(ds, { vi_tri: -1, ten: '  ', to_ban_do: ['2'], thon_cu: '' })).toBe(ds)
  })

  it('thân gửi là cả bảng, bỏ dòng không tên', () => {
    expect(thanGui([...ds, thon(' ')])).toEqual({ dong: [
      { ten: 'An Đức', to_ban_do: ['193', '196', '197'], thon_cu: [{ ten: 'Triệu', to: ['26', '27', '34'] }, { ten: 'Bưởi', to: [] }] },
      { ten: 'Chợ Sa', to_ban_do: ['70'], thon_cu: [] }], them: [] })
  })

  it('lựa chọn ô Tờ: tờ đã đọc + tờ đã khai + tờ đang chọn trong hộp, xếp theo số, tờ chữ sau cùng', () => {
    expect(luaChonTo(['10', '2'], [thon('A', ['234-236', '9'])], ['300'])).toEqual(['2', '9', '10', '300', '234-236'])
  })

  it('thôn cũ gộp vào: một ô chữ, tờ liền nhau gộp thành dãy ↔ danh sách gửi máy chủ', () => {
    expect(chuoiThonCu([{ ten: 'Triệu', to: ['26', '27'] }, { ten: 'Bưởi', to: [] }])).toBe('Triệu: 26-27; Bưởi')
    expect(docThonCu('Triệu: 26, 27; Bưởi')).toEqual([{ ten: 'Triệu', to: ['26', '27'] }, { ten: 'Bưởi', to: [] }])
    expect(docThonCu('  Thôn  Cũ :30-32 5 ;; : 9 ; ')).toEqual([{ ten: 'Thôn Cũ', to: ['30-32', '5'] }, { ten: '', to: ['9'] }])
    expect(docThonCu('')).toEqual([])
  })
})
