// Nền tảng i18n vi/en + sáng/tối (15/12/2026 — #1046/#1047): bảng chuỗi đủ khóa hai ngôn ngữ, đổi ngôn ngữ lưu lại và
// gắn lang; chế độ sáng/tối theo hệ thống mặc định, chọn tay lưu lại và gắn lớp .dark; token tối trong main.css đủ
// tương phản như token sáng (kha-nang-truy-cap.test.ts lo bản sáng).
/// <reference types="node" />
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CHU, KHOA_THEO_MA_LOI, cauLoiMayChu, chu, datNgonNgu, dinhDangNgayGio, dinhDangSo, ganNgonNgu, ngonNgu } from '../src/ngon-ngu'
import { LoiApi } from '../src/api/client'
import { PHIM_CHUNG } from '../src/api/phim-trang'
import { cheDo, cheDoKeTiep, dangToi, datCheDo, ganCheDo } from '../src/sang-toi'
import { nhanCanhBaoThua, nhanInLai, nhanKhacBo, nhanLyDoRaSoat, nhanSheetNguon, nhanTrangThaiDon, nhanTrangThaiThua } from '../src/components/chung/nhan-trang-thai'
import { nhanLoiFile, nhanLoiFileDgn, nhanToFile, nhanTrangThaiFile } from '../src/components/quan_tri_ban_do/bo-ban-do'
import { nhanLoiDocTo } from '../src/components/ban_do/nhan-loi-to'
import { nhanCanhBaoPhienRs, nhanLyDoKhongXoaRs, nhanTenCotRs, nhanTrangThaiRs } from '../src/components/ra_soat_ocr/ra-soat'
import { nhanGoiYD, nhanVanDeRs } from '../src/components/ra_soat_ocr/nhan-van-de'
import { nhanCanhBaoAnhThe, nhanLenhTripod, nhanTrangThaiHoSo } from '../src/components/chup/chup'
import { nhanThieuTrang } from '../src/components/tiep_nhan/trung-tam'
import { nhanCanhBaoDoiTen, nhanCauMayDoiTen, nhanGhiChuDoiTen, nhanKetQuaDocDoiTen, nhanKetQuaDoiTen, nhanLoiSauViecDoiTen, nhanNguonMaDoiTen, nhanODocDoiTen, nhanTenDongDoiTen, nhanThanhCongDoiTen, nhanTinhTrangDoiTen, nhanTomTatDocDoiTen, nhanTomTatKeHoachDoiTen } from '../src/components/doi_ten/nhan-doi-ten'
import { cauLoiQuanTriDiaBan, nhanCanhBaoThon, nhanChuThichThemDiaBan, nhanGhiChuThon, nhanLoiQuanTriDiaBan, nhanLoiThemDiaBan, nhanLoiThuQuyDoi, nhanLoiThon, nhanLyDoQuyDoiTo, nhanNutThemDiaBan } from '../src/components/quan_tri_dia_ban/quan-tri'
import { nhanCauOcr4, nhanGoiYOcr4, nhanOSoOcr4 } from '../src/components/may_tho/nhan-ocr4'
import { nhanDongThongKeBuoc1, nhanLoiViec, nhanThongBaoViec, nhanDongLoiBuoc1 } from '../src/components/may_tho/nhan-viec'
import { moTa, type ViecTho } from '../src/components/may_tho/may-tho'
import { nhanCanhBaoBuoc1, nhanCauChuaMayTho, nhanLoiBuoc1, nhanLyDoBoQuaZip, nhanLyDoRouter } from '../src/components/may_tho/nhan-may-tho'
import { nhanCanhBaoDon, nhanThieuDon } from '../src/components/nhap_don/don-tt'
import { nhanKieuLech, type KieuLech } from '../src/components/nhap_don/doi-chieu'
import { mucNguonGoc, mucThoiHan } from '../src/components/nhap_don/nhan-thoi-han-nguon-goc'
import { nhanCanhBaoPhieu } from '../src/components/nhap_don/phieu-ke-thua'
import { nhanGoiYTo, nhanLoaiDat, nhanMauDon } from '../src/components/nhap_don/nhan-mac-dinh'
import { nhanCanhBaoTo, nhanLoiTo, nhanNhanTo } from '../src/components/ban_do/nguon'
import { nhanNhomThon, nhanTabSo } from '../src/components/so_theo_doi/nguon'
import { nhanCotSo, nhanGiaTriSo, nhanLoiSo } from '../src/components/so_theo_doi/nhan-so'
import { nhanCanhBaoTrang, nhanCauKiemLo, nhanLyDoChuyen, nhanLyDoKiemMa } from '../src/components/tiep_nhan/nhan-kiem-lo'
import { nhanCanhBaoChia, nhanCanhBaoGop, nhanCauChia, nhanCotGop, nhanLyDoBoQua, nhanThongBaoGop, nhanUngVienGoc } from '../src/components/ra_soat_ocr/nhan-gop'
import { nhanCauBoBanGiao, nhanLoiGom } from '../src/components/ra_soat_ocr/bao-cao-tt'
import { nhanChiTietLs, nhanLyDoHoanTac, nhanTenHoanTac, nhanTenViecLs } from '../src/components/tiep_nhan/nhan-lich-su-ho-so'
import { nhanCauDayDrive, nhanCauHangLoat, nhanCauTheThua, nhanCauXungDotTheThua, nhanCotDiff, nhanGiaTriDiff, nhanLyDoDiff, nhanLyDoHangLoat } from '../src/components/chung/nhan-the-thua'
import { nhanBangPhu, nhanCauBaoCaoNgay, nhanChuThichBangPhu, nhanCotBangPhu, nhanDongBangPhu, nhanDongLoaiDat, nhanGhiChuPhanKhai, nhanLoiBaoCaoNgay } from '../src/components/tien_do/bao-cao-ngay'
import { nhanCauChiaSe } from '../src/components/chung/nhan-chia-se'
import { nhanNhanTim, nhanPhuTim } from '../src/components/chung/tim-toan-cuc'
import { nhanThongBaoRaSoat } from '../src/components/ra_soat_ocr/nhan-thong-bao'
import { nhanCauXoaHanLuu } from '../src/components/quan_tri_trung_tam/han-luu'
import { nhanLyDoTruyVanCham } from '../src/components/quan_tri_trung_tam/nhan-so-do'
import { dongO, moTaNhatKy, nhanDoiTuongNhatKy, nhanGiaTriONhatKy, nhanTenONhatKy, nhanHanhDongNhatKy } from '../src/components/quan_tri_trung_tam/quan-tri-trung-tam'
import { nhanGiaTriO, nhanThongBaoKhoiPhuc, tenO } from '../src/components/lich_su/lich-su'
import { cauViecXong } from '../src/api/bao-viec'
import type { TrangThaiViec } from '../src/api/viec'
import { nhanBieuDoTienDo, nhanCanhBaoBanGiao, nhanCauMotMoc, nhanCauTienDo, nhanChuThanh, nhanChuThichKy, nhanChuThichThanh, nhanCotKy, nhanDongDiaBan, nhanDongPhanLoai, nhanDongTheoTo, nhanDongThon, nhanDonVi, nhanGoiYOSo, nhanLoiTienDo, nhanOSo, nhanPhuOSo, nhanSuKien, nhanTrucSo } from '../src/components/tien_do/nhan-tien-do'

const mainCss = readFileSync(join(process.cwd(), 'src/assets/main.css'), 'utf8')
const banDoCss = readFileSync(join(process.cwd(), 'src/components/chung/ban-do/ban-do.css'), 'utf8')
const bieuDoVue = readFileSync(join(process.cwd(), 'src/components/chung/BieuDo.vue'), 'utf8')
const indexHtml = readFileSync(join(process.cwd(), 'index.html'), 'utf8')

beforeEach(() => {
  localStorage.clear()
  document.documentElement.classList.remove('dark')
  document.documentElement.removeAttribute('style')
  datNgonNgu('vi')
  localStorage.clear()                       // datNgonNgu vừa lưu 'vi': xóa để mỗi ca tự đặt trạng thái lưu của nó
})
afterEach(() => { vi.unstubAllGlobals() })

describe('i18n vi/en (#1046)', () => {
  it('bảng en đủ đúng mọi khóa của vi và không chuỗi nào rỗng', () => {
    expect(Object.keys(CHU.en).sort()).toEqual(Object.keys(CHU.vi).sort())
    for (const nn of ['vi', 'en'] as const)
      for (const [khoa, s] of Object.entries(CHU[nn])) expect(s.trim().length, `${nn} ${khoa}`).toBeGreaterThan(0)
  })

  it('rà cuối: tham số {…} vi/en khớp từng khóa, en trùng vi chỉ tên riêng/định dạng, không khóa chết (#1046)', () => {
    const thamSo = (v: string) => [...new Set([...v.matchAll(/\{(\w+)\}/g)].map(m => m[1]))].sort()  // tập tham số: vi có khóa lặp {thon} hai lần, en một lần là đủ
    for (const [khoa, v] of Object.entries(CHU.vi))
      expect(thamSo(CHU.en[khoa as keyof typeof CHU.vi]), khoa).toEqual(thamSo(v))
    // en trùng vi đã rà từng khóa: tên ngôn ngữ/thương hiệu/viết tắt/định dạng ngày + mẫu chỉ ghép tham số
    const trung = Object.keys(CHU.vi).filter(k => CHU.vi[k as keyof typeof CHU.vi] === CHU.en[k as keyof typeof CHU.vi]).sort()
    expect(trung).toEqual(['bdo.in_bo', 'bbd.cot_file', 'b1tt.cot_file', 'chup.muc_tripod', 'dcc.cot_sheet', 'dhq.loi_zip_traversal',
      'dtt.don_vi_file', 'ls.cccd', 'ls.email', 'ls.tb_luot_khong', 'nd.da_co_ho_ten', 'nd.nhom_form', 'nut.ten_ngon_ngu_en',
      'nut.ten_ngon_ngu_vi', 'pkt.pdf', 'pkt.word', 'qc.cot_sheet', 'qtk.goi_y_so_thon', 'qtnd.gmail', 'qtnk.gt_android',
      'qtnk.gt_ios', 'qtnk.gt_mac', 'qtnk.gt_windows', 'qttb.cot_gmail', 'qtth.da_luu_xa', 'qtth.loi_dong', 'qttq.aria_viec', 'qtxa.tooltip_viec', 'rsbc.canh_bao_gom',
      'rsbc.drive', 'rsgb.cot_file', 'rslh.ngay_placeholder', 'std.sheet', 'tn.kl_trang_canh_bao', 'tn.loai_gcn', 'tn.loai_gt',
      'tn.tripod_nhan', 'tt.sheet'].sort())
    // khóa chết: không xuất hiện dạng chuỗi trong src ngoài chính từ điển — trừ khóa dựng động
    // vo.trang_<ma> (api/web.ts) và nut.ten_ngon_ngu_<vi|en> (NutNgonNguCheDo.vue)
    const goc = join(process.cwd(), 'src')
    const tep = (readdirSync(goc, { recursive: true }) as string[])
      .filter(x => (x.endsWith('.ts') || x.endsWith('.vue')) && !x.endsWith('ngon-ngu.ts'))
    const dung = new Set<string>()
    for (const ten of tep)
      for (const m of readFileSync(join(goc, ten), 'utf8').matchAll(/'([a-z0-9_]+\.[a-z0-9_]+)'/g)) dung.add(m[1]!)
    // loi.* / dhq.loi_* / nd.loi422_* được tra qua bảng mã→khóa ngay trong ngon-ngu.ts (KHOA_THEO_MA_LOI…)
    const chet = Object.keys(CHU.vi).filter(k => !dung.has(k) && !k.startsWith('vo.trang_') && !k.startsWith('nut.ten_ngon_ngu_')
      && !k.startsWith('loi.') && !k.startsWith('dhq.loi_') && !k.startsWith('nd.loi422_'))
    expect(chet).toEqual([])
  })

  it('mặc định tiếng Việt; chu() thay tham số, thiếu tham số thì giữ {ten}', () => {
    expect(ganNgonNgu()).toBe('vi')
    expect(chu('vo.tim_trang')).toBe('Tìm trang')
    expect(chu('vo.khong_thay', { tu: 'abc' })).toBe('Không thấy gì khớp “abc”')
    expect(chu('vo.khong_thay')).toContain('{tu}')
  })

  it('định dạng số/ngày giờ theo ngôn ngữ đang chọn (#1046 đợt 61)', () => {
    expect(dinhDangSo(1234567)).toBe('1.234.567')
    expect(dinhDangSo(1.5, { maximumFractionDigits: 1 })).toBe('1,5')
    const ngay = new Date(2026, 11, 27, 14, 30)
    expect(dinhDangNgayGio(ngay, { day: '2-digit', month: '2-digit', year: 'numeric' })).toBe('27/12/2026')
    datNgonNgu('en')
    expect(dinhDangSo(1234567)).toBe('1,234,567')
    expect(dinhDangSo(1.5, { maximumFractionDigits: 1 })).toBe('1.5')
    expect(dinhDangNgayGio(ngay, { day: '2-digit', month: '2-digit', year: 'numeric' })).toBe('27/12/2026')
    expect(dinhDangNgayGio(ngay, { hour: '2-digit', minute: '2-digit' })).toContain('14:30')
  })

  it('nhãn còn cứng cuối template qua khóa, thuộc tính nhãn cứng mới bị chặn (#1046 đợt 62)', () => {
    expect(chu('dhq.zip_file')).toBe('File')
    expect(chu('bbd.file_dgn')).toBe('File .dgn')
    expect(chu('pkt.word')).toBe('Word')
    expect(chu('pkt.pdf')).toBe('PDF')
    expect(chu('rsbc.drive')).toBe('Drive')
    expect(chu('qtnd.gmail')).toBe('Gmail')
    expect(chu('rslh.ngay_placeholder')).toBe('dd/mm/yyyy')
    datNgonNgu('en')
    expect(chu('dhq.zip_file')).toBe('Selected file')
    expect(chu('bbd.file_dgn')).toBe('.dgn files')
    expect(chu('pkt.word')).toBe('Word')
    expect(chu('rsbc.drive')).toBe('Drive')
    // thuộc tính nhãn cứng còn lại chỉ là tên thương hiệu Bá Nin + ví dụ số/mã/địa chỉ mẫu
    const giu = new Set(['Bá Nin', '251, 260-262', '0', '226-228, 230', 'AB 12345678', 'ten@gmail.com', 'VPĐK', '05/11–30/11/2026'])
    const goc = join(process.cwd(), 'src')
    const tep = (readdirSync(goc, { recursive: true }) as string[]).filter(x => x.endsWith('.vue'))
    const viPham: string[] = []
    for (const ten of tep) {
      const nd = readFileSync(join(goc, ten), 'utf8')
      for (const m of nd.matchAll(/(?:^|\s)(?:label|title|placeholder|aria-label)="([^"{]+)"/g))
        if (!giu.has(m[1]!)) viPham.push(`${ten}: ${m[1]}`)
    }
    expect(viPham).toEqual([])
  })

  it('nhãn cột viết tắt còn cứng qua khóa, chữ template/nhãn cột cứng mới bị chặn (#1046 đợt 63)', () => {
    expect(chu('bang.stt')).toBe('STT')
    expect(chu('dcc.cot_sheet')).toBe('Sheet')
    expect(chu('nd.cot_pl')).toBe('PL')
    expect(chu('nd.cot_dien_tich')).toBe('DT (m²)')
    expect(chu('bbd.cot_file')).toBe('File')
    expect(chu('qttb.cot_gmail')).toBe('Gmail')
    expect(chu('dtt.ma_pdf')).toBe('<Mã>.pdf')
    expect(chu('tn.tripod_nhan', { ten: 'Pixel' })).toBe('Tripod: Pixel')
    expect(chu('tn.loai_gcn')).toBe('GCN')
    expect(chu('tn.loai_gt')).toBe('GT')
    datNgonNgu('en')
    expect(chu('bang.stt')).toBe('No.')
    expect(chu('nd.cot_pl')).toBe('Cls')
    expect(chu('nd.cot_dien_tich')).toBe('Area (m²)')
    expect(chu('dtt.ma_pdf')).toBe('<Code>.pdf')
    expect(chu('tn.tripod_nhan', { ten: 'Pixel' })).toBe('Tripod: Pixel')
    // chữ cứng trong template còn lại chỉ là tên thương hiệu Bá Nin + viết tắt ID
    const giu = new Set(['Bá Nin', 'ID'])
    const goc = join(process.cwd(), 'src')
    const tep = (readdirSync(goc, { recursive: true }) as string[])
    const viPham: string[] = []
    for (const ten of tep.filter(x => x.endsWith('.vue'))) {
      const nd = readFileSync(join(goc, ten), 'utf8').split('\n<template>').slice(1).join('\n<template>')
        .replace(/<!--.*?-->/gs, '')
      for (const m of nd.matchAll(/>([^<>{}]+)</g)) {
        const chuCung = m[1]!.replace(/\s+/g, ' ').trim()
        if (chuCung && /[A-Za-zÀ-ỹ]/.test(chuCung) && !giu.has(chuCung)) viPham.push(`${ten}: ${chuCung}`)
      }
    }
    // nhãn cột cứng nhan: '…' (khóa i18n có dấu chấm, phím tắt một ký tự được giữ)
    for (const ten of tep.filter(x => (x.endsWith('.vue') || x.endsWith('.ts')) && !x.endsWith('ngon-ngu.ts'))) {
      const nd = readFileSync(join(goc, ten), 'utf8')
      for (const m of nd.matchAll(/nhan: '([^']+)'/g))
        if (m[1]!.length > 1 && !m[1]!.includes('.')) viPham.push(`${ten}: nhan ${m[1]}`)
    }
    expect(viPham).toEqual([])
  })

  it('nhãn trạng thái máy chủ hiện theo ngôn ngữ, giá trị lạ giữ nguyên (#1046 đợt 64)', () => {
    expect(nhanTrangThaiThua('Có chủ')).toBe('Có chủ')
    expect(nhanTrangThaiThua('Không có trong danh sách phân loại')).toBe('Không có trong danh sách phân loại')
    expect(nhanTrangThaiDon('đã thu đơn')).toBe('đã thu đơn')
    expect(nhanInLai('chưa in')).toBe('chưa in')
    datNgonNgu('en')
    expect(nhanTrangThaiThua('Đã xác minh')).toBe('Verified')
    expect(nhanTrangThaiThua('Chưa có chủ')).toBe('No owner yet')
    expect(nhanTrangThaiThua('Đất UBND')).toBe('Commune authority land')
    expect(nhanTrangThaiThua('Cần rà soát')).toBe('Needs review')
    expect(nhanTrangThaiThua('Khác')).toBe('Other')
    expect(nhanTrangThaiThua('TDP khác')).toBe('Other residential group')
    expect(nhanTrangThaiDon('đã kiểm, chưa ký')).toBe('checked, not signed')
    expect(nhanInLai('đã in')).toBe('printed')
    expect(nhanTrangThaiThua('Trạng thái mới của máy chủ')).toBe('Trạng thái mới của máy chủ')
    expect(nhanTrangThaiDon('')).toBe('')
    expect(chu('bdo.chu_bac')).toBe('N')
  })

  it('nhãn trạng thái file .dgn + dòng Rà soát theo ngôn ngữ, giá trị lạ giữ nguyên (#1046 đợt 65)', () => {
    expect(nhanTrangThaiFile('Đã đọc')).toBe('Đã đọc')
    expect(nhanTrangThaiFile('Cần đọc lại')).toBe('Cần đọc lại')
    expect(nhanTrangThaiRs('Chưa kiểm')).toBe('Chưa kiểm')
    expect(nhanTrangThaiRs('Loại bỏ')).toBe('Loại bỏ')
    datNgonNgu('en')
    expect(nhanTrangThaiFile('Đã đọc')).toBe('Read')
    expect(nhanTrangThaiFile('Chưa đọc')).toBe('Not read yet')
    expect(nhanTrangThaiFile('Cần đọc lại')).toBe('Needs re-reading')
    expect(nhanTrangThaiFile('Đang đọc…')).toBe('Reading…')
    expect(nhanTrangThaiFile('Lỗi')).toBe('Error')
    expect(nhanTrangThaiRs('Chưa kiểm')).toBe('Not checked')
    expect(nhanTrangThaiRs('Đã kiểm')).toBe('Checked')
    expect(nhanTrangThaiRs('Loại bỏ')).toBe('Removed')
    expect(nhanTrangThaiFile('Trạng thái mới')).toBe('Trạng thái mới')
    expect(nhanTrangThaiRs('Khác lạ')).toBe('Khác lạ')
  })

  it('nhãn trạng thái hồ sơ chụp + nút thêm địa bàn + cột thôn báo cáo ngày theo ngôn ngữ (#1046 đợt 66)', () => {
    expect(nhanTrangThaiHoSo({ trang_thai: 'da_chuyen', ten_trang_thai: 'Đã chuyển' })).toBe('Đã chuyển')
    expect(nhanTrangThaiHoSo({ trang_thai: 'huy', ten_trang_thai: 'Đã hủy' })).toBe('Đã hủy')
    expect(nhanNutThemDiaBan()).toBe('Lưu')
    expect(nhanNutThemDiaBan('Tạo địa bàn')).toBe('Lưu')
    expect(nhanNutThemDiaBan('Chuyển sang')).toBe('Chuyển sang')
    expect(nhanNutThemDiaBan('Đưa lại')).toBe('Đưa lại')
    expect(chu('bcn.ten_thon_only')).toBe('Tên thôn')
    expect(chu('bcn.ten_tdp_only')).toBe('Tên TDP')
    datNgonNgu('en')
    expect(nhanTrangThaiHoSo({ trang_thai: 'da_chuyen', ten_trang_thai: 'Đã chuyển' })).toBe('Moved')
    expect(nhanTrangThaiHoSo({ trang_thai: 'huy', ten_trang_thai: 'Đã hủy' })).toBe('Cancelled')
    expect(nhanTrangThaiHoSo({ trang_thai: 'trung', ten_trang_thai: 'Trùng mã' })).toBe('Duplicate code')
    expect(nhanNutThemDiaBan()).toBe('Save')
    expect(nhanNutThemDiaBan('Chuyển sang')).toBe('Switch to it')
    expect(nhanNutThemDiaBan('Đưa lại')).toBe('Restore it')
    expect(chu('bcn.ten_thon_only')).toBe('Village name')
    expect(chu('bcn.ten_tdp_only')).toBe('Residential group name')
    expect(nhanTrangThaiHoSo({ trang_thai: 'moi', ten_trang_thai: 'Trạng thái mới' })).toBe('Trạng thái mới')
    expect(nhanNutThemDiaBan('Nút mới')).toBe('Nút mới')
  })

  it('nhãn ô số + thanh Tiến độ theo ngôn ngữ, nhãn lạ giữ nguyên (#1046 đợt 67)', () => {
    expect(nhanOSo('Thửa Bước 1')).toBe('Thửa Bước 1')
    expect(nhanOSo('Báo cáo Bước 5')).toBe('Báo cáo Bước 5')
    expect(nhanPhuOSo('còn 1.234 cần quy chủ')).toBe('còn 1.234 cần quy chủ')
    expect(nhanPhuOSo('còn 12')).toBe('còn 12')
    expect(nhanChuThanh('Quy chủ: 1/2 (50 %)')).toBe('Quy chủ: 1/2 (50 %)')
    expect(nhanChuThichThanh('hồ sơ quét đã có kết quả Bước 4')).toBe('hồ sơ quét đã có kết quả Bước 4')
    datNgonNgu('en')
    expect(nhanOSo('Thửa Bước 1')).toBe('Step 1 parcels')
    expect(nhanOSo('Hồ sơ quét')).toBe('Scanned records')
    expect(nhanOSo('Đã thu GCN (sổ)')).toBe('Certificates collected (register)')
    expect(nhanOSo('Báo cáo Bước 5')).toBe('Step 5 reports')
    expect(nhanPhuOSo('còn 1.234 cần quy chủ')).toBe('1.234 still need ownership')
    expect(nhanPhuOSo('còn 12')).toBe('12 left')
    expect(nhanPhuOSo('34 hồ sơ đã bàn giao')).toBe('34 records handed over')
    expect(nhanPhuOSo('+5 ngoài phân loại')).toBe('+5 outside classification')
    expect(nhanChuThanh('Hồ sơ đã nộp: 3/4 (75 %)')).toBe('Records submitted: 3/4 (75 %)')
    expect(nhanChuThanh('Bàn giao: 1/1 (100 %)')).toBe('Handover: 1/1 (100 %)')
    expect(nhanChuThichThanh('dòng rà soát đã kiểm hoặc loại bỏ')).toBe('review rows checked or discarded')
    expect(nhanOSo('Ô mới')).toBe('Ô mới')
    expect(nhanPhuOSo('phụ mới')).toBe('phụ mới')
    expect(nhanChuThanh('Thanh mới: 1/2 (50 %)')).toBe('Thanh mới: 1/2 (50 %)')
    expect(nhanChuThichThanh('chú thích mới')).toBe('chú thích mới')
  })

  it('gợi ý ô số + câu chưa có kết quả Tiến độ theo ngôn ngữ (#1046 đợt 68)', () => {
    expect(nhanGoiYOSo('Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/')).toBe('Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/')
    expect(nhanGoiYOSo('Số file báo cáo đã xuất; 3/5 thôn đã có báo cáo')).toBe('Số file báo cáo đã xuất; 3/5 thôn đã có báo cáo')
    datNgonNgu('en')
    expect(nhanGoiYOSo('Thửa trong kết quả Bước 1, kể cả thửa UBND')).toContain('Step 1 result')
    expect(nhanGoiYOSo('Thửa trong kết quả Bước 1, kể cả thửa UBND: 1.234 có chủ (đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ), 56 cần quy chủ (đất ở / nông nghiệp chưa có chủ + UBND + đất khác)')).toContain('1.234 with an owner')
    expect(nhanGoiYOSo('Thư mục hồ sơ trong dau_vao/ho_so_quet/<thôn>/')).toContain('<village>')
    expect(nhanGoiYOSo('Hồ sơ đã có kết quả Bước 4 (tong_ket.json của phiên thôn)')).toContain('Step 4 result')
    expect(nhanGoiYOSo('Trạng thái Đã kiểm + Loại bỏ trên tổng dòng của các bảng rà soát')).toContain('Checked + Discarded')
    expect(nhanGoiYOSo('Số file báo cáo đã xuất; 3/5 thôn đã có báo cáo. Sổ bàn giao: 7 hồ sơ đã bàn giao, 2 hồ sơ đã kiểm chờ bàn giao')).toContain('3/5 villages')
    expect(nhanGoiYOSo('Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu); sổ 100 thửa, 9 đã nộp đơn ĐKĐĐ. Sheet HỒ SƠ OCR — thửa có hồ sơ mà không có trong danh sách phân loại, tính riêng: 4 thửa, 1 đã thu GCN')).toContain('register of 100 parcels')
    expect(nhanGoiYOSo('Dòng Đã thu GCN trong sheet THEO DÕI của sổ (danh sách phân loại ban đầu; Bước 5 tự đánh dấu) — chưa có sổ theo dõi')).toContain('no tracking register yet')
    expect(nhanCauTienDo('Địa bàn chưa có kết quả bước nào — chạy Bước 1 ở trang Chạy bước Excel hoặc Bước 4 ở trang Chạy bước OCR rồi quay lại.')).toContain('no step results yet')
    expect(nhanGoiYOSo('gợi ý mới')).toBe('gợi ý mới')
    expect(nhanCauTienDo('câu mới')).toBe('câu mới')
  })

  it('nhãn biểu đồ + tab Theo thời gian Tiến độ theo ngôn ngữ (#1046 đợt 69)', () => {
    const bd = { truc_nhom: 'Thôn', truc_so: 'Hồ sơ quét', thu_tu: ['Mỏ Thổ', '(chưa gán thôn)'], loai: ['Đã OCR', 'Chưa OCR'],
      mau: ['#0d0d0d', '#e0e0e0'], dong: [{ nhom: 'Mỏ Thổ', loai: 'Đã OCR', so: 3 }, { nhom: '(chưa gán thôn)', loai: 'Chưa OCR', so: 1 }] }
    expect(nhanBieuDoTienDo(bd, 'Xã')).toEqual(bd)
    expect(nhanBieuDoTienDo(bd).truc_nhom).toBe('Thôn / TDP')
    expect(nhanBieuDoTienDo(bd, 'Phường').truc_nhom).toBe('TDP')
    expect(nhanSuKien('Hồ sơ OCR mới')).toBe('Hồ sơ OCR mới')
    expect(nhanDonVi('lần')).toBe('lần')
    expect(nhanTrucSo('Cộng dồn (hồ sơ)')).toBe('Cộng dồn (hồ sơ)')
    expect(nhanCauMotMoc('Mới có một mốc (27/12/2026): dòng đã kiểm 10, đã thu GCN 2, hồ sơ đã OCR 5. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ.')).toContain('Mới có một mốc (27/12/2026)')
    datNgonNgu('en')
    const en = nhanBieuDoTienDo(bd, 'Xã')
    expect(en.truc_nhom).toBe('Village')
    expect(en.truc_so).toBe('Scanned records')
    expect(en.thu_tu).toEqual(['Mỏ Thổ', '(no village assigned)'])
    expect(en.loai).toEqual(['OCR done', 'Not OCR yet'])
    expect(en.dong[0]).toEqual({ nhom: 'Mỏ Thổ', loai: 'OCR done', so: 3 })
    expect(nhanBieuDoTienDo({ truc_nhom: 'Nhóm', truc_so: 'Thửa', thu_tu: ['Đất ở', 'Đất nông nghiệp'], loai: ['Có chủ', 'Chưa quy chủ'], mau: [], dong: [] }).thu_tu)
      .toEqual(['Residential land', 'Agricultural land'])
    expect(nhanSuKien('Lần xuất báo cáo Bước 5')).toBe('Step 5 report exports')
    expect(nhanDonVi('hồ sơ')).toBe('records')
    expect(nhanDonVi('lần')).toBe('exports')
    expect(nhanTrucSo('Hồ sơ OCR mới (hồ sơ)')).toBe('New OCR records (records)')
    expect(nhanTrucSo('Cộng dồn (lần)')).toBe('Cumulative (exports)')
    expect(nhanCotKy([{ khoa: 'ky', nhan: 'Kỳ' }, { khoa: 'da_kiem', nhan: 'Dòng đã kiểm' }, { khoa: 'da_ocr', nhan: 'Hồ sơ đã OCR' }]).map(c => c.nhan))
      .toEqual(['Period', 'Checked rows', 'Records OCR-processed'])
    expect(nhanCauMotMoc('Mới có một mốc (27/12/2026): dòng đã kiểm 10, đã thu GCN 2, hồ sơ đã OCR 5. Từ ngày mai mở trang mới có đường theo ngày và bảng tăng theo kỳ.'))
      .toContain('Only one snapshot so far (27/12/2026): 10 review rows checked')
    expect(nhanChuThichKy('Tăng trong tuần (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)')).toContain('Increase within the week')
    expect(nhanChuThichKy('Tăng trong tháng (mốc cuối kỳ trừ mốc cuối kỳ trước; kỳ đầu bằng 0)')).toContain('Increase within the month')
    expect(nhanSuKien('Nhãn mới')).toBe('Nhãn mới')
    expect(nhanDonVi('đơn vị mới')).toBe('đơn vị mới')
    expect(nhanCauMotMoc('câu mới')).toBe('câu mới')
    expect(nhanChuThichKy('chú thích mới')).toBe('chú thích mới')
  })

  it('giá trị dòng bốn bảng Tiến độ theo ngôn ngữ (#1046 đợt 70)', () => {
    const phanLoai = [{ nhom: 'Đất ở', so_thua: 3 }, { nhom: 'Tổng', so_thua: 9 }]
    const theoTo = [{ thon: 'Mỏ Thổ', so_thua: 3 }, { thon: '(chưa gán thôn)', so_thua: 1 }]
    const thon = [{ thon: 'Mỏ Thổ', don: '12 hồ sơ, 3 dòng chưa kiểm', bao_cao_gan_nhat: '27/12/2026 08:00 · chưa đạt',
      viec: 'Rà soát 4 dòng Chưa kiểm ở trang Rà soát OCR. Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR.' }]
    const diaBan = [{ ten: 'Việt Yên', thua_buoc1: '28.631 — 19.004 có chủ / 9.627 cần quy chủ', da_thu_gcn: 'chưa có sổ',
      ngoai_phan_loai: '5 thửa, 2 đã thu GCN', cap_nhat: 'chưa có dữ liệu' }]
    expect(nhanDongPhanLoai(phanLoai)).toEqual(phanLoai)
    expect(nhanDongTheoTo(theoTo)).toEqual(theoTo)
    expect(nhanDongThon(thon)).toEqual(thon)
    expect(nhanDongDiaBan(diaBan)).toEqual(diaBan)
    datNgonNgu('en')
    expect(nhanDongPhanLoai(phanLoai).map(d => d.nhom)).toEqual(['Residential land', 'Total'])
    expect(nhanDongTheoTo(theoTo).map(d => d.thon)).toEqual(['Mỏ Thổ', '(no village assigned)'])
    const thonEn = nhanDongThon(thon)[0]!
    expect(thonEn.don).toBe('12 records, 3 unchecked rows')
    expect(thonEn.bao_cao_gan_nhat).toBe('27/12/2026 08:00 · not passed')
    expect(thonEn.viec).toContain('Review 4 Unchecked rows')
    expect(thonEn.viec).toContain('No report exported yet')
    expect(nhanDongThon([{ viec: 'Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR.' }])[0]!.viec).toContain('Step 4 is not finished')
    expect(nhanDongThon([{ viec: 'Còn 7 hồ sơ đã kiểm chờ bàn giao — xuất Bước 5 (Phạm vi: chỉ hồ sơ chưa bàn giao), mang đi rồi bấm Đánh dấu đã bàn giao ở bảng Báo cáo đã xuất.' }])[0]!.viec).toContain('7 checked records still await handover')
    expect(nhanDongThon([{ viec: 'Đã bàn giao hết 9 hồ sơ đã kiểm.' }])[0]!.viec).toContain('All 9 checked records')
    expect(nhanDongThon([{ bao_cao_gan_nhat: '27/12/2026 08:00 · đạt' }])[0]!.bao_cao_gan_nhat).toBe('27/12/2026 08:00 · passed')
    const diaBanEn = nhanDongDiaBan(diaBan)[0]!
    expect(diaBanEn.thua_buoc1).toBe('28.631 — 19.004 with an owner / 9.627 needing ownership')
    expect(diaBanEn.da_thu_gcn).toBe('no register yet')
    expect(diaBanEn.ngoai_phan_loai).toBe('5 parcels, 2 certificates collected')
    expect(diaBanEn.cap_nhat).toBe('no data yet')
    expect(nhanDongPhanLoai([{ nhom: 'Nhóm mới' }])[0]!.nhom).toBe('Nhóm mới')
    expect(nhanDongThon([{ don: 'đơn mới', viec: 'việc mới.' }])[0]).toEqual({ don: 'đơn mới', viec: 'việc mới.' })
    expect(nhanDongDiaBan([{ thua_buoc1: 'chuỗi mới', cap_nhat: '27/12/2026 08:00' }])[0]).toEqual({ thua_buoc1: 'chuỗi mới', cap_nhat: '27/12/2026 08:00' })
  })

it('nhãn dòng loại đất + bảng phụ + ghi chú phân khai Báo cáo ngày theo ngôn ngữ (#1046 đợt 71)', () => {
    const dong = ['Đất ở có chủ', 'Đất ở không chủ', 'Đất NN có chủ', 'Đất NN không chủ', 'Đất khác có chủ',
      'Đất khác không có chủ', 'Chưa khớp danh sách phân khai']
    const ghiChu = 'Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo thôn dựa trên tờ bản đồ của thôn (Phân khai 2026 / 2027 nhập tay nếu chia theo năm, không cộng vào tổng). Danh sách có 28.631 thửa; 120 thửa ở tờ chung của nhiều thôn tính cho mọi thôn có tờ đó nên cộng các thôn ra 28.751 — dòng TỔNG CỘNG ghi số thửa không trùng: 28.631; 45 thửa ở tờ chưa gán thôn chưa tính cho thôn nào. 67 thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài phân khai: 10 thửa chưa có tờ / thửa bản đồ địa chính, 57 thửa ở tờ không có trong danh sách. Các thửa này tính riêng ở khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm (chi tiết ở sheet LƯU Ý).'
    expect(dong.map(nhanDongLoaiDat)).toEqual(dong)
    expect(['Tờ bản đồ thôn cũ', 'Quy đổi tờ bản đồ', 'Lưu ý'].map(nhanBangPhu))
      .toEqual(['Tờ bản đồ thôn cũ', 'Quy đổi tờ bản đồ', 'Lưu ý'])
    expect(nhanGhiChuPhanKhai(ghiChu)).toBe(ghiChu)
    const ghiChuTdp = ghiChu.replaceAll('thôn', 'TDP')
    expect(nhanGhiChuPhanKhai(ghiChuTdp)).toBe(ghiChuTdp)
    const ghiChuDacKhu = ghiChu.replaceAll('thôn', 'thôn / TDP')
    expect(nhanGhiChuPhanKhai(ghiChuDacKhu)).toBe(ghiChuDacKhu)
    datNgonNgu('en')
    expect(dong.map(nhanDongLoaiDat)).toEqual(['Residential land with an owner', 'Residential land without an owner',
      'Agricultural land with an owner', 'Agricultural land without an owner', 'Other land with an owner',
      'Other land without an owner', 'Not matched to the allocation list'])
    expect(['TỜ BẢN ĐỒ THÔN CŨ', 'QUY ĐỔI TỜ BẢN ĐỒ', 'LƯU Ý'].map(nhanBangPhu))
      .toEqual(['Old village map sheets', 'Map sheet conversion', 'Notes'])
    const en = nhanGhiChuPhanKhai(ghiChu)
    expect(en).toContain('The list has 28.631 parcels')
    expect(en).toContain('120 parcels on sheets shared by several villages')
    expect(en).toContain('45 parcels on sheets not assigned to any village')
    expect(en).toContain('67 parcels in collected records do not match')
    expect(en).toContain('10 parcels with no cadastral map sheet / parcel number yet')
    expect(en).toContain('57 parcels on a sheet that is not in the list')
    const enTdp = nhanGhiChuPhanKhai(ghiChuTdp)
    expect(enTdp).toContain('split by residential group')
    expect(enTdp).toContain('shared by several residential groups')
    expect(enTdp).toContain('not assigned to any residential group')
    expect(nhanDongLoaiDat('Đất mới')).toBe('Đất mới')
    expect(nhanBangPhu('Sheet mới')).toBe('Sheet mới')
    expect(nhanGhiChuPhanKhai('ghi chú mới')).toBe('ghi chú mới')
  })

  it('chú thích + cột bảng phụ Báo cáo ngày theo ngôn ngữ (#1046 đợt 72)', () => {
    const chuThich = [
      'Tờ hiện hành: số tờ bản đồ địa chính đang dùng (2 cấp) — Tổng phân khai của thôn đếm thửa theo các tờ này. Tờ của thôn cũ: số tờ theo xã cũ, trước quy đổi (3 cấp); bảng quy đổi ở sheet QUY ĐỔI TỜ BẢN ĐỒ. Địa bàn chưa khai thôn cũ gộp vào thôn.',
      'Tờ hiện hành = tờ theo xã cũ + số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số. Xã cũ mặc định của thôn: Mỏ Thổ → Bích Động, Đức Liễn → Minh Đức.',
      'Ghi lại mỗi lượt cập nhật — lượt gần nhất: 27/12/2026. Dòng "Tờ …" dưới một lưu ý là số thửa của từng tờ.',
    ]
    const cot = ['Thôn / TDP', 'Tờ hiện hành của thôn (2 cấp)', 'Thôn cũ gộp vào', 'Xã cũ',
      'Tờ của thôn cũ (số tờ xã cũ, 3 cấp)', 'Tờ hiện hành tương ứng (sau quy đổi)', 'Tờ theo xã cũ (3 cấp)',
      'Cộng thêm', 'Tờ hiện hành (2 cấp)', 'Tờ đã đánh lại số thửa (số hiện hành)', 'Lưu ý', 'Số thửa', 'Giải thích']
      .map((nhan, j) => ({ khoa: `c${j}`, nhan }))
    expect(chuThich.map(nhanChuThichBangPhu)).toEqual(chuThich)
    expect(nhanCotBangPhu(cot).map(c => c.nhan)).toEqual(cot.map(c => c.nhan))
    datNgonNgu('en')
    expect(nhanChuThichBangPhu(chuThich[0]!)).toContain('Current sheets: the cadastral map sheet numbers in use')
    expect(nhanChuThichBangPhu(chuThich[0]!)).toContain('has not declared old villages merged into villages yet')
    expect(nhanChuThichBangPhu(chuThich[1]!)).toContain('Default old commune by village: Mỏ Thổ → Bích Động, Đức Liễn → Minh Đức.')
    expect(nhanChuThichBangPhu(chuThich[2]!)).toContain('most recent run: 27/12/2026')
    expect(nhanCotBangPhu(cot).map(c => c.nhan)).toEqual(['Village / residential group',
      'Village current sheets (2 levels)', 'Old village merged in', 'Old commune',
      'Old-village sheets (old-commune sheet numbers, 3 levels)', 'Corresponding current sheets (after conversion)',
      'Old-commune sheets (3 levels)', 'Added number', 'Current sheets (2 levels)',
      'Sheets with renumbered parcels (current numbers)', 'Notes', 'Parcels', 'Explanation'])
    expect(nhanChuThichBangPhu('chú thích mới')).toBe('chú thích mới')
    expect(nhanCotBangPhu([{ khoa: 'c0', nhan: 'Cột mới' }])[0]!.nhan).toBe('Cột mới')
  })

  it('giá trị dòng bảng phụ Báo cáo ngày theo ngôn ngữ (#1046 đợt 73)', () => {
    const luuY = { ten: 'LƯU Ý', chu_thich: '', cot: [], dong: [
      { c1: 'Thửa ở tờ chưa gán thôn', c2: '45', c3: 'Tờ 12, 13 chưa gán cho thôn nào nên thửa ở các tờ này không tính vào Tổng phân khai của thôn nào và không nằm trong dòng TỔNG CỘNG. Cách xử lý: gán tờ bản đồ cho từng TDP ở trang Quản trị rồi cập nhật lại báo cáo.' },
      { c1: 'Tờ 12', c2: '30', c3: '' },
      { c1: 'Thửa ở tờ chung của nhiều thôn', c2: '120', c3: 'Tính cho mọi thôn có tờ đó (như Bước 1 chế độ Tách theo thôn): cộng Tổng phân khai các thôn ra 28.751, dòng TỔNG CỘNG ghi số thửa không trùng 28.631.' },
      { c1: 'Thửa trên hồ sơ chưa khớp danh sách phân khai', c2: '67', c3: 'Hồ sơ đã thu nhưng thửa chưa khớp được với danh sách phân loại Bước 1 — chưa chắc nằm ngoài phân khai, xem ba lý do bên dưới. Tính riêng ở dòng / khối Chưa khớp danh sách phân khai, không tính vào Còn phải làm.' },
      { c1: 'Chưa có tờ / thửa bản đồ địa chính', c2: '10', c3: 'Ô tờ / thửa bản đồ địa chính của dòng rà soát còn trống (hồ sơ GCN: cột V, W; đơn: cột T, U) nên chưa có gì để so với danh sách — điền ở trang Rà soát OCR rồi cập nhật lại.' },
      { c1: 'Thôn chưa có số liệu', c2: '', c3: 'Mỏ Thổ, Đức Liễn — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet của thôn giữ nguyên.' },
      { c1: 'Không có lưu ý', c2: '', c3: 'lưu ý mới' },
    ] }
    const khac = { ten: 'QUY ĐỔI TỜ BẢN ĐỒ', chu_thich: '', cot: [], dong: [{ c1: '(cả địa bàn)' }, { c1: '(chưa khai)' }, { c1: 'Bích Động' }] }
    expect(nhanDongBangPhu(luuY)).toEqual(luuY.dong)
    expect(nhanDongBangPhu(khac)).toEqual(khac.dong)
    datNgonNgu('en')
    const en = nhanDongBangPhu(luuY)
    expect(en[0]!.c1).toBe('Parcels on sheets not assigned to a village')
    expect(en[0]!.c3).toContain('Sheets 12, 13 are not assigned to any village')
    expect(en[0]!.c3).toContain('assign map sheets to each residential group on the Admin page')
    expect(en[1]!.c1).toBe('Sheet 12')
    expect(en[2]!.c3).toContain('add up to 28.751')
    expect(en[2]!.c3).toContain('shows 28.631 distinct parcels')
    expect(en[3]!.c1).toBe('Parcels in records not matched to the allocation list')
    expect(en[4]!.c1).toBe('No cadastral map sheet / parcel number yet')
    expect(en[4]!.c3).toContain('columns V, W')
    expect(en[5]!.c3).toContain('Mỏ Thổ, Đức Liễn — no parcels in the classification list')
    expect(en[6]).toEqual({ c1: 'No notes', c2: '', c3: 'lưu ý mới' })
    expect(nhanDongBangPhu(khac).map(d => d.c1)).toEqual(['(whole locality)', '(not declared)', 'Bích Động'])
    // #1677: sheet LƯU Ý của phường / đặc khu ghi TDP / thôn / TDP — nhãn + giải thích dịch đúng, vi giữ nguyên
    const luuYCap = { ten: 'LƯU Ý', chu_thich: '', cot: [], dong: [
      { c1: 'Thửa ở tờ chưa gán TDP', c2: '2', c3: 'Tờ 9 chưa gán cho TDP nào nên thửa ở các tờ này không tính vào Tổng phân khai của TDP nào và không nằm trong dòng TỔNG CỘNG. Cách xử lý: gán tờ bản đồ cho từng TDP ở trang Quản trị rồi cập nhật lại báo cáo.' },
      { c1: 'Thửa ở tờ chung của nhiều TDP', c2: '3', c3: 'Tính cho mọi TDP có tờ đó (như Bước 1 chế độ Tách theo thôn): cộng Tổng phân khai các TDP ra 8, dòng TỔNG CỘNG ghi số thửa không trùng 5.' },
      { c1: 'Trùng thửa của danh sách nhưng ở tờ của TDP khác', c2: '1', c3: 'Số tờ + số thửa trên hồ sơ trùng một thửa của danh sách, nhưng tờ đó thuộc TDP khác với TDP đã thu hồ sơ (không phải tờ chung với TDP ấy) — thường do giấy ghi số tờ theo xã cũ, trùng số với tờ hiện hành của TDP khác; chưa coi là khớp, cần đối chiếu từng hồ sơ.' },
      { c1: 'Thửa trên hồ sơ không xác định được thôn / TDP', c2: '1', c3: 'Tờ chưa gán thôn / TDP và phiên OCR không mang tên thôn / TDP: không tính vào báo cáo.' },
      { c1: 'TDP chưa có số liệu', c2: '', c3: 'Tự — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet của TDP giữ nguyên.' },
    ] }
    const enCap = nhanDongBangPhu(luuYCap)
    expect(enCap[0]!.c1).toBe('Parcels on sheets not assigned to a residential group')
    expect(enCap[0]!.c3).toContain('not assigned to any residential group')
    expect(enCap[1]!.c1).toBe('Parcels on sheets shared by several residential groups')
    expect(enCap[1]!.c3).toContain('Counted for every residential group with that sheet')
    expect(enCap[2]!.c1).toBe('Matches a parcel in the list but on a sheet of another residential group')
    expect(enCap[2]!.c3).toContain('belongs to a different residential group')
    expect(enCap[3]!.c1).toBe('Parcels in records with no identifiable village / residential group')
    expect(enCap[4]!.c1).toBe('Residential groups with no data yet')
    expect(enCap[4]!.c3).toContain('the residential group sheet is kept unchanged')
    datNgonNgu('vi')
    expect(nhanDongBangPhu(luuYCap)).toEqual(luuYCap.dong)
  })


  it('tên cột Rà soát OCR máy chủ trả theo ngôn ngữ (#1046 đợt 74)', () => {
    const ten = ['Số phát hành GCN', 'Ngày cấp GCN', 'Số vào sổ GCN', 'Họ và tên', 'Số định danh / CCCD', 'Ngày sinh', 'Giới tính',
      'Địa chỉ thường trú', 'Pháp nhân trên GCN', 'Vai trò pháp nhân', 'Tên người SD hiện tại', 'CCCD người SD hiện tại',
      'Địa chỉ người SD hiện tại (2 cấp)', 'Lý do thay đổi', 'Số tờ ghi trên GCN', 'Số thửa ghi trên GCN', 'Số tờ BĐĐC',
      'Số thửa BĐĐC', 'Địa chỉ thửa đất', 'Loại đất 1', 'Diện tích 1', 'Nguồn gốc 1', 'Loại đất 2', 'Diện tích 2',
      'Nguồn gốc 2', 'Loại đất 3', 'Diện tích 3', 'Nguồn gốc 3', 'Phân loại thửa đất', 'Số CMND trên GCN']
    expect(ten.map(nhanTenCotRs)).toEqual(ten)
    expect(nhanTenCotRs('Cột mới')).toBe('Cột mới')
    datNgonNgu('en')
    expect(ten.map(nhanTenCotRs)).toEqual(['Certificate serial number', 'Certificate issue date', 'Certificate registry number',
      'Full name', 'ID / citizen ID number', 'Date of birth', 'Gender', 'Permanent address', 'Legal entity on certificate',
      'Legal entity role', 'Current land user name', 'Current land user citizen ID', 'Current land user address (2 tiers)',
      'Reason for change', 'Map sheet number on certificate', 'Parcel number on certificate', 'Cadastral map sheet number',
      'Cadastral parcel number', 'Parcel address', 'Land type 1', 'Area 1', 'Origin 1', 'Land type 2', 'Area 2', 'Origin 2',
      'Land type 3', 'Area 3', 'Origin 3', 'Parcel classification', 'Old ID number on certificate'])
    expect(['Họ tên', 'Địa chỉ thửa', 'Mã', 'Tờ', 'Thửa', 'Cột mới'].map(nhanTenCotRs))
      .toEqual(['Full name', 'Parcel address', 'Certificate serial number', 'Map sheet number on certificate', 'Parcel number on certificate', 'Cột mới'])
  })

  it('lý do không xóa dòng + cảnh báo Ép chạy lại Rà soát OCR theo ngôn ngữ (#1046 đợt 75)', () => {
    const lyDo = ['Dòng không có ID dòng — xóa bằng Excel.',
      'HS1#0 là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.',
      'HS1#2 là dòng máy đọc cuối cùng của hồ sơ HS1: xóa thì lần OCR mới sau Bước 4 thêm lại cả hồ sơ — đặt Loại bỏ thay vì xóa.']
    const canhBao = ['Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại) — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó.',
      'Phiên này đang chờ máy thợ OCR lại toàn bộ (Ép chạy lại) — xong thì bảng hiện tại được cất thành bảng cũ và có bảng mới. Chờ OCR xong rồi làm trên bảng mới, hoặc hủy việc OCR đó.']
    expect(lyDo.map(nhanLyDoKhongXoaRs)).toEqual(lyDo)
    expect(canhBao.map(nhanCanhBaoPhienRs)).toEqual(canhBao)
    expect(nhanLyDoKhongXoaRs('lý do mới')).toBe('lý do mới')
    expect(nhanCanhBaoPhienRs('cảnh báo mới')).toBe('cảnh báo mới')
    datNgonNgu('en')
    expect(lyDo.map(nhanLyDoKhongXoaRs)).toEqual(['Row has no row ID — delete it in Excel.',
      'HS1#0 is the waiting row of a record that failed OCR — Step 4 sets it to Removed when re-OCR runs; if not needed, set it to Removed.',
      'HS1#2 is the last machine-read row of record HS1: deleting it makes the next OCR run after Step 4 add the whole record again — set it to Removed instead of deleting.'])
    expect(canhBao.map(nhanCanhBaoPhienRs).map(c => c.split(' — ')[0])).toEqual([
      'A worker is re-OCR-ing this whole session (Force re-run)',
      'This session is waiting for a worker to re-OCR it entirely (Force re-run)'])
    expect(nhanLyDoKhongXoaRs('lý do mới')).toBe('lý do mới')
  })

  it('chuỗi máy chủ màn Đổi tên theo mã GCN theo ngôn ngữ (#1046 đợt 76)', () => {
    const tt: [string, string][] = [['chua_doc', 'Chưa đọc'], ['da_dung', 'Đã đúng tên'], ['chac', 'Chắc'],
      ['can_kiem', 'Cần kiểm'], ['khong_ma', 'Chưa có mã'], ['sua_tay', 'Sửa tay'], ['ma_sai', 'Mã gõ sai dạng'],
      ['trung', 'Trùng tên mới'], ['trung_chuyen', 'Trùng mã — chuyển vào _trung'], ['da_tach', 'Đã tách']]
    const ghiChu = ['Chữ mờ, máy đọc không chắc', 'Model OCR đọc khác: CL 540198', 'Đã tách thành CI540241.pdf',
      'Thư mục đã có file CI540241.pdf', 'Cùng mã với 1.pdf, 2.pdf', 'Cùng mã với 1.pdf — chuyển vào _trung',
      'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241']
    const tomTatKh = 'Sẽ đổi tên **3** file · tách **1** GCN ra file riêng (file gốc tách đủ mọi GCN thì chuyển vào thư mục _goc) · chuyển **2** file trùng mã vào thư mục _trung · 4 dòng Cần kiểm chưa tick · 5 chưa có mã · 1 mã gõ sai dạng · 2 trùng tên mới · 6 đã đúng tên · 7 GCN đã tách · 8 chưa đọc'
    const tomTatDoc = '**Nhật ký đọc mã** — đã đọc **10/12** file · ra mã **9** (Chắc 7, Cần kiểm 2) · không ra mã **1** · tổng **5 phút 10 giây**, trung bình 2,5 giây/trang (124 trang) (2 file đọc trước đó chưa đo thời gian)'
    const ketQuaDoc = ['File gộp 3 GCN — đọc ra mã 2 (chắc 1); mỗi GCN một dòng ở bảng dưới', 'Đã đổi tên theo mã CI 540241',
      'Chắc', 'Cần kiểm: Chỉ một lần đọc ra mã', 'Chưa có mã: Không thấy bìa GCN ở trang nào của file']
    const ketQuaDoi = ['Đã đổi', 'Đã tách ra file riêng', 'Trùng mã với CI540241.pdf — đã chuyển vào _trung',
      'Không đổi: thư mục đã có file cùng tên', 'Không tách: file đang mở ở chương trình khác',
      'Đã tách đủ 3 GCN — file gốc chuyển vào _goc', 'Đã tách đủ 3 GCN nhưng không chuyển được file gốc: máy không cho chuyển file']
    const thanhCong = 'Đã đổi tên 3 file, tách 1 GCN ra file riêng (chuyển 1 file gốc đã tách đủ vào thư mục _goc), chuyển 2 file trùng mã vào thư mục _trung — nhật ký của lần này: nhat_ky_doi_ten_20261227_070000.xlsx.'
    const canhBao = ['Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.',
      'Model OCR không trả lời nên 2 file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi lại được thì bấm Đọc mã để hỏi tiếp.',
      'Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.',
      'Đã đổi tên 3 file nhưng chưa ghi được bộ nhớ mã đã duyệt (lần đọc sau máy sẽ đề xuất lại mã máy đọc cho các file vừa đổi) và file nhật ký của lần này — thư mục / ổ đĩa không ghi được (đầy, chỉ đọc, file đang mở)']
    const cauMay = 'Máy thợ: AMD Ryzen 9 · 8 nhân / 16 luồng CPU · RAM 32 GB (đang trống 12,5 GB) · đọc mã bằng **card màn hình (GPU, CUDA)**, CPU nhẹ. Gợi ý đọc **4** luồng song song, tối đa **8** (mỗi luồng đọc chiếm khoảng một nhân CPU và 1,5 GB RAM — máy cần làm việc khác thì giảm xuống, đọc chậm hơn). Đã đo trên máy thợ: 2 luồng 3,1 giây/trang (124 trang) · 4 luồng 2,5 giây/trang (124 trang). Gợi ý lấy mức nhanh nhất đã đo.'
    expect(tt.map(([k, nhan]) => nhanTinhTrangDoiTen(k, nhan))).toEqual(tt.map(([, nhan]) => nhan))
    expect(ghiChu.map(nhanGhiChuDoiTen)).toEqual(ghiChu)
    expect(nhanTenDongDoiTen('001.pdf (trang 3–4)')).toBe('001.pdf (trang 3–4)')
    expect(nhanTomTatKeHoachDoiTen(tomTatKh)).toBe(tomTatKh)
    expect(nhanTomTatDocDoiTen(tomTatDoc)).toBe(tomTatDoc)
    expect(ketQuaDoc.map(nhanKetQuaDocDoiTen)).toEqual(ketQuaDoc)
    expect([nhanODocDoiTen('3 GCN'), nhanODocDoiTen('12 trang')]).toEqual(['3 GCN', '12 trang'])
    expect(ketQuaDoi.map(nhanKetQuaDoiTen)).toEqual(ketQuaDoi)
    expect(nhanThanhCongDoiTen(thanhCong)).toBe(thanhCong)
    expect(nhanLoiSauViecDoiTen('Không đổi được 1.pdf → CI540241.pdf: không còn file này trong thư mục.'))
      .toBe('Không đổi được 1.pdf → CI540241.pdf: không còn file này trong thư mục.')
    expect(canhBao.map(nhanCanhBaoDoiTen)).toEqual(canhBao)
    expect(nhanCauMayDoiTen(cauMay)).toBe(cauMay)
    expect(nhanTinhTrangDoiTen('moi', 'Tình trạng mới')).toBe('Tình trạng mới')
    expect(nhanGhiChuDoiTen('ghi chú mới')).toBe('ghi chú mới')
    datNgonNgu('en')
    expect(tt.map(([k, nhan]) => nhanTinhTrangDoiTen(k, nhan))).toEqual(['Not read yet', 'Already correctly named',
      'Confident', 'Needs checking', 'No code yet', 'Edited manually', 'Code typed in the wrong format',
      'Duplicate new name', 'Duplicate code — move into _trung', 'Already split'])
    expect(ghiChu.map(nhanGhiChuDoiTen)).toEqual(['Blurry text, the machine is not confident',
      'OCR model read a different code: CL 540198', 'Already split into CI540241.pdf',
      'The folder already has file CI540241.pdf', 'Same code as 1.pdf, 2.pdf',
      'Same code as 1.pdf — move into _trung', 'A code is 1–2 letters then 6 or 8 digits, e.g. CI 540241'])
    expect(nhanTenDongDoiTen('001.pdf (trang 3–4)')).toBe('001.pdf (page 3–4)')
    expect(nhanTomTatKeHoachDoiTen(tomTatKh)).toContain('Will rename **3** files')
    expect(nhanTomTatKeHoachDoiTen(tomTatKh)).toContain('4 Needs checking rows not ticked')
    expect(nhanTomTatDocDoiTen(tomTatDoc)).toContain('**Code-read log** — read **10/12** files')
    expect(nhanTomTatDocDoiTen(tomTatDoc)).toContain('total **5 minutes 10 seconds**, average 2,5 seconds/page (124 pages)')
    expect(ketQuaDoc.map(nhanKetQuaDocDoiTen)).toEqual([
      'Merged file with 3 certificates — codes read for 2 (confident 1); one row per certificate in the table below',
      'Already renamed by code CI 540241', 'Confident', 'Needs checking: Only one read produced a code',
      'No code yet: No certificate cover found on any page of the file'])
    expect([nhanODocDoiTen('3 GCN'), nhanODocDoiTen('12 trang')]).toEqual(['3 certificates', '12 pages'])
    expect(ketQuaDoi.map(nhanKetQuaDoiTen)).toEqual(['Renamed', 'Split into a separate file',
      'Same code as CI540241.pdf — moved into _trung', 'Not renamed: the folder already has a file with the same name',
      'Not split: the file is open in another program', 'All 3 certificates split — original file moved into _goc',
      'All 3 certificates split but the original file could not be moved: the machine would not move the file'])
    expect(nhanNguonMaDoiTen('Máy đọc')).toBe('Machine read')
    expect(nhanThanhCongDoiTen(thanhCong)).toContain('Renamed 3 files, split 1 certificates into separate files')
    expect(nhanThanhCongDoiTen(thanhCong)).toContain('log for this run: nhat_ky_doi_ten_20261227_070000.xlsx.')
    expect(nhanLoiSauViecDoiTen('Không đổi được 1.pdf → CI540241.pdf: không còn file này trong thư mục.'))
      .toBe('Could not rename 1.pdf → CI540241.pdf: this file is no longer in the folder.')
    expect(canhBao.map(nhanCanhBaoDoiTen)[3]).toContain('Renamed 3 files but could not write the approved-code memory')
    expect(canhBao.map(nhanCanhBaoDoiTen)[3]).toContain('and the log file for this run')
    expect(nhanCauMayDoiTen(cauMay)).toContain('Worker machine: AMD Ryzen 9 · 8 cores / 16 CPU threads')
    expect(nhanCauMayDoiTen(cauMay)).toContain('2 threads 3,1 seconds/page (124 pages)')
    expect(nhanGhiChuDoiTen('ghi chú mới')).toBe('ghi chú mới')
  })

  it('ô số + gợi ý + câu tình trạng Bước 4 OCR theo ngôn ngữ (#1046 đợt 77)', () => {
    const oSo = ['Hồ sơ', 'Đã OCR', 'Chưa OCR xong', 'Đã làm (Biểu 1)', 'Có PDF mới', 'Chờ OCR']
    const goiY = ['Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ',
      'Hồ sơ có mã trong Biểu 1 Vũ Xá.xlsx — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)',
      'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn']
    const cau = ['Đơn vị có 12 hồ sơ, 0 đã OCR — lần này OCR 12 hồ sơ chưa OCR',
      'Đơn vị có 12 hồ sơ, 0 đã OCR — lần này OCR 12 hồ sơ.',
      'Đơn vị có 20 hồ sơ, 15 đã OCR (2 chưa OCR xong) — lần này OCR 3 hồ sơ chưa OCR + 2 hồ sơ OCR lại + 1 hồ sơ chọn OCR lại (bỏ 4 hồ sơ đã làm — Biểu 1)',
      'Đơn vị có 20 hồ sơ, 20 đã OCR — không có hồ sơ nào cần OCR (bỏ 4 hồ sơ đã làm — Biểu 1); ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, không OCR, không tốn hạn mức',
      'Đơn vị có 20 hồ sơ — Ép chạy lại: OCR lại tất cả 20 hồ sơ (cả 15 đã OCR); kết quả cũ của phiên ocr_vu_xa dời vào dot/ocr_vu_xa/_cu_<giờ>/ (không xóa)',
      'Đơn vị có 20 hồ sơ — Ép chạy lại: OCR lại 16 hồ sơ (cả 15 đã OCR) (bỏ 4 hồ sơ đã làm — Biểu 1); kết quả cũ của phiên ocr_vu_xa dời vào dot/ocr_vu_xa/_cu_<giờ>/ (không xóa)',
      'Thôn có 9 hồ sơ đơn, 4 đã OCR — lần này OCR 5 hồ sơ.',
      'Thôn có 9 hồ sơ đơn, 4 đã OCR — lần này OCR 9 hồ sơ (ép chạy lại).',
      'Đơn vị chưa có hồ sơ — bấm Đưa thư mục hồ sơ lên.']
    expect(oSo.map(nhanOSoOcr4)).toEqual(oSo)
    expect(goiY.map(nhanGoiYOcr4)).toEqual(goiY)
    expect(cau.map(v => nhanCauOcr4(v, 'Xã'))).toEqual(cau)
    expect(nhanCauOcr4(cau[6], 'Phường')).toBe('TDP có 9 hồ sơ đơn, 4 đã OCR — lần này OCR 5 hồ sơ.')
    expect(nhanCauOcr4(cau[6])).toBe('Thôn / TDP có 9 hồ sơ đơn, 4 đã OCR — lần này OCR 5 hồ sơ.')
    expect(nhanOSoOcr4('Ô mới')).toBe('Ô mới')
    expect(nhanCauOcr4('câu mới')).toBe('câu mới')
    datNgonNgu('en')
    expect(oSo.map(nhanOSoOcr4)).toEqual(['Records', 'OCR done', 'OCR unfinished', 'Already done (Form 1)', 'New PDF', 'Waiting for OCR'])
    expect(goiY.map(nhanGoiYOcr4)[1]).toContain('Records with a code in Biểu 1 Vũ Xá.xlsx')
    expect(cau.map(v => nhanCauOcr4(v, 'Xã'))).toEqual([
      'The unit has 12 records, 0 OCR done — this run OCRs 12 records not yet OCR\'d',
      'The unit has 12 records, 0 OCR done — this run OCRs 12 records.',
      'The unit has 20 records, 15 OCR done (2 unfinished) — this run OCRs 3 records not yet OCR\'d + 2 records to re-OCR + 1 selected records to re-OCR (skipping 4 already-done records — Form 1)',
      'The unit has 20 records, 20 OCR done — no record needs OCR (skipping 4 already-done records — Form 1); ▶ Run only fills in any missing review table / summary, no OCR, no quota used',
      'The unit has 20 records — Force re-run: re-OCR all 20 records (including 15 already OCR\'d); previous results of session ocr_vu_xa move into dot/ocr_vu_xa/_cu_<time>/ (not deleted)',
      'The unit has 20 records — Force re-run: re-OCR 16 records (including 15 already OCR\'d) (skipping 4 already-done records — Form 1); previous results of session ocr_vu_xa move into dot/ocr_vu_xa/_cu_<time>/ (not deleted)',
      'The Village has 9 form records, 4 OCR done — this run OCRs 5 records.',
      'The Village has 9 form records, 4 OCR done — this run OCRs 9 records (force re-run).',
      'The unit has no records yet — click Upload record folder.'])
    expect(nhanCauOcr4('câu mới')).toBe('câu mới')
  })

  it('câu tiến độ việc máy chủ / máy thợ theo ngôn ngữ (#1046 đợt 78)', () => {
    const cau = ['Máy chủ đang chạy Bước 1', 'dựng báo cáo Excel', 'lấy hồ sơ GCN/GT từ kho: 120/4.493 tệp',
      'OCR hồ sơ 3/7', 'Đang tải vùng tạm từ máy chủ', 'Đang kéo hồ sơ quét 2/9', 'Đang chạy Bước 4',
      'Đang đẩy kết quả lên máy chủ', 'Đang chạy 4_ocr.py', 'Đang đọc mã', 'Đang đổi tên', 'Đọc mã 5/12 file',
      'Đang gửi kế hoạch lên máy chủ', 'Đang đẩy dữ liệu lên máy chủ',
      'Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.',
      'Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.']
    expect(cau.map(nhanThongBaoViec)).toEqual(cau)
    expect(nhanThongBaoViec('câu lỗi thử lại mới')).toBe('câu lỗi thử lại mới')
    expect(nhanThongBaoViec('')).toBe('')
    expect(nhanThongBaoViec(null)).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanThongBaoViec)).toEqual(['Server is running Step 1', 'building the Excel report',
      'fetching GCN/GT records from storage: 120/4,493 files', 'OCR record 3/7',
      'Downloading the temporary workspace from the server', 'Pulling scanned records 2/9', 'Running Step 4',
      'Uploading results to the server', 'Running 4_ocr.py', 'Reading codes', 'Renaming',
      'Reading codes 5/12 files', 'Sending the plan to the server', 'Uploading data to the server',
      'The machine running this job lost contact for too long — the job is back in the queue and will restart from the beginning.',
      'The worker stopped midway (service restart) — the job is back in the queue and will restart from the beginning.'])
    expect(nhanThongBaoViec('câu lỗi thử lại mới')).toBe('câu lỗi thử lại mới')
  })

  it('câu lỗi việc máy chủ / máy thợ theo ngôn ngữ (#1046 đợt 133)', () => {
    const cau = ['Máy làm việc này đã ngừng giữa chừng 3 lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần.',
      'Bước 1 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.',
      'Bước dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.',
      'Đổi tên dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.',
      'Ghi sổ theo dõi dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.',
      'Máy chủ gặp lỗi khi chạy Bước 2 — báo quản trị viên.',
      'Máy chủ gặp lỗi khi đưa Báo cáo ngày lên Google Sheet — báo quản trị viên.',
      'Máy thợ gặp lỗi khi làm việc này — báo quản trị viên xem nhật ký máy thợ.',
      'Máy chủ không xóa được 12 tệp ảnh đã dọn khỏi đĩa — báo quản trị viên (docs/loi-thuong-gap.md).',
      'Máy thợ này (MAY1) không có dữ liệu của địa bàn cam_ly (data/cam_ly/) — chạy lệnh đẩy ở máy quản trị có dữ liệu đó.',
      'Máy thợ từ chối việc này (mã địa bàn lạ: x) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.',
      'Máy thợ không đẩy được kết quả lên máy chủ (HTTP 503) — việc sẽ được làm lại.',
      'Đẩy dữ liệu không được: Lệnh đẩy dừng giữa chừng mà không báo lý do — xem nhật ký máy thợ.',
      'Đẩy dữ liệu không được: thiếu file thon.json']
    expect(cau.map(nhanLoiViec)).toEqual(cau)
    expect(nhanLoiViec('✗ dòng lỗi script mới')).toBe('✗ dòng lỗi script mới')
    expect(nhanLoiViec('')).toBe('')
    expect(nhanLoiViec(null)).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanLoiViec)).toEqual([
      'The machine running this job stopped midway 3 times, so it will not be reassigned — check the machine that runs jobs, then recreate the job if it is still needed.',
      'Step 1 stopped midway without giving a reason — ask an administrator to check the job log.',
      'The step stopped midway without giving a reason — ask an administrator to check the job log.',
      'Renaming stopped midway without giving a reason — ask an administrator to check the job log.',
      'Writing the tracking book stopped midway without giving a reason — ask an administrator to check the job log.',
      'The server hit an error while running Step 2 — tell an administrator.',
      'The server hit an error while putting the daily report on Google Sheet — tell an administrator.',
      'The worker hit an error while doing this job — ask an administrator to check the worker log.',
      'The server could not delete 12 cleaned-up photo files from disk — tell an administrator (docs/loi-thuong-gap.md).',
      'This worker (MAY1) has no data for locality cam_ly (data/cam_ly/) — run the upload command on the admin machine that has that data.',
      'The worker refused this job (mã địa bàn lạ: x) — update the worker to match the server; if it still fails, tell an administrator.',
      'The worker could not upload the result to the server (HTTP 503) — the job will be done again.',
      'Could not upload the data: The upload command stopped midway without giving a reason — check the worker log.',
      'Could not upload the data: thiếu file thon.json'])
    expect(nhanLoiViec('✗ dòng lỗi script mới')).toBe('✗ dòng lỗi script mới')
  })

  it('câu lỗi việc cố định bo_chay/buoc_2/so_nen/tho theo ngôn ngữ (#1046 đợt 145)', () => {
    const cau = ['Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN/GT (cần khoảng 1500 MB) — chọn "Không xuất" ở ô Xuất kèm hồ sơ GCN/GT rồi xuất lại, và báo quản trị viên.',
      'Phiên ocr_vu_xa chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so).',
      'Phiên này chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại (lệnh nhap-ho-so).',
      'Phiên ocr_vu_xa chưa có bảng rà soát ra_soat.xlsx trên máy chủ — bỏ thôn đó khỏi báo cáo gom.',
      'Phiên này chưa có bảng rà soát đó trên máy chủ.',
      'Bước 5 chạy xong nhưng không thấy file báo cáo — báo quản trị viên xem nhật ký của việc.',
      'Phiên ocr_a, ocr_b không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại.',
      'Việc xuất báo cáo này không gắn với phiên OCR nào.',
      'Máy chủ không còn danh sách phân loại — chạy Bước 1 chế độ Phân loại rồi chạy lại.',
      'Máy chủ thiếu tệp danh sách phân loại — quản trị viên đưa file lên lại.',
      'Bước 2 chạy xong nhưng không thấy sổ theo dõi — báo quản trị viên xem nhật ký của việc.',
      'Việc ghi sổ theo dõi này không gắn với phiên OCR nào.',
      'Thư mục nằm ngoài thư mục gốc đã khai.',
      'Không thấy thư mục "D:\\PDF\\thon_a" trên máy thợ.']
    // số MB định dạng theo ngôn ngữ như các mẫu số khác (vi 1.500), còn lại tiếng Việt nguyên từng chữ
    expect(cau.map(nhanLoiViec)).toEqual([cau[0]!.replace('1500 MB', '1.500 MB'), ...cau.slice(1)])
    datNgonNgu('en')
    expect(cau.map(nhanLoiViec)).toEqual([
      'The server does not have enough free space to include the GCN/GT records in the export (about 1,500 MB needed) — choose "Do not include" in the Include GCN/GT records option, export again, and tell an administrator.',
      'Session ocr_vu_xa has no Step 4 summary on the server yet — an administrator needs to upload the session records again (nhap-ho-so command).',
      'This session has no Step 4 summary on the server yet — an administrator needs to upload the session records again (nhap-ho-so command).',
      'Session ocr_vu_xa has no ra_soat.xlsx review table on the server yet — remove that village from the combined report.',
      'This session has no such review table on the server yet.',
      'Step 5 finished but no report file was found — ask an administrator to check the job log.',
      'Session ocr_a, ocr_b is no longer on the server — reopen the report dialog and export again.',
      'This report export job is not attached to any OCR session.',
      'The server no longer has the classification list — run Step 1 in Classification mode, then run again.',
      'The server is missing the classification list file — an administrator needs to upload the file again.',
      'Step 2 finished but no tracking book was found — ask an administrator to check the job log.',
      'This tracking-book write job is not attached to any OCR session.',
      'The folder is outside the declared root folder.',
      'Folder "D:\\PDF\\thon_a" was not found on the worker machine.'])
  })

  it('câu chưa có máy thợ + lý do 9router theo ngôn ngữ (#1046 đợt 79)', () => {
    const bat = 'mở PowerShell ở thư mục dự án trên máy này, chạy python -X utf8 -m trung_tam.tho cai-tu-chay '
      + '--may-chu <địa chỉ máy chủ> (lần đầu chạy dang-ky trước — docs/may-chu-trung-tam.md mục Máy thợ)'
    const cau = [`Máy thợ trên máy này (MAY1) không hỏi việc hơn 10 phút — bật lại: ${bat}.`,
      'Máy thợ trên máy này (MAY1) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy này '
      + 'chạy python -X utf8 -m trung_tam.tho dang-ky --may-chu <địa chỉ máy chủ> (lấy Gmail đang đăng nhập app) rồi '
      + 'python -X utf8 -m trung_tam.tho cai-tu-chay --may-chu <địa chỉ máy chủ> để máy thợ chạy bằng khóa mới.',
      `Máy này (MAY1) chưa chạy máy thợ — ${bat}.`, `Bạn chưa có máy thợ nào đang chạy — ${bat}.`]
    const lyDo = ['chưa có khóa NINE_ROUTER_KEY / GEMINI_KEY', 'không kết nối được http://localhost:20128/v1',
      'http://localhost:20128/v1 trả HTTP 401 — khóa sai hoặc không có quyền',
      'http://localhost:20128/v1 trả HTTP 500; không kiểm được (TimeoutError)']
    expect(cau.map(nhanCauChuaMayTho)).toEqual(cau)
    expect(lyDo.map(nhanLyDoRouter)).toEqual(lyDo)
    expect(nhanCauChuaMayTho('câu mới')).toBe('câu mới')
    expect(nhanLyDoRouter('lý do mới')).toBe('lý do mới')
    expect(nhanCauChuaMayTho('')).toBe('')
    expect(nhanLyDoRouter(null)).toBe('')
    datNgonNgu('en')
    const batEn = 'open PowerShell in the project folder on this machine and run python -X utf8 -m trung_tam.tho '
      + 'cai-tu-chay --may-chu <server address> (run dang-ky first the first time — docs/may-chu-trung-tam.md, '
      + 'Worker machine section)'
    expect(cau.map(nhanCauChuaMayTho)).toEqual([
      `The worker machine on this computer (MAY1) has not asked for jobs for over 10 minutes — start it again: ${batEn}.`,
      'The worker machine on this computer (MAY1) is registered with a different Gmail account — this job only runs '
      + 'on your own worker machine: on this computer run python -X utf8 -m trung_tam.tho dang-ky --may-chu '
      + '<server address> (using the Gmail account signed in to the app), then python -X utf8 -m trung_tam.tho '
      + 'cai-tu-chay --may-chu <server address> so the worker runs with the new key.',
      `This computer (MAY1) is not running a worker machine yet — ${batEn}.`,
      `You have no worker machine running yet — ${batEn}.`])
    expect(lyDo.map(nhanLyDoRouter)).toEqual(['no key yet: NINE_ROUTER_KEY / GEMINI_KEY',
      'cannot connect to http://localhost:20128/v1',
      'http://localhost:20128/v1 returned HTTP 401 — wrong key or no permission',
      'http://localhost:20128/v1 returned HTTP 500; could not check (TimeoutError)'])
    expect(nhanCauChuaMayTho('câu mới')).toBe('câu mới')
  })

  it('câu kiểm lô + lý do chuyển tiếp nhận theo ngôn ngữ (#1046 đợt 80)', () => {
    const cau = ['Chưa có trang GCN',
      'Trùng mã với hồ sơ chụp lúc 09:15 (Mỏ Thổ, Chờ chuyển) — kiểm lại mã hoặc xóa hồ sơ chụp trùng',
      'Trùng mã: Mã AB 12345678 đã OCR ở phiên 2026-12-27 — hồ sơ chụp trùng hoặc đọc sai mã — sửa mã hoặc thôn rồi chuyển lại',
      'Lỗi chuyển — sửa mã hoặc thôn rồi chuyển lại',
      'Trang GCN đầu là trang nội dung — chụp lại bìa trước', 'Không đọc được mã trên ảnh bìa',
      'Đọc ra nhiều mã khác nhau', 'Chỉ một lần đọc ra mã', 'Chữ mờ, máy đọc không chắc',
      'Mã có chữ bị đoán thành số (O→0…)', 'Mã chỉ có một chữ cái đầu — kiểm lại',
      'Một phần ảnh không đọc được', 'Trùng mã với hồ sơ khác trong ngày', 'Máy chủ không có RapidOCR',
      'Trang bìa GCN vừa được thay — mã đọc từ bìa cũ', 'Mã máy đọc chưa chắc', 'Chưa có mã — gõ mã từ ảnh bìa',
      'Mã không đúng dạng số phát hành GCN (2 chữ cái + 6 hoặc 8 chữ số)',
      'GCN có 3 trang (thường 2: mặt ngoài và mặt trong)', 'Chưa có GT',
      'GT có 3 trang (thường chẵn: hai mặt mỗi thẻ)', 'GCN 1: ít điểm ảnh, đưa máy lại gần, ảnh mờ, ảnh tối']
    const lyDo = ['Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại',
      'Mã AB 12345678 đã OCR ở phiên 2026-12-27 — hồ sơ chụp trùng hoặc đọc sai mã',
      'Trùng mã với hồ sơ đã chuyển ngày 26/12/2026', 'Không dựng được hồ sơ: thiếu ảnh trang trong kho tệp',
      'Không dựng được hồ sơ: Permission denied']
    expect(cau.map(nhanCauKiemLo)).toEqual(cau)
    expect(lyDo.map(nhanLyDoChuyen)).toEqual(lyDo)
    expect(nhanLyDoKiemMa('bia_doi')).toBe('Trang bìa GCN vừa được thay — mã đọc từ bìa cũ')
    expect(nhanCauKiemLo('câu mới')).toBe('câu mới')
    expect(nhanLyDoChuyen('lý do mới')).toBe('lý do mới')
    expect(nhanLyDoKiemMa('ma_moi')).toBe('ma_moi')
    expect(nhanCauKiemLo('')).toBe('')
    expect(nhanLyDoChuyen(null)).toBe('')
    expect(nhanLyDoKiemMa(undefined)).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanCauKiemLo)).toEqual(['No GCN page yet',
      'Same code as the record photographed at 09:15 (Mỏ Thổ, Waiting to move) — recheck the code or delete the duplicate record',
      'Duplicate code: Code AB 12345678 was already OCR’d in session 2026-12-27 — duplicate record or misread code — fix the code or hamlet, then move again',
      'Move failed — fix the code or hamlet, then move again',
      'The first GCN page is an inner page — photograph the cover first', 'Could not read the code on the cover photo',
      'Read several different codes', 'Only one read produced a code', 'Blurry text, the reader is unsure',
      'The code has letters guessed as digits (O→0…)', 'The code has only one leading letter — recheck it',
      'Part of the photo could not be read', 'Same code as another record today', 'The server has no RapidOCR',
      'The GCN cover page was just replaced — the code was read from the old cover',
      'The machine-read code is unsure', 'No code yet — type the code from the cover photo',
      'The code is not in GCN issue-number form (2 letters + 6 or 8 digits)',
      'GCN has 3 pages (usually 2: outer and inner side)', 'No GT yet',
      'GT has 3 pages (usually even: two sides per card)',
      'GCN 1: few pixels, move the phone closer, blurry photo, dark photo'])
    expect(lyDo.map(nhanLyDoChuyen)).toEqual(['No valid record code yet — fix the code, then move again',
      'Code AB 12345678 was already OCR’d in session 2026-12-27 — duplicate record or misread code',
      'Same code as a record moved on 26/12/2026', 'Could not build the record: missing page photo in the file store',
      'Could not build the record: Permission denied'])
    expect(nhanLyDoKiemMa('khong_doc_duoc')).toBe('Could not read the code on the cover photo')
    expect(nhanCauKiemLo('câu mới')).toBe('câu mới')
  })

  it('tên thao tác + chi tiết + lý do hoàn tác lịch sử hồ sơ tiếp nhận theo ngôn ngữ (#1046 đợt 81)', () => {
    const ten = ['Tạo hồ sơ', 'Thêm trang', 'Xóa trang', 'Xoay trang', 'Sửa trang', 'Đổi nhóm GCN / GT',
      'Chỉnh 4 góc trang', 'Sửa mã', 'Đổi thôn', 'Hoàn tất', 'Mở lại', 'Chép GT', 'Tự dò thẻ GT',
      'Tự đọc mã bìa', 'Dọn ảnh', 'Hủy', 'Chuyển vào OCR', 'Thu hồi', 'Hoàn tác']
    const chiTiet = ['Mỏ Thổ', 'GCN 1 (thay trang cũ) — từ file', 'GCN 1 · 90°', 'GCN 1 · đổi GCN ↔ GT',
      'GT 2 · lên một chỗ', 'GT 2 · xuống một chỗ', 'GCN 2 · lấy lại ảnh gốc', '(trống) → AB 12345678',
      'Mỏ Thổ → Ngân Xuân', '4 trang GT', 'Đang chụp', 'Chờ chuyển', 'Trùng mã', 'Lỗi chuyển', 'Đã chuyển', 'Đã hủy',
      'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại']
    const lyDo = ['Tạo hồ sơ không hoàn tác được — bấm Hủy hồ sơ nếu không cần.',
      'Lần Chuyển vào OCR không hoàn tác được.', 'Thu hồi không hoàn tác được — bấm Chuyển vào OCR để chuyển lại.',
      'Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).',
      'Ảnh của hồ sơ đã được dọn — không hoàn tác được.', 'Thao tác này làm trước khi có Hoàn tác — không hoàn tác được.',
      'Chưa có thao tác nào để hoàn tác.', 'Chỉ người gửi hồ sơ này hoặc quản trị viên mới hoàn tác lần hủy được.',
      'Dọn ảnh không hoàn tác được.']
    expect(ten.map(nhanTenViecLs)).toEqual(ten)
    expect(chiTiet.map(nhanChiTietLs)).toEqual(chiTiet)
    expect(lyDo.map(nhanLyDoHoanTac)).toEqual(lyDo)
    expect(nhanTenHoanTac('Xoay trang, Sửa mã')).toBe('Xoay trang, Sửa mã')
    expect(nhanTenViecLs('Việc mới')).toBe('Việc mới')
    expect(nhanChiTietLs('chi tiết mới')).toBe('chi tiết mới')
    expect(nhanLyDoHoanTac('lý do mới')).toBe('lý do mới')
    expect(nhanTenViecLs('')).toBe('')
    expect(nhanChiTietLs(null)).toBe('')
    expect(nhanLyDoHoanTac(undefined)).toBe('')
    datNgonNgu('en')
    expect(ten.map(nhanTenViecLs)).toEqual(['Create record', 'Add page', 'Delete page', 'Rotate page', 'Edit page',
      'Swap GCN / GT group', 'Adjust page corners', 'Edit code', 'Change hamlet', 'Complete', 'Reopen', 'Copy GT',
      'Auto-detect GT card', 'Auto-read cover code', 'Clean up photos', 'Cancel', 'Move to OCR', 'Withdraw', 'Undo'])
    expect(chiTiet.map(nhanChiTietLs)).toEqual(['Mỏ Thổ', 'GCN 1 (replaced old page) — from file', 'GCN 1 · 90°',
      'GCN 1 · swap GCN ↔ GT', 'GT 2 · move up one place', 'GT 2 · move down one place',
      'GCN 2 · restore original photo', '(empty) → AB 12345678', 'Mỏ Thổ → Ngân Xuân', '4 GT pages',
      'Photographing', 'Waiting to move', 'Duplicate code', 'Move failed', 'Moved', 'Cancelled',
      'No valid record code yet — fix the code, then move again'])
    expect(lyDo.map(nhanLyDoHoanTac)).toEqual([
      'Creating a record cannot be undone — press Cancel record if not needed.',
      'Moving to OCR cannot be undone.', 'Withdrawing cannot be undone — press Move to OCR to move again.',
      'The record has moved to OCR — cannot undo (Withdraw if it needs fixing).',
      'The record photos have been cleaned up — cannot undo.',
      'This action was made before Undo existed — cannot undo.', 'No action to undo yet.',
      'Only the sender of this record or an administrator can undo a cancellation.',
      'Clean up photos cannot be undone.'])
    expect(nhanTenHoanTac('Xoay trang, Sửa mã')).toBe('Rotate page, Edit code')
  })

  it('câu + lý do hộp hàng loạt / đẩy Drive thẻ thửa theo ngôn ngữ (#1046 đợt 82)', () => {
    const cau = ['Đã đổi 3 thửa (Trạng thái đơn = "đã kiểm, chưa ký")',
      'Đã đổi 4493 thửa (Trạng thái đơn = "đã thu đơn", In lại = "chưa in"), bỏ qua 2 thửa',
      'Đã đổi 1 thửa (In lại = "chưa đánh dấu")']
    const lyDoHl = ['Không có thửa này trong địa bàn.', 'Đã đúng giá trị đã chọn — không cần đổi.']
    const lyDoDiff = ['Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.',
      'TDP Mỏ Thổ chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ.',
      'Chưa cung cấp bản sao .xlsx của TDP Mỏ Thổ (--tep) để đối chiếu.',
      'Không thấy thửa 262_289 ở sheet nguồn của TDP Mỏ Thổ.',
      'Thửa 262_289 có 2 dòng nguồn (Đất ở dòng 5, Đất NN dòng 4493) — không đoán dòng nào.',
      'Sheet Chi tiết không có cột Trạng thái — không biết ghi ô nào.',
      "Giá trị phía CSDL 'lạ' ngoài danh mục cột Thông tin chủ.",
      'Ô Chi tiết!O5 là công thức — không ghi đè.',
      'Phía CSDL trống/chưa quy chủ — giữ giá trị sẵn có trên sheet, không xóa.',
      "Phía CSDL xóa trắng nhưng ô sheet đã sửa tay từ lần đồng bộ trước (mốc 'đã thu đơn', nay 'bán') — DB thắng không áp cho lệnh xóa, giữ nguyên xử lý tay."]
    const cauDay = ['Sheet TDP-Mo-Tho.xlsx đã khớp CSDL — không có ô nào cần ghi.',
      'Đã đẩy 4493 ô lên sheet TDP-Mo-Tho.xlsx và kiểm chứng đạt.']
    expect(cau.map(nhanCauHangLoat)).toEqual([cau[0],
      'Đã đổi 4.493 thửa (Trạng thái đơn = "đã thu đơn", In lại = "chưa in"), bỏ qua 2 thửa', cau[2]])
    expect(lyDoHl.map(nhanLyDoHangLoat)).toEqual(lyDoHl)
    expect(lyDoDiff.map(nhanLyDoDiff)).toEqual([...lyDoDiff.slice(0, 4),
      'Thửa 262_289 có 2 dòng nguồn (Đất ở dòng 5, Đất NN dòng 4.493) — không đoán dòng nào.',
      ...lyDoDiff.slice(5)])
    expect(cauDay.map(nhanCauDayDrive)).toEqual([cauDay[0],
      'Đã đẩy 4.493 ô lên sheet TDP-Mo-Tho.xlsx và kiểm chứng đạt.'])
    expect(nhanCauHangLoat('câu mới')).toBe('câu mới')
    expect(nhanLyDoHangLoat('lý do mới')).toBe('lý do mới')
    expect(nhanLyDoDiff('lý do mới')).toBe('lý do mới')
    expect(nhanCauDayDrive('câu mới')).toBe('câu mới')
    expect(nhanCauHangLoat('')).toBe('')
    expect(nhanLyDoDiff(null)).toBe('')
    expect(nhanCauDayDrive(undefined)).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanCauHangLoat)).toEqual(['Changed 3 parcels (Application status = "checked, not signed")',
      'Changed 4,493 parcels (Application status = "form collected", Reprint = "not printed"), skipped 2 parcels',
      'Changed 1 parcels (Reprint = "not marked")'])
    expect(lyDoHl.map(nhanLyDoHangLoat)).toEqual(['This parcel is not in the area.',
      'Already the selected value — no change needed.'])
    expect(lyDoDiff.map(nhanLyDoDiff)).toEqual([
      'The database side has no hamlet recorded (parcel outside the classification list?) — unknown which file to write.',
      'Hamlet Mỏ Thổ has no status sheet file in the mapping yet — not synced.',
      'No .xlsx copy of hamlet Mỏ Thổ provided (--tep) to compare.',
      'Parcel 262_289 not found in the source sheet of hamlet Mỏ Thổ.',
      'Parcel 262_289 has 2 source rows (Đất ở row 5, Đất NN row 4,493) — not guessing which row.',
      'Sheet Chi tiết has no Status column — unknown which cell to write.',
      "Database value 'lạ' is outside the Owner info column list.",
      'Cell Chi tiết!O5 is a formula — not overwriting.',
      'Database side is empty/owner not assigned — keeping the existing sheet value, not deleting.',
      "Database side cleared the value but the sheet cell was hand-edited since the last sync (mark 'đã thu đơn', now 'bán') — DB-wins does not apply to deletions, keeping the manual handling."])
    expect(cauDay.map(nhanCauDayDrive)).toEqual([
      'Sheet TDP-Mo-Tho.xlsx already matches the database — no cells to write.',
      'Pushed 4,493 cells to sheet TDP-Mo-Tho.xlsx and verification passed.'])
  })

  it('cảnh báo ảnh + lỗi gom + lý do/cảnh báo gộp bảng theo ngôn ngữ (#1046 đợt 83)', () => {
    const anh = ['ít điểm ảnh, đưa máy lại gần', 'ảnh mờ', 'ảnh tối']
    const lyDo = ['không phải file .xlsx', 'bảng này chia từ phiên ocr_Mo_Tho, không phải phiên ocr_Ngan_Xuan',
      'Không đọc được bảng: file hỏng']
    const cb = ['Phần 1: có dòng thêm tay không có Mã hồ sơ — bỏ qua.',
      'Phần 1: bỏ qua dòng của hồ sơ không giao cho người này (AB 1, AB 2).',
      'Phần 1: không có 4493 hồ sơ của bảng chính — coi là chưa làm, giữ nguyên (AB 1 … (+4492)).',
      'Phần 1: bỏ qua phần sửa của dòng không còn trong bảng chính (AB 1#1).',
      'Phần 1: bỏ qua dòng có ID không có ở bản gốc (AB 1#9).',
      'Phần 1: ID dòng bị lặp (AB 1#1) — chỉ lấy dòng đầu.',
      'Phần 1: 2 dòng thêm tay đã có trong bảng chính (bảng này gộp rồi?) — không thêm lần nữa.',
      'Không sửa AB 1#1 · Họ và tên: dòng vừa bị xóa khỏi bảng.',
      'Không sửa AB 1#1 · Trạng thái rà soát: vừa được người khác sửa trên máy chủ — giữ giá trị của họ ("Đã kiểm").',
      'Không sửa AB 1#1 · Ghi chú người kiểm: "lạ" không phải trạng thái rà soát.',
      'Không xóa dòng AB 1#1: vừa được người khác sửa trên máy chủ — giữ giá trị của họ.',
      'Không xóa dòng AB 1#0: AB 1#0 là dòng chờ của hồ sơ lỗi khi OCR — Bước 4 tự đặt Loại bỏ khi OCR lại; không cần thì đặt Loại bỏ.']
    expect(anh.map(nhanCanhBaoTrang)).toEqual(anh)
    expect(lyDo.map(nhanLyDoBoQua)).toEqual(lyDo)
    expect(cb.map(nhanCanhBaoGop)).toEqual([...cb.slice(0, 2),
      'Phần 1: không có 4.493 hồ sơ của bảng chính — coi là chưa làm, giữ nguyên (AB 1 … (+4492)).', ...cb.slice(3)])
    expect(nhanLoiGom('chưa có bảng ra_soat.xlsx trên máy chủ')).toBe('chưa có bảng ra_soat.xlsx trên máy chủ')
    expect(nhanCanhBaoTrang('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanLyDoBoQua('lý do mới')).toBe('lý do mới')
    expect(nhanCanhBaoGop('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanLoiGom('lỗi mới')).toBe('lỗi mới')
    expect(nhanLyDoBoQua('')).toBe('')
    expect(nhanCanhBaoGop(null)).toBe('')
    expect(nhanLoiGom(undefined)).toBe('')
    datNgonNgu('en')
    expect(anh.map(nhanCanhBaoTrang)).toEqual(['few pixels, move the phone closer', 'blurry photo', 'dark photo'])
    expect(lyDo.map(nhanLyDoBoQua)).toEqual(['not an .xlsx file',
      'this table was split from session ocr_Mo_Tho, not session ocr_Ngan_Xuan', 'Không đọc được bảng: file hỏng'])
    expect(cb.map(nhanCanhBaoGop)).toEqual(['Phần 1: has hand-added rows with no record code — skipped.',
      'Phần 1: skipped rows of records not assigned to this person (AB 1, AB 2).',
      'Phần 1: missing 4,493 records from the main table — treated as not done, kept as is (AB 1 … (+4492)).',
      'Phần 1: skipped edits to rows no longer in the main table (AB 1#1).',
      'Phần 1: skipped rows whose ID is not in the original (AB 1#9).',
      'Phần 1: duplicate row IDs (AB 1#1) — only the first row taken.',
      'Phần 1: 2 hand-added rows are already in the main table (already merged?) — not added again.',
      'Not editing AB 1#1 · Full name: the row was just deleted from the table.',
      'Not editing AB 1#1 · Review status: just edited by someone else on the server — keeping their value ("Đã kiểm").',
      'Not editing AB 1#1 · Checker note: "lạ" is not a review status.',
      'Not deleting row AB 1#1: just edited by someone else on the server — keeping their value.',
      'Not deleting row AB 1#0: AB 1#0 is the waiting row of a record that failed OCR — Step 4 sets it to Removed when re-OCR runs; if not needed, set it to Removed.'])
    expect(nhanLoiGom('chưa có bảng ra_soat.xlsx trên máy chủ')).toBe('no ra_soat.xlsx table on the server yet')
    expect(nhanCanhBaoGop('cảnh báo mới')).toBe('cảnh báo mới')
  })

  it('câu chia phiên + thông báo gộp + cảnh báo sổ bàn giao theo ngôn ngữ (#1046 đợt 84)', () => {
    const chia = 'Đã chia phiên ocr_Mo_Tho thành 3 phần — bấm Tải ZIP ở từng phần để lấy file gửi đi.'
    const cbChia = 'Máy chủ chưa có hồ sơ của AB 1, AB 2 … (+5) — file ZIP vẫn có bảng nhưng thiếu ảnh các hồ sơ đó.'
    const gop = ['Đã gộp vào ra_soat.xlsx: sửa 4493 ô của 12 dòng, thêm 2 dòng, xóa 1 dòng.',
      'Đã gộp vào ra_soat.xlsx: thêm 2 dòng.', 'Không có gì phải ghi — bảng chính đã đủ.',
      'Đã gộp vào ra_soat.xlsx: việc lạ.']
    const so = ['Sổ bàn giao so_ban_giao.xlsx không đọc được (BadZipFile) — lấy bản trong ban_giao/sao_luu/ của địa bàn, hoặc đổi tên file hỏng rồi đánh dấu bàn giao lại',
      'Sổ bàn giao so_ban_giao.xlsx không có sheet "Bàn giao" — lấy bản trong ban_giao/sao_luu/ của địa bàn',
      'Sổ bàn giao so_ban_giao.xlsx thiếu cột Mã hồ sơ / Báo cáo — lấy bản trong ban_giao/sao_luu/ của địa bàn']
    expect(nhanCauChia(chia)).toBe(chia)
    expect(nhanCanhBaoChia(cbChia)).toBe(cbChia)
    expect(gop.map(nhanThongBaoGop)).toEqual(['Đã gộp vào ra_soat.xlsx: sửa 4.493 ô của 12 dòng, thêm 2 dòng, xóa 1 dòng.', ...gop.slice(1)])
    expect(so.map(nhanCanhBaoBanGiao)).toEqual(so)
    expect(nhanCauChia('câu mới')).toBe('câu mới')
    expect(nhanThongBaoGop('thông báo mới')).toBe('thông báo mới')
    expect(nhanCanhBaoBanGiao('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanCauChia('')).toBe('')
    expect(nhanCanhBaoChia(null)).toBe('')
    expect(nhanThongBaoGop(undefined)).toBe('')
    expect(nhanCanhBaoBanGiao(null)).toBe('')
    datNgonNgu('en')
    expect(nhanCauChia(chia)).toBe('Split session ocr_Mo_Tho into 3 parts — press Download ZIP on each part to get the file to send.')
    expect(nhanCanhBaoChia(cbChia)).toBe('The server does not have the records for AB 1, AB 2 … (+5) yet — the ZIP still contains the table but is missing those records’ images.')
    expect(gop.map(nhanThongBaoGop)).toEqual(['Merged into ra_soat.xlsx: edited 4,493 cells in 12 rows, added 2 rows, deleted 1 rows.',
      'Merged into ra_soat.xlsx: added 2 rows.', 'Nothing to write — the main table is already complete.', gop[3]])
    expect(so.map(nhanCanhBaoBanGiao)).toEqual([
      'Handover log so_ban_giao.xlsx could not be read (BadZipFile) — take the copy in the area’s ban_giao/sao_luu/, or rename the broken file and mark the handover again',
      'Handover log so_ban_giao.xlsx has no "Bàn giao" sheet — take the copy in the area’s ban_giao/sao_luu/',
      'Handover log so_ban_giao.xlsx is missing the Record code / Report columns — take the copy in the area’s ban_giao/sao_luu/'])
    expect(nhanCauChia('câu mới')).toBe('câu mới')
  })

  it('nhãn ứng viên bản gốc hộp Gộp bảng theo ngôn ngữ (#1046 đợt 110)', () => {
    const uv = ['Bảng chính hiện tại (so thẳng hai bảng)', 'Bảng lúc chia 16/11/2026 12:00',
      'Bản sao lưu 16/11/2026 12:00:30', 'nhãn mới']
    expect(uv.map(nhanUngVienGoc)).toEqual(uv)
    expect(nhanUngVienGoc('')).toBe('')
    expect(nhanUngVienGoc(null)).toBe('')
    expect(nhanUngVienGoc(undefined)).toBe('')
    datNgonNgu('en')
    expect(uv.map(nhanUngVienGoc)).toEqual(['Current main table (compare the two tables directly)',
      'Table at split time 16/11/2026 12:00', 'Backup copy 16/11/2026 12:00:30', 'nhãn mới'])
  })

  it('nhãn cột ô đổi/dòng thêm hộp Gộp bảng theo ngôn ngữ (#1046 đợt 120)', () => {
    const cot = ['Trạng thái rà soát', 'Ghi chú người kiểm', 'C · Số phát hành GCN', 'H · Họ và tên',
      'AA · Diện tích 1', 'Thời hạn trên GCN (ghi chú, không vào báo cáo)', 'ZZ · Cột mới', 'nhãn mới']
    expect(cot.map(nhanCotGop)).toEqual(cot)
    expect(nhanCotGop('')).toBe('')
    expect(nhanCotGop(null)).toBe('')
    expect(nhanCotGop(undefined)).toBe('')
    datNgonNgu('en')
    expect(cot.map(nhanCotGop)).toEqual(['Review status', 'Checker note', 'C · Certificate serial number',
      'H · Full name', 'AA · Area 1', 'Term on certificate (note, not in report)', 'ZZ · Cột mới', 'nhãn mới'])
    // tên cột trong cảnh báo ghi dạng đầy đủ 'C · …' cũng dịch, giữ chữ cột
    expect(nhanCanhBaoGop('Không sửa AB 1#1 · C · Số phát hành GCN: dòng vừa bị xóa khỏi bảng.'))
      .toBe('Not editing AB 1#1 · C · Certificate serial number: the row was just deleted from the table.')
  })

  it('lỗi/chú thích thêm xã + lỗi/cảnh báo/ghi chú kiểm thôn theo ngôn ngữ (#1046 đợt 85)', () => {
    const loiTdb = ['Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.',
      'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )',
      'Mã xã "123" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)',
      'Tên "CON" trùng tên thiết bị của Windows — đặt tên khác.']
    const ct = ['Địa bàn `bac-ninh/viet-yen` đã cất trên máy chủ — bấm Đưa lại để dùng tiếp (dữ liệu cũ còn nguyên).',
      'Đã có địa bàn `bac-ninh/viet-yen` trên máy chủ — chuyển sang địa bàn này.',
      'Mã địa bàn sẽ tạo: `bac-ninh/viet-yen`. Tạo xong thì cấp quyền cho từng người ở mục Người dùng.']
    const loiThon = ['"Mo Tho" — Tờ bản đồ: dãy "240-232" không hợp lệ',
      '"Mo Tho" — Tờ bản đồ: "abc!" không phải số tờ (ghi 232, 234-236)',
      '"Mo Tho" — Thôn cũ: có tờ mà chưa có tên thôn cũ',
      '"Mo Tho" — Thôn cũ "Triệu": dãy "27-26" không hợp lệ',
      '"-Mo": Tên đơn vị "-Mo" không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu',
      '"CON": Tên đơn vị "CON" không dùng được: tên là một thư mục trong dau_vao/ho_so_quet/ — không được là "." / "..", không có ký tự / \\ : * ? " < > |, không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows (CON, NUL, COM1…)',
      'Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.']
    const cb = ['Trùng tên (chỉ giữ một): Mo Tho, Mo Tho',
      'Bỏ / đổi tên "Mo Tho": 4493 hồ sơ trong `dau_vao/ho_so_quet/Mo Tho/` và phiên OCR của thôn vẫn giữ nguyên, chỉ không còn trong ô Thôn / TDP.',
      'Bỏ / đổi tên "To 1": 12 hồ sơ trong `dau_vao/ho_so_quet/To 1/` và phiên OCR của TDP vẫn giữ nguyên, chỉ không còn trong ô Thôn / TDP.']
    const gc = ['2 tờ gán cho nhiều thôn (thửa của tờ tính cho mọi thôn có tờ đó): 232 (Mo Tho, Nhu Thiet); 240 (Mo Tho, Thiet Son)',
      '3 tờ đã đọc bản đồ chưa gán TDP nào (thửa của tờ không về TDP nào): 232, 234-236']
    expect(loiTdb.map(nhanLoiThemDiaBan)).toEqual(loiTdb)
    expect(ct.map(nhanChuThichThemDiaBan)).toEqual(ct)
    expect(loiThon.map(nhanLoiThon)).toEqual(loiThon)
    expect(cb.map(nhanCanhBaoThon)).toEqual([cb[0], cb[1]!.replace('4493', '4.493'), cb[2]])
    expect(gc.map(nhanGhiChuThon)).toEqual(gc)
    expect(nhanLoiThemDiaBan('lỗi mới')).toBe('lỗi mới')
    expect(nhanChuThichThemDiaBan('chú thích mới')).toBe('chú thích mới')
    expect(nhanLoiThon('"Mo Tho" — Tờ bản đồ: lỗi mới')).toBe('"Mo Tho" — Tờ bản đồ: lỗi mới')
    expect(nhanCanhBaoThon('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanGhiChuThon('ghi chú mới')).toBe('ghi chú mới')
    expect(nhanLoiThemDiaBan('')).toBe('')
    expect(nhanChuThichThemDiaBan(null)).toBe('')
    expect(nhanLoiThon(undefined)).toBe('')
    expect(nhanCanhBaoThon(null)).toBe('')
    expect(nhanGhiChuThon('')).toBe('')
    datNgonNgu('en')
    expect(loiTdb.map(nhanLoiThemDiaBan)).toEqual([
      'Choose a province / city from the list — add a new province in the Provinces / cities section.',
      'Province / ward names may only contain letters, digits, spaces and . , - ( )',
      'Commune code "123" is not valid: exactly 5 digits from the commune-level administrative unit list (e.g. 07519)',
      'Name "CON" matches a Windows device name — choose another name.'])
    expect(ct.map(nhanChuThichThemDiaBan)).toEqual([
      'Area `bac-ninh/viet-yen` is archived on the server — press Restore it to keep using it (old data is intact).',
      'Area `bac-ninh/viet-yen` already exists on the server — switch to this area.',
      'Area code to be created: `bac-ninh/viet-yen`. After creating it, grant each person access in the Users section.'])
    expect(loiThon.map(nhanLoiThon)).toEqual([
      '"Mo Tho" — Map sheets: range "240-232" is not valid',
      '"Mo Tho" — Map sheets: "abc!" is not a sheet number (write 232, 234-236)',
      '"Mo Tho" — Old village: sheets given but no old village name',
      '"Mo Tho" — Old village "Triệu": range "27-26" is not valid',
      '"-Mo": Unit name "-Mo" must not start with "-" (the command line would read it as an option) — remove the leading "-"',
      '"CON": Unit name "CON" cannot be used: the name is a folder in dau_vao/ho_so_quet/ — it must not be "." / "..", contain the characters / \\ : * ? " < > |, end with a dot, or match a Windows device name (CON, NUL, COM1…)',
      'Old village name in the address: this commune has no 2-level address declared yet — choose the commune level in the Edit box in the Communes / wards section first.'])
    expect(cb.map(nhanCanhBaoThon)).toEqual(['Duplicate names (only one kept): Mo Tho, Mo Tho',
      'Removing / renaming "Mo Tho": 4,493 records in `dau_vao/ho_so_quet/Mo Tho/` and the OCR session of this village are kept, they just leave the Village / residential group field.',
      'Removing / renaming "To 1": 12 records in `dau_vao/ho_so_quet/To 1/` and the OCR session of this residential group are kept, they just leave the Village / residential group field.'])
    expect(gc.map(nhanGhiChuThon)).toEqual([
      '2 sheets assigned to several village (parcels on a sheet count for every village with that sheet): 232 (Mo Tho, Nhu Thiet); 240 (Mo Tho, Thiet Son)',
      '3 sheets with the map already read are not assigned to any residential group (parcels on a sheet belong to no residential group): 232, 234-236'])
    expect(nhanLoiThon('lỗi mới')).toBe('lỗi mới')
  })

it('lỗi hộp quản trị địa bàn Tỉnh/Xã/Tờ/Quy đổi tờ theo ngôn ngữ (#1046 đợt 144)', () => {
    const loi = ['Gõ tên tỉnh / thành phố', 'Cấp phải là một trong: Thành phố, Tỉnh',
      'Tên tỉnh "CON" trùng tên dành riêng của chương trình — đặt tên khác',
      'Đã có tỉnh / thành phố "Bắc Ninh" trong danh sách',
      'Gõ tên xã / phường.', 'Cấp xã phải là một trong: Xã, Phường, Đặc khu',
      'Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.',
      'Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.',
      'Tên xã / phường mới phải bắt đầu bằng Xã, Phường, Đặc khu (ví dụ "Xã Cẩm Lý")',
      "Không có 'Mo Tho' trong danh sách hiện có — tải lại trang rồi chọn lại.",
      'Địa bàn chưa có thôn nào — khai danh sách thôn ở mục Thôn / TDP rồi mới gán tờ.',
      'Tờ 232: không có TDP "To 1" trong danh sách TDP',
      'Tờ "240-232": dãy "240-232" không hợp lệ',
      'Bảng quy đổi tờ không đúng dạng',
      'Chọn một kiểu: một bảng chung cho cả địa bàn, hoặc theo từng xã cũ',
      'Dòng 2: chưa có tên xã cũ', 'Dòng 1: không đúng dạng',
      'Dòng 2 (Vũ Xá): tờ từ "abc" không phải số nguyên',
      'Dòng 1: tờ đến phải từ 1 trở lên, nhận 0',
      'Dòng 3 (Triệu): tờ đến (230) nhỏ hơn tờ từ (232)',
      'Dòng 2: xã cũ "Vũ Xá" khai hai lần với khoảng tờ giao nhau',
      'Thôn "Mo Tho": xã cũ "Vu Xa" không có trong bảng xã cũ']
    expect(loi.map(nhanLoiQuanTriDiaBan)).toEqual(loi)
    expect(nhanLoiQuanTriDiaBan('lỗi mới')).toBe('lỗi mới')
    expect(nhanLoiQuanTriDiaBan('')).toBe('')
    expect(nhanLoiQuanTriDiaBan(null)).toBe('')
    // nhiều lỗi dòng nối '; ' dịch từng câu; có câu lạ thì giữ nguyên văn cả chuỗi
    expect(nhanLoiQuanTriDiaBan('Tờ 232: không có thôn "Mo Tho" trong danh sách thôn; Tờ "abc": "abc" không phải số tờ (ghi 232, 234-236)'))
      .toBe('Tờ 232: không có thôn "Mo Tho" trong danh sách thôn; Tờ "abc": "abc" không phải số tờ (ghi 232, 234-236)')
    datNgonNgu('en')
    expect(loi.map(nhanLoiQuanTriDiaBan)).toEqual([
      'Type the province / city name', 'Level must be one of: City, Province',
      'Province name "CON" matches a name reserved by the program — choose another name',
      'Province / city "Bắc Ninh" is already in the list',
      'Type the commune / ward name.', 'Commune level must be one of: Commune, Ward, Special zone',
      'Choose the commune level (Commune / Ward / Special zone) before declaring former communes.',
      'The province / city of this commune has no level yet — choose a level in the Provinces / cities section (Edit button) first.',
      'The new commune / ward name must start with Commune, Ward or Special zone (e.g. "Xã Cẩm Lý")',
      "'Mo Tho' is not in the current list — reload the page and choose again.",
      'This locality has no village yet — declare the village list in the Village / residential group section before assigning sheets.',
      'Sheet 232: no residential group "To 1" in the residential group list',
      'Sheet "240-232": range "240-232" is not valid',
      'The sheet conversion table has an invalid format',
      'Choose one type: one shared table for the whole locality, or one per former commune',
      'Row 2: no former commune name yet', 'Row 1: invalid format',
      'Row 2 (Vũ Xá): sheet from "abc" is not an integer',
      'Row 1: sheet to must be 1 or more, got 0',
      'Row 3 (Triệu): sheet to (230) is smaller than sheet from (232)',
      'Row 2: former commune "Vũ Xá" is declared twice with overlapping sheet ranges',
      'Village "Mo Tho": former commune "Vu Xa" is not in the former commune table'])
    expect(nhanLoiQuanTriDiaBan('Tờ 232: không có thôn "Mo Tho" trong danh sách thôn; Tờ "abc": "abc" không phải số tờ (ghi 232, 234-236)'))
      .toBe('Sheet 232: no village "Mo Tho" in the village list; Sheet "abc": "abc" is not a sheet number (write 232, 234-236)')
    expect(nhanLoiQuanTriDiaBan('lỗi mới; Gõ tên xã / phường.')).toBe('lỗi mới; Gõ tên xã / phường.')
    // câu lạ qua cauLoiQuanTriDiaBan giữ câu chung theo mã, không rơi xuống nguyên văn
    expect(cauLoiQuanTriDiaBan(new LoiApi(422, 'du_lieu_sai', 'lỗi mới'))).toContain('Submitted data')
    expect(cauLoiQuanTriDiaBan(new LoiApi(422, 'du_lieu_sai', 'Gõ tên xã / phường.'))).toBe('Type the commune / ward name.')
  })

  it('câu kết quả Báo cáo ngày + chia sẻ Google Sheet + xóa Hạn lưu theo ngôn ngữ (#1046 đợt 86)', () => {
    const drive = 'Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.'
    const bcn = ['Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: 4493 thôn (Mo Tho, Nhu Thiet). Bấm **▶ Cập nhật hôm nay** để ghi số liệu.',
      'Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: 2 TDP (To 1, To 2). Bấm **▶ Cập nhật hôm nay** để ghi số liệu.',
      'Đã cập nhật báo cáo: 4493 thôn / TDP có số liệu.',
      'Đã lưu số nhập tay của Mo Tho.']
    const cs = ['a@example.com đã xem được Google Sheet này.',
      'Đã chia sẻ Google Sheet cho a@example.com (quyền xem) — Google gửi thư kèm link tới địa chỉ này.',
      'Đã bỏ quyền xem của a@example.com.']
    const hl = [`Đã xóa dữ liệu cá nhân của hồ sơ "AB 1" trên máy chủ (4493 tệp). ${drive}`,
      `Đã xóa dữ liệu cá nhân của hồ sơ "AB 1" trên máy chủ (3 tệp). 2 tệp còn hồ sơ / địa bàn khác dùng nên giữ. ${drive}`,
      `Đã xóa 4493 tệp của 12 hồ sơ trên máy chủ. ${drive}`]
    expect(bcn.map(nhanCauBaoCaoNgay)).toEqual([bcn[0]!.replace('4493', '4.493'), bcn[1], bcn[2]!.replace('4493', '4.493'), bcn[3]])
    expect(cs.map(nhanCauChiaSe)).toEqual(cs)
    expect(hl.map(nhanCauXoaHanLuu)).toEqual([hl[0]!.replace('4493', '4.493'), hl[1], hl[2]!.replace('4493', '4.493')])
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
    expect(nhanCauChiaSe('câu mới')).toBe('câu mới')
    expect(nhanCauXoaHanLuu('Đã xóa 1 tệp của 1 hồ sơ trên máy chủ. Câu Drive mới.'))
      .toBe('Đã xóa 1 tệp của 1 hồ sơ trên máy chủ. Câu Drive mới.')
    expect(nhanCauBaoCaoNgay('')).toBe('')
    expect(nhanCauChiaSe(null)).toBe('')
    expect(nhanCauXoaHanLuu(undefined)).toBe('')
    datNgonNgu('en')
    expect(bcn.map(nhanCauBaoCaoNgay)).toEqual([
      'Created the report file from the BÁO CÁO CÔNG VIỆC template: 4,493 villages (Mo Tho, Nhu Thiet). Press **▶ Update today** to fill in the figures.',
      'Created the report file from the BÁO CÁO CÔNG VIỆC template: 2 residential groups (To 1, To 2). Press **▶ Update today** to fill in the figures.',
      'Report updated: 4,493 villages / residential groups have figures.',
      'Saved the hand-entered figures for Mo Tho.'])
    expect(cs.map(nhanCauChiaSe)).toEqual(['a@example.com can already view this Google Sheet.',
      'Shared the Google Sheet with a@example.com (view access) — Google will email the link to this address.',
      'Removed view access for a@example.com.'])
    const driveEn = 'The copies on Drive (file store, backups) and in data/ on the admin machine were not deleted — delete them by hand if needed.'
    expect(hl.map(nhanCauXoaHanLuu)).toEqual([
      `Deleted the personal data of record "AB 1" on the server (4,493 files). ${driveEn}`,
      `Deleted the personal data of record "AB 1" on the server (3 files). 2 files are still used by other records / areas, so they were kept. ${driveEn}`,
      `Deleted 4,493 files of 12 records on the server. ${driveEn}`])
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
  })

  it('câu kết quả lưu/thêm/xóa/khôi phục Rà soát OCR theo ngôn ngữ (#1046 đợt 87)', () => {
    const rs = ['Không có gì thay đổi.', 'Đã lưu HS1#2', 'Đã lưu HS1#2 — C thành 262_215',
      'Đã lưu HS1#2 — C thành (trống: thiếu tờ / thửa)',
      'Đã thêm dòng HS1#tay1 (chép đủ các ô của HS1#2) — sửa rồi Lưu',
      'Đã thêm dòng HS1#tay1 (chép đủ các ô của HS1#2, ô đã sửa của dòng này cũng đã lưu) — sửa rồi Lưu',
      'Đã xóa dòng HS1#2', 'Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.',
      'Đã khôi phục 4493 ô của HS1#2', 'Đã thêm lại dòng HS1#2',
      'Đã khôi phục 4493 ô của 12 dòng, thêm lại 2 dòng; 3 ô đã được sửa tiếp, giữ nguyên; 1 dòng bỏ qua (dòng không còn, hoặc mã dòng đã có); 4 dòng lượt đó thêm vẫn để lại.',
      'Đã thêm lại 2 dòng.', 'Không có ô nào để khôi phục; 3 ô đã được sửa tiếp, giữ nguyên.']
    expect(rs.map(nhanThongBaoRaSoat)).toEqual(rs.map(s => s.replace('4493', '4.493')))
    expect(nhanThongBaoRaSoat('câu mới')).toBe('câu mới')
    expect(nhanThongBaoRaSoat('Đã khôi phục 1 ô của 1 dòng; phần mới.')).toBe('Đã khôi phục 1 ô của 1 dòng; phần mới.')
    expect(nhanThongBaoRaSoat(null)).toBe('')
    datNgonNgu('en')
    expect(rs.map(nhanThongBaoRaSoat)).toEqual(['Nothing changed.', 'Saved HS1#2', 'Saved HS1#2 — C became 262_215',
      'Saved HS1#2 — C became (blank: sheet / parcel missing)',
      'Added row HS1#tay1 (copied every cell of HS1#2) — edit then Save',
      'Added row HS1#tay1 (copied every cell of HS1#2, the edited cells of this row were saved too) — edit then Save',
      'Deleted row HS1#2', 'Those cells already hold the old values — nothing to restore.',
      'Restored 4,493 cells of HS1#2', 'Re-added row HS1#2',
      'Restored 4,493 cells of 12 rows, re-added 2 rows; 3 cells were edited since, kept as is; 1 rows skipped (row gone, or row code already exists); 4 rows added by that turn were left in place.',
      'Re-added 2 rows.', 'No cells to restore; 3 cells were edited since, kept as is.'])
    expect(nhanThongBaoRaSoat('câu mới')).toBe('câu mới')
  })

  it('câu kết quả lưu thẻ thửa/đồng bộ tự động theo ngôn ngữ (#1046 đợt 88)', () => {
    const tt = ['Đã lưu thửa 262_215', 'Đã lưu trạng thái đơn thửa 262_215',
      'Kéo 4493 thửa từ sheet về, đẩy 12 ô lên sheet.',
      'Kéo 3 thửa từ sheet về, đẩy 4493 ô lên sheet, 2 ô xung đột giữ giá trị trên web.']
    expect(tt.map(nhanCauTheThua)).toEqual(tt.map(x => x.replace('4493', '4.493')))
    expect(nhanCauTheThua('câu mới')).toBe('câu mới')
    expect(nhanCauTheThua(null)).toBe('')
    datNgonNgu('en')
    expect(tt.map(nhanCauTheThua)).toEqual(['Saved parcel 262_215', 'Saved application status of parcel 262_215',
      'Pulled 4,493 parcels from the sheet, pushed 12 cells to the sheet.',
      'Pulled 3 parcels from the sheet, pushed 4,493 cells to the sheet, 2 conflicting cells kept the web value.'])
    expect(nhanCauTheThua('câu mới')).toBe('câu mới')
  })

  it('lý do không đánh dấu bàn giao theo ngôn ngữ (#1046 đợt 89)', () => {
    const tt = ['Báo cáo không có hồ sơ nào trong BIEU 01 — không có gì để đánh dấu bàn giao.',
      'Báo cáo chưa đạt kiểm công thức — chưa đánh dấu bàn giao; xem lại rồi bấm Đánh dấu đã bàn giao.',
      'Người xuất không còn quyền sửa ở địa bàn này — chưa đánh dấu bàn giao.',
      'Không đánh dấu bàn giao được — báo cáo vẫn đã xuất; bấm Đánh dấu đã bàn giao ở bảng.']
    expect(tt.map(nhanCauBoBanGiao)).toEqual(tt)
    expect(nhanCauBoBanGiao('câu mới')).toBe('câu mới')
    datNgonNgu('en')
    expect(tt.map(nhanCauBoBanGiao)).toEqual([
      'The report has no records in BIEU 01 — there is nothing to mark as handed over.',
      'The report did not pass the formula check — not marked as handed over; review it, then click Mark as handed over.',
      'The exporter no longer has edit access to this area — not marked as handed over.',
      'Could not mark as handed over — the report was still exported; click Mark as handed over in the table.'])
    expect(nhanCauBoBanGiao('câu mới')).toBe('câu mới')
  })

  it('lỗi file/tóm tắt Báo cáo ngày theo ngôn ngữ (#1046 đợt 90)', () => {
    const tt = ['Không đọc được file báo cáo trên máy chủ (file hỏng) — báo quản trị viên.',
      'Không đọc được thông tin lần cập nhật gần nhất — bấm **▶ Cập nhật hôm nay** để ghi lại.']
    expect(tt.map(nhanCauBaoCaoNgay)).toEqual(tt)
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
    datNgonNgu('en')
    expect(tt.map(nhanCauBaoCaoNgay)).toEqual([
      'Could not read the report file on the server (file hỏng) — tell an administrator.',
      'Could not read the last-update information — press **▶ Update today** to record it again.'])
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
  })

  it('lý do/lỗi Thử quy đổi tờ theo ngôn ngữ (#1046 đợt 91)', () => {
    const tt = ['Địa bàn chưa có bảng quy đổi tờ: điền tay V theo bản đồ địa chính',
      'Xã Ngoài: không quy đổi tờ 12 — điền tay V nếu thửa thuộc địa bàn',
      'Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ 100 (có thể là 100, 230): điền tay V theo bản đồ địa chính',
      'Tờ 999 trên GCN ngoài bảng quy đổi tờ: điền tay V theo bản đồ địa chính']
    expect(tt.map(nhanLyDoQuyDoiTo)).toEqual(tt)
    expect(nhanLoiThuQuyDoi('Gõ số tờ ghi trên GCN (chỉ chữ số).')).toBe('Gõ số tờ ghi trên GCN (chỉ chữ số).')
    expect(nhanLyDoQuyDoiTo('câu mới')).toBe('câu mới')
    datNgonNgu('en')
    expect(tt.map(nhanLyDoQuyDoiTo)).toEqual([
      'This locality has no sheet conversion table yet: fill in V by hand from the cadastral map',
      'Xã Ngoài: sheet 12 is not converted — fill in V by hand if the parcel belongs to this locality',
      'The former commune in the parcel address on the certificate is unclear, so sheet 100 cannot be converted (it could be 100, 230): fill in V by hand from the cadastral map',
      'Sheet 999 on the certificate is outside the sheet conversion table: fill in V by hand from the cadastral map'])
    expect(nhanLoiThuQuyDoi('Gõ số tờ ghi trên GCN (chỉ chữ số).')).toBe('Type the sheet number on the certificate (digits only).')
    expect(nhanLyDoQuyDoiTo('câu mới')).toBe('câu mới')
  })

  it('cảnh báo tóm tắt Báo cáo ngày theo ngôn ngữ (#1046 đợt 92)', () => {
    datNgonNgu('vi')
    const tt = ['sheet "Mỏ Thổ 2" trùng thôn / TDP với sheet "Mỏ Thổ" — bỏ qua',
      'thôn "Bích Động" chưa có sheet trong file báo cáo — đổi tên file để chương trình tạo lại theo mẫu (số nhập tay phải nhập lại)',
      '4493 thửa ở tờ chưa gán thôn (232, 234-236) không tính cho thôn nào — gán tờ bản đồ cho từng thôn ở trang Quản trị',
      '12 thửa trên hồ sơ đã thu không xác định được thôn (tờ chưa gán thôn, phiên OCR không mang tên thôn) — không tính vào báo cáo',
      'Sổ bàn giao so_ban_giao.xlsx thiếu cột Mã hồ sơ / Báo cáo — lấy bản trong ban_giao/sao_luu/ của địa bàn — cột Đã bàn giao VPĐK lượt này không tự đếm']
    expect(tt.map(nhanCauBaoCaoNgay)).toEqual([tt[0], tt[1], tt[2]!.replace('4493', '4.493'), tt[3], tt[4]])
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
    datNgonNgu('en')
    expect(tt.map(nhanCauBaoCaoNgay)).toEqual([
      'sheet "Mỏ Thổ 2" duplicates the village / residential group of sheet "Mỏ Thổ" — skipped',
      'village "Bích Động" has no sheet in the report file — rename the file so the program recreates it from the template (hand-entered figures must be entered again)',
      '4,493 parcels on map sheets not assigned to any village (232, 234-236) are not counted for any village — assign map sheets to each village on the Admin page',
      '12 parcels on collected records could not be assigned a village (map sheet not assigned to a village, OCR session has no village name) — not counted in the report',
      'Handover log so_ban_giao.xlsx is missing the Record code / Report columns — take the copy in the area’s ban_giao/sao_luu/ — the Handed over to VPĐK column is not auto-counted this run'])
    expect(nhanCauBaoCaoNgay('câu mới')).toBe('câu mới')
  })

  it('lý do bỏ qua file trong ZIP hồ sơ quét theo ngôn ngữ (#1046 đợt 93)', () => {
    datNgonNgu('vi')
    const lyDo = ['ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại', 'không phải PDF / ảnh', 'lớn hơn 60 MB',
      'đường dẫn không hợp lệ', 'tổng dung lượng giải nén của ZIP vượt trần']
    expect(lyDo.map(nhanLyDoBoQuaZip)).toEqual(lyDo)
    expect(nhanLyDoBoQuaZip('lý do mới')).toBe('lý do mới')
    datNgonNgu('en')
    expect(lyDo.map(nhanLyDoBoQuaZip)).toEqual([
      'a ZIP inside a ZIP is not opened — extract it and upload again', 'not a PDF / image', 'larger than 60 MB',
      'invalid path', 'the ZIP total extracted size exceeds the limit'])
    expect(nhanLyDoBoQuaZip('lý do mới')).toBe('lý do mới')
  })

  it('cảnh báo Bước 1 máy chủ dựng theo ngôn ngữ (#1046 đợt 94)', () => {
    datNgonNgu('vi')
    const cau = ['Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên',
      'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè',
      'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè (người khác vừa chạy Bước 1) — chưa chạy; kiểm lại rồi bấm lần nữa nếu vẫn muốn ghi đè.',
      'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp',
      'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý',
      'Tên File TDP mới ("Bích Động") khác tổ dân phố của danh sách phân loại đang có ("Mỏ Thổ") — kiểm lại đúng file trước khi chạy',
      'Thôn chưa khai tờ bản đồ (không có file): Mỏ Thổ, Bích Động',
      'Đã có file tách theo thôn (chỉ thửa cần quy chủ) — chạy lại ghi đè file của từng thôn',
      'Đã có file tách theo thôn cũ — chạy lại ghi đè file của từng thôn cũ']
    expect(cau.map(nhanCanhBaoBuoc1)).toEqual(cau)
    expect(nhanCanhBaoBuoc1('cảnh báo mới')).toBe('cảnh báo mới')
    datNgonNgu('en')
    expect(cau.map(nhanCanhBaoBuoc1)).toEqual([
      'After classification, Step 2 runs automatically: new parcels are added to the tracking log — hand-entered data in the log is kept',
      'The classification list already has Step 1 results — they will be overwritten',
      'The classification list already has Step 1 results — they will be overwritten (someone else just ran Step 1) — not run yet; check again and click once more if you still want to overwrite.',
      'No old TDP file chosen to merge: only one file is used, the merge step is skipped',
      'No processed-parcel summary chosen: processed parcels are NOT filtered out',
      'The new TDP file name ("Bích Động") differs from the residential group of the existing classification list ("Mỏ Thổ") — check it is the right file before running',
      'Village with no map sheets declared (no file): Mỏ Thổ, Bích Động',
      'Split files by village already exist (parcels needing owner assignment only) — rerunning overwrites each village file',
      'Split files by former village already exist — rerunning overwrites each former village file'])
    expect(nhanCanhBaoBuoc1('cảnh báo mới')).toBe('cảnh báo mới')
  })

it('lỗi kiểm lựa chọn + lỗi ghi phân loại Bước 1 máy chủ dựng theo ngôn ngữ (#1046 đợt 118)', () => {
    datNgonNgu('vi')
    const cau = ['Chế độ phải là một trong phan_loai, tach_thon, tach_thon_cu.', 'Thiếu mã phiên.',
      'Mã phiên trống — gõ mã, ví dụ phien_2026-10-29',
      'Mã phiên "29/10" không dùng được: mã là tên một thư mục trong dot/ của địa bàn — không được là "." / "..", không có ký tự / \\ : * ? " < > |, không kết thúc bằng dấu chấm. Dùng chữ, số, gạch dưới, gạch ngang (ngày gõ 29-10 thay cho 29/10), ví dụ phien_2026-10-29',
      'Tên sheet đã xử lý không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu.',
      'Lọc theo chủ phải là tat_ca, co_chu hoặc can_quy_chu.', 'Lọc theo chủ chỉ dùng khi tách theo thôn.',
      'Chọn một trong hai: danh sách đã làm của địa bàn hoặc một file Tổng hợp thửa đã xử lý.', 'Chọn File TDP mới.',
      'Đường dẫn file không hợp lệ: ../TDP.xlsx',
      'Máy chủ chưa có file dau_vao/excel/TDP Mỏ Thổ.xlsx của địa bàn — đưa file lên trước.',
      'Tên đơn vị "-Mỏ Thổ" không được bắt đầu bằng dấu "-" (dòng lệnh hiểu nhầm thành tham số) — bỏ dấu "-" ở đầu',
      'Địa bàn chưa có danh sách đã làm trên máy chủ — chọn một file, hoặc nhờ quản trị viên đưa danh sách đã làm của địa bàn lên.',
      'Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.',
      'Máy chủ không có danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.',
      'Không đọc được danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.']
    expect(cau.map(nhanLoiBuoc1)).toEqual(cau)
    expect(nhanLoiBuoc1('lỗi mới')).toBe('lỗi mới')
    expect(nhanLoiBuoc1('')).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanLoiBuoc1)).toEqual([
      'The mode must be one of phan_loai, tach_thon, tach_thon_cu.', 'Session code is missing.',
      'Session code is empty — type a code, e.g. phien_2026-10-29',
      'Session code "29/10" cannot be used: the code is a folder name in the locality dot/ — it must not be "." / "..", contain the characters / \\ : * ? " < > |, or end with a dot. Use letters, digits, underscores and hyphens (write a date as 29-10, not 29/10), e.g. phien_2026-10-29',
      'Processed sheet name must not start with "-" (the command line would read it as an option) — remove the leading "-".',
      'Owner filter must be tat_ca, co_chu or can_quy_chu.', 'Owner filter is only used when splitting by village.',
      'Choose one of the two: the locality done list or a processed-parcel summary file.', 'Choose the new TDP file.',
      'Invalid file path: ../TDP.xlsx',
      'The server does not have file dau_vao/excel/TDP Mỏ Thổ.xlsx for this locality yet — upload the file first.',
      'Unit name "-Mỏ Thổ" must not start with "-" (the command line would read it as an option) — remove the leading "-"',
      'This locality has no done list on the server yet — choose a file, or ask an administrator to upload the locality done list.',
      'This locality has no classification list on the server yet — run Step 1 in Classify mode first.',
      'The server does not have the classification list that just ran — Step 1 figures on Progress and Map are unchanged.',
      'Could not read the classification list that just ran — Step 1 figures on Progress and Map are unchanged.'])
    expect(nhanLoiBuoc1('lỗi mới')).toBe('lỗi mới')
  })

  it('cột Tờ tóm tắt + dòng lỗi file .dgn Bộ bản đồ máy chủ dựng theo ngôn ngữ (#1046 đợt 121)', () => {
    datNgonNgu('vi')
    expect(nhanToFile('12 tờ: 1, 2, 3, 4, 5, 6 …')).toBe('12 tờ: 1, 2, 3, 4, 5, 6 …')
    expect(nhanToFile('1, 2, 3')).toBe('1, 2, 3')
    expect(nhanToFile('')).toBe('')
    expect(nhanLoiFile('tờ 85: không đọc được khung tờ; tờ 86: thiếu lớp thửa'))
      .toBe('tờ 85: không đọc được khung tờ; tờ 86: thiếu lớp thửa')
    expect(nhanLoiFile('lỗi lạ')).toBe('lỗi lạ')
    expect(nhanLoiFile('')).toBe('')
    datNgonNgu('en')
    expect(nhanToFile('12 tờ: 1, 2, 3, 4, 5, 6 …')).toBe('12 sheets: 1, 2, 3, 4, 5, 6 …')
    expect(nhanToFile('1, 2, 3')).toBe('1, 2, 3')
    expect(nhanLoiFile('tờ 85: không đọc được khung tờ; tờ 86: thiếu lớp thửa'))
      .toBe('sheet 85: không đọc được khung tờ; sheet 86: thiếu lớp thửa')
    expect(nhanLoiFile('lỗi lạ')).toBe('lỗi lạ')
  })

  it('tên cột bảng Sổ theo dõi theo ngôn ngữ (#1046 đợt 119)', () => {
    const cot = ['Mã tờ-thửa', 'Loại đất', 'Diện tích', 'Thông tin chủ', 'Hồ sơ GCN/GT', 'Đơn ĐKĐĐ', 'Kiểm tra', 'Ghi chú', 'Cột lạ']
    datNgonNgu('vi')
    expect(cot.map(nhanCotSo)).toEqual(cot)
    datNgonNgu('en')
    expect(cot.map(nhanCotSo)).toEqual(['Sheet-parcel code', 'Land type', 'Area', 'Owner info', 'Certificate record',
      'Registration application', 'Check', 'Note', 'Cột lạ'])
  })

  it('nhãn loại việc nền máy chủ theo ngôn ngữ, loại lạ giữ mã (#1046 đợt 123)', () => {
    const viec = (loai: string): ViecTho => ({ id: 1, loai, tham_so: {}, trang_thai: 'cho', tien_do: 0, thong_bao: null,
      ket_qua: null, loi: null, qua_han: false, tao_luc: null, xong_luc: null })
    const loai = ['bao_cao', 'cap_nhat_so', 'doc_bia', 'do_gt', 'sheet_bcn', 'xoa_anh', 'anh_trang', 'anh_ra_soat',
      'doc_phieu', 'anh_don', 'loai_la']
    datNgonNgu('vi')
    expect(loai.map(l => moTa(viec(l)))).toEqual(['Bước 5 — Báo cáo Excel', 'Cập nhật sổ theo dõi', 'Đọc mã bìa hồ sơ',
      'Dò thẻ trang GT', 'Đưa Báo cáo ngày lên Google Sheet', 'Xóa ảnh cũ khỏi đĩa', 'Ảnh trang hồ sơ', 'Ảnh rà soát OCR',
      'Đọc phiếu kê thửa', 'Ảnh thẻ trong đơn', 'loai_la'])
    datNgonNgu('en')
    expect(loai.map(l => moTa(viec(l)))).toEqual(['Step 5 — Excel report', 'Update tracking book', 'Read record cover code',
      'Detect GT page card', 'Upload daily report to Google Sheet', 'Delete old images from disk', 'Record page image',
      'OCR review image', 'Read parcel declaration form', 'ID card image in form', 'loai_la'])
  })

  it('giá trị ô chọn + cột Kiểm tra Sổ theo dõi theo ngôn ngữ (#1046 đợt 125)', () => {
    const gt: [string, string][] = [['Xác minh chủ', 'Đã xác minh'], ['Xác minh chủ', 'Đã đối chiếu'], ['Tình trạng cấp GCN', 'Chưa cấp'],
      ['Tình trạng giấy', 'Báo mất'], ['Đã thu CCCD', 'Chưa'], ['Đã thu GCN', 'Không áp dụng'],
      ['Kiểm tra', 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'],
      ['Kiểm tra', 'Đã xác minh nhưng trống chủ sử dụng'], ['Ghi chú', 'Đã xác minh'], ['Xác minh chủ', 'giá trị lạ']]
    datNgonNgu('vi')
    expect(gt.map(([c, v]) => nhanGiaTriSo(c, v))).toEqual(gt.map(([, v]) => v))
    datNgonNgu('en')
    expect(gt.map(([c, v]) => nhanGiaTriSo(c, v))).toEqual(['Verified', 'Cross-checked', 'Not issued', 'Reported lost', 'Not yet',
      'Not applicable', 'Certificate not issued → Certificate collected must be Not applicable',
      'Verified but the user name is empty', 'Đã xác minh', 'giá trị lạ'])
  })

  it('câu lỗi máy chủ Sổ theo dõi / Tiến độ / Báo cáo ngày theo ngôn ngữ (#1046 đợt 140)', () => {
    const so = ['Lọc phải là một trong (tất cả), Đã nộp, Chưa nộp.', 'Không có địa bàn này.',
      'Không có cột "Chủ sử dụng" để sắp xếp.', 'Địa bàn chưa khai thôn cũ để xem theo đó.',
      'Địa bàn chưa khai tờ bản đồ của TDP để xem theo đó.', 'Chọn Xem theo thôn / thôn cũ trước khi chọn thôn.',
      'Sổ không có sheet đó.', 'Không có "Mỏ Thổ" trong danh sách thôn cũ.',
      'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.',
      'Chưa có sổ theo dõi của địa bàn này.', 'Địa chỉ Gmail không hợp lệ.',
      'a@example.com không có trong danh sách chia sẻ.', 'Không có dòng này trong sổ theo dõi.',
      'Dòng này chưa ghi mã hồ sơ ở cột Hồ sơ GCN/GT hay Đơn ĐKĐĐ.',
      'Chưa có hồ sơ 262_289 trên máy chủ (chưa OCR, hoặc mã trong sổ sai) — kiểm lại mã ở cột Hồ sơ GCN/GT / Đơn ĐKĐĐ.',
      'Hồ sơ của dòng này không có file đó — mở lại hộp Xem hồ sơ.',
      'Máy chủ chưa đặt thư mục kho tệp nên chưa xem được hồ sơ — báo quản trị viên.',
      'File này của hồ sơ chưa có trên máy chủ.',
      'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.',
      '262_289: cột "Chủ sử dụng" không được sửa trên web',
      '262_289: "Đã thu CCCD" phải là một trong [\'Chưa\', \'Đã thu CCCD\']',
      '262_289: cột "Chủ sử dụng" không được sửa trên web; 262_290: "Đã thu GCN" phải là một trong [\'Chưa\', \'Đã thu GCN\', \'Không áp dụng\']',
      'câu lạ']
    const td = ['Không có địa bàn này.', 'Kỳ phải là tuan hoặc thang.', 'câu lạ']
    const bcn = ['Không có địa bàn này.', 'Chưa có file báo cáo.',
      'Chưa có file báo cáo của địa bàn — người có quyền sửa địa bàn mở tab này thì file được tạo theo mẫu.',
      'File báo cáo đã có.', 'Máy chủ chưa đặt thư mục kho tệp nên chưa lưu được file báo cáo — báo quản trị viên.',
      'Máy chủ hết quyền vào Google Drive (token tài khoản kho hết hiệu lực) — báo quản trị viên.',
      'Google Drive chưa trả lời — thử lại sau ít phút.',
      'Máy chủ chưa nối Google Drive nên chưa có bản Google Sheet — báo quản trị viên.',
      'File báo cáo không còn trong kho tệp của máy chủ — báo quản trị viên.',
      'Địa chỉ Gmail không hợp lệ.', 'Không cập nhật được báo cáo.',
      'Chưa có thôn nào — khai danh sách thôn ở trang Quản trị rồi mở lại trang.',
      'Chưa có TDP nào — nhờ quản trị viên khai danh sách TDP ở trang Quản trị rồi mở lại trang.',
      'Chưa có thôn / TDP nào — nhờ quản trị viên khai danh sách thôn / TDP rồi gửi lại bản cài rồi mở lại trang.',
      'Không lưu được: file không phải Excel (.xlsx) hoặc bị hỏng', 'Không lưu được: không đọc được file',
      'Không đọc được file báo cáo trên máy chủ (file không phải Excel (.xlsx) hoặc bị hỏng) — báo quản trị viên.',
      'Loại đất không có trong mẫu: xyz, abc', 'a@example.com không có trong danh sách chia sẻ.', 'câu lạ']
    datNgonNgu('vi')
    expect(so.map(nhanLoiSo)).toEqual(so)
    expect(td.map(nhanLoiTienDo)).toEqual(td)
    expect(bcn.map(nhanLoiBaoCaoNgay)).toEqual(bcn)
    expect(nhanLoiSo('')).toBe('')
    expect(nhanLoiTienDo(null)).toBe('')
    expect(nhanLoiBaoCaoNgay(undefined)).toBe('')
    datNgonNgu('en')
    expect(so.map(nhanLoiSo)).toEqual([
      'The filter must be one of (all), Submitted, Not submitted.', 'This locality does not exist.',
      'There is no column "Chủ sử dụng" to sort by.', 'This locality has not declared former villages to view by.',
      'This locality has not declared map sheets for each residential group to view by.',
      'Choose View by village / former village before choosing a village.',
      'The register has no such sheet.', '"Mỏ Thổ" is not in the former village list.',
      'The server is not connected to Google Drive yet, so there is no Google Sheet copy — tell an administrator.',
      'This locality has no tracking register yet.', 'That Gmail address is not valid.',
      'a@example.com is not in the sharing list.', 'This row is not in the tracking register.',
      'This row has no record code in the Certificate / ID record or Land registration form column yet.',
      'Record 262_289 is not on the server yet (not OCR-processed, or the code in the register is wrong) — check the code in the Certificate / ID record / Land registration form column.',
      'The record for this row has no such file — reopen the View record dialog.',
      'The server has no file-store folder set yet, so records cannot be viewed — tell an administrator.',
      'This file of the record is not on the server yet.',
      'Someone else just edited this row — not saved; view the new version and edit again.',
      '262_289: column "Chủ sử dụng" cannot be edited on the web',
      '262_289: "CCCD collected" must be one of [\'Not yet\', \'CCCD collected\']',
      '262_289: column "Chủ sử dụng" cannot be edited on the web; 262_290: "Certificates collected" must be one of [\'Not yet\', \'Certificates collected\', \'Not applicable\']',
      'câu lạ'])
    expect(td.map(nhanLoiTienDo)).toEqual(['This locality does not exist.', 'The period must be tuan or thang.', 'câu lạ'])
    expect(bcn.map(nhanLoiBaoCaoNgay)).toEqual([
      'This locality does not exist.', 'There is no report file yet.',
      'This locality has no report file yet — when someone with edit rights for the locality opens this tab, the file is created from the template.',
      'The report file already exists.',
      'The server has no file-store folder set yet, so the report file cannot be saved — tell an administrator.',
      'The server has lost access to Google Drive (the store account token has expired) — tell an administrator.',
      'Google Drive has not responded — try again in a few minutes.',
      'The server is not connected to Google Drive yet, so there is no Google Sheet copy — tell an administrator.',
      'The report file is no longer in the server file store — tell an administrator.',
      'That Gmail address is not valid.', 'Could not update the report.',
      'No village yet — declare the village list on the Admin page, then reopen the page.',
      'No residential group yet — ask an administrator to declare the residential group list on the Admin page, then reopen the page.',
      'No village / residential group yet — ask an administrator to declare the village / residential group list and send back an updated install, then reopen the page.',
      'Could not save: the file is not an Excel (.xlsx) file or is damaged',
      'Could not save: the file could not be read',
      'Could not read the report file on the server (the file is not an Excel (.xlsx) file or is damaged) — tell an administrator.',
      'Land types not in the template: xyz, abc', 'a@example.com is not in the sharing list.', 'câu lạ'])
  })

  it('câu vấn đề tự phát hiện Rà soát OCR theo ngôn ngữ (#1046 đợt 129)', () => {
    const cau = ['Không có thẻ CCCD đọc được trong hồ sơ: H/I/J/K/L theo đơn, xem ảnh',
      'Không có trang đơn ĐKĐĐ: C/T/U/X/Z/AA trống', 'Số phát hành đọc mờ',
      'THUA_KE_CAN_XAC_MINH: chủ đã mất, cần xác minh thừa kế',
      'Thẻ CCCD không đọc được số định danh: gt.pdf trang 2',
      'Tên trên đơn "Nguyễn Văn A" khác thẻ CCCD "Nguyễn Văn B" (gần giống — OCR có thể sai một chữ): H theo thẻ, xem ảnh',
      'CẦN SOÁT: chủ trên GCN đã mất, chưa thấy đăng ký thừa kế — I ghi Chết, O/P/Q người nhận, R Thừa kế; xác minh quyền thừa kế trước khi đạt chuẩn',
      'Tờ 12 thửa 34 không có trong sổ theo dõi: kiểm tra tờ/thửa trên đơn', 'câu lạ']
    datNgonNgu('vi')
    expect(cau.map(nhanVanDeRs)).toEqual(cau)
    datNgonNgu('en')
    expect(cau.map(nhanVanDeRs)).toEqual([
      'No readable ID card in the record: H/I/J/K/L follow the form, check the image',
      'No ĐKĐĐ form page: C/T/U/X/Z/AA are empty', 'Issue number read blurry',
      'THUA_KE_CAN_XAC_MINH: the owner has died, inheritance must be verified',
      'The ID card number could not be read: gt.pdf page 2',
      'The name on the form "Nguyễn Văn A" differs from the ID card "Nguyễn Văn B" (similar — OCR may have misread one letter): H follows the card, check the image',
      'NEEDS REVIEW: the owner on the GCN has died and no inheritance registration is recorded yet — I is set to Deceased, O/P/Q hold the recipients, R is Inheritance; verify inheritance rights before marking standard',
      'Sheet 12 parcel 34 is not in the tracking book: check the sheet/parcel on the form', 'câu lạ'])
  })

  it('câu vấn đề tự phát hiện còn lại Rà soát OCR theo ngôn ngữ (#1046 đợt 130)', () => {
    const cau = ['Thẻ CCCD không đọc được tên: H theo đơn',
      'Trang Những thay đổi ghi chuyển quyền MỘT PHẦN thửa (giảm diện tích / phần còn lại): H–N giữ chủ ở trang cấp — xác minh chủ sử dụng và diện tích còn lại',
      'Hồ sơ có thêm thẻ CCCD không phải người kê khai (không lập dòng): Nguyễn Văn C (001)',
      'Cột Z = XYZ không có trong danh sách chọn của mẫu (ONT, CLN): xem lại',
      'Biến động đính chính tên thành "Nguyễn Văn B" (tên cũ "Nguyễn Văn A"): không xác định được chủ nào trên GCN — xem ảnh, sửa H',
      'GCN có chuyển quyền (chuyển nhượng): H–N ghi người nhận ở lần thay đổi cuối; chủ cũ không lập dòng: Nguyễn Văn A',
      'Thẻ GT không đọc được số định danh (không lập dòng): gt.pdf trang 3',
      'Danh xưng trên GCN "" không rõ giới tính: điền K',
      'Cột T: GCN ghi "12a" (không phải số tờ/thửa): để trống', 'câu lạ']
    datNgonNgu('vi')
    expect(cau.map(nhanVanDeRs)).toEqual(cau)
    datNgonNgu('en')
    expect(cau.map(nhanVanDeRs)).toEqual([
      'The ID card name could not be read: H follows the form',
      'The Changes page records a PARTIAL parcel transfer (reduced area / remainder): H–N keep the owner on the issue page — verify the user and the remaining area',
      'The record has an extra ID card that is not the declarant (no row created): Nguyễn Văn C (001)',
      'Column Z = XYZ is not in the template pick list (ONT, CLN): review it',
      'A change entry corrects the name to "Nguyễn Văn B" (old name "Nguyễn Văn A"): could not tell which owner on the GCN — check the image, fix H',
      'The GCN has a transfer (chuyển nhượng): H–N hold the recipient from the last change; former owners get no row: Nguyễn Văn A',
      'The GT card ID number could not be read (no row created): gt.pdf page 3',
      'The form of address on the GCN "" does not show the gender: fill in K',
      'Column T: the GCN shows "12a" (not a sheet/parcel number): leave empty', 'câu lạ'])
  })

  it('nhãn lệnh tripod theo ngôn ngữ (#1046 đợt 127)', () => {
    const nhan = ['CCCD mặt trước', 'CCCD mặt sau', 'AB 123 · GCN trang 3', 'AB 123 · chụp lại GT trang 2',
      'Hồ sơ chưa có mã · GCN trang 1', 'nhãn lạ']
    datNgonNgu('vi')
    expect(nhan.map(nhanLenhTripod)).toEqual(nhan)
    datNgonNgu('en')
    expect(nhan.map(nhanLenhTripod)).toEqual(['ID card front', 'ID card back', 'AB 123 · GCN page 3',
      'AB 123 · retake GT page 2', 'Record without a code · GCN page 1', 'nhãn lạ'])
  })

  it('lý do rà soát thẻ thửa theo ngôn ngữ (#1046 đợt 124)', () => {
    const cau = ['Thiếu số tờ hoặc số thửa (không gom/xóa như trùng)',
      'Giá trị lạ ở cột "Đã thu hồi": \'x\' (không coi là thu hồi)',
      'Mã loại đất ghép "ONT+CLN": phân loại theo mã đầu "ONT", cần xác nhận',
      'Mã loại đất "XYZ" không có trong danh mục', 'Trống mã loại đất']
    datNgonNgu('vi')
    expect(cau.map(nhanLyDoRaSoat)).toEqual(cau)
    expect(nhanLyDoRaSoat('lệch diện tích')).toBe('lệch diện tích')
    expect(nhanLyDoRaSoat('')).toBe('')
    datNgonNgu('en')
    expect(cau.map(nhanLyDoRaSoat)).toEqual([
      'Missing sheet or parcel number (not merged/deleted as a duplicate)',
      'Unexpected value in column "Đã thu hồi": \'x\' (not treated as recovered)',
      'Combined land-type code "ONT+CLN": classified by first code "ONT", needs confirmation',
      'Land-type code "XYZ" is not in the catalog', 'Empty land-type code'])
    expect(nhanLyDoRaSoat('lệch diện tích')).toBe('lệch diện tích')
  })

  it('câu thông báo khôi phục Lịch sử theo ngôn ngữ (#1046 đợt 126)', () => {
    const cau = ['Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.', 'Đã khôi phục 3 ô của HS1-2',
      'Đã thêm lại dòng HS1-2',
      'Đã khôi phục 5 ô của 2 dòng, thêm lại 1 dòng; 2 ô đã được sửa tiếp, giữ nguyên; 1 dòng bỏ qua (dòng không còn, hoặc mã dòng đã có); 3 dòng lượt đó thêm vẫn để lại.',
      'Không có ô nào để khôi phục; 1 ô đã được sửa tiếp, giữ nguyên.']
    datNgonNgu('vi')
    expect(cau.map(nhanThongBaoKhoiPhuc)).toEqual(cau)
    expect(nhanThongBaoKhoiPhuc('câu lạ')).toBe('câu lạ')
    datNgonNgu('en')
    expect(cau.map(nhanThongBaoKhoiPhuc)).toEqual([
      'Those cells already hold the old values — nothing to restore.', 'Restored 3 cells of HS1-2',
      'Added row HS1-2 back',
      'Done: restored 5 cells of 2 rows, added back 1 rows; 2 cells edited since, left as they are; 1 rows skipped (row gone, or row code already present); 3 rows added in that round left in place.',
      'No cells to restore; 1 cells edited since, left as they are.'])
    expect(nhanThongBaoKhoiPhuc('câu lạ')).toBe('câu lạ')
  })

  it('cảnh báo đơn Nhập đơn máy chủ dựng theo ngôn ngữ (#1046 đợt 97)', () => {
    datNgonNgu('vi')
    const cau = ['Chưa có chữ ký từ điện thoại — "<Mã> - GCN.pdf" là đơn chưa ký (in ra ký tay, hoặc ký trên điện thoại rồi lưu).',
      'Chưa có ảnh CCCD — hồ sơ lưu không có "HS1 - GT.pdf", dòng báo cáo thiếu ngày sinh / giới tính (Bước 5 xếp Chưa đạt chuẩn): chụp bằng điện thoại hoặc chọn file ảnh / PDF thẻ ở trên, hoặc lưu rồi bổ sung sau.',
      'Mới có một mặt thẻ CCCD — nên nạp đủ hai mặt.',
      'Đơn điện thoại gửi: Lưu thay đổi dựng lại "HS1 - GCN.pdf" từ mẫu (thay bản điện thoại gửi); sau đó điện thoại sửa rồi gửi lại đơn này sẽ bị từ chối, không đè bản sửa ở đây.',
      'Đơn đã chuyển vào OCR: Lưu thay đổi gỡ kết quả OCR cũ của đơn khỏi phiên (dòng rà soát Loại bỏ) và đưa đơn về Đã lưu — bấm Chuyển vào OCR để OCR lại.',
      'CCCD: giữ "HS1 - GT.pdf" điện thoại gửi (không có ảnh hai mặt thẻ để nạp vào form); chọn ảnh thẻ mới thì thay.',
      'CCCD: hai mặt thẻ lấy từ "HS1 - GT.pdf" điện thoại gửi; Lưu thay đổi dựng lại trang CCCD theo mẫu đơn (chọn ảnh thẻ mới thì thay).',
      'Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: "Sổ hộ khẩu".',
      'Mã có hậu tố "(2)" (đơn thứ 2 cùng thửa đầu) — trang chưa giữ được hậu tố này nên Lưu thay đổi sẽ bị từ chối vì trùng mã đơn đầu; sửa đơn này trên điện thoại.']
    expect(cau.map(nhanCanhBaoDon)).toEqual(cau)
    expect(nhanCanhBaoDon('cảnh báo mới')).toBe('cảnh báo mới')
    datNgonNgu('en')
    expect(cau.map(nhanCanhBaoDon)).toEqual([
      'No signature from the phone yet — "<Mã> - GCN.pdf" is an unsigned application (print it to sign by hand, or sign on the phone and save).',
      'No ID card photo yet — the saved record has no "HS1 - GT.pdf", and the report row lacks date of birth / gender (Step 5 marks it Not up to standard): take a photo with the phone or choose an ID card image / PDF file above, or save and add it later.',
      'Only one side of the ID card so far — add both sides.',
      'Phone-submitted application: Save changes rebuilds "HS1 - GCN.pdf" from the template (replacing the phone submission); after that, editing and resubmitting this application from the phone will be refused and will not overwrite the edit here.',
      'Application already moved into OCR: Save changes removes its old OCR result from the session (the review row is Removed) and returns it to Saved — click Move into OCR to OCR it again.',
      'ID card: keeping the phone-submitted "HS1 - GT.pdf" (no two-sided card photos to load into the form); choosing new card photos replaces it.',
      'ID card: both card sides come from the phone-submitted "HS1 - GT.pdf"; Save changes rebuilds the ID card page from the application template (choosing new card photos replaces it).',
      'Attached documents: the page has only three rows — not loaded into the form: "Sổ hộ khẩu".',
      'Code with suffix "(2)" (application number 2 for the same first parcel) — the page cannot keep this suffix yet, so Save changes will be refused for clashing with the first application code; edit this application on the phone.'])
    expect(nhanCanhBaoDon('cảnh báo mới')).toBe('cảnh báo mới')
  })

  it('câu thiếu dung-don ở hộp Lưu Nhập đơn theo ngôn ngữ (#1046 đợt 132)', () => {
    datNgonNgu('vi')
    const cau = ['Địa bàn chưa khai mã xã — nhờ quản trị viên khai mã xã của địa bàn trên máy chủ',
      'Chưa có tờ bản đồ / số thửa',
      'Chưa có tờ bản đồ / số thửa ở dòng đầu bảng thửa',
      'Mã 1234567 không hợp lệ — tờ bản đồ và số thửa chỉ gồm chữ số (tối đa 5, có thể thêm một chữ cái), ví dụ tờ 23 thửa 67',
      'Địa bàn chưa có danh sách thôn — nhờ quản trị viên khai danh sách thôn trên máy chủ',
      'Địa bàn chưa có danh sách TDP — nhờ quản trị viên khai danh sách TDP trên máy chủ',
      'Địa bàn chưa có danh sách thôn / TDP — nhờ quản trị viên khai danh sách thôn / TDP trên máy chủ']
    expect(cau.map(nhanThieuDon)).toEqual(cau)
    expect(nhanThieuDon('câu thiếu mới')).toBe('câu thiếu mới')
    datNgonNgu('en')
    expect(cau.map(nhanThieuDon)).toEqual([
      'The locality has no commune code yet — ask an administrator to set the locality commune code on the server',
      'No map sheet / parcel number yet',
      'No map sheet / parcel number yet in the first row of the parcel table',
      'Code 1234567 is not valid — the map sheet and parcel number must be digits only (at most 5, optionally followed by one letter), for example sheet 23 parcel 67',
      'The locality has no village list yet — ask an administrator to set the village list on the server',
      'The locality has no residential group list yet — ask an administrator to set the residential group list on the server',
      'The locality has no village / residential group list yet — ask an administrator to set the village / residential group list on the server'])
    expect(nhanThieuDon('câu thiếu mới')).toBe('câu thiếu mới')
  })

  it('dòng thống kê kết quả Bước 1/Bước 2/tách thôn theo ngôn ngữ (#1046 đợt 137)', () => {
    const dong = ['📊 TỔNG HỢP 3779 dòng (UBND riêng 120; cần rà soát 45)',
      '   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.',
      '   Lưu ý: thửa ở tờ chung nằm trong file của mọi thôn cũ có tờ đó — không cộng các thôn cũ để ra tổng cả xã.',
      '   Lưu ý: thửa ở tờ chung nằm trong file của mọi thôn có tờ đó — không cộng các thôn để ra tổng cả phường.',
      '   Lưu ý: thửa ở tờ chung nằm trong file của mọi thôn có tờ đó — không cộng các thôn để ra tổng cả đặc khu.',
      '   Giữ 100 dòng cũ, thêm 5 thửa mới, tổng 105; xung đột nguồn: 2',
      '   ⚠ Xem sheet "Xung đột nguồn" và tự quyết định, script không ghi đè.', '='.repeat(80)]
    datNgonNgu('vi')
    expect(dong.map(nhanDongThongKeBuoc1)).toEqual(dong)
    datNgonNgu('en')
    expect(dong.map(nhanDongThongKeBuoc1)).toEqual(['📊 SUMMARY 3779 rows (UBND separate 120; needs review 45)',
      '   Note: do not add the TỔNG HỢP sheet to the child sheets when counting parcels.',
      '   Note: parcels on a shared sheet are in the file of every old village with that sheet — do not add the old village files up to the whole commune total.',
      '   Note: parcels on a shared sheet are in the file of every village with that sheet — do not add the village files up to the whole ward total.',
      '   Note: parcels on a shared sheet are in the file of every village with that sheet — do not add the village files up to the whole special zone total.',
      '   Kept 100 old rows, added 5 new parcels, total 105; source conflicts: 2',
      '   ⚠ Check the "Xung đột nguồn" sheet and decide yourself; the script does not overwrite.', '='.repeat(80)])
    expect(nhanDongThongKeBuoc1('dòng mới')).toBe('dòng mới')
  })

  it('câu lỗi 422 riêng Nhập đơn theo ngôn ngữ (#1046 đợt 138; nhãn kiểu lệch đã ở đợt 134)', () => {
    datNgonNgu('vi')
    const cau = ['Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.',
      'Chữ gõ không được có "{{" hoặc "}}" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.',
      'Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.',
      'Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.',
      'Ngày thông báo không hợp lệ — chọn lại ngày.',
      'Mã đơn điện thoại không hợp lệ — tải lại trang (F5).',
      'Thôn "Mỏ Thổ" không có trong danh sách thôn của địa bàn.',
      'TDP "Minh Đức" không có trong danh sách TDP của địa bàn.',
      'Thôn / TDP "X" không có trong danh sách thôn / TDP của địa bàn.',
      'Chọn thôn của hồ sơ.', 'Chọn TDP của hồ sơ.', 'Chọn thôn / TDP của hồ sơ.',
      'Ngày trên đơn không hợp lệ.',
      'Mã hồ sơ phải có chữ số, không chứa \\ / : * ? " < > |, tối đa 40 ký tự (ví dụ AA 00305474)',
      'Đơn đã lưu là mẫu Nông nghiệp nhiều thửa — sửa được nội dung, không đổi được loại đơn. Muốn đổi loại: hủy đơn này ở cột Theo ngày rồi nhập đơn mới.',
      'Có sha256 sai dạng trong danh sách.', 'sha256 sai dạng.', 'Ngày phải dạng yyyy-mm-dd.']
    // tiếng Việt giữ nguyên câu gốc máy chủ từng chữ
    expect(cau.map(c => cauLoiMayChu('du_lieu_sai', 422, c, { truong: ['thon'] }))).toEqual(cau)
    datNgonNgu('en')
    expect(cau.map(c => cauLoiMayChu('du_lieu_sai', 422, c, { truong: ['thon'] }))).toEqual([
      'The form template is not in the list — reload the page (F5) and choose again.',
      'Typed text must not contain "{{" or "}}" (they clash with the Word template placeholders) — fix that field.',
      'The "in use since" date is not valid — choose the date again.',
      'The "in use since" date must be from 01/01/1900 to today.',
      'The notice date is not valid — choose the date again.',
      'The phone form code is not valid — reload the page (F5).',
      'Village "Mỏ Thổ" is not in the village list of this locality.',
      'Residential group "Minh Đức" is not in the residential group list of this locality.',
      'Village / residential group "X" is not in the village / residential group list of this locality.',
      'Choose the village for this file.', 'Choose the residential group for this file.',
      'Choose the village / residential group for this file.',
      'The date on the form is not valid.',
      'The file code must contain digits, must not contain \\ / : * ? " < > |, at most 40 characters (for example AA 00305474)',
      'The saved form is the Agriculture, multiple parcels template — its content can be edited, but the form type cannot be changed. To change type: cancel this form in the By date column, then enter a new form.',
      'A sha256 in the list has the wrong format.', 'The sha256 has the wrong format.',
      'The date must be in yyyy-mm-dd format.'])
    // câu 422 lạ vẫn câu chung theo mã + trường như cũ
    expect(cauLoiMayChu('du_lieu_sai', 422, 'Câu 422 mới', { truong: ['ten'] }))
      .toBe('Submitted data is missing or has the wrong type: ten')
  })

  it('đuôi máy chủ đợt 146: dong_bo_sheet + lý do kéo TDP + lỗi ZIP hồ sơ quét + chẩn đoán so-do (#1046)', () => {
    const loiDb = ['Máy chủ chưa có khóa service account Drive — chưa đẩy được.',
      'Google từ chối khóa service account Drive — kiểm tra khóa trên máy chủ.',
      'Service account không có quyền với file sheet này — chia sẻ file quyền Editor cho service account rồi thử lại.',
      'Drive trả lỗi 503 — chưa ghi gì, thử lại sau.',
      'TDP Mỏ Thổ chưa có file sheet trên Drive — chưa đẩy được.',
      'TDP Mỏ Thổ chưa có file sheet trên Drive — chưa đồng bộ được.',
      'Service account chưa có quyền sửa file TDP_Mo_Tho.xlsx — chia sẻ quyền Editor rồi thử lại.',
      'File tải về không khớp md5 Drive báo — dừng, thử lại.',
      'Đang có lượt đẩy sheet Mỏ Thổ chạy — đợi xong rồi thử lại.',
      'Sheet hoặc dữ liệu đã đổi từ lúc xem diff — bấm Đẩy lên Drive để xem diff mới rồi xác nhận lại.',
      'Đã upload nhưng tải lại kiểm chứng lệch 1234 ô — chưa lưu mốc, kiểm tra file trên Drive ngay.']
    const loiZip = ['File ZIP hỏng, không mở được.', 'File rỗng.', 'Loại phải là gcn hoặc ddk.',
      'ZIP bị từ chối: Quá nhiều mục trong ZIP (12345 > 10000); Tổng dung lượng giải nén quá lớn (5368709120 byte); '
      + 'Tỷ lệ nén bất thường (250x), nghi zip bomb; Đường dẫn tuyệt đối: /etc/passwd; Path traversal: ../x.pdf; '
      + 'Symlink không được phép: lien-ket.pdf; Trùng tên (không phân biệt hoa thường trên Windows): A.pdf ~ a.pdf',
      'Trong ZIP không có file PDF / ảnh nào dùng được (không phải PDF / ảnh).',
      'Trong ZIP không có file PDF / ảnh nào dùng được.']
    const lyDoKeo = ['Thửa 275_70 có 2 dòng nguồn trên sheet — không kéo.',
      'Ô sheet là công thức — không kéo.',
      "Giá trị trên sheet 'đã xong' ngoài danh mục cột Trạng thái — không kéo.",
      'Cả sheet và CSDL cùng đổi khác nhau — DB thắng, giữ giá trị trên web.',
      'Thửa không thuộc TDP Mỏ Thổ trong danh sách phân loại — không kéo về.']
    const lyDoSoDo = ['Chưa cài pg_stat_statements trong CSDL này — chạy CREATE EXTENSION pg_stat_statements bằng tài khoản postgres (docs/quan-tri-may-chu.md mục 4).',
      'pg_stat_statements chưa nạp — thêm vào shared_preload_libraries của PostgreSQL rồi khởi động lại PostgreSQL (docs/quan-tri-may-chu.md mục 4).',
      'Không đọc được pg_stat_statements: 42501.', 'Không đọc được pg_stat_statements: lỗi lạ.']
    datNgonNgu('vi')
    // tiếng Việt giữ nguyên câu gốc máy chủ từng chữ (cauLoiMayChu vi trả loiGoc; helper khớp khóa vi nguyên văn)
    expect(loiDb.map(c => cauLoiMayChu('dong_bo_sheet', 502, c))).toEqual(loiDb)
    expect(loiZip.map(c => cauLoiMayChu('du_lieu_sai', 422, c, { truong: ['zip'] }))).toEqual(loiZip)
    expect(lyDoKeo.map(nhanLyDoDiff)).toEqual(lyDoKeo)
    expect(lyDoSoDo.map(nhanLyDoTruyVanCham)).toEqual(lyDoSoDo)
    datNgonNgu('en')
    expect(KHOA_THEO_MA_LOI.dong_bo_sheet).toBe('loi.dong_bo_sheet')
    expect(loiDb.map(c => cauLoiMayChu('dong_bo_sheet', 502, c))).toEqual([
      'The server has no Drive service account key yet — cannot push yet.',
      'Google rejected the Drive service account key — check the key on the server.',
      'The service account has no access to this sheet file — share the file with Editor access for the service account, then try again.',
      'Drive returned error 503 — nothing was written, try again later.',
      'TDP Mỏ Thổ has no sheet file on Drive yet — cannot push yet.',
      'TDP Mỏ Thổ has no sheet file on Drive yet — cannot sync yet.',
      'The service account cannot edit file TDP_Mo_Tho.xlsx yet — share Editor access, then try again.',
      'The downloaded file does not match the md5 Drive reported — stopped, try again.',
      'A push of sheet Mỏ Thổ is already running — wait for it to finish, then try again.',
      'The sheet or data changed since the diff was viewed — press Push to Drive to see the new diff, then confirm again.',
      'Uploaded, but the verification download differs in 1,234 cells — the mark was not saved, check the file on Drive now.'])
    // câu dong_bo_sheet lạ → câu chung theo mã, không còn suy theo HTTP status
    expect(cauLoiMayChu('dong_bo_sheet', 403, 'Câu đồng bộ mới')).toBe('TDP sheet sync failed — try again later.')
    expect(loiZip.map(c => cauLoiMayChu('du_lieu_sai', 422, c, { truong: ['zip'] }))).toEqual([
      'The ZIP file is damaged and cannot be opened.', 'The file is empty.', 'Type must be gcn or ddk.',
      'ZIP rejected: Too many entries in the ZIP (12,345 > 10,000); Total extracted size too large (5,368,709,120 bytes); '
      + 'Abnormal compression ratio (250x), suspected zip bomb; Absolute path: /etc/passwd; Path traversal: ../x.pdf; '
      + 'Symlinks are not allowed: lien-ket.pdf; Duplicate name (case-insensitive on Windows): A.pdf ~ a.pdf',
      'The ZIP contains no usable PDF / image file (not a PDF / image).',
      'The ZIP contains no usable PDF / image file.'])
    expect(lyDoKeo.map(nhanLyDoDiff)).toEqual([
      'Parcel 275_70 has 2 source rows on the sheet — not pulling.',
      'The sheet cell is a formula — not pulling.',
      "Sheet value 'đã xong' is outside the Status column list — not pulling.",
      'Both the sheet and the database changed differently — DB wins, keeping the web value.',
      'The parcel does not belong to TDP Mỏ Thổ in the classification list — not pulling it back.'])
    expect(nhanLyDoDiff('lý do kéo mới')).toBe('lý do kéo mới')
    expect(lyDoSoDo.map(nhanLyDoTruyVanCham)).toEqual([
      'pg_stat_statements is not installed in this database yet — run CREATE EXTENSION pg_stat_statements as the postgres account (docs/quan-tri-may-chu.md section 4).',
      'pg_stat_statements is not loaded yet — add it to PostgreSQL shared_preload_libraries, then restart PostgreSQL (docs/quan-tri-may-chu.md section 4).',
      'Could not read pg_stat_statements: 42501.', 'Could not read pg_stat_statements: unknown error.'])
    expect(nhanLyDoTruyVanCham('lý do chẩn đoán mới')).toBe('lý do chẩn đoán mới')
    expect(nhanLyDoTruyVanCham(null)).toBe('')
  })

  it('dòng lỗi ✗ Bước 1/Bước 2 trong khung kết quả theo ngôn ngữ (#1046 đợt 139)', () => {
    const dong = ['✗ nguon.xlsx (sheet Đất ở) thiếu cột bắt buộc: Mã tờ-thửa. Dừng, không xử lý tiếp.',
      '✗ Phiên chưa có kết quả Bước 1 (PHAN_LOAI_DAT.xlsx) — chạy Bước 1 trước, hoặc chọn phiên đã có',
      '✗ Chưa thôn nào khai tờ bản đồ — gán tờ bản đồ cho từng thôn ở trang Quản trị',
      '✗ Chưa thôn nào khai thôn cũ — nhờ quản trị viên khai thôn cũ cho từng TDP rồi gửi lại bản cài',
      '✗ Không suy được tên tổ dân phố từ tên file "a.xlsx"; thêm --tdp "<tên TDP>"',
      '✗ Bước 1 đã xong nhưng Bước 2 (sổ theo dõi) lỗi (mã 1) — xem log phía trên; chạy lại Bước 1 để cập nhật sổ',
      '✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN', '✗ Nguồn thiếu cột Mã tờ-thửa',
      '✗ Sổ so.xlsx không có sheet "Theo dõi" — đặt lại tên sheet trong Excel, hoặc lấy bản trong theo_doi/sao_luu/',
      '✗ /tmp/so.xlsx không có cột "Mã tờ-thửa"; không thể ghép dữ liệu nhập tay', '✗ Không thấy nguồn /tmp/a.xlsx',
      '✗ Sổ theo dõi liên tục bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc Bước 2 chạy — chưa ghi gì; lưu xong / đóng Excel rồi chạy lại Bước 2',
      '✗ Bước 1 chạy quá 30 phút — đã dừng.']
    datNgonNgu('vi')
    expect(dong.map(nhanDongLoiBuoc1)).toEqual(dong)
    datNgonNgu('en')
    expect(dong.map(nhanDongLoiBuoc1)).toEqual([
      '✗ nguon.xlsx (sheet Đất ở) is missing required columns: Mã tờ-thửa. Stopped, not processing further.',
      '✗ This session has no Step 1 result yet (PHAN_LOAI_DAT.xlsx) — run Step 1 first, or choose a session that has one',
      '✗ No village has map sheets declared — assign map sheets to each village on the Admin page',
      '✗ No village has an old village declared — ask an administrator to declare the old village for each residential group and send a new installer',
      '✗ Could not infer the residential group name from the file name "a.xlsx"; add --tdp "<TDP name>"',
      '✗ Step 1 finished but Step 2 (tracking book) failed (code 1) — see the log above; run Step 1 again to update the book',
      '✗ The source has none of the four residential / agricultural data sheets', '✗ The source is missing columns Mã tờ-thửa',
      '✗ Book so.xlsx has no "Theo dõi" sheet — rename the sheet in Excel, or take the copy in theo_doi/sao_luu/',
      '✗ /tmp/so.xlsx has no "Mã tờ-thửa" column; cannot merge hand-entered data', '✗ Source not found: /tmp/a.xlsx',
      '✗ The continuous tracking book was being written elsewhere (Tracking book page, Excel) while Step 2 ran — nothing was written; save / close Excel, then run Step 2 again',
      '✗ Step 1 ran over 30 minutes — stopped.'])
    expect(nhanDongLoiBuoc1('✗ lỗi lạ từ exception')).toBe('✗ lỗi lạ từ exception')
  })

  it('nhãn kiểu lệch Đối chiếu chủ theo ngôn ngữ (#1046 đợt 134)', () => {
    const dong: { kieu: KieuLech; nhan_kieu: string }[] = [
      { kieu: 'khac_cach_viet', nhan_kieu: 'Khác cách viết' },
      { kieu: 'chua_nhau', nhan_kieu: 'Tên này chứa tên kia' },
      { kieu: 'khac_nguoi', nhan_kieu: 'Khác người' },
      { kieu: 'nhieu_don', nhan_kieu: 'Nhiều đơn cùng thửa' },
    ]
    datNgonNgu('vi')
    expect(dong.map(nhanKieuLech)).toEqual(dong.map(d => d.nhan_kieu))
    datNgonNgu('en')
    expect(dong.map(nhanKieuLech)).toEqual(['Different spelling', 'One name contains the other',
      'Different person', 'Several forms for one parcel'])
    // mã lạ (máy chủ thêm kiểu mới) giữ nhãn gốc ở cả hai ngôn ngữ
    expect(nhanKieuLech({ kieu: 'kieu_moi' as KieuLech, nhan_kieu: 'Kiểu mới' })).toBe('Kiểu mới')
    datNgonNgu('vi')
    expect(nhanKieuLech({ kieu: 'kieu_moi' as KieuLech, nhan_kieu: 'Kiểu mới' })).toBe('Kiểu mới')
  })

  it('lý do khác bộ + cảnh báo thửa bản đồ máy chủ dựng theo ngôn ngữ (#1046 đợt 136)', () => {
    const khac = 'loại đất ONT → BCS; chủ "Nguyễn Văn A" → "Nguyễn Văn B"; diện tích 100 → 120.5 m²; ranh khác (tâm dịch)'
    const cb = 'không có số thửa; nhiều số thửa trong một thửa: [3, 5]; diện tích nhãn 100 khác diện tích tính 120.5; nhiều loại đất: [\'ONT\', \'BCS\']; số thửa lấy từ nhãn đặt ngoài thửa (cách 3 m); trùng số thửa 7'
    datNgonNgu('vi')
    expect(nhanKhacBo(khac)).toBe(khac)
    expect(nhanCanhBaoThua(cb)).toBe(cb)
    datNgonNgu('en')
    expect(nhanKhacBo(khac)).toBe('land type ONT → BCS; owner "Nguyễn Văn A" → "Nguyễn Văn B"; area 100 → 120.5 m²; different boundary (centre shifted)')
    expect(nhanCanhBaoThua(cb)).toBe('no parcel number; several parcel numbers in one parcel: [3, 5]; label area 100 differs from computed area 120.5; several land types: [\'ONT\', \'BCS\']; parcel number taken from a label placed outside the parcel (3 m away); duplicate parcel number 7')
    expect(nhanKhacBo('lý do mới')).toBe('lý do mới')
    expect(nhanCanhBaoThua('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanKhacBo('')).toBe('')
    expect(nhanCanhBaoThua(null)).toBe('')
  })

  it('tên sheet nguồn + cột/giá trị diff Drive thẻ thửa theo ngôn ngữ (#1046 đợt 137)', () => {
    const sheet = ['Đất ở', 'Đất NN', 'Đất khác', 'Sheet lạ']
    datNgonNgu('vi')
    expect(sheet.map(nhanSheetNguon)).toEqual(sheet)
    expect(nhanSheetNguon('')).toBe('')
    expect(nhanSheetNguon(null)).toBe('')
    expect([nhanCotDiff('Trạng thái'), nhanCotDiff('In lại'), nhanCotDiff('Thông tin chủ'), nhanCotDiff('Cột lạ')])
      .toEqual(['Trạng thái', 'In lại', 'Thông tin chủ', 'Cột lạ'])
    expect([nhanGiaTriDiff('Trạng thái', 'đã thu đơn'), nhanGiaTriDiff('In lại', 'chưa in'),
      nhanGiaTriDiff('Thông tin chủ', 'Nguyễn Văn A'), nhanGiaTriDiff('Trạng thái', 'giá trị lạ'),
      nhanGiaTriDiff('Trạng thái', '')]).toEqual(['đã thu đơn', 'chưa in', 'Nguyễn Văn A', 'giá trị lạ', ''])
    datNgonNgu('en')
    expect(sheet.map(nhanSheetNguon)).toEqual(['Residential land', 'Agricultural land', 'Other land', 'Sheet lạ'])
    expect([nhanCotDiff('Trạng thái'), nhanCotDiff('In lại'), nhanCotDiff('Thông tin chủ'), nhanCotDiff('Cột lạ')])
      .toEqual(['Status', 'Reprint', 'Owner info', 'Cột lạ'])
    expect([nhanGiaTriDiff('Trạng thái', 'đã thu đơn'), nhanGiaTriDiff('In lại', 'chưa in'),
      nhanGiaTriDiff('Thông tin chủ', 'Nguyễn Văn A'), nhanGiaTriDiff('Trạng thái', 'giá trị lạ')])
      .toEqual(['form collected', 'not printed', 'Nguyễn Văn A', 'giá trị lạ'])
  })

  it('gợi ý ô ngày cấp D Rà soát OCR theo ngôn ngữ (#1046 đợt 143)', () => {
    datNgonNgu('vi')
    expect(nhanGoiYD('Giá trị cũ không đọc được thành ngày: "32/13/2020" — chọn ngày đúng'))
      .toBe('Giá trị cũ không đọc được thành ngày: "32/13/2020" — chọn ngày đúng')
    datNgonNgu('en')
    expect(nhanGoiYD('Giá trị cũ không đọc được thành ngày: "32/13/2020" — chọn ngày đúng'))
      .toBe('Old value could not be read as a date: "32/13/2020" — pick the correct date')
    expect(nhanGoiYD('gợi ý lạ')).toBe('gợi ý lạ')
    expect(nhanGoiYD(undefined)).toBe('')
  })

  it('cảnh báo đọc phiếu kê thửa máy chủ dựng theo ngôn ngữ (#1046 đợt 95)', () => {
    datNgonNgu('vi')
    const cau = ['Đọc bằng RapidOCR; các ô không chắc chưa nhờ được model OCR (chưa cấu hình hoặc không trả lời) — soát kỹ các ô tô vàng với phiếu.',
      'Không thấy dòng nào có Tờ / Thửa — chụp lại thẳng, rõ, đủ cả bảng (cả dòng tiêu đề cột).']
    expect(cau.map(nhanCanhBaoPhieu)).toEqual(cau)
    expect(nhanCanhBaoPhieu('cảnh báo mới')).toBe('cảnh báo mới')
    datNgonNgu('en')
    expect(cau.map(nhanCanhBaoPhieu)).toEqual([
      'Read with RapidOCR; uncertain cells could not be sent to the OCR model (not configured or not responding) — check the yellow cells carefully against the sheet.',
      'No row with sheet / parcel found — retake the photo straight, clear, showing the whole table (including the column header row).'])
    expect(nhanCanhBaoPhieu('cảnh báo mới')).toBe('cảnh báo mới')
  })

  it('câu 409 xung đột lưu thẻ thửa máy chủ dựng theo ngôn ngữ (#1046 đợt 96)', () => {
    datNgonNgu('vi')
    const cau = ['Không lưu "Tên chủ": người khác vừa sửa — giờ là "Nguyễn Văn A". Ô đã nạp lại giá trị mới, sửa lại nếu cần.',
      'Không lưu "Trạng thái đơn": người khác vừa sửa — giờ là "đã thu đơn"; Không lưu "Ghi chú đơn": người khác vừa sửa — giờ là "hẹn; mai". Ô đã nạp lại giá trị mới, sửa lại nếu cần.']
    expect(cau.map(nhanCauXungDotTheThua)).toEqual(cau)
    expect(nhanCauXungDotTheThua('lỗi mới')).toBe('lỗi mới')
    datNgonNgu('en')
    expect(cau.map(nhanCauXungDotTheThua)).toEqual([
      'Not saved "Owner name": someone else just edited it — now "Nguyễn Văn A". The field was reloaded with the new value; edit again if needed.',
      'Not saved "Application status": someone else just edited it — now "đã thu đơn"; Not saved "Application note": someone else just edited it — now "hẹn; mai". The field was reloaded with the new value; edit again if needed.'])
    expect(nhanCauXungDotTheThua('lỗi mới')).toBe('lỗi mới')
  })

  it('cảnh báo/lỗi tờ bản đồ máy chủ dựng theo ngôn ngữ (#1046 đợt 98)', () => {
    datNgonNgu('vi')
    const cb = 'Tờ 236 đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ Đan Hội cũ (tờ 60) có thể khác Bước 1: kiểm số thửa trước khi quy chủ.'
    const loi = 'Tờ 60 (Đan Hội-Ở): không đọc được file tờ'
    expect(nhanCanhBaoTo(cb)).toBe(cb)
    expect(nhanLoiTo(loi)).toBe(loi)
    expect(nhanCanhBaoTo('cảnh báo mới')).toBe('cảnh báo mới')
    expect(nhanLoiTo('lỗi mới')).toBe('lỗi mới')
    datNgonNgu('en')
    expect(nhanCanhBaoTo(cb)).toBe('Sheet 236 had its parcel numbers reassigned after the merger — parcel numbers on the old Đan Hội drawing (sheet 60) may differ from Step 1: check parcel numbers before assigning owners.')
    expect(nhanLoiTo(loi)).toBe('Sheet 60 (Đan Hội-Ở): không đọc được file tờ')
    expect(nhanCanhBaoTo('cảnh báo mới')).toBe('cảnh báo mới')
  })

  it('câu lỗi đọc tờ máy chủ dựng theo ngôn ngữ (#1046 đợt 122)', () => {
    datNgonNgu('vi')
    const cau = ['Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải bản đồ địa chính',
      'Khung bao thửa 18.1×16.2 km, tổng diện tích 21,911.7 ha — khổng lồ so với một tờ địa chính (tờ 167 hỏng: 18,1×16,2 km, 21.911,7 ha do level quy hoạch HTKT_GT_* + level 0 bị lấy làm ranh): kiểm tra level ranh, xuất lại với --level chỉ gồm level ranh thật',
      '183/194 đa giác cùng số thửa 19 — tờ hỏng (nhãn số tờ cũ / level nhãn sai như Bích Động tờ 100: 183/194 đa giác cùng số 19): kiểm tra số tờ trong tên file và level nhãn, đọc lại .dgn rồi đẩy lại',
      'Tọa độ WGS84 (21.1, 106.2) nằm ngoài khung (20.0, 105.0, 22.0, 107.0): kiểm tra VN2000_KINH_TUYEN_TRUC (đang 105.0) trong scripts/config.py']
    expect(cau.map(nhanLoiDocTo)).toEqual(cau)
    expect(nhanLoiTo(`Tờ 167 (Cẩm Lý): ${cau[1]}`)).toBe(`Tờ 167 (Cẩm Lý): ${cau[1]}`)
    expect(nhanLoiFileDgn(`tờ 167: ${cau[1]}; tờ 60: ${cau[0]}`)).toBe(`tờ 167: ${cau[1]}; tờ 60: ${cau[0]}`)
    expect(nhanLoiDocTo('lỗi mới')).toBe('lỗi mới')
    expect(nhanLoiFileDgn('tờ 9: lỗi mới')).toBe('tờ 9: lỗi mới')
    datNgonNgu('en')
    expect(cau.map(nhanLoiDocTo)).toEqual([
      'The drawing has no segment usable as a parcel boundary (km grid and sheet frame removed): the .dgn file is empty or is not a cadastral map',
      'Parcel bounding frame 18.1×16.2 km, total area 21,911.7 ha — enormous for one cadastral sheet (broken sheet 167: 18,1×16,2 km, 21.911,7 ha because planning levels HTKT_GT_* + level 0 were taken as boundaries): check the boundary levels, re-export with --level listing only real boundary levels',
      '183/194 polygons share parcel number 19 — broken sheet (old sheet-number labels / wrong label level, as on Bích Động sheet 100: 183/194 polygons numbered 19): check the sheet number in the file name and the label level, re-read the .dgn and push again',
      'WGS84 coordinate (21.1, 106.2) lies outside the frame (20.0, 105.0, 22.0, 107.0): check VN2000_KINH_TUYEN_TRUC (currently 105.0) in scripts/config.py'])
    expect(nhanLoiFileDgn(`tờ 60: ${cau[0]}`)).toBe('tờ 60: The drawing has no segment usable as a parcel boundary (km grid and sheet frame removed): the .dgn file is empty or is not a cadastral map')
    expect(nhanLoiDocTo('lỗi mới')).toBe('lỗi mới')
    expect(nhanLoiFileDgn('tờ 9: lỗi mới')).toBe('tờ 9: lỗi mới')
  })

  it('nhãn tờ bản đồ + nhãn tab sổ theo dõi máy chủ dựng theo ngôn ngữ (#1046 đợt 111)', () => {
    datNgonNgu('vi')
    for (const n of ['81', '81 (cả 2 bộ)', '82 (chỉ Vũ Xá)', '236 · Đan Hội 60', '81 (cả 2 bộ) · 12 thửa Mỏ Thổ', '236 · Đan Hội 60 · 3 thửa Mỏ Thổ'])
      expect(nhanNhanTo(n)).toBe(n)
    expect(nhanTabSo('Thửa phân loại')).toBe('Thửa phân loại')
    expect(nhanTabSo('Hồ sơ OCR')).toBe('Hồ sơ OCR')
    expect(nhanTabSo('Tab lạ')).toBe('Tab lạ')
    datNgonNgu('en')
    expect(nhanNhanTo('81')).toBe('81')
    expect(nhanNhanTo('81 (cả 2 bộ)')).toBe('81 (all 2 sets)')
    expect(nhanNhanTo('82 (chỉ Vũ Xá)')).toBe('82 (only Vũ Xá)')
    expect(nhanNhanTo('236 · Đan Hội 60')).toBe('236 · Đan Hội 60')
    expect(nhanNhanTo('81 (cả 2 bộ) · 12 thửa Mỏ Thổ')).toBe('81 (all 2 sets) · 12 parcels Mỏ Thổ')
    expect(nhanNhanTo('236 · Đan Hội 60 · 3 thửa Mỏ Thổ')).toBe('236 · Đan Hội 60 · 3 parcels Mỏ Thổ')
    expect(nhanNhanTo('')).toBe('')
    expect(nhanTabSo('Thửa phân loại')).not.toBe('Thửa phân loại')
    expect(nhanTabSo('Hồ sơ OCR')).not.toBe('Hồ sơ OCR')
    expect(nhanTabSo('Tab lạ')).toBe('Tab lạ')
  })

  it('tên nhóm chưa gán thôn sổ theo dõi máy chủ dựng theo ngôn ngữ (#1046 đợt 115)', () => {
    const nhom = ['Chưa gán thôn', 'Chưa gán TDP', 'Chưa gán thôn / TDP', 'Chưa gán thôn cũ']
    datNgonNgu('vi')
    expect(nhom.map(nhanNhomThon)).toEqual(nhom)
    expect(nhanNhomThon('Mỏ Thổ')).toBe('Mỏ Thổ')
    datNgonNgu('en')
    expect(nhom.map(nhanNhomThon)).toEqual(['No village assigned', 'No residential group assigned',
      'No village / residential group assigned', 'No old village assigned'])
    expect(nhanNhomThon('Mỏ Thổ')).toBe('Mỏ Thổ')
    expect(nhanNhomThon('Nhóm lạ')).toBe('Nhóm lạ')
  })

  it('nhãn gợi ý Thời hạn / Nguồn gốc mặc định Nhập đơn theo ngôn ngữ, giá trị giữ nguyên (#1046 đợt 116)', () => {
    const th = ['Lâu dài', '50 năm', '-/-']
    const ng = ['Công nhận QSDĐ như giao đất không thu tiền sử dụng đất', 'Nhà nước giao đất để quản lý',
      'Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', '-/-']
    datNgonNgu('vi')
    expect(mucThoiHan(th)).toEqual(th.map(v => ({ value: v, label: v })))
    expect(mucNguonGoc(ng)).toEqual(ng.map(v => ({ value: v, label: v })))
    datNgonNgu('en')
    expect(mucThoiHan(th)).toEqual([{ value: 'Lâu dài', label: 'Long-term' }, { value: '50 năm', label: '50 years' },
      { value: '-/-', label: '-/-' }])
    expect(mucNguonGoc(ng).map(m => m.value)).toEqual(ng)
    expect(mucNguonGoc(ng).map(m => m.label)).toEqual([
      'Land use rights recognised as allocated without land use fees', 'State allocation for management',
      'Inherited land with land use rights recognised as allocated with land use fees', '-/-'])
    expect(mucThoiHan(['Gợi ý lạ'])).toEqual([{ value: 'Gợi ý lạ', label: 'Gợi ý lạ' }])
    expect(mucNguonGoc([])).toEqual([])
  })

  it('nhãn phụ/nhãn chính tìm toàn cục + kiểm trùng máy chủ dựng theo ngôn ngữ (#1046 đợt 99)', () => {
    datNgonNgu('vi')
    const phu = ['28/12/2026 · Mỏ Thổ · Đang chụp', 'CI 540241 · Mỏ Thổ · 28/12/2026 · Đã chuyển OCR',
      'CS 300012 · Phiên Mỏ Thổ · Đã kiểm', 'Nguyễn Văn A · Thửa phân loại', 'Nguyễn Văn A · dòng 12']
    expect(phu.map(nhanPhuTim)).toEqual(phu)
    expect(nhanNhanTim('so_theo_doi', 'Tờ 12 thửa 45')).toBe('Tờ 12 thửa 45')
    expect(nhanPhuTim('Nguyễn Văn A · nhãn mới')).toBe('Nguyễn Văn A · nhãn mới')
    datNgonNgu('en')
    expect(phu.map(nhanPhuTim)).toEqual(['28/12/2026 · Mỏ Thổ · Photographing', 'CI 540241 · Mỏ Thổ · 28/12/2026 · Moved to OCR',
      'CS 300012 · Phiên Mỏ Thổ · Checked', 'Nguyễn Văn A · Classified parcels', 'Nguyễn Văn A · row 12'])
    expect(nhanNhanTim('so_theo_doi', 'Tờ 12 thửa 45')).toBe('Sheet 12 parcel 45')
    expect(nhanNhanTim('nhap_don', 'Tờ 12 thửa 45')).toBe('Tờ 12 thửa 45')
    expect(nhanPhuTim('Nguyễn Văn A · nhãn mới')).toBe('Nguyễn Văn A · nhãn mới')
  })

  it('cảnh báo ảnh thẻ CCCD máy chủ dựng theo ngôn ngữ (#1046 đợt 101)', () => {
    datNgonNgu('vi')
    const cb = ['ảnh mờ', 'lóa đèn trên thẻ', 'thẻ nhỏ quá, đưa máy lại gần', 'thẻ chạm mép ảnh, chụp lùi ra', 'ảnh tối',
      'Ảnh đã lưu của đơn không mở được — chọn lại ảnh.']
    expect(cb.map(nhanCanhBaoAnhThe)).toEqual(cb)
    expect(nhanCanhBaoAnhThe('cảnh báo mới')).toBe('cảnh báo mới')
    datNgonNgu('en')
    expect(cb.map(nhanCanhBaoAnhThe)).toEqual(['blurry photo', 'glare on the card',
      'card too small — move the phone closer', 'card touches the photo edge — step back', 'dark photo',
      'The saved photo for this form could not be opened — choose the photo again.'])
    expect(nhanCanhBaoAnhThe('cảnh báo mới')).toBe('cảnh báo mới')
  })

  it('nhãn hành động Nhật ký quản trị máy chủ dựng theo ngôn ngữ (#1046 đợt 104)', () => {
    const ma = ['dang_nhap', 'dang_xuat', 'dang_nhap_hong', 'tai_ve', 'nhan', 'them', 'sua', 'xoa', 'nhap', 'cap_nhat',
      'khoi_phuc', 'day_len', 'tai_len', 'tai_zip', 'xuat_excel', 'cap_quyen', 'bo_quyen', 'thu_hoi', 'tao_ma_ghep',
      'cap_khoa_tho', 'tho_ocr', 'tho_tep', 'tho_buoc_1', 'tho_ban_do', 'giu_nguyen', 'luu_ho_so', 'go_ocr', 'ky_bu',
      'bo_sung_cccd', 'chu_ky_cho', 'huy', 'chuyen', 'cat', 'dua_lai', 'chia', 'gop', 'xong', 'loi', 'danh_dau',
      'bo_danh_dau', 'them_trang', 'xoa_trang', 'xoay_trang', 'sua_trang', 'doi_nhom', 'nan_trang', 'sua_ma',
      'doi_thon', 'hoan_tat', 'mo_lai', 'chep_gt', 'tu_do_gt', 'goi_y_ma', 'don_anh', 'hoan_tac', 'them_bo',
      'sua_bo', 'bo_chinh', 'sua_thang', 'bo_bo', 'xoa_to_khong_ro', 'gui_anh', 'xoa_anh', 'ghi_ket_qua', 'dong',
      'bat', 'tat', 'ra_lenh_chup', 'doc', 'xem_giay_to', 'tim_cccd', 'han_luu', 'xoa_theo_yeu_cau',
      'xoa_anh_ban_giao']
    datNgonNgu('vi')
    expect(ma.map(m => nhanHanhDongNhatKy(m))).toEqual(['Đăng nhập', 'Đăng xuất', 'Đăng nhập không được', 'Tải về', 'Máy thợ nhận', 'Thêm', 'Sửa', 'Xóa', 'Nhập dữ liệu',
      'Cập nhật', 'Khôi phục', 'Đẩy dữ liệu', 'Tải lên', 'Tải gói ZIP', 'Xuất Excel', 'Cấp quyền', 'Bỏ quyền',
      'Thu hồi', 'Tạo mã ghép', 'Cấp khóa máy thợ', 'Máy thợ trả kết quả OCR', 'Máy thợ trả tệp',
      'Áp kết quả Bước 1', 'Áp kết quả đọc bản đồ', 'Giữ nguyên', 'Lưu vào hồ sơ', 'Gỡ khỏi OCR', 'Ký bù',
      'Bổ sung CCCD', 'Gửi chữ ký chờ ghép', 'Hủy', 'Chuyển vào OCR', 'Cất', 'Đưa lại', 'Chia bảng', 'Gộp bảng',
      'Làm xong', 'Báo lỗi', 'Đánh dấu bàn giao', 'Bỏ đánh dấu bàn giao', 'Thêm trang', 'Xóa trang', 'Xoay trang',
      'Sửa trang', 'Đổi nhóm GCN / GT', 'Chỉnh 4 góc trang', 'Sửa mã', 'Đổi thôn', 'Hoàn tất', 'Mở lại', 'Chép GT',
      'Tự dò thẻ GT', 'Tự đọc mã bìa', 'Dọn ảnh', 'Hoàn tác', 'Thêm bộ bản đồ', 'Sửa bộ bản đồ', 'Đổi bộ chính',
      'Sửa thẳng CSDL', 'Bỏ bộ bản đồ', 'Xóa tờ không rõ nguồn', 'Gửi ảnh', 'Xóa ảnh', 'Ghi kết quả đọc ảnh', 'Đóng',
      'Bật', 'Tắt', 'Ra lệnh chụp', 'Đọc', 'Xem giấy tờ', 'Tìm theo số CCCD', 'Dọn theo hạn lưu', 'Xóa theo yêu cầu',
      'Xóa ảnh đã bàn giao 12 tháng'])
    expect(nhanHanhDongNhatKy('viec_moi', 'Việc mới')).toBe('Việc mới')
    expect(nhanHanhDongNhatKy('viec_moi')).toBe('viec_moi')
    datNgonNgu('en')
    expect(ma.map(m => nhanHanhDongNhatKy(m))).toEqual(['Sign in', 'Sign out', 'Failed sign-in', 'Download', 'Worker accepted', 'Add', 'Edit', 'Delete', 'Import data',
      'Update', 'Restore', 'Push data', 'Upload', 'Download ZIP package', 'Export Excel', 'Grant access',
      'Remove access', 'Revoke', 'Create pairing code', 'Issue worker key', 'Worker returned OCR result',
      'Worker returned files', 'Apply Step 1 result', 'Apply map-reading result', 'Keep unchanged', 'Save to record',
      'Remove from OCR', 'Add signature', 'Add ID card', 'Send signature awaiting match', 'Cancel', 'Move to OCR',
      'Archive', 'Put back', 'Split table', 'Merge tables', 'Mark done', 'Report error', 'Mark handed over',
      'Unmark handed over', 'Add page', 'Delete page', 'Rotate page', 'Edit page', 'Swap GCN / GT group',
      'Adjust page corners', 'Edit code', 'Change hamlet', 'Complete', 'Reopen', 'Copy GT', 'Auto-detect GT card',
      'Auto-read cover code', 'Clean up photos', 'Undo', 'Add map set', 'Edit map set', 'Change main set',
      'Direct database edit', 'Remove map set', 'Delete sheet of unknown source', 'Send photo', 'Delete photo',
      'Save photo-reading result', 'Close', 'Turn on', 'Turn off', 'Request photo capture', 'Read', 'View documents',
      'Search by ID card number', 'Retention cleanup', 'Delete on request',
      'Delete handed-over photos after 12 months'])
    expect(nhanHanhDongNhatKy('viec_moi', 'Việc mới')).toBe('Việc mới')
    // cột Việc: hành động theo ngôn ngữ, nhãn loại đối tượng cũng theo ngôn ngữ (đợt 103), mã hồ sơ giữ nguyên
    const dong = { id: 1, luc: '', nguoi_dung_id: null, thiet_bi_id: null, dia_ban_id: null, hanh_dong: 'sua',
      doi_tuong: 'ra_soat_dong', doi_tuong_id: null, ma: 'AB 123456#1' }
    expect(moTaNhatKy(dong, { hanh_dong: { sua: 'Sửa' }, doi_tuong: { ra_soat_dong: 'dòng rà soát' } }))
      .toBe('Edit · review row AB 123456#1')
    expect(moTaNhatKy({ ...dong, hanh_dong: 'dang_nhap' }, { hanh_dong: { dang_nhap: 'Đăng nhập' }, doi_tuong: {} }))
      .toBe('Sign in')
  })
  
  it('nhãn thiếu trang hồ sơ tiếp nhận máy chủ dựng theo ngôn ngữ (#1046 đợt 102)', () => {
    datNgonNgu('vi')
    const thieu = ['thiếu GCN', 'GCN mới 1 trang', 'thiếu GT', 'GT lẻ mặt', 'thiếu GCN · thiếu GT', 'GCN mới 1 trang · GT lẻ mặt']
    expect(thieu.map(nhanThieuTrang)).toEqual(thieu)
    expect(nhanThieuTrang('thiếu giấy mới')).toBe('thiếu giấy mới')
    expect(nhanThieuTrang('thiếu GCN · thiếu giấy mới')).toBe('thiếu GCN · thiếu giấy mới')
    datNgonNgu('en')
    expect(thieu.map(nhanThieuTrang)).toEqual(['missing GCN', 'GCN only 1 page', 'missing GT', 'GT odd sides',
      'missing GCN · missing GT', 'GCN only 1 page · GT odd sides'])
    expect(nhanThieuTrang('thiếu giấy mới')).toBe('thiếu giấy mới')
    expect(nhanThieuTrang('thiếu GCN · thiếu giấy mới')).toBe('missing GCN · thiếu giấy mới')
  })
    it('nhãn loại đối tượng Nhật ký quản trị máy chủ dựng theo ngôn ngữ (#1046 đợt 103)', () => {
   
    const ma = ['ra_soat_dong', 'ra_soat_bang', 'ho_so_phien', 'phien_ocr', 'don_dkdd', 'tn_ho_so', 'ho_so_quet',
      'theo_doi_thua', 'theo_doi', 'quy_chu', 'doi_chieu_chu', 'ban_do', 'bao_cao', 'bao_cao_ngay', 'ban_giao',
      'da_lam', 'tien_do_moc', 'tep_dia_ban', 'viec', 'nguoi_dung', 'thiet_bi', 'quyen_dia_ban', 'ma_ghep',
      'dia_ban', 'thon', 'tinh', 'so_theo_doi_chia_se', 'phan_loai_chia_se', 'bao_cao_ngay_chia_se', 'nhat_ky',
      'csdl', 'dang_nhap', 'don_mo', 'tripod', 'phieu_ke_thua', 'kiem_trung', 'ho_so', 'sheet_tdp_drive', 'vbdlis_tien_do']
    datNgonNgu('vi')
    expect(ma.map(m => nhanDoiTuongNhatKy(m))).toEqual(['dòng rà soát', 'bảng rà soát', 'hồ sơ đã OCR', 'phiên OCR',
      'đơn ĐKĐĐ', 'hồ sơ tiếp nhận', 'hồ sơ quét chờ OCR', 'thửa của sổ theo dõi', 'sổ theo dõi', 'quy chủ thửa',
      'dòng đối chiếu chủ', 'bản đồ', 'báo cáo', 'báo cáo ngày', 'sổ bàn giao', 'danh sách đã làm', 'mốc tiến độ',
      'tệp của địa bàn', 'việc', 'người dùng', 'thiết bị', 'quyền địa bàn', 'mã ghép điện thoại', 'địa bàn', 'thôn',
      'tỉnh', 'chia sẻ Sheet sổ theo dõi', 'chia sẻ Sheet phân loại', 'chia sẻ Sheet báo cáo ngày', 'nhật ký',
      'cơ sở dữ liệu', 'đăng nhập', 'đơn đang mở', 'điện thoại tripod', 'phiếu kê thửa', 'kiểm trùng', 'hồ sơ',
      'sheet TDP trên Drive', 'tiến độ VBDLIS'])
    expect(nhanDoiTuongNhatKy('loai_moi', 'loại mới')).toBe('loại mới')
    expect(nhanDoiTuongNhatKy('loai_moi')).toBe('loai_moi')
    datNgonNgu('en')
    expect(ma.map(m => nhanDoiTuongNhatKy(m))).toEqual(['review row', 'review table', 'OCR record', 'OCR session',
      'land registration form', 'intake record', 'scanned record awaiting OCR', 'tracking-book parcel',
      'tracking book', 'parcel owner assignment', 'owner-matching row', 'map', 'report', 'daily report',
      'handover book', 'done list', 'progress milestone', 'locality file', 'job', 'user', 'device',
      'locality permission', 'phone pairing code', 'locality', 'village', 'province',
      'tracking-book Sheet sharing', 'classification Sheet sharing', 'daily-report Sheet sharing', 'audit log',
      'database', 'sign-in', 'open form', 'tripod phone', 'parcel declaration slip', 'duplicate check', 'record',
      'TDP sheet on Drive', 'VBDLIS progress'])
    expect(nhanDoiTuongNhatKy('loai_moi', 'loại mới')).toBe('loại mới')
    // cột Việc: nhãn hành động cũng theo ngôn ngữ (đợt 104), loại đối tượng theo ngôn ngữ, mã hồ sơ giữ nguyên
    const dong = { id: 1, luc: '', nguoi_dung_id: null, thiet_bi_id: null, dia_ban_id: null, hanh_dong: 'sua',
      doi_tuong: 'ra_soat_dong', doi_tuong_id: null, ma: 'AB 123456#1' }
    expect(moTaNhatKy(dong, { hanh_dong: { sua: 'Sửa' }, doi_tuong: { ra_soat_dong: 'dòng rà soát' } }))
      .toBe('Edit · review row AB 123456#1')
  })

  it('tên trường khung chi tiết Nhật ký quản trị máy chủ dựng theo ngôn ngữ (#1046 đợt 105)', () => {
    const ma = ['ma', 'ma_dong', 'ma_ho_so', 'ma_to_thua', 'trang_thai', 'ghi_chu', 'bang', 'tab', 'phien_ocr_id',
      'phien', 'thon', 'ho_ten', 'mau', 'so_thua', 'ngay_luu', 'ky_bu_luc', 'nguon', 'tep_don_id', 'tep_cccd_id',
      'tep_chu_ky_id', 'tep_truoc_id', 'tep_sau_id', 'ten', 'email', 'vai', 'khoa', 'loai', 'so_dong', 'so_ho_so',
      'ly_do', 'tham_so', 'loi', 'bao_cao', 'thu_tu', 'to_ban_do', 'thon_cu', 'ten_tinh', 'ten_xa', 'ma_xa', 'trang',
      'xoay', 'goc', 'cap', 'ghi_de', 'them', 'sua', 'xoa', 'don_vi', 'bang_csdl', 'role', 'gia_tri', 'may', 'so_tep',
      'loc', '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_so_trang', '_yellow', '_khong_cot', 'anh',
      'doc_the', 'dien_thoai', 'thay', 'chup', 'tu_don', 'tep', 'so_trang', 'giay', 'md5', 'so_o', 'sao_luu', 'dot',
      'ghi', 'bo_qua']
    datNgonNgu('vi')
    expect(ma.map(m => nhanTenONhatKy(m))).toEqual(['Mã', 'ID dòng', 'Mã hồ sơ', 'Mã tờ-thửa', 'Trạng thái', 'Ghi chú',
      'Bảng', 'Sheet', 'Phiên OCR số', 'Phiên', 'Thôn', 'Họ tên', 'Mẫu đơn', 'Số thửa', 'Ngày lưu', 'Ký bù lúc',
      'Nguồn', 'Tệp đơn', 'Tệp CCCD', 'Tệp chữ ký', 'Ảnh mặt trước', 'Ảnh mặt sau', 'Tên', 'Gmail', 'Vai', 'Khóa',
      'Loại', 'Số dòng', 'Số hồ sơ', 'Lý do', 'Tham số', 'Lỗi', 'Báo cáo', 'Thứ tự', 'Tờ bản đồ', 'Thôn cũ', 'Tỉnh',
      'Xã', 'Mã xã', 'Trang', 'Xoay', '4 góc', 'Cấp', 'Ghi đè', 'Thêm', 'Sửa', 'Xóa', 'Đơn vị', 'Bảng',
      'Tài khoản CSDL', 'Giá trị', 'Máy đọc', 'Số tệp', 'Bộ lọc', 'Phân loại C, D, I, J (OCR)', 'Quan hệ theo tài liệu',
      'Vấn đề tự phát hiện', 'File GCN', 'File GT', 'Trang GCN / GT', 'Ô tô vàng', 'Cột bảng không có', 'Ảnh',
      'Đọc được thẻ', 'Điện thoại', 'Thay điện thoại', 'Chụp', 'Từ đơn đã lưu', 'Tệp', 'Số trang', 'Giấy tờ',
      'MD5 file sheet', 'Số ô đã ghi', 'Bản sao lưu trước ghi', 'Đợt', 'Số TB đã ghi', 'Số TB bỏ qua'])
    expect(nhanTenONhatKy('form.chu.ho_ten', 'Form đơn: chu › ho_ten')).toBe('Form đơn: chu › ho_ten')
    expect(nhanTenONhatKy('C', 'C · Chủ sử dụng')).toBe('C · Chủ sử dụng')
    expect(nhanTenONhatKy('cot_moi')).toBe('cot_moi')
    datNgonNgu('en')
    expect(ma.map(m => nhanTenONhatKy(m))).toEqual(['Code', 'Row ID', 'Record code', 'Sheet-parcel code', 'Status',
      'Note', 'Table', 'Sheet', 'OCR session no.', 'Session', 'Village', 'Full name', 'Form template', 'Parcels',
      'Saved date', 'Supplementary signing time', 'Source', 'Form file', 'CCCD file', 'Signature file', 'Front photo',
      'Back photo', 'Name', 'Gmail', 'Role', 'Lock', 'Type', 'Rows', 'Records', 'Reason', 'Parameters', 'Error',
      'Report', 'Order', 'Map sheet', 'Old village', 'Province', 'Commune', 'Commune code', 'Page', 'Rotation',
      '4 corners', 'Level', 'Overwrite', 'Add', 'Edit', 'Delete', 'Unit', 'Table', 'Database account', 'Value',
      'Reader machine', 'Files', 'Filter', 'Classification C, D, I, J (OCR)', 'Document relation',
      'Self-detected issues', 'GCN file', 'GT file', 'GCN / GT pages', 'Yellow car cell', 'Missing table columns',
      'Photos', 'Card read', 'Phone', 'Replace phone', 'Take photo', 'From saved form', 'File', 'Pages', 'Documents',
      'Sheet file MD5', 'Cells written', 'Backup before writing', 'Batch', 'TB written', 'TB skipped'])
    expect(nhanTenONhatKy('form.chu.ho_ten', 'Form đơn: chu › ho_ten')).toBe('Form: chu › ho_ten')
    expect(nhanTenONhatKy('C', 'C · Chủ sử dụng')).toBe('C · Chủ sử dụng')
    // khung chi tiết: tên bảng + tên trường theo ngôn ngữ, giá trị cũ/mới giữ nguyên
    const ct = { dong: [{ bang: 'quy_chu_sua', ten_bang: 'quy chủ thửa', viec: 'sua' as const, ma: '1_2', nhom: null,
      o: [{ cot: 'ghi_chu', ten: 'Ghi chú', cu: 'a', moi: 'b' }] }] } as Parameters<typeof dongO>[0]
    expect(dongO(ct)).toEqual([{ khoa: '0:ghi_chu', ma: '1_2', viec: 'Edit parcel owner assignment', ten: 'Note', cu: 'a', moi: 'b' }])
  })

  it('giá trị cũ/mới khung chi tiết Nhật ký quản trị máy chủ dựng theo ngôn ngữ (#1046 đợt 108)', () => {
    const o: [string, string][] = [['trang_thai', 'da_luu'], ['trang_thai', 'da_chuyen'], ['trang_thai', 'huy'],
      ['trang_thai', 'Chưa kiểm'], ['trang_thai', 'Đã kiểm'], ['trang_thai', 'Loại bỏ'], ['trang_thai', 'cho'],
      ['trang_thai', 'dang_lam'], ['trang_thai', 'xong'], ['trang_thai', 'loi'], ['trang_thai', 'dang_chup'],
      ['trang_thai', 'cho_chuyen'], ['trang_thai', 'trung'], ['trang_thai', 'loi_chuyen'],
      ['nguon', 'may_tinh'], ['nguon', 'dien_thoai'], ['mau', 'dat_o'], ['mau', 'nn1'], ['mau', 'nnN'],
      ['vai', 'admin'], ['vai', 'nhan_vien'], ['vai', 'sua'], ['vai', 'xem'],
      ['loai', 'windows'], ['loai', 'mac'], ['loai', 'tho'], ['loai', 'web'], ['loai', 'khac'],
      ['cap', 'Thành phố'], ['cap', 'Tỉnh'], ['cap_xa', 'Phường'], ['cap_xa', 'Đặc khu'],
      ['form.cccd.gioi_tinh', 'Nữ'], ['khoa', 'có'], ['ghi_de', 'không'], ['form.than.du_lieu.ky', 'Có'],
      ['tep_don_id', 'Đã thay'], ['Xác minh chủ', 'Chưa xác minh'], ['Tình trạng cấp GCN', 'Đã cấp'],
      ['Tình trạng giấy', 'Báo mất'], ['Đã thu CCCD', 'Đã thu CCCD'], ['Đã thu GCN', 'Không áp dụng'],
      ['Trạng thái đơn', 'đã thu đơn'], ['In lại', 'chưa in']]
    datNgonNgu('vi')
    expect(o.map(([cot, v]) => nhanGiaTriONhatKy(cot, v))).toEqual(['Đã lưu', 'Đã chuyển vào OCR', 'Đã hủy',
      'Chưa kiểm', 'Đã kiểm', 'Loại bỏ', 'Chờ', 'Đang làm', 'Xong', 'Lỗi', 'Đang chụp', 'Chờ chuyển', 'Trùng',
      'Lỗi chuyển', 'Máy tính', 'Điện thoại', 'Đất ở', 'Nông nghiệp 1 thửa', 'Nông nghiệp nhiều thửa',
      'Quản trị viên', 'Nhân viên', 'sửa', 'chỉ xem', 'Windows', 'macOS', 'Máy thợ', 'Trình duyệt web', 'Khác',
      'Thành phố', 'Tỉnh', 'Phường', 'Đặc khu', 'Nữ', 'có', 'không', 'Có', 'Đã thay', 'Chưa xác minh', 'Đã cấp',
      'Báo mất', 'Đã thu CCCD', 'Không áp dụng', 'đã thu đơn', 'chưa in'])
    // giá trị người dùng nhập / lạ giữ nguyên văn, kể cả 'có' ở cột ghi chú
    expect(nhanGiaTriONhatKy('ghi_chu', 'có')).toBe('có')
    expect(nhanGiaTriONhatKy('trang_thai', 'trang_thai_moi')).toBe('trang_thai_moi')
    expect(nhanGiaTriONhatKy('ho_ten', 'Nguyễn Văn A')).toBe('Nguyễn Văn A')
    datNgonNgu('en')
    expect(o.map(([cot, v]) => nhanGiaTriONhatKy(cot, v))).toEqual(['Saved', 'Moved to OCR', 'Cancelled',
      'Not checked', 'Checked', 'Removed', 'Waiting', 'Running', 'Done', 'Error', 'Photographing',
      'Waiting to move', 'Duplicate', 'Move failed', 'Computer', 'Phone', 'Residential land',
      'Agriculture, 1 parcel', 'Agriculture, multiple parcels', 'Administrator', 'Staff', 'edit', 'view only',
      'Windows', 'macOS', 'Worker machine', 'Web browser', 'Other', 'City', 'Province', 'Ward', 'Special zone',
      'Female', 'yes', 'no', 'Có', 'Replaced', 'Not verified', 'Issued', 'Reported lost', 'ID cards collected',
      'Not applicable', 'form collected', 'not printed'])
    expect(nhanGiaTriONhatKy('ghi_chu', 'có')).toBe('có')
    expect(nhanGiaTriONhatKy('trang_thai', 'trang_thai_moi')).toBe('trang_thai_moi')
    // khung chi tiết: giá trị cũ/mới theo ngôn ngữ, tên trường như đợt 105
    const ct = { dong: [{ bang: 'don_dkdd', ten_bang: 'đơn ĐKĐĐ', viec: 'sua' as const, ma: 'HS1', nhom: null,
      o: [{ cot: 'trang_thai', ten: 'Trạng thái', cu: 'da_luu', moi: 'da_chuyen' }] }] } as Parameters<typeof dongO>[0]
    expect(dongO(ct)).toEqual([{ khoa: '0:trang_thai', ma: 'HS1', viec: 'Edit land registration form',
      ten: 'Status', cu: 'Saved', moi: 'Moved to OCR' }])
  })

  it('tên ô khung Lịch sử máy chủ dựng theo ngôn ngữ (#1046 đợt 106)', () => {
    const cotDon = ['ma', 'thon', 'ho_ten', 'mau', 'so_thua', 'ngay_luu', 'ky_bu_luc', 'trang_thai', 'nguon',
      'tep_don_id', 'tep_cccd_id', 'tep_chu_ky_id', 'tep_truoc_id', 'tep_sau_id', 'ghi_chu']
    const cotSo = ['Mã tờ-thửa', 'Xã 2 cấp', 'Xã 3 cấp', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)',
      'Số thứ tự thửa đất (3 cấp)', 'Loại đất', 'Mã loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
      'Sheet nguồn', 'Chủ sử dụng xác minh', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Tình trạng giấy', 'Đã thu CCCD',
      'Đã thu GCN', 'Lý do chưa thu', 'Tên file CCCD', 'Tên file GCN', 'Hồ sơ GCN/GT', 'Phiên GCN/GT', 'Đơn ĐKĐĐ',
      'Phiên ĐKĐĐ', 'Ghi chú', 'Tên chủ', 'Trạng thái đơn', 'In lại', 'Ghi chú đơn']
    const truong = ['ho_ten', 'nam_sinh', 'cccd', 'dia_chi', 'dien_thoai', 'email', 'giay_to', 'thua', 'to',
      'dia_chi_thua', 'dien_tich', 'dt_chung', 'loai_dat', 'thoi_diem', 'thoi_diem_ngay', 'thoi_han', 'nguon_goc',
      'cac_thua', 'so', 'ngay_sinh', 'gioi_tinh', 'nguon', 'mau', 'ngay_don', 'fullName', 'idNumber', 'address',
      'phone', 'attachments', 'parcels', 'number', 'sheet', 'area', 'landUse', 'term', 'origin', 'since', 'template',
      'year', 'month', 'day']
    datNgonNgu('vi')
    expect(cotDon.map(c => tenO({ cot: c, ten: '' }))).toEqual(['Mã hồ sơ', 'Thôn', 'Họ và tên', 'Mẫu đơn', 'Số thửa',
      'Ngày lưu', 'Ký bù lúc', 'Trạng thái', 'Nơi làm', 'File đơn', 'File CCCD', 'Chữ ký', 'Ảnh mặt trước thẻ',
      'Ảnh mặt sau thẻ', 'Ghi chú người kiểm'])
    expect(cotSo.map(t => tenO({ cot: t, ten: t }))).toEqual(cotSo)
    expect(truong.map(t => tenO({ cot: `form.than.du_lieu.${t}`, ten: '' }))).toEqual(['Họ và tên', 'Năm sinh', 'CCCD',
      'Địa chỉ', 'Điện thoại', 'Email', 'Giấy tờ nộp kèm', 'Thửa', 'Tờ', 'Địa chỉ thửa', 'Diện tích', 'Diện tích chung',
      'Loại đất', 'Thời điểm sử dụng', 'Thời điểm sử dụng (ngày)', 'Thời hạn', 'Nguồn gốc', 'Dòng thửa', 'Số định danh',
      'Ngày sinh', 'Giới tính', 'Đọc từ', 'Mẫu đơn', 'Ngày trên đơn', 'Họ và tên', 'CCCD', 'Địa chỉ', 'Điện thoại',
      'Giấy tờ nộp kèm', 'Dòng thửa', 'Thửa', 'Tờ', 'Diện tích', 'Loại đất', 'Thời hạn', 'Nguồn gốc',
      'Thời điểm sử dụng', 'Mẫu đơn', 'Năm', 'Tháng', 'Ngày'])
    expect(tenO({ cot: 'AA', ten: 'Diện tích 1' })).toBe('AA · Diện tích 1')
    expect(tenO({ cot: 'form.than.du_lieu.cac_thua.2.to', ten: 'Dòng thửa 2 · Tờ' })).toBe('Dòng thửa 2 · Tờ')
    expect(tenO({ cot: 'form.cccd.so', ten: 'Thẻ CCCD · Số định danh' })).toBe('Thẻ CCCD · Số định danh')
    expect(tenO({ cot: 'form.ngay_don', ten: 'Ngày trên đơn' })).toBe('Ngày trên đơn')
    expect(tenO({ cot: 'form.form.parcel.1.number', ten: 'Mục 1 · Thửa' })).toBe('Mục 1 · Thửa')
    expect(tenO({ cot: 'ZZ', ten: 'Cột lạ' })).toBe('ZZ · Cột lạ')
    expect(tenO({ cot: 'cot_moi', ten: 'Tên mới' })).toBe('Tên mới')
    datNgonNgu('en')
    expect(cotDon.map(c => tenO({ cot: c, ten: '' }))).toEqual(['Record code', 'Village', 'Full name', 'Form template',
      'Parcels', 'Saved date', 'Supplementary signing time', 'Status', 'Done on', 'Form file', 'CCCD file', 'Signature',
      'Card front photo', 'Card back photo', 'Reviewer note'])
    expect(cotSo.map(t => tenO({ cot: t, ten: t }))).toEqual(['Sheet-parcel code', 'Commune (2-tier)', 'Commune (3-tier)',
      'Map sheet no.', 'Parcel sequence no.', 'Map sheet no. (3-tier)', 'Parcel sequence no. (3-tier)', 'Land type',
      'Land type code', 'Area', 'Owner info', 'Detailed parcel address', 'Source sheet', 'Verified land user',
      'Owner verification', 'GCN issuance status', 'Document status', 'CCCD collected', 'Certificates collected',
      'Reason not collected', 'CCCD file name', 'GCN file name', 'Certificate record', 'GCN/GT session',
      'Registration application', 'Registration session', 'Note', 'Owner name', 'Application status', 'Reprint',
      'Application note'])
    expect(truong.map(t => tenO({ cot: `form.than.du_lieu.${t}`, ten: '' }))).toEqual(['Full name', 'Year of birth',
      'CCCD', 'Address', 'Phone', 'Email', 'Attached documents', 'Parcel', 'Sheet', 'Parcel address', 'Area',
      'Shared area', 'Land type', 'Use start', 'Use start (date)', 'Term', 'Origin', 'Parcel row', 'ID number',
      'Date of birth', 'Gender', 'Read from', 'Form template', 'Date on form', 'Full name', 'CCCD', 'Address', 'Phone',
      'Attached documents', 'Parcel row', 'Parcel', 'Sheet', 'Area', 'Land type', 'Term', 'Origin', 'Use start',
      'Form template', 'Year', 'Month', 'Date'])
    expect(tenO({ cot: 'AA', ten: 'Diện tích 1' })).toBe('AA · Area 1')
    expect(tenO({ cot: 'form.than.du_lieu.cac_thua.2.to', ten: 'Dòng thửa 2 · Tờ' })).toBe('Parcel row 2 · Sheet')
    expect(tenO({ cot: 'form.cccd.so', ten: 'Thẻ CCCD · Số định danh' })).toBe('CCCD card · ID number')
    expect(tenO({ cot: 'form.ngay_don', ten: 'Ngày trên đơn' })).toBe('Date on form')
    expect(tenO({ cot: 'form.form.parcel.1.number', ten: 'Mục 1 · Thửa' })).toBe('Item 1 · Parcel')
    expect(tenO({ cot: 'form.form.khoa_la', ten: 'khoa_la' })).toBe('khoa_la')
    expect(tenO({ cot: 'ZZ', ten: 'Cột lạ' })).toBe('ZZ · Cột lạ')
    expect(tenO({ cot: 'cot_moi', ten: 'Tên mới' })).toBe('Tên mới')
  })

  it('giá trị ô khung Lịch sử máy chủ dựng theo ngôn ngữ (#1046 đợt 109)', () => {
    const cap: [string, string][] = [
      ['trang_thai', 'Đã lưu'], ['trang_thai', 'Đã chuyển vào OCR'], ['trang_thai', 'Đã hủy'],
      ['trang_thai', 'Chưa kiểm'], ['trang_thai', 'Đã kiểm'], ['trang_thai', 'Loại bỏ'],
      ['nguon', 'Máy tính'], ['nguon', 'Điện thoại'],
      ['mau', 'Đất ở'], ['mau', 'Nông nghiệp 1 thửa'], ['mau', 'Nông nghiệp nhiều thửa'],
      ['form.than.du_lieu.mau', 'Đất ở'], ['form.cccd.gioi_tinh', 'Nam'], ['form.cccd.gioi_tinh', 'Nữ'],
      ['tep_don_id', 'Có'], ['tep_cccd_id', 'Đã thay'], ['form.than.du_lieu.giay_to', 'Có'],
      ['form.than.du_lieu.giay_to', 'Không'],
      ['Xác minh chủ', 'Chưa xác minh'], ['Chủ sử dụng xác minh', 'Đã xác minh'],
      ['Tình trạng cấp GCN', 'Đã cấp'], ['Tình trạng cấp GCN', 'Chưa cấp'],
      ['Tình trạng giấy', 'Chưa rõ'], ['Tình trạng giấy', 'Còn giữ'], ['Tình trạng giấy', 'Báo mất'],
      ['Tình trạng giấy', 'Hư hỏng'],
      ['Đã thu CCCD', 'Chưa'], ['Đã thu CCCD', 'Đã thu CCCD'],
      ['Đã thu GCN', 'Chưa'], ['Đã thu GCN', 'Đã thu GCN'], ['Đã thu GCN', 'Không áp dụng'],
      ['Trạng thái đơn', 'đã thu đơn'], ['Trạng thái đơn', 'đã kiểm, chưa ký'],
      ['In lại', 'đã in'], ['In lại', 'chưa in'],
    ]
    datNgonNgu('vi')
    expect(cap.map(([cot, v]) => nhanGiaTriO({ cot }, v))).toEqual(cap.map(([, v]) => v))
    // giá trị người dùng nhập / lạ giữ nguyên văn, kể cả trùng chữ mẫu ở cột khác
    expect(nhanGiaTriO({ cot: 'ghi_chu' }, 'Có')).toBe('Có')
    expect(nhanGiaTriO({ cot: 'H' }, 'Đã kiểm')).toBe('Đã kiểm')
    expect(nhanGiaTriO({ cot: 'trang_thai' }, 'Trạng thái mới')).toBe('Trạng thái mới')
    expect(nhanGiaTriO({ cot: 'mau' }, '')).toBe('')
    datNgonNgu('en')
    expect(cap.map(([cot, v]) => nhanGiaTriO({ cot }, v))).toEqual([
      'Saved', 'Moved into OCR', 'Cancelled', 'Not checked', 'Checked', 'Removed',
      'Computer', 'Phone', 'Residential land', 'Agriculture, 1 parcel', 'Agriculture, multiple parcels',
      'Residential land', 'Male', 'Female', 'Yes', 'Replaced', 'Yes', 'No',
      'Not verified', 'Verified', 'Issued', 'Not issued',
      'Unknown', 'Still held', 'Reported lost', 'Damaged',
      'Not yet', 'CCCD collected', 'Not yet', 'Certificates collected', 'Not applicable',
      'form collected', 'checked, not signed', 'printed', 'not printed',
    ])
    expect(nhanGiaTriO({ cot: 'ghi_chu' }, 'Có')).toBe('Có')
    expect(nhanGiaTriO({ cot: 'trang_thai' }, 'Trạng thái mới')).toBe('Trạng thái mới')
  })

  it('lát log/tải lên/biểu đồ dùng chung dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('chung.log_chi_loi')).toBe('Chỉ cảnh báo & lỗi')
    expect(chu('chung.log_dang_doc', { ma: 'HS1', da: 3, tong: 10 })).toBe('• HS1: đang đọc… 3/10 trang')
    expect(chu('chung.chon_thu_muc')).toBe('Chọn Thư mục')
    datNgonNgu('en')
    expect(chu('chung.log_trong')).toBe('(no log yet)')
    expect(chu('chung.log_tai')).toContain('Download log')
    expect(chu('chung.log_dang_doc', { ma: 'HS1', da: 3, tong: 10 })).toBe('• HS1: reading… 3/10 pages')
    expect(chu('chung.tai_len_dang', { n: 2 })).toBe('Uploading 2 files…')
    expect(chu('chung.chon_file')).toBe('Choose files')
    expect(chu('chung.bieu_do')).toBe('Chart')
    expect(chu('chung.chu_giai')).toBe('Legend')
  })

  it('lát nhắc bản đồ/cột theo ngày/khe kéo/xem trước/in tờ dùng chung dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('chung.doc_ban_do_xong', { cau: '3 tờ' })).toBe('Đọc bản đồ xong — 3 tờ')
    expect(chu('chung.theo_ngay')).toBe('Theo ngày')
    expect(chu('chung.in_to')).toBe('In tờ bản đồ')
    expect(chu('chung.huong_tu_dong')).toBe('Theo hình tờ')
    datNgonNgu('en')
    expect(chu('chung.doc_ban_do_xong_khoi', { cau: '3 sheets' })).toBe('Map read finished: 3 sheets')
    expect(chu('chung.xem_ket_qua')).toBe('View result')
    expect(chu('chung.chon_ngay')).toBe('Choose a day')
    expect(chu('chung.ket_qua_tim')).toBe('Search results')
    expect(chu('chung.keo_rong')).toContain('Drag to resize')
    expect(chu('chung.keo_rong_cot')).toContain('resize the column')
    expect(chu('chung.ban_xem_truoc')).toBe('Preview')
    expect(chu('chung.in_to')).toBe('Print map sheet')
    expect(chu('chung.kho_giay')).toBe('Paper size')
    expect(chu('chung.huong_ngang')).toBe('Landscape')
    expect(chu('chung.huy')).toBe('Cancel')
    expect(chu('chung.dang_tai_anh_nen', { xong: 2, tong: 9 })).toBe('Loading background tiles 2 / 9…')
    expect(chu('chung.khong_dung_duoc_ban_in', { loi: 'x' })).toBe('Could not prepare print: x')
  })

  it('lát khối App Bá Nin trang Cài đặt dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('app.tai_khoan')).toBe('Tài khoản')
    expect(chu('app.ban', { ban: '0.7.0' })).toBe('App bản 0.7.0')
    expect(chu('app.co_ban_moi', { phan: 'app 0.7.1' })).toBe('Có bản mới: app 0.7.1')
    expect(chu('app.goi_moi_nhat')).toBe('mới nhất')
    datNgonNgu('en')
    expect(chu('app.tai_khoan')).toBe('Account')
    expect(chu('app.het_phien')).toContain('expired')
    expect(chu('app.dang_nhap_lai')).toBe('Sign in again')
    expect(chu('app.thu_muc')).toBe('Bá Nin folder')
    expect(chu('app.ban', { ban: '0.7.0' })).toBe('App version 0.7.0')
    expect(chu('app.kiem_ban_moi')).toBe('Check for updates')
    expect(chu('app.cap_nhat')).toBe('Update')
    expect(chu('app.vai_quan_tri')).toBe('Administrator')
    expect(chu('app.quyen_xem')).toBe('view only')
    expect(chu('app.goi_co_ban_moi')).toBe('update available')
    expect(chu('app.loi_thu_lai')).toContain('try again')
  })

  it('lát thẻ Cần quy chủ bản đồ dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('qc.can_quy_chu')).toBe('Cần quy chủ')
    expect(chu('qc.tat_ca_to', { n: 5 })).toBe('Tất cả tờ · 5 thửa')
    expect(chu('qc.to_n_thua', { to: '12', n: 3 })).toBe('Tờ 12 · 3 thửa')
    expect(chu('qc.da_quy_chu', { chu: 'Nguyễn Văn A' })).toBe(' · đã quy chủ: Nguyễn Văn A')
    expect(chu('qc.to_chua_doc', { to: '12', ten: 'bộ chính' })).toContain('chưa mở được trên bản đồ')
    datNgonNgu('en')
    expect(chu('qc.can_quy_chu')).toBe('Needs owner assignment')
    expect(chu('qc.tat_ca_to', { n: 5 })).toBe('All sheets · 5 parcels')
    expect(chu('qc.to_n_thua', { to: '12', n: 3 })).toBe('Sheet 12 · 3 parcels')
    expect(chu('qc.chon_thua')).toBe('Choose a parcel…')
    expect(chu('qc.cot_chu')).toBe('Owner')
    expect(chu('qc.an_da_quy_chu')).toBe('Hide assigned')
    expect(chu('qc.thua_khong_tren_ban_ve', { ma: '12_3', to: '12' })).toContain('not on the drawing')
  })

  it('lát hộp Chia sẻ Sheet dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('cs.tieu_de', { thon: 'thôn' })).toBe('Chia sẻ sổ theo thôn trên Google Sheets')
    expect(chu('cs.mo_ta', { thon: 'TDP' })).toContain('mỗi TDP một tab thửa còn thiếu')
    expect(chu('cs.vai_chu')).toBe('Chủ (tài khoản kho)')
    expect(chu('cs.da_chep')).toBe('Đã chép link Google Sheet.')
    datNgonNgu('en')
    expect(chu('cs.tieu_de', { thon: 'village' })).toBe('Share the village tracking book on Google Sheets')
    expect(chu('cs.chep_link')).toBe('Copy link')
    expect(chu('cs.vai_xem')).toBe('View')
    expect(chu('cs.bo')).toBe('Remove')
    expect(chu('cs.chia_se')).toBe('Share')
    expect(chu('cs.khong_chep_duoc')).toContain('Ctrl C')
  })

  it('lát bảng tổng hợp theo thôn Sổ theo dõi dịch được cả hai ngôn ngữ (#1046 đợt 9)', () => {
    datNgonNgu('vi')
    expect(chu('tht.thon_cu')).toBe('Thôn cũ')
    expect(chu('tht.goi_y_thon_cu')).toBe('Thửa ở tờ chung của nhiều thôn cũ tính cho mọi thôn cũ có tờ đó')
    expect(chu('tht.goi_y_thon', { thon: 'thôn' })).toBe('Thửa ở tờ chung của nhiều thôn tính cho mọi thôn có tờ đó')
    expect(chu('tht.so_thua')).toBe('Số thửa')
    expect(chu('tht.da_nop_gcn')).toBe('Đã nộp GCN/GT')
    expect(chu('tht.goi_y_gcn')).toBe('Có mã hồ sơ GCN/GT hoặc đã thu GCN')
    expect(chu('tht.da_nop_don')).toBe('Đã nộp đơn ĐKĐĐ')
    expect(chu('tht.goi_y_don')).toBe('Có mã đơn ĐKĐĐ hoặc đã thu CCCD')
    expect(chu('tht.con_thieu')).toBe('Còn thiếu')
    expect(chu('tht.goi_y_thieu')).toBe('Chưa nộp hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ — bấm số để xem các thửa')
    expect(chu('tht.xong')).toBe('Xong')
    expect(chu('tht.aria_xem_thieu', { so: 1050, ten: 'Thôn A' })).toBe('Xem 1050 thửa còn thiếu của Thôn A')
    datNgonNgu('en')
    expect(chu('tht.thon_cu')).toBe('Old village')
    expect(chu('tht.goi_y_thon_cu')).toContain('old villages')
    expect(chu('tht.goi_y_thon', { thon: 'village' })).toBe('Parcels on a shared sheet count for every village that has that sheet')
    expect(chu('tht.so_thua')).toBe('Parcels')
    expect(chu('tht.da_nop_gcn')).toBe('GCN/GT submitted')
    expect(chu('tht.goi_y_gcn')).toContain('certificate has been collected')
    expect(chu('tht.da_nop_don')).toBe('Land registration form submitted')
    expect(chu('tht.goi_y_don')).toContain('ID card has been collected')
    expect(chu('tht.con_thieu')).toBe('Still missing')
    expect(chu('tht.goi_y_thieu')).toContain('click the number')
    expect(chu('tht.xong')).toBe('Done')
    expect(chu('tht.aria_xem_thieu', { so: 1050, ten: 'Thôn A' })).toBe('View 1050 missing parcels of Thôn A')
  })

  it('lát hộp Xem hồ sơ Sổ theo dõi dịch được cả hai ngôn ngữ (#1046 đợt 10)', () => {
    datNgonNgu('vi')
    expect(chu('xhs.loi_doc')).toBe('Không đọc được hồ sơ — thử lại.')
    expect(chu('xhs.tieu_de', { ma: 'HS01' })).toBe('Hồ sơ HS01')
    expect(chu('xhs.tieu_de_mac_dinh')).toBe('Xem hồ sơ')
    expect(chu('xhs.phien', { phien: 'P1' })).toBe('Phiên P1')
    expect(chu('xhs.mo_ta_mac_dinh')).toBe('Hồ sơ của dòng')
    expect(chu('xhs.dang_doc')).toBe('Đang đọc hồ sơ…')
    expect(chu('xhs.chua_co_pdf')).toBe('Hồ sơ này chưa có file PDF nào.')
    expect(chu('xhs.so_trang', { so: 12 })).toBe('12 trang')
    expect(chu('xhs.mo_the_moi')).toBe('Mở ở thẻ mới')
    expect(chu('xhs.tai_ve')).toBe('Tải về')
    expect(chu('xhs.dang_tai_tep')).toBe('Đang tải file…')
    datNgonNgu('en')
    expect(chu('xhs.loi_doc')).toBe('Could not read the record — try again.')
    expect(chu('xhs.tieu_de', { ma: 'HS01' })).toBe('Record HS01')
    expect(chu('xhs.tieu_de_mac_dinh')).toBe('View record')
    expect(chu('xhs.phien', { phien: 'P1' })).toBe('Session P1')
    expect(chu('xhs.mo_ta_mac_dinh')).toBe('Record of the row')
    expect(chu('xhs.dang_doc')).toBe('Reading the record…')
    expect(chu('xhs.chua_co_pdf')).toBe('This record has no PDF file yet.')
    expect(chu('xhs.so_trang', { so: 12 })).toBe('12 pages')
    expect(chu('xhs.mo_the_moi')).toBe('Open in a new tab')
    expect(chu('xhs.tai_ve')).toBe('Download')
    expect(chu('xhs.dang_tai_tep')).toBe('Loading the file…')
  })

  it('lát hộp Ký trên màn hình dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('kk.tieu_de')).toBe('Ký trên màn hình')
    expect(chu('kk.mo_ta')).toContain('chữ ký vào ô chữ ký của đơn')
    expect(chu('kk.nhac_co_net')).toContain('Hoàn tác (bỏ nét cuối)')
    expect(chu('kk.chua_co_net')).toBe('Chưa có nét ký.')
    expect(chu('kk.dung_chu_ky')).toBe('Dùng chữ ký')
    datNgonNgu('en')
    expect(chu('kk.tieu_de')).toBe('Sign on screen')
    expect(chu('kk.aria_khung')).toBe('Signature box')
    expect(chu('kk.hoan_tac')).toBe('Undo')
    expect(chu('kk.xoa_het')).toBe('Clear all')
    expect(chu('kk.dung_chu_ky')).toBe('Use signature')
    expect(chu('kk.chua_co_net')).toContain('No signature strokes')
  })

  it('lát hộp Xóa dòng lưới Rà soát OCR dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('xd.tieu_de_nhieu', { so: 3 })).toBe('Xóa 3 dòng?')
    expect(chu('xd.tieu_de_mot')).toBe('Xóa dòng?')
    expect(chu('xd.mo_dau')).toBe('Xóa hẳn khỏi bảng rà soát:')
    expect(chu('xd.chua_co_ten')).toBe('(chưa có tên)')
    expect(chu('xd.khong_xoa', { ly_do: 'đã ký' })).toBe('Không xóa: đã ký')
    expect(chu('xd.luu_y')).toContain('đặt Loại bỏ')
    expect(chu('xd.nut_nhieu', { so: 3 })).toBe('Xóa 3 dòng')
    expect(chu('xd.nut_mot')).toBe('Xóa dòng này')
    datNgonNgu('en')
    expect(chu('xd.tieu_de_nhieu', { so: 3 })).toBe('Delete 3 rows?')
    expect(chu('xd.tieu_de_mot')).toBe('Delete row?')
    expect(chu('xd.mo_dau')).toContain('review table')
    expect(chu('xd.chua_co_ten')).toBe('(no name yet)')
    expect(chu('xd.khong_xoa', { ly_do: 'đã ký' })).toBe('Not deleted: đã ký')
    expect(chu('xd.nut_nhieu', { so: 3 })).toBe('Delete 3 rows')
    expect(chu('xd.nut_mot')).toBe('Delete this row')
  })

  it('lát hộp Ghép điện thoại dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('gd.da_chep')).toBe('Đã chép liên kết ghép nối')
    expect(chu('gd.aria_qr')).toBe('Mã QR ghép nối')
    expect(chu('gd.quet', { thoi_gian: '9:05' })).toContain('còn 9:05.')
    expect(chu('gd.het_han')).toBe('Mã đã hết hạn — tạo mã mới.')
    expect(chu('gd.chep_lien_ket')).toBe('Chép liên kết')
    expect(chu('gd.tao_ma_moi')).toBe('Tạo mã mới')
    expect(chu('gd.xong')).toBe('Xong')
    datNgonNgu('en')
    expect(chu('gd.da_chep')).toBe('Pairing link copied')
    expect(chu('gd.aria_qr')).toBe('Pairing QR code')
    expect(chu('gd.quet', { thoi_gian: '9:05' })).toContain('9:05 left.')
    expect(chu('gd.het_han')).toContain('expired')
    expect(chu('gd.chep_lien_ket')).toBe('Copy link')
    expect(chu('gd.tao_ma_moi')).toBe('Create new code')
    expect(chu('gd.xong')).toBe('Done')
  })

  it('lát hộp Thêm xã / phường dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('tdb.tieu_de')).toBe('Thêm xã / phường')
    expect(chu('tdb.chua_co_tinh')).toContain('thêm tỉnh trước')
    expect(chu('tdb.mo_muc_tinh')).toBe('Mở mục Tỉnh / thành phố')
    expect(chu('tdb.tinh')).toBe('Tỉnh / thành phố')
    expect(chu('tdb.chon_tinh')).toBe('Chọn tỉnh / thành phố')
    expect(chu('tdb.xa')).toBe('Xã / phường')
    expect(chu('tdb.ma_dvhc')).toBe('Mã đơn vị hành chính')
    expect(chu('tdb.ma_dvhc_ph')).toBe('5 chữ số')
    expect(chu('tdb.luu')).toBe('Lưu')
    datNgonNgu('en')
    expect(chu('tdb.tieu_de')).toBe('Add commune / ward')
    expect(chu('tdb.chua_co_tinh')).toContain('add a province first')
    expect(chu('tdb.mo_muc_tinh')).toBe('Open Provinces / cities')
    expect(chu('tdb.tinh')).toBe('Province / city')
    expect(chu('tdb.chon_tinh')).toBe('Choose a province / city')
    expect(chu('tdb.xa')).toBe('Commune / ward')
    expect(chu('tdb.ma_dvhc')).toBe('Administrative unit code')
    expect(chu('tdb.ma_dvhc_ph')).toBe('5 digits')
    expect(chu('tdb.luu')).toBe('Save')
  })

  it('lát mục Thiết bị Quản trị trung tâm dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('qttb.cot_may')).toBe('Máy')
    expect(chu('qttb.cot_loai')).toBe('Loại')
    expect(chu('qttb.cot_ban_app')).toBe('Bản app')
    expect(chu('qttb.cot_dung_cuoi')).toBe('Dùng cuối')
    expect(chu('qttb.thu_hoi')).toBe('Thu hồi')
    expect(chu('qttb.da_chep_ma')).toBe('Đã chép mã.')
    expect(chu('qttb.aria_thiet_bi')).toBe('Thiết bị')
    expect(chu('qttb.ma_cai')).toBe('Mã cài máy thợ')
    expect(chu('qttb.chep')).toBe('Chép')
    expect(chu('qttb.ma_cai_het_han', { gio: '10:00' })).toBe('dùng một lần, hết hạn 10:00')
    expect(chu('qttb.so_may', { id: 7 })).toBe('số 7')
    expect(chu('qttb.da_thu_hoi')).toBe('Đã thu hồi')
    expect(chu('qttb.bam_lan_nua')).toBe('Bấm lần nữa để thu hồi')
    expect(chu('qttb.aria_thu_hoi_may', { ten: 'MAY-1' })).toBe('Thu hồi máy MAY-1')
    expect(chu('qttb.chua_co_may')).toBe('Chưa có máy nào đăng nhập')
    datNgonNgu('en')
    expect(chu('qttb.cot_may')).toBe('Device')
    expect(chu('qttb.cot_loai')).toBe('Type')
    expect(chu('qttb.cot_ban_app')).toBe('App version')
    expect(chu('qttb.cot_dung_cuoi')).toBe('Last used')
    expect(chu('qttb.thu_hoi')).toBe('Revoke')
    expect(chu('qttb.da_chep_ma')).toBe('Code copied.')
    expect(chu('qttb.aria_thiet_bi')).toBe('Devices')
    expect(chu('qttb.ma_cai')).toBe('Worker install code')
    expect(chu('qttb.chep')).toBe('Copy')
    expect(chu('qttb.ma_cai_het_han', { gio: '10:00' })).toBe('one-time use, expires 10:00')
    expect(chu('qttb.so_may', { id: 7 })).toBe('no. 7')
    expect(chu('qttb.da_thu_hoi')).toBe('Revoked')
    expect(chu('qttb.bam_lan_nua')).toBe('Click again to revoke')
    expect(chu('qttb.aria_thu_hoi_may', { ten: 'MAY-1' })).toBe('Revoke device MAY-1')
    expect(chu('qttb.chua_co_may')).toBe('No device has signed in yet')
  })

  it('lát thanh trạng thái Rà soát OCR dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('rstt.xong_tooltip', { xong: 7, n: 10 })).toBe('Đã xong 7/10 dòng (đã kiểm + loại bỏ)')
    expect(chu('rstt.xong_aria', { xong: 7, n: 10 })).toBe('Đã xong 7/10')
    expect(chu('rstt.da_kiem_tooltip', { so: 5 })).toBe('5 dòng đã kiểm')
    expect(chu('rstt.da_kiem_aria', { so: 5 })).toBe('5 đã kiểm')
    expect(chu('rstt.loai_bo_tooltip', { so: 2 })).toBe('2 dòng loại bỏ')
    expect(chu('rstt.loai_bo_aria', { so: 2 })).toBe('2 loại bỏ')
    expect(chu('rstt.chua_kiem_tooltip', { so: 3 })).toBe('3 dòng chưa kiểm')
    expect(chu('rstt.chua_kiem_aria', { so: 3 })).toBe('3 chưa kiểm')
    datNgonNgu('en')
    expect(chu('rstt.xong_tooltip', { xong: 7, n: 10 })).toBe('Done 7/10 rows (checked + removed)')
    expect(chu('rstt.xong_aria', { xong: 7, n: 10 })).toBe('Done 7/10')
    expect(chu('rstt.da_kiem_tooltip', { so: 5 })).toBe('5 rows checked')
    expect(chu('rstt.da_kiem_aria', { so: 5 })).toBe('5 checked')
    expect(chu('rstt.loai_bo_tooltip', { so: 2 })).toBe('2 rows removed')
    expect(chu('rstt.loai_bo_aria', { so: 2 })).toBe('2 removed')
    expect(chu('rstt.chua_kiem_tooltip', { so: 3 })).toBe('3 rows not checked yet')
    expect(chu('rstt.chua_kiem_aria', { so: 3 })).toBe('3 not checked yet')
  })

  it('lát chip vấn đề Rà soát OCR dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('cvd.da_lam')).toBe('Hồ sơ đã làm')
    expect(chu('cvd.van_de', { so: 3 })).toBe('3 vấn đề')
    expect(chu('cvd.van_de_aria', { so: 2, ds: 'Thiếu CCCD; Sai ngày sinh' })).toBe('2 vấn đề: Thiếu CCCD; Sai ngày sinh')
    expect(chu('cvd.cung_lam', { ten: 'An, Bình' })).toBe('An, Bình cũng đang mở hồ sơ này')
    expect(chu('cvd.cung_lam_tooltip', { ten: 'An, Bình' })).toBe('An, Bình cũng đang mở hồ sơ này — lưu trùng dòng thì người lưu sau phải xem lại')
    datNgonNgu('en')
    expect(chu('cvd.da_lam')).toBe('Record already done')
    expect(chu('cvd.van_de', { so: 3 })).toBe('3 issues')
    expect(chu('cvd.van_de_aria', { so: 2, ds: 'Missing ID; Wrong birth date' })).toBe('2 issues: Missing ID; Wrong birth date')
    expect(chu('cvd.cung_lam', { ten: 'An, Bình' })).toBe('An, Bình also has this record open')
    expect(chu('cvd.cung_lam_tooltip', { ten: 'An, Bình' })).toBe('An, Bình also has this record open — if the same row is saved twice, whoever saves later must review it again')
  })

  it('lát hàng nút Bảng Rà soát OCR dịch được cả hai ngôn ngữ (#1046)', () => {
    datNgonNgu('vi')
    expect(chu('hnb.bang_ngang_tooltip')).toBe('Bảng ngang — mỗi dòng hồ sơ một hàng')
    expect(chu('hnb.bang_doc_tooltip')).toBe('Bảng dọc — mỗi dòng hồ sơ một cột')
    expect(chu('hnb.bang_ngang')).toBe('Bảng ngang')
    expect(chu('hnb.bang_doc')).toBe('Bảng dọc')
    expect(chu('hnb.them_dong_tooltip', { id: 3 })).toBe('Thêm dòng — chép cột người của dòng 3, cột thửa để trống')
    expect(chu('hnb.them_dong')).toBe('Thêm dòng')
    expect(chu('hnb.so_them', { max: 20 })).toBe('Số dòng thêm mỗi lần bấm ＋ Thêm dòng (1–20)')
    expect(chu('hnb.dong_bo_tooltip')).toBe('Đồng bộ thửa — chép các cột thửa từ dòng đầu sang các dòng cùng thửa')
    expect(chu('hnb.dong_bo')).toBe('Đồng bộ thửa')
    expect(chu('hnb.luu_tooltip')).toBe('Lưu, Đã kiểm cả hồ sơ — lưu mọi dòng, đặt Đã kiểm (dòng Loại bỏ giữ nguyên)')
    expect(chu('hnb.luu')).toBe('Lưu, Đã kiểm cả hồ sơ')
    datNgonNgu('en')
    expect(chu('hnb.bang_ngang_tooltip')).toBe('Horizontal table — one record row per line')
    expect(chu('hnb.bang_doc_tooltip')).toBe('Vertical table — one record row per column')
    expect(chu('hnb.bang_ngang')).toBe('Horizontal table')
    expect(chu('hnb.bang_doc')).toBe('Vertical table')
    expect(chu('hnb.them_dong_tooltip', { id: 3 })).toBe('Add row — copy the person columns of row 3, leave the parcel columns blank')
    expect(chu('hnb.them_dong')).toBe('Add row')
    expect(chu('hnb.so_them', { max: 20 })).toBe('Rows to add each time ＋ Add row is clicked (1–20)')
    expect(chu('hnb.dong_bo_tooltip')).toBe('Sync parcel — copy the parcel columns from the first row to rows of the same parcel')
    expect(chu('hnb.dong_bo')).toBe('Sync parcel')
    expect(chu('hnb.luu_tooltip')).toBe('Save, mark whole record checked — save every row and mark it checked (removed rows stay as they are)')
    expect(chu('hnb.luu')).toBe('Save, mark whole record checked')
  })

  it('đổi sang en: chuỗi đổi ngay, lang gắn en, lựa chọn lưu lại cho lần mở sau', () => {
    datNgonNgu('en')
    expect(chu('vo.tim_trang')).toBe('Find page')
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem('gtdd_ngon_ngu')).toBe('en')
    datNgonNgu('vi')                         // giả lập tải lại trang: ganNgonNgu đọc lại lựa chọn đã lưu
    localStorage.setItem('gtdd_ngon_ngu', 'en')
    expect(ganNgonNgu()).toBe('en')
    expect(ngonNgu.value).toBe('en')
  })

  it('lát đăng nhập/tài khoản/ô địa bàn/thử lại dịch được cả hai ngôn ngữ (#1046)', () => {
    expect(chu('dn.bang_gmail')).toBe('Đăng nhập bằng Gmail')
    expect(chu('chung.dang_xuat')).toBe('Đăng xuất')
    expect(chu('chung.dia_ban_lam_viec')).toBe('Địa bàn làm việc')
    expect(chu('chung.ca_phuong')).toBe('(cả phường)')
    datNgonNgu('en')
    expect(chu('dn.bang_gmail')).toBe('Sign in with Gmail')
    expect(chu('dn.chua_bat')).toContain('not enabled')
    expect(chu('chung.thu_lai')).toBe('Retry')
    expect(chu('chung.nhan_thon')).toBe('Village / residential group')
    expect(chu('chung.cap_phuong')).toBe('Ward')
  })

  it('khóa thanh bên + trang 404 dịch được cả hai ngôn ngữ', () => {
    expect(chu('tb.dang_chay', { nhan: 'OCR', thoi_gian: '1 phút' })).toBe('Đang chạy: OCR (1 phút)')
    datNgonNgu('en')
    expect(chu('tb.mo_thanh_ben')).toBe('Open sidebar')
    expect(chu('trang404.khong_co_trang')).toBe('Page not found')
    expect(chu('tb.viec_gan_nhat', { nhan: 'OCR', ket_qua: chu('tb.xong') })).toBe('Latest job: OCR — done')
  })

  it('lát thành phần chung dịch được cả hai ngôn ngữ, phím chung đổi nhãn theo ngôn ngữ (#1046)', () => {
    expect(chu('chung.roi_trang_hoi')).toBe('Rời trang?')
    expect(chu('chung.o_lai')).toBe('Ở lại')
    expect(chu('chung.dang_tai')).toBe('Đang tải…')
    expect(PHIM_CHUNG.value.map(p => p.nhan)).toContain('Lưu (trang có nút Lưu)')
    datNgonNgu('en')
    expect(chu('chung.roi_trang_hoi')).toBe('Leave this page?')
    expect(chu('chung.doi_dia_ban')).toBe('Switch locality')
    expect(chu('chung.phan_trang')).toBe('Pagination')
    expect(chu('chung.phim_tat')).toBe('Keyboard shortcuts')
    expect(PHIM_CHUNG.value.map(p => p.nhan)).toContain('Save (pages with a Save button)')
    expect(PHIM_CHUNG.value.every(p => p.nhom === 'General')).toBe(true)
  })

  it('lỗi máy chủ dịch theo mã ổn định, tiếng Việt giữ chi tiết gốc (#1046)', () => {
    const e = new LoiApi(409, 'du_lieu_doi', 'Không lưu: người khác vừa sửa thửa 81_2')
    expect(e.loi).toBe('Không lưu: người khác vừa sửa thửa 81_2')
    datNgonNgu('en')
    expect(e.loi).toBe('Someone else changed this data — reload and try again.')
    expect(e.message).toBe(e.loi)
    expect(e.loiGoc).toContain('81_2')
    expect(cauLoiMayChu('du_lieu_sai', 422, 'Dữ liệu sai', { truong: ['ten', 'ma'] }))
      .toBe('Submitted data is missing or has the wrong type: ten, ma')
    expect(cauLoiMayChu('qua_nhieu_lan', 429, 'Đợi', {}, 7)).toBe('Too many attempts — wait 7 seconds and try again.')
    expect(cauLoiMayChu('ma_chua_dich', 400, 'Chi tiết nghiệp vụ chưa dịch')).toBe('Chi tiết nghiệp vụ chưa dịch')
    expect(cauLoiMayChu('loi_http', 503, 'Máy chủ bận')).toContain('server is busy')
  })

  it('mọi mã lỗi đã rà soát đều có bản dịch English, không rơi xuống câu suy theo status (#1046 đợt 2)', () => {
    const ma = Object.keys(KHOA_THEO_MA_LOI)
    expect(ma.length).toBeGreaterThanOrEqual(100)
    datNgonNgu('en')
    for (const m of ma) {
      const cau = cauLoiMayChu(m, 409, 'Câu gốc tiếng Việt chi tiết')
      expect(cau, m).not.toBe('Câu gốc tiếng Việt chi tiết')
      if (m !== 'du_lieu_doi') expect(cau, m).not.toBe('Someone else changed this data — reload and try again.')
      expect(cau.trim().length, m).toBeGreaterThan(0)
    }
    // mẫu tiêu biểu: mã nghiệp vụ 409/503/413 + mã phía trình duyệt
    expect(cauLoiMayChu('da_huy', 409, 'Đơn này đã hủy.')).toContain('cancelled')
    expect(cauLoiMayChu('chua_co_may_tho', 409, 'Chưa có máy thợ')).toContain('worker')
    expect(cauLoiMayChu('anh_qua_lon', 413, 'Ảnh quá lớn')).toContain('too large')
    expect(cauLoiMayChu('chua_ky', 422, 'Chưa có chữ ký')).toContain('signature')
    // đợt 128: 3 mã máy chủ còn thiếu khóa (404 ảnh mặt thẻ / 422 chưa Bước 1 / 404 chưa file báo cáo)
    expect(cauLoiMayChu('chua_co_anh', 404, 'Chưa có ảnh mặt thẻ này — chụp trước rồi xem.')).toContain('side of the card')
    expect(cauLoiMayChu('chua_co_buoc_1', 422, 'Địa bàn chưa có danh sách phân loại Bước 1 trên máy chủ trung tâm — chưa có gì để đối chiếu.')).toContain('Step 1 classification')
    expect(cauLoiMayChu('chua_co_file', 404, 'Chưa có file báo cáo.')).toBe('No report file yet.')
    datNgonNgu('vi')                         // tiếng Việt luôn giữ câu gốc chi tiết của máy chủ
    expect(cauLoiMayChu('da_huy', 409, 'Đơn này đã hủy.')).toBe('Đơn này đã hủy.')
  })

  it('mã lỗi máy chủ còn thiếu khóa đợt 131 + suy theo status 415 (#1046)', () => {
    datNgonNgu('en')
    // 415 đọc phiếu: trước đợt 131 mã lạ rơi xuống câu gốc tiếng Việt ở English
    expect(cauLoiMayChu('anh_khong_hop_le', 415, 'File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.'))
      .toContain('not an image (JPG / PNG) or PDF')
    expect(cauLoiMayChu('may_chu_dang_ban', 502, 'Máy chủ đang khởi động lại — thử lại sau ít giây.')).toContain('busy or restarting')
    expect(cauLoiMayChu('may_chu_dang_ban', 504, 'Máy chủ xử lý quá lâu — thử lại sau.')).toContain('busy or restarting')
    expect(cauLoiMayChu('chua_xu_ly_duoc', 503, 'Máy chủ chưa xử lý được yêu cầu này — gửi lại sau.')).toContain('could not process')
    expect(cauLoiMayChu('ma_chua_dich', 415, 'Chi tiết chưa dịch')).toContain('Only JPEG or PNG')
    datNgonNgu('vi')                         // tiếng Việt giữ nguyên câu gốc máy chủ
    expect(cauLoiMayChu('anh_khong_hop_le', 415, 'File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.'))
      .toBe('File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.')
    expect(cauLoiMayChu('chua_xu_ly_duoc', 503, 'Máy chủ chưa xử lý được yêu cầu này — gửi lại sau.'))
      .toBe('Máy chủ chưa xử lý được yêu cầu này — gửi lại sau.')
  })

  it('câu trạng thái còn sót đợt 135: gan_cccd Nhật ký + lưu kỳ Báo cáo ngày + việc Đọc bản đồ English (#1046)', () => {
    datNgonNgu('en')
    // TEN_HANH_DONG có gan_cccd nhưng KHOA_HANH_DONG_NK thiếu: trước đợt 135 English hiện nguyên văn máy chủ
    expect(nhanHanhDongNhatKy('gan_cccd', 'Gắn CCCD')).toBe('Attach citizen ID card')
    expect(nhanCauBaoCaoNgay('Đã lưu kỳ theo dõi.')).toBe('Tracking period saved.')
    // nhãn việc đổi theo ngôn ngữ: nhận diện Đọc bản đồ theo mã loại, không báo trùng ở English
    const tt = { dang_chay: false, nhan: 'Read DGN map — set A', ma_viec: 'tt:1', da_chay: '', ket_qua: 'xong',
      so_viec_xong: 0, bat_dau_luc: '', ket_thuc_luc: '', loai: 'doc_ban_do', du_lieu: {}, tong_dong: 0,
      dau_vet: '' } as TrangThaiViec
    expect(cauViecXong(tt, '/tien_do', '/quan_tri/bo_ban_do', new Set())).toBe('')
    expect(cauViecXong({ ...tt, loai: 'ocr', nhan: 'OCR Step 4 — Village A' }, '/tien_do', '/luong_ocr', new Set()))
      .toBe('OCR Step 4 — Village A — done')
    datNgonNgu('vi')
    expect(nhanHanhDongNhatKy('gan_cccd', 'Gắn CCCD')).toBe('Gắn CCCD')
    expect(nhanCauBaoCaoNgay('Đã lưu kỳ theo dõi.')).toBe('Đã lưu kỳ theo dõi.')
  })

  it('nhãn mẫu đơn + tên loại đất + gợi ý quy đổi tờ mac-dinh Nhập đơn theo ngôn ngữ (#1046 đợt 117)', () => {
    const goiY = ['Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.',
      'Quy đổi từ tờ cũ:', '• tờ 1–9 giữ số', '• tờ 10 trở lên giữ số', '• Việt Yên cũ: tờ 1–20 cộng 30 (thành 31–50)',
      '   (tờ 5–7, 9 đã đánh lại số thửa — kiểm số thửa trên bản đồ)', '• Thôn Mỏ Thổ thuộc Việt Yên cũ.'].join('\n')
    datNgonNgu('vi')
    expect(nhanMauDon('dat_o', 'Đất ở')).toBe('Đất ở')
    expect(nhanMauDon('nn1', 'Nông nghiệp 1 thửa')).toBe('Nông nghiệp 1 thửa')
    expect(nhanMauDon('nnN', 'Nông nghiệp nhiều thửa')).toBe('Nông nghiệp nhiều thửa')
    expect(nhanLoaiDat('ONT', 'Đất ở tại nông thôn')).toBe('Đất ở tại nông thôn')
    expect(nhanLoaiDat('CLN', 'Đất trồng cây lâu năm')).toBe('Đất trồng cây lâu năm')
    expect(nhanGoiYTo(goiY)).toBe(goiY)                       // tiếng Việt nguyên văn câu máy chủ từng dòng
    expect(nhanGoiYTo('Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.\nĐịa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.'))
      .toContain('Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.')
    datNgonNgu('en')
    expect(nhanMauDon('dat_o', 'Đất ở')).toBe('Residential land')
    expect(nhanMauDon('nn1', 'Nông nghiệp 1 thửa')).toBe('Agriculture, 1 parcel')
    expect(nhanMauDon('nnN', 'Nông nghiệp nhiều thửa')).toBe('Agriculture, multiple parcels')
    expect(nhanLoaiDat('ONT', 'Đất ở tại nông thôn')).toBe('Rural residential land')
    expect(nhanLoaiDat('ODT', 'Đất ở tại đô thị')).toBe('Urban residential land')
    expect(nhanLoaiDat('LUC', 'Đất chuyên trồng lúa')).toBe('Specialised rice land')
    expect(nhanLoaiDat('NKH', 'Đất nông nghiệp khác')).toBe('Other agricultural land')
    expect(nhanGoiYTo(goiY)).toBe(['Enter the current cadastral map sheet number (after the merger, 2-level commune) — the sheet in the Step 1 classification list.',
      'Converted from old sheets:', '• sheets 1–9 keep their numbers', '• sheets 10 and up keep their numbers',
      '• former Việt Yên: sheets 1–20 plus 30 (becoming 31–50)',
      '   (sheets 5–7, 9 had parcel numbers reassigned — check the parcel number on the map)',
      '• Hamlet Mỏ Thổ belongs to former Việt Yên.'].join('\n'))
    // mã / nhãn / dòng lạ giữ nguyên văn ở cả hai ngôn ngữ; rỗng giữ rỗng
    expect(nhanMauDon('la', 'Mẫu lạ')).toBe('Mẫu lạ')
    expect(nhanLoaiDat('XYZ', 'Đất lạ')).toBe('Đất lạ')
    expect(nhanGoiYTo('Câu lạ của máy chủ.')).toBe('Câu lạ của máy chủ.')
    expect(nhanGoiYTo('')).toBe('')
  })

  it('giá trị lưu lạ → về tiếng Việt', () => {
    localStorage.setItem('gtdd_ngon_ngu', 'fr')
    expect(ganNgonNgu()).toBe('vi')
  })
})

/** Giả lập prefers-color-scheme của hệ thống. */
function heThongToi(toi: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: toi && q.includes('dark'), media: q, addEventListener: () => {}, removeEventListener: () => {},
  }))
}

describe('sáng/tối (#1047)', () => {
  it('mặc định theo hệ thống: hệ thống tối → lớp .dark, hệ thống sáng → không', () => {
    heThongToi(true)
    expect(ganCheDo()).toBe('he-thong')
    expect(dangToi.value).toBe(true)
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.style.colorScheme).toBe('dark')
    heThongToi(false)
    ganCheDo()
    expect(dangToi.value).toBe(false)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('light')
  })

  it('chọn tay thắng hệ thống và lưu lại; giá trị lưu lạ → theo hệ thống', () => {
    heThongToi(true)
    ganCheDo()
    datCheDo('sang')
    expect(dangToi.value).toBe(false)
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(localStorage.getItem('gtdd_che_do')).toBe('sang')
    expect(ganCheDo()).toBe('sang')          // tải lại trang vẫn sáng dù hệ thống tối
    localStorage.setItem('gtdd_che_do', 'xanh')
    expect(ganCheDo()).toBe('he-thong')
    expect(dangToi.value).toBe(true)
    // In khi đang tối: beforeprint gỡ .dark ra bản sáng, afterprint áp lại tối; lựa chọn không đổi (#1047).
    datCheDo('toi')
    window.dispatchEvent(new Event('beforeprint'))
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(document.documentElement.style.colorScheme).toBe('light')
    expect(cheDo.value).toBe('toi')
    window.dispatchEvent(new Event('afterprint'))
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(document.documentElement.style.colorScheme).toBe('dark')
  })

  it('tab khác đổi lựa chọn thì tab này theo ngay (storage), khóa khác bỏ qua, xóa sạch về theo hệ thống', () => {
    heThongToi(false)
    ganCheDo()
    const ban = (key: string | null, newValue: string | null) => {
      const e = new Event('storage')
      Object.assign(e, { key, newValue })
      window.dispatchEvent(e)
    }
    ban('gtdd_che_do', 'toi')
    expect(cheDo.value).toBe('toi')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    ban('khoa_khac', 'sang')
    expect(cheDo.value).toBe('toi')
    ban('gtdd_che_do', 'xanh')
    expect(cheDo.value).toBe('he-thong')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    ban('gtdd_che_do', 'toi')
    ban(null, null)                       // tab kia xóa sạch localStorage
    expect(cheDo.value).toBe('he-thong')
  })

  it('index.html chống nháy sáng trước khi gói tải xong + meta theme-color theo chế độ đang áp', () => {
    expect(indexHtml).toContain('<meta name="color-scheme" content="light dark" />')
    expect(indexHtml).toContain('<meta name="theme-color" content="#ffffff" />')
    const script = /<script>([\s\S]*?)<\/script>/.exec(indexHtml)?.[1] ?? ''
    expect(script).toContain("localStorage.getItem('gtdd_che_do')")
    expect(script).toContain('#212121')
    expect(indexHtml.indexOf(script)).toBeLessThan(indexHtml.indexOf('/src/main.ts'))
    const meta = document.createElement('meta')
    meta.name = 'theme-color'
    document.head.append(meta)
    try {
      heThongToi(false)
      ganCheDo()
      document.documentElement.style.backgroundColor = '#212121'   // nền script chống nháy đặt
      datCheDo('toi')
      expect(meta.content).toBe('#212121')
      expect(document.documentElement.style.backgroundColor).toBe('')
      datCheDo('sang')
      expect(meta.content).toBe('#ffffff')
    } finally {
      meta.remove()
    }
  })

  it('bôi đen chọn chữ theo token vùng chọn + chữ chính của chế độ đang dùng (#1047)', () => {
    const khoi = /::selection\s*\{([\s\S]*?)\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi).toContain('background: var(--gtdd-nen-vung-chon)')
    expect(khoi).toContain('color: var(--gtdd-chu)')
    // Token nền vùng chọn có cả hai bản: sáng ở :root, tối ở .dark (mau-toi-luoi-anh-1047 khóa giá trị).
    expect(mainCss).toContain('--gtdd-nen-vung-chon: #d3e3fd')
    expect(/\.dark\s*\{[\s\S]*?--gtdd-nen-vung-chon: #24466e/.test(mainCss)).toBe(true)
  })

  it('nút chuyển đi vòng theo hệ thống → sáng → tối → theo hệ thống', () => {
    expect(cheDoKeTiep('he-thong')).toBe('sang')
    expect(cheDoKeTiep('sang')).toBe('toi')
    expect(cheDoKeTiep('toi')).toBe('he-thong')
    expect(cheDo.value).toBeDefined()
  })

  it('main.css có khối .dark khai đủ token --gtdd-* và --ui-* mà :root đè', () => {
    const khoi = /\.dark\s*\{([\s\S]*?)\n\}/.exec(mainCss)?.[1] ?? ''
    expect(khoi.length).toBeGreaterThan(0)
    for (const bien of ['--ui-primary', '--ui-bg', '--ui-text', '--ui-border', '--ui-success', '--ui-warning', '--ui-error',
      '--ui-text-muted', '--ui-text-dimmed', '--gtdd-chinh', '--gtdd-nen', '--gtdd-nen-phu', '--gtdd-chu', '--gtdd-vien',
      '--gtdd-thanh-ben', '--gtdd-thanh-ben-vien', '--gtdd-muc-re', '--gtdd-muc-mo', '--gtdd-chu-phu', '--gtdd-bieu-tuong',
      '--gtdd-nhan-noi', '--gtdd-toast', '--gtdd-chu-ban-do', '--gtdd-nen-kinh', '--gtdd-nen-kinh-dac', '--gtdd-vien-kinh',
      '--gtdd-nen-bat', '--gtdd-nen-re-kinh', '--gtdd-do-loi', '--gtdd-nen-re-bang'])
      expect(khoi, bien).toContain(`${bien}:`)
  })

  it('chữ phụ và chữ chính bản tối đủ tương phản ≥ 4,5 : 1 trên mọi nền tối', () => {
    const khoi = /\.dark\s*\{([\s\S]*?)\n\}/.exec(mainCss)![1]!
    const bien = (ten: string) => new RegExp(`--${ten}:\\s*(#[0-9a-fA-F]{6})\\b`).exec(khoi)![1]!
    const kenh = (v: number) => { const s = v / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4 }
    const doSang = (m: string) => {
      const [r, g, b] = [1, 3, 5].map(i => kenh(parseInt(m.slice(i, i + 2), 16))) as [number, number, number]
      return 0.2126 * r + 0.7152 * g + 0.0722 * b
    }
    const tuongPhan = (a: string, b: string) => {
      const [sang, toi] = [doSang(a), doSang(b)].sort((x, y) => y - x) as [number, number]
      return (sang + 0.05) / (toi + 0.05)
    }
    for (const chuMau of ['gtdd-chu', 'gtdd-chu-phu', 'gtdd-chu-mo'])
      for (const nen of ['gtdd-nen', 'gtdd-nen-phu', 'gtdd-thanh-ben', 'gtdd-muc-re', 'gtdd-muc-mo'])
        expect(tuongPhan(bien(chuMau), bien(nen)), `${chuMau} trên ${nen}`).toBeGreaterThanOrEqual(4.5)
    // màu trạng thái giữ ý nghĩa, đủ đọc trên nền trang tối
    for (const mau of ['gtdd-mau-thanh-cong', 'gtdd-mau-canh-bao', 'gtdd-mau-loi'])
      expect(tuongPhan(bien(mau), bien('gtdd-nen')), mau).toBeGreaterThanOrEqual(4.5)
  })
})


describe('bản đồ + biểu đồ tối (#1047)', () => {
  it('Leaflet tối: lọc ảnh nền, tooltip/ghi nguồn theo token kính, phần in giữ nền trắng', () => {
    expect(banDoCss).toContain('.dark .gtdd-ban-do .lop-nen-ban-do')
    expect(banDoCss).toContain('filter: var(--gtdd-loc-nen-ban-do-toi)')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-tooltip')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-control-attribution')
    for (const huong of ['top', 'bottom', 'left', 'right'])
      expect(banDoCss, huong).toContain(`.dark .gtdd-ban-do .leaflet-tooltip-${huong}::before`)
    expect(banDoCss).not.toContain('.dark .gtdd-ban-do .leaflet-tooltip::before')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-control-scale-line')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-popup-close-button')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-popup-scrolled')
    expect(banDoCss).toContain('border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien-kinh);')
    expect(banDoCss).toContain('border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien-kinh);')
    expect(banDoCss).toContain('.dark .gtdd-ban-do .leaflet-popup-content a { color: var(--gtdd-chu-ban-do); }')
    // Nhãn divIcon không mang hộp trắng/viền xám mặc định của Leaflet, ở cả bản đồ lẫn bản in tờ.
    expect(banDoCss).toContain('.gtdd-ban-do .leaflet-div-icon, #in-ban-do .leaflet-div-icon { background: transparent; border: none; }')
    // Hộp kéo phóng Shift+kéo (boxZoom mặc định bật) theo token chữ bản đồ/nền bật, không giữ
    // viền chấm xanh + nền trắng mờ mặc định của Leaflet ở chế độ tối.
    expect(banDoCss).toContain('.gtdd-ban-do .leaflet-zoom-box { border: var(--gtdd-khoang-2) dotted var(--gtdd-chu-ban-do); background: var(--gtdd-nen-bat); }')
    // Vệt chạm link bản đồ theo token nền bật, không giữ vệt xanh rgba(51,181,229,.4) của Leaflet.
    expect(banDoCss).toContain('.gtdd-ban-do a { -webkit-tap-highlight-color: var(--gtdd-nen-bat); }')
    expect(banDoCss.split('/* In tờ')[1]).toContain('background: var(--gtdd-nen-giay)')
  })

  it('tooltip biểu đồ theo token sáng/tối (không thang neutral + dark: riêng), chú giải dùng viền token', () => {
    expect(bieuDoVue).toContain('bg-[var(--gtdd-nen)] text-[var(--gtdd-chu)] ring ring-[var(--gtdd-vien)]')
    expect(bieuDoVue).not.toContain('dark:bg-neutral-800')
    expect(bieuDoVue).not.toContain('text-neutral-')
    expect(bieuDoVue).toContain('border: var(--gtdd-khoang-1) solid var(--gtdd-vien)')
  })
})
