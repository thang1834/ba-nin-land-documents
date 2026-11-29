// Đánh dấu đã bàn giao khi xuất xong (CN-4, 29/11/2026): câu báo sau khi việc xuất xong theo ket_qua.ban_giao của máy chủ.
import { describe, expect, it } from 'vitest'
import { cauBanGiaoKhiXong } from '../src/components/ra_soat_ocr/bao-cao-tt'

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
