// Hồ sơ phiên đơn ĐKĐĐ ở cột Theo ngày của trang Nhập đơn (18/11/2026 — ho-so-ddk.ts): dòng phụ, chữ rê chuột, nhãn mục ngày (mục gộp
// "Trước 17.11" lấy nhãn máy chủ gửi).
import { describe, expect, it } from 'vitest'
import { cauHoSo, type HoSoDdk, KHOA_TRUOC, nhanMucNgay, nhanPhuHoSo } from '../src/components/nhap_don/ho-so-ddk'
import { nhanNgay } from '../src/components/tiep_nhan/trung-tam'

const hs = (them: Partial<HoSoDdk> = {}): HoSoDdk => ({
  id: 'ddk_an_duc/CHUACOGIAY_07519_1_3', ma: 'CHUACOGIAY_07519_1_3', ho_ten: 'NGƯỜI GIẢ', thon: 'An Đức', phien: 'ddk_an_duc', so_thua: 2,
  luc: '2026-11-17T12:40:00', khoa: '2026-11-17', gio: '12:40', co_don: true, co_gt: true, ...them,
})

describe('hồ sơ phiên đơn ở cột Theo ngày (ho-so-ddk.ts)', () => {
  it('dòng phụ: giờ · thôn · số thửa; thiếu CCCD; kết quả tìm ghi ngày thay giờ', () => {
    expect(nhanPhuHoSo(hs())).toBe('12:40 · An Đức · 2 thửa')
    expect(nhanPhuHoSo(hs({ gio: '', so_thua: 0, co_gt: false }))).toBe('An Đức · thiếu CCCD')
    expect(nhanPhuHoSo(hs(), '17.11.26')).toBe('17.11.26 · An Đức · 2 thửa')
  })

  it('rê chuột: họ tên, mã, phiên, cách mở', () => {
    expect(cauHoSo(hs())).toBe('NGƯỜI GIẢ\nCHUACOGIAY_07519_1_3\nPhiên ddk_an_duc\nBấm: mở PDF đơn · chuột phải: PDF CCCD')
    expect(cauHoSo(hs({ ho_ten: '', co_don: false })).endsWith('Chưa có PDF đơn')).toBe(true)
  })

  it('nhãn mục ngày: mục gộp theo máy chủ, ngày thường dd.mm.yy', () => {
    expect(nhanMucNgay({ ngay: KHOA_TRUOC, nhan: 'Trước 17.11' }, nhanNgay)).toBe('Trước 17.11')
    expect(nhanMucNgay({ ngay: KHOA_TRUOC }, nhanNgay)).toBe('Trước 17.11')
    expect(nhanMucNgay({ ngay: '2026-11-17' }, nhanNgay)).toBe('17.11.26')
  })
})
