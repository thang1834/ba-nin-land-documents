// Hộp "Báo cáo Bước 5" của trang Rà soát OCR trên máy chủ trung tâm (BaoCaoTrungTam.vue) — 17/11/2026: ô "Báo cáo của" Phiên này / (cả xã),
// ô Kèm đơn ĐKĐĐ, bảng Phiên đưa vào báo cáo, ba ô số Đã kiểm / Chưa kiểm / Loại bỏ ở cả hai chế độ; bấm Xuất ở (cả xã) xếp việc gom.
// Ô Xuất kèm hồ sơ GCN/GT (như Bước 5 trên máy), cỡ ước lượng của gói theo Phạm vi, nút Hồ sơ tải gói bằng vé tải (12 giờ, tải tiếp được).
// Dựng thật bằng plugin Nuxt UI, máy chủ giả.
import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { trangThai } from '../src/api/trang-thai'
import { _datMoiTruong, type DiaBanTt } from '../src/api/trung-tam'
import { web } from '../src/api/web'
import BaoCaoTrungTam from '../src/components/ra_soat_ocr/BaoCaoTrungTam.vue'
import type { PhienGom } from '../src/components/ra_soat_ocr/bao-cao-tt'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const p = (id: number, ma: string, da: number, chua: number, loai: number, them: Partial<PhienGom> = {}): PhienGom =>
  ({ id, ma, loi: '', canh_bao: '', tong: da + chua + loai, da_kiem: da, chua_kiem: chua, loai_bo: loai, ho_so: 2, ho_so_chua_kiem_het: chua ? 1 : 0,
    da_ban_giao: 0, cho_ban_giao: 1, sua_sau_ban_giao: 0, ma_sua: [], ...them })
const MB = 1024 * 1024
const UOC = { 'chua-ban-giao': { so_tep: 3, co: 2 * MB }, 'tat-ca': { so_tep: 9, co: 7 * MB }, 'sua-sau-ban-giao': { so_tep: 0, co: 0 } }
const GOM = {
  thon: [{ ten: 'Thôn A', ocr: p(5, 'ocr_thon_a', 10, 2, 1, { ho_so_kem: UOC }), ddk: p(7, 'ddk_thon_a', 4, 0, 0, { ho_so_kem: UOC }) },
    { ten: 'Thôn B', ocr: p(6, 'ocr_thon_b', 20, 0, 3, { canh_bao: 'Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)' }), ddk: null },
    { ten: 'Thôn C', ocr: null, ddk: null }],
  bao_cao: [{ id: 2, ten: 'BaoCao_ThuThap_OCR_xa_p_17-11-2026_09h00.xlsx', tao_luc: '2026-11-17T09:00:00+07:00', so_dong: 30, so_ho_so: 12, chua_dat_chuan: 0,
    dat_kiem_cong_thuc: true, pham_vi: 'chua-ban-giao', ban_giao: null, cac_phien: ['ocr_thon_a', 'ocr_thon_b'] }],
}
const DS = [{ id: 4, ten: 'BaoCao_a.xlsx', tao_luc: '2026-11-17T10:00:00+07:00', so_dong: 3, so_ho_so: 2, chua_dat_chuan: 0, dat_kiem_cong_thuc: true,
  pham_vi: 'chua-ban-giao', ban_giao: null, cac_phien: [],
  ho_so_kem: { ten: 'BaoCao_a_ho_so.zip', cach: 'theo-ho-so', so_ho_so: 2, so_tep: 3, co: 2 * MB, thieu_tep: 1, ho_so_khong_tep: 0 } }]
const BG = { bang: 'ra_soat.xlsx', ho_so_kem: UOC, tong: { ho_so: 2, ho_so_chua_kiem_het: 1, da_ban_giao: 0, cho_ban_giao: 1, sua_sau_ban_giao: 0, ma_sua: [] },
  ho_so: [{ ma: 'HS1', so_dong: 3, da_kiem: 1, loai_bo: 1, chua_kiem: 1, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '' },
    { ma: 'HS2', so_dong: 2, da_kiem: 2, loai_bo: 0, chua_kiem: 0, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '' }] }

interface Goi { duong: string; method: string; than: unknown }
function datFetch(drive: unknown = { bat: false, bao_cao: {} }) {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    if (g.duong.endsWith('/ban-giao-drive')) return json(drive)
    if (g.duong.endsWith('/ve-tai')) return json({ duong: '/api/v1/tai-zip-ho-so/VE1', ten: 'BaoCao_a_ho_so.zip', co: 2 * MB, het_han_giay: 120 })
    if (g.method === 'POST') return json({ id: 9, loai: 'bao_cao', phien_ocr_id: null, khoa_trung: 'bao_cao:gom', trang_thai: 'xong', loi: null, thong_bao: null, ket_qua: { ten: 'x.xlsx' } }, 201)
    if (g.duong.endsWith('/bao-cao-gom')) return json(GOM)
    if (g.duong.includes('/viec')) return json([])
    if (g.duong.startsWith('/api/v1/dia-ban/3/ban-giao')) return json({ bao_cao: [], so_ho_so: 0 })
    if (g.duong.includes('/ban-giao')) return json(BG)
    if (g.duong === '/api/v1/phien-ocr/5/bao-cao') return json(DS)
    return json([])
  }, async () => PHIEN)
  return goi
}
// địa bàn đang chọn ở ô Địa bàn làm việc: chữ Thôn / TDP theo cấp (27/11/2026)
function datCap(cap: string) {
  web.dsDiaBan = [{ id: 3, ma: 'bac_ninh/x', ten_tinh: 'Bắc Ninh', ten_xa: 'X', cap_xa: cap } as DiaBanTt]
  trangThai.nguCanh = { dia_ban: 'bac_ninh/x', ten_tinh: 'Bắc Ninh', ten_xa: 'X', tdp: '', co_o_thon: true, co_o_dia_ban: true, tieu_de_tab: '' }
}
const oSo = () => Object.fromEntries([...document.body.querySelectorAll('.gtdd-o-so')].map(o =>
  [o.querySelector('.nhan')?.textContent?.trim(), o.querySelector('.gtdd-so-lieu')?.textContent?.trim()]))

describe('BaoCaoTrungTam — hộp Báo cáo Bước 5 trên máy chủ trung tâm', () => {
  it('Phiên này: ba ô số của bảng đang mở; (cả xã): chọn thôn, Kèm đơn ĐKĐĐ, phiên sẽ gom, số cộng các phiên, xếp việc gom', async () => {
    const goi = datFetch()
    datCap('Xã')
    // UTooltip cần TooltipProvider (trong ứng dụng do UApp cấp)
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(BaoCaoTrungTam, {
      open: true, diaBanId: 3, phienId: 5, phien: 'ocr_thon_a', bang: 'ra_soat.xlsx', chuaKiem: 1 })) })
    const w = mount(Vo, { global: { plugins: [ui], stubs: { RouterLink: true } }, attachTo: document.body })
    await flushPromises()
    const chu = () => document.body.textContent ?? ''
    expect(chu()).toContain('Báo cáo Bước 5 — ocr_thon_a')
    expect(chu()).toContain('Báo cáo của')
    expect(oSo()).toMatchObject({ 'Đã kiểm': '3', 'Chưa kiểm': '1', 'Loại bỏ': '1', 'Hồ sơ chưa kiểm hết': '1 / 2', 'Chờ bàn giao': '1' })
    expect(chu()).toContain('Còn 1 dòng chưa kiểm — chế độ Chỉ xuất khi mọi dòng đạt chuẩn sẽ dừng')
    expect(chu()).not.toContain('Thôn đưa vào báo cáo gom')
    expect(goi.some(g => g.duong.endsWith('/bao-cao-gom'))).toBe(false)             // chưa chọn (cả xã): không hỏi máy chủ phần gom

    const vm = w.findComponent(BaoCaoTrungTam).vm as unknown as { cua: string; kemDdk: boolean; thon: string[] }
    vm.cua = 'ca_xa'
    await flushPromises()
    expect(chu()).toContain('Báo cáo Bước 5 — (cả xã)')
    for (const cau of ['Thôn đưa vào báo cáo gom', 'Thôn chưa OCR xong (không có trong báo cáo): Thôn C', 'Kèm đơn ĐKĐĐ (chưa có GCN) của thôn chọn',
      '— Thôn A', 'Phiên đưa vào báo cáo', 'ocr_thon_a', 'ocr_thon_b', 'Báo cáo đã xuất (gom nhiều thôn)', 'BaoCao_ThuThap_OCR_xa_p_17-11-2026_09h00.xlsx',
      'Thôn B: Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)', 'Còn 2 dòng chưa kiểm (Thôn A 2)']) expect(chu()).toContain(cau)
    expect(chu()).not.toContain('ddk_thon_a')
    expect(chu()).not.toContain('Hồ sơ của bảng')
    // phường: tổ dân phố, không phải thôn
    datCap('Phường')
    await flushPromises()
    for (const cau of ['TDP đưa vào báo cáo gom', 'TDP chưa OCR xong (không có trong báo cáo): Thôn C', 'Kèm đơn ĐKĐĐ (chưa có GCN) của TDP chọn',
      'Báo cáo đã xuất (gom nhiều TDP)', 'Các TDP đã OCR xong', 'Báo cáo Bước 5 — (cả phường)']) expect(chu()).toContain(cau)
    expect(chu()).not.toContain('Thôn đưa vào báo cáo gom')
    datCap('Xã')
    await flushPromises()
    expect(oSo()).toMatchObject({ 'Đã kiểm': '30', 'Chưa kiểm': '2', 'Loại bỏ': '4', 'Hồ sơ chưa kiểm hết': '1 / 4' })
    vm.kemDdk = true
    await flushPromises()
    expect(chu()).toContain('ddk_thon_a')
    expect(oSo()).toMatchObject({ 'Đã kiểm': '34', 'Chưa kiểm': '2', 'Loại bỏ': '4' })
    expect(chu()).toContain('Kèm Thông báo kết quả đăng ký đất đai')                // có phiên đơn trong báo cáo gom
    // bấm Xuất: việc gom của địa bàn với các thôn chọn + kèm đơn
    const nut = [...document.body.querySelectorAll('button')].find(b => b.textContent?.includes('Xuất báo cáo'))!
    nut.click()
    await flushPromises()
    expect(goi.find(g => g.method === 'POST')).toEqual({ duong: '/api/v1/dia-ban/3/bao-cao-gom', method: 'POST',
      than: { thon: ['Thôn A', 'Thôn B'], kem_ddk: true, tach_chua_dat: false, pham_vi: 'chua-ban-giao' } })
    // bỏ hết thôn: không còn gì để gom, nút Xuất khóa
    vm.thon = []
    await flushPromises()
    expect(chu()).not.toContain('Phiên đưa vào báo cáo')
    expect([...document.body.querySelectorAll('button')].find(b => b.textContent?.includes('Xuất báo cáo'))!.disabled).toBe(true)
    w.unmount()
    web.dsDiaBan = []
    trangThai.nguCanh = null
  })

  it('Xuất kèm hồ sơ GCN/GT: ô như bản trên máy ở cả hai chế độ, cỡ ước lượng theo Phạm vi, việc mang xuat_ho_so, nút Hồ sơ tải bằng vé', async () => {
    const goi = datFetch()
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(BaoCaoTrungTam, {
      open: true, diaBanId: 3, phienId: 5, phien: 'ocr_thon_a', bang: 'ra_soat.xlsx', chuaKiem: 0 })) })
    const w = mount(Vo, { global: { plugins: [ui], stubs: { RouterLink: true } }, attachTo: document.body })
    await flushPromises()
    const chu = () => document.body.textContent ?? ''
    const vm = w.findComponent(BaoCaoTrungTam).vm as unknown as { cua: string; kemDdk: boolean; xuatHoSo: string; phamVi: string }
    expect(chu()).toContain('Xuất kèm hồ sơ GCN/GT')
    expect(chu()).not.toContain('Gói hồ sơ ước khoảng')                           // mặc định Không xuất: không báo cỡ
    vm.xuatHoSo = 'theo-ho-so'
    await flushPromises()
    expect(chu()).toContain('Gói hồ sơ ước khoảng 2 MB (3 tệp GCN / GT)')
    vm.phamVi = 'sua-sau-ban-giao'
    await flushPromises()
    expect(chu()).toContain('Chưa có tệp GCN / GT nào để kèm')
    vm.phamVi = 'tat-ca'
    await flushPromises()
    expect(chu()).toContain('Gói hồ sơ ước khoảng 7 MB (9 tệp')
    ;[...document.body.querySelectorAll('button')].find(b => b.textContent?.includes('Xuất báo cáo'))!.click()
    await flushPromises()
    expect(goi.find(g => g.method === 'POST')).toEqual({ duong: '/api/v1/phien-ocr/5/bao-cao', method: 'POST',
      than: { bang: 'ra_soat.xlsx', tach_chua_dat: false, pham_vi: 'tat-ca', xuat_ho_so: 'theo-ho-so' } })
    // báo cáo có gói: nút Hồ sơ cạnh nút Tải về (kèm cỡ), nhãn cảnh báo khi gói thiếu tệp; bấm → xin vé rồi mở liên kết của vé
    expect(chu()).toContain('gói hồ sơ: thiếu 1 tệp')
    const nut = document.body.querySelector<HTMLButtonElement>('button[aria-label="Tải gói hồ sơ GCN/GT của BaoCao_a.xlsx"]')!
    expect(nut.textContent).toContain('Hồ sơ (2 MB)')
    const bam: string[] = []
    const goc = HTMLAnchorElement.prototype.click
    HTMLAnchorElement.prototype.click = function () { bam.push(`${this.href}|${this.download}`) }
    try {
      nut.click()
      await flushPromises()
    } finally {
      HTMLAnchorElement.prototype.click = goc
    }
    expect(goi.some(g => g.method === 'POST' && g.duong === '/api/v1/bao-cao/4/ho-so/ve-tai')).toBe(true)
    expect(bam).toEqual(['https://may-chu.example/api/v1/tai-zip-ho-so/VE1|BaoCao_a_ho_so.zip'])
    // (cả xã): vẫn ô đó; cỡ cộng các phiên sẽ gom (phiên máy chủ chưa trả số thì bỏ qua)
    vm.cua = 'ca_xa'
    await flushPromises()
    expect(chu()).toContain('Xuất kèm hồ sơ GCN/GT')
    expect(chu()).toContain('Gói hồ sơ ước khoảng 7 MB (9 tệp')
    vm.kemDdk = true
    await flushPromises()
    expect(chu()).toContain('Gói hồ sơ ước khoảng 14 MB (18 tệp')
    w.unmount()
  })

  it('bàn giao tự động lên Drive: báo cáo đã lên có nút Drive mở thư mục; đang chép có nhãn số tệp; máy chủ không nối Drive thì không hiện', async () => {
    const thu_muc = 'https://drive.google.com/drive/folders/TM1'
    const dung = async (drive: unknown) => {
      datFetch(drive)
      const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(BaoCaoTrungTam, {
        open: true, diaBanId: 3, phienId: 5, phien: 'ocr_thon_a', bang: 'ra_soat.xlsx', chuaKiem: 0 })) })
      const w = mount(Vo, { global: { plugins: [ui], stubs: { RouterLink: true } }, attachTo: document.body })
      await flushPromises()
      return w
    }
    const nutDrive = () => document.body.querySelector<HTMLAnchorElement>('a[aria-label="Mở thư mục bàn giao của BaoCao_a.xlsx trên Drive"]')
    let w = await dung({ bat: true, bao_cao: { 4: { trang_thai: 'xong', url: thu_muc, so_tep: 5, tong: 6, so_thieu: 1, loi: '' } } })
    expect([nutDrive()?.href, nutDrive()?.target]).toEqual([thu_muc, '_blank'])
    expect(document.body.textContent).toContain('Drive: thiếu 1 tệp')
    w.unmount()
    w = await dung({ bat: true, bao_cao: { 4: { trang_thai: 'cho', url: thu_muc, so_tep: 2, tong: 6, so_thieu: 0, loi: '' } } })
    expect(nutDrive()).toBeNull()
    expect(document.body.textContent).toContain('Đang lên Drive 2/6')
    w.unmount()
    w = await dung({ bat: false, bao_cao: { 4: { trang_thai: 'cho', url: null, so_tep: null, tong: null, so_thieu: 0, loi: '' } } })
    expect(document.body.textContent).not.toContain('Drive')
    w.unmount()
  })
})
