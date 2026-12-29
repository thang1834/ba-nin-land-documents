// Ô chọn gõ được trong lưới chế độ Bảng của Rà soát OCR (OChonLuoi.vue — tách khỏi OChon 29/11/2026, giữ phím kiểu Excel). Dữ liệu giả.
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import OChonLuoi from '../src/components/ra_soat_ocr/OChonLuoi.vue'

const THON = ['Thôn An Đức, Xã Thử, Tỉnh Thử', 'Thôn Chợ Sa, Xã Thử, Tỉnh Thử'].map(v => ({ value: v, label: v }))

function dung(giaTri = '', them: Record<string, unknown> = {}) {
  const w = mount(OChonLuoi, { props: { items: THON, modelValue: giaTri, ...them,
    'onUpdate:modelValue': (v: string) => w.setProps({ modelValue: v }) }, attachTo: document.body })
  return w
}
const xo = (w: ReturnType<typeof dung>) => (w.get('ul').element as HTMLElement).style.display !== 'none'

describe('OChonLuoi (ô chọn trong lưới Rà soát OCR)', () => {
  it('19/11/2026 ("dropdown này chưa xổ ra"): vào ô bằng phím không xổ, bấm chuột thì xổ; Alt + ↓ vẫn xổ', async () => {
    const w = dung()
    const o = w.get('input')
    await o.trigger('focus')
    expect(xo(w)).toBe(false)
    await o.trigger('click')
    expect(xo(w)).toBe(true)
    await w.findAll('li')[1]!.trigger('mousedown')
    expect(w.props('modelValue')).toBe(THON[1]!.value)
    expect(xo(w)).toBe(false)
    await o.trigger('keydown', { key: 'ArrowDown', altKey: true })
    expect(xo(w)).toBe(true)
    w.unmount()
  })

  it('danh sách đóng: ↑ ↓ Esc không bị chặn (lưới đổi dòng / trả ô); Enter khi đang gõ chốt gợi ý mà không chặn phím', async () => {
    const w = dung()
    const o = w.get('input')
    await o.trigger('focus')
    for (const key of ['ArrowDown', 'ArrowUp', 'Escape']) {
      const e = new KeyboardEvent('keydown', { key, cancelable: true, bubbles: true })
      o.element.dispatchEvent(e)
      expect(e.defaultPrevented).toBe(false)
    }
    await o.setValue('cho')
    const enter = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true, bubbles: true })
    o.element.dispatchEvent(enter)
    expect(enter.defaultPrevented).toBe(false)
    await nextTick()
    expect(w.props('modelValue')).toBe(THON[1]!.value)
    w.unmount()
  })

  it('đang gõ dở rồi Esc, bấm lại ô thì xổ gợi ý theo chữ đang gõ, không bỏ chữ; rời ô nhận chữ ngoài danh sách', async () => {
    const w = dung()
    const o = w.get('input')
    await o.trigger('focus')
    await o.setValue('cho')
    await o.trigger('keydown', { key: 'Escape' })
    await o.trigger('click')
    expect(w.findAll('li').map(l => l.text())).toEqual([THON[1]!.label])
    expect((o.element as HTMLInputElement).value).toBe('cho')
    await o.trigger('keydown', { key: 'Escape' })
    await o.trigger('blur')
    await nextTick()
    expect(w.props('modelValue')).toBe('cho')
    w.unmount()
  })

  it('giuConTro: vào ô không bôi đen cả chữ; danh sách không nhận Tab (tabindex −1)', async () => {
    const w = dung('', { giuConTro: true })
    const boiDen = vi.spyOn(w.get('input').element as HTMLInputElement, 'select')
    await w.get('input').trigger('focus')
    await nextTick()
    expect(boiDen).not.toHaveBeenCalled()
    expect(w.get('ul').attributes('tabindex')).toBe('-1')
    w.unmount()
  })

  it('#1046 đợt 141: nhãn khác giá trị — ô hiện nhãn, chọn/gõ trùng nhãn vẫn nhận giá trị gốc', async () => {
    const w = mount(OChonLuoi, { props: { items: [{ value: 'Chết', label: 'Deceased' }, { value: 'Nam', label: 'Male' }],
      modelValue: 'Chết', 'onUpdate:modelValue': (v: string) => w.setProps({ modelValue: v }) }, attachTo: document.body })
    const o = w.get('input')
    expect((o.element as HTMLInputElement).value).toBe('Deceased')
    await o.trigger('click')
    expect(w.findAll('li').map(l => l.text())).toEqual(['Deceased', 'Male'])
    await w.findAll('li')[1]!.trigger('mousedown')
    expect(w.props('modelValue')).toBe('Nam')
    expect((o.element as HTMLInputElement).value).toBe('Male')
    w.unmount()
  })
})
