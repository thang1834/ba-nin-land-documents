// Việc đang chạy của bản web (api/viec-web.ts — 18/11/2026): thanh bên / trang Quản trị đọc hàng việc của máy chủ trung tâm cho địa bàn
// đang chọn; báo khi việc CHÍNH NGƯỜI NÀY xếp vừa kết thúc; Đọc bản đồ qua khối nhắc riêng; giao diện trên máy không hỏi gì.
import { effectScope } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cauViecXong, duongDanCuaViec, tieuDeKhiChay } from '../src/api/bao-viec'
import { datNguCanh, type Trang } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import type { TrangThaiViec } from '../src/api/viec'
import { _datLaiViecWeb, chonViec, hoiViecWeb, nhacBanDo, ttTuViec, useViecWeb, viecWeb, type ViecWeb } from '../src/api/viec-web'
import { datPhienWeb, nguCanhWeb, web } from '../src/api/web'

const DB = [{ id: 5, ma: 'bac_ninh/cam_ly', ten_tinh: 'Bắc Ninh', ten_xa: 'Cẩm Lý' }, { id: 7, ma: 'bac_ninh/viet_yen', ten_tinh: 'Bắc Ninh', ten_xa: 'Việt Yên' }]
const MINH = 3

function viec(id: number, them: Partial<ViecWeb> = {}): ViecWeb {
  return { id, loai: 'ocr', tham_so: { don_vi: 'Thôn A' }, trang_thai: 'dang_lam', tien_do: 0, thong_bao: null, ket_qua: null, loi: null,
    qua_han: false, tao_luc: null, xong_luc: null, bat_dau_luc: null, nguoi_tao_id: MINH, ...them }
}
function trang(ma: string, duong_dan: string): Trang {
  return { ma, tieu_de: ma, nhom: '', bieu_tuong: '', duong_dan, mac_dinh: duong_dan === '/', can_dia_ban: true, can_kho: true }
}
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

describe('việc của máy chủ trung tâm → khuôn trạng thái của thanh bên', () => {
  it('đang làm: vòng quay, % ở tiêu đề thẻ, dẫn về trang Chạy bước OCR', () => {
    const tt = ttTuViec(viec(9, { tien_do: 45.4, thong_bao: 'hồ sơ 3/7' }))
    expect(tt).toMatchObject({ dang_chay: true, ket_qua: null, nhan: 'OCR Bước 4 — Thôn A', trang: 'luong_ocr', ma_viec: 'tt:9' })
    expect(tt.da_chay).toBe('Đang làm 45% — hồ sơ 3/7')
    expect(tieuDeKhiChay('Bá Nin · Cẩm Lý', tt)).toBe('⏳ 45% · Bá Nin · Cẩm Lý')
    expect(duongDanCuaViec(tt, [trang('luong_ocr', '/luong_ocr')])).toBe('/luong_ocr')
  })

  it('đã đóng: xong / lỗi / hủy → xong / loi / dung; chờ máy thợ vẫn tính là đang chạy', () => {
    expect(ttTuViec(viec(1, { trang_thai: 'xong' })).ket_qua).toBe('xong')
    expect(ttTuViec(viec(1, { trang_thai: 'loi', loi: 'hỏng' })).ket_qua).toBe('loi')
    expect(ttTuViec(viec(1, { trang_thai: 'huy' })).ket_qua).toBe('dung')
    expect(ttTuViec(viec(1, { trang_thai: 'cho' }))).toMatchObject({ dang_chay: true, da_chay: 'Chờ máy thợ nhận' })
    expect(ttTuViec(viec(1, { loai: 'bao_cao', trang_thai: 'xong' }))).toMatchObject({ nhan: 'Bước 5 — Báo cáo Excel', trang: 'ra_soat_ocr' })
  })

  it('Đọc bản đồ: dẫn thẳng mục Bộ bản đồ của trang Quản trị (chỉ khi có trang Quản trị), không qua thông báo chung', () => {
    const tt = ttTuViec(viec(4, { loai: 'doc_ban_do', tham_so: { bo: 'cam_ly', dgn: [] }, trang_thai: 'xong' }))
    expect(duongDanCuaViec(tt, [trang('quan_tri', '/quan_tri')])).toBe('/quan_tri/bo_ban_do')
    expect(duongDanCuaViec(tt, [trang('ban_do', '/ban_do')])).toBe('')
    expect(cauViecXong(tt, '/tien_do', '/quan_tri/bo_ban_do', new Set())).toBe('')
    expect(nhacBanDo(viec(4, { loai: 'doc_ban_do', tham_so: { bo: 'cam_ly', dgn: ['a.dgn', 'b.dgn'] }, trang_thai: 'xong',
      ket_qua: { may: 'MAY-QT' } }))).toEqual({ id: 4, cau: 'bộ cam_ly · 2 file .dgn · máy MAY-QT', muc: 'success' })
    expect(nhacBanDo(viec(4, { loai: 'doc_ban_do', tham_so: { bo: 'cam_ly' }, trang_thai: 'loi', loi: 'MicroStation đang mở' })))
      .toEqual({ id: 4, cau: 'bộ cam_ly — lỗi: MicroStation đang mở', muc: 'warning' })
    expect(nhacBanDo(viec(4, { loai: 'doc_ban_do', trang_thai: 'huy' }))).toBeNull()
  })

  it('chọn việc hiện: đang làm trước việc chờ mới hơn; bỏ việc nền cap_nhat_so; không còn việc mở → việc gần nhất', () => {
    const ds = [viec(12, { loai: 'cap_nhat_so' }), viec(11, { trang_thai: 'cho' }), viec(10), viec(9, { trang_thai: 'xong' })]
    expect(chonViec(ds)?.id).toBe(10)
    expect(chonViec([viec(12, { loai: 'cap_nhat_so' }), viec(11, { trang_thai: 'cho' })])?.id).toBe(11)
    expect(chonViec([viec(12, { loai: 'cap_nhat_so' }), viec(9, { trang_thai: 'xong' })])?.id).toBe(9)
    expect(chonViec([viec(12, { loai: 'cap_nhat_so' })])).toBeNull()
  })
})

describe('hỏi hàng việc của địa bàn đang chọn', () => {
  let ds: Record<number, ViecWeb[]> = {}
  let goi: string[] = []
  beforeEach(async () => {
    sessionStorage.clear()
    _datLaiViecWeb()
    ds = { 5: [], 7: [] }
    goi = []
    datBase('/lam-viec/')
    datPhienWeb('p-viec', 'a@gmail.com')
    web.dsDiaBan = DB
    datNguCanh(nguCanhWeb(DB[0]!), false)
    _datMoiTruong(async url => {
      const u = String(url).replace(location.origin, '')
      goi.push(u)
      if (u.endsWith('/api/v1/toi')) return json({ nguoi: { id: MINH } })
      const m = /\/api\/v1\/dia-ban\/(\d+)\/viec/.exec(u)
      return json(m ? ds[Number(m[1])] : {})
    }, null)
    await layPhien(true)
  })
  afterEach(() => {
    datBase(null)
    web.dsDiaBan = []
  })

  it('báo khi việc của chính mình vừa kết thúc; việc người khác chỉ hiện, không báo', async () => {
    const bao: TrangThaiViec[] = []
    const scope = effectScope()
    scope.run(() => useViecWeb(tt => bao.push(tt)))
    ds[5] = [viec(9), viec(8, { loai: 'buoc_1', tham_so: { kieu: 'phan_loai', dot: 'p1' }, nguoi_tao_id: 4 })]
    await vi.waitFor(() => expect(goi.some(u => u.includes('/dia-ban/5/viec?gioi_han=30&gon=true'))).toBe(true))
    await vi.waitFor(() => expect(viecWeb.tt?.ma_viec).toBe('tt:9'))
    // lần hỏi đầu (mở trang) không báo gì dù có việc đã xong từ trước
    expect(bao).toEqual([])
    ds[5] = [viec(9, { trang_thai: 'xong', ket_qua: { giay: 70 } }), viec(8, { loai: 'buoc_1', trang_thai: 'xong', nguoi_tao_id: 4 })]
    await hoiViecWeb()
    expect(bao.map(t => [t.ma_viec, t.ket_qua])).toEqual([['tt:9', 'xong']])
    expect(viecWeb.tt).toMatchObject({ dang_chay: false, ket_qua: 'xong', da_chay: 'Xong trong 1 phút 10 giây' })
    // Đọc bản đồ của mình xong → khối nhắc
    ds[5] = [viec(10, { loai: 'doc_ban_do', tham_so: { bo: 'cam_ly', dgn: [] } }), ...ds[5]!]
    await hoiViecWeb()
    ds[5] = [viec(10, { loai: 'doc_ban_do', tham_so: { bo: 'cam_ly', dgn: [] }, trang_thai: 'xong' }), ...ds[5]!.slice(1)]
    await hoiViecWeb()
    expect(viecWeb.banDo).toEqual({ id: 10, cau: 'bộ cam_ly', muc: 'success' })
    scope.stop()
  })

  it('đổi địa bàn: hỏi địa bàn mới, không so với việc của địa bàn cũ', async () => {
    const bao: TrangThaiViec[] = []
    ds[5] = [viec(9)]
    ds[7] = [viec(9, { trang_thai: 'xong' })]                // trùng id giả để chắc không so chéo hai địa bàn
    const scope = effectScope()
    scope.run(() => useViecWeb(tt => bao.push(tt)))
    await vi.waitFor(() => expect(viecWeb.tt?.dang_chay).toBe(true))
    datNguCanh(nguCanhWeb(DB[1]!))
    await vi.waitFor(() => expect(viecWeb.tt?.dang_chay).toBe(false))
    expect(goi.some(u => u.includes('/dia-ban/7/viec'))).toBe(true)
    expect(bao).toEqual([])
    // địa bàn không còn trong danh sách được cấp → không có việc, không gọi đi
    web.dsDiaBan = [DB[0]!]
    const truoc = goi.length
    await hoiViecWeb()
    expect(viecWeb.tt).toBeNull()
    expect(goi).toHaveLength(truoc)
    scope.stop()
  })

  it('giao diện trên máy: không hỏi máy chủ trung tâm', async () => {
    datBase('/')
    const truoc = goi.length
    await hoiViecWeb()
    expect(goi).toHaveLength(truoc)
    expect(viecWeb.tt).toBeNull()
  })
})
