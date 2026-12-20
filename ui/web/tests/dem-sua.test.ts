// Đệm ô chưa lưu của bảng sửa được (thay test T1-101 / T1-102 / T1-107 phần trang của Streamlit — 05 mục 10 "Chỉ canh mẹo Streamlit").
import { describe, expect, it } from 'vitest'
import { boTrungSo, daSua, datO, dongPhu, giaTriO, kiemQuyTac, thanGui, xongLuu, type DemSua } from '../src/components/chung/dem-sua'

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

  it('Lưu xong: bỏ ô đã gửi; ô sửa tiếp trong lúc chờ còn, gốc thành giá trị vừa ghi (soát PR #141)', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', DONG, 'Ghi chú', 'gửi')
    datO(dem, '1_1', DONG, 'Xác minh chủ', 'Đã xác minh')
    const daGui = thanGui(dem)
    datO(dem, '1_1', DONG, 'Ghi chú', 'gõ thêm lúc chờ')               // sửa tiếp trong lúc máy chủ đang ghi
    datO(dem, '2_2', { 'Mã tờ-thửa': '2_2' }, 'Ghi chú', 'ô mới lúc chờ')
    xongLuu(dem, daGui, new Set(['1_1|Ghi chú', '1_1|Xác minh chủ']))
    expect(dem['1_1']!.o).toEqual({ 'Ghi chú': { goc: 'gửi', moi: 'gõ thêm lúc chờ' } })
    expect(dem['2_2']!.o['Ghi chú']!.moi).toBe('ô mới lúc chờ')
    const dem2: DemSua = {}
    datO(dem2, '1_1', DONG, 'Ghi chú', 'x')
    xongLuu(dem2, thanGui(dem2), new Set())                             // ô trùng / không còn: vẫn rời đệm như bản cũ
    expect(dem2).toEqual({})
  })

  it('sổ nạp lại đã mang đúng giá trị đang gõ → ô rời đệm (D.161)', () => {
    const dem: DemSua = {}
    datO(dem, '1_1', DONG, 'Ghi chú', 'mới')
    datO(dem, '1_1', DONG, 'Xác minh chủ', 'Đã xác minh')
    boTrungSo(dem, [{ ...DONG, 'Ghi chú': 'mới' }], 'Mã tờ-thửa')
    expect(Object.keys(dem['1_1']!.o)).toEqual(['Xác minh chủ'])
  })
  it('khóa/cột __proto__ không làm bẩn prototype (CodeQL prototype-polluting-assignment)', () => {
    const dem: DemSua = {}
    datO(dem, '__proto__', DONG, 'Ghi chú', 'x')
    datO(dem, '1_1', DONG, '__proto__', 'x')
    datO(dem, 'constructor', DONG, 'Ghi chú', 'x')
    expect(dem).toEqual({})
    expect(({} as Record<string, unknown>)['Ghi chú']).toBeUndefined()
    datO(dem, '1_1', DONG, 'Ghi chú', 'mới')
    expect(thanGui(dem)).toEqual({ '1_1': { 'Ghi chú': { goc: 'cũ', moi: 'mới' } } })
  })
})
