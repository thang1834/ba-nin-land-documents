// Chữ cấp đơn vị (components/chung/cap-don-vi.ts): cấp THẬT máy chủ trả (cap_tinh / cap_xa), chưa biết thì chữ chung.
import { afterEach, describe, expect, it } from 'vitest'
import { datNgonNgu } from '../src/ngon-ngu'
import { chuCaXa, chuThon, capXaChung, chuThonNho, chuTinh, chuXa, NHAN_THON, NHAN_XA } from '../src/components/chung/cap-don-vi'

describe('chữ cấp đơn vị (cap-don-vi)', () => {
  afterEach(() => datNgonNgu('vi'))
  it('cấp thật khi máy chủ biết, chữ chung khi chưa biết; thôn theo cấp của địa bàn', () => {
    expect([chuTinh('Thành phố'), chuTinh('Tỉnh'), chuTinh(''), chuTinh(undefined)]).toEqual(['Thành phố', 'Tỉnh', 'Tỉnh / TP', 'Tỉnh / TP'])
    expect([chuXa('Xã'), chuXa('Phường'), chuXa('Đặc khu'), chuXa('')]).toEqual(['Xã', 'Phường', 'Đặc khu', NHAN_XA])
    expect([chuThon('Xã'), chuThon('Phường'), chuThon('Đặc khu'), chuThon(''), chuThon(null)]).toEqual(['Thôn', 'TDP', NHAN_THON, NHAN_THON, NHAN_THON])
  })
  it('giữa câu: thôn / TDP / thôn / TDP; bảng nhiều địa bàn: cùng cấp thì chữ cấp đó, lẫn thì chữ chung', () => {
    expect([chuThonNho('Xã'), chuThonNho('Phường'), chuThonNho('Đặc khu'), chuThonNho('')]).toEqual(['thôn', 'TDP', 'thôn / TDP', 'thôn / TDP'])
    expect([capXaChung(['Xã', 'Xã']), capXaChung(['Phường']), capXaChung(['Xã', 'Phường']), capXaChung(['Xã', '']), capXaChung([])])
      .toEqual(['Xã', 'Phường', '', '', ''])
    expect(chuThon(capXaChung(['Xã', 'Phường']))).toBe(NHAN_THON)
    expect([chuCaXa('Phường'), chuCaXa('Xã'), chuCaXa('Đặc khu'), chuCaXa('')]).toEqual(['cả phường', 'cả xã', 'cả xã', 'cả xã'])
  })
  it('English (#1046): cấp đã biết dịch đủ, cấp lạ giữ chữ máy chủ, giữa câu viết thường', () => {
    datNgonNgu('en')
    expect([chuTinh('Thành phố'), chuTinh('Tỉnh'), chuTinh(''), chuTinh('Khu mới')]).toEqual(['City', 'Province', 'Province / city', 'Khu mới'])
    expect([chuXa('Xã'), chuXa('Phường'), chuXa('Đặc khu'), chuXa('')]).toEqual(['Commune', 'Ward', 'Special zone', 'Ward / commune'])
    expect([chuThon('Xã'), chuThon('Phường'), chuThon('')]).toEqual(['Village', 'Residential group', 'Village / residential group'])
    expect([chuThonNho('Xã'), chuThonNho('Phường'), chuThonNho('')]).toEqual(['village', 'residential group', 'village / residential group'])
    expect([chuCaXa('Phường'), chuCaXa('Xã')]).toEqual(['whole ward', 'whole commune'])
  })
})
