// Kiểm cỡ gói dựng (`npm run size`, chạy ngay sau bước dựng trong `npm run check`): mỗi tệp .js / .css trong dist/assets và tổng của chúng,
// đo theo gzip (gần cỡ trình duyệt tải về — máy chủ nén khi gửi), so với ngưỡng ở nguong-co-goi.json (kB = 1000 byte, như Vite in).
// Quá ngưỡng thì in tệp nào, cỡ bao nhiêu, ngưỡng bao nhiêu và thoát mã 1. Quy ước khi vượt: docs/bao-tri.md mục "Cỡ gói giao diện".
import { readFileSync, readdirSync } from 'node:fs'
import { gzipSync } from 'node:zlib'

const nguong = JSON.parse(readFileSync(new URL('./nguong-co-goi.json', import.meta.url), 'utf8'))
const thuMuc = new URL('./dist/assets/', import.meta.url)
const kb = (n) => (n / 1000).toFixed(2) + ' kB'

const tep = readdirSync(thuMuc).filter((t) => /\.(js|css)$/.test(t))
  .map((t) => ({ ten: t, co: gzipSync(readFileSync(new URL(t, thuMuc))).length }))
  .sort((a, b) => b.co - a.co)
if (!tep.length) { console.error('Kiểm cỡ gói: dist/assets không có tệp .js / .css — chạy vite build trước.'); process.exit(1) }

const tong = tep.reduce((s, t) => s + t.co, 0)
const loi = tep.filter((t) => t.co > nguong.tep_toi_da_kb * 1000)
  .map((t) => `  ${t.ten}: ${kb(t.co)} gzip > ngưỡng một tệp ${nguong.tep_toi_da_kb} kB`)
if (tong > nguong.tong_toi_da_kb * 1000) loi.push(`  Tổng ${tep.length} tệp: ${kb(tong)} gzip > ngưỡng tổng ${nguong.tong_toi_da_kb} kB`)

if (loi.length) {
  console.error('Kiểm cỡ gói: vượt ngưỡng (ui/web/nguong-co-goi.json):\n' + loi.join('\n'))
  process.exit(1)
}
console.log(`Kiểm cỡ gói: ${tep.length} tệp, lớn nhất ${tep[0].ten} ${kb(tep[0].co)} gzip (ngưỡng ${nguong.tep_toi_da_kb} kB), ` +
  `tổng ${kb(tong)} gzip (ngưỡng ${nguong.tong_toi_da_kb} kB)`)
