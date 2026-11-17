// Nguồn số liệu trang Tiến độ (components/tien_do/nguon.ts — 17/11/2026): bản web gọi máy chủ trung tâm theo id địa bàn đang chọn (kể cả
// tab Theo thời gian, lệnh chụp mốc và tab Báo cáo ngày); giao diện trên máy vẫn gọi máy chủ giao diện kèm lam_moi như cũ.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { _datFetch } from '../src/api/client'
import { datNguCanh } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import { datPhienWeb, nguCanhWeb, web } from '../src/api/web'
import { baoCaoNgay, tienDo } from '../src/components/tien_do/nguon'

const DB = [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }, { id: 7, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên' }]

function json(than: unknown) {
  return new Response(JSON.stringify(than), { status: 200, headers: { 'Content-Type': 'application/json' } })
}

function datBase(href: string | null) {
  document.head.querySelectorAll('base').forEach(b => b.remove())
  if (href) {
    const b = document.createElement('base')
    b.href = href
    document.head.prepend(b)
  }
}

beforeEach(() => {
  sessionStorage.clear()
  web.dsDiaBan = []
})
afterEach(() => datBase(null))

describe('nguồn số liệu trang Tiến độ', () => {
  it('bản web: máy chủ trung tâm theo địa bàn đang chọn, không gọi máy chủ giao diện trên máy', async () => {
    datBase('/lam-viec/')
    datPhienWeb('p-td', 'a@gmail.com')
    web.dsDiaBan = DB
    datNguCanh(nguCanhWeb(DB[1]!), false)
    const goi: string[] = []
    _datMoiTruong(async (url, tc) => {
      goi.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}`)
      return json({ dong: [], loi: [] })
    }, null)
    let goiMay = 0
    _datFetch(async () => { goiMay++; return json({}) })
    await layPhien(true)
    await tienDo.diaBan('123')                              // máy chủ trung tâm không nhớ đệm: không gửi lam_moi
    await tienDo.tongQuan('123')
    await tienDo.chupMoc()                                  // mốc chụp nằm trên máy chủ
    await tienDo.theoThoiGian('thang')
    expect(goi).toEqual(['GET /api/v1/dia-ban/7/tien-do', 'GET /api/v1/tien-do/tong-quan', 'POST /api/v1/tien-do/moc',
      'GET /api/v1/dia-ban/7/tien-do/theo-thoi-gian?ky=thang'])
    expect(goiMay).toBe(0)
    // địa bàn đang chọn không còn trong danh sách được cấp: câu báo, không gọi đi
    web.dsDiaBan = [DB[0]!]
    await expect(tienDo.diaBan()).rejects.toMatchObject({ status: 404, ma: 'khong_co' })
    await expect(tienDo.theoThoiGian('tuan')).rejects.toMatchObject({ status: 404, ma: 'khong_co' })
    expect(goi).toHaveLength(4)
  })

  it('giao diện trên máy: máy chủ giao diện, nút Đọc lại gửi lam_moi', async () => {
    datBase('/')
    const goi: string[] = []
    _datFetch(async (url, tc) => { goi.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}`); return json({}) })
    await tienDo.diaBan()
    await tienDo.diaBan('123')
    await tienDo.tongQuan('123')
    await tienDo.theoThoiGian('tuan')
    await tienDo.chupMoc()
    expect(goi).toEqual(['GET /api/tien-do/dia-ban', 'GET /api/tien-do/dia-ban?lam_moi=123', 'GET /api/tien-do/tong-quan?lam_moi=123',
      'GET /api/tien-do/theo-thoi-gian?ky=tuan', 'POST /api/tien-do/moc'])
  })

  it('tab Báo cáo ngày: bản web gọi máy chủ trung tâm theo id địa bàn, bản trên máy gọi máy chủ giao diện', async () => {
    datBase('/lam-viec/')
    datPhienWeb('p-bcn', 'a@gmail.com')
    web.dsDiaBan = DB
    datNguCanh(nguCanhWeb(DB[0]!), false)
    const goi: string[] = []
    _datMoiTruong(async (url, tc) => {
      goi.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}${tc?.body ? ` ${String(tc.body)}` : ''}`)
      return String(url).endsWith('tai-file') ? new Response('xlsx', { status: 200 }) : json({ cau: 'x' })
    }, null)
    let goiMay = 0
    _datFetch(async () => { goiMay++; return json({}) })
    const bam = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})   // không điều hướng trang thử
    await layPhien(true)
    await baoCaoNgay.get('trang-thai')
    await baoCaoNgay.post('tao-file')
    await baoCaoNgay.get('bao-cao')
    await baoCaoNgay.post('cap-nhat')
    await baoCaoNgay.put('nhap-tay', { thon: 'An Đức' })
    await baoCaoNgay.put('ky-theo-doi', { ky: '11/2026' })
    await baoCaoNgay.taiFile()
    expect(bam).toHaveBeenCalledOnce()
    bam.mockRestore()
    const u = '/api/v1/dia-ban/5/bao-cao-ngay'
    expect(goi).toEqual([`GET ${u}/trang-thai`, `POST ${u}/tao-file`, `GET ${u}/bao-cao`, `POST ${u}/cap-nhat`,
      `PUT ${u}/nhap-tay {"thon":"An Đức"}`, `PUT ${u}/ky-theo-doi {"ky":"11/2026"}`, `GET ${u}/tai-file`])
    expect(goiMay).toBe(0)
    web.dsDiaBan = [DB[1]!]                                 // địa bàn đang chọn không còn được cấp: câu báo, không gọi đi
    await expect(baoCaoNgay.get('trang-thai')).rejects.toMatchObject({ status: 404, ma: 'khong_co' })
    expect(goi).toHaveLength(7)

    datBase('/')
    const may: string[] = []
    _datFetch(async (url, tc) => { may.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}`); return json({}) })
    await baoCaoNgay.get('trang-thai')
    await baoCaoNgay.post('cap-nhat')
    await baoCaoNgay.put('nhap-tay', {})
    expect(may).toEqual(['GET /api/bao-cao-ngay/trang-thai', 'POST /api/bao-cao-ngay/cap-nhat', 'PUT /api/bao-cao-ngay/nhap-tay'])
  })
})
