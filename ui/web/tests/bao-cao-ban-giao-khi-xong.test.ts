// Đánh dấu đã bàn giao khi xuất xong (CN-4, 29/11/2026): câu báo sau khi việc xuất xong theo ket_qua.ban_giao của máy chủ.
import { describe, expect, it } from 'vitest'
import { CAU_KHONG_CO_GOI, CAU_XUAT_HUY, CAU_XUAT_LOI, cauBanGiaoKhiXong, ketThucXuat } from '../src/components/ra_soat_ocr/bao-cao-tt'
import { chu } from '../src/ngon-ngu'  // CAU_* là khóa rsbc.* (#1046 đợt 16), câu tiếng Việt qua chu()

describe('cauBanGiaoKhiXong', () => {
  it('đã đánh dấu / bỏ qua kèm lý do / không xin', () => {
    expect(cauBanGiaoKhiXong({ ten: 'a.xlsx', ban_giao: { so_ho_so: 1234, ngay: '2026-11-29' } }))
      .toEqual({ cau: 'Đã đánh dấu bàn giao 1.234 hồ sơ', muc: 'success' })
    expect(cauBanGiaoKhiXong({ ban_giao: { bo_qua: 'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao.' } }))
      .toEqual({ cau: 'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao.', muc: 'warning' })
    expect(cauBanGiaoKhiXong({ ten: 'a.xlsx' })).toBeNull()
    expect(cauBanGiaoKhiXong(null)).toBeNull()
  })
})

// kiểm chéo #920: thêm câu bàn giao từng làm câu lỗi "không xuất được" hiện ngay sau "Đã xuất" khi KHÔNG tích ô (ca thường nhất)
describe('ketThucXuat', () => {
  const xong = (ket_qua: Record<string, unknown>) => ({ trang_thai: 'xong' as const, loi: null, ket_qua })
  it('xong, không tích ô: chỉ "Đã xuất", không câu lỗi', () => {
    expect(ketThucXuat(xong({ ten: 'a.xlsx' }))).toEqual({ bao: [{ cau: 'Đã xuất a.xlsx', muc: 'success' }], loi: '' })
    expect(ketThucXuat(xong({ ten: 'a.xlsx', ho_so_kem: null }))).toEqual({ bao: [{ cau: chu(CAU_KHONG_CO_GOI), muc: 'warning', giay: 8 }], loi: '' })
  })
  it('xong, có tích ô: thêm câu đánh dấu / lý do không đánh dấu', () => {
    expect(ketThucXuat(xong({ ten: 'a.xlsx', ban_giao: { so_ho_so: 2, ngay: '2026-11-29' } }))).toEqual({
      bao: [{ cau: 'Đã xuất a.xlsx', muc: 'success' }, { cau: 'Đã đánh dấu bàn giao 2 hồ sơ', muc: 'success' }], loi: '' })
    expect(ketThucXuat(xong({ ten: 'a.xlsx', ban_giao: { bo_qua: 'Chưa đạt.' } })).bao[1]).toEqual({ cau: 'Chưa đạt.', muc: 'warning', giay: 8 })
  })
  it('lỗi / hủy: chỉ câu lỗi, không báo nổi', () => {
    expect(ketThucXuat({ trang_thai: 'loi', loi: 'Còn 6 dòng chưa đạt chuẩn', ket_qua: null })).toEqual({ bao: [], loi: 'Còn 6 dòng chưa đạt chuẩn' })
    expect(ketThucXuat({ trang_thai: 'loi', loi: null, ket_qua: null })).toEqual({ bao: [], loi: chu(CAU_XUAT_LOI) })
    expect(ketThucXuat({ trang_thai: 'huy', loi: null, ket_qua: null })).toEqual({ bao: [], loi: chu(CAU_XUAT_HUY) })
  })
})
