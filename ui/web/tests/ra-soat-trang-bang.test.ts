// Trang Rà soát OCR ở chế độ Bảng sau khi tách (01/12/2026, UX-5): dựng nông pages/ra_soat_ocr.vue trên máy chủ giả — lưới nhận cột / ô
// khóa / ô đã sửa từ luoi-ra-soat.ts, khung ảnh nhận ảnh từ anh-ra-soat.ts, hàng nút HangNutBang.vue và hộp HopXoaDongLuoi.vue nối đúng
// việc của trang (Đồng bộ thửa, Bảng dọc ↔ ngang, xóa nhiều dòng — dòng máy đọc cuối giữ lại). Dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { defineComponent } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ganToast } from '../src/api/thong-bao'
import { trangThai, type KhoiDong, type NguCanh } from '../src/api/trang-thai'
import HangNutBang from '../src/components/ra_soat_ocr/HangNutBang.vue'
import HopXoaDongLuoi from '../src/components/ra_soat_ocr/HopXoaDongLuoi.vue'
import ImageViewer from '../src/components/chung/ImageViewer.vue'
import TrangRaSoat from '../src/pages/ra_soat_ocr.vue'
import { boMayChuGia, datMayChuGia } from './may-chu-gia'

const NC: NguCanh = { dia_ban: 't/p', ten_tinh: 'T', ten_xa: 'P', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: 'GTDD' }
const dongGia = (id: number, ma: string, them: Record<string, unknown> = {}) => ({
  id, phien_ban: 1, _id: ma, _ma_ho_so: ma.split('#')[0], _trang_thai: 'Chưa kiểm', _ghi_chu_kiem: '', _phan_loai: 'Đủ', _issues: [], _yellow: [],
  muc: '', la_dong_don: false, ly_do_khong_xoa: '', H: `Người ${id}`, T: '', U: '', X: '', ...them })
let dong: ReturnType<typeof dongGia>[]
let xoa: string[]
const toast = vi.fn()

beforeEach(async () => {
  vi.spyOn(console, 'warn').mockImplementation(() => {})                  // onBeforeRouteLeave ngoài router (dựng nông)
  vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{}'))
  localStorage.clear()
  sessionStorage.clear()
  localStorage.setItem('gtdd_rs_che_do', 'bang')
  toast.mockClear()
  ganToast({ add: toast })
  xoa = []
  dong = [dongGia(1, 'HS1#1', { T: '3', U: '12', X: 'Thôn A' }), dongGia(2, 'HS1#2', { T: '3', U: '12' }), dongGia(3, 'HS1#c1'),
    dongGia(4, 'HS1#3', { la_dong_don: true })]
  trangThai.khoiDong = { trang: [] } as unknown as KhoiDong
  trangThai.nguCanh = { ...NC }
  await datMayChuGia((url, _tham, init) => {
    if (url === '/api/phien-ocr') return [{ id: 5, ma: 'p1', ten: 'Phiên 1', bang: [{ ten: 'ra_soat.xlsx' }] }]
    if (url === '/api/v1/phien-ocr/5/ra-soat') return { phien: { id: 5, ma: 'p1' }, bang: 'ra_soat.xlsx', dong,
      thong_ke: { tong: 0, da: 0, loai: 0, chua: 0 }, goi_y: { loai_dat: [], dia_chi: [], co_dinh: {} }, da_lam: null,
      ten_cot: { H: 'Họ tên', T: 'Tờ', U: 'Thửa', X: 'Địa chỉ thửa', C: 'Mã' }, bo_cuc: { thuong: [[['H', 'T', 'U', 'X'], [1, 1, 1, 1]]], don: [[['H', 'C'], [1, 1]]] } }
    const d = /^\/api\/v1\/ra-soat-dong\/(\d+)$/.exec(url)
    if (d && init?.method === 'DELETE') {
      const r = dong.find(x => x.id === Number(d[1]))!
      xoa.push(r._id)
      dong = dong.filter(x => x !== r)
      return { thong_bao: 'Đã xóa' }
    }
    if (url.endsWith('/trang-anh')) return { trang: [{ k: 'g1', kind: 'gcn', label: 'GCN 1', w: 1, h: 1, text: '', text_focus: '', url: 'data:,' }], vi_tri: {} }
    if (url.endsWith('/dang-lam')) return { nguoi: [] }
    return {}
  })
})
afterEach(() => { vi.restoreAllMocks(); trangThai.nguCanh = null; trangThai.khoiDong = null; boMayChuGia() })

// lưới giả: nhận đủ props như LuoiHoSo.vue, có hàm ghiHoanTac mà trang gọi qua ref (Đồng bộ thửa, Alt+1/2/3)
const hoanTac = vi.fn()
const LuoiHoSo = defineComponent({ name: 'LuoiHoSo', props: ['nhoRong', 'doc', 'cot', 'dong', 'khoaO', 'oCanh', 'daSua', 'dauSua', 'coLichSu'],
  emits: ['sua', 'chon', 'lichSu', 'them', 'xoa'], setup: (_p, { expose }) => { expose({ ghiHoanTac: hoanTac }); return () => null } })
async function dung() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: { render: () => null } }] })
  await router.push('/ra_soat_ocr')
  const w = mount(TrangRaSoat, { shallow: true, global: { plugins: [ui, router], stubs: { LuoiHoSo, SplitPane: { template: '<div><slot name="trai" /><slot name="phai" /></div>' } } } })
  await flushPromises()
  await flushPromises()
  return w
}

describe('trang Rà soát OCR — chế độ Bảng sau khi tách', () => {
  it('lưới nhận cột, ô khóa, ô đã sửa; khung ảnh nhận ảnh dòng đang mở; Bảng dọc ↔ ngang nhớ lại', async () => {
    const w = await dung()
    const luoi = w.findComponent(LuoiHoSo)
    expect(luoi.props('cot').map((c: { khoa: string }) => c.khoa)).toEqual(['H', 'T', 'U', 'X', '_tt', '_gc'])
    expect([...luoi.props('khoaO') as Set<string>]).toEqual(['HS1#3|T', 'HS1#3|U', 'HS1#3|X'])
    expect(luoi.props('dong').map((d: { id: string }) => d.id)).toEqual(['HS1#1', 'HS1#2', 'HS1#c1', 'HS1#3'])
    luoi.vm.$emit('sua', 'HS1#2', 'H', 'Người Hai')
    await flushPromises()
    expect([...w.findComponent(LuoiHoSo).props('daSua') as Set<string>]).toEqual(['HS1#2|H'])
    await vi.waitFor(() => { if (!w.findComponent(ImageViewer).props('trang').length) throw new Error('chưa có ảnh') })
    expect(w.findComponent(ImageViewer).props('idDong')).toBe('HS1#1')
    const hang = w.findComponent(HangNutBang)
    expect(hang.props('doc')).toBe(true)
    hang.vm.$emit('doiKieu')
    await flushPromises()
    expect([w.findComponent(HangNutBang).props('doc'), localStorage.getItem('gtdd_rs_kieu_bang')]).toEqual([false, 'ngang'])
    w.unmount()
  })
  it('Đồng bộ thửa chép cột thửa từ dòng đầu, báo số ô', async () => {
    const w = await dung()
    expect(w.findComponent(HangNutBang).props('coNhomThua')).toBe(true)
    w.findComponent(HangNutBang).vm.$emit('dongBo')
    await flushPromises()
    expect([...w.findComponent(LuoiHoSo).props('daSua') as Set<string>]).toEqual(['HS1#2|X'])
    expect(hoanTac).toHaveBeenCalledWith([['HS1#2', 'X', '']])
    expect(toast.mock.calls.map(c => (c[0] as { title: string }).title)).toContain('Đã chép cột thửa từ dòng đầu sang 1 dòng (1 ô) — bấm Lưu để ghi.')
    w.unmount()
  })
  it('xóa các dòng chọn trong lưới: hỏi lại trong hộp, dòng máy đọc cuối giữ lại, Hủy thì đóng, Xóa thì xóa lần lượt', async () => {
    const w = await dung()
    w.findComponent(LuoiHoSo).vm.$emit('xoa', ['HS1#1', 'HS1#2', 'HS1#3', 'HS1#c1'])
    await flushPromises()
    const hop = () => w.findComponent(HopXoaDongLuoi)
    expect(hop().props('dong').map((r: { _id: string }) => r._id)).toEqual(['HS1#1', 'HS1#2', 'HS1#c1'])
    expect(hop().props('boQua')).toEqual(['HS1#3 là dòng máy đọc cuối của hồ sơ HS1: xóa thì OCR lại sẽ thêm cả hồ sơ — đặt Loại bỏ.'])
    hop().vm.$emit('huy')
    await flushPromises()
    expect(hop().props('dong')).toEqual([])
    w.findComponent(LuoiHoSo).vm.$emit('xoa', ['HS1#2', 'HS1#c1'])
    await flushPromises()
    hop().vm.$emit('xoa')
    await flushPromises()
    await flushPromises()
    expect(xoa).toEqual(['HS1#2', 'HS1#c1'])
    expect(hop().props('dong')).toEqual([])
    expect(w.findComponent(LuoiHoSo).props('dong').map((d: { id: string }) => d.id)).toEqual(['HS1#1', 'HS1#3'])
    w.unmount()
  })
})
