// Các phần tách khỏi pages/ra_soat_ocr.vue 01/12/2026 (UX-5): phần thuần chế độ Bảng (components/ra_soat_ocr/luoi-ra-soat.ts), phím của
// trang (phim-ra-soat.ts), ảnh trang (anh-ra-soat.ts), lịch sử từng ô (lich-su-ra-soat.ts), ai đang làm (dang-lam.ts useDangLamRaSoat),
// hàng nút chế độ Bảng (HangNutBang.vue), hộp xóa dòng lưới (HopXoaDongLuoi.vue). Máy chủ / nguồn giả, dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, h, ref, type Ref } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import { TooltipProvider } from 'reka-ui'
import { LoiApi } from '../src/api/client'
import type { TrangAnh } from '../src/components/chung/ImageViewer.vue'
import { useAnhRaSoat } from '../src/components/ra_soat_ocr/anh-ra-soat'
import { GOM_MS, useDangLamRaSoat } from '../src/components/ra_soat_ocr/dang-lam'
import HangNutBang from '../src/components/ra_soat_ocr/HangNutBang.vue'
import HopXoaDongLuoi from '../src/components/ra_soat_ocr/HopXoaDongLuoi.vue'
import { GOM_DAU_MS, useLichSuRaSoat } from '../src/components/ra_soat_ocr/lich-su-ra-soat'
import {
  chonDongXoa, COT_GC, COT_TT, cotLuoiRs, loiGiuaLo, oDaSuaLuoi, oKhoaLuoi, RONG, useHaiNac,
} from '../src/components/ra_soat_ocr/luoi-ra-soat'
import type { AnhDong, Bang } from '../src/components/ra_soat_ocr/nguon'
import { dsPhimRaSoat } from '../src/components/ra_soat_ocr/phim-ra-soat'
import { CHUA, TRANG_THAI, type DongRs, type NhapForm } from '../src/components/ra_soat_ocr/ra-soat'

const may = vi.hoisted(() => ({ put: vi.fn(), del: vi.fn() }))
vi.mock('../src/api/trung-tam', async goc => ({
  ...(await goc<object>()), trungTam: { ...may, get: vi.fn(), post: vi.fn() }, layPhien: vi.fn(async () => null),
}))
const ls = vi.hoisted(() => ({
  oDaSua: vi.fn(), lichSuPhien: vi.fn(), dongDaXoa: vi.fn(), khoiPhucO: vi.fn(), khoiPhucLuot: vi.fn(), khoiPhucDong: vi.fn(),
}))
vi.mock('../src/components/lich_su/lich-su', async goc => ({ ...(await goc<object>()), ...ls }))

let soId = 0
const dongRs = (ma: string, them: Partial<DongRs> = {}): DongRs => ({
  _id: ma, _ma_ho_so: ma.split('#')[0]!, _trang_thai: CHUA, _ghi_chu_kiem: '', _phan_loai: '', _issues: [], _yellow: [], muc: '',
  la_dong_don: false, ly_do_khong_xoa: '', id: ++soId, phien_ban: '1', ...them,
})
const bangGia = (dong: DongRs[], them: Partial<Bang> = {}): Bang => ({
  phien: 'p1', bang: 'ra_soat.xlsx', phien_ban: '1', che_do: 'trung_tam', dong, cau_trong: '', thong_ke: { tong: 0, da: 0, loai: 0, chua: 0 },
  goi_y: { loai_dat: ['ONT', 'ONT', '', 'CLN'], dia_chi: ['Thôn A'], co_dinh: { E: ['Ông', 'Bà', 'Ông'] } }, so_nen: null, da_lam: null,
  ten_cot: { H: 'Họ và tên', K: 'Giới tính', Z: 'Loại đất', V: 'Tờ', C: 'Mã' },
  bo_cuc: { thuong: [[['H', 'K'], [1, 1]], [['Z', 'V', 'C'], [1, 1, 1]]], don: [[['H', 'V', 'C'], [1, 1, 1]]] }, phien_id: 7, ...them,
})
const form = (o: Record<string, string>, tt = CHUA, gc = ''): NhapForm => ({ o, tt, gc })

let w: VueWrapper | null = null
function dung<T>(fn: () => T): T {
  let kq: T
  w = mount(defineComponent({ setup() { kq = fn(); return () => h('div') } }))
  return kq!
}
afterEach(() => { w?.unmount(); w = null; vi.useRealTimers(); vi.clearAllMocks(); document.body.innerHTML = '' })

describe('luoi-ra-soat — phần thuần chế độ Bảng', () => {
  it('cột lưới: cột form của dòng thường rồi Trạng thái + Ghi chú; ô chọn bỏ trùng / rỗng; cột thửa có câu gợi ý', () => {
    const c = cotLuoiRs(bangGia([]), true)
    expect(c.map(x => x.khoa)).toEqual(['H', 'K', 'Z', 'V', 'C', COT_TT, COT_GC])
    const theo = (k: string) => c.find(x => x.khoa === k)!
    expect(theo('H')).toMatchObject({ nhan: 'H · Họ và tên', rong: RONG.H, ghim: true, luaChon: null })
    expect(theo('K').luaChon).toEqual([{ value: 'Nam', label: 'Nam' }, { value: 'Nữ', label: 'Nữ' }])
    expect(theo('Z').luaChon).toEqual([{ value: 'ONT', label: 'ONT' }, { value: 'CLN', label: 'CLN' }])
    expect(theo('V').goiY).toContain('cột thửa')
    expect(theo('H').goiY).toBeUndefined()
    expect(theo(COT_TT)).toMatchObject({ nhan: 'Trạng thái', luaChon: TRANG_THAI.map(v => ({ value: v, label: v })) })
    expect(cotLuoiRs(bangGia([]), false).map(x => x.khoa)).toEqual(['H', 'V', 'C', COT_TT, COT_GC])        // hồ sơ chỉ có dòng đơn
  })
  it('ô khóa: cột ngoài form của dòng đơn và C của dòng đơn; dòng thường không khóa ô nào', () => {
    const b = bangGia([dongRs('HS1#1'), dongRs('HS1#2', { la_dong_don: true })])
    const cot = cotLuoiRs(b, true)
    const cotForm = (d: DongRs) => (d.la_dong_don ? b.bo_cuc.don : b.bo_cuc.thuong).flatMap(([x]) => x)
    expect([...oKhoaLuoi(b.dong, cot, cotForm)].sort()).toEqual(['HS1#2|C', 'HS1#2|K', 'HS1#2|Z'])
  })
  it('ô khác bảng: ô, trạng thái, ghi chú; ô bảng chưa có coi là rỗng', () => {
    const ds = [{ id: 'a', f: form({ H: 'An', V: '3' }, 'Đã kiểm', 'xem') }, { id: 'b', f: form({ H: 'Bình', V: '' }) }]
    const goc = [form({ H: 'An' }), form({ H: 'Bình', V: '' })]
    expect([...oDaSuaLuoi(ds, goc)].sort()).toEqual(['a|V', `a|${COT_GC}`, `a|${COT_TT}`])
  })
  it('dòng được xóa: dòng có lý do bị bỏ; chọn hết dòng máy đọc thì giữ dòng máy đọc cuối', () => {
    const ho = [dongRs('HS1#1'), dongRs('HS1#2'), dongRs('HS1#c1'), dongRs('HS1#c2', { ly_do_khong_xoa: 'Dòng đang có việc.' })]
    expect(chonDongXoa(ho, ['HS1#1', 'HS1#c1'])).toEqual({ duoc: [ho[0], ho[2]], khong: [] })              // còn HS1#2 máy đọc
    const kq = chonDongXoa(ho, ['HS1#1', 'HS1#2', 'HS1#c1', 'HS1#c2'])
    expect(kq.duoc.map(r => r._id)).toEqual(['HS1#1', 'HS1#c1'])
    expect(kq.khong).toEqual(['Dòng đang có việc.', 'HS1#2 là dòng máy đọc cuối của hồ sơ HS1: xóa thì OCR lại sẽ thêm cả hồ sơ — đặt Loại bỏ.'])
  })
  it('lỗi giữa lô: giữ mã / trạng thái / thân của máy chủ; lỗi trình duyệt thành câu chung', () => {
    const l = loiGiuaLo(new LoiApi(409, 'du_lieu_doi', 'Dòng vừa đổi.', { x: 1 }), 'Đã lưu 1/3 dòng; dòng HS1#2 chưa lưu')
    expect([l.status, l.ma, l.loi, l.than]).toEqual([409, 'du_lieu_doi', 'Đã lưu 1/3 dòng; dòng HS1#2 chưa lưu: Dòng vừa đổi.', { x: 1 }])
    const t = loiGiuaLo(new TypeError('x'), 'Đã xóa 0/2 dòng')
    expect([t.status, t.ma, t.loi]).toEqual([0, 'loi_trinh_duyet', 'Đã xóa 0/2 dòng: Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.'])
  })
  it('hai nấc nhớ: đọc / đổi / ghi localStorage; giá trị lạ về mặc định; trình duyệt chặn thì vẫn đổi được', () => {
    localStorage.setItem('k_thu', 'bang')
    const a = useHaiNac<'form' | 'bang'>('k_thu', 'form', 'bang')
    expect(a.nac.value).toBe('bang')
    a.doi()
    expect([a.nac.value, localStorage.getItem('k_thu')]).toEqual(['form', 'form'])
    localStorage.setItem('k_thu', 'la')
    expect(useHaiNac('k_thu', 'doc', 'ngang').nac.value).toBe('doc')
    const doc = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new DOMException('chặn') })
    const ghi = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('chặn') })
    const b = useHaiNac('k_thu', 'doc', 'ngang')
    b.doi()
    expect(b.nac.value).toBe('ngang')
    doc.mockRestore()
    ghi.mockRestore()
  })
})

describe('phim-ra-soat — phím của trang khai với sổ', () => {
  const viec = () => ({ luu: vi.fn(), luuKe: vi.fn(), sangHoSo: vi.fn(), doiCheDo: vi.fn(), themDong: vi.fn(), dongBo: vi.fn(), anh: vi.fn() })
  const nhan = (ds: { nhan: string }[]) => ds.map(p => p.nhan)
  it('Form: Lưu dòng + Lưu và sang dòng kế + Sang ô kế, không có phím lưới; mọi mục có chữ phím', () => {
    const ds = dsPhimRaSoat(false, true, viec())
    expect(nhan(ds)).toEqual(expect.arrayContaining(['Lưu dòng', 'Lưu và sang dòng kế', 'Sang ô kế', 'Chuyển sang Bảng', ...TRANG_THAI]))
    expect(ds.some(p => p.nhom === 'Lưới (chế độ Bảng)'  /* rsph.nhom_luoi, vi mặc định (#1046 đợt 11) */)).toBe(false)
    expect(ds.every(p => (p.kbds?.length ?? 0) > 0)).toBe(true)
  })
  it('Bảng: Lưu cả hồ sơ, Thêm dòng, Đồng bộ thửa, phím lưới theo kiểu Dọc / Ngang', () => {
    const doc = dsPhimRaSoat(true, true, viec()), ngang = dsPhimRaSoat(true, false, viec())
    expect(nhan(doc)).toEqual(expect.arrayContaining(['Lưu, Đã kiểm cả hồ sơ', '＋ Thêm dòng (dòng đang mở)', 'Đồng bộ thửa', 'Chuyển sang Form',
      'Đã kiểm (dòng đang gõ)', 'Sang cột kế (hàng dưới)', 'Chép ô bên trái']))
    expect(nhan(doc)).not.toContain('Lưu và sang dòng kế')
    expect(nhan(ngang)).toEqual(expect.arrayContaining(['Xuống dòng', 'Chép ô phía trên']))
    expect(doc.filter(p => p.nhom === 'Lưới (chế độ Bảng)'  /* rsph.nhom_luoi, vi mặc định (#1046 đợt 11) */)).toHaveLength(13)
  })
  it('lệnh gọi đúng việc của trang', () => {
    const v = viec()
    const ds = dsPhimRaSoat(true, true, v)
    const chay = (n: string) => ds.find(p => p.nhan === n)!.chay!()
    for (const n of ['Lưu, Đã kiểm cả hồ sơ', 'Hồ sơ kế', 'Hồ sơ trước', 'Chuyển sang Form', '＋ Thêm dòng (dòng đang mở)', 'Đồng bộ thửa',
      'Trang ảnh kế', 'Xoay ảnh']) chay(n)
    expect(v.luu).toHaveBeenCalledOnce()
    expect(v.sangHoSo.mock.calls).toEqual([[1], [-1]])
    expect([v.doiCheDo, v.themDong, v.dongBo].every(f => f.mock.calls.length === 1)).toBe(true)
    expect(v.anh.mock.calls).toEqual([['next'], ['rot']])
    expect(ds.find(p => p.nhan === 'Lưu, Đã kiểm cả hồ sơ')!.luu).toBe(true)
  })
})

describe('anh-ra-soat — ảnh trang của dòng đang xem', () => {
  const trang = (label: string, them: Partial<TrangAnh> = {}): TrangAnh =>
    ({ k: label, kind: 'gcn', label, w: 10, h: 10, text: '', text_focus: '', url: '', ...them })
  function dungAnh(nguon: { trangAnh: (b: Bang, d: DongRs) => Promise<AnhDong> }) {
    const ds = [dongRs('HS1#1'), dongRs('HS1#2'), dongRs('HS2#1')]
    const bang: Ref<Bang | null> = ref(bangGia(ds))
    const view = ref([ds[0]!, ds[2]!])                                           // HS1#2 nằm ngoài bộ lọc
    const dong = ref<DongRs | null>(null)
    const hoSo = ref(new Map([['HS1', [0]], ['HS2', [1]]]))
    const a = dung(() => useAnhRaSoat({ nguon, bang: () => bang.value, dong: () => dong.value, hoSo: () => hoSo.value, view: () => view.value }))
    dong.value = ds[0]!                                                           // như trang: ảnh nạp khi dòng đang mở đổi
    return { ds, bang, dong, a }
  }
  it('tải lần lượt từng trang; trang lỗi có câu; tải trước ảnh hồ sơ kế một lần', async () => {
    const goi: string[] = []
    const taiAnh = vi.fn(async (i: number) => { if (i === 1) throw new Error('mạng'); return `blob:${i}` })
    const { a } = dungAnh({ trangAnh: async (_b, d) => { goi.push(d._id); return { trang: [trang('1'), trang('2')], vi_tri: { H: { k: '1' } }, taiAnh } } })
    await flushPromises()
    expect(a.anh.value.trang.map(t => [t.url, t.loi])).toEqual([['blob:0', undefined], ['', 'Không tải được ảnh trang 2 — bấm ↻ Đọc lại.']])
    expect(a.anh.value.vi_tri).toEqual({ H: { k: '1' } })
    expect(goi).toEqual(['HS1#1', 'HS2#1'])                                       // dòng đang mở rồi dòng đầu hồ sơ kế
  })
  it('đọc ảnh lỗi: câu của máy chủ, form vẫn dùng; không có dòng thì khung trống', async () => {
    const { a, dong } = dungAnh({ trangAnh: async () => { throw new LoiApi(404, 'khong_co', 'Không có ảnh của hồ sơ HS1.') } })
    await flushPromises()
    expect(a.anh.value).toEqual({ trang: [], vi_tri: {}, loi: 'Không có ảnh của hồ sơ HS1.' })
    dong.value = null
    await flushPromises()
    expect(a.anh.value).toEqual({ trang: [], vi_tri: {}, loi: '' })
  })
  it('ô của dòng ngoài bộ lọc cùng hồ sơ: ảnh theo dòng đó; đổi dòng đang mở thì về dòng đang mở', async () => {
    const xin = vi.fn(async () => ({ trang: [trang('1', { url: 'u' })], vi_tri: {} }))
    const { a, ds, dong } = dungAnh({ trangAnh: xin })
    await flushPromises()
    a.idNgoaiLoc.value = 'HS1#2'
    expect(a.dongAnh.value?._id).toBe('HS1#2')
    await flushPromises()
    expect(xin.mock.calls.map(c => (c as unknown as [Bang, DongRs])[1]._id)).toContain('HS1#2')
    a.idNgoaiLoc.value = 'HS2#1'                                                   // hồ sơ khác: không theo
    expect(a.dongAnh.value?._id).toBe('HS1#1')
    dong.value = ds[2]!
    await flushPromises()
    expect(a.idNgoaiLoc.value).toBe('')
  })
})

describe('lich-su-ra-soat — dấu ô đã sửa, khung Lịch sử, khôi phục', () => {
  function dungLs(phienId: number | null = 7) {
    const ds = [dongRs('HS1#1', { id: 11, phien_ban: '4' }), dongRs('HS1#2', { id: 12 })]
    const bang = ref<Bang | null>(bangGia(ds, { phien_id: phienId ?? undefined }))
    const dong = ref<DongRs | null>(ds[0]!)
    const ghi = vi.fn(async (_ds: DongRs[], viec: () => Promise<{ thong_bao: string }>) => (await viec()).thong_bao)
    const l = dung(() => useLichSuRaSoat({ bang: () => bang.value, dong: () => dong.value, dongHoSo: () => ds, ghi }))
    return { ds, bang, dong, ghi, l }
  }
  it('đọc dấu sau khi gom; trả lời của bảng cũ đến muộn không đè', async () => {
    vi.useFakeTimers()
    const { l } = dungLs()
    let tra!: (v: unknown) => void
    ls.oDaSua.mockReturnValueOnce(new Promise(r => { tra = r })).mockResolvedValueOnce({ 'HS1#1': { H: { luc: '', ai: 'An', nguon: 'tay', cu: '' } } })
    l.henNapDau()
    l.henNapDau()
    await vi.advanceTimersByTimeAsync(GOM_DAU_MS)
    expect(ls.oDaSua).toHaveBeenCalledTimes(1)
    expect(ls.oDaSua).toHaveBeenCalledWith(7, 'ra_soat.xlsx')
    l.boBangCu()
    tra({ 'HS1#1': { C: { luc: '', ai: 'cũ', nguon: 'tay', cu: '' } } })
    await flushPromises()
    expect(l.dauDong.value).toBeUndefined()
    l.henNapDau()
    await vi.advanceTimersByTimeAsync(GOM_DAU_MS)
    expect(l.dauDong.value).toEqual({ H: { luc: '', ai: 'An', nguon: 'tay', cu: '' } })
    expect(l.dauSuaLuoi.value.has('HS1#1|H')).toBe(true)
  })
  it('mở khung theo dòng bấm hoặc dòng đang mở; phạm vi Dòng này / Cả hồ sơ / Dòng đã xóa gọi đúng tuyến', async () => {
    const { l } = dungLs()
    l.xemLichSu('HS1#2')
    expect([l.moLichSu.value, l.lichSuCua.value]).toEqual([true, { phienId: 7, bang: 'ra_soat.xlsx', maDong: 'HS1#2', maHoSo: 'HS1' }])
    const [d, hs, xoa] = l.phamViLichSu.value
    await d!.nap!(null)
    await hs!.nap!(5)
    await xoa!.napXoa!()
    expect(ls.lichSuPhien.mock.calls).toEqual([[7, { bang: 'ra_soat.xlsx', ma_dong: 'HS1#2', truoc_id: null }],
      [7, { bang: 'ra_soat.xlsx', ma_ho_so: 'HS1', truoc_id: 5 }]])
    expect(ls.dongDaXoa).toHaveBeenCalledWith(7, 'ra_soat.xlsx')
    l.boBangCu()
    expect(l.moLichSu.value).toBe(false)
    l.xemLichSu()
    expect(l.lichSuCua.value?.maDong).toBe('HS1#1')
  })
  it('khôi phục ô qua `ghi` với phiên bản của dòng; dòng không còn thì báo; bảng không có phiên trên máy chủ thì không có lịch sử', async () => {
    const { l, ghi, ds } = dungLs()
    ls.khoiPhucO.mockResolvedValue({ thong_bao: 'Đã khôi phục 1 ô.' })
    expect(await l.khoiPhuc.o({ ban_ghi_id: 11, ma_dong: 'HS1#1', lich_su_id: 3 } as never, ['H'], true)).toBe('Đã khôi phục 1 ô.')
    expect(ghi.mock.calls[0]![0]).toEqual([ds[0]])
    expect(ls.khoiPhucO).toHaveBeenCalledWith(11, { phien_ban: 4, lich_su_id: 3, o: ['H'], dong_y: true })
    expect(l.khoiPhuc.conDong({ ban_ghi_id: 99, ma_dong: 'HS1#2' })).toBe(true)                 // id lạ thì tìm theo mã dòng
    await expect(l.khoiPhuc.o({ ban_ghi_id: 99, ma_dong: 'HS9#1', lich_su_id: 3 } as never, null, false)).rejects.toMatchObject({ status: 404 })
    expect(dungLs(null).l.coLichSu.value).toBe(false)
  })
})

describe('dang-lam — useDangLamRaSoat', () => {
  beforeEach(() => { vi.useFakeTimers() })
  it('gửi vị trí đang mở, gom người khác theo phiên / hồ sơ đang xem; rời trang thì xóa mục', async () => {
    const nguoi = (ten: string, id: number, phien: string, ma: string, bang = 'ra_soat.xlsx') =>
      ({ nguoi_dung_id: id, ten, phien_ocr_id: 7, phien, bang, ma_ho_so: ma, ma_dong: `${ma}#1` })
    may.put.mockResolvedValue({ nguoi: [nguoi('An', 1, 'p1', 'HS1'), nguoi('Bình', 2, 'p1', 'HS2'), nguoi('Cúc', 3, 'p2', 'HS1'),
      nguoi('Dung', 4, 'p1', 'HS1', 'phu.xlsx')] })
    may.del.mockResolvedValue({})
    const d = dongRs('HS1#1')
    const x = dung(() => useDangLamRaSoat({ diaBanId: () => 3, phien: () => 'p1', bang: () => bangGia([d]), dong: () => d }))
    await vi.advanceTimersByTimeAsync(GOM_MS)
    expect(may.put).toHaveBeenCalledWith('/api/v1/dia-ban/3/dang-lam', expect.objectContaining({ phien_ocr_id: 7, bang: 'ra_soat.xlsx',
      ma_ho_so: 'HS1', ma_dong: 'HS1#1' }))
    expect(x.nguoiPhienXem.value.map(n => n.ten)).toEqual(['An', 'Bình', 'Dung'])
    expect(x.cungHoSo.value).toEqual(['An'])
    expect(x.nguoiHoSoMa('HS2').map(n => n.ten)).toEqual(['Bình'])
    w!.unmount()
    w = null
    expect(may.del).toHaveBeenCalledWith('/api/v1/dia-ban/3/dang-lam', expect.objectContaining({ tab: expect.any(String) }))
  })
})

describe('HangNutBang.vue, HopXoaDongLuoi.vue', () => {
  const vo = (con: () => ReturnType<typeof h>) => mount(defineComponent({ setup: () => () => h(TooltipProvider, null, () => [con(), h(OverlayProvider)]) }),
    { global: { plugins: [ui] }, attachTo: document.body })
  const nut = (nhan: string) => [...document.body.querySelectorAll<HTMLButtonElement>('button')]
    .find(b => b.getAttribute('aria-label') === nhan || b.textContent?.trim() === nhan)
  it('hàng nút Bảng: bấm nút phát việc, Enter ở ô số = Thêm, Đồng bộ mờ khi không có nhóm thửa', async () => {
    const ev = { doiKieu: vi.fn(), them: vi.fn(), dongBo: vi.fn(), luu: vi.fn() }
    const so = ref('2')
    w = vo(() => h(HangNutBang, { tk: { n: 3, da: 1, loai: 0, chua: 2, xong: 1 } as never, dong: dongRs('HS1#1'), daLam: null, cungLam: [], doc: true,
      dangThem: false, dangLuu: false, coNhomThua: false, soThem: so.value, 'onUpdate:soThem': (v: string) => { so.value = v },
      onDoiKieu: ev.doiKieu, onThem: ev.them, onDongBo: ev.dongBo, onLuu: ev.luu }))
    await flushPromises()
    for (const n of ['Bảng ngang', 'Thêm dòng', 'Lưu, Đã kiểm cả hồ sơ']) nut(n)!.click()
    expect(nut('Đồng bộ thửa')!.disabled).toBe(true)
    const o = document.body.querySelector<HTMLInputElement>('input[type="number"]')!
    expect(o.value).toBe('2')
    o.value = '5'
    o.dispatchEvent(new Event('input'))
    o.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
    await flushPromises()
    expect([ev.doiKieu, ev.luu].map(f => f.mock.calls.length)).toEqual([1, 1])
    expect(ev.them).toHaveBeenCalledTimes(2)
    expect(String(so.value)).toBe('5')                                              // UInput số trả số; trang kẹp bằng soThem()
  })
  it('hộp xóa dòng: liệt kê dòng + lý do bỏ qua; Hủy phát huy, nút xóa phát xoa; danh sách rỗng thì đóng', async () => {
    const ev = { huy: vi.fn(), xoa: vi.fn() }
    const ds = ref([dongRs('HS1#1', { H: 'Nguyễn An' }), dongRs('HS1#c1')])
    w = vo(() => h(HopXoaDongLuoi, { dong: ds.value, boQua: ['HS1#2 là dòng máy đọc cuối.'], dang: false, onHuy: ev.huy, onXoa: ev.xoa }))
    await vi.waitFor(() => { if (!nut('Xóa 2 dòng')) throw new Error('chưa mở') })
    const chu = document.body.textContent ?? ''
    expect(chu).toContain('Xóa 2 dòng?')
    expect(chu).toContain('Nguyễn An')
    expect(chu).toContain('(chưa có tên)')
    expect(chu).toContain('Không xóa: HS1#2 là dòng máy đọc cuối.')
    nut('Xóa 2 dòng')!.click()
    nut('Hủy')!.click()
    expect([ev.xoa, ev.huy].map(f => f.mock.calls.length)).toEqual([1, 1])
    ds.value = []
    await vi.waitFor(() => { if (nut('Xóa 2 dòng')) throw new Error('chưa đóng') })
  })
})
