import { describe, expect, it } from 'vitest'
import { cauDaChup, nhanTripod, phimTripod } from '../src/components/tiep_nhan/tripod'

const phim = (key: string, them: Partial<KeyboardEvent> = {}) => ({ key, ctrlKey: false, altKey: false, metaKey: false, shiftKey: false, repeat: false, ...them })

describe('Chế độ tripod — phần dùng chung của trang Tiếp nhận và Nhập đơn', () => {
  it('phím tắt: F8 / F9 trần; kèm phím bổ trợ, giữ phím lặp lại hay có hộp thoại mở thì bỏ qua', () => {
    expect(phimTripod(phim('F8'))).toBe('F8')
    expect(phimTripod(phim('F9'))).toBe('F9')
    expect(phimTripod(phim('F7'))).toBe('')
    expect(phimTripod(phim('Enter'))).toBe('')
    expect(phimTripod(phim('F8', { ctrlKey: true }))).toBe('')
    expect(phimTripod(phim('F8', { shiftKey: true }))).toBe('')
    expect(phimTripod(phim('F9', { altKey: true }))).toBe('')
    expect(phimTripod(phim('F9', { metaKey: true }))).toBe('')
    expect(phimTripod(phim('F8', { repeat: true }))).toBe('')            // giữ phím không chụp liên tiếp
    expect(phimTripod(phim('F8'), true)).toBe('')                        // hộp hỏi lại đang mở
  })

  it('nhãn điện thoại tripod: tên + loại ảnh + cỡ; chưa sẵn sàng thì rỗng', () => {
    expect(nhanTripod(null)).toBe('')
    expect(nhanTripod({ san_sang: false, ten: 'Máy A', rong: 4000, cao: 3000, kieu: 'anh' })).toBe('')
    expect(nhanTripod({ san_sang: true, ten: 'Máy A', rong: 4000, cao: 3000, kieu: 'anh' })).toBe('Máy A · ảnh chụp 4000×3000')
    expect(nhanTripod({ san_sang: true, ten: 'Máy B', rong: 1920, cao: 1080, kieu: 'khung' })).toBe('Máy B · khung hình video 1920×1080')
    expect(nhanTripod({ san_sang: true, ten: '', rong: 0, cao: 0, kieu: '' })).toBe('Điện thoại')
  })

  it('câu sau khi chụp ghi việc và cỡ ảnh gốc', () => {
    expect(cauDaChup('GCN trang 2', { rong: 4000, cao: 3000, kieu: 'anh', canh_bao: '' })).toBe('Đã chụp GCN trang 2 — ảnh chụp 4000×3000')
    expect(cauDaChup('mặt trước', { rong: 3840, cao: 2160, kieu: 'khung', canh_bao: '' })).toBe('Đã chụp mặt trước — khung hình video 3840×2160')
    expect(cauDaChup('mặt sau', { rong: 0, cao: 0, kieu: '', canh_bao: '' })).toBe('Đã chụp mặt sau')
    expect(cauDaChup('mặt sau', null)).toBe('Đã chụp mặt sau')
  })
})
