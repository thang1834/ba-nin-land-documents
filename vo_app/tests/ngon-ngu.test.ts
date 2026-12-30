// Ngôn ngữ vi/en vỏ app (#1046 đợt 149 + rà cuối 30/12/2026): mặc định tiếng Việt nguyên văn, đổi sang en lưu
// gtdd_ngon_ngu; câu lỗi cố định phần Rust/máy chủ dịch lúc hiện qua nhanLoiVo, câu lạ giữ nguyên văn.
import { beforeEach, describe, expect, it } from 'vitest'
import { chu, doiNgonNgu, ngonNgu, nhanLoiVo } from '../src/ngon-ngu'

beforeEach(() => {
  localStorage.clear()
  ngonNgu.value = 'vi'
})

describe('ngôn ngữ vỏ app', () => {
  it('mặc định tiếng Việt nguyên văn, tham số thay đúng chỗ', () => {
    expect(chu('vo.dang_nhap_gmail')).toBe('Đăng nhập bằng Gmail')
    expect(chu('vo.may_chu', { may_chu: 'https://app.banin.id.vn' })).toBe('Máy chủ: https://app.banin.id.vn')
    expect(chu('vo.app_ban', { ban: '0.7.0' })).toBe('App bản 0.7.0')
  })

  it('đổi sang English rồi về, lựa chọn lưu localStorage', () => {
    expect(doiNgonNgu()).toBe('en')
    expect(localStorage.getItem('gtdd_ngon_ngu')).toBe('en')
    expect(chu('vo.dang_nhap_gmail')).toBe('Sign in with Gmail')
    expect(chu('vo.thu_lai')).toBe('Try again')
    expect(doiNgonNgu()).toBe('vi')
    expect(localStorage.getItem('gtdd_ngon_ngu')).toBe('vi')
    expect(chu('vo.dang_xuat')).toBe('Đăng xuất')
  })

  it('nhanLoiVo: vi giữ nguyên văn, en dịch câu lỗi Rust/máy chủ, câu lạ nguyên văn (#1046 rà cuối)', () => {
    const matKetNoi = 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.'
    expect(nhanLoiVo(matKetNoi)).toBe(matKetNoi)
    expect(nhanLoiVo('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.')).toBe('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.')
    doiNgonNgu()
    expect(nhanLoiVo(matKetNoi)).toBe('Could not connect to the central server — check your network and the address in the Settings tab.')
    expect(nhanLoiVo('Đã hủy đăng nhập.')).toBe('Sign-in cancelled.')
    expect(nhanLoiVo('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.'))
      .toBe('This Gmail account has not been granted access to the system — ask an administrator to add it.')
    expect(nhanLoiVo('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.'))
      .toBe('The central server reported an error (code 503) — try again later.')
    expect(nhanLoiVo('Câu lạ của app bản sau.')).toBe('Câu lạ của app bản sau.')
    expect(nhanLoiVo('')).toBe('')
    expect(nhanLoiVo(null)).toBe('')
  })

  it('nhãn nút sáng/tối đủ vi/en (#1047)', () => {
    expect(chu('vo.che_do', { che_do: chu('vo.che_do_he_thong') })).toBe('Chế độ giao diện: theo hệ thống (bấm để đổi)')
    expect(chu('vo.che_do_sang')).toBe('sáng')
    expect(chu('vo.che_do_toi')).toBe('tối')
    doiNgonNgu()
    expect(chu('vo.che_do', { che_do: chu('vo.che_do_he_thong') })).toBe('Appearance: system (click to change)')
    expect(chu('vo.che_do_sang')).toBe('light')
    expect(chu('vo.che_do_toi')).toBe('dark')
  })
})
