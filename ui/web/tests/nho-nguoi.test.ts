// Dữ liệu hồ sơ còn lại trong trình duyệt gắn người đăng nhập (components/chung/nho-nguoi.ts, 28/11/2026 — kế hoạch cải thiện BM-12 và
// phần còn lại của CN-9; nháp Rà soát OCR: ra-soat-nhap-nho.test.ts): đệm ô chưa lưu của Sổ theo dõi (dem-nho.ts), nháp trang Nhập đơn
// (don.ts) — bản của người khác không bao giờ được nạp, hạn 24 giờ, dọn khi đăng xuất / hết phiên 401, trang còn mở không ghi lại; tùy
// chọn giao diện để nguyên. Vòng hỏi theo nhịp (tripod, máy thợ của tôi) không tự thử lại. Dữ liệu giả.
import { defineComponent } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { xoaNgoaiTuyen } from '../src/api/ngoai-tuyen'
import { _datMoiTruong, trungTam } from '../src/api/trung-tam'
import { datPhienWeb } from '../src/api/web'
import { docDemNho, ghiDemNho, khoaDemNho } from '../src/components/chung/dem-nho'
import { datO, type DemSua } from '../src/components/chung/dem-sua'
import { donNhoNguoi, khoaGhiNho, moGhiNho, NHO_NGUOI_HAN_MS } from '../src/components/chung/nho-nguoi'
import { KHOA_NHO_SUA } from '../src/components/doi_ten/nho-sua'
import { NHIP_MAY_THO_MS, useMayThoCuaToi } from '../src/components/may_tho/may-tho-cua-toi'
import {
  docNhap, docNhapSua, ghiNhap, ghiNhapSua, KHOA_NHAP, KHOA_NHAP_SUA, quenDonNho, taoDon, type MacDinh, type PhienDon,
} from '../src/components/nhap_don/don'
import { KHOA_NHAP_NHO } from '../src/components/ra_soat_ocr/nhap-nho'
import { docTripodTt } from '../src/components/tiep_nhan/trung-tam'

const A = 'a@gmail.com', B = 'b@gmail.com'
const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); quenDonNho(); moGhiNho() })
afterEach(() => { vi.useRealTimers(); _datMoiTruong((...a) => fetch(...a), null) })

describe('đệm ô chưa lưu của Sổ theo dõi (dem-nho.ts)', () => {
  const NC = 'tt:1'
  function dem(): Record<string, DemSua> {
    const d: DemSua = {}
    datO(d, '1_1', { 'Mã tờ-thửa': '1_1', 'Tên chủ': 'Nguyễn Văn Cũ' }, 'Tên chủ', 'Nguyễn Văn Mới')
    return { 'PHÂN LOẠI': d }
  }

  it('đúng người + địa bàn thì đọc lại được (tải lại trang vẫn còn); người khác / địa bàn khác thì không; hết ô thì xóa khóa', () => {
    expect(ghiDemNho(A, NC, dem(), 1000)).toBe(true)
    expect(localStorage.length).toBe(0)                                   // chỉ sessionStorage của thẻ
    expect(docDemNho(A, NC, 2000)).toEqual(dem())
    expect(docDemNho(B, NC, 2000)).toEqual({})
    expect(docDemNho(A, 'tt:2', 2000)).toEqual({})
    expect(ghiDemNho(A, NC, { 'PHÂN LOẠI': {} }, 3000)).toBe(true)
    expect(sessionStorage.getItem(khoaDemNho(NC))).toBeNull()
  })

  it('quá 24 giờ (hoặc đồng hồ lùi), bản hỏng, bản khuôn cũ không có người: không nạp', () => {
    ghiDemNho(A, NC, dem(), 1000)
    expect(docDemNho(A, NC, 1000 + NHO_NGUOI_HAN_MS)).toEqual(dem())
    expect(docDemNho(A, NC, 1001 + NHO_NGUOI_HAN_MS)).toEqual({})
    expect(docDemNho(A, NC, 999)).toEqual({})
    sessionStorage.setItem(khoaDemNho(NC), '{hỏng')
    expect(docDemNho(A, NC)).toEqual({})
    sessionStorage.setItem(khoaDemNho(NC), JSON.stringify(dem()))          // khuôn trước 28/11/2026: thẳng đệm các sheet
    expect(docDemNho(A, NC)).toEqual({})
    expect(docDemNho('', NC)).toEqual({})
  })

  it('đăng xuất / hết phiên 401 (datPhienWeb(null)) và đăng xuất trong app (xoaNgoaiTuyen): bỏ đệm của mọi địa bàn, trang còn mở không ghi lại', async () => {
    ghiDemNho(A, NC, dem())
    ghiDemNho(A, 'tt:2', dem())
    datPhienWeb('p-1', A)
    expect(docDemNho(A, NC)).toEqual(dem())                                // đăng nhập không đụng
    datPhienWeb(null)
    expect([sessionStorage.getItem(khoaDemNho(NC)), sessionStorage.getItem(khoaDemNho('tt:2'))]).toEqual([null, null])
    expect(ghiDemNho(A, NC, dem())).toBe(false)
    expect(sessionStorage.getItem(khoaDemNho(NC))).toBeNull()
    moGhiNho()                                                             // trang được dựng lại (đã đăng nhập)
    expect(ghiDemNho(A, NC, dem())).toBe(true)
    await xoaNgoaiTuyen()
    expect(sessionStorage.getItem(khoaDemNho(NC))).toBeNull()
    expect(khoaGhiNho()).toBe(true)
  })

  it('lời gọi máy chủ trả 401 giữa chừng: đệm bị bỏ', async () => {
    ghiDemNho(A, NC, dem())
    _datMoiTruong(async () => json({ loi: 'Hết phiên', ma: 'het_phien' }, 401), async () => PHIEN)
    await expect(trungTam.get('/api/v1/dia-ban/1/so')).rejects.toMatchObject({ status: 401 })
    expect(sessionStorage.getItem(khoaDemNho(NC))).toBeNull()
  })
})

describe('đăng xuất dọn đúng các bản nhớ mang dữ liệu hồ sơ, để nguyên tùy chọn giao diện', () => {
  it('bỏ nháp Rà soát OCR, đệm Sổ theo dõi, ô mã GCN đã sửa, nháp Nhập đơn; giữ bộ lọc, độ rộng cột, công tắc, địa bàn mở lần trước', () => {
    const bo = { the: [KHOA_NHAP_NHO, khoaDemNho('tt:7'), KHOA_NHO_SUA], may: [KHOA_NHAP, KHOA_NHAP_SUA] }
    const giu = { the: ['gtdd_so_loc', 'gtdd_bang:quan_tri_to', 'gtdd_ban_do_trang', 'gtdd_chay_buoc_ocr', 'gtdd_viewer:p1/ra_soat.xlsx'],
      may: ['gtdd_so_cot', 'gtdd_rs_che_do', 'gtdd_nd_trai_pt', 'gtdd_nd_nhap_khac', 'gtdd_ban_do', 'banin_web_dia_ban', 'banin_web_thiet_bi'] }
    for (const k of [...bo.the, ...giu.the]) sessionStorage.setItem(k, '{}')
    for (const k of [...bo.may, ...giu.may]) localStorage.setItem(k, '{}')
    donNhoNguoi()
    expect(bo.the.map(k => sessionStorage.getItem(k))).toEqual(bo.the.map(() => null))
    expect(bo.may.map(k => localStorage.getItem(k))).toEqual(bo.may.map(() => null))
    expect(giu.the.map(k => sessionStorage.getItem(k))).toEqual(giu.the.map(() => '{}'))
    expect(giu.may.map(k => localStorage.getItem(k))).toEqual(giu.may.map(() => '{}'))
  })
})

// ------------------------------------------------------------------------------------------------ nháp trang Nhập đơn
function macDinh(dia_ban: string): MacDinh {
  return { dia_ban, mau: [{ ma: 'dat_o', nhan: 'Đất ở' }], hom_nay: '2026-11-28', dia_chi_thon: [], dia_chi_mac_dinh: '',
    loai_dat: { dat_o: [['ONT', 'Đất ở nông thôn']], nn1: [], nnN: [] }, loai_dat_mac_dinh: { dat_o: 'ONT', nn1: '', nnN: '' },
    thoi_han: [], nguon_goc: [], giay_to_mac_dinh: ['CCCD', '', ''], dien_thoai: true, goi_y_to: '' }
}
/** Máy chủ giả: mặc định của địa bàn t/a; mở phiên đơn trả đúng id được hỏi (id trống → phiên mới), ghi lại id đã hỏi. */
function may() {
  const moHoi: string[] = []
  let so = 0
  const phien = (id: string): PhienDon => ({ id, rev: 0, anh: {}, cccd: { so: '', ho_ten: '', nguon: '' }, dang_mo: true, du: false, co_cccd: false, chua_doc: false })
  const goi = {
    get: <T,>(url: string) => Promise.resolve((url.includes('dien-thoai/phien') ? phien('') : macDinh('t/a')) as unknown as T),
    post: <T,>(url: string, than?: unknown) => {
      if (!url.includes('dien-thoai/phien')) return Promise.resolve({ html: '', ten_file: '' } as unknown as T)
      const id = String((than as { id?: string })?.id ?? '')
      moHoi.push(id)
      return Promise.resolve(phien(id || `moi-${++so}`.padEnd(16, 'x')) as unknown as T)
    },
  }
  return { goi, moHoi }
}
const xa = () => new Promise(r => setTimeout(r, 0))

describe('nháp trang Nhập đơn (don.ts) theo người đăng nhập', () => {
  it('nháp đơn mới / nháp sửa: đúng người thì đọc lại được (còn qua đóng mở trình duyệt — localStorage), người khác và nháp khuôn cũ thì không', () => {
    ghiNhap({ nguoi: A, dia_ban: 't/a', form: { ho_ten: 'Trần Văn Nháp', cccd: '001' }, don_id: 'x', luc: 1000 })
    ghiNhapSua({ nguoi: A, dia_ban: 't/a', id: 'dl1', goc: 'g', form: { ho_ten: 'Sửa dở' }, luc: 1000 })
    expect(sessionStorage.length).toBe(0)
    expect(docNhap(A, 't/a', 2000)?.form.ho_ten).toBe('Trần Văn Nháp')
    expect(docNhap(B, 't/a', 2000)).toBeNull()
    expect(docNhapSua(A, 't/a', 'dl1', 'g', 2000)?.form.ho_ten).toBe('Sửa dở')
    expect(docNhapSua(B, 't/a', 'dl1', 'g', 2000)).toBeNull()
    localStorage.setItem(KHOA_NHAP, JSON.stringify({ dia_ban: 't/a', form: { ho_ten: 'Khuôn cũ' }, don_id: '', luc: 1000 }))
    expect(docNhap(A, 't/a', 2000)).toBeNull()
    expect(docNhap('', 't/a', 2000)).toBeNull()
  })

  it('người A gõ dở rồi rời máy không đăng xuất, người B mở trang: form trống, không gắn lại đơn đang mở của A; A quay lại vẫn còn nháp', async () => {
    const a = taoDon(may().goi, { nguoi: () => A })
    await a.napMacDinh(false)
    await xa()
    a.f.ho_ten = 'Nguyễn Văn Nháp'
    a.f.cccd = '001099000001'
    a.luuNhap()
    const donA = a.don.id
    expect(docNhap(A, 't/a')?.don_id).toBe(donA)

    // cùng thẻ, trang không tải lại (module còn nhớ đơn đang mở của A)
    const mb = may()
    const baoB: number[] = []
    const b = taoDon(mb.goi, { nguoi: () => B, baoNhap: luc => baoB.push(luc) })
    await b.napMacDinh(false)
    await xa()
    expect([b.f.ho_ten, b.f.cccd, baoB.length]).toEqual(['', '', 0])
    expect(mb.moHoi).toEqual([''])                                        // B mở đơn mới, không hỏi lại đơn của A

    quenDonNho()                                                          // A mở lại trình duyệt
    const ma2 = may()
    const a2 = taoDon(ma2.goi, { nguoi: () => A })
    await a2.napMacDinh(false)
    await xa()
    expect([a2.f.ho_ten, a2.f.cccd]).toEqual(['Nguyễn Văn Nháp', '001099000001'])
    expect(ma2.moHoi).toEqual([donA])
  })

  it('đăng xuất / hết phiên 401: bỏ cả hai nháp; trang Nhập đơn còn mở ghi nốt lúc bị gỡ cũng không viết lại', async () => {
    const d = taoDon(may().goi, { nguoi: () => A })
    await d.napMacDinh(false)
    await xa()
    d.f.ho_ten = 'Nguyễn Văn Nháp'
    d.luuNhap()
    ghiNhapSua({ nguoi: A, dia_ban: 't/a', id: 'dl1', goc: 'g', form: { ho_ten: 'Sửa dở' }, luc: Date.now() })
    _datMoiTruong(async () => json({ loi: 'Hết phiên', ma: 'het_phien' }, 401), async () => PHIEN)
    await expect(trungTam.get('/api/v1/dia-ban/1/don')).rejects.toMatchObject({ status: 401 })
    expect([localStorage.getItem(KHOA_NHAP), localStorage.getItem(KHOA_NHAP_SUA)]).toEqual([null, null])
    d.luuNhap()                                                           // onBeforeUnmount của trang
    expect(localStorage.getItem(KHOA_NHAP)).toBeNull()

    const d2 = taoDon(may().goi, { nguoi: () => A })                      // đăng nhập lại, trang được dựng lại: ghi nháp như thường
    await d2.napMacDinh(false)
    await xa()
    expect(d2.f.ho_ten).toBe('')
    d2.f.ho_ten = 'Đơn sau'
    d2.luuNhap()
    expect(docNhap(A, 't/a')?.form.ho_ten).toBe('Đơn sau')
  })

  it('lượt ghi có giãn (nháp Nhập đơn 600 ms, đệm Sổ theo dõi) bắn sau lúc dọn: không ghi lại; nháp mang người lúc dựng trang', async () => {
    let dang = A
    const d = taoDon(may().goi, { nguoi: () => dang })
    await d.napMacDinh(false)
    await xa()
    vi.useFakeTimers()
    d.f.ho_ten = 'Nguyễn Văn Nháp'
    setTimeout(d.luuNhap, 600)                                            // nhap_don.vue: hẹn ghi sau mỗi lần form đổi
    const dem: Record<string, DemSua> = { 'PHÂN LOẠI': {} }
    datO(dem['PHÂN LOẠI']!, '1_1', { 'Mã tờ-thửa': '1_1', 'Tên chủ': 'Cũ' }, 'Tên chủ', 'Mới')
    setTimeout(() => ghiDemNho(A, 'tt:1', dem), 600)
    datPhienWeb(null)                                                     // đăng xuất / 401 trước khi hai lượt ghi bắn
    await vi.advanceTimersByTimeAsync(600)
    expect([localStorage.getItem(KHOA_NHAP), sessionStorage.getItem(khoaDemNho('tt:1'))]).toEqual([null, null])

    moGhiNho()                                                            // người khác đăng nhập, trang mới được dựng
    dang = B
    setTimeout(d.luuNhap, 600)                                            // lượt ghi muộn của trang cũ vẫn mang người A
    await vi.advanceTimersByTimeAsync(600)
    expect(docNhap(B, 't/a')).toBeNull()
    expect(docNhap(A, 't/a')?.form.ho_ten).toBe('Nguyễn Văn Nháp')
  })
})

// ------------------------------------------------------------------------------------------------ vòng hỏi theo nhịp không tự thử lại
describe('vòng hỏi theo nhịp: lượt hỏi kế là lần thử lại', () => {
  /** Máy chủ bận (503) với mọi lời gọi; đếm số lần gọi theo đường dẫn. */
  function mayChuBan() {
    const goi: string[] = []
    _datMoiTruong(async url => {
      goi.push(new URL(String(url)).pathname)
      return json({ loi: 'Máy chủ đang quá tải.', ma: 'qua_tai' }, 503)
    }, async () => PHIEN)
    return goi
  }

  it('trạng thái điện thoại tripod (Tiếp nhận, Nhập đơn — 4 giây một lần): máy chủ bận thì một lời gọi mỗi lượt', async () => {
    const goi = mayChuBan()
    await expect(docTripodTt(5)).rejects.toMatchObject({ status: 503 })
    expect(goi).toEqual(['/api/v1/dia-ban/5/tripod'])
    await expect(trungTam.get('/api/v1/dia-ban/5/tripod')).rejects.toMatchObject({ status: 503 })    // lời gọi thường: thử lại 3 lần
    expect(goi.length).toBe(5)
  })

  it('máy thợ của tôi: lần đọc đầu được thử lại, các lượt theo nhịp thì không', async () => {
    vi.useFakeTimers()
    const goi = mayChuBan()
    const w = mount(defineComponent({ setup() { useMayThoCuaToi(); return () => null } }))
    await flushPromises()
    expect(goi.length).toBe(4)                                            // lần đầu + 3 lần thử lại
    await vi.advanceTimersByTimeAsync(NHIP_MAY_THO_MS)
    expect(goi.length).toBe(5)
    await vi.advanceTimersByTimeAsync(NHIP_MAY_THO_MS)
    expect(goi.length).toBe(6)
    w.unmount()
  })
})
