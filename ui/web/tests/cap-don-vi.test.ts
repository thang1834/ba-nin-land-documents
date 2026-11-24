// Chữ cấp đơn vị (components/chung/cap-don-vi.ts): cấp THẬT máy chủ trả (cap_tinh / cap_xa), chưa biết thì chữ chung.
import { describe, expect, it } from 'vitest'
import { chuThon, chuTinh, chuXa, NHAN_THON, NHAN_XA } from '../src/components/chung/cap-don-vi'

describe('chữ cấp đơn vị (cap-don-vi)', () => {
  it('cấp thật khi máy chủ biết, chữ chung khi chưa biết; thôn theo cấp của địa bàn', () => {
    expect([chuTinh('Thành phố'), chuTinh('Tỉnh'), chuTinh(''), chuTinh(undefined)]).toEqual(['Thành phố', 'Tỉnh', 'Tỉnh / TP', 'Tỉnh / TP'])
    expect([chuXa('Xã'), chuXa('Phường'), chuXa('Đặc khu'), chuXa('')]).toEqual(['Xã', 'Phường', 'Đặc khu', NHAN_XA])
    expect([chuThon('Xã'), chuThon('Phường'), chuThon('Đặc khu'), chuThon(''), chuThon(null)]).toEqual(['Thôn', 'TDP', NHAN_THON, NHAN_THON, NHAN_THON])
  })
})
