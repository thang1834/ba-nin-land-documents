// Việc bản web xin trang của app làm, đọc từ chuỗi hỏi (src/tauri.ts docYeuCau — app 0.6.0: ve_vo chuyển cửa sổ về trang của app
// kèm ?viec=…&du_lieu=…). Việc lạ không được làm.
import { describe, expect, it } from 'vitest'
import { docYeuCau } from '../src/tauri'

describe('docYeuCau', () => {
  it('đọc đúng việc + dữ liệu; không có / việc lạ → null', () => {
    expect(docYeuCau('?viec=dang_xuat&du_lieu=')).toEqual({ viec: 'dang_xuat', du_lieu: '' })
    expect(docYeuCau('?viec=doi_may_chu&du_lieu=https%3A%2F%2Fa.example.vn%2F%3Fx%3D1')).toEqual({ viec: 'doi_may_chu', du_lieu: 'https://a.example.vn/?x=1' })
    expect(docYeuCau('?viec=cap_nhat')).toEqual({ viec: 'cap_nhat', du_lieu: '' })
    expect(docYeuCau('')).toBeNull()
    expect(docYeuCau('?viec=xoa_het')).toBeNull()
    expect(docYeuCau('?viec=chon_thu_muc')).toBeNull()                  // app 0.7.0 bỏ Thư mục Bá Nin
    expect(docYeuCau('?viec=')).toBeNull()
  })
})
