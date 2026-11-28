// Đổi chuỗi phiên web (BM-8, 28/11/2026 — trung_tam/xac_thuc.py): trả lời mang header X-BaNin-Phien-Moi → ghi vào đúng nơi đang giữ
// phiên; mọi lời gọi đọc lại chuỗi (thẻ khác vừa ghi chuỗi mới dùng theo ngay); 401 của chuỗi cũ khi nơi giữ phiên đã có chuỗi khác →
// gọi lại bằng chuỗi đó, không về màn đăng nhập; luồng sự kiện nối lại bằng chuỗi mới; header X-BaNin-Phien-Cu không khớp chuỗi vừa gửi
// (trả lời bộ đệm trình duyệt phát lại) thì bỏ.
import { createHash } from 'node:crypto'
import { beforeEach, describe, expect, it } from 'vitest'
import type { LoiApi } from '../src/api/client'
import { _datMoiTruong, ngheSuKien, trungTam } from '../src/api/trung-tam'
import { doiPhienWeb, HEADER_PHIEN_CU, HEADER_PHIEN_MOI, KHOA_PHIEN, phienWeb } from '../src/api/web'

const json = (than: unknown, status = 200, dau: Record<string, string> = {}) =>
  new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json', ...dau } })
/** Hai header máy chủ gắn khi đổi chuỗi `cu` → `moi` (trung_tam/bao_mat.py). */
const doi = (cu: string, moi: string) =>
  ({ [HEADER_PHIEN_MOI]: moi, [HEADER_PHIEN_CU]: createHash('sha256').update(cu).digest('hex').slice(0, 16) })
const cho = (dieuKien: () => boolean) => new Promise<void>((xong, hong) => {
  let lan = 0
  const t = setInterval(() => { if (dieuKien()) { clearInterval(t); xong() } else if (++lan > 200) { clearInterval(t); hong(new Error('chờ quá lâu')) } }, 5)
})

/** fetch giả (trình duyệt, không trong app): ghi chuỗi phiên của từng lời gọi, trả theo `tra(lần, chuỗi)`. */
function datFetch(tra: (lan: number, chuoi: string) => Response) {
  const chuoi: string[] = []
  _datMoiTruong(async (_url, init) => {
    chuoi.push(String((init!.headers as Record<string, string>).Authorization).replace('Bearer ', ''))
    return tra(chuoi.length - 1, chuoi.at(-1)!)
  }, null)
  return chuoi
}

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
})

describe('đổi chuỗi phiên web', () => {
  it('ghi chuỗi mới vào đúng nơi đang giữ chuỗi cũ; nơi đã giữ chuỗi khác thì thôi', () => {
    localStorage.setItem(KHOA_PHIEN, 'cu')
    doiPhienWeb('cu', 'moi')
    expect([localStorage.getItem(KHOA_PHIEN), sessionStorage.getItem(KHOA_PHIEN)]).toEqual(['moi', null])
    sessionStorage.setItem(KHOA_PHIEN, 'the')                                 // mã ghép: phiên của thẻ
    doiPhienWeb('the', 'the-moi')
    expect([localStorage.getItem(KHOA_PHIEN), sessionStorage.getItem(KHOA_PHIEN)]).toEqual(['moi', 'the-moi'])
    doiPhienWeb('khac', 'x')                                                 // đăng xuất / đăng nhập lại rồi: không ghi đè
    expect([localStorage.getItem(KHOA_PHIEN), sessionStorage.getItem(KHOA_PHIEN)]).toEqual(['moi', 'the-moi'])
  })

  it('trả lời mang chuỗi mới → lời gọi sau dùng chuỗi mới; mỗi lời gọi đọc lại chuỗi (thẻ khác vừa ghi)', async () => {
    localStorage.setItem(KHOA_PHIEN, 'cu')
    const chuoi = datFetch(lan => json({ ok: lan }, 200, lan === 0 ? doi('cu', 'moi') : {}))
    await trungTam.get('/api/v1/dia-ban')
    await trungTam.get('/api/v1/toi')
    localStorage.setItem(KHOA_PHIEN, 'the-khac-ghi')
    await trungTam.get('/api/v1/toi')
    expect(chuoi).toEqual(['cu', 'moi', 'the-khac-ghi'])
  })

  it('trả lời mang chuỗi mới của chuỗi KHÁC (bộ đệm trình duyệt phát lại trả lời cũ) thì bỏ, giữ chuỗi đang dùng', async () => {
    localStorage.setItem(KHOA_PHIEN, 'dang-dung')
    const chuoi = datFetch(lan => json({ ok: lan }, 200, lan === 0 ? doi('phien-truoc', 'da-chet') : {}))
    await trungTam.get('/api/v1/tiep-nhan/1/anh/1')
    await trungTam.get('/api/v1/toi')
    expect([chuoi, phienWeb()]).toEqual([['dang-dung', 'dang-dung'], 'dang-dung'])
  })

  it('401 của chuỗi cũ khi nơi giữ phiên đã có chuỗi khác: gọi lại một lần bằng chuỗi đó, không bỏ phiên; 401 thật thì bỏ', async () => {
    localStorage.setItem(KHOA_PHIEN, 'cu')
    const chuoi = datFetch((lan, c) => {
      if (lan === 0) localStorage.setItem(KHOA_PHIEN, 'moi')                 // thẻ khác nhận chuỗi mới trong lúc lời gọi này đang bay
      return c === 'moi' ? json({ ok: 1 }) : json({ loi: 'Phiên hết hạn', ma: 'chua_dang_nhap' }, 401)
    })
    expect(await trungTam.post('/api/v1/viec', { a: 1 })).toEqual({ ok: 1 })
    expect([chuoi, phienWeb()]).toEqual([['cu', 'moi'], 'moi'])
    const het = datFetch(() => json({ loi: 'x', ma: 'chua_dang_nhap' }, 401))
    expect((await trungTam.get('/api/v1/toi').catch(e => e) as LoiApi).status).toBe(401)
    expect([het, phienWeb()]).toEqual([['moi'], null])                       // chuỗi đang giữ cũng 401: hết phiên, về màn đăng nhập
  })

  it('luồng sự kiện: nhận chuỗi mới ở trả lời; hết phiên của chuỗi cũ khi đã có chuỗi mới thì nối lại ngay bằng chuỗi mới', async () => {
    localStorage.setItem(KHOA_PHIEN, 'cu')
    const ma = new TextEncoder()
    const luong = (khuc: string, dau: Record<string, string> = {}) => new Response(new ReadableStream({
      start(c) { c.enqueue(ma.encode(khuc)); if (!khuc.startsWith('id: 9')) c.close() } }), { status: 200, headers: dau })
    const chuoi = datFetch(lan => (lan === 0 ? luong('event: het_phien\ndata: {}\n\n', doi('cu', 'moi'))
      : luong('id: 9\nevent: sua\ndata: {"doi_tuong":"x","doi_tuong_id":"1","dia_ban_id":null,"du_lieu":{}}\n\n')))
    const nhan: number[] = [], ketNoi: boolean[] = []
    let het = false
    const dung = ngheSuKien(0, sk => nhan.push(sk.id), { ketNoi: c => ketNoi.push(c), het: () => { het = true }, ngu: async () => undefined })
    await cho(() => nhan.length === 1)
    dung()
    expect([chuoi, nhan, het, phienWeb()]).toEqual([['cu', 'moi'], [9], false, 'moi'])
  })
})
