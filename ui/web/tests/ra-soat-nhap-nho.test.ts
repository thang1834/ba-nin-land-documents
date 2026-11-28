// Rà soát OCR — ô đang gõ dở giữ qua lần tải lại trang (components/ra_soat_ocr/nhap-nho.ts, 28/11/2026 — kế hoạch cải thiện CN-9):
// sessionStorage của thẻ theo người đăng nhập + địa bàn + phiên + bảng, mỗi dòng kèm phiên bản lúc ghi, hạn 24 giờ; dọn khi Lưu, đăng
// xuất, hết phiên; trình duyệt chặn lưu thì trang vẫn chạy. Phần trang: dựng nông pages/ra_soat_ocr.vue trên máy chủ giả. Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { createMemoryHistory, createRouter } from 'vue-router'
import { xoaNgoaiTuyen } from '../src/api/ngoai-tuyen'
import { ganToast } from '../src/api/thong-bao'
import { trangThai, type KhoiDong, type NguCanh } from '../src/api/trang-thai'
import { datPhienWeb, web } from '../src/api/web'
import {
  apNhapNho, boNhapNho, cauKhoiPhuc, docNhapNho, ghiNhapNho, KHOA_NHAP_NHO, moGhiNhapNho, NHAP_NHO_HAN_MS, type BanNhapNho, type NoiNhap,
} from '../src/components/ra_soat_ocr/nhap-nho'
import TrangRaSoat from '../src/pages/ra_soat_ocr.vue'
import { boMayChuGia, datMayChuGia } from './may-chu-gia'

const NOI: NoiNhap = { nguoi: 'a@gmail.com', dia_ban: '1', phien: 'p2', bang: 'ra_soat.xlsx' }
const DONG = { 'HS1#1': { sua: { o: { H: 'Nguyễn Văn Mới' }, tt: 'Đã kiểm' }, pb: '1' }, 'HS1#2': { sua: { o: {}, gc: 'xem lại' }, pb: '4' } }
const nho = () => JSON.parse(sessionStorage.getItem(KHOA_NHAP_NHO) ?? 'null') as BanNhapNho | null

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); moGhiNhapNho() })

describe('nhap-nho — bản nhớ trong sessionStorage của thẻ', () => {
  it('ghi rồi đọc lại đúng người + địa bàn; người khác / địa bàn khác không đọc được; hết dòng thì xóa bản nhớ', () => {
    expect(ghiNhapNho(NOI, DONG, 'HS1#2', 1000)).toBe(true)
    expect(localStorage.length).toBe(0)                                   // chỉ sessionStorage của thẻ
    expect(docNhapNho('a@gmail.com', '1', 2000)).toEqual({ ...NOI, luc: 1000, mo: 'HS1#2', dong: DONG })
    expect(docNhapNho('b@gmail.com', '1', 2000)).toBeNull()
    expect(docNhapNho('a@gmail.com', '2', 2000)).toBeNull()
    expect(ghiNhapNho(NOI, {}, '', 3000)).toBe(true)
    expect(sessionStorage.getItem(KHOA_NHAP_NHO)).toBeNull()
  })
  it('quá 24 giờ (hoặc đồng hồ lùi) thì không đọc', () => {
    ghiNhapNho(NOI, DONG, '', 1000)
    expect(docNhapNho('a@gmail.com', '1', 1000 + NHAP_NHO_HAN_MS)).not.toBeNull()
    expect(docNhapNho('a@gmail.com', '1', 1001 + NHAP_NHO_HAN_MS)).toBeNull()
    expect(docNhapNho('a@gmail.com', '1', 999)).toBeNull()
  })
  it('bản hỏng / khuôn cũ / dòng sai khuôn bị bỏ', () => {
    sessionStorage.setItem(KHOA_NHAP_NHO, '{hỏng')
    expect(docNhapNho('a@gmail.com', '1')).toBeNull()
    sessionStorage.setItem(KHOA_NHAP_NHO, JSON.stringify({ noi: 'tt:1', kho: { 'p2|ra_soat.xlsx|HS1#1': { o: { H: 'x' } } } }))    // khuôn trước 28/11/2026
    expect(docNhapNho('a@gmail.com', '1')).toBeNull()
    sessionStorage.setItem(KHOA_NHAP_NHO, JSON.stringify({ ...NOI, luc: 1000, mo: 7,
      dong: { a: { sua: { o: { H: 5, I: '012' } }, pb: 3 }, b: { sua: { o: {} } }, c: 'x', d: { sua: null } } }))
    expect(docNhapNho('a@gmail.com', '1', 1000)).toEqual({ ...NOI, luc: 1000, mo: '', dong: { a: { sua: { o: { I: '012' } }, pb: '' } } })
  })
  it('đặt lên bảng vừa nạp: dòng chưa đổi, dòng người khác vừa lưu (phiên bản khác), dòng không còn', () => {
    ghiNhapNho(NOI, { ...DONG, 'HS9#1': { sua: { o: { H: 'x' } }, pb: '2' } }, '', 1000)
    const b = docNhapNho('a@gmail.com', '1', 1000)!
    const pb: Record<string, string> = { 'HS1#1': '1', 'HS1#2': '5' }
    expect(apNhapNho(b, id => pb[id] ?? null)).toEqual({ dong: [['HS1#1', DONG['HS1#1'].sua], ['HS1#2', DONG['HS1#2'].sua]], doi: ['HS1#2'] })
    expect(apNhapNho(b, () => null)).toEqual({ dong: [], doi: [] })
  })
  it('câu báo một dòng, gọn', () => {
    expect(cauKhoiPhuc(0, 0)).toBe('')
    expect(cauKhoiPhuc(1, 0)).toBe('Đã khôi phục các ô đang sửa dở')
    expect(cauKhoiPhuc(3, 0)).toBe('Đã khôi phục các ô đang sửa dở của 3 dòng')
    expect(cauKhoiPhuc(1, 1)).toBe('Đã khôi phục các ô đang sửa dở — dòng đã có người khác sửa, xem lại trước khi Lưu')
    expect(cauKhoiPhuc(3, 2)).toBe('Đã khôi phục các ô đang sửa dở của 3 dòng — 2 dòng đã có người khác sửa, xem lại trước khi Lưu')
  })
  it('trình duyệt chặn / đầy bộ nhớ: không ném lỗi, coi như không có nháp', () => {
    const nem = () => { throw new DOMException('đầy', 'QuotaExceededError') }
    const kho = { getItem: nem, setItem: nem, removeItem: nem }
    expect(ghiNhapNho(NOI, DONG, '', 1000, kho)).toBe(false)
    expect(docNhapNho('a@gmail.com', '1', 1000, kho)).toBeNull()
    expect(() => boNhapNho(kho)).not.toThrow()
    expect(ghiNhapNho(NOI, DONG, '', 1000, null)).toBe(false)             // không có sessionStorage (chế độ riêng tư chặn hẳn)
    expect(docNhapNho('a@gmail.com', '1', 1000, null)).toBeNull()
  })
  it('đăng xuất / hết phiên (datPhienWeb(null)) và đăng xuất trong app (xoaNgoaiTuyen) bỏ bản nhớ và khóa ghi tới khi trang dựng lại; đăng nhập thì không đụng',
    async () => {
      ghiNhapNho(NOI, DONG, '')
      datPhienWeb('p-1', 'a@gmail.com')
      expect(nho()).not.toBeNull()
      datPhienWeb(null)
      expect(nho()).toBeNull()
      expect(ghiNhapNho(NOI, DONG, '')).toBe(false)                         // trang còn đang mở không viết lại được
      expect(nho()).toBeNull()
      moGhiNhapNho()                                                        // trang được dựng lại (đã đăng nhập)
      expect(ghiNhapNho(NOI, DONG, '')).toBe(true)
      await xoaNgoaiTuyen()
      expect(nho()).toBeNull()
      expect(ghiNhapNho(NOI, DONG, '')).toBe(false)
    })
})

// ------------------------------------------------------------------------------------------------ trang Rà soát OCR trên máy chủ giả
const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: 'GTDD' }
const PHIEN = [{ id: 5, ma: 'p1', ten: 'Phiên 1', bang: [{ ten: 'ra_soat.xlsx' }] }, { id: 6, ma: 'p2', ten: 'Phiên 2', bang: [{ ten: 'ra_soat.xlsx' }] }]
type DongGia = Record<string, unknown> & { id: number; phien_ban: number; _id: string; H: string; I: string }
const dongGia = (id: number, ma: string, h: string, i: string): DongGia => ({
  id, phien_ban: 1, _id: `${ma}#1`, _ma_ho_so: ma, _trang_thai: 'Chưa kiểm', _ghi_chu_kiem: '', _phan_loai: 'Đủ', _issues: [], _yellow: [],
  muc: '', la_dong_don: false, ly_do_khong_xoa: '', H: h, I: i })
let dongP: Record<number, DongGia[]>
let ghi: { url: string; than: Record<string, unknown> }[]
const toast = vi.fn()
type Nut = { label: string; onClick: () => void }
const cauBao = () => toast.mock.calls.map(c => (c[0] as { title: string }).title)
const nutBao = () => toast.mock.calls.flatMap(c => ((c[0] as { actions?: Nut[] }).actions ?? []))

async function mayChu() {
  await datMayChuGia((url, _tham, init) => {
    const m = /^\/api\/v1\/phien-ocr\/(\d+)\/ra-soat$/.exec(url)
    if (url === '/api/phien-ocr') return PHIEN
    if (m) return { phien: { id: Number(m[1]), ma: PHIEN.find(p => p.id === Number(m[1]))!.ma }, bang: 'ra_soat.xlsx', dong: dongP[Number(m[1])],
      thong_ke: { tong: 0, da: 0, loai: 0, chua: 0 }, goi_y: { loai_dat: [], dia_chi: [], co_dinh: {} }, da_lam: null,
      ten_cot: { H: 'Họ tên', I: 'Số định danh' }, bo_cuc: { thuong: [[['H', 'I'], [1, 1]]], don: [[['H'], [1]]] } }
    const d = /^\/api\/v1\/ra-soat-dong\/(\d+)$/.exec(url)
    if (d && init?.method === 'PATCH') {
      const than = JSON.parse(String(init.body)) as { form: Record<string, string>; trang_thai: string }
      ghi.push({ url, than })
      const r = Object.values(dongP).flat().find(x => x.id === Number(d[1]))!
      Object.assign(r, than.form, { _trang_thai: than.trang_thai, phien_ban: r.phien_ban + 1 })
      return { thong_bao: 'Đã lưu' }
    }
    if (url.endsWith('/trang-anh')) return { trang: [], vi_tri: {} }
    if (url.endsWith('/dang-lam')) return { nguoi: [] }
    return {}
  })
}
type Vm = { nhap: { o: Record<string, string>; tt: string; gc: string }; phien: string; dong: DongGia | null; khoNhap: Map<string, unknown>
  doiPhien(m: string): void; bamLuu(k: string): void; curId: string | null }
/** Dựng trang (shallow: thành phần con là bản giả) ở địa chỉ `duong` rồi chờ đọc xong bảng + khôi phục nháp. */
async function dung(duong = '/ra_soat_ocr') {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })
  await router.push(duong)
  const w = mount(TrangRaSoat, { shallow: true, global: { plugins: [ui, router] } })
  await flushPromises()
  await flushPromises()
  return { w, vm: w.vm as unknown as Vm, router }
}
/** Chờ qua khoảng giãn ghi nháp (400 ms). */
const choGhi = () => new Promise(r => setTimeout(r, 480)).then(flushPromises)

describe('trang Rà soát OCR — nháp qua lần tải lại', () => {
  beforeEach(async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {})                // onBeforeRouteLeave ngoài router (dựng nông không có RouterView)
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{}'))   // lời báo rời trang (dang-lam.ts, keepalive) lúc pagehide
    toast.mockClear()
    ganToast({ add: toast })
    ghi = []
    dongP = { 5: [dongGia(1, 'HS0', 'Phiên một', '000')], 6: [dongGia(11, 'HS1', 'An', '001'), dongGia(12, 'HS2', 'Bình', '002')] }
    trangThai.khoiDong = { trang: [] } as unknown as KhoiDong
    trangThai.nguCanh = { ...NC }
    await mayChu()
  })
  afterEach(() => { vi.restoreAllMocks(); trangThai.nguCanh = null; trangThai.khoiDong = null; boMayChuGia() })

  /** Mở phiên p2, sang dòng HS2#1, gõ họ tên mới, chờ ghi, rồi gỡ trang (như F5). */
  async function goRoiTaiLai() {
    const a = await dung()
    expect(a.vm.phien).toBe('p1')
    a.vm.doiPhien('p2')
    await flushPromises()
    a.vm.curId = 'HS2#1'
    await flushPromises()
    a.vm.nhap.o.H = 'Bình Mới'
    await choGhi()
    a.w.unmount()
  }

  it('gõ dở → ghi có giãn theo người + địa bàn + phiên + dòng kèm phiên bản; tải lại → mở đúng phiên + dòng, ô còn nguyên, báo có nút Bỏ nháp',
    async () => {
      await goRoiTaiLai()
      expect(nho()).toMatchObject({ nguoi: 'a@gmail.com', dia_ban: '1', phien: 'p2', bang: 'ra_soat.xlsx', mo: 'HS2#1',
        dong: { 'HS2#1': { sua: { o: { H: 'Bình Mới' } }, pb: '1' } } })
      const b = await dung()
      expect([b.vm.phien, b.vm.dong?._id, b.vm.nhap.o.H, b.vm.nhap.o.I]).toEqual(['p2', 'HS2#1', 'Bình Mới', '002'])
      expect(cauBao()).toEqual(['Đã khôi phục các ô đang sửa dở'])
      expect(nutBao().map(n => n.label)).toEqual(['Bỏ nháp'])
      expect(ghi).toEqual([])                                             // khôi phục không tự lưu
      nutBao()[0]!.onClick()                                              // Bỏ nháp: form về giá trị bảng, bản nhớ hết
      await choGhi()
      expect(b.vm.nhap.o.H).toBe('Bình')
      expect(nho()).toBeNull()
      b.w.unmount()
    })

  it('dòng đã có người khác lưu trong lúc đó: vẫn giữ ô mình gõ trên bản mới, báo rõ, không tự lưu; Lưu xong thì bản nhớ hết', async () => {
    await goRoiTaiLai()
    Object.assign(dongP[6]![1]!, { I: '999', phien_ban: 2 })               // người khác vừa sửa ô I của HS2#1
    const b = await dung()
    expect([b.vm.dong?._id, b.vm.nhap.o.H, b.vm.nhap.o.I]).toEqual(['HS2#1', 'Bình Mới', '999'])
    expect(cauBao()).toEqual(['Đã khôi phục các ô đang sửa dở — dòng đã có người khác sửa, xem lại trước khi Lưu'])
    expect(ghi).toEqual([])
    await choGhi()
    expect(nho()?.dong['HS2#1']).toEqual({ sua: { o: { H: 'Bình Mới' } }, pb: '2' })      // nháp nay tính trên bản mới
    b.vm.nhap.tt = 'Đã kiểm'
    b.vm.bamLuu('luu')
    await flushPromises()
    expect(ghi.map(g => [g.url, g.than.phien_ban, (g.than.form as Record<string, string>).H])).toEqual([['/api/v1/ra-soat-dong/12', 2, 'Bình Mới']])
    await choGhi()
    expect(nho()).toBeNull()
    b.w.unmount()
  })

  it('dòng / phiên không còn thì bỏ lặng lẽ; nháp của người khác trong cùng thẻ không hiện; nháp quá 24 giờ không nạp', async () => {
    await goRoiTaiLai()
    const ban = nho()!
    dongP[6] = [dongP[6]![0]!]                                             // HS2#1 đã bị xóa khỏi bảng
    const b = await dung()
    expect([b.vm.phien, b.vm.dong?._id, b.vm.nhap.o.H]).toEqual(['p2', 'HS1#1', 'An'])
    expect(cauBao()).toEqual([])
    expect(nho()).toBeNull()
    b.w.unmount()

    sessionStorage.setItem(KHOA_NHAP_NHO, JSON.stringify({ ...ban, mo: 'HS1#1', dong: { 'HS1#1': { sua: { o: { H: 'Của A' } }, pb: '1' } } }))
    web.email = 'b@gmail.com'                                              // người B đăng nhập cùng thẻ (bản nhớ của A còn sót)
    const c = await dung()
    expect([c.vm.phien, c.vm.nhap.o.H]).toEqual(['p1', 'Phiên một'])
    c.vm.doiPhien('p2')
    await flushPromises()
    expect(c.vm.nhap.o.H).toBe('An')
    expect(cauBao()).toEqual([])
    await choGhi()
    expect(nho()).toBeNull()                                              // lần ghi đầu của B dọn bản sót
    c.w.unmount()

    web.email = 'a@gmail.com'
    sessionStorage.setItem(KHOA_NHAP_NHO, JSON.stringify({ ...ban, luc: Date.now() - NHAP_NHO_HAN_MS - 1000, mo: 'HS1#1',
      dong: { 'HS1#1': { sua: { o: { H: 'Cũ' } }, pb: '1' } } }))
    const d = await dung()
    expect([d.vm.phien, d.vm.nhap.o.H]).toEqual(['p1', 'Phiên một'])
    expect(cauBao()).toEqual([])
    d.w.unmount()
  })

  it('gõ rồi rời trang ngay (chưa hết 400 ms giãn ghi): trang bị gỡ thì ghi ngay, bản nhớ có ô vừa gõ', async () => {
    const a = await dung()
    a.vm.nhap.o.H = 'Vừa gõ'
    await flushPromises()
    expect(nho()).toBeNull()                                              // lần ghi còn đang chờ
    a.w.unmount()
    expect(nho()?.dong['HS0#1']).toEqual({ sua: { o: { H: 'Vừa gõ' } }, pb: '1' })
    const b = await dung()                                                // quay lại trang: ô còn nguyên
    expect(b.vm.nhap.o.H).toBe('Vừa gõ')
    b.w.unmount()
  })

  it('pagehide / beforeunload (F5, đóng thẻ, trang tự tải lại): ghi ngay lần ghi đang chờ', async () => {
    const a = await dung()
    a.vm.nhap.o.H = 'Trước F5'
    await flushPromises()
    window.dispatchEvent(new Event('pagehide'))
    expect(nho()?.dong['HS0#1']?.sua).toEqual({ o: { H: 'Trước F5' } })
    a.vm.nhap.o.I = '456'
    await flushPromises()
    window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
    expect(nho()?.dong['HS0#1']?.sua).toEqual({ o: { H: 'Trước F5', I: '456' } })
    a.w.unmount()
  })

  it('gõ → đăng xuất → trang bị gỡ: bản nhớ bị dọn, lần ghi đang chờ không viết lại (cả pagehide sau đó)', async () => {
    const a = await dung()
    a.vm.nhap.o.H = 'Đang gõ'
    await choGhi()
    expect(nho()).not.toBeNull()
    a.vm.nhap.o.I = '123'                                                  // còn một lần ghi đang chờ
    await flushPromises()
    datPhienWeb(null)
    expect(nho()).toBeNull()
    window.dispatchEvent(new Event('pagehide'))                           // đăng xuất trong app: cửa sổ rời trang khi trang còn dựng
    expect(nho()).toBeNull()
    a.vm.nhap.o.I = '1234'
    await flushPromises()
    a.w.unmount()                                                         // vỏ về màn đăng nhập: trang bị gỡ
    await choGhi()
    expect(nho()).toBeNull()
  })

  it('?phien=&bang=&dong= (Ctrl K — tìm toàn cục): mở đúng phiên + dòng kể cả dòng đã kiểm, bỏ tham số khỏi địa chỉ; đang ở trang mà địa chỉ đổi thì sang dòng đó',
    async () => {
      dongP[6]![1]!._trang_thai = 'Đã kiểm'                                // bộ lọc mặc định (Chưa kiểm) sẽ giấu dòng này
      const a = await dung('/ra_soat_ocr?phien=p2&bang=ra_soat.xlsx&dong=HS2%231')
      expect([a.vm.phien, a.vm.dong?._id, a.vm.nhap.o.H]).toEqual(['p2', 'HS2#1', 'Bình'])
      expect(a.router.currentRoute.value.query).toEqual({})
      await a.router.push('/ra_soat_ocr?phien=p1&bang=ra_soat.xlsx&dong=HS0%231')
      await flushPromises()
      await flushPromises()
      expect([a.vm.phien, a.vm.dong?._id, a.vm.nhap.o.H]).toEqual(['p1', 'HS0#1', 'Phiên một'])
      await a.router.push('/ra_soat_ocr?phien=p1&bang=ra_soat.xlsx&dong=KHONG%231')
      await flushPromises()
      expect(cauBao()).toEqual(['Không còn dòng này trong bảng rà soát — có thể đã bị xóa hoặc đã chuyển phiên.'])
      expect(a.vm.dong?._id).toBe('HS0#1')
      a.w.unmount()
    })

  it('sessionStorage ném lỗi (chế độ riêng tư, đầy): trang vẫn mở, gõ và lưu được', async () => {
    const nem = () => { throw new DOMException('chặn', 'SecurityError') }
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(nem)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(nem)
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(nem)
    const a = await dung()
    expect([a.vm.phien, a.vm.nhap.o.H]).toEqual(['p1', 'Phiên một'])
    a.vm.nhap.o.H = 'Vẫn gõ được'
    await choGhi()
    a.vm.bamLuu('luu')
    await flushPromises()
    expect(ghi.map(g => (g.than.form as Record<string, string>).H)).toEqual(['Vẫn gõ được'])
    a.w.unmount()
  })
})
