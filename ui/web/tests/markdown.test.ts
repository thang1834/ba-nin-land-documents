import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import MarkdownNhe from '../src/components/chung/MarkdownNhe.vue'

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)', component: { template: '<div/>' } }] })

describe('MarkdownNhe', () => {
  it('thoát HTML của dữ liệu, chỉ đổi **đậm**, `mã`, liên kết trang nội bộ', () => {
    const w = mount(MarkdownNhe, {
      props: { cau: 'Thôn <img src=x onerror=alert(1)> **đậm** `mã` [Rà soát OCR](ra_soat_ocr) [x](https://evil.example)' },
      global: { plugins: [router] },
    })
    const h = w.html()
    expect(h).not.toContain('<img')
    expect(h).toContain('&lt;img')
    expect(h).toContain('<strong>đậm</strong>')
    expect(h).toContain('<code>mã</code>')
    expect(h).toContain('href="/ra_soat_ocr"')
    expect(h).not.toContain('href="https://evil.example"')
  })
})
