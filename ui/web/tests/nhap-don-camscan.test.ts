// Trang Nhập đơn — ba điểm học từ CamScan_v2 (14/11/2026): dán khối ô từ Excel vào lưới nhiều thửa, bản nháp đơn đang nhập (F5 không
// mất), ô Họ và tên / Số CCCD điền từ chữ in trên thẻ (không phải mã QR) tô vàng tới khi sửa / bấm Đã so khớp.
import { beforeEach, describe, expect, it } from 'vitest'
import { COT_THUA, danKhoi, laKhoiDan, tachDan } from '../src/components/nhap_don/bo-cuc'
import { bangTrong, docNhap, dongTrong, ghiNhap, KHOA_NHAP, NHAP_HAN_MS, quenDonNho, taoDon, xoaNhap, type MacDinh, type PhienDon }
  from '../src/components/nhap_don/don'

beforeEach(() => { localStorage.clear(); quenDonNho() })

describe('dán khối ô từ Excel (bo-cuc.ts)', () => {
  it('tachDan: Tab / xuống dòng, CRLF, dòng trống cuối, ô trong ngoặc kép', () => {
    expect(tachDan('12\t5\r\n13\t5\r\n')).toEqual([['12', '5'], ['13', '5']])
    expect(tachDan('chỉ một ô')).toEqual([['chỉ một ô']])
    expect(tachDan('"có\ttab"\t"dòng\nhai"\t"nói ""a"""\n')).toEqual([['có tab', 'dòng hai', 'nói "a"']])
    expect(tachDan('a"b\tc')).toEqual([['a"b', 'c']])                 // dấu " giữa chữ thường
    expect(tachDan('1\t\t3\n\n')).toEqual([['1', '', '3']])
    expect(tachDan('')).toEqual([])
  })

  it('laKhoiDan: một ô để ô nhập tự dán', () => {
    expect(laKhoiDan([['a']])).toBe(false)
    expect(laKhoiDan([['a', 'b']])).toBe(true)
    expect(laKhoiDan([['a'], ['b']])).toBe(true)
    expect(laKhoiDan([])).toBe(false)
  })

  it('danKhoi: trải theo thứ tự cột đang bày, bỏ PL, ô thừa bên phải bỏ', () => {
    const bang = bangTrong()
    const ghi = danKhoi(bang, 1, 'thua', [['12', '5', 'Thôn A', '100,5'], ['13', '6']], COT_THUA)
    expect(ghi).toEqual([1, 2])
    expect(bang[1]).toMatchObject({ thua: '12', to: '5', dia_chi: 'Thôn A', dien_tich: '100,5' })        // PL (cột thứ 3) bỏ qua
    expect(bang[2]).toMatchObject({ thua: '13', to: '6', dia_chi: '' })
    expect(bang[0]).toEqual(dongTrong())
    const doi = ['to', 'thua', 'pl', 'dien_tich', 'dia_chi', 'loai_dat', 'thoi_han', 'nguon_goc'] as const
    const b2 = bangTrong()
    danKhoi(b2, 0, 'nguon_goc', [['Nhà nước giao', 'thừa']], doi)
    expect(b2[0]!.nguon_goc).toBe('Nhà nước giao')                     // cột cuối: chỉ một ô vào được
    danKhoi(b2, 0, 'to', [['7', '8', '50']], doi)
    expect(b2[0]).toMatchObject({ to: '7', thua: '8', dien_tich: '50' })
    expect(danKhoi(b2, 9, 'thua', [['1'], ['2']], COT_THUA)).toEqual([9])   // bảng thiếu dòng: trang thêm dòng trước
  })
})

function macDinh(dia_ban: string, dien_thoai = false): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-14', dia_chi_thon: [], dia_chi_mac_dinh: '',
    loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn']], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' },
    thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai, goi_y_to: '' }
}
const phien = (id: string, rev = 0, cccd = { so: '', ho_ten: '', nguon: '' }): PhienDon =>
  ({ id, rev, anh: {}, cccd, dang_mo: true, du: false, co_cccd: false, chua_doc: false })

/** Máy chủ giả trả lời ngay: mac-dinh theo `md`, mở phiên ghi lại id được hỏi. */
function may(md: MacDinh, phienTra: (id: string) => PhienDon = id => phien(id || 'moi'.padEnd(16, 'x'))) {
  const moHoi: string[] = []
  const goi = {
    get: <T,>(url: string) => Promise.resolve((url.includes('dien-thoai/phien') ? phienTra('') : md) as unknown as T),
    post: <T,>(url: string, than?: unknown) => {
      if (url.includes('dien-thoai/phien')) {
        const id = (than as { id: string }).id
        moHoi.push(id)
        return Promise.resolve(phienTra(id) as unknown as T)
      }
      return Promise.resolve({ html: '', ten_file: '' } as unknown as T)
    },
  }
  return { goi, moHoi }
}
const xa = () => new Promise(r => setTimeout(r, 0))

describe('bản nháp đơn đang nhập (don.ts)', () => {
  it('docNhap / ghiNhap / xoaNhap: đúng người, đúng địa bàn, còn hạn, đúng dạng', () => {
    const b = { nguoi: '', dia_ban: 't/a', form: { ho_ten: 'A' }, don_id: 'x', luc: 1000 }
    ghiNhap(b)
    expect(docNhap('', 't/a', 2000)).toEqual(b)
    expect(docNhap('', 't/b', 2000)).toBeNull()
    expect(docNhap('nguoi-khac@gmail.com', 't/a', 2000)).toBeNull()
    expect(docNhap('', 't/a', 1000 + NHAP_HAN_MS + 1)).toBeNull()
    xoaNhap()
    expect(docNhap('', 't/a', 2000)).toBeNull()
    localStorage.setItem(KHOA_NHAP, '{hỏng')
    expect(docNhap('', 't/a', 2000)).toBeNull()
    localStorage.setItem(KHOA_NHAP, JSON.stringify({ ...b, form: [] }))
    expect(docNhap('', 't/a', 2000)).toBeNull()
  })

  it('gõ dở → luuNhap ghi; dựng lại trang cùng địa bàn → mở lại form, gắn lại phiên đơn, báo; Đơn mới → xóa nháp', async () => {
    const m = may(macDinh('t/a', true))
    const d = taoDon(m.goi)
    await d.napMacDinh(false)
    await xa()
    d.f.ho_ten = 'Nguyễn Văn Nháp'
    d.f.mau = 'nnN'
    d.f.bang[0]!.thua = '12'
    d.luuNhap()
    const nhap = docNhap('', 't/a')
    expect(nhap?.don_id).toBe(d.don.id)
    expect(nhap?.form.ho_ten).toBe('Nguyễn Văn Nháp')

    quenDonNho()                                                       // F5: mất nhớ của module
    const m2 = may(macDinh('t/a', true))
    const bao: number[] = []
    const d2 = taoDon(m2.goi, { baoNhap: luc => bao.push(luc) })
    await d2.napMacDinh(false)
    await xa()
    expect([d2.f.ho_ten, d2.f.mau, d2.f.bang[0]!.thua, d2.f.bang.length]).toEqual(['Nguyễn Văn Nháp', 'nnN', '12', 10])
    expect(m2.moHoi[0]).toBe(nhap!.don_id)                             // ảnh CCCD + chữ ký của phiên cũ đi theo
    expect(bao).toEqual([nhap!.luc])

    d2.donMoi()
    expect(localStorage.getItem(KHOA_NHAP)).toBeNull()
  })

  it('địa bàn khác / form trống / đang sửa đơn đã lưu: không khôi phục, không ghi', async () => {
    ghiNhap({ nguoi: '', dia_ban: 't/a', form: { ho_ten: 'A' }, don_id: '', luc: Date.now() })
    const d = taoDon(may(macDinh('t/b')).goi)
    await d.napMacDinh(false)
    expect(d.f.ho_ten).toBe('')
    d.luuNhap()                                                        // form trống → xóa nháp
    expect(localStorage.getItem(KHOA_NHAP)).toBeNull()
    d.sua.value = { id: 'x', ma: 'M', thon: 'T', luu_luc: '', co_chu_ky: true, ngay_don: '' }
    d.f.ho_ten = 'Đang sửa'
    d.luuNhap()
    expect(localStorage.getItem(KHOA_NHAP)).toBeNull()
  })

  it('luuNhap trước lần nạp đầu không ghi đè nháp bằng form trống', () => {
    ghiNhap({ nguoi: '', dia_ban: 't/a', form: { ho_ten: 'A' }, don_id: '', luc: Date.now() })
    taoDon(may(macDinh('t/a')).goi).luuNhap()
    expect(docNhap('', 't/a')?.form.ho_ten).toBe('A')
  })
})

describe('ô điền từ chữ in trên thẻ: cần so lại (don.ts)', () => {
  it('chữ in → tô vàng tới khi sửa ô / Đã so khớp; mã QR → không tô', async () => {
    let tra = phien('a'.repeat(16))
    const m = may(macDinh('t/a', true), () => tra)
    const d = taoDon(m.goi)
    await d.napMacDinh(false)
    await xa()
    tra = phien('a'.repeat(16), 2, { so: '001234567890', ho_ten: 'PHẠM THỊ HỒNG', nguon: 'ocr' })
    await d.hoiPhien()
    expect([d.canSoLai('ho_ten'), d.canSoLai('cccd')]).toEqual([true, true])
    d.f.cccd = '001234567891'                                          // sửa ô số → thôi tô ô đó
    expect([d.canSoLai('ho_ten'), d.canSoLai('cccd')]).toEqual([true, false])
    d.daSoLai()
    expect(d.canSoLai('ho_ten')).toBe(false)
    tra = phien('a'.repeat(16), 3, { so: '009999999999', ho_ten: 'LÊ VĂN QR', nguon: 'qr' })
    await d.hoiPhien()
    expect([d.f.ho_ten, d.canSoLai('ho_ten'), d.canSoLai('cccd')]).toEqual(['LÊ VĂN QR', false, false])
  })
})
