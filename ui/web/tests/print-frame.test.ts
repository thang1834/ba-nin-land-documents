import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import PrintFrame from '../src/components/chung/PrintFrame.vue'

describe('PrintFrame', () => {
  it('html đổi khi lượt in đang chờ nạp: không treo, in sau khi bản MỚI nhất nạp xong', async () => {
    const w = mount(PrintFrame, { props: { html: '<p>a</p>' }, attachTo: document.body })
    const khung = w.get('iframe').element as HTMLIFrameElement
    const inGia = vi.fn()
    Object.defineProperty(khung, 'contentWindow', { value: { focus() {}, print: inGia }, configurable: true })
    const xong = (w.vm as unknown as { inKhung: () => Promise<void> }).inKhung()
    await w.setProps({ html: '<p>b</p>' })                          // bản mới trước khi bản cũ kịp nạp
    await nextTick()
    expect(inGia).not.toHaveBeenCalled()
    await w.get('iframe').trigger('load')                            // bản mới nạp xong
    await xong
    expect(inGia).toHaveBeenCalledTimes(1)
    w.unmount()
  })
})
