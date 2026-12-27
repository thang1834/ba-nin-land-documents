// Trang đo bảng lớn (PC-10 — docs/chuyen-giao-dien/nang-nuxt-ui-4-13.md mục 7 (đã xoá 17/12/2026)): gắn đúng các thành phần bảng của giao diện với dữ liệu giả
// cỡ thật, đo trong trình duyệt. Địa chỉ ?kieu=<so|luoi|bao|bao0|dt>&n=<số dòng> tự chạy một lượt và đặt kết quả ở window.__kq.
//   so   — EditableGrid (lưới Sổ theo dõi, UTable cuộn ảo, 33 cột; máy chủ chia 500 dòng / trang)
//   luoi — LuoiHoSo (lưới chế độ Bảng của Rà soát OCR, 30 cột, không cuộn ảo)
//   bao  — BangDuLieu như danh sách Báo cáo đã xuất của Rà soát OCR (5 cột, chia trang 50 dòng ở máy)
//   bao0 — như bao nhưng không chia trang (trường hợp xấu nhất của BangDuLieu)
//   chon / chonv — USelectMenu (ô chọn hồ sơ của Rà soát OCR, nghìn mục; chonv bật virtualize): đo dựng, mở danh sách, gõ lọc
//   dt   — BangDuLieu như bảng của trang Đổi tên theo mã GCN (cột chọn dòng, 6 cột, chia trang 50 dòng)
import { createApp, defineComponent, h, nextTick, ref, shallowRef } from 'vue'
import ui from '@nuxt/ui/vue-plugin'
import UApp from '@nuxt/ui/components/App.vue'
import UButton from '@nuxt/ui/components/Button.vue'
import USelectMenu from '@nuxt/ui/components/SelectMenu.vue'
import '../../src/assets/main.css'
import EditableGrid, { type CotSua } from '../../src/components/chung/EditableGrid.vue'
import BangDuLieu from '../../src/components/chung/bang/BangDuLieu.vue'
import LuoiHoSo, { type CotLuoi } from '../../src/components/ra_soat_ocr/LuoiHoSo.vue'
import type { DongBang } from '../../src/components/ra_soat_ocr/bang-ho-so'
import type { Cot } from '../../src/components/chung/bang'

type Kieu = 'so' | 'luoi' | 'bao' | 'bao0' | 'dt' | 'chon' | 'chonv'
const HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi'], TEN = ['Văn An', 'Thị Bình', 'Minh Châu', 'Quốc Dũng', 'Thu Hà', 'Đức Hải', 'Thị Lan', 'Văn Nam']
const LOAI_DAT = ['ONT', 'CLN', 'LUC', 'BHK', 'NTS', 'ODT']
const chu = (i: number, k: number) => `${HO[(i * 7 + k) % HO.length]} ${TEN[(i * 3 + k) % TEN.length]}`
const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
const raf2 = () => new Promise<void>(r => requestAnimationFrame(() => requestAnimationFrame(() => r())))

// ---- dữ liệu giả (đổi `lech` = đổi nội dung, giữ số dòng)
const COT_SO: CotSua[] = [
  { khoa: 'Xem hồ sơ', nhan: 'Xem hồ sơ', rieng: true, ghim: true, rong: 78 },
  { khoa: 'Lịch sử', nhan: 'Lịch sử', rieng: true, rong: 66 },
  { khoa: 'Mã tờ-thửa', nhan: 'Mã tờ-thửa', ghim: true, rong: 110 },
  ...Array.from({ length: 30 }, (_, j): CotSua => ({ khoa: `Cột ${j + 1}`, nhan: `Cột ${j + 1}`, sua: j % 3 !== 2, luaChon: j % 7 === 4 ? LOAI_DAT : null, anSan: j > 24, rong: 130 })),
]
function dongSo(n: number, lech = 0): Record<string, unknown>[] {
  return Array.from({ length: n }, (_, i) => {
    const d: Record<string, unknown> = { id: i + 1, 'Mã tờ-thửa': `${(i % 90) + 1}-${Math.floor(i / 90) + 1}`, _mo: { co: i % 4 !== 0, ma: `GCN${i}` } }
    for (let j = 0; j < 30; j++) d[`Cột ${j + 1}`] = j % 7 === 4 ? LOAI_DAT[(i + j + lech) % LOAI_DAT.length]! : j % 5 === 0 ? String(100 + ((i * 13 + j + lech) % 900)) : chu(i + lech, j)
    return d
  })
}
const COT_LUOI: CotLuoi[] = Array.from({ length: 30 }, (_, j): CotLuoi => ({
  khoa: String.fromCharCode(65 + (j % 26)) + (j >= 26 ? '2' : ''), nhan: `${String.fromCharCode(65 + (j % 26))} · Cột ${j + 1}`, rong: j === 7 ? 180 : 110,
  luaChon: j % 9 === 4 ? LOAI_DAT : null, ghim: j === 7, ngay: j === 3,
}))
function dongLuoi(n: number, lech = 0): DongBang[] {
  return Array.from({ length: n }, (_, i) => {
    const o: Record<string, string> = {}
    COT_LUOI.forEach((c, j) => { o[c.khoa] = j % 9 === 4 ? LOAI_DAT[(i + j + lech) % LOAI_DAT.length]! : j === 3 ? '2003-07-30' : j % 5 === 0 ? String(100 + ((i * 13 + j + lech) % 900)) : chu(i + lech, j) })
    return { id: `H${i}`, f: { o, tt: 'Chưa kiểm', gc: '' } }
  })
}
interface BaoCao { id: number; ten: string; tao_luc: string; so_ho_so: number; ban_giao: string }
const dongBao = (n: number, lech = 0): BaoCao[] => Array.from({ length: n }, (_, i) => ({
  id: i + 1, ten: `Báo cáo thửa ${i + lech} tổ ${(i + lech) % 10} — ${chu(i, 1)}`, tao_luc: `2026-11-${String(1 + (i % 28)).padStart(2, '0')}T0${i % 9}:15:00`,
  so_ho_so: (i * 7 + lech) % 400, ban_giao: i % 3 ? `${String(1 + (i % 28)).padStart(2, '0')}/11/2026` : '',
}))
const COT_BAO: Cot<BaoCao>[] = [
  { khoa: 'ten', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: 'Xuất lúc', giaTri: b => b.tao_luc.replace('T', ' ') },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'ban_giao', nhan: 'Bàn giao', giaTri: b => b.ban_giao },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
interface DongDt { khoa: string; goc: string; moi: string; tinh_trang: string; trang: number; doi_duoc: boolean }
const dongDt = (n: number, lech = 0): DongDt[] => Array.from({ length: n }, (_, i) => ({
  khoa: `K${i}`, goc: `Hồ sơ ${i + lech}.pdf`, moi: `P ${600000 + ((i + lech) % 99999)} - ${chu(i, 2)}.pdf`, tinh_trang: i % 5 ? 'Đổi được' : 'Trùng mã', trang: 1 + (i % 12), doi_duoc: i % 5 !== 0,
}))
const COT_DT: Cot<DongDt>[] = [
  { khoa: 'goc', nhan: 'Tên hiện tại' }, { khoa: 'moi', nhan: 'Tên mới' }, { khoa: 'tinh_trang', nhan: 'Tình trạng', loc: 'chon' },
  { khoa: 'trang', nhan: 'Số trang', so: true },
]

// ---- gắn thành phần
interface KetQuaDo { mo_ms?: number | null; kieu: Kieu; n: number; dung_ms: number; dung_tac_vu_dai_ms: number; so_dong_dom: number; so_nut_dom: number; cuon: Cuon | null; thay_ms: number | null; loc_ms: number | null; sap_ms: number | null; sap_lai_ms: number | null }
interface Cuon { fps: number; khung_cham_nhat_ms: number; khung_p95_ms: number; tac_vu_dai: number; tac_vu_dai_lon_nhat_ms: number; tong_ms: number }

function gan(kieu: Kieu, n: number) {
  const dongSoRef = ref(dongSo(n)), dongLuoiRef = shallowRef(dongLuoi(n)), dongBaoRef = shallowRef(dongBao(n)), dongDtRef = shallowRef(dongDt(n))
  const chon = ref<string[]>([])
  const mucChon = shallowRef(Array.from({ length: n }, (_, i) => ({ label: `P ${600000 + i} — ${chu(i, 3)} (tổ ${i % 10})`, value: `P${i}` })))
  const Goc = defineComponent({
    setup: () => () => {
      let nd
      if (kieu === 'so') {
        nd = h(EditableGrid as never, { cot: COT_SO, dong: dongSoRef.value, khoaDong: 'Mã tờ-thửa', dem: {}, nhoCot: '', sttDau: 0, sapTheo: null }, {
          'o-Xem hồ sơ': ({ dong }: { dong: Record<string, unknown> }) => h(UButton, { label: 'Xem', size: 'xs', color: 'neutral', variant: 'outline', disabled: !(dong._mo as { co: boolean }).co }),
          'o-Lịch sử': () => h(UButton, { icon: 'i-lucide-history', color: 'neutral', variant: 'ghost', size: 'xs', 'aria-label': 'Lịch sử' }),
        })
      } else if (kieu === 'luoi') {
        nd = h('div', { style: 'display:flex;flex-direction:column;height:var(--gtdd-khoang-620)' }, [h(LuoiHoSo as never, { cot: COT_LUOI, dong: dongLuoiRef.value, khoaO: new Set<string>(), oCanh: new Set<string>(), daSua: new Set<string>(), nhoRong: '' })])
      } else if (kieu === 'chon' || kieu === 'chonv') {
        nd = h(USelectMenu as never, { modelValue: undefined, items: mucChon.value, valueKey: 'value', class: 'w-96', virtualize: kieu === 'chonv', placeholder: 'Chọn hồ sơ' })
      } else if (kieu === 'dt') {
        nd = h(BangDuLieu as never, { cot: COT_DT, dong: dongDtRef.value, khoaDong: 'khoa', chon: chon.value, 'onUpdate:chon': (v: string[]) => { chon.value = v }, chonDuoc: (d: DongDt) => d.doi_duoc, cao: 620 })
      } else {
        nd = h(BangDuLieu as never, { cot: COT_BAO, dong: dongBaoRef.value, khoaDong: 'id', cao: 620, coTrang: kieu === 'bao0' ? 0 : 50 }, {
          'o-thao_tac': () => h('div', { class: 'flex gap-1' }, [h(UButton, { label: 'Mở', size: 'xs', color: 'neutral', variant: 'outline' }), h(UButton, { icon: 'i-lucide-trash', size: 'xs', color: 'neutral', variant: 'ghost', 'aria-label': 'Xóa' })]),
        })
      }
      return h('div', { class: 'p-4', style: 'width:var(--gtdd-khoang-1400)' }, [nd])
    },
  })
  const app = createApp({ render: () => h(UApp as never, null, { default: () => h(Goc) }) })
  app.use(ui)
  const goc = document.getElementById('app')!
  return {
    chay() { app.mount(goc) },
    thay(lech: number) {
      if (kieu === 'so') dongSoRef.value = dongSo(n, lech)
      else if (kieu === 'luoi') dongLuoiRef.value = dongLuoi(n, lech)
      else if (kieu === 'dt') dongDtRef.value = dongDt(n, lech)
      else if (kieu === 'chon' || kieu === 'chonv') mucChon.value = mucChon.value.map(m => ({ ...m, label: m.label + '.' }))
      else dongBaoRef.value = dongBao(n, lech)
    },
    go() { app.unmount() },
  }
}

function khungCuon(): HTMLElement | null {
  let e: HTMLElement | null = document.querySelector('#app table')
  while (e && e !== document.body) {
    const o = getComputedStyle(e).overflowY
    if ((o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight + 2) return e
    e = e.parentElement
  }
  return null
}

async function cuon(el: HTMLElement): Promise<Cuon> {
  const dai = el.scrollHeight - el.clientHeight, TONG = 3000, VAN_TOC = 1500
  const mui: number[] = [], dai_t: number[] = []
  const po = new PerformanceObserver(l => { for (const x of l.getEntries()) dai_t.push(x.duration) })
  po.observe({ type: 'longtask', buffered: false })
  el.scrollTop = 0
  await raf2()
  let truoc = performance.now(); const t0 = truoc
  await new Promise<void>(xong => {
    const buoc = (t: number) => {
      mui.push(t - truoc); truoc = t
      const p = Math.min(1, (t - t0) / TONG), d = (VAN_TOC * (t - t0) / 1000) % (2 * dai)    // 1.500 px/giây (vuốt nhanh), xuống rồi lên, lặp
      el.scrollTop = d <= dai ? d : 2 * dai - d
      if (p < 1) requestAnimationFrame(buoc); else xong()
    }
    requestAnimationFrame(buoc)
  })
  await sleep(100)                                                            // longtask báo muộn một nhịp
  po.disconnect()
  const s = [...mui.slice(1)].sort((a, b) => a - b)
  return {
    fps: +(s.length / ((performance.now() - t0 - 100) / 1000)).toFixed(1), khung_cham_nhat_ms: +(s[s.length - 1] ?? 0).toFixed(1),
    khung_p95_ms: +(s[Math.floor(s.length * 0.95)] ?? 0).toFixed(1), tac_vu_dai: dai_t.length, tac_vu_dai_lon_nhat_ms: +Math.max(0, ...dai_t).toFixed(0), tong_ms: TONG,
  }
}

async function dieu(f: () => void): Promise<number> {
  const t = performance.now()
  f()
  await nextTick()
  await raf2()
  return +(performance.now() - t).toFixed(0)
}

async function chay(kieu: Kieu, n: number): Promise<KetQuaDo> {
  const g = gan(kieu, n)
  const dai: number[] = []
  const po = new PerformanceObserver(l => { for (const x of l.getEntries()) dai.push(x.duration) })
  po.observe({ type: 'longtask', buffered: false })
  await sleep(200)
  const t0 = performance.now()
  g.chay()
  // bảng "hiện" = có dòng đầu rồi hai nhịp vẽ
  while (!document.querySelector(kieu === 'chon' || kieu === 'chonv' ? '#app button' : '#app tbody tr td')) await new Promise(r => requestAnimationFrame(r))
  await raf2()
  const dung_ms = +(performance.now() - t0).toFixed(0)
  await sleep(150)
  po.disconnect()
  const r: KetQuaDo = { kieu, n, dung_ms, dung_tac_vu_dai_ms: +Math.max(0, ...dai).toFixed(0), so_dong_dom: document.querySelectorAll('#app tbody tr').length,
    so_nut_dom: document.querySelectorAll('#app *').length, cuon: null, thay_ms: null, loc_ms: null, sap_ms: null, sap_lai_ms: null }
  if (kieu === 'chon' || kieu === 'chonv') {
    const nut = document.querySelector<HTMLButtonElement>('#app button[role="combobox"], #app button')!
    const t = performance.now()
    nut.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerType: 'mouse' }))
    nut.click()
    while (!document.querySelector('[role="option"]') && performance.now() - t < 20000) await new Promise(res => requestAnimationFrame(res))
    await raf2()
    r.mo_ms = +(performance.now() - t).toFixed(0)
    r.so_dong_dom = document.querySelectorAll('[role="option"]').length
    r.so_nut_dom = document.querySelectorAll('body *').length
    const o = document.querySelector<HTMLInputElement>('[role="dialog"] input, [role="listbox"] ~ input, input[placeholder*="Tìm"]') ?? [...document.querySelectorAll<HTMLInputElement>('input')].pop()!
    const dat = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    const t2 = performance.now()
    dat.call(o, 'tổ 7'); o.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    await sleep(60)
    await raf2()
    r.loc_ms = +(performance.now() - t2 - 60).toFixed(0)
    r.thay_ms = null
    const kl = document.querySelector<HTMLElement>('[role="listbox"]')
    const kc2 = kl && (kl.scrollHeight > kl.clientHeight + 2 ? kl : kl.parentElement)
    if (kc2) r.cuon = await cuon(kc2)
    g.go()
    return r
  }
  const kc = khungCuon()
  if (kc) r.cuon = await cuon(kc)
  r.thay_ms = await dieu(() => g.thay(1))
  if (kieu === 'bao' || kieu === 'bao0' || kieu === 'dt') {
    const o = document.querySelector<HTMLInputElement>('#app input[type="search"], #app input[placeholder*="Tìm"], #app input:not([type=checkbox])')
    if (o && kieu !== 'dt') {
      const dat = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
      r.loc_ms = await dieu(() => { dat.call(o, 'tổ 7'); o.dispatchEvent(new Event('input', { bubbles: true })) })
      dat.call(o, ''); o.dispatchEvent(new Event('input', { bubbles: true }))
      await sleep(500)
    }
    const tieuDe = [...document.querySelectorAll<HTMLButtonElement>('#app thead th button')].find(b => /Hồ sơ|Số trang|Báo cáo|Tên hiện tại/.test(b.textContent ?? ''))
    if (tieuDe) {
      r.sap_ms = await dieu(() => tieuDe.click())
      r.sap_lai_ms = await dieu(() => tieuDe.click())
    }
  }
  g.go()
  return r
}

const q = new URLSearchParams(location.search)
const kieu = q.get('kieu') as Kieu | null
;(window as unknown as { chay: typeof chay }).chay = chay
if (kieu) {
  chay(kieu, Number(q.get('n') ?? 500)).then(kq => { (window as unknown as { __kq: KetQuaDo }).__kq = kq; document.title = 'xong' })
}
