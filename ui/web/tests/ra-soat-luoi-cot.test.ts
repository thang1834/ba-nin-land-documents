// Lưới chế độ Bảng Rà soát OCR — thao tác cột kiểu Excel (19/11/2026, người dùng: "kéo rộng/hẹp cho các cột, chuyển các cột … thao tác
// excel cơ bản" + "có cả ẩn cột"): thứ tự + cột ẩn nhớ ở localStorage[<nhoRong>:cot], nút "+n" ở đầu lưới hiện lại tất cả.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import LuoiHoSo, { type CotLuoi } from '../src/components/ra_soat_ocr/LuoiHoSo.vue'
import { doiChoCot, sapCot, type DongBang } from '../src/components/ra_soat_ocr/bang-ho-so'
import { kepRong, useCotLuoi } from '../src/components/ra_soat_ocr/cot-luoi'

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

// useCotLuoi (src/components/ra_soat_ocr/cot-luoi.ts — tách khỏi LuoiHoSo.vue 29/11/2026, UX-5): phần nhớ cột không cần dựng lưới.
describe('useCotLuoi', () => {
  it('đọc thứ tự / cột ẩn / độ rộng đã nhớ; ẩn, hiện, đặt lại ghi về localStorage', () => {
    localStorage.setItem('thu_rong:cot', JSON.stringify({ thu_tu: ['K', 'C', 'D', 'H'], an: ['D'] }))
    localStorage.setItem('thu_rong', JSON.stringify({ H: 200, _doc_ten: 99 }))
    const c = useCotLuoi(() => COT, () => 'thu_rong')
    expect(k(c.cotHien.value)).toBe('KCH')
    expect(k(c.cotAn.value)).toBe('D')
    expect(c.thuTuDu()).toEqual(['K', 'C', 'D', 'H'])
    expect(c.rongCot(COT[2]!)).toBe(200)
    expect(c.rongCot(COT[0]!)).toBe(60)
    expect([c.rongTenDoc.value, c.rongDongDoc.value]).toEqual([99, 180])
    c.an('C')
    expect(k(c.cotHien.value)).toBe('KH')
    c.hien('D')
    expect(JSON.parse(localStorage.getItem('thu_rong:cot')!)).toEqual({ thu_tu: ['K', 'C', 'D', 'H'], an: ['C'] })
    c.hien(null)
    expect(k(c.cotHien.value)).toBe('KCDH')
    c.datRong('C', 5000)
    c.luuRong()
    expect(JSON.parse(localStorage.getItem('thu_rong')!).C).toBe(800)
    c.datLai()
    expect(k(c.cotHien.value)).toBe('CDHK')
    expect(localStorage.getItem('thu_rong')).toBe('{}')
  })
  it('không có khóa nhớ / bản nhớ hỏng: dùng mặc định, không ghi', () => {
    localStorage.setItem('thu_rong:cot', '{hỏng')
    expect(k(useCotLuoi(() => COT, () => 'thu_rong').cotHien.value)).toBe('CDHK')
    const c = useCotLuoi(() => COT, () => undefined)
    c.an('C')
    expect(k(c.cotHien.value)).toBe('DHK')
    expect(localStorage.length).toBe(1)
    expect([kepRong(10), kepRong(123.6), kepRong(900)]).toEqual([40, 124, 800])
  })
})
