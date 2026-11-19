// Lưới chế độ Bảng Rà soát OCR — thao tác cột kiểu Excel (19/11/2026, người dùng: "kéo rộng/hẹp cho các cột, chuyển các cột … thao tác
// excel cơ bản" + "có cả ẩn cột"): thứ tự + cột ẩn nhớ ở localStorage[<nhoRong>:cot], nút "+n" ở đầu lưới hiện lại tất cả.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import LuoiHoSo, { type CotLuoi } from '../src/components/ra_soat_ocr/LuoiHoSo.vue'
import { doiChoCot, sapCot, type DongBang } from '../src/components/ra_soat_ocr/bang-ho-so'

const COT: CotLuoi[] = [{ khoa: 'C', nhan: 'C', rong: 60 }, { khoa: 'D', nhan: 'D', rong: 60 }, { khoa: 'H', nhan: 'H', rong: 120 }, { khoa: 'K', nhan: 'K', rong: 60 }]
const k = (ds: { khoa: string }[]) => ds.map(c => c.khoa).join('')

describe('sapCot / doiChoCot', () => {
  it('theo thứ tự nhớ, bỏ cột ẩn; cột không còn thì bỏ, cột mới chèn sau cột đứng trước nó ở thứ tự gốc', () => {
    expect(k(sapCot(COT, [], []))).toBe('CDHK')
    expect(k(sapCot(COT, ['H', 'C', 'D', 'K'], ['D']))).toBe('HCK')
    expect(k(sapCot(COT, ['X', 'K', 'C'], []))).toBe('KCDH')        // D, H mới: sau C (cột trước chúng ở thứ tự gốc)
    expect(k(sapCot(COT, ['H', 'H', 'C'], []))).toBe('HKCD')        // lặp bỏ; D sau C, K sau H (cột trước chúng ở thứ tự gốc)
  })
  it('kéo thả trước một cột / về cuối', () => {
    expect(doiChoCot(['C', 'D', 'H', 'K'], 'H', 'C')).toEqual(['H', 'C', 'D', 'K'])
    expect(doiChoCot(['C', 'D', 'H', 'K'], 'C', null)).toEqual(['D', 'H', 'K', 'C'])
  })
})

const dong = (id: string): DongBang => ({ id, f: { o: { C: 'c', D: '', H: 'h', K: 'k' }, tt: 'Chưa kiểm', gc: '' } })
let w: VueWrapper | null = null
afterEach(() => { w?.unmount(); w = null })
beforeEach(() => localStorage.clear())
function dung(doc = false) {
  w = mount(LuoiHoSo, {
    props: { doc, nhoRong: 'thu_rong', cot: COT, dong: [dong('a'), dong('b')], khoaO: new Set<string>(), oCanh: new Set<string>(), daSua: new Set<string>() },
    global: { plugins: [ui] }, attachTo: document.body,
  })
  return w
}

describe('LuoiHoSo — cột nhớ trên máy', () => {
  it('kiểu Ngang: theo thứ tự + cột ẩn đã nhớ; nút +n hiện lại tất cả', async () => {
    localStorage.setItem('thu_rong:cot', JSON.stringify({ thu_tu: ['H', 'C', 'D', 'K'], an: ['D'] }))
    dung()
    expect(w!.findAll('thead th[data-dau-cot]').map(x => x.attributes('data-dau-cot'))).toEqual(['H', 'C', 'K'])
    expect(w!.findAll('tbody tr')[0]!.findAll('td[data-cot]').map(x => x.attributes('data-cot'))).toEqual(['H', 'C', 'K'])
    await w!.find('.rs-cot-an').trigger('click')
    await nextTick()
    expect(w!.findAll('thead th[data-dau-cot]').map(x => x.attributes('data-dau-cot'))).toEqual(['H', 'C', 'D', 'K'])
    expect(JSON.parse(localStorage.getItem('thu_rong:cot')!).an).toEqual([])
  })
  it('kiểu Dọc: hàng theo thứ tự đã nhớ, bỏ hàng của cột ẩn', () => {
    localStorage.setItem('thu_rong:cot', JSON.stringify({ thu_tu: ['K', 'H'], an: ['C'] }))
    dung(true)
    expect(w!.findAll('tbody th[data-dau-cot]').map(x => x.attributes('data-dau-cot'))).toEqual(['D', 'K', 'H'])           // C (ẩn) chưa nhớ → đầu, D sau C
    expect(w!.find('.rs-cot-an').text()).toBe('+1')
  })
})
