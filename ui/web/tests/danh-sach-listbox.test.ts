// Danh sách đơn (Nhập đơn — DonTrungTam.vue) và danh sách hồ sơ (Tiếp nhận — TiepNhanTrungTam.vue) là UListbox của Nuxt UI v4 từ
// 29/11/2026 (trước là hàng nút tự dựng): bấm / Enter mở đơn / chọn hồ sơ, ↑ ↓ giữa ô tìm và các hàng, menu chuột phải chung đúng đơn của
// hàng, nút trong hàng không mở đơn, ↑ ↓ ở một hàng hồ sơ chọn hồ sơ trên / dưới, hồ sơ trong thư mục Trùng thụt vào. Máy chủ giả,
// dữ liệu giả; dựng thật bằng plugin của Nuxt UI.
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ui from '@nuxt/ui/vue-plugin'
import { TooltipProvider } from 'reka-ui'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import DonTrungTam from '../src/components/nhap_don/DonTrungTam.vue'
import { hangCua, idHang, mucGiu } from '../src/components/nhap_don/da-luu'
import type { DonTt } from '../src/components/nhap_don/don-tt'
import TiepNhanTrungTam from '../src/components/tiep_nhan/TiepNhanTrungTam.vue'
import type { HoSoTt } from '../src/components/tiep_nhan/trung-tam'
import { boMayChuGia, datMayChuGia } from './may-chu-gia'

afterEach(() => { boMayChuGia(); document.body.innerHTML = '' })

const phim = (el: Element, key: string) => el.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
const hang = () => [...document.querySelectorAll<HTMLElement>('[role="listbox"] [role="option"]')]

describe('idHang / hangCua (da-luu.ts)', () => {
  it('id của hàng chứa phần tử; hàng của một id; ngoài hàng → null', () => {
    document.body.innerHTML = `<div id="k"><div role="listbox"><div role="option" id="a"><div data-hang="7"><b id="b">x</b></div></div>
      <div role="option" id="c"><div data-hang="9"></div></div></div><p id="ngoai"></p></div>`
    expect(idHang(document.getElementById('b'))).toBe(7)
    expect(idHang(document.getElementById('c'))).toBe(9)
    expect(idHang(document.getElementById('ngoai'))).toBeNull()
    expect(idHang(null)).toBeNull()
    expect(hangCua(document.getElementById('k'), 9)?.id).toBe('c')
    expect(hangCua(document.getElementById('k'), 1)).toBeNull()
  })
})

describe('mucGiu (da-luu.ts)', () => {
  it('giữ nguyên đối tượng mục khi dữ liệu và lớp của hàng không đổi; chỉ còn nhớ hàng đang có', () => {
    const nho = new Map()
    const a = { id: 1 }, b = { id: 2 }
    let chon = 1
    const tao = (x: { id: number }, lop: string) => ({ id: x.id, class: lop })
    const lop = (x: { id: number }) => (x.id === chon ? 'chon' : '')
    const lan1 = mucGiu([a, b], lop, tao, nho)
    chon = 2
    const lan2 = mucGiu([a, b], lop, tao, nho)
    expect(lan2[0]).not.toBe(lan1[0])                               // đổi lớp → mục mới
    expect(lan2[1]).not.toBe(lan1[1])
    const lan3 = mucGiu([a, { id: 2 }], lop, tao, nho)
    expect(lan3[0]).toBe(lan2[0])                                   // không đổi → cùng đối tượng
    expect(lan3[1]).not.toBe(lan2[1])                               // dữ liệu hàng mới (nạp lại) → mục mới
    mucGiu([a], lop, tao, nho)
    expect([...nho.keys()]).toEqual([1])
  })
})

function don(id: number, p: Partial<DonTt> = {}): DonTt {
  return { id, ma: `AB 00${id}`, thon: 'Thôn Một', ho_ten: `Người ${id}`, mau: 'dat_o', so_thua: 1, ngay_luu: '2026-11-29', ky_bu_luc: null,
    trang_thai: 'da_luu', nguon: 'web', phien_ban: 1, gio: '08:0' + id, co_chu_ky: true, co_gt: true, tep: { don: 'don.pdf', cccd: null },
    chu_ky_cho: false, chu_ky_cho_boi: '', xoa_duoc: true, ...p }
}

describe('cột đơn đã lưu (DonTrungTam) — UListbox', () => {
  async function gan(dangSua?: string, dsGia: DonTt[] = [don(1, { chu_ky_cho: true }), don(2), don(3)]) {
    await datMayChuGia(url => {
      if (url === '/api/don') {
        return { hom_nay: '2026-11-29', ngay: '2026-11-29', cac_ngay: [{ ngay: '2026-11-29', so: dsGia.length }], su_kien_id: 1,
          xem_tat_ca: true, nguoi_lam: [], ds: [...dsGia],
          tong: { don: dsGia.length, thua: dsGia.length, thieu_cccd: 0, thieu_chu_ky: 0, chua_chuyen: dsGia.length } }
      }
      return {}
    })
    const Vo = defineComponent({
      setup: () => () => h(TooltipProvider, null, () => h(DonTrungTam, { db: { tt: { diaBanId: 1 } } as never, suaDuoc: true, dangSua })),
    })
    const w = mount(Vo, { global: { plugins: [ui] }, attachTo: document.body })
    await flushPromises()
    return { w, dt: w.findComponent(DonTrungTam) }
  }

  it('mỗi đơn một hàng (role option); đơn đang sửa tô; bấm / Enter mở đơn; nút Ghép chữ ký trong hàng không mở đơn', async () => {
    const { w, dt } = await gan('2')
    const ds = document.querySelector('[role="listbox"]')!
    expect(ds.getAttribute('aria-label')).toBe('Đơn đã lưu')
    expect(ds.classList.contains('dl-listbox')).toBe(true)          // phím trang (← → lật trang xem trước) vẫn nhận ở hàng
    expect(hang().map(x => x.textContent)).toEqual([expect.stringContaining('Người 1'), expect.stringContaining('Người 2'), expect.stringContaining('Người 3')])
    expect(hang().map(x => x.classList.contains('chon'))).toEqual([false, true, false])
    // Reka tô sẵn hàng đầu lúc dựng: nền tô chỉ hiện khi hàng có con trỏ bàn phím (thử tay 29/11/2026 — trước đó hàng đầu trông như đang chọn)
    expect(hang()[0]!.className).toContain('data-highlighted:not-data-disabled:before:bg-transparent')
    expect(hang()[0]!.className).toContain('data-highlighted:not-data-disabled:focus-visible:before:bg-elevated/50')
    expect(hang()[0]!.className).not.toContain('data-highlighted:not-data-disabled:before:bg-elevated/50')

    hang()[2]!.click()
    expect(dt.emitted('mo')).toEqual([['3']])
    const nutGhep = hang()[0]!.querySelector<HTMLElement>('button[aria-label="Ghép chữ ký"]')!
    expect(nutGhep.getAttribute('tabindex')).toBe('-1')             // không là điểm dừng Tab trong role option (bàn phím: mục menu)
    const nghe: string[] = []
    const ngheCuaSo = (e: KeyboardEvent) => nghe.push(e.key)
    window.addEventListener('keydown', ngheCuaSo)
    for (const key of ['Escape', 'Enter', ' ']) nutGhep.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
    window.removeEventListener('keydown', ngheCuaSo)
    expect(nghe).toEqual(['Escape'])                                 // chỉ Enter / Space dừng ở nút; phím khác (Esc, Alt + N…) lên trang
    nutGhep.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }))
    nutGhep.click()
    await flushPromises()
    expect(dt.emitted('mo')).toEqual([['3']])                        // không thêm lần mở đơn nào

    expect(document.activeElement).toBe(hang()[2])                    // hàng vừa bấm giữ con trỏ (như nút trước đây)
    phim(hang()[2]!, 'ArrowUp')                                      // UListbox tự dời con trỏ lên hàng trên
    expect(document.activeElement).toBe(hang()[1])
    phim(hang()[1]!, 'Enter')
    expect(dt.emitted('mo')).toEqual([['3'], ['2']])
    w.unmount()
  })

  it('↓ ở ô tìm vào hàng đầu, ↑ ở hàng đầu về ô tìm', async () => {
    const { w } = await gan()
    const oTim = document.querySelector<HTMLInputElement>('.dl-tim input')!
    oTim.focus()
    phim(oTim, 'ArrowDown')
    expect(document.activeElement).toBe(hang()[0])
    phim(hang()[0]!, 'ArrowDown')
    expect(document.activeElement).toBe(hang()[1])
    phim(hang()[1]!, 'ArrowUp')
    expect(document.activeElement).toBe(hang()[0])
    phim(hang()[0]!, 'ArrowUp')
    expect(document.activeElement).toBe(oTim)
    w.unmount()
  })

  it('danh sách đổi giữa chừng (đơn mới lên đầu, danh sách co lại): con trỏ ở lại đúng đơn, Enter mở đúng đơn, Tab vẫn vào được', async () => {
    const dsGia = [don(1), don(2), don(3), don(4), don(5)]
    const { w, dt } = await gan(undefined, dsGia)
    const oTim = document.querySelector<HTMLInputElement>('.dl-tim input')!
    oTim.focus()
    phim(oTim, 'ArrowDown')
    phim(hang()[0]!, 'ArrowDown')
    phim(hang()[1]!, 'ArrowDown')
    expect(document.activeElement?.textContent).toContain('Người 3')
    dsGia.unshift(don(9))                                            // luồng sự kiện: đơn mới lên đầu
    await (dt.vm as unknown as { nap: () => Promise<void> }).nap()
    await flushPromises()
    expect(hang()[0]!.textContent).toContain('Người 9')
    expect(document.activeElement?.textContent).toContain('Người 3')   // vẫn đơn 3 (khóa hàng theo vị trí thì thành đơn 2)
    phim(document.activeElement!, 'Enter')
    expect(dt.emitted('mo')).toEqual([['3']])
    phim(document.activeElement!, 'ArrowDown')
    expect(document.activeElement?.textContent).toContain('Người 4')

    dsGia.splice(0, dsGia.length, don(1), don(2))                    // danh sách co lại, hàng đang có con trỏ mất
    await (dt.vm as unknown as { nap: () => Promise<void> }).nap()
    await flushPromises()
    expect(hang().length).toBe(2)
    const diemTab = [document.querySelector('[role="listbox"]')!, ...hang()].filter(x => x.getAttribute('tabindex') === '0')
    expect(diemTab.length).toBe(1)                                   // còn đúng một chỗ Tab vào danh sách
    w.unmount()
  })

  it('gõ một chữ khi con trỏ ở hàng không nhảy hàng (typeahead của Reka tắt); phím tắt của trang vẫn nhận', async () => {
    const { w } = await gan(undefined, [don(1, { ho_ten: 'Ánh' }), don(2, { ho_ten: 'Nguyễn Văn A' }), don(3, { ho_ten: 'Nam' })])
    const oTim = document.querySelector<HTMLInputElement>('.dl-tim input')!
    oTim.focus()
    phim(oTim, 'ArrowDown')
    expect(document.activeElement).toBe(hang()[0])
    const nghe: string[] = []
    const ngheCuaSo = (e: KeyboardEvent) => nghe.push(e.key)
    window.addEventListener('keydown', ngheCuaSo)
    for (const key of ['n', 'N', 'a']) phim(hang()[0]!, key)
    window.removeEventListener('keydown', ngheCuaSo)
    expect(document.activeElement).toBe(hang()[0])
    expect(nghe).toEqual(['n', 'N', 'a'])
    phim(hang()[0]!, '/')                                            // `/` vào ô tìm (phím tắt của cột)
    await flushPromises()
    expect(document.activeElement).toBe(oTim)
    w.unmount()
  })

  it('menu chuột phải đang mở mà đơn biến khỏi danh sách (luồng sự kiện) thì menu đóng', async () => {
    const dsGia = [don(1), don(2), don(3)]
    const { w, dt } = await gan(undefined, dsGia)
    hang()[1]!.querySelector('strong')!.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 5, clientY: 5 }))
    await flushPromises()
    expect(document.querySelector('[role="menu"]')).not.toBeNull()
    dsGia.splice(1, 1)
    await (dt.vm as unknown as { nap: () => Promise<void> }).nap()
    await flushPromises()
    expect(document.querySelector('[role="menu"]')).toBeNull()
    w.unmount()
  })

  it('menu chuột phải (một menu chung) theo đúng đơn của hàng', async () => {
    const { w } = await gan()
    const moMenu = async (i: number) => {
      hang()[i]!.querySelector('strong')!.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 5, clientY: 5 }))
      await flushPromises()
      return [...document.querySelectorAll('[role="menu"] [role="menuitem"]')].map(m => m.textContent?.trim())
    }
    const muc0 = await moMenu(0)
    expect(muc0).toContain('Ghép chữ ký')                           // đơn 1 có chữ ký chờ ghép
    expect(muc0).toContain('Lịch sử')
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    const muc1 = await moMenu(1)
    expect(muc1).not.toContain('Ghép chữ ký')
    expect(muc1).toContain('Hủy đơn')
    w.unmount()
  })
})

function hs(id: number, p: Partial<HoSoTt> = {}): HoSoTt {
  return { id, ngay: '2026-11-29', thon: 'Thôn Một', ma: `AA 0000000${id}`, can_kiem: false, ly_do_kiem: '', ma_nguon: 'dien_thoai',
    trang_thai: 'cho_chuyen', ten_trang_thai: 'Chờ chuyển', rev: 1, mo_lai: false, thieu: '', so_trang: { GCN: 2, GT: 2 }, trang: [],
    thiet_bi: { ten: 'Điện thoại A' }, gio: '08:30', chuyen: null, muc: '', ...p }
}

describe('cột hồ sơ của Tiếp nhận (TiepNhanTrungTam) — UListbox', () => {
  it('bấm chọn hồ sơ (ô mã theo hồ sơ), ↑ ↓ ở một hàng chọn hồ sơ trên / dưới, hồ sơ Trùng thụt vào khi mở thư mục', async () => {
    await datMayChuGia(url => {
      if (url === '/api/tiep-nhan') {
        const ho_so = [hs(1, { trang_thai: 'da_chuyen' }), hs(2, { trang_thai: 'da_chuyen' }), hs(3, { trang_thai: 'da_chuyen' }),
          hs(4, { trang_thai: 'trung', ma: 'AA 00000001' })]
        return { hom_nay: '2026-11-29', ngay: '2026-11-29', cac_ngay: [{ ngay: '2026-11-29', so: 4 }], ho_so, su_kien_id: 1,
          kiem: { dat: 0, kiem: 0, canh_bao: 0, loi: 0 }, chuyen_ngay: 0, chuyen_khi_tich: 0, tong: { ho_so: 4, trang: 0, dang_chup: 0 }, thon: [] }
      }
      return {}
    })
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => null } }] })
    await router.push('/')
    const Vo = defineComponent({ setup: () => () => h(TooltipProvider, null, () => h(TiepNhanTrungTam, { db: { tt: { diaBanId: 1 } } as never })) })
    const w = mount(Vo, { global: { plugins: [ui, router] }, attachTo: document.body })
    await flushPromises()
    const chon = () => hang().findIndex(x => x.classList.contains('chon'))
    const maLon = () => document.querySelector('p.font-mono')?.textContent

    expect(document.querySelector('[role="listbox"]')?.getAttribute('aria-label')).toBe('Hồ sơ')
    expect(hang().length).toBe(3)                                     // thư mục Trùng đóng sẵn
    expect(chon()).toBe(0)                                            // tự chọn hồ sơ đầu
    hang()[1]!.click()
    await flushPromises()
    expect(chon()).toBe(1)
    expect(maLon()).toBe('AA 00000002')                              // hồ sơ đã chuyển: mã chữ to thay ô mã

    phim(hang()[1]!, 'ArrowDown')
    await flushPromises()
    expect(chon()).toBe(2)
    expect(maLon()).toBe('AA 00000003')
    expect(document.activeElement).toBe(hang()[2])                    // con trỏ theo hồ sơ đang chọn
    phim(hang()[2]!, 'ArrowUp')
    await flushPromises()
    expect(chon()).toBe(1)

    phim(hang()[1]!, 'r')                                            // R: phím xoay của trang, không nhảy sang hồ sơ khác
    phim(hang()[1]!, 'A')
    await flushPromises()
    expect(document.activeElement).toBe(hang()[1])
    phim(hang()[1]!, 'ArrowDown')
    await flushPromises()
    expect(chon()).toBe(2)

    const nutTrung = [...document.querySelectorAll('button[aria-expanded]')].find(b => b.textContent?.includes('Trùng')) as HTMLElement
    nutTrung.click()
    await flushPromises()
    expect(hang().length).toBe(4)
    expect(hang()[0]!.classList.contains('ms-4')).toBe(true)          // hồ sơ trong thư mục Trùng thụt vào
    expect(hang()[1]!.classList.contains('ms-4')).toBe(false)
    w.unmount()
  })
})
