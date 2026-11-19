// Lưới chế độ Bảng Rà soát OCR — kiểu Dọc (19/11/2026, chuyển từ bản mở rộng Streamlit): mỗi cột Excel một hàng, mỗi dòng hồ sơ một cột;
// ↑ ↓ / Enter sang cột Excel kế, ← → ở mép ô sang dòng hồ sơ bên cạnh, Shift + → mở vùng sang dòng bên, dán / chép khối theo hướng nhìn thấy.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import LuoiHoSo, { type CotLuoi } from '../src/components/ra_soat_ocr/LuoiHoSo.vue'
import type { DongBang } from '../src/components/ra_soat_ocr/bang-ho-so'

const COT: CotLuoi[] = [{ khoa: 'V', nhan: 'V · Tờ', rong: 60 }, { khoa: 'W', nhan: 'W · Thửa', rong: 60 }, { khoa: 'H', nhan: 'H · Họ tên', rong: 120 }]
const dong = (id: string, o: Record<string, string>): DongBang => ({ id, f: { o: { V: '', W: '', H: '', ...o }, tt: 'Chưa kiểm', gc: '' } })

let w: VueWrapper | null = null
afterEach(() => { w?.unmount(); w = null })
function dung() {
  w = mount(LuoiHoSo, {
    props: { doc: true, cot: COT, dong: [dong('a', { V: '1', W: '2' }), dong('b', { V: '3', W: '4' })], khoaO: new Set<string>(),
             oCanh: new Set<string>(), daSua: new Set<string>() },
    global: { plugins: [ui] }, attachTo: document.body,
  })
  return w
}
const td = (i: number, c: string) => w!.find(`td[data-dong="${i}"][data-cot="${c}"]`)
const o = (i: number, c: string) => td(i, c).find('input')
const sua = () => (w!.emitted('sua') ?? []) as [string, string, string][]

describe('lưới Rà soát: kiểu Dọc', () => {
  it('mỗi cột Excel một hàng, mỗi dòng hồ sơ một cột', () => {
    dung()
    expect(w!.findAll('thead th').map(x => x.text())).toEqual(['Cột', '1 · a', '2 · b'])
    expect(w!.findAll('tbody tr').map(r => r.find('th').text())).toEqual(['V · Tờ', 'W · Thửa', 'H · Họ tên'])
    expect((o(1, 'W').element as HTMLInputElement).value).toBe('4')
  })

  it('↓ / Enter sang cột Excel kế cùng dòng hồ sơ; → ở mép ô sang dòng hồ sơ bên cạnh', async () => {
    dung()
    await td(0, 'V').trigger('focusin')
    await o(0, 'V').trigger('keydown', { key: 'ArrowDown' })
    await nextTick()
    expect(document.activeElement).toBe(o(0, 'W').element)
    await o(0, 'W').trigger('keydown', { key: 'Enter' })
    await nextTick()
    expect(document.activeElement).toBe(o(0, 'H').element)
    const el = o(0, 'H').element as HTMLInputElement
    el.setSelectionRange(0, 0)
    await o(0, 'H').trigger('keydown', { key: 'ArrowRight' })
    await nextTick()
    expect(document.activeElement).toBe(o(1, 'H').element)
  })

  it('Shift + → mở vùng sang dòng hồ sơ bên; Ctrl + C chép vùng theo hướng nhìn thấy', async () => {
    dung()
    const chep = vi.fn(() => Promise.resolve())
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
    await td(0, 'V').trigger('focusin')
    ;(o(0, 'V').element as HTMLInputElement).select()
    await o(0, 'V').trigger('keydown', { key: 'ArrowRight', shiftKey: true })
    await o(0, 'V').trigger('keydown', { key: 'ArrowDown', shiftKey: true })
    expect(w!.findAll('td.rs-vung').map(x => `${x.attributes('data-dong')}${x.attributes('data-cot')}`).sort()).toEqual(['0V', '0W', '1V', '1W'])
    await o(0, 'V').trigger('keydown', { key: 'c', ctrlKey: true })
    expect(chep).toHaveBeenCalledWith('1\t3\n2\t4')                   // hàng V: dòng a, dòng b; hàng W: dòng a, dòng b
  })

  it('dán khối từ Excel trải theo hướng nhìn thấy (hàng = cột Excel, cột = dòng hồ sơ)', async () => {
    dung()
    await td(0, 'V').trigger('focusin')
    const dl = { getData: () => '10\t30\n20\t40\n' }
    await o(0, 'V').trigger('paste', { clipboardData: dl })
    expect(sua()).toEqual([['a', 'V', '10'], ['a', 'W', '20'], ['b', 'V', '30'], ['b', 'W', '40']])
  })
})
