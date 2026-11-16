// Ô địa chỉ máy chủ trung tâm nằm ở mục Máy chủ của thẻ Quản trị, không ở thẻ Chung (người dùng 16/11/2026: "phần này cho vào quản trị
// nhé"). Kiểm trên mã nguồn mẫu — vo_app không có bộ dựng thành phần để gắn App.vue thật trong test.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// vitest chạy từ thư mục vo_app (môi trường happy-dom: import.meta.url không phải file://)
const doc = (ten: string) => readFileSync(resolve(process.cwd(), 'src', ten), 'utf-8')

describe('ô địa chỉ máy chủ ở thẻ Quản trị', () => {
  const app = doc('App.vue')
  const quanTri = doc('QuanTri.vue')

  it('App.vue chỉ đặt ô địa chỉ trong slot may-chu của QuanTri', () => {
    const slot = app.slice(app.indexOf('<template #may-chu>'), app.indexOf('</QuanTri>'))
    expect(slot).toContain('Địa chỉ máy chủ trung tâm')
    expect(slot).toContain('@click="luuMayChu"')
    const ngoai = app.replace(slot, '')
    expect(ngoai).not.toContain('Địa chỉ máy chủ trung tâm')
    expect(ngoai).not.toContain('luuMayChu"')
    expect(ngoai).not.toContain('Nâng cao')
  })

  it('thẻ Chung vẫn giữ nút Về máy chủ mặc định cho máy trỏ máy chủ khác', () => {
    expect(app).toMatch(/v-if="tt\.mayChu !== MAY_CHU_MAC_DINH"[^>]*data-thu="may-chu-khac"/)
  })

  it('QuanTri.vue có mục Máy chủ hiện slot may-chu', () => {
    expect(quanTri).toContain("{ label: 'Máy chủ', value: 'may_chu', icon: 'lucide:server' }")
    expect(quanTri).toContain('<slot v-else name="may-chu" />')
  })
})
