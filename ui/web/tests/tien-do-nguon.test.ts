// Nguồn số liệu trang Tiến độ (components/tien_do/nguon.ts — 17/11/2026): bản web gọi máy chủ trung tâm theo id địa bàn đang chọn và ẩn
// hai tab chưa có; giao diện trên máy vẫn gọi máy chủ giao diện kèm lam_moi như cũ.
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { _datFetch } from '../src/api/client'
import { datNguCanh } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import { datPhienWeb, nguCanhWeb, web } from '../src/api/web'
import { tabCuaBan, tienDo } from '../src/components/tien_do/nguon'
import { tabTuUrl } from '../src/components/tien_do/tab'

const DB = [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }, { id: 7, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên' }]
const TABS = ['quy_chu', 'ocr', 'thoi_gian', 'bao_cao_ngay', 'moi_dia_ban'].map(value => ({ value }))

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
    _datMoiTruong(async (url) => { goi.push(String(url).replace(location.origin, '')); return json({ dong: [], loi: [] }) }, null)
    let goiMay = 0
    _datFetch(async () => { goiMay++; return json({}) })
    await layPhien(true)
    await tienDo.diaBan('123')                              // máy chủ trung tâm không nhớ đệm: không gửi lam_moi
    await tienDo.tongQuan('123')
    expect(goi).toEqual(['/api/v1/dia-ban/7/tien-do', '/api/v1/tien-do/tong-quan'])
    expect(goiMay).toBe(0)
    // địa bàn đang chọn không còn trong danh sách được cấp: câu báo, không gọi đi
    web.dsDiaBan = [DB[0]!]
    await expect(tienDo.diaBan()).rejects.toMatchObject({ status: 404, ma: 'khong_co' })
    expect(goi).toHaveLength(2)
  })

  it('giao diện trên máy: máy chủ giao diện, nút Đọc lại gửi lam_moi', async () => {
    datBase('/')
    const goi: string[] = []
    _datFetch(async (url) => { goi.push(String(url)); return json({}) })
    await tienDo.diaBan()
    await tienDo.diaBan('123')
    await tienDo.tongQuan('123')
    expect(goi.map(u => u.replace(location.origin, ''))).toEqual(['/api/tien-do/dia-ban', '/api/tien-do/dia-ban?lam_moi=123',
      '/api/tien-do/tong-quan?lam_moi=123'])
  })

  it('bản web ẩn tab Theo thời gian và Báo cáo ngày; địa chỉ ?tab= của tab đã ẩn về tab đầu', () => {
    datBase('/')
    expect(tabCuaBan(TABS)).toEqual(TABS)
    datBase('/lam-viec/')
    const ds = tabCuaBan(TABS).map(t => t.value)
    expect(ds).toEqual(['quy_chu', 'ocr', 'moi_dia_ban'])
    expect(tabTuUrl('bao_cao_ngay', ds)).toBe('quy_chu')
    expect(tabTuUrl('moi_dia_ban', ds)).toBe('moi_dia_ban')
  })
})
