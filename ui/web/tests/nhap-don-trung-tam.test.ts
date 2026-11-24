// Trang Nhập đơn trên máy chủ trung tâm (components/nhap_don/don-tt.ts): base64 / sha256, tải tệp lên kho theo sha256 (chỉ tệp thiếu).
// Dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { _datMoiTruong } from '../src/api/trung-tam'
import { b64SangByte, blobSangB64, sha256Hex, taiTepLen } from '../src/components/nhap_don/don-tt'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
interface Goi { duong: string; method: string; than: unknown; tho: Uint8Array | null }

function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}
function datFetch(tra: (duong: string, method: string, than: unknown) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const b = init?.body
    const g: Goi = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET',
      than: typeof b === 'string' ? JSON.parse(b) : undefined, tho: b instanceof Uint8Array ? b : null }
    goi.push(g)
    return tra(g.duong, g.method, g.than)
  }, async () => PHIEN)
  return goi
}
const b64 = (s: string) => btoa(s)

describe('Nhập đơn trên máy chủ trung tâm', () => {
  it('base64 / sha256 / blob qua lại', async () => {
    expect(new TextDecoder().decode(b64SangByte(b64('abc')))).toBe('abc')
    expect(await sha256Hex(new TextEncoder().encode('abc'))).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    expect(await blobSangB64(new Blob(['xin chào']))).toBe(btoa(String.fromCharCode(...new TextEncoder().encode('xin chào'))))
  })

  it('tải tệp: hỏi thiếu rồi chỉ PUT tệp thiếu, bỏ tệp null, trả sha256 từng loại', async () => {
    const shaDon = await sha256Hex(new TextEncoder().encode('%PDF don'))
    const shaKy = await sha256Hex(new TextEncoder().encode('png ky'))
    const goi = datFetch(d => (d.endsWith('/tep/thieu') ? json({ thieu: [shaKy] }) : json({ sha256: 'x', co: 1, moi: true })))
    const sha = await taiTepLen(3, { don: b64('%PDF don'), cccd: null, chu_ky: b64('png ky') })
    expect(sha).toEqual({ don: shaDon, chu_ky: shaKy })
    expect(goi.map(g => `${g.method} ${g.duong}`)).toEqual(['POST /api/v1/dia-ban/3/tep/thieu', `PUT /api/v1/dia-ban/3/tep/${shaKy}`])
    expect(goi[0]!.than).toEqual({ sha256: [shaDon, shaKy] })
    expect(new TextDecoder().decode(goi[1]!.tho!)).toBe('png ky')
  })
})
