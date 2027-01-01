// Việc tồn + máy thợ ở thanh bên, Báo khi xong (28/11/2026 — api/viec-ton.ts, api/bao-he-thong.ts, HuyHieuMuc.vue, MayThoDich.vue,
// ViecMayTho.vue): huy hiệu số (0 không hiện, quá 99 ghi 99+), chấm máy thợ xanh / xám + câu, nhịp đọc (mở, đổi địa bàn, 60 giây, sự kiện
// gom lại, tab ẩn thì thôi), lệnh bật máy thợ chỉ quản trị viên thấy, thông báo của trình duyệt (đã bật / từ chối / không hỗ trợ).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { defineComponent, effectScope, h, type Component } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import { baoHeThong, baoKhiXong, cauBaoHeThong, datBaoKhiXong, docBaoKhiXong, KHOA_BAO_KHI_XONG } from '../src/api/bao-he-thong'
import { trangThai } from '../src/api/trang-thai'
import { ngheSuKien, trungTam, type SuKien } from '../src/api/trung-tam'
import type { TrangThaiViec } from '../src/api/viec'
import { _datLaiViecTon, CACH_TOI_THIEU_MS, cauMayTho, CHO_SU_KIEN_MS, nhacMuc, NHIP_MS, soHuyHieu, useViecTon,
  viecTon, type ViecTon } from '../src/api/viec-ton'
import { chu } from '../src/ngon-ngu'
import { nguCanhWeb, web } from '../src/api/web'
import HuyHieuMuc from '../src/components/chung/HuyHieuMuc.vue'
import { dsViec } from '../src/components/may_tho/may-tho'
import MayThoDich from '../src/components/may_tho/MayThoDich.vue'
import ViecMayTho from '../src/components/may_tho/ViecMayTho.vue'

vi.mock('../src/api/trung-tam', async goc => {
  const m = await goc<typeof import('../src/api/trung-tam')>()
  return { ...m, ngheSuKien: vi.fn(() => () => {}), trungTam: { ...m.trungTam, get: vi.fn() } }
})
vi.mock('../src/components/may_tho/may-tho', async goc => ({ ...(await goc<object>()), dsViec: vi.fn(async () => []) }))
const doc = vi.mocked(trungTam.get)
const nghe = vi.mocked(ngheSuKien)

const DB = [{ id: 5, ma: 't/a', ten_tinh: 'T', ten_xa: 'A' }, { id: 6, ma: 't/b', ten_tinh: 'T', ten_xa: 'B' }]
const vt = (them: { song?: boolean; cho?: number; toi?: number; tiep_nhan?: number; chua_kiem?: number; bao_cao?: number } = {}): ViecTon => ({
  may_tho: { song: them.song ?? true, nghe_luc: '2026-11-28T08:00:00+07:00' },
  viec: { cho: them.cho ?? 0, dang_lam: 0, cua_toi: Array.from({ length: them.toi ?? 0 }, (_, i) => ({ id: i + 1, loai: 'ocr', trang_thai: 'cho', tien_do: 0 })) },
  ton: { tiep_nhan: them.tiep_nhan ?? 0, tiep_nhan_tong: 9, so_ngay: 3, chua_kiem: them.chua_kiem ?? 0, bao_cao: them.bao_cao ?? 0 },
})
const global = { plugins: [ui] }
const trong = (c: Component, props: Record<string, unknown>, khe?: () => unknown) =>
  mount(defineComponent({ render: () => h(TooltipProvider, null, () => h(c, props, khe)) }), { global, attachTo: document.body })

afterEach(() => {
  _datLaiViecTon()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  doc.mockReset()
  nghe.mockClear()
  localStorage.clear()
  docBaoKhiXong()
  document.body.innerHTML = ''
})
enableAutoUnmount(afterEach)

describe('huy hiệu và câu của từng mục', () => {
  it('số 0 / chưa biết không hiện, quá 99 ghi 99+', () => {
    expect([0, null, undefined, -1].map(soHuyHieu)).toEqual(['', '', '', ''])
    expect([1, 99, 100, 1234].map(soHuyHieu)).toEqual(['1', '99', '99+', '99+'])
  })

  it('máy thợ: đang tắt / đang chạy kèm số việc chờ và việc của tôi', () => {
    expect(cauMayTho(null)).toBe('')
    expect(cauMayTho(vt({ song: false, cho: 3 }))).toBe('Máy thợ đang tắt — việc OCR sẽ chờ')
    expect(cauMayTho(vt())).toBe('Máy thợ đang chạy')
    expect(cauMayTho(vt({ cho: 2, toi: 1 }))).toBe('Máy thợ đang chạy · 2 việc chờ · 1 việc của bạn')
    expect(nhacMuc('luong_ocr', vt({ song: false }))).toEqual({ so: '', cham: 'tat', cau: chu('vt.may_tho_tat') })
    expect(nhacMuc('luong_ocr', vt({ cho: 2 }))).toEqual({ so: '', cham: 'song', cau: 'Máy thợ đang chạy · 2 việc chờ' })
  })

  it('"N việc của bạn" đếm theo so_cua_toi của máy chủ, không theo độ dài danh sách đã cắt còn 5 việc', () => {
    const nhieu = vt({ cho: 7, toi: 5 })
    expect(cauMayTho({ ...nhieu, viec: { ...nhieu.viec, so_cua_toi: 7 } })).toBe('Máy thợ đang chạy · 7 việc chờ · 7 việc của bạn')
    expect(cauMayTho({ ...nhieu, viec: { ...nhieu.viec, so_cua_toi: 0 } })).toBe('Máy thợ đang chạy · 7 việc chờ')
    expect(cauMayTho(nhieu)).toBe('Máy thợ đang chạy · 7 việc chờ · 5 việc của bạn')      // máy chủ bản cũ chưa trả số: theo danh sách
  })

  it('việc ảnh chờ máy thợ (anh_cho) ghi thêm vào câu, cả khi máy thợ đang tắt', () => {
    const v = vt({ cho: 2 })
    expect(cauMayTho({ ...v, viec: { ...v.viec, anh_cho: 4 } })).toBe('Máy thợ đang chạy · 2 việc chờ · 4 việc ảnh chờ')
    const tat = vt({ song: false })
    expect(cauMayTho({ ...tat, viec: { ...tat.viec, anh_cho: 3 } })).toBe(`${chu('vt.may_tho_tat')} · 3 việc ảnh chờ`)
    expect(cauMayTho({ ...v, viec: { ...v.viec, anh_cho: 0 } })).toBe('Máy thợ đang chạy · 2 việc chờ')
  })

  it('Tiếp nhận: hồ sơ tồn quá hạn kèm tổng chưa chuyển; Rà soát OCR: huy hiệu chỉ là báo cáo chờ bàn giao, dòng chưa kiểm chỉ ở câu', () => {
    expect(nhacMuc('tiep_nhan', vt())).toBeNull()
    expect(nhacMuc('tiep_nhan', vt({ tiep_nhan: 4 }))).toEqual({ so: '4', cham: '', cau: '4 hồ sơ chưa chuyển quá 3 ngày (tổng 9 chưa chuyển)' })
    expect(nhacMuc('ra_soat_ocr', vt())).toBeNull()
    expect(nhacMuc('ra_soat_ocr', vt({ chua_kiem: 1240, bao_cao: 2 }))).toEqual({ so: '2', cham: '', cau: '1.240 dòng chưa kiểm · 2 báo cáo chờ bàn giao' })
    expect(nhacMuc('ra_soat_ocr', vt({ chua_kiem: 1240 }))).toEqual({ so: '', cham: '', cau: '1.240 dòng chưa kiểm' })   // không huy hiệu, chỉ có câu
    expect(nhacMuc('ra_soat_ocr', vt({ bao_cao: 2 }))).toEqual({ so: '2', cham: '', cau: '2 báo cáo chờ bàn giao' })
    expect(nhacMuc('ban_do', vt({ tiep_nhan: 4, chua_kiem: 5 }))).toBeNull()
    expect(nhacMuc('tiep_nhan', null)).toBeNull()
  })

  it('HuyHieuMuc ở dải thu gọn: không nhắc thì chỉ còn biểu tượng; có số thì hiện số; chấm máy thợ xanh / xám', () => {
    const chip = (nhac: unknown) => trong(HuyHieuMuc, { nhac }, () => h('i', { class: 'bieu-tuong' }))
    let w = chip(null)
    expect(w.find('.bieu-tuong').exists()).toBe(true)
    expect(w.find('[data-slot="base"]').exists()).toBe(false)
    w = chip(nhacMuc('ra_soat_ocr', vt({ chua_kiem: 5000 })))          // chỉ có dòng chưa kiểm: không huy hiệu, không chấm
    expect(w.find('[data-slot="base"]').exists()).toBe(false)
    w = chip(nhacMuc('ra_soat_ocr', vt({ chua_kiem: 5000, bao_cao: 3 })))
    expect(w.find('[data-slot="base"]').text()).toBe('3')
    w = chip(nhacMuc('tiep_nhan', vt({ tiep_nhan: 250 })))
    expect(w.find('[data-slot="base"]').text()).toBe('99+')
    w = chip(nhacMuc('luong_ocr', vt()))
    expect(w.find('[data-slot="base"]').text()).toBe('')
    expect(w.find('[data-slot="base"]').classes()).toContain('bg-success')
    w = chip(nhacMuc('luong_ocr', vt({ song: false })))
    expect(w.find('[data-slot="base"]').classes()).toContain('bg-[var(--gtdd-chu-mo)]')
    expect(w.find('[data-slot="base"]').classes()).not.toContain('bg-success')
    expect(w.find('[data-slot="base"]').classes()).not.toContain('bg-inverted')
  })

  it('HuyHieuMuc khi thanh bên mở: huy hiệu / chấm đứng riêng có aria-label đọc được; không nhắc thì không vẽ gì', () => {
    let w = trong(HuyHieuMuc, { roi: true, nhac: nhacMuc('ra_soat_ocr', vt({ chua_kiem: 7, bao_cao: 1 })) })
    expect(w.find('[role="img"]').attributes('aria-label')).toBe('7 dòng chưa kiểm · 1 báo cáo chờ bàn giao')
    expect(w.find('[role="img"]').text()).toBe('1')
    w = trong(HuyHieuMuc, { roi: true, nhac: nhacMuc('ra_soat_ocr', vt({ chua_kiem: 7 })) })
    expect(w.find('[role="img"]').exists()).toBe(false)
    w = trong(HuyHieuMuc, { roi: true, nhac: nhacMuc('luong_ocr', vt({ song: false })) })
    expect(w.find('[role="img"]').attributes('aria-label')).toBe(chu('vt.may_tho_tat'))
    w = trong(HuyHieuMuc, { roi: true, nhac: null })
    expect(w.find('[role="img"]').exists()).toBe(false)
  })
})

describe('nhịp đọc việc tồn', () => {
  const troi = (ms: number) => vi.advanceTimersByTimeAsync(ms)
  const duong = () => doc.mock.calls.map(c => c[0])
  function an(co: boolean) {
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(co)
    document.dispatchEvent(new Event('visibilitychange'))
  }
  const suKien = (them: Partial<SuKien>) => (nghe.mock.calls[0]![1])({ id: 1, loai: 'sua', doi_tuong: 'tn_ho_so', doi_tuong_id: '1', dia_ban_id: 5,
    du_lieu: {}, ...them })
  let pham_vi: ReturnType<typeof effectScope>

  beforeEach(() => {
    vi.useFakeTimers()
    web.dsDiaBan = DB
    trangThai.nguCanh = nguCanhWeb(DB[0]!)
    doc.mockImplementation(async () => vt({ tiep_nhan: 2 }) as never)
    pham_vi = effectScope()
    pham_vi.run(() => useViecTon())
  })
  afterEach(() => pham_vi.stop())

  it('đọc lúc mở, mỗi 60 giây và khi đổi địa bàn; tab ẩn thì không gọi, hiện lại mà số đã cũ thì đọc ngay', async () => {
    await troi(0)
    expect(duong()).toEqual(['/api/v1/dia-ban/5/viec-ton'])
    expect(doc.mock.calls[0]![2]).toEqual({ thuLai: false })   // vòng hỏi theo nhịp: lớp gọi không tự thử lại
    expect(viecTon.dl?.ton.tiep_nhan).toBe(2)
    await troi(NHIP_MS)
    expect(duong().length).toBe(2)
    an(true)
    await troi(NHIP_MS * 3)
    expect(duong().length).toBe(2)
    an(false)
    await troi(0)
    expect(duong().length).toBe(3)
    trangThai.nguCanh = nguCanhWeb(DB[1]!)
    await troi(0)
    expect(duong().at(-1)).toBe('/api/v1/dia-ban/6/viec-ton')
    pham_vi.stop()                                           // thanh bên gỡ: thôi đọc
    await troi(NHIP_MS * 3)
    expect(duong().length).toBe(4)
    expect(viecTon.dl).toBeNull()
  })

  it('sự kiện của địa bàn: gom lại, cách lượt đọc trước ít nhất 10 giây; tiến độ nhích / việc nền / địa bàn khác thì bỏ qua', async () => {
    await troi(0)
    suKien({})
    suKien({ doi_tuong: 'ban_giao' })                         // cùng đợt: một lượt đọc
    await troi(CACH_TOI_THIEU_MS - 1)
    expect(duong().length).toBe(1)
    await troi(1)
    expect(duong().length).toBe(2)
    await troi(30_000)                                        // lượt đọc trước đã lâu: chỉ chờ gom 2 giây
    suKien({ doi_tuong: 'viec', du_lieu: { loai: 'ocr', trang_thai: 'xong', tien_do: 100 } })
    await troi(CHO_SU_KIEN_MS)
    expect(duong().length).toBe(3)
    suKien({ doi_tuong: 'viec', du_lieu: { loai: 'ocr', trang_thai: 'dang_lam', tien_do: 30 } })
    suKien({ doi_tuong: 'viec', du_lieu: { loai: 'cap_nhat_so', trang_thai: 'xong', tien_do: 100 } })
    suKien({ dia_ban_id: 6 })
    suKien({ doi_tuong: 'thon' })
    await troi(CACH_TOI_THIEU_MS)
    expect(duong().length).toBe(3)
  })

  it('mất mạng: giữ số cũ, lượt sau đọc lại', async () => {
    await troi(0)
    doc.mockRejectedValueOnce(new Error('mất mạng'))
    await troi(NHIP_MS)
    expect(viecTon.dl?.ton.tiep_nhan).toBe(2)
    doc.mockImplementation(async () => vt({ tiep_nhan: 7 }) as never)
    await troi(NHIP_MS)
    expect(viecTon.dl?.ton.tiep_nhan).toBe(7)
    doc.mockImplementation(async () => ({}) as never)          // trả lời không đúng khuôn (máy chủ bản khác): không có số, không vỡ
    await troi(NHIP_MS)
    expect(viecTon.dl).toBeNull()
  })
})

describe('lệnh bật máy thợ chỉ quản trị viên thấy', () => {
  const LENH = 'Bạn chưa có máy thợ nào đang chạy — mở PowerShell ở thư mục dự án trên máy này, chạy python -X utf8 -m trung_tam.tho …'

  it('quản trị viên chưa có máy thợ: khung vàng kèm lệnh', () => {
    viecTon.dl = vt({ song: false })
    const w = trong(MayThoDich, { tt: { quan_tri: true, may: [], dich: null, cau: LENH }, tenMay: '' })
    expect(w.text()).toContain('trung_tam.tho')
    expect(w.text()).not.toContain(chu('vt.may_tho_tat_nho'))
  })

  it('người thường: máy thợ tắt thì một câu ngắn, không bao giờ có lệnh; máy thợ đang chạy / chưa biết thì không ghi gì', () => {
    const tt = { quan_tri: false, may: [], dich: null, cau: LENH }       // máy chủ trả cau rỗng cho người thường — có cũng không hiện
    viecTon.dl = vt({ song: false })
    let w = trong(MayThoDich, { tt, tenMay: '' })
    expect(w.text()).toBe('Máy thợ đang tắt — nhờ quản trị viên bật')
    viecTon.dl = vt()
    w = trong(MayThoDich, { tt, tenMay: '' })
    expect(w.text()).toBe('')
    viecTon.dl = null
    w = trong(MayThoDich, { tt, tenMay: '' })
    expect(w.text()).toBe('')
  })
})

describe('Báo khi xong — thông báo của trình duyệt', () => {
  const tt = (them: Partial<TrangThaiViec> = {}): TrangThaiViec => ({ dang_chay: false, nhan: 'OCR Bước 4 — Thôn A', ma_viec: 'tt:9', da_chay: '',
    ket_qua: 'xong', so_viec_xong: 0, bat_dau_luc: '', ket_thuc_luc: '', loai: 'ocr', du_lieu: {}, tong_dong: 0, dau_vet: '', ...them })
  /** Notification giả: `quyen` lúc đầu, `traLoi` là quyền sau khi người dùng trả lời hộp hỏi. */
  function gia(quyen: NotificationPermission, traLoi: NotificationPermission = quyen) {
    const da: { tieuDe: string; tc: NotificationOptions }[] = []
    class N {
      static permission = quyen
      static requestPermission = vi.fn(async () => { N.permission = traLoi; return traLoi })
      constructor(tieuDe: string, tc: NotificationOptions) { da.push({ tieuDe, tc }) }
    }
    vi.stubGlobal('Notification', N)
    docBaoKhiXong()
    return { da, N }
  }
  const tabAn = (co: boolean) => vi.spyOn(document, 'hidden', 'get').mockReturnValue(co)
  const congTac = () => document.body.querySelector('[role="switch"]')

  it('câu thông báo: nhãn việc + kết quả, không dữ liệu hồ sơ; việc Đổi tên bỏ đường dẫn thư mục', () => {
    expect(cauBaoHeThong(tt())).toBe('OCR Bước 4 — Thôn A đã xong')
    expect(cauBaoHeThong(tt({ ket_qua: 'loi' }))).toBe('OCR Bước 4 — Thôn A lỗi')
    expect(cauBaoHeThong(tt({ ket_qua: 'dung' }))).toBe('OCR Bước 4 — Thôn A đã dừng')
    expect(cauBaoHeThong(tt({ loai: 'doi_ten_doc', nhan: 'Đọc mã GCN — D:\\Quét\\Thôn A' }))).toBe('Đọc mã GCN đã xong')
    expect(cauBaoHeThong(tt({ dang_chay: true, ket_qua: null }))).toBe('')
  })

  it('không hỗ trợ: không có công tắc, bật / báo đều lặng lẽ không làm gì', async () => {
    vi.stubGlobal('Notification', undefined)
    docBaoKhiXong()
    expect(baoKhiXong).toEqual({ coThe: false, bat: false })
    await datBaoKhiXong(true)
    tabAn(true)
    expect([baoKhiXong.bat, baoHeThong(tt())]).toEqual([false, false])
    trong(ViecMayTho, { diaBanId: 5, loai: ['ocr'] })
    await flushPromises()
    expect(vi.mocked(dsViec)).toHaveBeenCalled()
    expect(congTac()).toBeNull()
  })

  it('chỉ xin quyền khi người dùng bật; cho phép → nhớ lựa chọn, báo khi tab đang ẩn', async () => {
    const { da, N } = gia('default', 'granted')
    expect(baoKhiXong).toEqual({ coThe: true, bat: false })
    tabAn(true)
    expect(baoHeThong(tt())).toBe(false)                       // chưa bật: không báo, không xin quyền
    expect(N.requestPermission).not.toHaveBeenCalled()
    trong(ViecMayTho, { diaBanId: 5, loai: ['ocr'] })
    await flushPromises()
    expect(congTac()!.getAttribute('aria-checked')).toBe('false')
    ;(congTac() as HTMLElement).click()                        // công tắc Báo khi xong
    await vi.waitFor(() => expect(baoKhiXong.bat).toBe(true))
    expect(N.requestPermission).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(KHOA_BAO_KHI_XONG)).toBe('1')
    expect(congTac()!.getAttribute('aria-checked')).toBe('true')
    tabAn(false)
    expect(baoHeThong(tt())).toBe(false)                       // đang ở chính tab này: đã có thông báo nổi trong trang
    tabAn(true)
    expect(baoHeThong(tt({ ket_qua: 'loi' }))).toBe(true)
    expect(da).toEqual([{ tieuDe: 'Bá Nin', tc: { body: 'OCR Bước 4 — Thôn A lỗi', tag: 'tt:9', icon: 'favicon.svg' } }])
    await datBaoKhiXong(false)                                 // tắt: thôi báo, lần mở sau vẫn tắt
    expect(baoHeThong(tt())).toBe(false)
    expect(localStorage.getItem(KHOA_BAO_KHI_XONG)).toBe('0')
    docBaoKhiXong()
    expect(baoKhiXong).toEqual({ coThe: true, bat: false })
  })

  it('đã cho phép và đã bật từ lần trước: mở lại vẫn bật, không hỏi lại', () => {
    localStorage.setItem(KHOA_BAO_KHI_XONG, '1')
    const { N } = gia('granted')
    expect(baoKhiXong).toEqual({ coThe: true, bat: true })
    expect(N.requestPermission).not.toHaveBeenCalled()
  })

  it('người dùng từ chối: không bật, công tắc ẩn đi, không báo lỗi; trình duyệt không cho tạo thông báo thì bỏ qua', async () => {
    const { da } = gia('default', 'denied')
    await datBaoKhiXong(true)
    expect(baoKhiXong).toEqual({ coThe: false, bat: false })
    expect(localStorage.getItem(KHOA_BAO_KHI_XONG)).toBe('0')
    tabAn(true)
    expect(baoHeThong(tt())).toBe(false)
    expect(da).toEqual([])
    localStorage.setItem(KHOA_BAO_KHI_XONG, '1')               // webview: có quyền nhưng tạo thông báo ném lỗi
    class Hong { static permission = 'granted'; constructor() { throw new TypeError('Illegal constructor') } }
    vi.stubGlobal('Notification', Hong)
    docBaoKhiXong()
    expect(baoHeThong(tt())).toBe(false)
  })
})
