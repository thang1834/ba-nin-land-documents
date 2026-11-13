// Bảng thôn của trang Quản trị (mục Thôn / TDP): bảng chỉ đọc, sửa / thêm / bỏ qua hộp — form của hộp ↔ dòng, thân gửi cả bảng.
import { describe, expect, it } from 'vitest'
import { apForm, chuoiThonCu, docThonCu, dongMoiXa, formThon, luaChonTo, MOI_XA, tenXaThon, thanGui, type DongThon, type XaThon }
  from '../src/components/quan_tri_dia_ban/bang-thon'

const thon = (ten: string, to: string[] = [], soHoSo = 0, cu: DongThon['thon_cu'] = [], tenCu: string[] = []): DongThon =>
  ({ ten, to_ban_do: to, thon_cu: cu, ten_cu: tenCu, so_ho_so: soHoSo })

describe('bảng thôn (mục Thôn / TDP)', () => {
  const ds = [thon('An Đức', ['193', '196', '197'], 693, [{ ten: 'Triệu', to: ['26', '27', '34'] }, { ten: 'Bưởi', to: [] }], ['Triệu', 'Bưởi']),
    thon('Chợ Sa', ['70'])]

  it('form của hộp sửa lấy từ dòng; thêm mới là form trống (kèm tên gợi ý); form mang mã xã của bảng', () => {
    expect(formThon(ds, 0, '', 'bac_ninh/cam_ly')).toEqual({ dia_ban: 'bac_ninh/cam_ly', vi_tri: 0, ten: 'An Đức', to_ban_do: ['193', '196', '197'],
      thon_cu: 'Triệu: 26-27, 34; Bưởi', ten_cu: ['Triệu', 'Bưởi'] })
    expect(formThon(ds, -1)).toEqual({ dia_ban: '', vi_tri: -1, ten: '', to_ban_do: [], thon_cu: '', ten_cu: [] })
    expect(formThon(ds, -1, 'Tứ Sơn').ten).toBe('Tứ Sơn')
    const f = formThon(ds, 0)
    f.to_ban_do.push('250')
    f.ten_cu.push('Hòn Tròn')
    expect(ds[0]!.to_ban_do).toEqual(['193', '196', '197'])                 // form là bản sao, bảng chưa đổi cho tới khi lưu
    expect(ds[0]!.ten_cu).toEqual(['Triệu', 'Bưởi'])
  })

  it('áp form: sửa đúng dòng (đổi tên giữ số hồ sơ của dòng), thêm cuối bảng; form chưa có tên thì bảng giữ nguyên', () => {
    const sua = apForm(ds, { dia_ban: '', vi_tri: 1, ten: 'Chợ Sa mới', to_ban_do: ['70', '71-73'], thon_cu: 'Hòn Tròn: 70', ten_cu: ['Hòn Tròn'] })
    expect(sua.map(d => d.ten)).toEqual(['An Đức', 'Chợ Sa mới'])
    expect(sua[1]).toEqual({ ten: 'Chợ Sa mới', to_ban_do: ['70', '71-73'], thon_cu: [{ ten: 'Hòn Tròn', to: ['70'] }], ten_cu: ['Hòn Tròn'],
      so_ho_so: 0 })
    expect(apForm(ds, { dia_ban: '', vi_tri: 0, ten: 'An Đức', to_ban_do: [], thon_cu: '', ten_cu: [] })[0]!.so_ho_so).toBe(693)
    const them = apForm(ds, { dia_ban: '', vi_tri: -1, ten: 'Tứ Sơn', to_ban_do: ['2'], thon_cu: '', ten_cu: [] })
    expect(them.map(d => d.ten)).toEqual(['An Đức', 'Chợ Sa', 'Tứ Sơn'])
    expect(apForm(ds, { dia_ban: '', vi_tri: -1, ten: '  ', to_ban_do: ['2'], thon_cu: '', ten_cu: [] })).toBe(ds)
  })

  it('thân gửi là cả bảng của một xã (kèm mã xã; rỗng = địa bàn đang làm), bỏ dòng không tên', () => {
    expect(thanGui([...ds, thon(' ')], 'bac_ninh/cam_ly')).toEqual({ dong: [
      { ten: 'An Đức', to_ban_do: ['193', '196', '197'], thon_cu: [{ ten: 'Triệu', to: ['26', '27', '34'] }, { ten: 'Bưởi', to: [] }],
        ten_cu: ['Triệu', 'Bưởi'] },
      { ten: 'Chợ Sa', to_ban_do: ['70'], thon_cu: [], ten_cu: [] }], them: [], dia_ban: 'bac_ninh/cam_ly' })
    expect(thanGui([]).dia_ban).toBe('')
  })

  it('bảng gộp mọi xã: dòng mang mã xã, tên xã kèm cấp và chỉ số trong bảng của xã; lọc theo một xã', () => {
    const xa = (ma: string, cap: string, ten: string, dong: DongThon[]): XaThon => ({ ma, ten_xa: ten, cap_xa: cap, ten_tinh: 'Bắc Ninh', loi: '', co_dia_chi: false,
      dong, to_chon: [], goi_y: [], ghi_chu: [] })
    const moi = [xa('bac_ninh/cam_ly', 'Xã', 'Cẩm Lý', ds), xa('bac_ninh/viet_yen', '', 'Việt Yên', [thon('Tổ 1')])]
    expect(dongMoiXa(moi).map(d => [d.dia_ban, d.xa, d.ten, d.vi_tri])).toEqual([
      ['bac_ninh/cam_ly', 'Xã Cẩm Lý', 'An Đức', 0], ['bac_ninh/cam_ly', 'Xã Cẩm Lý', 'Chợ Sa', 1], ['bac_ninh/viet_yen', 'Việt Yên', 'Tổ 1', 0]])
    expect(dongMoiXa(moi, 'bac_ninh/viet_yen').map(d => d.ten)).toEqual(['Tổ 1'])
    expect(dongMoiXa(moi, MOI_XA)).toHaveLength(3)
    expect(dongMoiXa(moi)[0]!.so_ho_so).toBe(693)
    expect(tenXaThon({ cap_xa: 'Phường', ten_xa: 'Nếnh' })).toBe('Phường Nếnh')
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
