// Nút Chép lỗi của thông báo lỗi (src/api/thong-bao.ts, 29/11/2026 — PC-1): chép câu lỗi + mã yêu cầu (header X-Request-Id của trả lời
// lỗi, trung-tam.ts → LoiApi.maYeuCau) + lúc báo + trang đang mở, để gửi quản trị viên tìm nhật ký. Không chép thân yêu cầu / dữ liệu nhập.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import { baoLoi, chuoiChepLoi, ganToast, thongBao } from '../src/api/thong-bao'
import { _datMoiTruong, trungTam } from '../src/api/trung-tam'

interface Bao { title?: string; actions?: { label: string; onClick: () => void }[] }
const bao: Bao[] = []
ganToast({ add: t => bao.push(t as Bao) })
const LUC = new Date(2026, 10, 29, 9, 5, 7)

function bamChep(b: Bao) {
  const chep = vi.fn(async (_noiDung: string) => {})
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: chep }, configurable: true })
  b.actions!.find(a => a.label === 'Chép lỗi')!.onClick()
  return String(chep.mock.calls[0]![0])
}

afterEach(() => {
  bao.length = 0
  vi.useRealTimers()
})

describe('chuỗi Chép lỗi', () => {
  it('câu, mã yêu cầu, lúc, trang — mỗi thứ một dòng; không có mã thì bỏ dòng mã', () => {
    expect(chuoiChepLoi('Máy chủ đang bận.', '0123456789abcdef', LUC, '/lam-viec/ra_soat_ocr'))
      .toBe('Máy chủ đang bận.\nMã yêu cầu: 0123456789abcdef\nLúc: 29/11/2026 09:05:07\nTrang: /lam-viec/ra_soat_ocr')
    expect(chuoiChepLoi('Không kết nối được máy chủ.', '', LUC, '/lam-viec/'))
      .toBe('Không kết nối được máy chủ.\nLúc: 29/11/2026 09:05:07\nTrang: /lam-viec/')
  })

  it('trang mặc định = đường dẫn của trang, không chuỗi truy vấn / phần sau #', () => {
    history.replaceState(null, '', '/lam-viec/so_theo_doi?tim=Nguyen+Van+A#dong-3')
    expect(chuoiChepLoi('x', '', LUC)).toBe('x\nLúc: 29/11/2026 09:05:07\nTrang: /lam-viec/so_theo_doi')
  })

  it('lỗi gọi máy chủ: mã yêu cầu lấy từ header X-Request-Id, baoLoi chép kèm; giờ là lúc báo, không phải lúc bấm', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(LUC)
    history.replaceState(null, '', '/lam-viec/tien_do')
    _datMoiTruong(async () => new Response(JSON.stringify({ ma: 'du_lieu_sai', loi: 'Thiếu số tờ.' }),
      { status: 422, headers: { 'Content-Type': 'application/json', 'X-Request-Id': 'ab12cd34ef56ab78' } }),
    async () => ({ may_chu: 'https://may-chu.example', phien: 'p', ban: '' }))
    const e = await trungTam.post('/api/v1/x', { ten: 'Nguyễn Văn A', cccd: '001234567890' }).then(() => null, (x: unknown) => x as LoiApi)
    expect(e?.maYeuCau).toBe('ab12cd34ef56ab78')
    baoLoi(e!)
    vi.setSystemTime(new Date(2026, 10, 29, 10, 0, 0))
    const da = bamChep(bao[0]!)
    expect(da).toBe('Thiếu số tờ.\nMã yêu cầu: ab12cd34ef56ab78\nLúc: 29/11/2026 09:05:07\nTrang: /lam-viec/tien_do')
    expect(da).not.toContain('Nguyễn')
    expect(da).not.toContain('001234567890')
  })

  it('thông báo lỗi không phải của máy chủ vẫn chép lúc + trang; thông báo khác không có nút Chép lỗi', () => {
    thongBao('Gửi không được — thử lại.', 'error')
    thongBao('Đã lưu.', 'success')
    expect(bamChep(bao[0]!)).toMatch(/^Gửi không được — thử lại\.\nLúc: \d\d\/\d\d\/\d{4} \d\d:\d\d:\d\d\nTrang: \//)
    expect(bao[1]!.actions).toBeUndefined()
    expect(new LoiApi(0, 'mat_ket_noi_trung_tam', 'x').maYeuCau).toBe('')
  })
})
