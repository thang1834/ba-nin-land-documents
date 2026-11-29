// Hoàn tác của lưới Bảng Rà soát OCR (LuoiHoSo.vue; tách ra 29/11/2026, UX-5): giá trị lúc vào ô (Esc trả về) + ngăn ≤ 100 bước, mỗi
// bước là giá trị CŨ của các ô một thao tác đã đổi (ô vừa gõ, Ctrl + D, kéo ô vuông, dán khối, điền vùng; trang ghi thêm bước của
// Đồng bộ thửa / Alt + 1–3 qua `ghi`). Logic thuần: lưới đưa vào cách đọc giá trị ô theo ID (null = dòng không còn) và cách ghi (phát `sua`).

/** Một ô: [ID dòng, cột, giá trị]. */
export type OLuoi = [id: string, cot: string, v: string]
export const SO_HOAN_TAC = 100

export function taoHoanTac(gt: (id: string, cot: string) => string | null, sua: (id: string, cot: string, v: string) => void,
  toiDa = SO_HOAN_TAC) {
  let luc: { id: string; cot: string; v: string } | null = null
  const ngan: OLuoi[][] = []
  /** Ghi một bước hoàn tác (giá trị CŨ của các ô sắp đổi). */
  function ghi(cu: OLuoi[]) {
    if (!cu.length) return
    ngan.push(cu)
    if (ngan.length > toiDa) ngan.shift()
  }
  return {
    ghi,
    /** Nhớ giá trị lúc vào ô (vào ô, hoặc sau khi lưới tự ghi nhiều ô — Esc / hoàn tác không trả về giá trị trước thao tác). */
    nho(id: string, cot: string, v: string) { luc = { id, cot, v } },
    /** Ô vừa rời đã đổi so với lúc vào → một bước hoàn tác. */
    chot() {
      if (luc && gt(luc.id, luc.cot) !== luc.v && gt(luc.id, luc.cot) !== null) ghi([[luc.id, luc.cot, luc.v]])
      luc = null
    },
    /** Sửa nhiều ô một lần: ghi một bước hoàn tác (chỉ ô thật sự đổi) rồi ghi từng ô. */
    suaNhieu(ds: OLuoi[]) {
      const doi = ds.filter(([id, c, v]) => gt(id, c) !== null && gt(id, c) !== v)
      ghi(doi.map(([id, c]) => [id, c, gt(id, c)!]))
      for (const [id, c, v] of doi) sua(id, c, v)
    },
    /** Ctrl + Z: ô đang gõ đã đổi thì trả ô đó trước, không thì lùi một bước. false = không còn gì để hoàn tác. */
    lui(): boolean {
      if (luc && gt(luc.id, luc.cot) !== luc.v) {
        sua(luc.id, luc.cot, luc.v)
        return true
      }
      const b = ngan.pop()
      if (!b) return false
      for (const [id, c, v] of [...b].reverse()) sua(id, c, v)
      if (luc) luc = { ...luc, v: gt(luc.id, luc.cot) ?? luc.v }
      return true
    },
    /** Esc: trả ô (id, cột) về giá trị lúc vào nếu đã đổi. */
    traO(id: string, cot: string) {
      if (luc && luc.id === id && luc.cot === cot && gt(id, cot) !== luc.v) sua(luc.id, cot, luc.v)
    },
    /** Còn bước để lùi không. */
    co: () => ngan.length > 0,
    /** Sang hồ sơ khác: bỏ mọi bước. */
    boHet() { ngan.length = 0 },
  }
}
