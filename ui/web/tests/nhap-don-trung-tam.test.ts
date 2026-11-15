// Trang Nhập đơn khi Nơi làm = Máy chủ trung tâm (components/nhap_don/don-tt.ts): tải tệp lên kho theo sha256 (chỉ tệp thiếu), cầu nối
// đơn đang mở — kéo ảnh điện thoại gửi máy chủ về phiên đơn trên máy một lần mỗi ảnh, ghi kết quả lên máy chủ, đổi phiên thì đóng đơn cũ.
// Dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { _datMoiTruong } from '../src/api/trung-tam'
import { b64SangByte, blobSangB64, type DonMoTt, sha256Hex, taiTepLen, taoCauNoi } from '../src/components/nhap_don/don-tt'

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

  it('cầu nối: mở đơn đang mở, kéo ảnh mới về phiên trên máy một lần, ghi kết quả; phiên đổi → đóng đơn cũ, mở đơn mới', async () => {
    let st: DonMoTt = { id: 5, rev: 1, dong: false, dia_ban_id: 3, anh: {}, anh_goc: {} }
    const goi = datFetch((d, m) => {
      if (m === 'POST' && d === '/api/v1/dia-ban/3/don-mo') return json(st)
      if (d === `/api/v1/don-mo/${st.id}` && m === 'GET') return json(st)
      if (d.includes('/anh/')) return new Response(new Blob(['anh goc']))
      return json({ ok: true })
    })
    let donId = 'aaaaaaaaaaaaaaaa'
    const nap: string[] = []
    let sau = 0
    const c = taoCauNoi({ diaBan: () => 3, donId: () => donId, sauNap: () => { sau++ },
      napAnh: async loai => { nap.push(loai); return { anh: { [loai]: { cat: true } }, cccd: { so: '0', ho_ten: 'GIẢ', nguon: 'qr' } } } })
    await c.mo()
    expect(c.id()).toBe(5)
    expect(nap).toEqual([])                                                    // chưa có ảnh: không tải, không ghi kết quả
    st = { ...st, anh_goc: { truoc: { sha256: 'a'.repeat(64), luc: 'x' } } }
    await c.hoi()
    await c.hoi()                                                              // cùng ảnh: không nạp lại
    expect(nap).toEqual(['truoc'])
    expect(sau).toBe(1)
    const ghi = goi.find(g => g.method === 'PUT')!
    expect(ghi.duong).toBe('/api/v1/don-mo/5/ket-qua')
    expect(ghi.than).toEqual({ anh: { truoc: { sha256: 'a'.repeat(64), cat: true, canh_bao: [] } }, cccd: { so: '0', ho_ten: 'GIẢ', nguon: 'qr' } })
    st = { ...st, anh_goc: { ...st.anh_goc, truoc: { sha256: 'b'.repeat(64), luc: 'y' } } }    // điện thoại chụp lại → nạp lại
    await c.hoi()
    expect(nap).toEqual(['truoc', 'truoc'])
    donId = 'bbbbbbbbbbbbbbbb'                                                 // Đơn mới: phiên đổi → đóng đơn cũ, mở đơn mới
    st = { id: 6, rev: 1, dong: false, dia_ban_id: 3, anh: {}, anh_goc: {} }
    await c.hoi()
    expect(goi.some(g => g.method === 'POST' && g.duong === '/api/v1/don-mo/5/dong')).toBe(true)
    expect(c.id()).toBe(6)
    await c.dong()
    expect(goi.at(-1)!.duong).toBe('/api/v1/don-mo/6/dong')
    expect(c.id()).toBeNull()
  })

  it('đơn trên máy chủ đã đóng (máy khác bấm Đơn mới) → lần hỏi sau mở đơn mới', async () => {
    let lan = 0
    datFetch((d, m) => {
      if (m === 'POST' && d === '/api/v1/dia-ban/3/don-mo') return json({ id: 10 + lan++, rev: 1, dong: false, dia_ban_id: 3, anh: {}, anh_goc: {} })
      if (m === 'GET') return json({ id: 10, rev: 2, dong: true, dia_ban_id: 3, anh: {}, anh_goc: {} })
      return json({ ok: true })
    })
    const c = taoCauNoi({ diaBan: () => 3, donId: () => 'cccccccccccccccc', napAnh: async () => ({ anh: {}, cccd: { so: '', ho_ten: '', nguon: '' } }) })
    await c.mo()
    await c.hoi()
    expect(c.id()).toBeNull()
    await c.hoi()
    expect(c.id()).toBe(11)
  })
})
