// Đệm ô chưa lưu của bảng sửa được (thay test T1-101 / T1-102 / T1-107 phần trang của Streamlit — 05 mục 10 "Chỉ canh mẹo Streamlit").
import { describe, expect, it } from 'vitest'
import { daSua, datO, dongPhu, giaTriO, kiemQuyTac, thanGui, type DemSua } from '../src/components/chung/dem-sua'

const DONG = { 'Mã tờ-thửa': '1_1', 'Ghi chú': 'cũ', 'Xác minh chủ': 'Chưa xác minh' }

describe('dem-sua', () => {
  it('giữ giá trị gốc lúc bắt đầu sửa, sửa tiếp không đổi gốc (D.160)', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', DONG, 'Ghi chú', 'mới 1')
    datO(dem, '1_1', { ...DONG, 'Ghi chú': 'sổ đổi ngoài' }, 'Ghi chú', 'mới 2')
    expect(dem['1_1']!.o['Ghi chú']).toEqual({ goc: 'cũ', moi: 'mới 2' })
    expect(thanGui(dem)).toEqual({ '1_1': { 'Ghi chú': { goc: 'cũ', moi: 'mới 2' } } })
  })

  it('sửa về đúng giá trị gốc → rời đệm (D.161); NFC + cắt khoảng trắng', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', DONG, 'Ghi chú', 'x')
    datO(dem, '1_1', DONG, 'Ghi chú', ' cũ ')
    expect(dem).toEqual({})
    datO(dem, '1_1', { ...DONG, 'Ghi chú': 'Việt' }, 'Ghi chú', 'Việt'.normalize('NFD'))
    expect(dem).toEqual({})
  })

  it('ô đang sửa phủ lên giá trị sổ; dòng phủ để kiểm quy tắc (D.193, D.195)', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', DONG, 'Xác minh chủ', 'Đã xác minh')
    expect(giaTriO(dem, '1_1', DONG, 'Xác minh chủ')).toBe('Đã xác minh')
    expect(giaTriO(dem, '1_1', DONG, 'Ghi chú')).toBe('cũ')
    expect(daSua(dem, '1_1', 'Xác minh chủ') && !daSua(dem, '1_1', 'Ghi chú')).toBe(true)
    expect(kiemQuyTac(dongPhu(dem['1_1']!))).toBe('Đã xác minh nhưng trống chủ sử dụng')
    expect(kiemQuyTac({ 'Tình trạng cấp GCN': 'Chưa cấp', 'Đã thu GCN': 'Chưa' })).toBe('Chưa cấp GCN → Đã thu GCN phải là Không áp dụng')
    expect(kiemQuyTac({ 'Tình trạng giấy': 'Báo mất' })).toBe('Báo mất: ghi lý do chưa thu, không đánh Không áp dụng')
    expect(kiemQuyTac(DONG)).toBe('')
  })
})
