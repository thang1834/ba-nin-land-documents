// Trang Nhập đơn trên bản web (GĐ9-3 — components/nhap_don/don-tt.ts: goiWeb, dungDon, taiGiay, napAnhDon): giấy, tra thửa Bước 1,
// phiên đơn và ảnh đi máy chủ trung tâm (/api/v1/dia-ban/{id}/nhap-don/*) thay máy chủ giao diện trên máy; tuyến chỉ có trong app →
// CHI_TRONG_APP. Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { CHI_TRONG_APP } from '../src/api/la-web'
import { _datMoiTruong } from '../src/api/trung-tam'
import { datPhienWeb } from '../src/api/web'
import { dungDon, goiWeb, napAnhDon, taiGiay } from '../src/components/nhap_don/don-tt'

interface Goi { duong: string; method: string; than: unknown; auth: string }

function datBase(href: string | null) {
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}
function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}
function datFetch(tra: (duong: string) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const u = new URL(String(url))
    const b = init?.body
    const g: Goi = { duong: u.pathname + u.search, method: init?.method ?? 'GET', than: typeof b === 'string' ? JSON.parse(b) : undefined,
      auth: String((init?.headers as Record<string, string>)?.Authorization ?? '') }
    goi.push(g)
    return tra(g.duong)
  }, null)
  return goi
}

describe('Nhập đơn trên bản web', () => {
  beforeEach(() => {
    datBase('/lam-viec/')
    datPhienWeb('phien-web', 'a@gmail.com')
  })
  afterEach(() => {
    datPhienWeb(null)
    datBase(null)
    vi.restoreAllMocks()
  })

  it('mặc định kèm thôn đang chọn và xem trước gọi máy chủ trung tâm, kèm chuỗi phiên của thẻ', async () => {
    const goi = datFetch(d => (d.includes('mac-dinh') ? json({ dia_ban: 'tinh/xa' }) : json({ html: '<p>đơn</p>', ten_file: 'Don.docx' })))
    const g = goiWeb(() => 7, () => 'Thôn Một')
    expect(await g.get('/api/nhap-don/mac-dinh')).toEqual({ dia_ban: 'tinh/xa' })
    expect(await g.post('/api/nhap-don/xem-truoc', { mau: 'dat_o' })).toEqual({ html: '<p>đơn</p>', ten_file: 'Don.docx' })
    expect(goi.map(x => `${x.method} ${x.duong.split('?')[0]}`)).toEqual([
      'GET /api/v1/dia-ban/7/nhap-don/mac-dinh', 'POST /api/v1/dia-ban/7/nhap-don/xem-truoc',
    ])
    expect(new URLSearchParams(goi[0]!.duong.split('?')[1]).get('thon')).toBe('Thôn Một')
    expect(goi[1]!.than).toEqual({ mau: 'dat_o' })
    expect(goi.every(x => x.auth === 'Bearer phien-web')).toBe(true)
  })

  it('tra thửa Bước 1, phiên đơn (mở / hỏi) đi máy chủ trung tâm; tuyến chỉ có trong app → CHI_TRONG_APP; chưa có địa bàn → lỗi', async () => {
    const goi = datFetch(d => (d.includes('/thua') ? json({ co_buoc1: true, loi: '', thua: [] }) : json({ id: '12', rev: 1 })))
    const g = goiWeb(() => 7, () => 'Một')
    expect(await g.post('/api/nhap-don/thua', { thua: [{ to: '1', thua: '2' }] })).toEqual({ co_buoc1: true, loi: '', thua: [] })
    expect(await g.post('/api/nhap-don/dien-thoai/phien', { id: '' })).toEqual({ id: '12', rev: 1 })
    expect(await g.get('/api/nhap-don/dien-thoai/phien', { id: '12' })).toEqual({ id: '12', rev: 1 })
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/thua', 'POST /api/v1/dia-ban/7/nhap-don/phien',
      'GET /api/v1/dia-ban/7/nhap-don/phien?id=12'])
    await expect(g.post('/api/nhap-don/da-luu/mo', { id: 'x' })).rejects.toMatchObject({ ma: 'chi_trong_app', loi: CHI_TRONG_APP })
    await expect(g.get('/api/nhap-don/da-luu')).rejects.toBeInstanceOf(LoiApi)
    await expect(goiWeb(() => null, () => '').get('/api/nhap-don/mac-dinh')).rejects.toMatchObject({ ma: 'chua_dia_ban' })
    expect(goi).toHaveLength(3)
  })

  it('nạp ảnh (chọn file / Ký trên màn hình) → đơn đang mở trên máy chủ trung tâm, multipart giữ nguyên', async () => {
    const goi = datFetch(() => json({ id: '12', rev: 2, anh: { chu_ky: { cat: false } } }))
    const form = new FormData()
    form.append('don_id', '12')
    form.append('loai', 'chu_ky')
    form.append('tep', new Blob(['png']), 'chu_ky.png')
    expect((await napAnhDon(7, form)).rev).toBe(2)
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/anh'])
    await expect(napAnhDon(null, form)).rejects.toMatchObject({ ma: 'chua_dia_ban' })
  })

  it('dựng đơn để lưu và xuất file đi máy chủ trung tâm', async () => {
    const goi = datFetch(d => (d.endsWith('dung-don')
      ? json({ ma: 'CHUACOGIAY_1_2_3', thon: 'Một', thon_ds: ['Một'], mau: 'dat_o', ho_ten: 'A', so_thua: 1, canh_bao: [], tep: {} })
      : new Response(new Blob(['%PDF']), { headers: { 'Content-Disposition': "attachment; filename*=utf-8''Don%20th%E1%BB%AD.pdf" } })))
    expect((await dungDon(7, { mau: 'dat_o', chi_kiem: true })).ma).toBe('CHUACOGIAY_1_2_3')
    const tao = vi.fn(() => 'blob:gia')
    Object.assign(URL, { createObjectURL: tao, revokeObjectURL: vi.fn() })
    const bam = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    await taiGiay('pdf', 7, { mau: 'dat_o' }, 'Don.pdf')
    expect(goi.map(x => `${x.method} ${x.duong}`)).toEqual(['POST /api/v1/dia-ban/7/nhap-don/dung-don', 'POST /api/v1/dia-ban/7/nhap-don/pdf'])
    expect(goi[0]!.than).toEqual({ mau: 'dat_o', chi_kiem: true })
    expect(tao).toHaveBeenCalledOnce()
    expect(bam).toHaveBeenCalledOnce()
    await expect(taiGiay('word', null, {}, 'Don.docx')).rejects.toMatchObject({ ma: 'chua_dia_ban' })
  })
})
