// Ngôn ngữ vi/en vỏ app (#1046 đợt 149 + rà cuối 30/12/2026): mặc định tiếng Việt nguyên văn, đổi sang en lưu
// gtdd_ngon_ngu; câu lỗi cố định phần Rust/máy chủ dịch lúc hiện qua localizeShellError, câu lạ giữ nguyên văn.
import { beforeEach, describe, expect, it } from 'vitest'
import { text, toggleLanguage, language, localizeShellError } from '../src/ngon-ngu'

beforeEach(() => {
  localStorage.clear()
  language.value = 'vi'
})

describe('ngôn ngữ vỏ app', () => {
  it('mặc định tiếng Việt nguyên văn, tham số thay đúng chỗ', () => {
    expect(text('vo.dang_nhap_gmail')).toBe('Đăng nhập bằng Gmail')
    expect(text('vo.may_chu', { may_chu: 'https://app.banin.id.vn' })).toBe('Máy chủ: https://app.banin.id.vn')
    expect(text('vo.app_ban', { ban: '0.7.0' })).toBe('App bản 0.7.0')
  })

  it('đổi sang English rồi về, lựa chọn lưu localStorage', () => {
    expect(toggleLanguage()).toBe('en')
    expect(localStorage.getItem('gtdd_ngon_ngu')).toBe('en')
    expect(text('vo.dang_nhap_gmail')).toBe('Sign in with Gmail')
    expect(text('vo.thu_lai')).toBe('Try again')
    expect(toggleLanguage()).toBe('vi')
    expect(localStorage.getItem('gtdd_ngon_ngu')).toBe('vi')
    expect(text('vo.dang_xuat')).toBe('Đăng xuất')
  })

  it('localizeShellError: vi giữ nguyên văn, en dịch câu lỗi Rust/máy chủ, câu lạ nguyên văn (#1046 rà cuối)', () => {
    const connectionError = 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.'
    expect(localizeShellError(connectionError)).toBe(connectionError)
    expect(localizeShellError('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.')).toBe('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.')
    toggleLanguage()
    expect(localizeShellError(connectionError)).toBe('Could not connect to the central server — check your network and the address in the Settings tab.')
    expect(localizeShellError('Đã hủy đăng nhập.')).toBe('Sign-in cancelled.')
    expect(localizeShellError('Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.'))
      .toBe('This Gmail account has not been granted access to the system — ask an administrator to add it.')
    expect(localizeShellError('Máy chủ trung tâm báo lỗi (mã 503) — thử lại sau.'))
      .toBe('The central server reported an error (code 503) — try again later.')
    expect(localizeShellError('Câu lạ của app bản sau.')).toBe('Câu lạ của app bản sau.')
    expect(localizeShellError('')).toBe('')
    expect(localizeShellError(null)).toBe('')
  })

  it('nhãn nút sáng/tối đủ vi/en (#1047)', () => {
    expect(text('vo.che_do', { che_do: text('vo.che_do_he_thong') })).toBe('Chế độ giao diện: theo hệ thống (bấm để đổi)')
    expect(text('vo.che_do_sang')).toBe('sáng')
    expect(text('vo.che_do_toi')).toBe('tối')
    toggleLanguage()
    expect(text('vo.che_do', { che_do: text('vo.che_do_he_thong') })).toBe('Appearance: system (click to change)')
    expect(text('vo.che_do_sang')).toBe('light')
    expect(text('vo.che_do_toi')).toBe('dark')
  })
})
