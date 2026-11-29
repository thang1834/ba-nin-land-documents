// Phần tách khỏi TiepNhanTrungTam.vue / DonTrungTam.vue 29/11/2026 (UX-5): lời gọi máy chủ của Tiếp nhận (tiep_nhan/api-tiep-nhan.ts —
// đường + thân đúng như trang gửi trước đây), ảnh trang (tiep_nhan/anh-trang.ts), hộp Ghép điện thoại chung (chung/HopGhepDienThoai.vue).
// Máy chủ giả (trungTam giả), dữ liệu giả.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { nextTick } from 'vue'
import ui from '@nuxt/ui/vue-plugin'

const tt = vi.hoisted(() => ({
  get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), blob: vi.fn(), guiForm: vi.fn(),
}))
const layPhien = vi.hoisted(() => vi.fn())
vi.mock('../src/api/trung-tam', async goc => ({ ...(await goc<object>()), trungTam: tt, layPhien }))
import { apiTiepNhan as api } from '../src/components/tiep_nhan/api-tiep-nhan'
import { useAnhTrang } from '../src/components/tiep_nhan/anh-trang'
import HopGhepDienThoai from '../src/components/chung/HopGhepDienThoai.vue'
import type { HoSoTt, TrangTt } from '../src/components/tiep_nhan/trung-tam'

const HS = { id: 5, rev: 3 } as HoSoTt
const TR = { id: 9, loai: 'GCN', stt: 1, xoay: 0, goc: null } as unknown as TrangTt
beforeEach(() => { for (const f of Object.values(tt)) f.mockReset().mockResolvedValue({}); layPhien.mockReset() })

describe('apiTiepNhan — đường và thân như trang gửi trước đây', () => {
  it('đọc', async () => {
    await api.ds(2, 'hom-nay', undefined)
    expect(tt.get).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan', { ngay: 'hom-nay', nguoi: undefined })
    await api.tim(2, 'AB 1', '7')
    expect(tt.get).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan/tim', { tu: 'AB 1', nguoi: '7' })
    await api.anh(HS, TR, true)
    expect(tt.blob).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9/anh?canh=1600&nan=false&v=0')
  })
  it('ghi hồ sơ / trang', async () => {
    await api.luuMa(HS, 'AB 00305474')
    expect(tt.put).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/ma', { ma: 'AB 00305474', rev: 3, boi: 'tay' })
    await api.xoay(HS, TR, -90)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9/xoay', { do: -90, rev: 3 })
    await api.suaTrang(HS, TR, 'len')
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9/sua', { viec: 'len', rev: 3 })
    await api.doiNhom(HS)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/doi-nhom', { rev: 3 })
    await api.docVung(HS, TR, [1, 2, 3, 4])
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9/doc-vung', { vung: [1, 2, 3, 4] })
    await api.nan(HS, TR, null)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9/nan', { goc: null, rev: 3 })
    const form = new FormData()
    await api.guiTrang(HS, form)
    expect(tt.guiForm).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang', form)
    await api.huy(HS)
    expect(tt.del).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5')
    await api.xoaTrang(HS, TR)
    expect(tt.del).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/trang/9')
    await api.thuHoi(HS)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/tiep-nhan/5/thu-hoi', { rev: 3 })
  })
  it('ghi theo địa bàn: dọn ảnh, chuyển (lọc người → số), hồ sơ mới, chụp tripod', async () => {
    await api.donAnh(2)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan/don-anh', {})
    await api.chuyen(2, '2026-11-29', true, undefined)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan/chuyen', { ngay: '2026-11-29', ca_chua_kiem: true })
    await api.chuyen(2, '2026-11-29', false, '7')
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan/chuyen', { ngay: '2026-11-29', ca_chua_kiem: false, nguoi: 7 })
    await api.taoHoSo(2, 'Thôn 1')
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tiep-nhan', { thon: 'Thôn 1' })
    await api.chupTripod(2, HS, 'GT', 9)
    expect(tt.post).toHaveBeenLastCalledWith('/api/v1/dia-ban/2/tripod/chup', { kieu: 'ho_so', ho_so_id: 5, loai: 'GT', thay: 9 })
  })
})

describe('useAnhTrang', () => {
  it('tải một lần mỗi khóa ảnh, đo cỡ; lỗi → baoLoi; thuHet thu mọi URL', async () => {
    let so = 0
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:${++so}`)
    const thu = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    tt.blob.mockResolvedValue(new Blob(['x']))
    const baoLoi = vi.fn()
    const a = useAnhTrang(() => HS, baoLoi, async () => [800, 600])
    await Promise.all([a.taiAnh(TR), a.taiAnh(TR)])                  // bấm hai lần khi đang tải: một lời gọi
    expect(tt.blob).toHaveBeenCalledTimes(1)
    expect(Object.values(a.anh.value)).toEqual(['blob:1'])
    expect(Object.values(a.coAnh.value)).toEqual([[800, 600]])
    tt.blob.mockRejectedValueOnce(new Error('mất mạng'))
    await a.taiAnh(TR, true)
    expect(baoLoi).toHaveBeenCalledTimes(1)
    a.thuHet()
    expect(thu).toHaveBeenCalledWith('blob:1')
    vi.restoreAllMocks()
  })
  it('chưa chọn hồ sơ: không tải', async () => {
    await useAnhTrang(() => null, vi.fn()).taiAnh(TR)
    expect(tt.blob).not.toHaveBeenCalled()
  })
  it('gỡ trang lúc đang tải dở: ảnh về sau bị bỏ, URL thu ngay; lỗi về sau không báo; sau gỡ không tải nữa', async () => {
    let so = 0
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:${++so}`)
    const thu = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    let doXong!: (c: [number, number]) => void
    tt.blob.mockResolvedValue(new Blob(['x']))
    const baoLoi = vi.fn()
    const a = useAnhTrang(() => HS, baoLoi, () => new Promise(r => { doXong = r }))
    const dang = a.taiAnh(TR)                                          // đang đo cỡ (đã có URL blob:1)
    await vi.waitFor(() => expect(so).toBe(1))
    a.thuHet()
    doXong([800, 600])
    await dang
    expect(thu).toHaveBeenCalledWith('blob:1')
    expect(a.anh.value).toEqual({})
    let loiXong!: (e: unknown) => void
    const b = useAnhTrang(() => HS, baoLoi)
    tt.blob.mockReturnValueOnce(new Promise((_, r) => { loiXong = r }))
    const dangB = b.taiAnh(TR)
    b.thuHet()
    loiXong(new Error('mất mạng'))
    await dangB
    expect(baoLoi).not.toHaveBeenCalled()
    tt.blob.mockClear()
    await a.taiAnh({ ...TR, id: 10 } as TrangTt)
    expect(tt.blob).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })
})

describe('HopGhepDienThoai', () => {
  let w: VueWrapper | null = null
  afterEach(() => { w?.unmount(); w = null; vi.useRealTimers(); document.body.innerHTML = '' })
  function dung(p: { trang: 'chup' | 'ho_so'; tieuDe: string; cau?: string; demNguoc?: boolean }) {
    w = mount(HopGhepDienThoai, { props: { diaBan: 2, ...p }, global: { plugins: [ui] }, attachTo: document.body })
    return w.vm as unknown as { mo: () => Promise<void> }
  }
  it('Nhập đơn (trang chup): gửi đúng thân, hiện mã + câu, Xong đóng', async () => {
    layPhien.mockResolvedValue({ may_chu: 'https://may.test' })
    tt.post.mockResolvedValue({ ma: 'x', het_han_luc: '', giay: 600, qr: 'data:image/png;base64,AA' })
    const hop = dung({ trang: 'chup', tieuDe: 'Ghép điện thoại với máy chủ trung tâm', cau: 'Quét mã để chụp CCCD và ký.' })
    await hop.mo()
    await flushPromises()
    expect(tt.post).toHaveBeenCalledWith('/api/v1/ma-ghep', { dia_ban_id: 2, goc: 'https://may.test', trang: 'chup' })
    expect(document.body.textContent).toContain('Ghép điện thoại với máy chủ trung tâm')
    expect(document.body.textContent).toContain('Quét mã để chụp CCCD và ký.')
    expect(document.body.textContent).not.toContain('Tạo mã mới')
    expect(document.querySelector('img[alt="Mã QR ghép nối"]')).not.toBeNull()
  })
  it('Tiếp nhận (dem-nguoc): đếm giờ, hết hạn ẩn mã + báo; lỗi máy chủ phát loi', async () => {
    vi.useFakeTimers()
    layPhien.mockResolvedValue(null)
    tt.post.mockResolvedValue({ ma: 'x', het_han_luc: '', giay: 2, qr: 'data:image/png;base64,AA', lien_ket: 'https://may.test/g' })
    const hop = dung({ trang: 'ho_so', tieuDe: 'Ghép điện thoại', demNguoc: true })
    await hop.mo()
    await flushPromises()
    expect(tt.post).toHaveBeenCalledWith('/api/v1/ma-ghep', { dia_ban_id: 2, goc: undefined, trang: 'ho_so' })
    expect(document.body.textContent).toContain('còn 0:02')
    expect(document.body.textContent).toContain('Chép liên kết')
    await vi.advanceTimersByTimeAsync(2000)
    await nextTick()
    expect(document.body.textContent).toContain('Mã đã hết hạn — tạo mã mới.')
    expect(document.querySelector('img[alt="Mã QR ghép nối"]')).toBeNull()
    const loi = new Error('hết phiên')
    tt.post.mockRejectedValueOnce(loi)
    await hop.mo()
    expect(w!.emitted('loi')?.[0]).toEqual([loi])
  })
})
