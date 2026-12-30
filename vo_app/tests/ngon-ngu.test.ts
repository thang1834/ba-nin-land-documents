// Ngôn ngữ vi/en vỏ app (#1046 đợt 149): mặc định tiếng Việt nguyên văn, đổi sang en lưu gtdd_ngon_ngu.
import { beforeEach, describe, expect, it } from 'vitest'
import { chu, doiNgonNgu, ngonNgu } from '../src/ngon-ngu'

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
