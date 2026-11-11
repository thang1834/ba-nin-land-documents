import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import OChon from '../src/components/chung/OChon.vue'

const THON = ['Thôn An Đức, Xã Thử, Tỉnh Thử', 'Thôn Chợ Sa, Xã Thử, Tỉnh Thử']

function dung(giaTri = '') {
  const w = mount(OChon, { props: { items: THON, khac: 'Khác — gõ tay…', modelValue: giaTri,
    'onUpdate:modelValue': (v: string) => w.setProps({ modelValue: v }) }, attachTo: document.body })
  return w
}

describe('OChon (ô chọn gõ-lọc, ND-16)', () => {
  it('mục trống "—" đầu, Khác cuối; gõ không dấu lọc, Enter chọn mục khớp đầu tiên, không tạo giá trị mới', async () => {
    const w = dung()
    const o = w.get('input')
    await o.trigger('focus')
    expect(w.findAll('li').map(l => l.text())).toEqual(['—', ...THON, 'Khác — gõ tay…'])
    await o.setValue('cho')
    await o.trigger('input')
    expect(w.findAll('li').map(l => l.text())).toEqual([THON[1]])
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe(THON[1])
    expect((o.element as HTMLInputElement).value).toBe(THON[1])
    await o.setValue('zzz')
    await o.trigger('input')
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe(THON[1])                    // không khớp: không tạo "zzz"
    await o.trigger('blur')
    await nextTick()
    expect((o.element as HTMLInputElement).value).toBe(THON[1])
    w.unmount()
  })

  it('một điểm dừng Tab: không nút, mục danh sách không nhận tiêu điểm; ↓ rồi Enter chọn mục kế', async () => {
    const w = dung()
    expect(w.findAll('button').length).toBe(0)
    expect(w.findAll('[tabindex]').length).toBe(0)
    const o = w.get('input')
    await o.trigger('focus')
    await o.trigger('keydown', { key: 'ArrowDown' })
    await o.trigger('keydown', { key: 'Enter' })
    expect(w.props('modelValue')).toBe(THON[0])
    w.unmount()
  })
})
