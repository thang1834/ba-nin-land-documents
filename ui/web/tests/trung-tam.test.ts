import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong, layPhien, trungTam } from '../src/api/trung-tam'
import { chu } from '../src/ngon-ngu'
import { CAU_CHUA_CO_PHIEN, CHE_DO_TRUNG_TAM, SO_ANH_NHO, taoNguonTrungTam, type Bang } from '../src/components/ra_soat_ocr/nguon'
import type { DongRs } from '../src/components/ra_soat_ocr/ra-soat'

const PHIEN = { may_chu: 'https://may-chu.example/', phien: 'chuoi-phien', ban: '100' }

function json(than: unknown, status = 200) {
  return new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
}

interface Goi { url: string; method: string; h: Record<string, string>; than: unknown }

/** fetch giả: ghi lại lời gọi, trả theo `tra(đường kèm tham số, phương thức)`. */
function datFetch(tra: (duong: string, method: string) => Response | Promise<Response>, invoke: ((l: string) => Promise<unknown>) | null = async () => PHIEN) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { url: String(url), method: init?.method ?? 'GET', h: init!.headers as Record<string, string>, than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    return tra(g.url.replace('https://may-chu.example', ''), g.method)
  }, invoke)
  return goi
}

describe('lớp gọi máy chủ trung tâm', () => {
  it('lấy phiên từ lệnh phien_trung_tam của app, nhớ trong bộ nhớ; gắn Authorization, mã bản, khóa chống gửi trùng cho lệnh ghi', async () => {
    const lenh: string[] = []
    const goi = datFetch(() => json({ ok: 1 }), async l => { lenh.push(l); return PHIEN })
    await trungTam.get('/api/v1/dia-ban', { a: 1, b: undefined })
    await trungTam.patch('/api/v1/ra-soat-dong/7', { phien_ban: 2 })
    await trungTam.post('/api/v1/ra-soat-dong/7/chep', { phien_ban: 2 })
    expect(lenh).toEqual(['phien_trung_tam'])                                   // hỏi app một lần, các lần sau dùng bản đang nhớ
    expect(goi[0]!.url).toBe('https://may-chu.example/api/v1/dia-ban?a=1')    // dấu / cuối địa chỉ máy chủ bị bỏ
    expect(goi[0]!.h.Authorization).toBe('Bearer chuoi-phien')
    expect(goi[0]!.h['X-BaNin-Ban']).toBe('100')
    expect(goi[0]!.h['Idempotency-Key']).toBeUndefined()                      // lệnh đọc không cần
    expect(goi[1]!.method).toBe('PATCH')
    expect(goi[1]!.than).toEqual({ phien_ban: 2 })
    expect(goi[1]!.h['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/)
    expect(goi[2]!.h['Idempotency-Key']).not.toBe(goi[1]!.h['Idempotency-Key'])  // mỗi thao tác một khóa
    expect(localStorage.length).toBe(0)                                        // chuỗi phiên không ghi ra trình duyệt
  })

  it('không chạy trong app (hoặc app trả null / thứ lạ) → không có phiên, lời gọi báo chưa đăng nhập mà không gửi gì', async () => {
    for (const invoke of [null, async () => null, async () => ({ may_chu: 'javascript:alert(1)', phien: 'x' }), async () => { throw new Error('không được cấp lệnh') }]) {
      const goi = datFetch(() => json({}), invoke)
      expect(await layPhien()).toBeNull()
      const e = await trungTam.get('/api/v1/toi').catch(x => x) as LoiApi
      expect(e).toBeInstanceOf(LoiApi)
      expect([e.status, e.ma, e.loi]).toEqual([401, 'chua_dang_nhap', chu('loi.chua_dang_nhap_app')])
      expect(goi).toEqual([])
    }
  })

  it('lỗi của máy chủ thành LoiApi mang nguyên câu và thân; 401 bỏ phiên đang nhớ để lần sau hỏi lại app; mất mạng có câu riêng', async () => {
    let lan = 0
    const lenh: string[] = []
    datFetch(d => (d.includes('/toi') ? json({ loi: 'Chưa đăng nhập.', ma: 'chua_dang_nhap' }, 401)
      : json({ loi: 'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.', ma: 'du_lieu_doi', hien_tai: { id: 7, phien_ban: 3 } }, 409)),
    async l => { lenh.push(l); lan++; return PHIEN })
    const xd = await trungTam.patch('/api/v1/ra-soat-dong/7', {}).catch(x => x) as LoiApi
    expect([xd.status, xd.ma]).toEqual([409, 'du_lieu_doi'])
    expect(xd.loi).toContain('vừa được người khác sửa')
    expect(xd.than.hien_tai).toEqual({ id: 7, phien_ban: 3 })
    const het = await trungTam.get('/api/v1/toi').catch(x => x) as LoiApi
    expect([het.status, het.loi]).toEqual([401, chu('loi.chua_dang_nhap_app')])
    await trungTam.get('/api/v1/toi').catch(() => null)
    expect(lan).toBe(2)                                                         // sau 401 đã hỏi lại app
    _datMoiTruong(async () => { throw new TypeError('Failed to fetch') }, async () => PHIEN)
    const mat = await trungTam.get('/api/v1/dia-ban').catch(x => x) as LoiApi
    expect([mat.status, mat.ma, mat.loi]).toEqual([0, 'mat_ket_noi_trung_tam', chu('loi.mat_ket_noi')])
  })
})

describe('nguồn Rà soát trên máy chủ trung tâm', () => {
  const dong = (id: number, ma: string, pb = 1): DongRs => ({ _id: `${ma}#1`, _ma_ho_so: ma, _trang_thai: 'Chưa kiểm', _ghi_chu_kiem: '', _phan_loai: 'Đủ',
    _issues: [], _yellow: [], muc: '', la_dong_don: false, ly_do_khong_xoa: '', id, phien_ban: pb })
  const BANG = { phien: { id: 5, ma: 'ocr_a', dia_ban_id: 3 }, bang: 'ra_soat.xlsx', cac_bang: ['ra_soat.xlsx'], su_kien_id: 9,
    dong: [dong(11, 'AB 1'), dong(12, 'AB 2', 4)], thong_ke: { tong: 2, da: 0, loai: 0, chua: 2 }, goi_y: { loai_dat: [], dia_chi: [], co_dinh: {} },
    da_lam: null, ten_cot: { H: 'Họ tên' }, bo_cuc: { thuong: [], don: [] } }
  let taoUrl: ReturnType<typeof vi.fn>, boUrl: ReturnType<typeof vi.fn>

  beforeEach(() => {
    let n = 0
    taoUrl = vi.fn(() => `blob:anh-${++n}`)
    boUrl = vi.fn()
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: taoUrl, revokeObjectURL: boUrl }))
  })

  it('danh sách phiên và bảng về đúng dạng trang đang dùng; phiên tra theo id của máy chủ', async () => {
    const goi = datFetch(d => (d.includes('/phien-ocr/5/ra-soat') ? json(BANG)
      : json([{ id: 5, ma: 'ocr_a', bang: [{ ten: 'ra_soat.xlsx', tong: 2 }, { ten: 'ra_soat_2.xlsx', tong: 1 }] }, { id: 4, ma: 'ocr_cu', bang: [] }])))
    const nguon = taoNguonTrungTam(() => 3)
    const ds = await nguon.dsPhien()
    expect(goi[0]!.url).toBe('https://may-chu.example/api/v1/dia-ban/3/phien-ocr')
    expect(ds).toEqual({ che_do: CHE_DO_TRUNG_TAM, cau: chu(CAU_CHUA_CO_PHIEN), chi_ra_soat: false, huong_dan: '',
      phien: [{ ma: 'ocr_a', xong: true, bang: ['ra_soat.xlsx', 'ra_soat_2.xlsx'] }, { ma: 'ocr_cu', xong: true, bang: [] }] })
    const b = await nguon.bang('ocr_a', 'ra_soat.xlsx')
    expect(goi[1]!.url).toBe('https://may-chu.example/api/v1/phien-ocr/5/ra-soat?bang=ra_soat.xlsx')
    expect([b.phien, b.bang, b.che_do, b.cau_trong, b.so_nen]).toEqual(['ocr_a', 'ra_soat.xlsx', CHE_DO_TRUNG_TAM, '', null])
    expect(b.dong.map(d => [d._id, d.id, d.phien_ban])).toEqual([['AB 1#1', 11, 1], ['AB 2#1', 12, 4]])
    expect((await taoNguonTrungTam(() => null).dsPhien()).phien).toEqual([])    // chưa chọn được địa bàn: không gọi máy chủ
  })

  it('lưu / thêm dòng chép / xóa gửi theo id và phien_ban CỦA DÒNG; trả về dạng kết quả của trang', async () => {
    const goi = datFetch((d, m) => (m === 'POST' ? json({ thong_bao: 'Đã thêm dòng AB 2#tay1', dong: {}, dong_moi: { _id: 'AB 2#tay1' } }, 201)
      : m === 'DELETE' ? json({ ok: true, id: 12, thong_bao: 'Đã xóa dòng AB 2#1' })
        : json(d.endsWith('/11') ? { khong_doi: true, thong_bao: 'Không có gì thay đổi.', dong: {}, so_nen: 'Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối' }
          : { khong_doi: false, thong_bao: 'Đã lưu AB 2#1', dong: {} })))
    const nguon = taoNguonTrungTam(() => 3)
    const b = { phien: 'ocr_a', bang: 'ra_soat.xlsx' } as Bang
    const f = { o: { H: 'Nguyễn Văn A' }, tt: 'Đã kiểm', gc: 'ghi chú' }
    expect(await nguon.luu('luu', b, dong(12, 'AB 2', 4), f)).toEqual({ khong_doi: false, thong_bao: 'Đã lưu AB 2#1', xung_dot: [], canh_bao: [], id_moi: null, so_nen: null })
    expect([goi[0]!.method, goi[0]!.url]).toEqual(['PATCH', 'https://may-chu.example/api/v1/ra-soat-dong/12'])
    expect(goi[0]!.than).toEqual({ phien_ban: 4, form: { H: 'Nguyễn Văn A' }, trang_thai: 'Đã kiểm', ghi_chu: 'ghi chú' })
    const kd = await nguon.luu('luu', b, dong(11, 'AB 1'), f)
    expect([kd.khong_doi, kd.so_nen]).toEqual([true, 'Sổ theo dõi: ghi sau 60 giây kể từ lần lưu cuối'])      // câu ghi sổ nền máy chủ trả kèm
    expect((await nguon.luu('them', b, dong(12, 'AB 2', 4), f)).id_moi).toBe('AB 2#tay1')
    expect([goi[2]!.method, goi[2]!.url]).toEqual(['POST', 'https://may-chu.example/api/v1/ra-soat-dong/12/chep'])
    expect(await nguon.xoa(b, dong(12, 'AB 2', 4))).toEqual({ thong_bao: 'Đã xóa dòng AB 2#1', canh_bao: [] })
    expect([goi[3]!.method, goi[3]!.url]).toEqual(['DELETE', 'https://may-chu.example/api/v1/ra-soat-dong/12?phien_ban=4'])
  })

  it('ảnh trang: URL rỗng tới khi tải bằng fetch có đăng nhập; ảnh đã tải được nhớ, quá số nhớ thì bỏ ảnh cũ nhất, rời trang trả hết', async () => {
    const trang = (n: number) => Array.from({ length: n }, (_, i) => ({ k: `gcn${i}`, kind: 'gcn', label: `GCN ${i + 1}`, w: 10, h: 10, text: '', text_focus: '',
      url: `/api/v1/ra-soat-dong/11/anh?trang=${i}&v=abc-0`, loi: '' }))
    let soTrang = 2
    const goi = datFetch(d => (d.endsWith('/trang-anh') ? json({ trang: trang(soTrang), vi_tri: { H: { k: 'gcn0' } } }) : new Response(new Blob(['x']))))
    const nguon = taoNguonTrungTam(() => 3)
    const r = await nguon.trangAnh({} as Bang, dong(11, 'AB 1'))
    expect(r.trang.map(t => t.url)).toEqual(['', ''])
    expect(r.vi_tri).toEqual({ H: { k: 'gcn0' } })
    expect(await r.taiAnh!(1)).toBe('blob:anh-1')
    expect(goi[1]!.url).toBe('https://may-chu.example/api/v1/ra-soat-dong/11/anh?trang=1&v=abc-0')
    expect(goi[1]!.h.Authorization).toBe('Bearer chuoi-phien')
    expect(await r.taiAnh!(1)).toBe('blob:anh-1')                               // đã có: không tải lại
    expect(goi.length).toBe(2)
    expect((await nguon.trangAnh({} as Bang, dong(11, 'AB 1'))).trang.map(t => t.url)).toEqual(['', 'blob:anh-1'])   // lần xem sau có ngay
    soTrang = SO_ANH_NHO + 1
    const nhieu = await nguon.trangAnh({} as Bang, dong(11, 'AB 1'))
    for (let i = 2; i < soTrang; i++) await nhieu.taiAnh!(i)
    expect(boUrl).not.toHaveBeenCalled()                                        // vừa đủ số nhớ
    await nhieu.taiAnh!(0)
    expect(boUrl).toHaveBeenCalledTimes(1)
    expect(boUrl).toHaveBeenCalledWith('blob:anh-1')                            // ảnh cũ nhất bị bỏ
    nguon.dong()
    expect(boUrl).toHaveBeenCalledTimes(1 + SO_ANH_NHO)
  })

  it('ảnh trang: dòng khác của cùng hồ sơ dùng lại ảnh đã tải; nội dung trang đổi (v=) thì tải lại', async () => {
    let dau = 'abc-0'
    const goi = datFetch(d => (d.endsWith('/trang-anh')
      ? json({ trang: [{ k: 'a.pdf#1', kind: 'gcn', label: 'GCN 1/1', w: 10, h: 10, text: '', text_focus: '', loi: '',
        url: `${new URL(d, 'https://may-chu.example').pathname.replace('/trang-anh', '/anh')}?trang=0&v=${dau}` }], vi_tri: {} })
      : new Response(new Blob(['x']))))
    const nguon = taoNguonTrungTam(() => 3)
    await (await nguon.trangAnh({} as Bang, dong(11, 'AB 1'))).taiAnh!(0)
    const n = goi.length
    expect((await nguon.trangAnh({} as Bang, dong(12, 'AB 1'))).trang[0]!.url).toBe('blob:anh-1')
    expect(goi.length).toBe(n + 1)                                              // chỉ hỏi danh sách trang, không tải lại ảnh
    dau = 'abc-90'
    const r = await nguon.trangAnh({} as Bang, dong(12, 'AB 1'))
    expect(r.trang[0]!.url).toBe('')
    expect(await r.taiAnh!(0)).toBe('blob:anh-2')
    expect(goi.at(-1)!.url).toBe('https://may-chu.example/api/v1/ra-soat-dong/12/anh?trang=0&v=abc-90')
  })
})
