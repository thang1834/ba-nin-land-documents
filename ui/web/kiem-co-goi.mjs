// Kiểm cỡ gói dựng (`npm run size`, chạy ngay sau bước dựng trong `npm run check`), đo theo gzip (gần cỡ trình duyệt tải về —
// máy chủ nén khi gửi), so với ngưỡng ở nguong-co-goi.json (kB = 1000 byte, như Vite in). Ba ngưỡng:
//   - tải đầu: tổng .js / .css mà dist/index.html kéo ngay (entry + modulepreload + css) — cỡ người dùng chờ lúc mở trang;
//   - một tệp nạp lười: từng tệp .js / .css còn lại trong dist/assets (trang/thư viện chỉ tải khi mở đúng trang);
//   - tổng mọi tệp .js / .css trong dist/assets.
// Không đặt ngưỡng riêng cho tệp entry: từ Vite 8.4 (rolldown 1.3.3) chunk dùng chung mà entry thực thi được gộp vào entry
// (sửa thứ tự CSS/thực thi, rolldown#9963) nên entry phình theo cách chia chunk, không theo cỡ tải thật — tải đầu mới là
// số cần canh (16/12/2026: entry 82,32 → 233,21 kB nhưng tải đầu 278,37 → 264,56 kB, tổng 895,17 → 877,33 kB).
// Quá ngưỡng thì in chỗ nào, cỡ bao nhiêu, ngưỡng bao nhiêu và thoát mã 1. Quy ước khi vượt: docs/bao-tri.md mục "Cỡ gói giao diện".
import { readFileSync, readdirSync } from 'node:fs'
import { gzipSync } from 'node:zlib'

const nguong = JSON.parse(readFileSync(new URL('./nguong-co-goi.json', import.meta.url), 'utf8'))
const thuMuc = new URL('./dist/assets/', import.meta.url)
const kb = (n) => (n / 1000).toFixed(2) + ' kB'

const tep = readdirSync(thuMuc).filter((t) => /\.(js|css)$/.test(t))
  .map((t) => ({ ten: t, co: gzipSync(readFileSync(new URL(t, thuMuc))).length }))
  .sort((a, b) => b.co - a.co)
if (!tep.length) { console.error('Kiểm cỡ gói: dist/assets không có tệp .js / .css — chạy vite build trước.'); process.exit(1) }

const html = readFileSync(new URL('./dist/index.html', import.meta.url), 'utf8')
const tenTaiDau = new Set([...html.matchAll(/(?:src|href)="\.\/assets\/([^"]+\.(?:js|css))"/g)].map((m) => m[1]))
const taiDau = tep.filter((t) => tenTaiDau.has(t.ten))
if (!taiDau.length) { console.error('Kiểm cỡ gói: dist/index.html không kéo tệp assets .js / .css nào — bản dựng hỏng?'); process.exit(1) }
const coTaiDau = taiDau.reduce((s, t) => s + t.co, 0)
const napLuoi = tep.filter((t) => !tenTaiDau.has(t.ten))

const tong = tep.reduce((s, t) => s + t.co, 0)
const loi = napLuoi.filter((t) => t.co > nguong.tep_toi_da_kb * 1000)
  .map((t) => `  ${t.ten}: ${kb(t.co)} gzip > ngưỡng một tệp nạp lười ${nguong.tep_toi_da_kb} kB`)
if (coTaiDau > nguong.tai_dau_toi_da_kb * 1000)
  loi.push(`  Tải đầu ${taiDau.length} tệp (${taiDau.map((t) => t.ten).join(', ')}): ${kb(coTaiDau)} gzip > ngưỡng tải đầu ${nguong.tai_dau_toi_da_kb} kB`)
if (tong > nguong.tong_toi_da_kb * 1000) loi.push(`  Tổng ${tep.length} tệp: ${kb(tong)} gzip > ngưỡng tổng ${nguong.tong_toi_da_kb} kB`)

if (loi.length) {
  console.error('Kiểm cỡ gói: vượt ngưỡng (ui/web/nguong-co-goi.json):\n' + loi.join('\n'))
  process.exit(1)
}
console.log(`Kiểm cỡ gói: tải đầu ${taiDau.length} tệp ${kb(coTaiDau)} gzip (ngưỡng ${nguong.tai_dau_toi_da_kb} kB), ` +
  `tệp nạp lười lớn nhất ${napLuoi[0].ten} ${kb(napLuoi[0].co)} gzip (ngưỡng ${nguong.tep_toi_da_kb} kB), ` +
  `tổng ${tep.length} tệp ${kb(tong)} gzip (ngưỡng ${nguong.tong_toi_da_kb} kB)`)
