// Hồ sơ phiên đơn ĐKĐĐ ở cột Theo ngày của trang Nhập đơn (18/11/2026 — ho-so-ddk.ts): dòng phụ, chữ rê chuột, nhãn mục ngày (mục gộp
// "Trước 17.11" lấy nhãn máy chủ gửi).
import { describe, expect, it } from 'vitest'
import { cauHoSo, type HoSoDdk, KHOA_TRUOC, nhanMucNgay, nhanPhuHoSo } from '../src/components/nhap_don/ho-so-ddk'
import { nhanNgay } from '../src/components/tiep_nhan/trung-tam'
import { tieuDeXem } from '../src/components/nhap_don/da-luu'

const hs = (them: Partial<HoSoDdk> = {}): HoSoDdk => ({
  id: 'ddk_an_duc/CHUACOGIAY_07519_1_3', ma: 'CHUACOGIAY_07519_1_3', ho_ten: 'NGƯỜI GIẢ', thon: 'An Đức', phien: 'ddk_an_duc', so_thua: 2,
  luc: '2026-11-17T12:40:00', khoa: '2026-11-17', gio: '12:40', co_don: true, co_gt: true, ...them,
})

describe('hồ sơ phiên đơn ở cột Theo ngày (ho-so-ddk.ts)', () => {
  it('dòng phụ: giờ · thôn · số thửa; thiếu CCCD; kết quả tìm ghi ngày thay giờ', () => {
    expect(nhanPhuHoSo(hs())).toBe('12:40 · An Đức · 2 thửa')
    expect(nhanPhuHoSo(hs({ gio: '', so_thua: 0, co_gt: false }))).toBe('An Đức · thiếu CCCD')
    expect(nhanPhuHoSo(hs(), '17.11.26')).toBe('17.11.26 · An Đức · 2 thửa')
  })

  it('rê chuột: họ tên, mã, phiên, cách mở', () => {
    expect(cauHoSo(hs())).toBe('NGƯỜI GIẢ\nCHUACOGIAY_07519_1_3\nPhiên ddk_an_duc\nBấm: nạp vào form · chuột phải: xem PDF, xuất PDF')
  })

  it('nhãn mục ngày: mục gộp theo máy chủ, ngày thường dd.mm.yy', () => {
    expect(nhanMucNgay({ ngay: KHOA_TRUOC, nhan: 'Trước 17.11' }, nhanNgay)).toBe('Trước 17.11')
    expect(nhanMucNgay({ ngay: KHOA_TRUOC }, nhanNgay)).toBe('Trước 17.11')
    expect(nhanMucNgay({ ngay: '2026-11-17' }, nhanNgay)).toBe('17.11.26')
  })
})

// 18/11/2026: nút Xuất file trên hàng nút bỏ, xuất / xem từng đơn ở menu chuột phải của cột Theo ngày; nút PDF cuối hàng đơn bỏ;
// tooltip hàng nút chỉ còn tên nút ("hover vào chỉ hiện là lưu thôi", "hover vào thì hiện đơn mới thôi").
describe('hàng nút + menu chuột phải của trang Nhập đơn', () => {
  const nguon = import.meta.glob(['../src/pages/nhap_don.vue', '../src/components/nhap_don/Don*.vue', '../src/components/nhap_don/HangHoSoDdk.vue'],
    { query: '?raw', import: 'default', eager: true }) as Record<string, string>
  const trang = nguon['../src/pages/nhap_don.vue']!

  it('không còn nút Xuất file, cụm − % +; tooltip là tên nút ngắn', () => {
    expect(trang).not.toMatch(/NUT_XUAT|taiWord|taiPdf|zoom_in|zoom_out/)
    for (const [k, v] of [['NUT_IN', 'In đơn'], ['NUT_LUU', 'Lưu'], ['NUT_MOI', 'Đơn mới'], ['NUT_THU_MUC', 'Mở thư mục'], ['NUT_GIAY', 'Giấy đang xem']]) {
      expect(trang).toContain(`const ${k} = '${v}'`)
    }
    expect(trang).not.toContain('NUT_LUU_TT')
  })

  it('menu chuột phải có xem / xuất từng đơn; không còn nút PDF cuối hàng đơn', () => {
    for (const f of ['DonDaLuu.vue', 'DonTrungTam.vue']) {
      const s = nguon[`../src/components/nhap_don/${f}`]!
      for (const m of ['MUC_XEM_PDF', 'MUC_XEM_CCCD', 'MUC_XUAT_WORD', 'MUC_XUAT_PDF']) expect(s, `${f} ${m}`).toContain(`label: ${m}`)
    }
    expect(nguon['../src/components/nhap_don/DonTrungTam.vue']).not.toMatch(/NUT_PDF|picture_as_pdf'\)" color/)
    expect(nguon['../src/components/nhap_don/HangHoSoDdk.vue']).toContain('label: MUC_XUAT_PDF')
  })
})

// 18/11/2026 ("click vào đơn thì hiển thị nội dung đơn chứ sao lại mở trang mới xem pdf ?"): bấm hồ sơ OCR / Xem PDF … hiện PDF ở khung
// bên phải của trang, không mở thẻ mới
describe('xem PDF trong khung bên phải', () => {
  const nguon = import.meta.glob(['../src/pages/nhap_don.vue', '../src/components/nhap_don/DonDaLuu.vue', '../src/components/nhap_don/DonTrungTam.vue'],
    { query: '?raw', import: 'default', eager: true }) as Record<string, string>

  it('tiêu đề khung: họ tên (không có thì mã) — loại giấy', () => {
    expect(tieuDeXem('Nguyễn Văn Giả', 'MA1', 'don')).toBe('Nguyễn Văn Giả — PDF đơn')
    expect(tieuDeXem(' ', 'MA1', 'cccd')).toBe('MA1 — PDF CCCD')
    expect(tieuDeXem('Nguyễn Văn Giả', 'MA1', 'ca')).toBe('Nguyễn Văn Giả — Đơn quét + CCCD')
  })

  it('bấm hồ sơ OCR: cột kèm bản quét gốc (loại ca), trang nạp form rồi hiện bản quét ở khung bên phải (18/11/2026)', () => {
    expect(nguon['../src/components/nhap_don/DonDaLuu.vue']).toContain("loai: 'ca'")
    expect(nguon['../src/components/nhap_don/DonTrungTam.vue']).toContain('/tep/ca`')
    const trang = nguon['../src/pages/nhap_don.vue']!
    expect(trang).toMatch(/function moHoSoOcr\(r: FormHoSo, id: string, goc: XemPdf\)[\s\S]*?napHoSo\(r\.form\)[\s\S]*?void hienPdf\(goc\)/)
  })

  it('cột phát xem, trang hiện iframe; cột trên máy không mở thẻ mới', () => {
    expect(nguon['../src/components/nhap_don/DonDaLuu.vue']).not.toContain('window.open')
    expect(nguon['../src/components/nhap_don/DonDaLuu.vue']).toContain("phat('xem'")
    expect(nguon['../src/components/nhap_don/DonTrungTam.vue']).toContain("emit('xem'")
    const trang = nguon['../src/pages/nhap_don.vue']!
    expect(trang).toMatch(/@xem="hienPdf"[\s\S]*@xem="hienPdf"/)
    expect(trang).toContain('<iframe ref="khungPdf" :src="xemPdf.url"')
  })
})
