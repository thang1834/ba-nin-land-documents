import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount, type VueWrapper } from '@vue/test-utils'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import { createMemoryHistory, createRouter } from 'vue-router'
import ChamAnh from '../src/components/tiep_nhan/ChamAnh.vue'
import { type Diem, diemChuan, diemPx, gocGanNhat, loiGoc, vuaKhung, vungDuoc, vungTuHaiDiem } from '../src/components/tiep_nhan/cham-anh'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const global = { plugins: [router, ui] }
// UTooltip cần TooltipProvider của UApp: bọc khung chấm, sự kiện đọc từ chính ChamAnh
const mountCa = (props: Record<string, unknown>) => {
  const w = mount(defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(ChamAnh as never, props)) }), { global })
  return Object.assign(w, { ca: w.findComponent(ChamAnh as never) as unknown as VueWrapper })
}

describe('cham-anh: khoanh vùng / chỉnh 4 góc (14/11/2026)', () => {
  it('ảnh co vừa khung, nằm giữa, không phóng quá cỡ thật', () => {
    expect(vuaKhung(800, 600, 416, 616, 8)).toEqual({ trai: 8, tren: 8 + (600 - 300) / 2, rong: 400, cao: 300 })
    expect(vuaKhung(100, 50, 516, 516, 8)).toEqual({ trai: 208, tren: 233, rong: 100, cao: 50 })
    expect(vuaKhung(0, 0, 500, 500).rong).toBe(0)
  })

  it('điểm bấm → 0–1 trên ảnh, kẹp trong ảnh; đổi qua lại px', () => {
    const k = { trai: 10, tren: 20, rong: 200, cao: 100 }
    expect(diemChuan(110, 70, k)).toEqual([0.5, 0.5])
    expect(diemChuan(0, 500, k)).toEqual([0, 1])
    expect(diemPx([0.5, 0.5], k)).toEqual([110, 70])
    expect(gocGanNhat([[0, 0], [0.5, 0.5]], 112, 68, k)).toBe(1)
    expect(gocGanNhat([[0, 0]], 150, 60, k)).toBe(-1)
  })

  it('vùng từ hai góc theo hướng nào cũng được; chấm không phải vùng', () => {
    expect(vungTuHaiDiem([0.9, 0.2], [0.6, 0.8])).toEqual([0.6, 0.2, 0.9, 0.8])
    expect(vungDuoc([0.5, 0.5, 0.505, 0.6])).toBe(false)
    expect(vungDuoc([0.5, 0.5, 0.7, 0.55])).toBe(true)
    expect(vungDuoc(null)).toBe(false)
  })

  it('kiểm 4 góc như máy chủ: chưa đủ, sai thứ tự, quá nhỏ', () => {
    const dung: Diem[] = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    expect(loiGoc(dung)).toBe('')
    expect(loiGoc(dung.slice(0, 2))).toBe('Bấm góc phải dưới của tờ giấy.')
    expect(loiGoc([...dung].reverse())).toContain('thứ tự')
    expect(loiGoc([[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]])).toContain('thứ tự')
    expect(loiGoc([[0.1, 0.1], [0.2, 0.1], [0.2, 0.2], [0.1, 0.2]])).toContain('quá nhỏ')
  })

  it('ChamAnh: góc cũ vẽ lại, nút Nắn phẳng phát 4 góc; Hủy phát thoi', async () => {
    const goc: Diem[] = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    const w = mountCa({ src: '/x.jpg', kieu: 'goc', gocDau: goc })
    expect(w.findAll('.ca-diem').length).toBe(4)
    const nut = w.findAll('button')
    await nut.find(b => b.text() === 'Nắn phẳng')!.trigger('click')
    expect(w.ca.emitted('xong')).toEqual([[goc]])
    await nut.find(b => b.text() === 'Chấm lại')!.trigger('click')
    expect(w.findAll('.ca-diem').length).toBe(0)
    expect(w.text()).toContain('Bấm góc trái trên của tờ giấy (1/4)')
    await nut.find(b => b.text() === 'Hủy')!.trigger('click')
    expect(w.ca.emitted('thoi')).toHaveLength(1)
  })

  it('ChamAnh vùng: chưa khoanh thì Đọc mã trong vùng khóa', () => {
    const w = mountCa({ src: '/x.jpg', kieu: 'vung' })
    const doc = w.findAll('button').find(b => b.text() === 'Đọc mã trong vùng')!
    expect(doc.attributes('disabled')).toBeDefined()
    expect(w.text()).toContain('Kéo một khung bao quanh số phát hành')
  })
})
