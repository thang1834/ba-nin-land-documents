// Lỗi không nơi nào bắt (src/api/loi-chua-bat.ts): thành một thông báo lỗi có nút Chép lỗi, chống lặp, bỏ qua lỗi hủy / 401 / tải chunk.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _quenLoiVuaBao, baoLoiChuaBat, CACH_LAP_MS, CAU_LOI_LA, ganBatLoi } from '../src/api/loi-chua-bat'
import { ganToast } from '../src/api/thong-bao'
import { chu } from '../src/ngon-ngu'

interface Bao { id?: string; title?: string; icon?: string; duration?: number; actions?: { label: string; onClick: () => void }[] }
const bao: Bao[] = []
ganToast({ add: t => bao.push(t as Bao) })

beforeEach(() => {
  bao.length = 0
  _quenLoiVuaBao()
})

describe('lỗi chưa ai bắt', () => {
  it('lỗi gọi máy chủ: hiện nguyên câu của lỗi; 409 / 423 là cảnh báo', () => {
    expect(baoLoiChuaBat(new LoiApi(500, 'loi_chuong_trinh', 'Máy chủ gặp lỗi không lường trước — mã lỗi ABC234'))).toBe(true)
    expect(baoLoiChuaBat(new LoiApi(409, 'du_lieu_doi', 'Dòng này vừa được người khác sửa.'))).toBe(true)
    expect(bao.map(b => [b.title, b.icon, b.duration, b.actions?.map(a => a.label)])).toEqual([
      ['Máy chủ gặp lỗi không lường trước — mã lỗi ABC234', 'material-symbols-light:error-outline', 0, ['Chép lỗi']],
      ['Dòng này vừa được người khác sửa.', 'material-symbols-light:warning-outline', 8000, undefined],
    ])
    expect(bao[0]!.id).toBe('loi:Máy chủ gặp lỗi không lường trước — mã lỗi ABC234')   // cùng câu đang mở thì không mở thêm thông báo
  })

  it('lỗi khác: câu chung không lộ chữ kỹ thuật; nút Chép lỗi chép kèm chi tiết để gửi quản trị viên', () => {
    const chep = vi.fn(async (_noiDung: string) => {})
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
    expect(baoLoiChuaBat(new TypeError("Cannot read properties of undefined (reading 'dong')"))).toBe(true)
    expect(bao.length).toBe(1)
    expect([bao[0]!.title, bao[0]!.id, bao[0]!.duration]).toEqual([chu(CAU_LOI_LA), 'loi_la', 0])
    bao[0]!.actions!.find(a => a.label === 'Chép lỗi')!.onClick()
    const da = String(chep.mock.calls[0]![0])
    expect(da.startsWith(`${chu(CAU_LOI_LA)}\nTypeError: Cannot read properties of undefined (reading 'dong')`)).toBe(true)
    expect(da).toContain('loi-chua-bat.test')                                         // kèm nơi phát sinh (stack)
    expect(baoLoiChuaBat('chuỗi bị ném')).toBe(true)                                   // thứ bị ném không phải Error
    expect(bao[1]!.title).toBe(chu(CAU_LOI_LA))
  })

  it('chống lặp: cùng một lỗi trong CACH_LAP_MS chỉ báo một lần, lỗi khác vẫn báo, quá hạn thì báo lại', () => {
    const e = () => new Error('hỏng')
    expect(baoLoiChuaBat(e(), 1000)).toBe(true)
    expect(baoLoiChuaBat(e(), 1000 + CACH_LAP_MS - 1)).toBe(false)
    expect(baoLoiChuaBat(new Error('hỏng kiểu khác'), 1001)).toBe(true)
    expect(baoLoiChuaBat(new LoiApi(0, 'mat_ket_noi_trung_tam', 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'), 1002)).toBe(true)
    expect(baoLoiChuaBat(new LoiApi(0, 'mat_ket_noi_trung_tam', 'Không kết nối được máy chủ — kiểm mạng rồi thử lại.'), 1003)).toBe(false)
    expect(baoLoiChuaBat(e(), 1000 + CACH_LAP_MS)).toBe(true)
    expect(bao.length).toBe(4)
  })

  it('không báo: yêu cầu bị hủy, 401 (đã về màn đăng nhập), lỗi tải chunk (trang tự tải lại)', () => {
    const huy = new AbortController()
    huy.abort()
    for (const e of [huy.signal.reason, new DOMException('The user aborted a request.', 'AbortError'),
      new LoiApi(401, 'chua_dang_nhap', 'Chưa đăng nhập hoặc hết phiên — vào trang Cài đặt, bấm Đăng nhập lại.'),
      new TypeError('Failed to fetch dynamically imported module: https://banin.id.vn/lam-viec/assets/nhap_don-Bf2BYwY1.js')])
      expect(baoLoiChuaBat(e)).toBe(false)
    expect(bao).toEqual([])
  })

  it('gắn vào app và cửa sổ: lỗi trong component và lời hứa bị từ chối không ai nhận đều thành thông báo, vẫn ra console', () => {
    const app = { config: {} as { errorHandler?: (e: unknown, vm: null, noi: string) => void } }
    const nghe: Record<string, (ev: unknown) => void> = {}
    const w = { addEventListener: (ten: string, f: (ev: unknown) => void) => { nghe[ten] = f } }
    const inRa = vi.spyOn(console, 'error').mockImplementation(() => {})
    ganBatLoi(app as never, w as never)
    const loiVe = new Error('vẽ hỏng')
    app.config.errorHandler!(loiVe, null, 'render function')
    expect(inRa).toHaveBeenCalledWith(loiVe)
    nghe.unhandledrejection!({ reason: new LoiApi(403, 'khong_du_quyen', 'Bạn không có quyền với địa bàn này — hỏi quản trị viên.') })
    nghe.unhandledrejection!({ reason: new DOMException('hủy', 'AbortError') })
    expect(bao.map(b => b.title)).toEqual([chu(CAU_LOI_LA), 'Bạn không có quyền với địa bàn này — hỏi quản trị viên.'])
    inRa.mockRestore()
  })
})
