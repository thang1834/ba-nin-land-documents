// Trang Đổi tên theo mã GCN trên bản web (việc chạy ở máy thợ — components/may_tho/DoiTenTrungTam.vue), 17/11/2026: nút Đổi tên chỉ mở
// hộp Xác nhận (UModal), xếp việc khi bấm Xác nhận; bảng do máy chủ tính (dòng trùng tên mới không đổi được → nút khóa); sửa ô thì máy
// chủ tính lại, rời trang khi còn dòng đã sửa thì hỏi lại; đổi xong hiện câu kết quả + lỗi từng file và nạp lại bảng.
// 19/11/2026 — bố cục như trang trên máy: quản trị viên mặc định ô Thư mục chứa PDF (+ Chọn thư mục khi app có hộp chọn), nút nhỏ "Thư
// mục máy thợ đã khai" chuyển sang ba ô Máy thợ / Thư mục / Thư mục con; đang đọc mã thì khung tiến độ thay nút Đọc mã.
// Dựng thật bằng plugin Nuxt UI + OverlayProvider + vue-router bộ nhớ; lời gọi máy chủ (may-tho.ts) giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import OverlayProvider from '@nuxt/ui/components/OverlayProvider.vue'
import UTooltip from '@nuxt/ui/components/Tooltip.vue'
import { _datInvoke } from '../src/api/app-ba-nin'
import { useHoiDoiDiaBan } from '../src/components/chung/hoi-roi-trang'
import DoiTenTrungTam from '../src/components/may_tho/DoiTenTrungTam.vue'
import * as MT from '../src/components/may_tho/may-tho'
import type { DongDoiTen, KeHoachDoiTen, ViecTho } from '../src/components/may_tho/may-tho'

vi.mock('../src/components/may_tho/may-tho', async goc => ({
  ...(await goc<typeof import('../src/components/may_tho/may-tho')>()),
  dsMayDoiTen: vi.fn(), dsViec: vi.fn(), motViec: vi.fn(), keHoachDoiTen: vi.fn(), xepDoiTen: vi.fn(), xepDocMa: vi.fn(), anhViec: vi.fn(),
  huyViec: vi.fn(), tinhTrangMayTho: vi.fn(),
}))
const gia = vi.mocked(MT)
// danh sách việc (dsViec, bản gọn) + việc đủ (motViec) cùng một nguồn giả; `du` thay bản đủ của vài việc
let dsGia: ViecTho[] = []
function datDs(ds: ViecTho[], du: ViecTho[] = []) {
  dsGia = [...du, ...ds]
  gia.dsViec.mockResolvedValue(ds)
}

const CHON = { may_tho: 3, goc: 'Ho so quet', thu_muc: '' }
// máy thợ 3 là của quản trị viên đang đăng nhập (GET /may-tho/cua-toi): công tắc model OCR hiện
const MAY_3 = { id: 3, ten: 'Máy thợ 1', ten_may: 'MAY-A', hoat_dong: true, dung_cuoi_luc: '', may_nay: false, llm: { ok: true, ly_do: '' } }
const viec = (loai: string, id: number, ket_qua: Record<string, unknown>): ViecTho =>
  ({ id, loai, tham_so: { ...CHON }, trang_thai: 'xong', tien_do: 100, thong_bao: null, ket_qua, loi: null, qua_han: false, tao_luc: null, xong_luc: null })
const dong = (ten: string, them: Partial<DongDoiTen> = {}): DongDoiTen => ({ ten, khoa: ten, tach: false, trang: '', ma_may: 'CI 540241', anh: '', doi: true,
  ma: 'CI 540241', ten_moi: 'CI540241.pdf', tinh_trang: 'Chắc', khoa_tt: 'chac', ghi_chu: '', doi_duoc: true, ...them })
const keHoach = (bang: DongDoiTen[], them: Partial<KeHoachDoiTen> = {}): KeHoachDoiTen => {
  const n = bang.filter(d => d.doi).length
  return { bang, tom_tat: `Sẽ đổi tên **${n}** file`, chu_thich: [], se_doi: n, so_tach: 0, xem_truoc: [], ...them }
}

const TrangA = defineComponent({ render: () => h(DoiTenTrungTam, { diaBanId: 5 }) })
const TrangB = defineComponent({ render: () => h('p', 'trang B') })
let duocDoiDiaBan: () => Promise<boolean>            // như ô Địa bàn làm việc hỏi trước khi đổi địa bàn
const ODiaBan = defineComponent({ setup() { duocDoiDiaBan = useHoiDoiDiaBan(); return () => null } })
const Vo = defineComponent({ render: () => h(TooltipProvider, null, () => [h(RouterView), h(ODiaBan), h(OverlayProvider)]) })

/** khai: quản trị viên bấm "Thư mục máy thợ đã khai" (mặc định của họ là ô Thư mục chứa PDF) rồi chờ bảng kế hoạch. */
async function dung(khai = true) {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: TrangA }, { path: '/b', component: TrangB }] })
  void router.push('/')
  await router.isReady()
  const w = mount(Vo, { global: { plugins: [router, ui], stubs: { ViecMayTho: true } }, attachTo: document.body })
  if (!khai) {
    await cho(() => !!oThuMuc())
    return { router, w }
  }
  await cho(() => !!nut('Thư mục máy thợ đã khai') || gia.keHoachDoiTen.mock.calls.length > 0)
  nut('Thư mục máy thợ đã khai')?.click()
  await cho(() => gia.keHoachDoiTen.mock.calls.length > 0)
  await flushPromises()
  return { router, w }
}
const oThuMuc = () => document.body.querySelector<HTMLInputElement>('input[aria-label="Thư mục chứa PDF"]')
function go(o: HTMLInputElement, chu: string) {
  o.value = chu
  o.dispatchEvent(new Event('input'))
  o.dispatchEvent(new Event('blur'))
}
const hop = () => document.body.querySelector('[role="dialog"]')
const nut = (chu: string, goc: ParentNode = document.body) =>
  [...goc.querySelectorAll<HTMLButtonElement>('button')].find(b => b.textContent?.trim() === chu)
async function cho(dk: () => boolean) {
  await vi.waitFor(() => { if (!dk()) throw new Error('chưa') })
}

beforeEach(() => {
  gia.dsMayDoiTen.mockResolvedValue([{ id: 3, ten: 'Máy thợ 1', dung_cuoi_luc: '', thu_muc: [{ goc: 'Ho so quet', so_pdf: 2, con: [] }] }])
  datDs([viec('doi_ten_doc', 6, { ke_hoach: [] })])
  gia.motViec.mockImplementation(async (id: number) => dsGia.find(v => v.id === id)!)
  gia.keHoachDoiTen.mockResolvedValue(keHoach([dong('1.pdf'), dong('2.pdf', { doi: false, tinh_trang: 'Đã đúng tên', khoa_tt: 'da_dung', doi_duoc: false })]))
  gia.xepDoiTen.mockResolvedValue({ viec: viec('doi_ten_doi', 7, {}), daCo: false })
  gia.anhViec.mockRejectedValue(new Error('không có ảnh'))
  gia.tinhTrangMayTho.mockResolvedValue({ quan_tri: true, may: [MAY_3], dich: MAY_3, cau: '' })
})
afterEach(() => { vi.clearAllMocks(); document.body.innerHTML = ''; localStorage.clear(); _datInvoke(null) })

describe('DoiTenTrungTam', () => {
  it('nhãn như trang trên máy; nút Đổi tên chỉ mở hộp Xác nhận, bấm Xác nhận mới xếp việc đổi tên', async () => {
    const { w } = await dung()
    expect(w.text()).toContain('Đối chiếu bằng model OCR')
    expect(w.text()).toContain('Nối -GCN vào tên')
    expect(w.text()).toContain('Số luồng đọc song song')
    expect(w.text()).not.toContain('Hỏi thêm LLM')
    expect(gia.keHoachDoiTen).toHaveBeenLastCalledWith(6, false, {})
    nut('Đổi tên 1 file')!.click()
    await cho(() => !!hop())
    expect(gia.xepDoiTen).not.toHaveBeenCalled()
    expect(hop()!.textContent).toContain('Đổi tên 1 file theo bảng trên? Không hoàn tác được')
    expect(hop()!.textContent).toContain('Ho so quet')
    nut('Hủy', hop()!)!.click()
    await cho(() => !hop())
    expect(gia.xepDoiTen).not.toHaveBeenCalled()
    nut('Đổi tên 1 file')!.click()
    await cho(() => !!hop())
    nut('Xác nhận: Đổi tên 1 file', hop()!)!.click()
    await cho(() => gia.xepDoiTen.mock.calls.length === 1)
    expect(gia.xepDoiTen).toHaveBeenCalledWith(5, CHON, false, {})
    w.unmount()
  })

  it('máy chủ báo trùng tên mới: không dòng nào đổi được → nút khóa, hiện chú thích của dòng trùng', async () => {
    const trung = { doi: false, tinh_trang: 'Trùng tên mới', khoa_tt: 'trung', doi_duoc: false }
    gia.keHoachDoiTen.mockResolvedValue(keHoach([dong('1.pdf', { ...trung, ghi_chu: 'Cùng mã với 2.pdf' }), dong('2.pdf', { ...trung, ghi_chu: 'Cùng mã với 1.pdf' })],
      { tom_tat: 'Sẽ đổi tên **0** file · 2 trùng tên mới', chu_thich: [{ ten: '1.pdf', ghi_chu: 'Cùng mã với 2.pdf' }, { ten: '2.pdf', ghi_chu: 'Cùng mã với 1.pdf' }] }))
    const { w } = await dung()
    expect(w.text()).toContain('2 trùng tên mới')
    expect(w.text()).toContain('1.pdf: Cùng mã với 2.pdf')
    expect(nut('Đổi tên 0 file')!.disabled).toBe(true)
    w.unmount()
  })

  it('sửa mã: máy chủ tính lại theo ô sửa; rời trang / đổi địa bàn khi còn dòng đã sửa thì hỏi lại', async () => {
    const { router, w } = await dung()
    expect(await duocDoiDiaBan()).toBe(true)                    // chưa sửa gì: đổi địa bàn luôn
    await w.find('input[aria-label="Mã GCN 1.pdf"]').setValue('CI 540229')
    await cho(() => gia.keHoachDoiTen.mock.calls.length === 2)
    expect(gia.keHoachDoiTen).toHaveBeenLastCalledWith(6, false, { '1.pdf': { ma: 'CI 540229' } })
    expect(w.text()).toContain('1 dòng đã sửa trên bảng')
    const doi = duocDoiDiaBan()                                  // ô Địa bàn làm việc: bảng dựng lại theo địa bàn mới → hỏi trước
    await cho(() => !!hop())
    expect(hop()!.textContent).toContain('Đổi địa bàn?')
    expect(hop()!.textContent).toContain('Còn 1 dòng đã sửa trên bảng chưa đổi tên — đổi địa bàn thì các ô này mất.')
    nut('Ở lại', hop()!)!.click()
    expect(await doi).toBe(false)
    await cho(() => !hop())
    const di = router.push('/b')
    await cho(() => !!hop())
    expect(hop()!.textContent).toContain('Còn 1 dòng đã sửa trên bảng chưa đổi tên — rời trang thì các ô này mất.')
    nut('Ở lại', hop()!)!.click()
    await di
    expect(router.currentRoute.value.path).toBe('/')
    w.unmount()
  })

  it('đổi xong: hiện câu kết quả + lỗi từng file của máy thợ, bỏ ô đã sửa và nạp lại bảng từ kế hoạch sau khi đổi', async () => {
    const { w } = await dung()
    await w.find('input[aria-label="Mã GCN 1.pdf"]').setValue('CI 540229')
    await cho(() => gia.keHoachDoiTen.mock.calls.length === 2)
    const xong = viec('doi_ten_doi', 7, { ket_qua: [['1.pdf', 'CI540229.pdf', ''], ['2.pdf', 'CI540230.pdf', 'file đang mở ở chương trình khác']],
      thanh_cong: 'Đã đổi tên 1 file — nhật ký của lần này: nhat_ky_doi_ten_20261117_090000.xlsx.',
      loi: ['Không đổi được 2.pdf → CI540230.pdf: file đang mở ở chương trình khác.'], canh_bao: '', ke_hoach: [] })
    // bảng Việc phát bản gọn: trang đọc đủ việc đổi tên để có kết quả từng file
    const gon = viec('doi_ten_doi', 7, { thanh_cong: xong.ket_qua!.thanh_cong, loi: xong.ket_qua!.loi, canh_bao: '', rut_gon: ['ke_hoach', 'ket_qua'] })
    datDs([gon, viec('doi_ten_doc', 6, { ke_hoach: [] })], [xong])
    w.findComponent({ name: 'ViecMayTho' }).vm.$emit('xong', gon)
    await cho(() => gia.keHoachDoiTen.mock.calls.length === 3)
    await flushPromises()
    expect(gia.keHoachDoiTen).toHaveBeenLastCalledWith(7, false, {})
    expect(w.text()).toContain('Đã đổi tên 1 file — nhật ký của lần này')
    expect(w.text()).toContain('Không đổi được 2.pdf → CI540230.pdf: file đang mở ở chương trình khác.')
    expect(w.text()).toContain('sau lần đổi tên gần nhất')
    expect(w.text()).not.toContain('Bảng dưới chưa tính các file vừa đổi')        // đã đọc bản đủ (có kế hoạch sau khi đổi)
    expect(gia.motViec).toHaveBeenCalledWith(7)
    expect(w.text()).not.toContain('dòng đã sửa trên bảng')
    w.unmount()
  })

  it('danh sách việc gọn: đọc đủ việc có kế hoạch một lần (nhật ký đọc mã lấy từ bản đủ)', async () => {
    const du = viec('doi_ten_doc', 6, { ke_hoach: [], nhat_ky_doc: [{ 'Tên file': '1.pdf', 'Mã máy đọc': 'CI 540241', 'Kết quả': 'Chắc' }] })
    datDs([viec('doi_ten_doc', 6, { so_luong: { goi_y: 3, toi_da: 4 }, rut_gon: ['ke_hoach', 'nhat_ky_doc'] })], [du])
    const { w } = await dung()
    expect(gia.motViec).toHaveBeenCalledWith(6)
    expect(gia.keHoachDoiTen).toHaveBeenLastCalledWith(6, false, {})
    expect(w.text()).toContain('Kết quả đọc từng file (1)')
    expect(w.text()).toContain('Số luồng đọc song song: 3')
    w.unmount()
  })

  it('như trang trên máy: dòng cần xem lên trên theo thu_tu của máy thợ, dòng Đã đúng tên gập dưới nút "N file đã đúng tên"', async () => {
    datDs([viec('doi_ten_doc', 6, { ke_hoach: [{ tinh_trang: 'da_dung' }, { tinh_trang: 'chac' }, { tinh_trang: 'can_kiem' }],
      thu_tu: ['3.pdf', '1.pdf', '2.pdf'] })])
    gia.keHoachDoiTen.mockResolvedValue(keHoach([dong('1.pdf'), dong('2.pdf', { doi: false, tinh_trang: 'Đã đúng tên', khoa_tt: 'da_dung', doi_duoc: false }),
      dong('3.pdf', { doi: false, tinh_trang: 'Cần kiểm', khoa_tt: 'can_kiem' })]))
    const { w } = await dung()
    const o = () => w.findAll('input[aria-label^="Mã GCN"]').map(x => x.attributes('aria-label'))
    expect(o()).toEqual(['Mã GCN 3.pdf', 'Mã GCN 1.pdf'])                  // 2.pdf Đã đúng tên: gập
    const gap = nut('1 file đã đúng tên')!
    gap.click()
    await flushPromises()
    expect(o()).toEqual(['Mã GCN 3.pdf', 'Mã GCN 1.pdf', 'Mã GCN 2.pdf'])
    w.unmount()
  })

  it('dòng cấu hình máy thợ, tóm tắt nhật ký đọc mã, cảnh báo sau lượt đọc của lõi (luồng song song hỏng)', async () => {
    datDs([viec('doi_ten_doc', 6, { ke_hoach: [], tom_tat_doc: '**Nhật ký đọc mã** — đã đọc **2/2** file',
      cau_may: 'Máy thợ: CPU thử · 8 nhân / 16 luồng CPU. Gợi ý đọc **4** luồng song song, tối đa **8**' })])
    const { w } = await dung()
    expect(w.text()).toContain('Máy thợ: CPU thử · 8 nhân / 16 luồng CPU')
    expect(w.text()).toContain('Nhật ký đọc mã — đã đọc 2/2 file')
    const xong = viec('doi_ten_doc', 8, { ke_hoach: [], nhat_ky: 'nhat_ky_doc_ma_1.xlsx',
      canh_bao_doc: ['Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.'] })
    w.findComponent({ name: 'ViecMayTho' }).vm.$emit('xong', xong)
    await flushPromises()
    expect(w.text()).toContain('Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.')
    expect(w.text()).toContain('Đã ghi nhật ký lượt đọc vào thư mục.')
    w.unmount()
  })

  it('đang đọc mã thư mục này: khung tiến độ + ⏹ Dừng (hủy việc, phần đã đọc giữ ở máy thợ); Đọc mã / Đổi tên khóa', async () => {
    gia.huyViec.mockResolvedValue(viec('doi_ten_doc', 9, {}))
    const { w } = await dung()
    expect(nut('⏹ Dừng')).toBeUndefined()
    const dang = { ...viec('doi_ten_doc', 9, {}), trang_thai: 'dang_lam' as const, tien_do: 40, thong_bao: 'Đọc mã 4/10 file', ket_qua: null }
    const khac = { ...dang, id: 10, tham_so: { ...CHON, thu_muc: 'Lo 2' } }      // thư mục khác: không tính
    w.findComponent({ name: 'ViecMayTho' }).vm.$emit('ds', [khac])
    await flushPromises()
    expect(nut('⏹ Dừng')).toBeUndefined()
    w.findComponent({ name: 'ViecMayTho' }).vm.$emit('ds', [dang, viec('doi_ten_doc', 6, { ke_hoach: [] })])
    await flushPromises()
    expect(w.text()).toContain('Đang làm 40% — Đọc mã 4/10 file')
    expect(nut('Đọc mã')).toBeUndefined()                                      // khung tiến độ thay nút (như trang trên máy)
    expect(nut('Đổi tên 1 file')!.disabled).toBe(true)
    const dung_ = nut('⏹ Dừng')!
    expect(w.findAllComponents(UTooltip).some(t => t.props('text') === 'Dừng đọc, giữ phần đã đọc')).toBe(true)   // gợi ý của nút ⏹ Dừng
    dung_.click()
    await cho(() => gia.huyViec.mock.calls.length === 1)
    expect(gia.huyViec).toHaveBeenCalledWith(9)
    w.unmount()
  })

  it('không phải quản trị viên: không có công tắc model OCR, không chọn được thư mục trên máy này', async () => {
    gia.tinhTrangMayTho.mockResolvedValue({ quan_tri: false, may: [], dich: null, cau: '' })
    const { w } = await dung()
    await flushPromises()
    expect(w.text()).not.toContain('Đối chiếu bằng model OCR')
    expect(oThuMuc()).toBeNull()
    expect(nut('Thư mục trên máy này')).toBeUndefined()
    expect(w.text()).toContain('Thí điểm. Đọc số phát hành trên bìa GCN')
    expect(w.text()).toContain('Máy thợ')
    expect(w.text()).toContain('Nối -GCN vào tên')
    w.unmount()
  })

  it('quản trị viên: máy thợ của người khác thì ẩn công tắc model OCR; Thư mục trên máy này → gõ đường dẫn, Đọc mã nhắm máy thợ của mình', async () => {
    gia.tinhTrangMayTho.mockResolvedValue({ quan_tri: true, may: [{ ...MAY_3, id: 8 }], dich: { ...MAY_3, id: 8, may_nay: true }, cau: '' })
    gia.xepDocMa.mockResolvedValue({ viec: viec('doi_ten_doc', 20, {}), daCo: false })
    const { w } = await dung()
    expect(w.text()).not.toContain('Đối chiếu bằng model OCR')                 // máy thợ 3 không phải của người này
    nut('Thư mục trên máy này')!.click()
    await cho(() => !!oThuMuc())
    expect(w.text()).toContain('9router trên máy này: sẵn sàng')
    expect(nut('Đọc mã')).toBeUndefined()                                      // chưa có thư mục: như trang trên máy, chưa có khối đọc mã
    go(oThuMuc()!, ' "D:\\Quét\\Thôn A" ')
    await cho(() => !!nut('Đọc mã'))
    expect(w.text()).toContain('Đối chiếu bằng model OCR')
    nut('Đọc mã')!.click()
    await cho(() => gia.xepDocMa.mock.calls.length === 1)
    expect(gia.xepDocMa.mock.calls[0]![1]).toEqual({ may_tho: 8, goc: '', thu_muc: '', duong_dan: 'D:\\Quét\\Thôn A' })
    w.unmount()
  })

  it('quản trị viên mở trang: mặc định ô Thư mục chứa PDF như trang trên máy; Chọn thư mục (hộp của app) điền ô, lần sau điền sẵn', async () => {
    gia.tinhTrangMayTho.mockResolvedValue({ quan_tri: true, may: [{ ...MAY_3, id: 8 }], dich: { ...MAY_3, id: 8, may_nay: true }, cau: '' })
    const goi: string[] = []
    _datInvoke(async (lenh: string) => { goi.push(lenh); return lenh === 'ten_may' ? 'MAY-A' : lenh === 'chon_thu_muc' ? 'E:\\Quet\\Lo 1' : null })
    const { w } = await dung(false)
    expect(w.text()).toContain('Thí điểm. Đọc số phát hành trên bìa GCN')
    expect(w.text()).not.toContain('Đổi tên ở máy thợ')
    expect(w.text()).not.toContain('Thư mục con')                              // ba ô máy thợ đã khai: chỉ sau khi bấm chuyển
    expect(nut('Thư mục máy thợ đã khai')).toBeDefined()
    await cho(() => !!nut('Chọn thư mục'))
    nut('Chọn thư mục')!.click()
    await cho(() => oThuMuc()!.value === 'E:\\Quet\\Lo 1')
    expect(goi).toContain('chon_thu_muc')
    await cho(() => !!nut('Đọc mã'))
    w.unmount()
    document.body.innerHTML = ''
    const lai = await dung(false)                                              // mở lại trang: điền sẵn thư mục lần trước
    expect(oThuMuc()!.value).toBe('E:\\Quet\\Lo 1')
    await cho(() => !!nut('Đọc mã'))
    lai.w.unmount()
  })
})
