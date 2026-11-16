// Ký trên màn hình ở trang Nhập đơn (components/nhap_don/ky.ts + KhungKy.vue, 16/11/2026 — bỏ máy chủ 8510): đổi toạ độ con trỏ về
// khung vẽ, gom nét, vẽ lại; hộp UModal dựng thật (plugin Nuxt UI + OverlayProvider) — nút Dùng chữ ký chỉ sáng khi đã có nét, phát PNG.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import KhungKy from '../src/components/nhap_don/KhungKy.vue'
import { coNet, diemTrongKhung, KHUNG_CAO, KHUNG_RONG, veLai } from '../src/components/nhap_don/ky'

afterEach(() => { document.body.innerHTML = '' })

describe('ky.ts — phần thuần', () => {
  it('toạ độ con trỏ → toạ độ khung vẽ theo tỉ lệ hiện', () => {
    expect(diemTrongKhung(110, 70, { left: 10, top: 20, width: 450, height: 150 })).toEqual([200, 100])
    expect(diemTrongKhung(10, 20, { left: 10, top: 20, width: 0, height: 0 })).toEqual([0, 0])
  })

  it('có nét: một chấm cũng tính; mảng rỗng / nét rỗng thì chưa', () => {
    expect(coNet([])).toBe(false)
    expect(coNet([[]])).toBe(false)
    expect(coNet([[[5, 5]]])).toBe(true)
  })

  it('vẽ lại: xóa khung, nét nhiều điểm thành đường, nét một điểm thành chấm', () => {
    const goi: string[] = []
    const c = { lineWidth: 0, lineCap: 'butt' as CanvasLineCap, lineJoin: 'miter' as CanvasLineJoin, strokeStyle: '', fillStyle: '',
      clearRect: (x: number, y: number, w: number, hh: number) => goi.push(`clear ${x},${y},${w},${hh}`), beginPath: () => goi.push('begin'),
      moveTo: () => goi.push('move'), lineTo: () => goi.push('line'), stroke: () => goi.push('stroke'), arc: () => goi.push('arc'),
      fill: () => goi.push('fill') }
    veLai(c, [[[1, 1], [2, 2], [3, 3]], [[9, 9]]])
    expect(goi).toEqual([`clear 0,0,${KHUNG_RONG},${KHUNG_CAO}`, 'begin', 'move', 'line', 'line', 'stroke', 'begin', 'arc', 'fill'])
    expect(c.lineCap).toBe('round')
  })
})

describe('KhungKy.vue', () => {
  it('chưa ký thì Dùng chữ ký mờ; ký một nét → sáng, bấm → phát ảnh PNG; Hoàn tác bỏ nét', async () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (cb: BlobCallback) { cb(new Blob(['png'], { type: 'image/png' })) })
    const ra: Blob[] = []
    const Vo = defineComponent({
      setup() {
        const mo = ref(true)
        return () => [h(KhungKy, { open: mo.value, 'onUpdate:open': (v: boolean) => { mo.value = v }, onXong: (b: Blob) => ra.push(b) }), h(OverlayProvider)]
      },
    })
    const w = mount(Vo, { global: { plugins: [ui] }, attachTo: document.body })
    await vi.waitFor(() => { if (!document.body.querySelector('canvas')) throw new Error('chưa mở') })
    const nut = (chu: string) => [...document.body.querySelectorAll<HTMLButtonElement>('[role="dialog"] button')].find(b => b.textContent?.trim() === chu)!
    expect(nut('Dùng chữ ký').disabled).toBe(true)
    const khung = document.body.querySelector('canvas')!
    khung.dispatchEvent(new PointerEvent('pointerdown', { clientX: 10, clientY: 10, pointerId: 1, bubbles: true }))
    khung.dispatchEvent(new PointerEvent('pointermove', { clientX: 40, clientY: 30, pointerId: 1, bubbles: true }))
    khung.dispatchEvent(new PointerEvent('pointerup', { pointerId: 1, bubbles: true }))
    await vi.waitFor(() => { if (nut('Dùng chữ ký').disabled) throw new Error('chưa sáng') })
    nut('Dùng chữ ký').click()
    expect(ra).toHaveLength(1)
    expect(ra[0]!.type).toBe('image/png')
    nut('Hoàn tác').click()
    await vi.waitFor(() => { if (!nut('Dùng chữ ký').disabled) throw new Error('chưa mờ') })
    w.unmount()
  })
})
