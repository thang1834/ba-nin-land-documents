// Logic thuần của tab Quy đổi tờ và Địa chỉ 2 cấp (trang Quản trị địa bàn, 12/11/2026): bảng của máy chủ ↔ form, đúng hình dạng một mục
// của config.QUY_DOI_TO / DIA_CHI_2_CAP (máy chủ kiểm và chuẩn hóa lại).
import { describe, expect, it } from 'vitest'
import { bangQuyDoi, formQuyDoi, khoangMoi, xaCuMoi } from '../src/components/quan_tri_dia_ban/cau-hinh'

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
