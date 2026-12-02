// Đọc Phiếu kê thửa trên máy thợ (02/12/2026 — components/nhap_don/phieu-ke-thua.ts): máy chủ trả 202 {viec} thì trang chờ việc
// `doc_phieu` (sự kiện `viec` đánh thức, không có thì hỏi lại GET /viec/{id}), lấy kết quả ở ket_qua; việc lỗi / hủy → LoiApi.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LoiApi } from '../src/api/client'
import type { SuKien } from '../src/api/trung-tam'
import type { ViecTho } from '../src/components/may_tho/may-tho'

const { motViec } = vi.hoisted(() => ({ motViec: vi.fn() }))
vi.mock('../src/components/may_tho/may-tho', async goc => ({ ...(await goc<object>()), motViec }))

const { cauChoPhieu, choDocPhieu, ketQuaViec, LAN_HONG_TOI_DA, NHIP_HOI_PHIEU_MS } = await import('../src/components/nhap_don/phieu-ke-thua')

const KQ = { dong: [{ trang: 1, stt: 1, to: '12', thua: '345', nghi: [] }], nguon: 'rapidocr', canh_bao: [], so_trang: 1 }
const viec = (trang_thai: ViecTho['trang_thai'], them: Partial<ViecTho> = {}): ViecTho => ({
  id: 7, loai: 'doc_phieu', tham_so: {}, trang_thai, tien_do: 0, thong_bao: '', ket_qua: null, loi: null, qua_han: false, tao_luc: null,
  xong_luc: null, ...them,
})

describe('kết quả việc đọc phiếu (ketQuaViec)', () => {
  it('xong → kết quả như bản Python trả', () => {
    expect(ketQuaViec(viec('xong', { ket_qua: KQ }))).toEqual(KQ)
  })
  it('lỗi của tệp → câu của máy thợ, mã của lỗi', () => {
    const v = viec('loi', { loi: 'File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.', ket_qua: { ma: 'anh_khong_hop_le', trang_thai: 415 } })
    expect(() => ketQuaViec(v)).toThrow(expect.objectContaining({ ma: 'anh_khong_hop_le', loi: v.loi }))
    expect(() => ketQuaViec(viec('loi', { loi: 'Quá 1 giờ chưa đọc xong phiếu' }))).toThrow(expect.objectContaining({ ma: 'doc_phieu_loi' }))
    expect(() => ketQuaViec(viec('huy'))).toThrow(expect.objectContaining({ ma: 'da_huy' }))
  })
  it('câu trạng thái chờ', () => {
    expect(cauChoPhieu(viec('cho'))).toBe('Đang chờ máy thợ nhận việc đọc phiếu…')
    expect(cauChoPhieu(viec('dang_lam'))).toBe('Máy thợ đang đọc phiếu…')
  })
})

describe('chờ việc đọc phiếu (choDocPhieu)', () => {
  beforeEach(() => { motViec.mockReset() })   // không trả mock: hàm beforeEach trả về là hàm dọn sau test

  it('hỏi lại theo nhịp tới khi việc xong; capNhat nhận từng trạng thái; thôi nghe sự kiện', async () => {
    motViec.mockResolvedValueOnce(viec('cho')).mockResolvedValueOnce(viec('dang_lam')).mockResolvedValueOnce(viec('xong', { ket_qua: KQ }))
    const ngu = vi.fn(() => Promise.resolve())
    const thoi = vi.fn()
    const thay: string[] = []
    const v = await choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: () => thoi, capNhat: x => thay.push(x.trang_thai) })
    expect(v?.trang_thai).toBe('xong')
    expect(thay).toEqual(['cho', 'dang_lam', 'xong'])
    expect(ngu).toHaveBeenCalledWith(NHIP_HOI_PHIEU_MS)
    expect(thoi).toHaveBeenCalledOnce()
  })

  it('sự kiện `viec` của đúng việc đánh thức ngay, không chờ hết nhịp', async () => {
    let nhan: (sk: SuKien) => void = () => {}
    motViec.mockResolvedValueOnce(viec('cho')).mockResolvedValueOnce(viec('xong', { ket_qua: KQ }))
    const ngu = vi.fn(() => new Promise<void>(() => {}))             // nhịp hỏi không bao giờ tới
    const p = choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: n => { nhan = n; return () => {} } })
    await vi.waitFor(() => expect(ngu).toHaveBeenCalled())
    nhan({ id: 1, loai: 'sua', doi_tuong: 'viec', doi_tuong_id: '8', dia_ban_id: 1, du_lieu: {} })    // việc khác: bỏ qua
    nhan({ id: 2, loai: 'sua', doi_tuong: 'viec', doi_tuong_id: '7', dia_ban_id: 1, du_lieu: {} })
    expect((await p)?.trang_thai).toBe('xong')
    expect(motViec).toHaveBeenCalledTimes(2)
  })

  it('GET hỏng vì mạng / 5xx: hỏi lại, chỉ ném khi hỏng liền LAN_HONG_TOI_DA lần', async () => {
    const ngu = vi.fn(() => Promise.resolve())
    motViec.mockRejectedValueOnce(new LoiApi(0, 'mang', 'mất mạng')).mockRejectedValueOnce(new LoiApi(502, 'x', 'x'))
      .mockResolvedValueOnce(viec('xong', { ket_qua: KQ }))
    expect((await choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: () => () => {} }))?.trang_thai).toBe('xong')
    motViec.mockReset().mockImplementation(async () => { throw new LoiApi(0, 'mang', 'mất mạng') })
    await expect(choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: () => () => {} })).rejects.toMatchObject({ ma: 'mang' })
    expect(motViec).toHaveBeenCalledTimes(LAN_HONG_TOI_DA)
  })

  it('GET bị từ chối (4xx): ném ngay, không hỏi lại', async () => {
    const ngu = vi.fn(() => Promise.resolve())
    motViec.mockImplementation(async () => { throw new LoiApi(403, 'cam', 'cấm') })
    const r = await choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: () => () => {} }).then(() => 'ok', (e: LoiApi) => `loi ${e.ma}`)
    expect(r).toBe('loi cam')
    expect(motViec).toHaveBeenCalledOnce()
  })

  it('sự kiện tới giữa lúc đang hỏi GET: hỏi lại ngay, không chờ hết nhịp', async () => {
    let nhan: (sk: SuKien) => void = () => {}
    motViec.mockImplementationOnce(async () => {
      nhan({ id: 3, loai: 'sua', doi_tuong: 'viec', doi_tuong_id: '7', dia_ban_id: 1, du_lieu: {} })    // tới khi GET chưa trả lời
      return viec('cho')
    }).mockResolvedValueOnce(viec('xong', { ket_qua: KQ }))
    const ngu = vi.fn(() => new Promise<void>(() => {}))
    const v = await choDocPhieu(7, { conTheoDoi: () => true, ngu, nghe: n => { nhan = n; return () => {} } })
    expect(v?.trang_thai).toBe('xong')
    expect(ngu).not.toHaveBeenCalled()
  })

  it('thôi theo dõi (đóng hộp, bấm Hủy đọc) → null', async () => {
    motViec.mockResolvedValue(viec('cho'))
    let con = true
    const ngu = vi.fn(async () => { con = false })
    expect(await choDocPhieu(7, { conTheoDoi: () => con, ngu, nghe: () => () => {} })).toBeNull()
  })
})
