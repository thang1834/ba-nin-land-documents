// Phím tắt / nhập nhanh trang Nhập đơn, Tiếp nhận, Đổi tên theo mã GCN (18/11/2026): Enter sang ô kế của form, ↑ ↓ cột đơn đã lưu,
// Hoàn tác khi bỏ đơn mới, bản nháp đơn đã lưu đang sửa, ↑ ↓ / hồ sơ còn thiếu mã ở Tiếp nhận, ô Mã GCN như cột Excel + nhớ ô đã sửa.
import { beforeEach, describe, expect, it } from 'vitest'
import {
  docNhap, docNhapSua, ghiNhapSua, KHOA_NHAP_SUA, NHAP_HAN_MS, quenDonNho, taoDon, xoaNhapSua, type MacDinh, type MoDaLuu, type PhienDon,
} from '../src/components/nhap_don/don'
import { enterSangO, hangKe, huongEnter, oKe, phimCotDon } from '../src/components/nhap_don/phim-nhap'
import { hoSoBen, hoSoThieuMaKe, phimTiepNhan, type HoSoTt } from '../src/components/tiep_nhan/trung-tam'
import { docNhoSua, ghiNhoSua, KHOA_NHO_SUA, oMaKe, phimOMa } from '../src/components/doi_ten/nho-sua'

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); quenDonNho(); document.body.innerHTML = '' })

const phim = (key: string, them: Partial<KeyboardEvent> = {}) =>
  ({ key, shiftKey: false, ctrlKey: false, metaKey: false, altKey: false, isComposing: false, defaultPrevented: false, ...them })

describe('Enter sang ô kế của form Nhập đơn (phim-nhap.ts)', () => {
  it('huongEnter: ô gõ một dòng → 1 / Shift −1; ô chọn, lưới, ô tích, textarea, Ctrl + Enter, đang gõ dấu → 0', () => {
    document.body.innerHTML = `<form><input id="a"><input id="b" role="combobox"><textarea id="c"></textarea><input id="d" type="checkbox">
      <table class="gtdd-bang-thua"><tr><td><input id="e"></td></tr></table><input id="f" type="date"></form>`
    const o = (id: string) => document.getElementById(id)
    expect(huongEnter(phim('Enter'), o('a'))).toBe(1)
    expect(huongEnter(phim('Enter', { shiftKey: true }), o('a'))).toBe(-1)
    expect(huongEnter(phim('Enter'), o('f'))).toBe(1)                         // ô lịch cũng sang được
    for (const id of ['b', 'c', 'd', 'e']) expect(huongEnter(phim('Enter'), o(id))).toBe(0)
    expect(huongEnter(phim('Enter', { ctrlKey: true }), o('a'))).toBe(0)      // Ctrl + Enter là Lưu
    expect(huongEnter(phim('Enter', { isComposing: true }), o('a'))).toBe(0)
    expect(huongEnter(phim('Enter', { defaultPrevented: true }), o('a'))).toBe(0)
    expect(huongEnter(phim('Tab'), o('a'))).toBe(0)
  })

  it('oKe / enterSangO: theo thứ tự trên form, bỏ ô khóa / ô không là điểm dừng Tab; hết form → đứng yên', () => {
    expect(oKe([1, 2, 3], 2, 1)).toBe(3)
    expect(oKe([1, 2, 3], 1, -1)).toBeNull()
    expect(oKe([1, 2, 3], 9, 1)).toBeNull()
    document.body.innerHTML = `<div id="k"><input id="ten" value="An"><input id="khoa" disabled><input id="an" tabindex="-1">
      <input id="cccd" value="0123"><input type="radio" name="r"><input id="dt"></div>`
    const k = document.getElementById('k')!
    const enter = (id: string, shiftKey = false) => {
      const e = new KeyboardEvent('keydown', { key: 'Enter', shiftKey, cancelable: true, bubbles: true })
      document.getElementById(id)!.dispatchEvent(e)
      return e
    }
    k.addEventListener('keydown', e => enterSangO(e, k))
    expect(enter('ten').defaultPrevented).toBe(true)
    expect(document.activeElement?.id).toBe('cccd')
    enter('cccd')
    expect(document.activeElement?.id).toBe('dt')
    enter('dt', true)
    expect(document.activeElement?.id).toBe('cccd')
    expect(enter('dt').defaultPrevented).toBe(false)                          // ô cuối: Enter như thường
  })
})

describe('↑ ↓ ở cột đơn đã lưu (phim-nhap.ts)', () => {
  it('hangKe: ô tìm ↓ hàng đầu, hàng đầu ↑ ô tìm, giữa danh sách lên / xuống, hết danh sách đứng yên', () => {
    const hang = ['a', 'b', 'c']
    expect(hangKe(hang, 'tim', 1, 'tim')).toBe('a')
    expect(hangKe(hang, 'tim', -1, 'tim')).toBeNull()
    expect(hangKe(hang, 'a', -1, 'tim')).toBe('tim')
    expect(hangKe(hang, 'b', 1, 'tim')).toBe('c')
    expect(hangKe(hang, 'c', 1, 'tim')).toBeNull()
    expect(hangKe([], 'tim', 1, 'tim')).toBeNull()
    expect(hangKe(hang, 'x', 1, 'tim')).toBeNull()                           // phần tử khác (ô chọn Người làm…) không đổi
  })

  it('phimCotDon: chuyển tiêu điểm giữa ô tìm và nút các hàng; Shift / Ctrl + mũi tên không nhận', () => {
    document.body.innerHTML = `<div id="cot"><div class="dl-tim"><input id="tim"></div><button class="dl-mo" id="h1"></button>
      <button class="dl-mo" id="h2"></button></div>`
    const cot = document.getElementById('cot')!
    cot.addEventListener('keydown', e => phimCotDon(e, cot))
    const bam = (id: string, key: string, them: KeyboardEventInit = {}) =>
      document.getElementById(id)!.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...them }))
    bam('tim', 'ArrowDown')
    expect(document.activeElement?.id).toBe('h1')
    bam('h1', 'ArrowDown')
    expect(document.activeElement?.id).toBe('h2')
    bam('h2', 'ArrowUp', { shiftKey: true })
    expect(document.activeElement?.id).toBe('h2')
    bam('h2', 'ArrowUp')
    bam('h1', 'ArrowUp')
    expect(document.activeElement?.id).toBe('tim')
  })
})

// ---------------------------------------------------------------------------------------------------- don.ts: Hoàn tác, nháp đơn đang sửa
function macDinh(dia_ban: string, dien_thoai = true): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-18', dia_chi_thon: [], dia_chi_mac_dinh: '',
    loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn']], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' },
    thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai, goi_y_to: '' }
}
const phien = (id: string): PhienDon => ({ id, rev: 1, anh: {}, cccd: { so: '', ho_ten: '', nguon: '' }, dang_mo: true, du: false, co_cccd: false,
  chua_doc: false })
const DA_LUU: MoDaLuu = { id: 'dl1', ma: 'AB 001', thon: 'Thôn 1', mau: 'dat_o', luu_luc: '18/11 09:00', phien: phien('p'.repeat(16)),
  form: { ho_ten: 'Trần Thị Lưu', thua: '5', to: '2', thoi_han: 'Lâu dài', nguon_goc: 'Nhà nước giao đất' } }
function may(md: MacDinh, daLuu: MoDaLuu = DA_LUU) {
  const moHoi: string[] = []
  let so = 0
  const goi = {
    get: <T,>(url: string, tham?: Record<string, string>) => Promise.resolve((url.includes('dien-thoai/phien') ? phien(tham?.id ?? '') : md) as unknown as T),
    post: <T,>(url: string, than?: unknown) => {
      if (url.includes('dien-thoai/phien')) {
        const id = (than as { id: string }).id || `moi${++so}`.padEnd(16, 'x')
        moHoi.push((than as { id: string }).id)
        return Promise.resolve(phien(id) as unknown as T)
      }
      if (url.includes('da-luu/mo')) return Promise.resolve(JSON.parse(JSON.stringify(daLuu)) as T)
      return Promise.resolve({ html: '', ten_file: '' } as unknown as T)
    },
  }
  return { goi, moHoi }
}
const xa = () => new Promise(r => setTimeout(r, 0))

describe('Hoàn tác khi bỏ đơn mới đang gõ (don.ts: chupBo / hoanTacBo)', () => {
  it('Đơn mới rồi Hoàn tác: form về như cũ, gắn lại đúng phiên đơn cũ (ảnh CCCD / chữ ký đi theo)', async () => {
    const m = may(macDinh('t/a'))
    const d = taoDon(m.goi)
    await d.napMacDinh(false)
    await xa()
    const cu = d.don.id
    d.f.ho_ten = 'Lê Văn Bỏ'
    d.f.cccd = '001'
    const b = d.chupBo()
    d.donMoi()
    await xa()
    expect([d.f.ho_ten, d.don.id === cu]).toEqual(['', false])
    d.hoanTacBo(b)
    await xa()
    expect([d.f.ho_ten, d.f.cccd, d.don.id, d.f.bang.length]).toEqual(['Lê Văn Bỏ', '001', cu, 10])
    expect(m.moHoi.at(-1)).toBe(cu)
  })

  it('bỏ để mở một đơn đã lưu rồi Hoàn tác: thôi sửa đơn đã lưu, form đơn mới về lại', async () => {
    const d = taoDon(may(macDinh('t/a')).goi)
    await d.napMacDinh(false)
    await xa()
    d.f.ho_ten = 'Đơn mới dở'
    const b = d.chupBo()
    expect(await d.moDaLuu('dl1')).toBe(true)
    expect([d.sua.value?.id, d.f.ho_ten]).toEqual(['dl1', 'Trần Thị Lưu'])
    d.hoanTacBo(b)
    expect([d.sua.value, d.f.ho_ten]).toEqual([null, 'Đơn mới dở'])
  })
})

describe('bản nháp đơn đã lưu đang sửa (don.ts: KHOA_NHAP_SUA)', () => {
  it('docNhapSua / ghiNhapSua / xoaNhapSua: đúng người, đúng địa bàn, đúng đơn, đúng bản gốc, còn hạn', () => {
    const b = { nguoi: '', dia_ban: 't/a', id: 'dl1', goc: 'g', form: { ho_ten: 'A' }, luc: 1000 }
    ghiNhapSua(b)
    expect(docNhapSua('', 't/a', 'dl1', 'g', 2000)).toEqual(b)
    expect(docNhapSua('', 't/b', 'dl1', 'g', 2000)).toBeNull()
    expect(docNhapSua('nguoi-khac@gmail.com', 't/a', 'dl1', 'g', 2000)).toBeNull()
    expect(docNhapSua('', 't/a', 'dl2', 'g', 2000)).toBeNull()
    expect(docNhapSua('', 't/a', 'dl1', 'g2', 2000)).toBeNull()             // đơn đã lưu lại / người khác sửa
    expect(docNhapSua('', 't/a', 'dl1', 'g', 1000 + NHAP_HAN_MS + 1)).toBeNull()
    xoaNhapSua()
    expect(docNhapSua('', 't/a', 'dl1', 'g', 2000)).toBeNull()
    localStorage.setItem(KHOA_NHAP_SUA, '{hỏng')
    expect(docNhapSua('', 't/a', 'dl1', 'g', 2000)).toBeNull()
  })

  it('sửa dở → luuNhap ghi nháp sửa (không đụng nháp đơn mới); F5 rồi mở lại đúng đơn → các ô về lại, báo; Thôi sửa → xóa', async () => {
    const d = taoDon(may(macDinh('t/a')).goi)
    await d.napMacDinh(false)
    await d.moDaLuu('dl1')
    d.luuNhap()                                                       // chưa sửa gì: không có nháp
    expect(localStorage.getItem(KHOA_NHAP_SUA)).toBeNull()
    d.f.ho_ten = 'Trần Thị Lưu Sửa'
    d.luuNhap()
    expect(docNhapSua('', 't/a', 'dl1', '18/11 09:00|')?.form.ho_ten).toBe('Trần Thị Lưu Sửa')
    expect(docNhap('', 't/a')).toBeNull()

    quenDonNho()                                                      // F5
    const bao: number[] = []
    const d2 = taoDon(may(macDinh('t/a')).goi, { baoNhapSua: luc => bao.push(luc) })
    await d2.napMacDinh(false)
    expect(d2.f.ho_ten).toBe('')                                      // form trống tới khi bấm lại đơn đó
    await d2.moDaLuu('dl1')
    expect([d2.f.ho_ten, d2.f.thua, bao.length, d2.daGo()]).toEqual(['Trần Thị Lưu Sửa', '5', 1, true])
    d2.donMoi()                                                       // Thôi sửa / lưu xong
    expect(localStorage.getItem(KHOA_NHAP_SUA)).toBeNull()
  })

  it('nháp của đơn khác hoặc đơn đã lưu đã đổi (giờ lưu khác): không áp, bỏ nháp', async () => {
    ghiNhapSua({ nguoi: '', dia_ban: 't/a', id: 'dl1', goc: '17/11 08:00|', form: { ho_ten: 'Cũ' }, luc: Date.now() })
    const d = taoDon(may(macDinh('t/a')).goi)
    await d.napMacDinh(false)
    await d.moDaLuu('dl1')
    expect(d.f.ho_ten).toBe('Trần Thị Lưu')
    expect(localStorage.getItem(KHOA_NHAP_SUA)).toBeNull()
  })
})

// ---------------------------------------------------------------------------------------------------------------------------- Tiếp nhận
const hs = (id: number, them: Partial<HoSoTt> = {}): HoSoTt => ({
  id, ngay: '2026-11-18', thon: 'T', ma: `M${id}`, can_kiem: false, ly_do_kiem: '', ma_nguon: '', trang_thai: 'cho_chuyen', ten_trang_thai: '',
  rev: 1, mo_lai: false, thieu: '', so_trang: { GCN: 2, GT: 2 }, trang: [], thiet_bi: { ten: '' }, gio: '', chuyen: null, ...them })

describe('phím tắt trang Tiếp nhận (trung-tam.ts)', () => {
  it('hoSoBen: trên / dưới, chưa chọn → hồ sơ đầu, hết danh sách → null', () => {
    const ds = [hs(1), hs(2), hs(3)]
    expect(hoSoBen(ds, 2, 1)?.id).toBe(3)
    expect(hoSoBen(ds, 2, -1)?.id).toBe(1)
    expect(hoSoBen(ds, 3, 1)).toBeNull()
    expect(hoSoBen(ds, null, 1)?.id).toBe(1)
    expect(hoSoBen([], null, 1)).toBeNull()
  })

  it('hoSoThieuMaKe: hồ sơ dưới còn thiếu mã / cần kiểm, hết thì vòng lên đầu; bỏ hồ sơ đã chuyển, đã hủy, chưa có trang GCN', () => {
    const ds = [hs(1, { ma: null }), hs(2), hs(3, { ma: null, trang_thai: 'da_chuyen' }), hs(4, { ma: null, so_trang: { GCN: 0, GT: 0 } }),
      hs(5, { muc: 'kiem', can_kiem: true }), hs(6, { ma: null, trang_thai: 'huy' })]
    expect(hoSoThieuMaKe(ds, 2)?.id).toBe(5)
    expect(hoSoThieuMaKe(ds, 5)?.id).toBe(1)                               // vòng lên đầu
    expect(hoSoThieuMaKe([hs(1), hs(2)], 1)).toBeNull()
    expect(hoSoThieuMaKe([hs(1, { ma: null })], 1)).toBeNull()             // chỉ còn chính nó
  })

  it('phimTiepNhan: ↑ ↓ ← → R / Shift + R khi không gõ trong ô, không có hộp thoại', () => {
    document.body.innerHTML = '<div id="nen"></div><input id="o"><div role="listbox"><span id="l"></span></div>'
    const t = (id: string) => document.getElementById(id)
    const p = (key: string, them: Partial<KeyboardEvent> = {}, id = 'nen') => phimTiepNhan({ ...phim(key), target: t(id), ...them })
    expect([p('ArrowUp'), p('ArrowDown'), p('ArrowLeft'), p('ArrowRight')]).toEqual(['tren', 'duoi', 'trang_truoc', 'trang_sau'])
    expect([p('r'), p('R', { shiftKey: true }), p('R')]).toEqual(['xoay_phai', 'xoay_trai', 'xoay_phai'])
    expect([p('r', {}, 'o'), p('ArrowDown', {}, 'l'), p('r', { ctrlKey: true }), p('ArrowDown', { shiftKey: true }), p('x')])
      .toEqual(['', '', '', '', ''])
    expect(phimTiepNhan({ ...phim('ArrowDown'), target: t('nen') }, true)).toBe('')
  })
})

// --------------------------------------------------------------------------------------------------------------------------------- Đổi tên
describe('ô Mã GCN của trang Đổi tên (doi_ten/nho-sua.ts)', () => {
  it('ghiNhoSua / docNhoSua: theo thư mục + kế hoạch nền, chỉ dòng còn trong bảng, bỏ khi hết ô sửa', () => {
    ghiNhoSua('D:/a', 'n1', { 'x.pdf': { ma: 'AB1' }, 'y.pdf': { doi: false }, 'z.pdf': { ma: 'Z' } })
    ghiNhoSua('D:/b', 'n1', { 'k.pdf': { ma: 'K' } })
    expect(docNhoSua('D:/a', 'n1', ['x.pdf', 'y.pdf'])).toEqual({ 'x.pdf': { ma: 'AB1' }, 'y.pdf': { doi: false } })
    expect(docNhoSua('D:/a', 'n2', ['x.pdf'])).toBeNull()                    // đã đọc thêm / đã đổi tên: kế hoạch nền khác
    expect(docNhoSua('D:/c', 'n1', ['x.pdf'])).toBeNull()
    ghiNhoSua('D:/a', 'n1', {})
    expect(docNhoSua('D:/a', 'n1', ['x.pdf'])).toBeNull()
    expect(docNhoSua('D:/b', 'n1', ['k.pdf'])).toEqual({ 'k.pdf': { ma: 'K' } })
    ghiNhoSua('D:/b', 'n1', {})
    expect(sessionStorage.getItem(KHOA_NHO_SUA)).toBeNull()
    sessionStorage.setItem(KHOA_NHO_SUA, '{hỏng')
    expect(docNhoSua('D:/a', 'n1', ['x.pdf'])).toBeNull()
  })

  it('oMaKe / phimOMa: Enter / ↓ ô mã dòng dưới, Shift + Enter / ↑ dòng trên, bỏ ô khóa, bôi đen chữ', () => {
    const a = { disabled: false }, b = { disabled: true }, c = { disabled: false }
    expect([oMaKe([a, b, c], a, 1), oMaKe([a, b, c], c, -1), oMaKe([a, b, c], c, 1), oMaKe([a, b, c], { disabled: false }, 1)])
      .toEqual([c, a, null, null])
    document.body.innerHTML = `<table><tr><td><div class="dt-o-ma"><input id="m1" value="AB1"></div></td></tr>
      <tr><td><div class="dt-o-ma"><input id="m2" disabled></div></td></tr><tr><td><div class="dt-o-ma"><input id="m3" value="CD3"></div></td></tr></table>`
    document.addEventListener('keydown', e => { phimOMa(e) })
    const bam = (id: string, key: string, them: KeyboardEventInit = {}) =>
      document.getElementById(id)!.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...them }))
    bam('m1', 'Enter')
    const o = document.activeElement as HTMLInputElement
    expect([o.id, o.selectionStart, o.selectionEnd]).toEqual(['m3', 0, 3])     // ô khóa (đã tách) bỏ qua
    bam('m3', 'Enter', { shiftKey: true })
    expect(document.activeElement?.id).toBe('m1')
    bam('m1', 'ArrowDown')
    expect(document.activeElement?.id).toBe('m3')
    bam('m3', 'Enter', { ctrlKey: true })                                      // Ctrl + Enter: mở hộp Đổi tên, không đổi ô
    expect(document.activeElement?.id).toBe('m3')
  })
})
