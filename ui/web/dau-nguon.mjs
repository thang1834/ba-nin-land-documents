// Dấu nguồn của bản dựng giao diện: băm SHA-256 các file nguồn quyết định nội dung ui/web/dist (src/**, index.html, vite.config.ts,
// package-lock.json; bỏ src/route-map.d.ts do vue-router tự sinh lúc dựng). `npm run build` ghi dấu này vào dist/dau_nguon.txt;
// dong_goi/dong_goi.py (dau_nguon_web) tính lại đúng cách này trên cây mã rồi so — dist dựng từ nguồn cũ thì dừng đóng gói.
// Cách băm (PHẢI giống bản Python): đường dẫn tương đối kiểu posix xếp tăng; mỗi file cập nhật `<đường dẫn>\0<nội dung, CRLF → LF>\0`.
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, sep, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

export const FILE_GOC = ['index.html', 'vite.config.ts', 'package-lock.json']
export const BO_QUA = ['src/route-map.d.ts']

function duyet(thu_muc, out) {
  for (const ten of readdirSync(thu_muc)) {
    const p = join(thu_muc, ten)
    if (statSync(p).isDirectory()) duyet(p, out)
    else out.push(p)
  }
  return out
}

export function dauNguon(goc) {
  const ds = [...duyet(join(goc, 'src'), []).map(p => relative(goc, p).split(sep).join('/')), ...FILE_GOC]
    .filter(p => !BO_QUA.includes(p))
    .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))
  const h = createHash('sha256')
  for (const p of ds) {
    const noi = readFileSync(join(goc, p)).toString('latin1').replace(/\r\n/g, '\n')
    h.update(Buffer.from(p, 'utf8'))
    h.update(Buffer.from([0]))
    h.update(Buffer.from(noi, 'latin1'))
    h.update(Buffer.from([0]))
  }
  return h.digest('hex')
}

// node dau-nguon.mjs → in dấu của thư mục ui/web (test pytest so với bản Python)
if (process.argv[1] && process.argv[1].endsWith('dau-nguon.mjs')) {
  console.log(dauNguon(dirname(fileURLToPath(import.meta.url))))
}
