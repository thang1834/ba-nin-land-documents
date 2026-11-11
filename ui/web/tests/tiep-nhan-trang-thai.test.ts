import { describe, expect, it } from 'vitest'
import { CAU_KHOA_VI_SAI_PIN, cauChuaNhan } from '../src/components/tiep_nhan/trang-thai-nhan'

describe('Tiếp nhận — câu khi chưa đang nhận (PR #160/#164)', () => {
  it('phiên bị đóng vì nhập sai PIN nhiều lần → ghi lý do thay "Chưa mở nhận hồ sơ"', () => {
    expect(cauChuaNhan('chay', true)).toBe(CAU_KHOA_VI_SAI_PIN)
    expect(cauChuaNhan('chay', false)).toBe('Chưa mở nhận hồ sơ')
    expect(cauChuaNhan('chay')).toBe('Chưa mở nhận hồ sơ')
  })
  it('máy chủ tắt / bận / khác gốc dữ liệu thắng cờ', () => {
    expect(cauChuaNhan('tat', true)).toBe('Máy chủ tiếp nhận chưa chạy')
    expect(cauChuaNhan('ban', true)).toBe('Máy chủ tiếp nhận đang bận')
    expect(cauChuaNhan('khac', true)).toBe('Máy chủ ở cổng tiếp nhận thuộc thư mục dữ liệu khác')
  })
})
