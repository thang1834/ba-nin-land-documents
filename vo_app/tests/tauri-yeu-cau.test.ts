// Việc bản web xin trang của app làm, đọc từ chuỗi hỏi (src/tauri.ts readShellRequest — app 0.6.0: ve_vo chuyển cửa sổ về trang của app
// kèm ?viec=…&du_lieu=…). Việc lạ không được làm.
import { describe, expect, it } from 'vitest'
import { readShellRequest } from '../src/tauri'

describe('readShellRequest', () => {
  it('đọc đúng việc + dữ liệu; không có / việc lạ → null', () => {
    expect(readShellRequest('?viec=dang_xuat&du_lieu=')).toEqual({ task: 'dang_xuat', data: '' })
    expect(readShellRequest('?viec=doi_may_chu&du_lieu=https%3A%2F%2Fa.example.vn%2F%3Fx%3D1')).toEqual({ task: 'doi_may_chu', data: 'https://a.example.vn/?x=1' })
    expect(readShellRequest('?viec=cap_nhat')).toEqual({ task: 'cap_nhat', data: '' })
    expect(readShellRequest('')).toBeNull()
    expect(readShellRequest('?viec=xoa_het')).toBeNull()
    expect(readShellRequest('?viec=chon_thu_muc')).toBeNull()                  // app 0.7.0 bỏ Thư mục Bá Nin
    expect(readShellRequest('?viec=')).toBeNull()
  })
})
