// Hoàn tác của lưới Bảng Rà soát OCR (src/components/ra_soat_ocr/hoan-tac-luoi.ts — tách khỏi LuoiHoSo.vue 29/11/2026, UX-5): giá trị
// lúc vào ô, ngăn ≤ 100 bước, Esc trả ô, Ctrl + Z trả ô đang gõ trước rồi mới lùi bước. Logic thuần, dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { taoHoanTac, SO_HOAN_TAC } from '../src/components/ra_soat_ocr/hoan-tac-luoi'

function dung(bd: Record<string, string>, toiDa?: number) {
  const o = { ...bd }
  const ghi: string[] = []
  const ht = taoHoanTac((id, c) => o[`${id}|${c}`] ?? null, (id, c, v) => { o[`${id}|${c}`] = v; ghi.push(`${id}|${c}=${v}`) }, toiDa)
  return { o, ghi, ht }
}

describe('taoHoanTac', () => {
  it('rời ô đã đổi → một bước; rời ô không đổi hay dòng không còn → không ghi', () => {
    const { o, ht } = dung({ 'a|C': 'x', 'b|C': 'y' })
    ht.nho('a', 'C', 'x'); ht.chot()
    expect(ht.co()).toBe(false)
    ht.nho('a', 'C', 'x'); o['a|C'] = 'x2'; ht.chot()
    expect(ht.co()).toBe(true)
    ht.boHet()
    ht.nho('z', 'C', 'q'); ht.chot()                             // dòng z không có
    expect(ht.co()).toBe(false)
  })
  it('suaNhieu: chỉ ghi ô thật sự đổi, một bước; lui trả về theo thứ tự ngược', () => {
    const { o, ghi, ht } = dung({ 'a|C': '1', 'b|C': '2' })
    ht.suaNhieu([['a', 'C', '9'], ['b', 'C', '2'], ['z', 'C', '5']])
    expect(ghi).toEqual(['a|C=9'])
    expect(ht.lui()).toBe(true)
    expect(o['a|C']).toBe('1')
    expect(ht.lui()).toBe(false)                                 // hết bước
  })
  it('lui: ô đang gõ đã đổi thì trả ô đó trước, không đụng ngăn; giá trị lúc vào theo giá trị sau khi lùi bước', () => {
    const { o, ht } = dung({ 'a|C': '1', 'b|C': '2' })
    ht.suaNhieu([['b', 'C', '3']])
    ht.nho('a', 'C', '1'); o['a|C'] = 'go'
    expect(ht.lui()).toBe(true)
    expect(o).toEqual({ 'a|C': '1', 'b|C': '3' })
    expect(ht.lui()).toBe(true)                                  // giờ mới lùi bước của b
    expect(o['b|C']).toBe('2')
  })
  it('traO (Esc): chỉ ô đang gõ, chỉ khi đã đổi', () => {
    const { o, ghi, ht } = dung({ 'a|C': '1' })
    ht.nho('a', 'C', '1')
    ht.traO('a', 'C')
    expect(ghi).toEqual([])
    o['a|C'] = '7'
    ht.traO('a', 'D'); ht.traO('b', 'C')
    expect(ghi).toEqual([])
    ht.traO('a', 'C')
    expect(o['a|C']).toBe('1')
  })
  it(`giữ tối đa ${SO_HOAN_TAC} bước (mặc định), bỏ bước cũ nhất`, () => {
    const { o, ht } = dung({ 'a|C': '0' }, 3)
    for (const v of ['1', '2', '3', '4']) ht.suaNhieu([['a', 'C', v]])
    let n = 0
    while (ht.lui()) n++
    expect(n).toBe(3)
    expect(o['a|C']).toBe('1')                                   // bước 0 → 1 đã bị bỏ
  })
})
