// Hộp "Báo cáo Bước 5" của trang Rà soát OCR trên máy chủ trung tâm (BaoCaoTrungTam.vue) — 17/11/2026: ô "Báo cáo của" Phiên này / (cả xã),
// ô Kèm đơn ĐKĐĐ, bảng Phiên đưa vào báo cáo, ba ô số Đã kiểm / Chưa kiểm / Loại bỏ ở cả hai chế độ; bấm Xuất ở (cả xã) xếp việc gom.
// Dựng thật bằng plugin Nuxt UI, máy chủ giả.
import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { _datMoiTruong } from '../src/api/trung-tam'
import BaoCaoTrungTam from '../src/components/ra_soat_ocr/BaoCaoTrungTam.vue'
import type { PhienGom } from '../src/components/ra_soat_ocr/bao-cao-tt'

const PHIEN = { may_chu: 'https://may-chu.example', phien: 'chuoi-phien', ban: '100' }
const json = (than: unknown, status = 200) => new Response(JSON.stringify(than), { status, headers: { 'Content-Type': 'application/json' } })
const p = (id: number, ma: string, da: number, chua: number, loai: number, them: Partial<PhienGom> = {}): PhienGom =>
  ({ id, ma, loi: '', canh_bao: '', tong: da + chua + loai, da_kiem: da, chua_kiem: chua, loai_bo: loai, ho_so: 2, ho_so_chua_kiem_het: chua ? 1 : 0,
    da_ban_giao: 0, cho_ban_giao: 1, sua_sau_ban_giao: 0, ma_sua: [], ...them })
const GOM = {
  thon: [{ ten: 'Thôn A', ocr: p(5, 'ocr_thon_a', 10, 2, 1), ddk: p(7, 'ddk_thon_a', 4, 0, 0) },
    { ten: 'Thôn B', ocr: p(6, 'ocr_thon_b', 20, 0, 3, { canh_bao: 'Máy thợ đang OCR lại toàn bộ phiên này (Ép chạy lại)' }), ddk: null },
    { ten: 'Thôn C', ocr: null, ddk: null }],
  bao_cao: [{ id: 2, ten: 'BaoCao_ThuThap_OCR_xa_p_17-11-2026_09h00.xlsx', tao_luc: '2026-11-17T09:00:00+07:00', so_dong: 30, so_ho_so: 12, chua_dat_chuan: 0,
    dat_kiem_cong_thuc: true, pham_vi: 'chua-ban-giao', ban_giao: null, cac_phien: ['ocr_thon_a', 'ocr_thon_b'] }],
}
const BG = { bang: 'ra_soat.xlsx', tong: { ho_so: 2, ho_so_chua_kiem_het: 1, da_ban_giao: 0, cho_ban_giao: 1, sua_sau_ban_giao: 0, ma_sua: [] },
  ho_so: [{ ma: 'HS1', so_dong: 3, da_kiem: 1, loai_bo: 1, chua_kiem: 1, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '' },
    { ma: 'HS2', so_dong: 2, da_kiem: 2, loai_bo: 0, chua_kiem: 0, tinh_trang: 'cho_ban_giao', bao_cao: '', ngay: '', ghi_chu: '' }] }

interface Goi { duong: string; method: string; than: unknown }
function datFetch() {
  const goi: Goi[] = []
  _datMoiTruong(async (url, init) => {
    const g = { duong: String(url).replace(PHIEN.may_chu, ''), method: init?.method ?? 'GET', than: init?.body ? JSON.parse(String(init.body)) : undefined }
    goi.push(g)
    if (g.method === 'POST') return json({ id: 9, loai: 'bao_cao', phien_ocr_id: null, khoa_trung: 'bao_cao:gom', trang_thai: 'xong', loi: null, thong_bao: null, ket_qua: { ten: 'x.xlsx' } }, 201)
    if (g.duong.endsWith('/bao-cao-gom')) return json(GOM)
    if (g.duong.includes('/viec')) return json([])
    if (g.duong.startsWith('/api/v1/dia-ban/3/ban-giao')) return json({ bao_cao: [], so_ho_so: 0 })
    if (g.duong.includes('/ban-giao')) return json(BG)
    return json([])
  }, async () => PHIEN)
  return goi
}
const oSo = () => Object.fromEntries([...document.body.querySelectorAll('.gtdd-o-so')].map(o =>
  [o.querySelector('.nhan')?.textContent?.trim(), o.querySelector('.gtdd-so-lieu')?.textContent?.trim()]))

describe('BaoCaoTrungTam — hộp Báo cáo Bước 5 trên máy chủ trung tâm', () => {
  it('Phiên này: ba ô số của bảng đang mở; (cả xã): chọn thôn, Kèm đơn ĐKĐĐ, phiên sẽ gom, số cộng các phiên, xếp việc gom', async () => {
    const goi = datFetch()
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
  })
})
