// Kiểm trùng xuyên trang lúc nhập (components/chung/kiem-trung.ts + CanhBaoTrung.vue, 29/11/2026 — kế hoạch cải thiện CN-5): chưa đủ dạng
// thì không hỏi, giãn gõ, lượt mới hủy lượt cũ, tham số không đổi không hỏi lại, lỗi im lặng, dạng trả về → nhóm cảnh báo + chỗ mở bản kia.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import ui from '@nuxt/ui/vue-plugin'
import { type KhoiDong, type Trang, trangThai } from '../src/api/trang-thai'
import { trungTam } from '../src/api/trung-tam'
import CanhBaoTrung from '../src/components/chung/CanhBaoTrung.vue'
import { datNgonNgu } from '../src/ngon-ngu'
import { ariaCanhBao, GIAN_DAI_MS, GIAN_KIEM_MS, type KetQuaKiem, nhanCanhBao, nhomCanhBao, taoBoKiem, thamKiem } from '../src/components/chung/kiem-trung'

vi.mock('../src/api/trung-tam', async goc => {
  const m = await goc<typeof import('../src/api/trung-tam')>()
  return { ...m, trungTam: { ...m.trungTam, get: vi.fn(), post: vi.fn() } }
})

const trang = (ma: string, tieu_de: string): Trang => ({ ma, tieu_de, nhom: 'x', bieu_tuong: 'x', duong_dan: `/${ma}`, mac_dinh: false, can_dia_ban: true })
const DS_TRANG = [trang('tiep_nhan', 'Tiếp nhận hồ sơ'), trang('nhap_don', 'Nhập đơn đăng ký'), trang('ra_soat_ocr', 'Rà soát OCR'), trang('so_theo_doi', 'Sổ theo dõi')]
const RONG = ['tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi', 'da_lam'].map(ma => ({ ma, ds: [], con_nua: false }))
const KQ: KetQuaKiem = { nhom: [
  { ma: 'tiep_nhan', ds: [{ id: 7, ngay: '2026-11-20', nhan: 'CS 300012', phu: '20/11/2026 · Thôn Một', khop: ['ma'] }], con_nua: false },
  { ma: 'nhap_don', ds: [{ id: 9, nhan: 'Nguyễn Văn Đức', phu: 'CS 300012', khop: ['to_thua', 'cccd'] }], con_nua: true },
  { ma: 'ra_soat_ocr', ds: [], con_nua: false },
  { ma: 'da_lam', ds: [{ dong: 12, nhan: 'CS 300012', phu: 'Nguyễn Văn Đức · dòng 12', khop: ['ma'] }], con_nua: false },
] }

describe('thamKiem — chỉ hỏi khi ô đủ dạng', () => {
  it('ô rỗng / chưa đủ dạng: null', () => {
    expect(thamKiem({})).toBeNull()
    expect(thamKiem({ ma: '  ', to: '', thua: '', cccd: '' })).toBeNull()
    expect(thamKiem({ ma: 'CS 30' })).toBeNull()                    // dưới 5 chữ số
    expect(thamKiem({ to: '12' })).toBeNull()                       // thiếu thửa
    expect(thamKiem({ to: '12', thua: '4 5' })).toBeNull()
    expect(thamKiem({ cccd: '0012345678' })).toBeNull()             // 10 số
    expect(thamKiem({ cccd: '00123456789012' })).toBeNull()
  })
  it('đủ dạng: gộp khoảng trắng mã, tờ/thửa, CCCD bỏ khoảng trắng / chấm / gạch; bỏ qua bản đang mở khi id là số', () => {
    expect(thamKiem({ ma: ' cs   300012 ', boQuaTn: 7 })).toEqual({ ma: 'cs 300012', bo_qua_tn: 7 })
    expect(thamKiem({ to: ' 12 ', thua: '45a', boQuaDon: '9' })).toEqual({ to_thua: '12/45a', bo_qua_don: 9 })
    expect(thamKiem({ cccd: '001.234-567 890' })).toEqual({ cccd: '001234567890' })
    expect(thamKiem({ cccd: '123456789', boQuaDon: 'khach-1', boQuaTn: null })).toEqual({ cccd: '123456789' })
  })
})

describe('nhomCanhBao / nhanCanhBao — dạng trả về → cảnh báo', () => {
  it('chỉ nhóm có kết quả; dòng có trang + đủ khóa thì mở được bản kia; phụ kèm trùng gì; Đã làm không có trang mở', () => {
    const g = nhomCanhBao(KQ, DS_TRANG)
    expect(g.map(n => [n.ma, n.tieuDe, n.conNua])).toEqual([['tiep_nhan', 'Tiếp nhận hồ sơ', false], ['nhap_don', 'Nhập đơn đăng ký', true],
      ['da_lam', 'Danh sách đã làm', false]])
    expect(g[0]!.ds[0]).toEqual({ nhan: 'CS 300012', phu: '20/11/2026 · Thôn Một · trùng mã', to: { path: '/tiep_nhan', query: { ngay: '2026-11-20', mo: '7' } } })
    expect(g[1]!.ds[0]).toEqual({ nhan: 'Nguyễn Văn Đức', phu: 'CS 300012 · trùng tờ–thửa, CCCD', to: { path: '/nhap_don', query: { mo: '9' } } })
    expect(g[2]!.ds[0]).toEqual({ nhan: 'CS 300012', phu: 'Nguyễn Văn Đức · dòng 12 · trùng mã' })
    expect(nhanCanhBao(g)).toBe('Đã có ở 3 nơi khác')
    expect(nhanCanhBao(g.slice(0, 1))).toBe('Đã có ở Tiếp nhận hồ sơ')
    expect(ariaCanhBao(g)).toBe('Cảnh báo trùng — đã có ở 3 nơi khác, bấm xem 3 bản')
  })
  it('English: tên nhóm/khớp/nhãn/aria dịch đủ, nhóm lạ giữ mã máy chủ (#1046)', () => {
    datNgonNgu('en')
    try {
      const g = nhomCanhBao(KQ, DS_TRANG)
      expect(g.map(n => n.tieuDe)).toEqual(['Record intake', 'Registration entry', 'Completed list'])
      expect(g[1]!.ds[0]!.phu).toBe('CS 300012 · matches sheet–parcel, ID number')
      expect(nhanCanhBao(g)).toBe('Already in 3 other places')
      expect(nhanCanhBao(g.slice(0, 1))).toBe('Already in Record intake')
      expect(ariaCanhBao(g)).toBe('Duplicate warning — already in 3 other places, click to view 3 records')
      const la = nhomCanhBao({ nhom: [{ ma: 'nhom_la', ds: [{ nhan: 'X', phu: '', khop: ['khoa_la'] }], con_nua: false }] }, [])
      expect(la[0]!.tieuDe).toBe('nhom_la')
      expect(la[0]!.ds[0]!.phu).toBe('matches khoa_la')
    } finally { datNgonNgu('vi') }
  })
  it('không có gì / chưa có kết quả: rỗng; trang không có trong bản này: vẫn báo, không có chỗ mở', () => {
    expect(nhomCanhBao({ nhom: RONG }, DS_TRANG)).toEqual([])
    expect(nhomCanhBao(null, DS_TRANG)).toEqual([])
    expect(nhomCanhBao(KQ, DS_TRANG.filter(t => t.ma !== 'nhap_don'))[1]).toMatchObject({ tieuDe: 'Nhập đơn đăng ký', ds: [{ nhan: 'Nguyễn Văn Đức' }] })
    expect(nhomCanhBao(KQ, [])[0]!.ds[0]!.to).toBeUndefined()
  })
})

describe('taoBoKiem — giãn gõ, hủy lượt cũ, lỗi im lặng', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it('gõ liền: chỉ gọi một lần sau GIAN_KIEM_MS với giá trị cuối', async () => {
    const goi = vi.fn(async () => KQ)
    const bo = taoBoKiem(goi)
    bo.dat(3, { cccd: '00123456789' })                          // 11 số: chưa hỏi
    bo.dat(3, { cccd: '001234567890' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS - 1)
    expect(goi).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(goi).toHaveBeenCalledTimes(1)
    expect(goi.mock.calls[0]!.slice(0, 2)).toEqual([3, { cccd: '001234567890' }])
    expect(bo.tt.ketQua).toEqual(KQ)
  })

  it('không gọi khi ô rỗng / chưa đủ dạng / chưa có địa bàn; tham số không đổi thì không hỏi lại', async () => {
    const goi = vi.fn(async () => KQ)
    const bo = taoBoKiem(goi)
    bo.dat(3, { ma: '' })
    bo.dat(3, { to: '12' })
    bo.dat(null, { ma: 'CS 300012' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS * 2)
    expect(goi).not.toHaveBeenCalled()
    bo.dat(3, { ma: 'CS 300012' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    bo.dat(3, { ma: 'CS  300012 ' })                            // cùng tham số sau khi gộp khoảng trắng
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(goi).toHaveBeenCalledTimes(1)
    expect(bo.tt.ketQua).toEqual(KQ)
  })

  it('giá trị đổi: bỏ cảnh báo cũ ngay; lượt đang chờ bị hủy, kết quả về muộn không ghi đè', async () => {
    let tra!: (k: KetQuaKiem) => void
    const tin: AbortSignal[] = []
    const goi = vi.fn((_id: number, _t: unknown, huy: AbortSignal) => { tin.push(huy); return new Promise<KetQuaKiem>(r => { tra = r }) })
    const bo = taoBoKiem(goi)
    bo.dat(3, { ma: 'CS 300012' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    const traCu = tra
    bo.dat(3, { ma: 'CS 300013' })
    expect(tin[0]!.aborted).toBe(true)
    traCu(KQ)
    await vi.advanceTimersByTimeAsync(0)
    expect(bo.tt.ketQua).toBeNull()
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    tra({ nhom: RONG })
    await vi.advanceTimersByTimeAsync(0)
    expect(bo.tt.ketQua).toEqual({ nhom: RONG })
    bo.dat(3, { ma: '' })                                       // xóa ô: hết cảnh báo
    expect(bo.tt.ketQua).toBeNull()
  })

  it('CCCD 9 số / tờ hay thửa một chữ số (có thể đang gõ dở): chờ GIAN_DAI_MS; gõ tiếp đủ 12 số thì chỉ hỏi số 12 chữ số', async () => {
    const goi = vi.fn(async (_id: number, _t: unknown) => KQ)
    const bo = taoBoKiem(goi)
    bo.dat(3, { cccd: '001234567' })                            // 9 số: tiền tố của số CCCD đang gõ
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(goi).not.toHaveBeenCalled()
    bo.dat(3, { cccd: '0012345678' })
    bo.dat(3, { cccd: '001234567890' })
    await vi.advanceTimersByTimeAsync(GIAN_DAI_MS)
    expect(goi.mock.calls.map(c => c[1])).toEqual([{ cccd: '001234567890' }])
    bo.dat(3, { cccd: '123456789' })                            // CMND 9 số dừng gõ hẳn: vẫn hỏi, sau GIAN_DAI_MS
    await vi.advanceTimersByTimeAsync(GIAN_DAI_MS - 1)
    expect(goi).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(goi.mock.calls[1]![1]).toEqual({ cccd: '123456789' })
    bo.dat(3, { to: '12', thua: '4' })                          // đang gõ 12/45
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    bo.dat(3, { to: '12', thua: '45' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(goi.mock.calls.slice(2).map(c => c[1])).toEqual([{ to_thua: '12/45' }])
  })

  it('lỗi mạng / quá tải: không cảnh báo, không ném; dung() hủy lượt đang chờ', async () => {
    const goi = vi.fn(async () => { throw new Error('503') })
    const bo = taoBoKiem(goi)
    bo.dat(3, { ma: 'CS 300012' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(bo.tt.ketQua).toBeNull()
    bo.dat(3, { ma: 'CS 300099' })
    bo.dung()
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(goi).toHaveBeenCalledTimes(1)
  })
})

describe('CanhBaoTrung.vue', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    trangThai.khoiDong = { trang: DS_TRANG } as unknown as KhoiDong
  })
  afterEach(() => {
    vi.useRealTimers()
    trangThai.khoiDong = null
    vi.mocked(trungTam.post).mockReset()
  })

  it('ô đổi → POST đúng tuyến (khóa ở thân, không ở địa chỉ), có trùng thì hiện nút vàng; ô xóa thì nút mất', async () => {
    vi.mocked(trungTam.post).mockResolvedValue(KQ)
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)', component: { render: () => null } }] })
    const w = mount(CanhBaoTrung, { props: { diaBanId: 4, ma: 'CS 300012', boQuaTn: 2 }, global: { plugins: [router, ui] } })
    expect(w.find('.kt-canh-bao').exists()).toBe(false)
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    await nextTick()
    expect(vi.mocked(trungTam.post).mock.calls[0]!.slice(0, 2)).toEqual(['/api/v1/dia-ban/4/kiem-trung', { ma: 'CS 300012', bo_qua_tn: 2 }])
    expect(vi.mocked(trungTam.post).mock.calls[0]![2]!.huy).toBeInstanceOf(AbortSignal)
    expect(w.find('.kt-canh-bao').text()).toBe('Đã có ở 3 nơi khác')
    expect(w.find('.kt-canh-bao').attributes('aria-label')).toBe('Cảnh báo trùng — đã có ở 3 nơi khác, bấm xem 3 bản')
    await w.setProps({ ma: '' })
    expect(w.find('.kt-canh-bao').exists()).toBe(false)
    w.unmount()
  })

  it('CCCD: 9 số đang gõ không gọi; đủ 12 số gọi POST, số chỉ ở thân — không có trong đường dẫn, không gọi GET', async () => {
    vi.mocked(trungTam.post).mockResolvedValue({ nhom: RONG })
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)', component: { render: () => null } }] })
    const w = mount(CanhBaoTrung, { props: { diaBanId: 4, cccd: '001234567', boQuaDon: '9' }, global: { plugins: [router, ui] } })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(trungTam.post).not.toHaveBeenCalled()
    await w.setProps({ cccd: '001 234 567 890' })
    await vi.advanceTimersByTimeAsync(GIAN_KIEM_MS)
    expect(vi.mocked(trungTam.post).mock.calls.map(c => c.slice(0, 2))).toEqual([['/api/v1/dia-ban/4/kiem-trung', { cccd: '001234567890', bo_qua_don: 9 }]])
    expect(String(vi.mocked(trungTam.post).mock.calls[0]![0])).not.toContain('001234567890')
    expect(trungTam.get).not.toHaveBeenCalled()
    expect(w.find('.kt-canh-bao').exists()).toBe(false)           // không trùng: không hiện gì
    w.unmount()
  })
})
