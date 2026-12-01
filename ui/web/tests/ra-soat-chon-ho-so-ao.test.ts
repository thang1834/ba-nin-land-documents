// Hai ô chọn hồ sơ của Rà soát OCR (Hồ sơ ở thanh trên, Mã hồ sơ ở bộ lọc) là USelectMenu bật `virtualize` từ 29/11/2026: danh sách
// nghìn mục chỉ dựng phần đang thấy (đo 3.000 mục: mở 2.136 → 49 ms, gõ lọc 313 → 37 ms). Ô Hồ sơ có mục là đối tượng {label, value}
// mà giá trị là chuỗi mã nên cần `by` — thiếu thì mở danh sách không cuộn tới hồ sơ đang chọn.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const nguon = readFileSync(join(__dirname, '..', 'src', 'pages', 'ra_soat_ocr.vue'), 'utf8')
const the = (items: string) => nguon.match(new RegExp(`<USelectMenu[^>]*:items="${items}"[^>]*>`))?.[0] ?? ''

describe('ô chọn hồ sơ của Rà soát OCR', () => {
  it('ô Hồ sơ và ô Mã hồ sơ bật virtualize; ô Hồ sơ có by so mã với mục', () => {
    expect(the('luaChonHoSo')).toMatch(/\svirtualize[\s>]/)
    expect(the('luaChonHoSo')).toContain(':by="khopMaHoSo"')
    expect(the('maHoSoLoc')).toMatch(/\svirtualize[\s>]/)
  })
})
