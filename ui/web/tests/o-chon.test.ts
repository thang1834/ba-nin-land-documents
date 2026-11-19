import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import OChon, { type MucChon } from '../src/components/chung/OChon.vue'

const THON = ['Thôn An Đức, Xã Thử, Tỉnh Thử', 'Thôn Chợ Sa, Xã Thử, Tỉnh Thử']
const LOAI: MucChon[] = [{ value: 'LUA', label: 'LUA', phu: 'Đất trồng lúa' }, { value: 'LUC', label: 'LUC', phu: 'Đất chuyên trồng lúa' },
  { value: 'ONT', label: 'ONT', phu: 'Đất ở tại nông thôn' }]

function dung(giaTri = '', items: (string | MucChon)[] = THON, them: Record<string, unknown> = {}) {
  const w = mount(OChon, { props: { items, modelValue: giaTri, ...them,
    'onUpdate:modelValue': (v: string) => w.setProps({ modelValue: v }) }, attachTo: document.body })
  return w
}
const chu = (w: ReturnType<typeof dung>) => (w.get('input').element as HTMLInputElement).value
async function go(w: ReturnType<typeof dung>, s: string) {
  const o = w.get('input')
  await o.trigger('focus')
  await o.setValue(s)
  await o.trigger('input')
  return o
}

describe('OChon (ô chọn gõ được — 11/11/2026: không mục "—", không mục "Khác — gõ tay…", gõ thẳng vào ô)', () => {
  it('ô trống để trống: không chữ mờ, danh sách chỉ có các mục thật', async () => {
    const w = dung()
    const o = w.get('input')
    expect(o.attributes('placeholder')).toBeUndefined()
    expect(chu(w)).toBe('')
    await o.trigger('focus')
    expect(w.findAll('li').map(l => l.text())).toEqual(THON)
    await o.trigger('blur')                                          // vào rồi ra, không gõ gì: không đổi
    expect(w.props('modelValue')).toBe('')
    w.unmount()
  })

  it('gõ không dấu lọc, gợi ý khớp đầu được tô; Enter hoặc Tab (rời ô) nhận gợi ý đang tô', async () => {
    const w = dung()
    let o = await go(w, 'cho')
    expect(w.findAll('li').map(l => l.text())).toEqual([THON[1]])
    expect(w.get('li').classes()).toContain('to')
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe(THON[1])
    expect(chu(w)).toBe(THON[1])
    o = await go(w, 'an duc')
    await o.trigger('blur')                                          // Tab sang ô kế
    expect(w.props('modelValue')).toBe(THON[0])
    w.unmount()
  })

  it('không gợi ý nào khớp → giữ nguyên chữ đã gõ làm giá trị (Enter hoặc rời ô); mở lại hiện đúng chữ đó', async () => {
    const w = dung(THON[0])
    let o = await go(w, '  Số 5, phố Mới ')
    expect(w.findAll('li')).toHaveLength(0)
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe('Số 5, phố Mới')
    await nextTick()
    expect(chu(w)).toBe('Số 5, phố Mới')
    o = await go(w, '20 năm')
    await o.trigger('blur')
    expect(w.props('modelValue')).toBe('20 năm')
    w.unmount()
  })

  it('xóa trắng ô rồi rời → bỏ giá trị (không nhận mục đầu danh sách)', async () => {
    const w = dung(THON[1])
    const o = await go(w, '')
    expect(w.findAll('li.to')).toHaveLength(0)
    await o.trigger('blur')
    expect(w.props('modelValue')).toBe('')
    w.unmount()
  })

  it('Esc: thôi gợi ý, giữ chữ đang gõ — rời ô nhận đúng chữ ấy dù trùng một phần với gợi ý', async () => {
    const w = dung('', ['Lâu dài', '50 năm'])
    const o = await go(w, 'Lâu')
    expect(w.findAll('li.to').map(l => l.text())).toEqual(['Lâu dài'])
    await o.trigger('keydown', { key: 'Escape' })
    await o.trigger('blur')
    expect(w.props('modelValue')).toBe('Lâu')
    w.unmount()
  })

  it('gõ trùng hẳn một mục (không kể dấu, hoa thường) → mục đó, kể cả khi mục khác đứng trước cũng khớp', async () => {
    const w = dung('', LOAI)
    let o = await go(w, 'luc')                                       // "lúa" có trong tên của cả LUA lẫn LUC; "luc" trùng mã LUC
    expect(w.findAll('li.to').map(l => l.text())).toEqual(['LUCĐất chuyên trồng lúa'])
    await o.trigger('blur')
    expect(w.props('modelValue')).toBe('LUC')
    o = await go(w, 'nong thon')                                     // lọc theo cả chữ phụ (tên loại đất); ô chỉ hiện mã
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe('ONT')
    expect(chu(w)).toBe('ONT')
    w.unmount()
  })

  it('tuDo = false: chữ không khớp mục nào thì trả ô về giá trị cũ', async () => {
    const w = dung(THON[0], THON, { tuDo: false })
    const o = await go(w, 'zzz')
    await o.trigger('blur')
    await nextTick()
    expect(w.props('modelValue')).toBe(THON[0])
    expect(chu(w)).toBe(THON[0])
    w.unmount()
  })

  it('một điểm dừng Tab: không nút, mục danh sách không nhận tiêu điểm; ↓ rồi Enter chọn mục; rê chuột không đổi gợi ý đang tô', async () => {
    const w = dung()
    expect(w.findAll('button').length).toBe(0)
    expect(w.findAll('[tabindex]').length).toBe(0)
    const k = dung('', THON, { khongTab: true })                      // khongTab: ô không là điểm dừng Tab (cột ít gõ của lưới)
    expect(k.get('input').attributes('tabindex')).toBe('-1')
    k.unmount()
    const o = w.get('input')
    await o.trigger('focus')
    await o.trigger('keydown', { key: 'ArrowDown' })
    await w.findAll('li')[1]!.trigger('mousemove')
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe(THON[0])
    await o.trigger('focus')
    await w.findAll('li')[1]!.trigger('mousedown')                   // bấm chuột vào mục thì chọn mục đó
    expect(w.props('modelValue')).toBe(THON[1])
    w.unmount()
  })

  it('idO đặt id cho chính ô gõ (nhãn <label for> đứng ngoài); không truyền thì ô không có id', () => {
    const w = dung('', THON, { idO: 'o-thu' })
    expect(w.get('input').attributes('id')).toBe('o-thu')
    w.unmount()
    const k = dung()
    expect(k.get('input').attributes('id')).toBeUndefined()
    k.unmount()
  })

  it('danh sách năm (ô Sử dụng từ thời điểm): gõ vài số lọc năm, chữ ngoài danh sách giữ nguyên', async () => {
    const w = dung('', ['2026', '2025', '1993', '1992'])
    await go(w, '199')
    expect(w.findAll('li').map(x => x.text())).toEqual(['1993', '1992'])
    await w.get('input').trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe('1993')
    const o = await go(w, 'trước 1980')
    await o.trigger('blur')
    expect(w.props('modelValue')).toBe('trước 1980')
    w.unmount()
  })

  it('luoi (19/11/2026, "dropdown này chưa xổ ra"): vào ô bằng phím không xổ, bấm chuột thì xổ; Alt + ↓ vẫn xổ', async () => {
    const w = dung('', THON, { luoi: true })
    const o = w.get('input')
    const xo = () => (w.get('ul').element as HTMLElement).style.display !== 'none'
    await o.trigger('focus')
    expect(xo()).toBe(false)
    await o.trigger('click')
    expect(xo()).toBe(true)
    await w.findAll('li')[1]!.trigger('mousedown')
    expect(w.props('modelValue')).toBe(THON[1])
    expect(xo()).toBe(false)
    await o.trigger('keydown', { key: 'ArrowDown', altKey: true })
    expect(xo()).toBe(true)
    w.unmount()
  })

  it('luoi: đang gõ dở rồi Esc, bấm lại ô thì xổ gợi ý theo chữ đang gõ, không bỏ chữ', async () => {
    const w = dung('', THON, { luoi: true })
    const o = await go(w, 'cho')
    await o.trigger('keydown', { key: 'Escape' })
    await o.trigger('click')
    expect(w.findAll('li').map(l => l.text())).toEqual([THON[1]])
    expect(chu(w)).toBe('cho')
    w.unmount()
  })
})
