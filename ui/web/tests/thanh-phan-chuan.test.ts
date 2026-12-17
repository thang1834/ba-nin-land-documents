// Chỉ dùng component Nuxt UI v4 (28/11/2026, người dùng: "chúng ta dùng các component chuẩn nuxt 4 nhé không dùng nuxt 3 đâu";
// T1 của docs/chuyen-giao-dien/nang-nuxt-ui-4-13.md (đã xoá 17/12/2026)). Quét phần template của src/**/*.vue (bỏ <script>, <style>, chú thích HTML):
// không viết thẳng <button> / <select> / <textarea> / <dialog> / <details> / <hr> / <input> hay lớp phủ role="dialog" tự dựng —
// trừ ô chọn tệp <input type="file" class="hidden"> mở bằng UButton. Chỗ buộc phải tự dựng khai ở GIU_RIENG kèm lý do (cùng danh sách
// ngoại lệ ở docs/giao-dien.md mục 1); thêm thẻ thuần ở tệp khác, thêm loại thẻ ở tệp đã khai, hay gỡ hết thẻ của một tệp mà quên bỏ
// dòng ở đây thì test đỏ.
// Giới hạn: bộ quét chỉ đọc thẻ viết thẳng trong template — không bắt thẻ dựng động (`<component :is="'button'">`, `h('button')`
// trong script / tệp .ts); danh sách giữ riêng khóa theo tệp + loại thẻ, không theo số lượng (thêm một ô cùng loại vào tệp đã khai không đỏ).
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

const GOC = join(__dirname, '..', 'src')

function tep(thu: string): string[] {
  return readdirSync(thu).flatMap(ten => {
    const duong = join(thu, ten)
    if (statSync(duong).isDirectory()) return tep(duong)
    return ten.endsWith('.vue') ? [duong] : []
  })
}
const tuongDoi = (d: string) => relative(GOC, d).replaceAll('\\', '/')

/** Chỗ được giữ thẻ thuần: khóa = tệp (tính từ src/), giá trị = [các loại thẻ được giữ, lý do]. Thêm chỗ mới phải kèm lý do. */
const GIU_RIENG: Record<string, [string[], string]> = {
  'components/chung/EditableGrid.vue': [['input', 'select'],
    'lưới sửa ô cuộn ảo của Sổ theo dõi (500 dòng × 30 cột): một UInput / USelect mỗi ô quá nặng; ô gốc nhận giá trị khi rời ô'],
  'components/ra_soat_ocr/LuoiHoSo.vue': [['button', 'input'],
    'chế độ Bảng của Rà soát OCR gõ như Excel (bôi khối, dán khối, Enter / ↑ ↓) và nút hiện lại cột ẩn trong tiêu đề lưới (đã xét khi tách tệp UX-5, 29/11/2026: giữ)'],
  'components/ra_soat_ocr/OChonLuoi.vue': [['input'],
    'ô chọn gõ được trong lưới Bảng của Rà soát OCR: vào ô bằng phím không xổ, ↑ ↓ Enter Esc nhường cho lưới — UInputMenu tự xổ và chặn các phím đó'],
  'components/tiep_nhan/TiepNhanTrungTam.vue': [['button'],
    'dải ảnh nhỏ các trang của hồ sơ (nút là ảnh xem trước, bấm sang trang; đã xét khi tách tệp UX-5, 29/11/2026: giữ — đổi sang UButton là đổi giao diện)'],
  'pages/nhap_don.vue': [['input'],
    'ô chọn tệp type="file" trong suốt phủ lên UButton (nhãn .nd-chon-tep) — cùng loại ô tệp ẩn nhưng không mang lớp hidden (đã xét khi tách tệp UX-5, 29/11/2026: giữ)'],
}

const THE = ['button', 'select', 'textarea', 'dialog', 'details', 'hr', 'input'] as const

/** Phần template của một tệp .vue: bỏ khối <script>, <style> và chú thích HTML (chú thích hay nhắc tên thẻ cũ). */
function phanTemplate(ma: string): string {
  return ma
    .replace(/<script\b[\s\S]*?<\/script>/g, '')
    .replace(/<style\b[\s\S]*?<\/style>/g, '')
    .replace(/<!--[\s\S]*?-->/g, '')
}

/** Chữ thuộc tính của thẻ mở bắt đầu ở `tu` (ngay sau tên thẻ) tới dấu `>` ngoài ngoặc kép — biểu thức `el => …` trong thuộc tính không cắt thẻ. */
function thuocTinh(ma: string, tu: number): string {
  let ngoac = ''
  for (let i = tu; i < ma.length; i++) {
    const c = ma[i]
    if (ngoac) { if (c === ngoac) ngoac = '' }
    else if (c === '"' || c === "'") ngoac = c
    else if (c === '>') return ma.slice(tu, i)
  }
  return ma.slice(tu)
}

/** Ô chọn tệp ẩn mở bằng nút: type="file" và lớp tĩnh có hidden. */
function laOTepAn(tt: string): boolean {
  return /(?<![:\w-])type="file"/.test(tt) && /(?<![:\w-])class="[^"]*\bhidden\b[^"]*"/.test(tt)
}

/** Các loại thẻ thuần (đã sắp, không trùng) trong một tệp .vue; 'role-dialog' = lớp phủ role="dialog" tự dựng. */
function theThuan(ma: string): string[] {
  const tpl = phanTemplate(ma)
  const co = new Set<string>()
  for (const m of tpl.matchAll(new RegExp(`<(${THE.join('|')})(?=[\\s>/])`, 'g'))) {
    const ten = m[1]
    if (ten === 'input' && laOTepAn(thuocTinh(tpl, m.index + m[0].length))) continue
    co.add(ten)
  }
  if (/(?<![:\w-])role=["']dialog["']/.test(tpl)) co.add('role-dialog')
  return [...co].sort()
}

describe('mã nguồn giao diện: thành phần Nuxt UI thay thẻ HTML thuần', () => {
  it('bộ quét: bỏ chú thích / script, nhận ô tệp ẩn, không bị => trong thuộc tính cắt thẻ', () => {
    expect(theThuan('<template><!-- thay <button title> --><UButton /></template><script>// <input> / <select></script>')).toEqual([])
    expect(theThuan('<template><input :ref="el => { o = el }" type="file"\n class="hidden" @change="c"></template>')).toEqual([])
    expect(theThuan('<template><input type="file" accept="image/*"></template>')).toEqual(['input'])
    expect(theThuan('<template><input class="hidden" type="text"><hr/><details><summary>a</summary></details></template>'))
      .toEqual(['details', 'hr', 'input'])
    expect(theThuan('<template><div role="dialog"><button\n type="button">x</button></div><UTextarea /></template>'))
      .toEqual(['button', 'role-dialog'])
  })

  it('không viết thẻ thuần ngoài các chỗ giữ riêng', () => {
    const dsTep = tep(GOC)
    expect(dsTep.length).toBeGreaterThan(50)
    const thay: Record<string, string[]> = {}
    for (const d of dsTep) {
      const co = theThuan(readFileSync(d, 'utf8'))
      if (co.length) thay[tuongDoi(d)] = co
    }
    const giu = Object.fromEntries(Object.entries(GIU_RIENG).map(([f, [the]]) => [f, [...the].sort()]))
    expect(thay).toEqual(giu)
  })

  it('mỗi chỗ giữ riêng có lý do', () => {
    for (const [, [the, lyDo]] of Object.entries(GIU_RIENG)) {
      expect(the.length).toBeGreaterThan(0)
      expect(lyDo.length).toBeGreaterThan(20)
    }
  })
})
