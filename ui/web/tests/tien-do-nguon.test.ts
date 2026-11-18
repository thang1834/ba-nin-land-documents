// Nguồn số liệu trang Tiến độ (components/tien_do/nguon.ts — 17/11/2026): bản web gọi máy chủ trung tâm theo id địa bàn đang chọn (kể cả
// tab Theo thời gian, lệnh chụp mốc và tab Báo cáo ngày); giao diện trên máy vẫn gọi máy chủ giao diện kèm lam_moi như cũ.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { _datFetch } from '../src/api/client'
import { datNguCanh } from '../src/api/trang-thai'
import { _datMoiTruong, layPhien, type SuKien } from '../src/api/trung-tam'
import { datPhienWeb, nguCanhWeb, web } from '../src/api/web'
import { baoCaoNgay, doiTienDo, GOM_MS, tienDo, tuNapLai } from '../src/components/tien_do/nguon'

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
    // bản Google Sheet cố định (18/11/2026): mở, danh sách / thêm / bỏ chia sẻ
    await baoCaoNgay.post('google-sheet')
    await baoCaoNgay.get('chia-se')
    await baoCaoNgay.post('chia-se', { email: 'sep@gmail.com' })
    await baoCaoNgay.boChiaSe('sep@gmail.com')
    expect(bam).toHaveBeenCalledOnce()
    bam.mockRestore()
    const u = '/api/v1/dia-ban/5/bao-cao-ngay'
    expect(goi).toEqual([`GET ${u}/trang-thai`, `POST ${u}/tao-file`, `GET ${u}/bao-cao`, `POST ${u}/cap-nhat`,
      `PUT ${u}/nhap-tay {"thon":"An Đức"}`, `PUT ${u}/ky-theo-doi {"ky":"11/2026"}`, `GET ${u}/tai-file`,
      `POST ${u}/google-sheet`, `GET ${u}/chia-se`, `POST ${u}/chia-se {"email":"sep@gmail.com"}`,
      `DELETE ${u}/chia-se?email=sep%40gmail.com`])
    expect(goiMay).toBe(0)
    web.dsDiaBan = [DB[1]!]                                 // địa bàn đang chọn không còn được cấp: câu báo, không gọi đi
    await expect(baoCaoNgay.get('trang-thai')).rejects.toMatchObject({ status: 404, ma: 'khong_co' })
    expect(goi).toHaveLength(11)

    datBase('/')
    const may: string[] = []
    _datFetch(async (url, tc) => { may.push(`${tc?.method ?? 'GET'} ${String(url).replace(location.origin, '')}`); return json({}) })
    await baoCaoNgay.get('trang-thai')
    await baoCaoNgay.post('cap-nhat')
    await baoCaoNgay.put('nhap-tay', {})
    expect(may).toEqual(['GET /api/bao-cao-ngay/trang-thai', 'POST /api/bao-cao-ngay/cap-nhat', 'PUT /api/bao-cao-ngay/nhap-tay'])
  })
})

// Lượt ba (17/11/2026): bản web tự nạp lại khi việc máy thợ xong / báo cáo / bàn giao / Bước 1 / quy chủ… của địa bàn đang xem
describe('trang Tiến độ trên web tự nạp lại theo sự kiện', () => {
  const sk = (doi_tuong: string, dia_ban_id: number | null = 7, du_lieu: Record<string, unknown> = {}): SuKien =>
    ({ id: 1, loai: 'sua', doi_tuong, doi_tuong_id: '1', dia_ban_id, du_lieu })
  afterEach(() => { vi.useRealTimers() })

  it('sự kiện nào làm đổi số: đúng địa bàn; việc chỉ khi kết thúc', () => {
    for (const d of ['ban_do', 'quy_chu', 'bao_cao', 'ban_giao', 'theo_doi', 'theo_doi_thua', 'ho_so_quet', 'ho_so_phien', 'ra_soat_bang',
      'ra_soat_dong', 'thon', 'dia_ban']) expect(doiTienDo(sk(d), 7)).toBe(true)
    expect([doiTienDo(sk('bao_cao', 5), 7), doiTienDo(sk('bao_cao', null), 7), doiTienDo(sk('don_mo'), 7), doiTienDo(sk('tn_ho_so'), 7)])
      .toEqual([false, false, false, false])
    expect(['xong', 'loi', 'huy', 'dang_lam', 'cho', ''].map(t => doiTienDo(sk('viec', 7, { trang_thai: t }), 7)))
      .toEqual([true, true, true, false, false, false])
  })

  it('gom sự kiện dồn dập thành một lần nạp, không nạp chồng, thẻ ẩn thì nạp khi hiện lại, dừng thì thôi nghe', async () => {
    vi.useFakeTimers()
    let nhan: (s: SuKien) => void = () => {}
    let tuDaNghe = -1, daDungNghe = false
    const nghe = (tu: number, f: (s: SuKien) => void) => { tuDaNghe = tu; nhan = f; return () => { daDungNghe = true } }
    let xongNap: () => void = () => {}
    let soNap = 0
    const nap = () => { soNap++; return new Promise<void>(r => { xongNap = r }) }
    let hien = true
    const dung = tuNapLai(42, 7, nap, { nghe, hien: () => hien })
    expect(tuDaNghe).toBe(42)
    // ba sự kiện dồn (cùng địa bàn) + sự kiện địa bàn khác + việc đang chạy → một lần nạp sau GOM_MS
    nhan(sk('viec', 7, { trang_thai: 'xong' })); nhan(sk('bao_cao')); nhan(sk('quy_chu')); nhan(sk('quy_chu', 5)); nhan(sk('viec', 7, { trang_thai: 'dang_lam' }))
    await vi.advanceTimersByTimeAsync(GOM_MS - 1)
    expect(soNap).toBe(0)
    await vi.advanceTimersByTimeAsync(1)
    expect(soNap).toBe(1)
    // đang nạp mà có thêm sự kiện: không nạp chồng, nạp thêm đúng một lần sau khi xong
    nhan(sk('ban_giao')); nhan(sk('ra_soat_dong'))
    await vi.advanceTimersByTimeAsync(GOM_MS * 3)
    expect(soNap).toBe(1)
    xongNap()
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(soNap).toBe(2)
    xongNap()
    await vi.advanceTimersByTimeAsync(GOM_MS * 3)
    expect(soNap).toBe(2)                                   // không có sự kiện mới: không nạp
    // thẻ trình duyệt ẩn: hoãn; hiện lại thì nạp
    hien = false
    nhan(sk('ho_so_phien'))
    await vi.advanceTimersByTimeAsync(GOM_MS * 2)
    expect(soNap).toBe(2)
    hien = true
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(soNap).toBe(3)
    xongNap()
    // dừng (rời trang / đổi địa bàn): thôi nghe, lần hẹn đang chờ bỏ
    nhan(sk('ban_do'))
    dung()
    await vi.advanceTimersByTimeAsync(GOM_MS * 2)
    expect([soNap, daDungNghe]).toEqual([3, true])
  })
})
