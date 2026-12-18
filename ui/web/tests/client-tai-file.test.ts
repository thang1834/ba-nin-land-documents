// Tên file tải về từ Content-Disposition (api/client.ts tenTuHeader, #1041): ưu tiên filename*=UTF-8'' (tên có dấu),
// thiếu header thì tên dự phòng (mặc định tai_ve.bin ở trung-tam.ts), % hỏng không làm vỡ lượt tải.
import { describe, expect, it } from 'vitest'
import { tenTuHeader } from '../src/api/client'

describe('tenTuHeader', () => {
  it('ưu tiên filename* UTF-8 giữ nguyên tên có dấu', () => {
    const cd = 'attachment; filename="Mo Tho phan loai dat.xlsx"; '
      + "filename*=UTF-8''M%E1%BB%8F%20Th%E1%BB%95%20ph%C3%A2n%20lo%E1%BA%A1i%20%C4%91%E1%BA%A5t.xlsx"
    expect(tenTuHeader(cd, 'tai_ve.bin')).toBe('Mỏ Thổ phân loại đất.xlsx')
  })

  it('chỉ có filename ASCII thì dùng filename đó', () => {
    expect(tenTuHeader('attachment; filename="PHAN_LOAI_DAT.xlsx"', 'tai_ve.bin')).toBe('PHAN_LOAI_DAT.xlsx')
  })

  it('thiếu header / header không có tên thì dùng tên dự phòng có đuôi', () => {
    expect(tenTuHeader(null, 'tai_ve.bin')).toBe('tai_ve.bin')
    expect(tenTuHeader('attachment', 'tai_ve.bin')).toBe('tai_ve.bin')
  })

  it('% không hợp lệ trong tên thường giữ nguyên văn, không ném lỗi', () => {
    expect(tenTuHeader('attachment; filename="100%.xlsx"', 'tai_ve.bin')).toBe('100%.xlsx')
  })
})
