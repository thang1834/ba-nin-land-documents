// Thuật ngữ nút thống nhất (UX-2, docs/chuyen-giao-dien/quy-uoc.md mục 3.2a): quét mọi chuỗi trong src/ — chuỗi nguyên văn "Thôi" / "Log"
// (kể cả "Thôi (Esc)") không được làm nhãn nút; "Đóng" chỉ ở các nút trong danh sách giữ riêng bên dưới. Chữ trong câu thường / chú thích
// (vd. "Thôi sửa", "khối Log") không bị bắt vì chỉ khớp chuỗi đứng một mình trong dấu nháy.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

const GOC = join(__dirname, '..', 'src')

function tepNguon(thu: string): string[] {
  return readdirSync(thu).flatMap(ten => {
    const duong = join(thu, ten)
    if (statSync(duong).isDirectory()) return tepNguon(duong)
    return /\.(vue|ts)$/.test(ten) ? [duong] : []
  })
}

/** Chuỗi nằm trong dấu nháy "…" '…' `…` chỉ gồm đúng từ, hoặc từ + " (phím)". */
const cam = (tu: string) => new RegExp('(["\'`])' + tu + '(?: \\([^"\'`]*\\))?\\1')

/** "Đóng" chỉ dành cho hộp chỉ xem / thao tác đã làm ngay (không có gì để hủy). Thêm chỗ mới phải kèm lý do. */
const GIU_DONG: Record<string, string> = {
  'components/quan_tri_trung_tam/MucNguoiDung.vue': 'hộp sửa người dùng: mỗi nút trong hộp đã lưu ngay, Đóng chỉ rời hộp',
  'components/nhap_don/xem-pdf.ts': 'NUT_DONG_PDF: đóng khung xem PDF của trang Nhập đơn, chỉ xem (tách khỏi pages/nhap_don.vue — UX-5)',
}

describe('nhãn nút thống nhất (UX-2)', () => {
  const tep = tepNguon(GOC).map(t => ({ ten: relative(GOC, t).replaceAll('\\', '/'), nd: readFileSync(t, 'utf8') }))

  it('không còn nhãn "Thôi" hay "Log"', () => {
    const vi_pham = tep.filter(t => cam('Thôi').test(t.nd) || cam('Log').test(t.nd)).map(t => t.ten)
    expect(vi_pham).toEqual([])
  })

  it('"Đóng" chỉ ở danh sách giữ riêng', () => {
    const co = tep.filter(t => cam('Đóng').test(t.nd)).map(t => t.ten).sort()
    expect(co).toEqual(Object.keys(GIU_DONG).sort())
  })

  it('bộ quét bắt được nhãn cũ', () => {
    expect(cam('Thôi').test('<UButton label="Thôi" />')).toBe(true)
    expect(cam('Thôi').test('title="Thôi (Esc)"')).toBe(true)
    expect(cam('Log').test('label="Log"')).toBe(true)
    expect(cam('Thôi').test('nút Thôi sửa')).toBe(false)
  })
})
