// Lưới chế độ Bảng Rà soát OCR — vùng nhiều ô (19/11/2026, người dùng: "có thể bôi đen nhiều dòng, cột"; chốt: Ctrl + C chép vùng,
// Delete xóa vùng, gõ một giá trị cho cả vùng bằng Ctrl + Enter, Ctrl + V dán vào vùng).
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import LuoiHoSo, { type CotLuoi } from '../src/components/ra_soat_ocr/LuoiHoSo.vue'
import type { DongBang } from '../src/components/ra_soat_ocr/bang-ho-so'

const COT: CotLuoi[] = [{ khoa: 'V', nhan: 'V', rong: 60 }, { khoa: 'W', nhan: 'W', rong: 60 }, { khoa: 'D', nhan: 'D', rong: 100, ngay: true }]
const dong = (id: string, o: Record<string, string>): DongBang => ({ id, f: { o: { V: '', W: '', D: '', ...o }, tt: 'Chưa kiểm', gc: '' } })

let w: VueWrapper | null = null
afterEach(() => { w?.unmount(); w = null })
function dung(khoaO = new Set<string>()) {
  w = mount(LuoiHoSo, {
    props: { cot: COT, dong: [dong('a', { V: '1', W: '2' }), dong('b', { V: '3', W: '4' }), dong('c', { V: '5' })], khoaO, oCanh: new Set<string>(),
             daSua: new Set<string>() },
    global: { plugins: [ui] }, attachTo: document.body,
  })
  return w
}
const o = (i: number, c: string) => w!.findAll('tbody tr')[i]!.find(`td[data-cot="${c}"] input`)
const sua = () => (w!.emitted('sua') ?? []) as [string, string, string][]
async function vaoO(i: number, c: string) {
  await w!.findAll('tbody tr')[i]!.find(`td[data-cot="${c}"]`).trigger('focusin')
}

describe('lưới Rà soát: vùng nhiều ô', () => {
  it('Shift + ↓ / → mở rộng vùng từ ô đang gõ; Delete xóa trắng các ô sửa được, bỏ ô khóa', async () => {
    dung(new Set(['b|W']))
    await vaoO(0, 'V')
    await o(0, 'V').trigger('keydown', { key: 'ArrowDown', shiftKey: true })
    ;(o(0, 'V').element as HTMLInputElement).select()                       // cả ô bôi đen → Shift + → sang cột bên
    await o(0, 'V').trigger('keydown', { key: 'ArrowRight', shiftKey: true })
    expect(w!.findAll('td.rs-vung')).toHaveLength(4)
    await o(0, 'V').trigger('keydown', { key: 'Delete' })
    expect(sua()).toEqual([['a', 'V', ''], ['a', 'W', ''], ['b', 'V', '']])
    await o(0, 'V').trigger('keydown', { key: 'Escape' })
    expect(w!.findAll('td.rs-vung')).toHaveLength(0)
  })

  it('gõ một giá trị rồi Ctrl + Enter: điền cả vùng, không tới phím Lưu của trang; ô ngày D lưu yyyy-mm-dd', async () => {
    dung()
    const luu = vi.fn()
    window.addEventListener('keydown', luu)
    await vaoO(1, 'W')
    await o(1, 'W').trigger('keydown', { key: 'ArrowDown', shiftKey: true })
    await o(1, 'W').setValue('9')
    await o(1, 'W').trigger('keydown', { key: 'Enter', ctrlKey: true })
    expect(sua().slice(-2)).toEqual([['b', 'W', '9'], ['c', 'W', '9']])
    expect(luu.mock.calls.filter(([e]) => (e as KeyboardEvent).key === 'Enter')).toHaveLength(0)
    window.removeEventListener('keydown', luu)
  })

  it('Shift + bấm ô khác: vùng từ ô đang gõ tới ô bấm; Ctrl + D chép dòng đầu vùng xuống', async () => {
    dung()
    await vaoO(0, 'V')
    await w!.findAll('tbody tr')[2]!.find('td[data-cot="W"]').trigger('pointerdown', { button: 0, shiftKey: true })
    expect(w!.findAll('td.rs-vung')).toHaveLength(6)
    await o(0, 'V').trigger('keydown', { key: 'd', ctrlKey: true })
    expect(sua()).toEqual([['b', 'V', '1'], ['b', 'W', '2'], ['c', 'V', '1'], ['c', 'W', '2']])
  })

  it('Ctrl + V một giá trị vào vùng: điền cả vùng (ô D đổi sang yyyy-mm-dd)', async () => {
    dung()
    await vaoO(0, 'W')
    await o(0, 'W').trigger('keydown', { key: 'ArrowDown', shiftKey: true })
    ;(o(0, 'W').element as HTMLInputElement).select()
    await o(0, 'W').trigger('keydown', { key: 'ArrowRight', shiftKey: true })
    const ev = new Event('paste', { bubbles: true, cancelable: true }) as ClipboardEvent
    Object.defineProperty(ev, 'clipboardData', { value: { getData: () => '30072003' } })
    o(0, 'W').element.dispatchEvent(ev)
    expect(ev.defaultPrevented).toBe(true)
    expect(sua()).toEqual([['a', 'W', '30072003'], ['a', 'D', '2003-07-30'], ['b', 'W', '30072003'], ['b', 'D', '2003-07-30']])
  })
})
