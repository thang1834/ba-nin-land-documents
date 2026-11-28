// Bảng tổng hợp theo thôn của Sổ theo dõi (TongHopThon.vue): số Còn thiếu là nút (UButton từ 28/11/2026) — bấm số = sự kiện
// `thieu` (chọn thôn + lọc Chưa nộp), không kèm `chon` của dòng; bấm dòng = chọn / bỏ chọn thôn; Còn thiếu 0 không có nút.
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import TongHopThon from '../src/components/so_theo_doi/TongHopThon.vue'
import type { NhomThon } from '../src/components/so_theo_doi/nguon'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
const NHOM: NhomThon[] = [
  { ten: 'Thôn A', tong: 1200, gcn: 700, don: 500, thieu: 1050 },
  { ten: 'Thôn B', tong: 10, gcn: 10, don: 10, thieu: 0 },
]
afterEach(() => { localStorage.clear(); document.body.innerHTML = '' })

function dung(chon = '') {
  const su: { chon: string[]; thieu: string[] } = { chon: [], thieu: [] }
  const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(TongHopThon, {
    nhom: NHOM, theo: 'thon', chon, onChon: (t: string) => su.chon.push(t), onThieu: (t: string) => su.thieu.push(t),
  })) })
  const w = mount(Vo, { global: { plugins: [router, ui] }, attachTo: document.body })
  return { w, su }
}

describe('TongHopThon', () => {
  it('bấm số Còn thiếu: chỉ sự kiện thieu, không chọn dòng; thôn đủ hồ sơ không có nút', async () => {
    const { w, su } = dung()
    await nextTick()
    const nut = w.find('button[aria-label="Xem 1050 thửa còn thiếu của Thôn A"]')
    expect(nut.exists()).toBe(true)
    expect(nut.text()).toBe((1050).toLocaleString('vi-VN'))
    await nut.trigger('click')
    expect(su.thieu).toEqual(['Thôn A'])
    expect(su.chon).toEqual([])
    expect(w.find('button[aria-label^="Xem 0 thửa"]').exists()).toBe(false)
    w.unmount()
  })
})
