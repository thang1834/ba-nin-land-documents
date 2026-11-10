import { describe, expect, it } from 'vitest'
import { dungMarkdown } from '../src/components/chung/safe-markdown'

describe('SafeMarkdown', () => {
  it('tắt HTML thô: chữ giữ chỗ <…> ngoài dấu mã vẫn hiện, thẻ không thành thẻ (07 D.88)', () => {
    const h = dungMarkdown('Thư mục *<Mã hồ sơ>/* và <img src=x onerror=alert(1)> <script>alert(1)</script>')
    expect(h).toContain('&lt;Mã hồ sơ&gt;')
    expect(h).not.toContain('<img')
    expect(h).not.toContain('<script')
  })

  it('GFM: bảng (bọc khung cuộn ngang), khối mã, danh sách', () => {
    const h = dungMarkdown('| A | B |\n|---|---|\n| 1 | 2 |\n\n```\ndata/\n  dot/\n```\n\n- một\n- hai\n\n1. a\n2. b')
    expect(h).toContain('<div class="gtdd-md-bang"><table>')
    expect(h).toContain('<td>1</td>')
    expect(h).toContain('<pre><code>data/')
    expect(h).toContain('<ul>')
    expect(h).toContain('<ol>')
  })

  it('URL trần thành liên kết, không nuốt ** hay ) (07 B.30)', () => {
    const h = dungMarkdown('**http://127.0.0.1:8501** (xem http://localhost:20128/dashboard)')
    expect(h).toContain('<strong><a href="http://127.0.0.1:8501" target="_blank" rel="noopener noreferrer">http://127.0.0.1:8501</a></strong>')
    expect(h).toContain('href="http://localhost:20128/dashboard"')
    expect(h).toContain('dashboard</a>)')
  })

  it('liên kết nội bộ theo url cũ; javascript: bị bỏ; không ảnh', () => {
    const h = dungMarkdown('[Rà soát](ra_soat_ocr) [x](javascript:alert(1)) ![a](https://example.com/a.png)')
    expect(h).toContain('href="/ra_soat_ocr" data-noi-bo="1"')
    expect(h).not.toContain('href="javascript')
    expect(h).not.toContain('<img')
  })

  it('chỉ http / https: mailto:, //host không thành liên kết (cả tự nhận lẫn [chữ](url))', () => {
    const h = dungMarkdown('mailto:a@b.vn //evil.example/x [m](mailto:a@b.vn) [n](//evil.example) https://ok.example')
    expect(h).not.toContain('href="mailto')
    expect(h).not.toContain('href="//')
    expect(h).toContain('href="https://ok.example"')
  })
})
