// Trang Nhập đơn — sắp lưới nhiều thửa theo Tờ, Thửa (27/11/2026): don.ts soCuaO, soSanhO, thuTuSap, sapBang, sapKhiLuu.
import { describe, expect, it } from 'vitest'
import { dongTrong, soCuaO, soSanhO, taoDon, thuTuSap, type DongThua, type MacDinh } from '../src/components/nhap_don/don'

const MD: MacDinh = {
  dia_ban: 't/a', mau: [{ ma: 'nnN', nhan: 'Nông nghiệp nhiều thửa' }], hom_nay: '2026-11-27', dia_chi_thon: [], dia_chi_mac_dinh: '',
  loai_dat: { dat_o: [], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: '', nn1: '', nnN: '' }, thoi_han: [], nguon_goc: [],
  giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai: false, goi_y_to: '',
}
const goi = { get: <T,>() => Promise.resolve(MD as unknown as T), post: <T,>() => new Promise<T>(() => undefined) }
const dong = (to: string, thua: string, them: Partial<DongThua> = {}): DongThua => ({ ...dongTrong(), to, thua, ...them })

describe('so ô', () => {
  it('đọc số ở đầu ô (diện tích dấu phẩy, nghìn có dấu chấm); chữ → null', () => {
    expect([soCuaO('12'), soCuaO(' 5a'), soCuaO('1436,3'), soCuaO('1.436,3'), soCuaO('300.5'), soCuaO('abc'), soCuaO('')])
      .toEqual([12, 5, 1436.3, 1436.3, 300.5, null, null])
  })
  it('so như số, ô trống cuối, số trước chữ', () => {
    const ds = ['100', '', '12', '5a', '5', 'b', '2']
    expect([...ds].sort(soSanhO)).toEqual(['2', '5', '5a', '12', '100', 'b', ''])
  })
})

describe('thuTuSap', () => {
  const bang = [dong('3', '10'), dong('12', '1'), dong('', '7'), dongTrong(), dong('3', '2'), dong('3', '', { dien_tich: '50' })]
  it('mặc định Tờ rồi Thửa; ô Tờ trống và dòng chưa nhập xuống cuối (dòng chưa nhập giữ thứ tự)', () => {
    expect(thuTuSap(bang)).toEqual([4, 0, 5, 1, 2, 3])
  })
  it('theo cột khác, giảm dần: ô trống vẫn cuối; bằng nhau thì theo Tờ, Thửa', () => {
    expect(thuTuSap(bang, 'thua', true)).toEqual([0, 2, 4, 1, 5, 3])
    expect(thuTuSap(bang, 'dien_tich')).toEqual([5, 4, 0, 1, 2, 3])
  })
})

describe('taoDon: sắp khi Lưu', () => {
  it('đơn nhiều thửa sắp theo Tờ, Thửa; ghi nhớ tự điền đi theo dòng; đơn một thửa không đụng', async () => {
    const d = taoDon(goi, { kho: null })
    await d.napMacDinh(false)
    d.f.mau = 'nnN'
    d.f.bang = [dong('5', '2', { dien_tich: '10' }), dong('1', '9'), dongTrong()]
    d.sapKhiLuu()
    expect(d.f.bang.map(r => `${r.to}/${r.thua}`)).toEqual(['1/9', '5/2', '/'])
    expect(d.sapBang()).toBe(false)                                    // đã đúng thứ tự: không đổi
    expect(d.sapBang('dien_tich', true)).toBe(true)
    expect(d.f.bang.map(r => r.dien_tich)).toEqual(['10', '', ''])
    d.f.mau = 'nn1'
    d.f.bang = [dong('5', '2'), dong('1', '9')]
    d.sapKhiLuu()
    expect(d.f.bang.map(r => r.to)).toEqual(['5', '1'])
  })
})
