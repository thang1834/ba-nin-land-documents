import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import { CAU_CHUA_CHON_DIA_BAN, taoNguonTrungTam } from '../src/components/ban_do/nguon'
import { chu } from '../src/ngon-ngu'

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
    let tdp = ''
    const n = taoNguonTrungTam(() => id, () => tdp)
    expect([n.quyChu(null), n.quyChu({ sua_duoc: false } as never), n.quyChu({ sua_duoc: true } as never)]).toEqual([false, false, true])
    expect((await n.tongQuan()).che_do).toBe('trung_tam')
    await n.to({ so_to: '25', bo_phu: 'nam_gia_nn', cach: 'hai_cap' })
    await n.nhieuTo({ so_to: '1,11,25' })
    await n.canQuyChu({ cach: 'hai_cap' })
    await n.canQuyChu()
    await n.timChu('nguyễn văn')
    tdp = 'Thôn A'                                     // ô Thôn / TDP: đi kèm mọi lượt đọc theo TDP (không kèm tổng quan, tìm tên)
    await n.to({ so_to: '1' })
    await n.nhieuTo({ so_to: '1' })
    await n.canQuyChu()
    await n.timChu('a')
    await n.dichQuyChu.the({ so_to: '1', ma: '1_2' })
    id = 5
    await n.tongQuan()
    expect(goi.map(g => g.duong)).toEqual([
      '/api/v1/dia-ban/3/ban-do/tong-quan',
      '/api/v1/dia-ban/3/ban-do/to?so_to=25&bo_phu=nam_gia_nn&cach=hai_cap',
      '/api/v1/dia-ban/3/ban-do/nhieu-to?so_to=1,11,25',
      '/api/v1/dia-ban/3/ban-do/can-quy-chu?cach=hai_cap',
      '/api/v1/dia-ban/3/ban-do/can-quy-chu',
      '/api/v1/dia-ban/3/ban-do/tim-chu?q=nguyễn+văn',
      '/api/v1/dia-ban/3/ban-do/to?so_to=1&tdp=Thôn+A',
      '/api/v1/dia-ban/3/ban-do/nhieu-to?so_to=1&tdp=Thôn+A',
      '/api/v1/dia-ban/3/ban-do/can-quy-chu?tdp=Thôn+A',
      '/api/v1/dia-ban/3/ban-do/tim-chu?q=a',
      '/api/v1/dia-ban/3/ban-do/thua?so_to=1&ma=1_2&tdp=Thôn+A',
      '/api/v1/dia-ban/5/ban-do/tong-quan',
    ])
    expect(goi.every(g => g.method === 'GET' && g.auth === 'Bearer chuoi-phien')).toBe(true)
  })

  it('sheetDrive: hỏi máy chủ theo TDP của thửa, trả nguyên {tdp, ten_file, url} (chưa ánh xạ → url null)', async () => {
    const goi = datFetch(d => json(d.includes('Mỏ+Thổ')
      ? { tdp: 'Mỏ Thổ', ten_file: 'TDP Mỏ Thổ', url: 'https://drive.google.com/file/d/abc/view' }
      : { tdp: 'Đức Liễn', ten_file: null, url: null }))
    const n = taoNguonTrungTam(() => 3)
    expect((await n.dichQuyChu.sheetDrive('Mỏ Thổ')).url).toContain('drive.google.com')
    expect((await n.dichQuyChu.sheetDrive('Đức Liễn')).url).toBeNull()
    expect(goi.map(g => g.duong)).toEqual([
      '/api/v1/dia-ban/3/ban-do/sheet-drive?tdp=Mỏ+Thổ',
      '/api/v1/dia-ban/3/ban-do/sheet-drive?tdp=Đức+Liễn',
    ])
  })

  it('dongBoSheet: POST thử/ghi kèm mã kế hoạch', async () => {
    const goi = datFetch(() => json({ tdp: 'Mỏ Thổ', se_ghi: 1, giong_nhau: 0, bo_qua: 0, xung_dot: 0,
      ma_ke_hoach: 'abc', chi_tiet_ghi: [], chi_tiet_bo_qua: [] }))
    const n = taoNguonTrungTam(() => 3)
    await n.dichQuyChu.dongBoSheet('Mỏ Thổ', 'thu')
    await n.dichQuyChu.dongBoSheet('Mỏ Thổ', 'ghi', 'abc')
    expect(goi.map(g => [g.method, g.duong])).toEqual([
      ['POST', '/api/v1/dia-ban/3/ban-do/dong-bo-sheet'],
      ['POST', '/api/v1/dia-ban/3/ban-do/dong-bo-sheet'],
    ])
  })

  it('chưa chọn địa bàn → câu rõ, không gọi máy chủ; lỗi máy chủ thành LoiApi mang câu của máy chủ', async () => {
    const goi = datFetch(() => json({ loi: 'Bạn không có quyền ở địa bàn này.', ma: 'khong_du_quyen' }, 403))
    const e1 = await taoNguonTrungTam(() => null).tongQuan().catch(x => x) as LoiApi
    expect([e1 instanceof LoiApi, e1.loi, goi.length]).toEqual([true, chu(CAU_CHUA_CHON_DIA_BAN), 0])
    const e2 = await taoNguonTrungTam(() => 3).to({ so_to: '1' }).catch(x => x) as LoiApi
    expect([e2.status, e2.ma, e2.loi]).toEqual([403, 'khong_du_quyen', 'Bạn không có quyền ở địa bàn này.'])
  })

  it('nghe: sự kiện "ban_do" / "quy_chu" của đúng địa bàn — đọc lại cả trang / vá một thửa', async () => {
    const khoi = [
      { id: 8, event: 'sua', data: { doi_tuong: 'ra_soat_dong', doi_tuong_id: '1', dia_ban_id: 3, du_lieu: {} } },
      { id: 9, event: 'nhap', data: { doi_tuong: 'ban_do', doi_tuong_id: '4', dia_ban_id: 4, du_lieu: {} } },
      { id: 10, event: 'nhap', data: { doi_tuong: 'ban_do', doi_tuong_id: '3', dia_ban_id: 3, du_lieu: {} } },
      { id: 11, event: 'sua', data: { doi_tuong: 'quy_chu', doi_tuong_id: '25_2', dia_ban_id: 3, du_lieu: { ma: '25_2', cot: ['Tên chủ'] } } },
      { id: 12, event: 'sua', data: { doi_tuong: 'quy_chu', doi_tuong_id: '1_1', dia_ban_id: 4, du_lieu: { ma: '1_1', cot: ['Tên chủ'] } } },
    ].map(k => `id: ${k.id}\nevent: ${k.event}\ndata: ${JSON.stringify(k.data)}\n\n`).join('')
    const goi = datFetch(() => new Response(khoi, { headers: { 'Content-Type': 'text/event-stream' } }))
    let doi = 0
    const qc: string[] = []
    const dung = taoNguonTrungTam(() => 3).nghe(7, { banDo: () => { doi++ }, quyChu: ma => { qc.push(ma) } })
    await new Promise(r => setTimeout(r, 20))
    dung?.()
    expect(goi[0]!.duong).toBe('/api/v1/su-kien?tu=7')
    expect([doi, qc]).toEqual([1, ['25_2']])
  })

  it('lưu quy chủ trên máy chủ: PUT kèm TDP đang chọn và Idempotency-Key', async () => {
    const goi: { duong: string; method: string; than: unknown; khoa: string }[] = []
    _datMoiTruong(async (url, init) => {
      const h = (init?.headers ?? {}) as Record<string, string>
      goi.push({ duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', than: JSON.parse(String(init?.body ?? 'null')),
        khoa: h['Idempotency-Key'] ?? '' })
      return json({ da_luu: ['Tên chủ'], cau: 'Đã lưu thửa 1_1', the: {}, thua: null, xung_dot: [] })
    }, async () => PHIEN)
    const n = taoNguonTrungTam(() => 3, () => 'Thôn A')
    await n.dichQuyChu.luu({ so_to: '1', ma: '1_1', gia_tri: { chu: 'X' }, goc: { chu: '' } })
    expect(goi[0]).toMatchObject({ duong: '/api/v1/dia-ban/3/ban-do/quy-chu', method: 'PUT',
      than: { so_to: '1', ma: '1_1', gia_tri: { chu: 'X' }, goc: { chu: '' }, tdp: 'Thôn A' } })
    expect(goi[0]!.khoa).toMatch(/^[0-9a-f-]{36}$/)
  })
})
