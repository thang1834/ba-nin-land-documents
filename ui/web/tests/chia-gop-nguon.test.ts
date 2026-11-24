import { describe, expect, it } from 'vitest'
import { LoiApi } from '../src/api/client'
import { _datMoiTruong } from '../src/api/trung-tam'
import type { KetQuaNap, LanChia, TongQuan } from '../src/components/ra_soat_ocr/chia-gop'
import { cauDangTai, CHUA_SO_SANH, GOI_LON, moLienKetTai, nguonChiaGopMay, taoNguonChiaGopTrungTam } from '../src/components/ra_soat_ocr/chia-gop-nguon'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
interface Goi { duong: string; method: string; than: unknown; loai: string }
function datFetch(tra: (g: Goi, lan: number) => Response) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const h = (init?.headers ?? {}) as Record<string, string>
    const than = init?.body instanceof Blob ? `tệp ${init.body.size} byte` : init?.body ? JSON.parse(String(init.body)) : undefined
    const g = { duong: decodeURIComponent(String(url).replace(PHIEN.may_chu, '')), method: init?.method ?? 'GET', than, loai: h['Content-Type'] ?? '' }
    goi.push(g)
    return tra(g, goi.length)
  }, async () => PHIEN)
  return goi
}
const tep = (ten: string, noiDung = 'xlsx') => ({ file: new File([noiDung], ten), duongDan: ten })
const nap = (token: string, ban: string[], boQua: KetQuaNap['bo_qua'] = []): KetQuaNap =>
  ({ token, ban: ban.map(t => ({ ten_tep: t, nguoi: '', so_dong: 1, can_goc: false, da_gop: '' })), bo_qua: boQua, ung_vien: [] })
const LAN: LanChia = { id: '20261116_101500', luc: '16/11/2026 10:15', bang: 'ra_soat.xlsx',
  nguoi: [{ ten: 'Phần 1', so_ho_so: 2, so_dong: 3, zip: 'ocr_a__Phần 1.zip', thieu_ho_so: [], gop: '' }] }

describe('nguồn Chia / Gộp trên máy chủ trung tâm', () => {
  it('tổng quan, chia, so sánh, ghi gọi tuyến của phiên đang mở; tải ZIP theo lần chia + tên phần', async () => {
    const goi = datFetch(g => (g.duong.endsWith('/ve-tai') ? json({ duong: '/api/v1/tai-zip-chia/VE123', ten: 'ocr_a__Phần 1.zip', het_han_giay: 120 }) : json({ ok: true })))
    const nguon = taoNguonChiaGopTrungTam(() => 5)
    expect(nguon.trenTrungTam).toBe(true)
    expect(nguon.moThuMuc).toBeUndefined()                                       // máy chủ không có thư mục nào để mở
    await nguon.tongQuan('ocr_a', 'ra_soat.xlsx')
    await nguon.chia({ phien: 'ocr_a', bang: 'ra_soat.xlsx' } as TongQuan, [{ ten: 'Phần 1', ma: ['HS1'] }])
    // tải ZIP: xin vé rồi trả liên kết tuyệt đối tới máy chủ — trình duyệt tự tải xuống đĩa, trang không giữ file trong bộ nhớ
    expect(await nguon.taiZip!(LAN, LAN.nguoi[0]!)).toEqual({ url: 'https://may-chu.example/api/v1/tai-zip-chia/VE123', ten: 'ocr_a__Phần 1.zip' })
    await nguon.soSanh('tk', { 0: 'chinh' })
    await nguon.ghi('tk', { 'o|HS1#1|H': 'b0' })
    expect(goi.map(g => `${g.method} ${g.duong}`)).toEqual([
      'GET /api/v1/phien-ocr/5/chia-gop?bang=ra_soat.xlsx', 'POST /api/v1/phien-ocr/5/chia-gop/chia',
      'POST /api/v1/phien-ocr/5/chia-gop/20261116_101500/ve-tai', 'POST /api/v1/phien-ocr/5/chia-gop/so-sanh',
      'POST /api/v1/phien-ocr/5/chia-gop/ghi'])
    expect(goi[1]!.than).toEqual({ bang: 'ra_soat.xlsx', giao: [{ ten: 'Phần 1', ma: ['HS1'] }] })   // phiên theo id trên đường dẫn, không gửi mã phiên
    expect(goi[2]!.than).toEqual({ phan: 'Phần 1' })
    expect(goi[3]!.than).toEqual({ token: 'tk', goc: { 0: 'chinh' } })
    expect(goi[4]!.than).toEqual({ token: 'tk', chon: { 'o|HS1#1|H': 'b0' } })
  })

  it('nạp: gửi từng bảng một, bảng sau kèm token của lần nạp; lý do bỏ qua của mọi bảng gom vào kết quả cuối', async () => {
    const goi = datFetch((_g, lan) => json(lan === 1 ? nap('tk1', ['a.xlsx']) : nap('tk1', ['a.xlsx'], [{ ten: 'b.docx', ly_do: 'không phải file .xlsx' }])))
    const tien: number[] = []
    const kq = await taoNguonChiaGopTrungTam(() => 5).nap('ocr_a', 'ra_soat.xlsx', [tep('a.xlsx', '12345'), tep('b.docx', '123')], (da, tong) => tien.push(da / tong))
    expect(goi.map(g => `${g.method} ${g.duong}`)).toEqual([
      'PUT /api/v1/phien-ocr/5/chia-gop/nap?bang=ra_soat.xlsx&ten=a.xlsx', 'PUT /api/v1/phien-ocr/5/chia-gop/nap?bang=ra_soat.xlsx&ten=b.docx&token=tk1'])
    expect(goi.map(g => [g.loai, g.than])).toEqual([['application/octet-stream', 'tệp 5 byte'], ['application/octet-stream', 'tệp 3 byte']])
    expect(kq.loi).toBeNull()
    expect([kq.daGui, kq.ketQua.length, kq.ketQua[0]!.token, kq.ketQua[0]!.bo_qua]).toEqual([2, 1, 'tk1', [{ ten: 'b.docx', ly_do: 'không phải file .xlsx' }]])
    expect(tien).toEqual([5 / 8, 1])
  })

  it('nạp: bảng đầu không dùng được thì thử bảng kế; bảng duy nhất hỏng / mất mạng giữa chừng thì trả lỗi kèm phần đã nạp', async () => {
    const hong = () => json({ ma: 'du_lieu_sai', loi: 'Không có bảng nào dùng được: rac.xlsx — không đọc được' }, 422)
    let goi = datFetch((_g, lan) => (lan === 1 ? hong() : json(nap('tk2', ['tot.xlsx']))))
    let kq = await taoNguonChiaGopTrungTam(() => 5).nap('ocr_a', '', [tep('rac.xlsx'), tep('tot.xlsx')])
    expect(goi[1]!.duong).toBe('/api/v1/phien-ocr/5/chia-gop/nap?ten=tot.xlsx')                 // lần nạp chưa mở: không kèm token
    expect([kq.loi, kq.ketQua[0]!.token, kq.ketQua[0]!.bo_qua.map(b => b.ten)]).toEqual([null, 'tk2', ['rac.xlsx']])
    goi = datFetch(() => hong())
    kq = await taoNguonChiaGopTrungTam(() => 5).nap('ocr_a', '', [tep('rac.xlsx')])
    expect([kq.ketQua, kq.loi instanceof LoiApi && kq.loi.status]).toEqual([[], 422])
    goi = datFetch((_g, lan) => (lan === 1 ? json(nap('tk3', ['a.xlsx'])) : json({ ma: 'du_lieu_doi', loi: 'Lần nạp bảng này không còn' }, 409)))
    kq = await taoNguonChiaGopTrungTam(() => 5).nap('ocr_a', '', [tep('a.xlsx'), tep('b.xlsx')])
    expect([kq.daGui, kq.ketQua[0]!.token, kq.loi?.status]).toEqual([1, 'tk3', 409])
  })

  it('mở liên kết tải: một thẻ liên kết có tên file, bấm xong gỡ khỏi trang; mã lỗi so lại khớp máy chủ', () => {
    const bam: string[] = []
    const goc = HTMLAnchorElement.prototype.click
    HTMLAnchorElement.prototype.click = function () { bam.push(`${this.href}|${this.download}|${this.rel}`) }
    try {
      moLienKetTai('https://may-chu.example/api/v1/tai-zip-chia/VE123', 'ocr_a__Phần 1.zip')
    } finally {
      HTMLAnchorElement.prototype.click = goc
    }
    expect(bam).toEqual(['https://may-chu.example/api/v1/tai-zip-chia/VE123|ocr_a__Phần 1.zip|noopener'])
    expect(document.querySelectorAll('a[download]').length).toBe(0)
    expect(CHUA_SO_SANH).toBe('chua_so_sanh')
  })

  it('câu báo lúc bắt đầu tải: gói lớn nhắc để máy không ngủ + cách tải tiếp, hiện lâu hơn; gói nhỏ chỉ tên + cỡ', () => {
    expect(cauDangTai('a.zip', 2 * 1024 * 1024, 'Tải ZIP')).toEqual(['Đang tải a.zip (2 MB)', 5])
    expect(cauDangTai('a.zip', undefined, 'Tải ZIP')).toEqual(['Đang tải a.zip', 5])
    const [cau, giay] = cauDangTai('BaoCao_ho_so.zip', 9 * 1024 ** 3, 'nút Hồ sơ')
    expect(cau).toContain('BaoCao_ho_so.zip (9 GB)')
    expect(cau).toContain('để máy không ngủ')
    expect(cau).toContain('Ctrl+J')
    expect(cau).toContain('bấm nút Hồ sơ lại')
    expect(giay).toBe(20)
    expect(cauDangTai('b.zip', GOI_LON, 'Tải ZIP')[1]).toBe(20)
  })

  it('nguồn máy giữ nguyên các tuyến cũ và có Mở thư mục, không có Tải ZIP', () => {
    expect([nguonChiaGopMay.trenTrungTam, typeof nguonChiaGopMay.moThuMuc, nguonChiaGopMay.taiZip]).toEqual([false, 'function', undefined])
  })
})
