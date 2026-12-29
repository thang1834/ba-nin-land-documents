/** Chữ thường, bỏ dấu tiếng Việt (đ → d) — như huong_dan._strip_diacritics của máy chủ: tìm / lọc không cần gõ dấu. */
export function khongDau(s: string): string {
  return (s ?? '').toLowerCase().normalize('NFD').replace(/\p{Mn}/gu, '').replace(/đ/g, 'd')
}

export interface DoanChu { chu: string; khop: boolean }

/** Các khoảng [đầu, cuối) của `chu` khớp một trong các từ `tu` (đã qua khongDau) — so không dấu, không phân biệt hoa thường; khoảng
 *  chồng / sát nhau gộp lại. Để tô chữ khớp ô tìm (trang Hỏi đáp). */
export function viTriKhop(chu: string, tu: string[]): [number, number][] {
  const can = tu.filter(Boolean)
  if (!chu || !can.length) return []
  let phang = ''
  const goc: number[] = []                              // vị trí trong `chu` của từng ký tự trong chuỗi đã bỏ dấu
  for (let i = 0; i < chu.length; i++) for (const c of khongDau(chu[i])) { phang += c; goc.push(i) }
  const khoang: [number, number][] = []
  for (const t of can) {
    for (let p = phang.indexOf(t); p >= 0; p = phang.indexOf(t, p + t.length)) {
      let cuoi = goc[p + t.length - 1] + 1
      while (cuoi < chu.length && !khongDau(chu[cuoi])) cuoi++        // dấu rời (chuỗi dạng NFD) đi theo chữ cái đứng trước
      khoang.push([goc[p], cuoi])
    }
  }
  khoang.sort((a, b) => a[0] - b[0] || a[1] - b[1])
  const gop: [number, number][] = []
  for (const k of khoang) {
    const truoc = gop[gop.length - 1]
    if (truoc && k[0] <= truoc[1]) truoc[1] = Math.max(truoc[1], k[1])
    else gop.push([k[0], k[1]])
  }
  return gop
}

/** Cắt `chu` thành các đoạn khớp / không khớp các từ `tu` (viTriKhop) — vẽ đoạn khớp bằng <mark>, không cần v-html. */
export function chiaDoan(chu: string, tu: string[]): DoanChu[] {
  const doan: DoanChu[] = []
  let vt = 0
  for (const [dau, cuoi] of viTriKhop(chu, tu)) {
    if (dau > vt) doan.push({ chu: chu.slice(vt, dau), khop: false })
    doan.push({ chu: chu.slice(dau, cuoi), khop: true })
    vt = cuoi
  }
  if (vt < chu.length || !doan.length) doan.push({ chu: chu.slice(vt), khop: false })
  return doan
}
