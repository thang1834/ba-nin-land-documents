import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { CAU_CHUA_CHON_DIA_BAN, nguonMay, taoNguonTrungTam } from '../src/components/ban_do/nguon'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
interface Goi { duong: string; method: string; auth: string }
function datFetch(tra: (duong: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: decodeURIComponent(String(url).replace(PHIEN.may_chu, '')), method: init?.method ?? 'GET',
      auth: String((init?.headers as Record<string, string> | undefined)?.Authorization ?? '') }
    goi.push(g)
    return tra(g.duong)
  }, async () => PHIEN)
  return goi
}

describe('nguồn Bản đồ trên máy chủ trung tâm', () => {
  it('mọi lượt đọc gọi đúng tuyến của địa bàn đang chọn, kèm phiên đăng nhập; trả nguyên dạng như máy chủ giao diện', async () => {
    const goi = datFetch(d => json(d.includes('tong-quan') ? { che_do: 'trung_tam', su_kien_id: 7 } : { to: [], ds: [] }))
    let id: number | null = 3
    const n = taoNguonTrungTam(() => id)
    expect(n.quyChu).toBe(false)
    expect((await n.tongQuan()).che_do).toBe('trung_tam')
    await n.to({ so_to: '25', bo_phu: 'nam_gia_nn', cach: 'hai_cap' })
    await n.nhieuTo({ so_to: '1,11,25' })
    await n.canQuyChu({ cach: 'hai_cap' })
    await n.canQuyChu()
    await n.timChu('nguyễn văn')
    id = 5
    await n.tongQuan()
    expect(goi.map(g => g.duong)).toEqual([
      '/api/v1/dia-ban/3/ban-do/tong-quan',
      '/api/v1/dia-ban/3/ban-do/to?so_to=25&bo_phu=nam_gia_nn&cach=hai_cap',
      '/api/v1/dia-ban/3/ban-do/nhieu-to?so_to=1,11,25',
      '/api/v1/dia-ban/3/ban-do/can-quy-chu?cach=hai_cap',
      '/api/v1/dia-ban/3/ban-do/can-quy-chu',
      '/api/v1/dia-ban/3/ban-do/tim-chu?q=nguyễn+văn',
      '/api/v1/dia-ban/5/ban-do/tong-quan',
    ])
    expect(goi.every(g => g.method === 'GET' && g.auth === 'Bearer chuoi-phien')).toBe(true)
  })

  it('chưa chọn địa bàn → câu rõ, không gọi máy chủ; lỗi máy chủ thành LoiApi mang câu của máy chủ', async () => {
    const goi = datFetch(() => json({ loi: 'Bạn không có quyền ở địa bàn này.', ma: 'khong_du_quyen' }, 403))
    const e1 = await taoNguonTrungTam(() => null).tongQuan().catch(x => x) as LoiApi
    expect([e1 instanceof LoiApi, e1.loi, goi.length]).toEqual([true, CAU_CHUA_CHON_DIA_BAN, 0])
    const e2 = await taoNguonTrungTam(() => 3).to({ so_to: '1' }).catch(x => x) as LoiApi
    expect([e2.status, e2.ma, e2.loi]).toEqual([403, 'khong_du_quyen', 'Bạn không có quyền ở địa bàn này.'])
  })

  it('nghe: chỉ sự kiện "ban_do" của đúng địa bàn mới làm trang đọc lại', async () => {
    const khoi = [
      { id: 8, event: 'sua', data: { doi_tuong: 'ra_soat_dong', doi_tuong_id: '1', dia_ban_id: 3, du_lieu: {} } },
      { id: 9, event: 'nhap', data: { doi_tuong: 'ban_do', doi_tuong_id: '4', dia_ban_id: 4, du_lieu: {} } },
      { id: 10, event: 'nhap', data: { doi_tuong: 'ban_do', doi_tuong_id: '3', dia_ban_id: 3, du_lieu: {} } },
    ].map(k => `id: ${k.id}\nevent: ${k.event}\ndata: ${JSON.stringify(k.data)}\n\n`).join('')
    const goi = datFetch(() => new Response(khoi, { headers: { 'Content-Type': 'text/event-stream' } }))
    let doi = 0
    const dung = taoNguonTrungTam(() => 3).nghe(7, () => { doi++ })
    await new Promise(r => setTimeout(r, 20))
    dung?.()
    expect(goi[0]!.duong).toBe('/api/v1/su-kien?tu=7')
    expect(doi).toBe(1)
  })

  it('nguồn máy này: tab Quy chủ có, không có luồng sự kiện', () => {
    expect(nguonMay.quyChu).toBe(true)
    expect(nguonMay.nghe(0, () => {})).toBeNull()
  })
})
