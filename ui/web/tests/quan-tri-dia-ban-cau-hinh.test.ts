// Logic thuần của tab Quy đổi tờ và Địa chỉ 2 cấp (trang Quản trị địa bàn, 12/11/2026): bảng của máy chủ ↔ form, đúng hình dạng một mục
// của config.QUY_DOI_TO / DIA_CHI_2_CAP (máy chủ kiểm và chuẩn hóa lại).
import { describe, expect, it } from 'vitest'
import { bangQuyDoi, cauHinhDiaChi, formDiaChi, formQuyDoi, khoangMoi, kinhGui, tachCap, thonDoiMoi, xaCuMoi } from '../src/components/quan_tri_dia_ban/cau-hinh'

describe('quy đổi tờ', () => {
  it('bảng theo xã cũ → form → bảng: giữ xã mới, khoảng tờ, tờ đã đổi số thửa, thôn → xã cũ; thôn chưa chọn không gửi', () => {
    const bang = { xa_moi: 'Cẩm Lý', thon_xa_cu: { 'An Đức': 'Đan Hội' }, xa_cu: [
      { ten: 'Cẩm Lý', to_tu: 1, to_den: 250, cong: 0 }, { ten: 'Đan Hội', to_tu: 1, to_den: 74, cong: 176, to_doi_thua: [226, 227] }] }
    const f = formQuyDoi(bang, ['An Đức', 'Chợ Sa'])
    expect(f.kieu).toBe('xa_cu')
    expect(f.thonXaCu).toEqual({ 'An Đức': 'Đan Hội', 'Chợ Sa': '' })
    expect(f.xaCu[1]).toMatchObject({ ten: 'Đan Hội', to_tu: '1', to_den: '74', cong: '176', to_doi_thua: '226, 227' })
    expect(bangQuyDoi(f)).toEqual({ xa_moi: 'Cẩm Lý', thon_xa_cu: { 'An Đức': 'Đan Hội' }, xa_cu: [
      { ten: 'Cẩm Lý', to_tu: '1', to_den: '250', cong: '0' }, { ten: 'Đan Hội', to_tu: '1', to_den: '74', cong: '176', to_doi_thua: '226, 227' }] })
  })

  it('một bảng chung; dòng trống bỏ, cộng để trống là 0; kiểu "chưa có bảng" gửi {}', () => {
    const f = formQuyDoi({ mac_dinh: [{ to_tu: 1, to_den: 54, cong: 100 }] }, [])
    expect(f.kieu).toBe('chung')
    f.chung.push(khoangMoi(), { ...khoangMoi(), to_tu: '55', to_den: '9999' })
    expect(bangQuyDoi(f)).toEqual({ mac_dinh: [{ to_tu: '1', to_den: '54', cong: '100' }, { to_tu: '55', to_den: '9999', cong: 0 }] })
    f.kieu = 'khong'
    expect(bangQuyDoi(f)).toEqual({})
    expect(formQuyDoi({}, ['A'])).toMatchObject({ kieu: 'khong', chung: [], xaCu: [], thonXaCu: { A: '' } })
    f.kieu = 'xa_cu'
    f.xaCu.push(xaCuMoi())                                          // dòng xã cũ trống hoàn toàn: không gửi
    expect(bangQuyDoi(f)).toEqual({ xa_cu: [] })
  })
})

describe('địa chỉ 2 cấp', () => {
  it('tách chữ cấp ở đầu tên; cấu hình ↔ form; dòng thôn đổi thiếu một bên thì bỏ', () => {
    expect(tachCap('Xã  Cẩm Lý', ['Xã', 'Phường', 'Đặc khu'])).toEqual({ cap: 'Xã', ten: 'Cẩm Lý' })
    expect(tachCap('đặc khu Vân Đồn', ['Xã', 'Phường', 'Đặc khu'])).toEqual({ cap: 'Đặc khu', ten: 'Vân Đồn' })
    expect(tachCap('Cẩm Lý', ['Xã'])).toEqual({ cap: '', ten: 'Cẩm Lý' })
    const c = { xa_moi: 'Xã Cẩm Lý', tinh_moi: 'Thành phố Bắc Ninh', xa_cu: ['Cẩm Lý', 'Vũ Xá'], thon_doi: { Triệu: 'An Đức' } }
    const f = formDiaChi(c, ['Xã', 'Phường', 'Đặc khu'], ['Thành phố', 'Tỉnh'], ['Bắc Ninh', 'Cẩm Lý'])
    expect(f).toMatchObject({ capXa: 'Xã', tenXa: 'Cẩm Lý', capTinh: 'Thành phố', tenTinh: 'Bắc Ninh', xaCu: ['Cẩm Lý', 'Vũ Xá'] })
    expect(kinhGui(f)).toBe('Ủy ban nhân dân xã Cẩm Lý')
    f.thonDoi.push(thonDoiMoi('Bưởi', ''), thonDoiMoi(' Dăm ', 'Vũ Xá'))
    expect(cauHinhDiaChi(f)).toEqual({ ...c, thon_doi: { Triệu: 'An Đức', Dăm: 'Vũ Xá' } })
  })

  it('thôn cũ tách về nhiều thôn mới: cấu hình ghi danh sách ↔ form mỗi thôn mới một dòng cùng tên thôn cũ', () => {
    const c = { xa_moi: 'Xã Cẩm Lý', tinh_moi: 'Thành phố Bắc Ninh', xa_cu: [], thon_doi: { 'Hoàng Lạt': ['Vũ Xá', 'Hoàng Lạt'], Dăm: 'Vũ Xá' } }
    const f = formDiaChi(c, ['Xã'], ['Thành phố'], [])
    expect(f.thonDoi.map(d => [d.cu, d.moi])).toEqual([['Hoàng Lạt', 'Vũ Xá'], ['Hoàng Lạt', 'Hoàng Lạt'], ['Dăm', 'Vũ Xá']])
    expect(cauHinhDiaChi(f)).toEqual(c)
    f.thonDoi.push(thonDoiMoi('Dăm', 'Vũ Xá'), thonDoiMoi(' Dăm ', 'Hoàng Lạt'))             // dòng lặp bỏ, dòng thêm thôn mới thành danh sách
    expect(cauHinhDiaChi(f).thon_doi).toEqual({ 'Hoàng Lạt': ['Vũ Xá', 'Hoàng Lạt'], Dăm: ['Vũ Xá', 'Hoàng Lạt'] })
  })

  it('địa bàn chưa khai: tên điền sẵn theo tên có dấu, cấp để trống → chưa có dòng Kính gửi', () => {
    const f = formDiaChi({}, ['Xã', 'Phường'], ['Thành phố', 'Tỉnh'], ['Bắc Ninh', 'Việt Yên'])
    expect(f).toMatchObject({ capXa: '', tenXa: 'Việt Yên', capTinh: '', tenTinh: 'Bắc Ninh', xaCu: [], thonDoi: [] })
    expect(kinhGui(f)).toBe('')
    f.capXa = 'Phường'
    f.capTinh = 'Thành phố'
    expect(cauHinhDiaChi(f)).toEqual({ xa_moi: 'Phường Việt Yên', tinh_moi: 'Thành phố Bắc Ninh', xa_cu: [], thon_doi: {} })
  })
})
