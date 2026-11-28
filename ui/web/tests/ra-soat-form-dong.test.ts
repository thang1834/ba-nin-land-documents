// Form Rà soát OCR (FormDong.vue) sang component Nuxt UI 4.13 (28/11/2026): kiểm HÀNH VI — bấm, phím, giá trị phát ra — không kiểm tên thẻ HTML.
// Dữ liệu giả.
import { describe, expect, it } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import { h, reactive } from 'vue'
import { TooltipProvider } from 'reka-ui'
import ui from '@nuxt/ui/vue-plugin'
import FormDong from '../src/components/ra_soat_ocr/FormDong.vue'
import { CHUA, DA, LOAI, type DongRs, type NhapForm } from '../src/components/ra_soat_ocr/ra-soat'

const DONG = { _id: '1', _ma_ho_so: 'HS1', _trang_thai: CHUA, _ghi_chu_kiem: '', _phan_loai: '', _issues: [], _yellow: [], muc: '',
  la_dong_don: false, ly_do_khong_xoa: '' } as DongRs

function dung(nhap: NhapForm, dong: DongRs = DONG) {
  return mount({ render: () => h(TooltipProvider, null, () => h(FormDong, {
    nhap, 'onUpdate:nhap': (v: NhapForm) => Object.assign(nhap, v), dong, dang: false, xungDot: [],
    boCuc: [[['D', 'J', 'K'], [1, 1, 1]], [['T', 'C'], [1, 1]]], tenCot: { D: 'Ngày cấp', J: 'Ngày sinh', K: 'Giới tính', T: 'Số tờ', C: 'Mã' },
    goiY: { loai_dat: [], dia_chi: [], co_dinh: {} },
  })) }, { global: { plugins: [ui] }, attachTo: document.body })
}
const nut = (w: VueWrapper, chu: string) => w.findAll('button').find(b => b.text().trim() === chu)!
/** Ô của một cột: khối `.o` có nhãn bắt đầu bằng chữ cột. */
const oCot = (w: VueWrapper, cot: string) => w.findAll('.o').find(x => x.text().startsWith(`${cot} ·`))!

describe('FormDong — ô nhập, nút chọn, phím', () => {
  it('gõ vào ô chữ cập nhật form; Enter = Lưu, Ctrl+Enter không Lưu từ ô', async () => {
    const nhap: NhapForm = reactive({ o: { T: '' }, tt: CHUA, gc: '' })
    const w = dung(nhap)
    const f = w.findComponent(FormDong)
    const vao = w.get('input[placeholder="Ghi chú người kiểm"]')
    await vao.setValue('đã đối chiếu')
    expect(nhap.gc).toBe('đã đối chiếu')
    await vao.trigger('keydown', { key: 'Enter' })
    expect(f.emitted('luu')).toEqual([['luu']])
    await vao.trigger('keydown', { key: 'Enter', ctrlKey: true })
    expect(f.emitted('luu')).toHaveLength(1)
    const t = oCot(w, 'T').get('input')
    await t.setValue('12')
    expect(nhap.o.T).toBe('12')
    w.unmount()
  })

  it('đưa tiêu điểm vào ô phát tieu-diem(cột) của ô đó', async () => {
    const nhap: NhapForm = reactive({ o: { T: '' }, tt: CHUA, gc: '' })
    const w = dung(nhap)
    const f = w.findComponent(FormDong)
    await oCot(w, 'T').get('input').trigger('focusin')
    expect(f.emitted('tieu-diem')).toEqual([['T']])
    w.unmount()
  })

  it('Nam / Nữ: chọn, chuyển, bấm lại thì bỏ chọn (về rỗng = giữ giá trị cũ khi Lưu)', async () => {
    const nhap: NhapForm = reactive({ o: { K: '' }, tt: CHUA, gc: '' })
    const w = dung(nhap)
    await nut(w, 'Nam').trigger('click')
    expect(nhap.o.K).toBe('Nam')
    await nut(w, 'Nữ').trigger('click')
    expect(nhap.o.K).toBe('Nữ')
    await nut(w, 'Nữ').trigger('click')
    expect(nhap.o.K).toBe('')
    w.unmount()
  })

  it('Trạng thái: bấm đổi giá trị; bấm lại nút đang chọn KHÔNG bỏ chọn', async () => {
    const nhap: NhapForm = reactive({ o: {}, tt: CHUA, gc: '' })
    const w = dung(nhap)
    await nut(w, DA).trigger('click')
    expect(nhap.tt).toBe(DA)
    await nut(w, DA).trigger('click')
    expect(nhap.tt).toBe(DA)
    await nut(w, LOAI).trigger('click')
    expect(nhap.tt).toBe(LOAI)
    await nut(w, CHUA).trigger('click')
    expect(nhap.tt).toBe(CHUA)
    w.unmount()
  })

  it('ô J: dán ngày kiểu khác thành dd/mm/yyyy ngay; dán chữ thường thì để trình duyệt xử lý', async () => {
    const nhap: NhapForm = reactive({ o: { J: '' }, tt: CHUA, gc: '' })
    const w = dung(nhap)
    const vao = w.get('input[placeholder="dd/mm/yyyy hoặc năm"]')
    const dan = (chu: string) => {
      const e = new Event('paste', { bubbles: true, cancelable: true }) as Event & { clipboardData: unknown }
      e.clipboardData = { getData: () => chu }
      vao.element.dispatchEvent(e)
      return e.defaultPrevented
    }
    expect(dan('15-3-1965')).toBe(true)
    expect(nhap.o.J).toBe('15/03/1965')
    expect(dan('khoảng 1965')).toBe(false)
    w.unmount()
  })

  it('dòng đơn: ô C khóa, hiện giá trị tự tính; ba nút Lưu / Lưu và sang dòng kế / Thêm dòng chép phát đúng kiểu', async () => {
    const nhap: NhapForm = reactive({ o: { C: 'CHUACOGIAY_X', T: '' }, tt: CHUA, gc: '' })
    const w = dung(nhap, { ...DONG, la_dong_don: true } as DongRs)
    const c = oCot(w, 'C').get('input').element as HTMLInputElement
    expect(c.disabled).toBe(true)
    expect(c.value).toBe('CHUACOGIAY_X')
    const f = w.findComponent(FormDong)
    await w.get('button[aria-label="Lưu"]').trigger('click')
    await w.get('button[aria-label="Lưu và sang dòng kế"]').trigger('click')
    await w.get('button[aria-label="Thêm dòng chép"]').trigger('click')
    expect(f.emitted('luu')).toEqual([['luu'], ['ke'], ['them']])
    w.unmount()
  })
})
