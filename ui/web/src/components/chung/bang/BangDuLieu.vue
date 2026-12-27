<script setup lang="ts" generic="T extends object">
// Bảng dùng chung của cả giao diện (13/11/2026, người dùng: "tất cả table phải có cột stt" — mọi bảng cả chương trình — và "tham khảo các
// action có thể dùng với table … sử dụng cho toàn bộ project"): bọc UTable của Nuxt UI (TanStack Table). Mọi bảng đi qua đây (BangChiDoc,
// BangTinh là vỏ của nó) để cùng có:
//   - cột STT: số dòng đang hiện, đánh tiếp qua các trang, đánh lại khi lọc / sắp xếp;
//   - bấm tiêu đề cột để sắp xếp (tăng → giảm → thứ tự gốc; chữ theo tiếng Việt, số theo giá trị, ô trống luôn xuống cuối);
//   - ô Tìm trong bảng (khi hơn NGUONG_TIM dòng; không phân biệt dấu) và ô lọc riêng của cột khai `loc` ('chon' / 'chu');
//   - menu Ẩn / hiện cột (khi hơn NGUONG_AN_COT cột; nhớ theo trình duyệt nếu có `nhoCot`); nút Tải CSV (dòng / cột đang hiện);
//   - phân trang 15 / 30 / 50 / 100 dòng (mặc định CO_TRANG_MAC_DINH; `coTrang` 0 = không chia trang; trang chia ở máy chủ: `coTrang` 0 +
//     `sttTu` = số dòng của các trang trước để STT đánh tiếp);
//   - tiêu đề dính khi bảng có chiều cao tối đa (`cao`), dòng tô khi rê chuột, trạng thái đang nạp (`dangTai`), khung trống.
// Tùy bảng:
//   - cột chọn dòng sau STT: `v-model:chon` = khóa các dòng đang chọn (`khoaDong`), `chonDuoc` = dòng nào chọn được, ô ở tiêu đề chọn /
//     bỏ mọi dòng chọn được trong các dòng đang lọc (mọi trang);
//   - ô do trang tự vẽ: slot `#o-<khoa cột>` nhận `{ dong, viTri }` (viTri = vị trí trong `dong`, không đổi khi sắp / lọc); cột nút của
//     dòng `Cot.thaoTac`; giá trị sắp / tìm của cột ghép `Cot.giaTri`; gợi ý tiêu đề `Cot.goiY`; cột không sắp `Cot.khongSap`;
//   - ghim dòng lên đầu bảng (`ghim`: dòng nào ghim — luôn ở trên, không theo sắp xếp / trang); lớp CSS của dòng (`lopDong`);
//   - mở rộng dòng: slot `#mo-rong` nhận `{ dong }` → thêm cột mũi tên, `moRongDuoc` = dòng nào mở được;
//   - bấm vào dòng (ngoài nút / liên kết): `@bam`;
//   - nút riêng của trang ở thanh công cụ, ngay sau nút Ẩn / hiện cột: slot `#cong-cu` (28/11/2026 — nút ＋ Thêm … của trang Quản trị);
//   - kéo thả đổi thứ tự dòng (`keoTha` + `@sap-lai` nhận mảng theo thứ tự mới): bảng khi đó không sắp xếp, không tìm, không chia trang
//     (thứ tự là dữ liệu), không dùng cùng ghim / mở rộng.
// Ô mặc định là văn bản thuần (không v-html). Logic thuần ở bang-du-lieu.ts.
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { getPaginationRowModel, type Row, type Table } from '@tanstack/vue-table'
import Sortable from 'sortablejs'
import { bieuTuong } from '../../../bieu-tuong'
import { chu as chuI18n } from '../../../ngon-ngu'
import type { Cot } from '../bang'
import { docPhien, ghiPhien } from '../nho-phien'
import {
  CO_TRANG, CO_TRANG_MAC_DINH, ID_CHON, ID_KEO, ID_MO, ID_STT, NGUONG_AN_COT, NGUONG_TIM, cauSoDong, chu, coTrangChuan, doiCho, docNhoLoc, giaTriCot, giaTriKhac,
  giaTriSap, khop, noiDungCsv, soSanh, soThuTu,
} from './bang-du-lieu'
import { TRE_THU_HOI_URL_MS } from '../../../thoi-gian'

const props = withDefaults(defineProps<{
  cot: Cot<T>[]; dong: T[]
  cao?: number | string         // chiều cao tối đa (px hoặc giá trị CSS) rồi cuộn trong bảng, tiêu đề dính; 0 = cao theo nội dung
  tenCsv?: string               // có thì hiện nút Tải CSV (tên file không đuôi)
  trong?: string                // chữ khung trống (hoặc slot #trong)
  dangTai?: boolean
  coTrang?: number              // số dòng mỗi trang lúc đầu: 0 = không chia trang, hoặc một cỡ trong CO_TRANG (khác → mặc định 15, #1049)
  xuongDong?: boolean           // ô tự xuống dòng (giữ dấu xuống dòng trong ô) thay vì một dòng
  nhoCot?: string               // khóa localStorage nhớ cột ẩn / hiện
  khoaDong?: string | ((d: T) => string)   // khóa dòng (chọn dòng, ghim, STT ổn định): tên trường hoặc hàm; bỏ trống = vị trí trong dong
  chon?: string[]               // có prop này thì có cột chọn dòng (v-model:chon)
  chonDuoc?: (d: T) => boolean
  nhanDong?: (d: T) => string   // tên dòng cho ô chọn / nút mở rộng (đọc màn hình)
  goiYChon?: string             // chữ khi rê chuột lên ô chọn ở tiêu đề
  nhanChon?: string             // nhãn cột chọn, hiện cạnh ô chọn ở tiêu đề (ví dụ "Đổi")
  khongTim?: boolean            // trang đã có ô tìm riêng: không hiện ô Tìm trong bảng
  ghim?: (d: T) => boolean      // dòng ghim lên đầu bảng
  lopDong?: (d: T) => string    // lớp CSS của dòng
  moRongDuoc?: (d: T) => boolean
  keoTha?: boolean              // kéo thả đổi thứ tự dòng (phát sap-lai)
  onBam?: (d: T) => void        // @bam: bấm vào dòng
  nhoLoc?: string               // khóa nhớ ô Tìm / lọc cột / trang / cỡ trang trong phiên của tab (sessionStorage, qua F5) — 18/11/2026
  sttTu?: number                // STT bắt đầu sau số này (bảng một trang của danh sách chia trang ở máy chủ) — 27/11/2026
}>(), { cao: 0, tenCsv: '', trong: '', dangTai: false, coTrang: CO_TRANG_MAC_DINH, xuongDong: false, nhoCot: '', khoaDong: '',
  chon: undefined, chonDuoc: () => true, nhanDong: undefined, goiYChon: '', nhanChon: '', khongTim: false, ghim: undefined, lopDong: undefined,
  moRongDuoc: () => true, keoTha: false, onBam: undefined, nhoLoc: '', sttTu: 0 })
const nhanDong = computed(() => props.nhanDong ?? (() => chuI18n('bang.dong')))
const emit = defineEmits<{ 'update:chon': [string[]]; 'sap-lai': [T[]] }>()
const slots = defineSlots<{ [ten: `o-${string}`]: (p: { dong: T; viTri: number }) => unknown } & {
  'mo-rong'?: (p: { dong: T }) => unknown; trong?: () => unknown; 'cong-cu'?: () => unknown }>()

const bang = useTemplateRef<{ tableApi?: Table<T>; tableRef?: HTMLTableElement | null }>('bang')
function khoaCua(d: T, i = -1): string {
  const k = props.khoaDong
  if (typeof k === 'function') return k(d)
  if (k) return chu((d as Record<string, unknown>)[k]) || `__${i}`
  return String(i >= 0 ? i : props.dong.indexOf(d))
}
const theoKhoa = computed(() => Object.fromEntries(props.cot.map(c => [c.khoa, c])))
const cotDuLieu = computed(() => props.cot.filter(c => !c.thaoTac))

// ---- chọn dòng (cột sau STT)
const coChon = computed(() => props.chon !== undefined)
const chonSet = computed(() => new Set(props.chon ?? []))
const chonDuocLoc = computed(() => dongLoc.value.filter(d => props.chonDuoc(d)).map(d => khoaCua(d)))
const tatCa = computed<boolean | 'indeterminate'>(() => {
  const n = chonDuocLoc.value.filter(k => chonSet.value.has(k)).length
  return n === 0 ? false : n === chonDuocLoc.value.length ? true : 'indeterminate'
})
function chonTatCa(bat: boolean) {
  const loc = new Set(chonDuocLoc.value)
  emit('update:chon', bat ? [...new Set([...(props.chon ?? []), ...loc])] : (props.chon ?? []).filter(k => !loc.has(k)))
}
function chonDong(d: T, bat: boolean) {
  const k = khoaCua(d)
  emit('update:chon', bat ? [...new Set([...(props.chon ?? []), k])] : (props.chon ?? []).filter(x => x !== k))
}

// ---- ghim dòng, mở rộng dòng
const ghimDong = computed(() => (props.ghim ? { top: props.dong.flatMap((d, i) => (props.ghim!(d) ? [khoaCua(d, i)] : [])), bottom: [] as string[] } : undefined))
const coMoRong = computed(() => !!slots['mo-rong'] && props.dong.some(d => props.moRongDuoc(d)))      // không dòng nào mở được thì không có cột mũi tên
const moRong = ref<Record<string, boolean>>({})

// ---- cột: [tay kéo] + STT + [chọn] + [mở rộng] + cột dữ liệu (sắp bằng giá trị đã chuẩn hóa, hiện bằng chữ gốc)
const khongSapXep = computed(() => props.keoTha)
const phu = (id: string, th: string, td = th): TableColumn<T> => ({ id, header: '', enableSorting: false, enableHiding: false, enableGlobalFilter: false,
  meta: { class: { th, td } } })
const cotBang = computed<TableColumn<T>[]>(() => [
  ...(props.keoTha ? [phu(ID_KEO, 'w-8 px-1')] : []),
  { id: ID_STT, header: chuI18n('bang.stt'), enableSorting: false, enableHiding: false, enableGlobalFilter: false,
    meta: { class: { th: 'w-12 text-right', td: 'text-right tabular-nums text-[var(--gtdd-chu-phu)]' } },
    cell: ({ row, table }) => {
      const tren = table.getTopRows()
      const iTren = tren.findIndex(r => r.id === row.id)
      if (iTren >= 0) return String(props.sttTu + iTren + 1)
      const p = table.getState().pagination
      const giua = tren.length ? table.getCenterRows() : table.getRowModel().rows
      return String(props.sttTu + tren.length + soThuTu(giua.findIndex(r => r.id === row.id), p?.pageIndex ?? 0, chiaTrang.value ? p?.pageSize ?? 0 : 0))
    } },
  ...(coChon.value ? [phu(ID_CHON, 'w-10 whitespace-nowrap', 'w-10')] : []),
  ...(coMoRong.value ? [phu(ID_MO, 'w-8 px-1')] : []),
  ...props.cot.map((c): TableColumn<T> => ({
    id: c.khoa,
    accessorFn: (d: T) => giaTriSap(giaTriCot(d, c), c.so),
    header: c.nhan,
    sortUndefined: 'last',
    sortDescFirst: false,
    enableSorting: !c.khongSap && !c.thaoTac && !khongSapXep.value,
    enableHiding: !c.thaoTac,
    enableGlobalFilter: !c.thaoTac,
    sortingFn: (a: Row<T>, b: Row<T>, id: string) => soSanh(a.getValue(id) as string | number, b.getValue(id) as string | number),
    filterFn: (r: Row<T>, _id: string, v: unknown) => {
      const o = giaTriCot(r.original, c)
      return Array.isArray(v) ? !v.length || v.includes(chu(o).trim()) : khop(o, chu(v))
    },
    meta: { class: { th: c.so || c.thaoTac ? 'text-right' : '', td: `${c.so ? 'text-right tabular-nums whitespace-nowrap' : ''} ${c.thaoTac ? 'text-right' : ''} ${c.lop ?? ''}` } },
  })),
])

// ---- nhớ tìm / lọc / trang trong phiên của tab (nhoLoc — bang-du-lieu.docNhoLoc): trang đã nhớ chờ tới khi bảng có dòng (dữ liệu
// thường về sau khi bảng vẽ — lúc đó trang không về trang đầu như khi dữ liệu đổi)
const nho = props.nhoLoc ? docNhoLoc(docPhien(`gtdd_bang:${props.nhoLoc}`), props.cot.filter(c => c.loc).map(c => c.khoa)) : null
let trangCho: number | null = nho && !props.dong.length ? nho.trang : null

// ---- tìm chung + lọc theo cột
const tim = ref(nho?.tim ?? '')
const locCot = ref<{ id: string; value: unknown }[]>(nho?.loc ?? [])
const cotLoc = computed(() => props.cot.filter(c => c.loc))
const luaChonLoc = computed(() => Object.fromEntries(cotLoc.value.filter(c => c.loc === 'chon').map(c => [c.khoa, giaTriKhac(props.dong, c)])))
function giaTriLoc(k: string) {
  return locCot.value.find(f => f.id === k)?.value
}
function datLoc(k: string, v: unknown) {
  const rong = v === undefined || v === '' || (Array.isArray(v) && !v.length)
  locCot.value = [...locCot.value.filter(f => f.id !== k), ...(rong ? [] : [{ id: k, value: v }])]
}
const timOptions = {
  globalFilterFn: (r: Row<T>, id: string, v: unknown) => {
    const c = theoKhoa.value[id]
    return !!c && khop(giaTriCot(r.original, c), chu(v))
  },
  getColumnCanGlobalFilter: () => true,
}

// ---- ẩn / hiện cột (nhớ theo trình duyệt khi có nhoCot)
function docNho(): Record<string, boolean> | null {
  if (!props.nhoCot) return null
  try {
    const s = localStorage.getItem(props.nhoCot)
    return s ? JSON.parse(s) as Record<string, boolean> : null
  } catch {
    return null
  }
}
const hienCot = ref<Record<string, boolean>>(docNho() ?? Object.fromEntries(props.cot.filter(c => c.an).map(c => [c.khoa, false])))
watch(hienCot, v => {
  if (!props.nhoCot) return
  try { localStorage.setItem(props.nhoCot, JSON.stringify(v)) } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
}, { deep: true })
const menuCot = computed(() => [cotDuLieu.value.map(c => ({
  label: c.nhan, type: 'checkbox' as const, checked: hienCot.value[c.khoa] !== false,
  onUpdateChecked: (v: boolean) => { hienCot.value = { ...hienCot.value, [c.khoa]: v } },
  onSelect: (e: Event) => e.preventDefault(),
}))])

// ---- phân trang
const chiaTrang = computed(() => coTrangChuan(props.coTrang) > 0 && !props.keoTha)
const phanTrang = ref({ pageIndex: nho?.trang ?? 0, pageSize: nho?.coTrang ?? (coTrangChuan(props.coTrang) || CO_TRANG_MAC_DINH) })
const trangOptions = { getPaginationRowModel: getPaginationRowModel(), autoResetPageIndex: false }
watch([tim, locCot, () => props.dong], () => {
  const p = trangCho !== null && props.dong.length ? trangCho : 0
  if (props.dong.length) trangCho = null
  phanTrang.value = { ...phanTrang.value, pageIndex: p }
})
if (props.nhoLoc) {
  watch([tim, locCot, phanTrang], () => {
    ghiPhien(`gtdd_bang:${props.nhoLoc}`, { tim: tim.value, loc: locCot.value, trang: trangCho ?? phanTrang.value.pageIndex,
      co_trang: phanTrang.value.pageSize })
  }, { deep: true })
}
const luaChonCoTrang = computed<{ label: string; value: number }[]>(() => CO_TRANG.map(n => ({ label: chuI18n('bang.co_trang', { so: n }), value: n })))

// ---- số dòng sau lọc (đếm qua bảng của UTable) → câu số dòng, số trang
const dongLoc = computed<T[]>(() => {
  void tim.value; void locCot.value; void hienCot.value
  return bang.value?.tableApi?.getPrePaginationRowModel().rows.map(r => r.original) ?? props.dong
})
const soTrang = computed(() => Math.max(1, Math.ceil(dongLoc.value.length / phanTrang.value.pageSize)))
watch(soTrang, n => { if (phanTrang.value.pageIndex >= n) phanTrang.value = { ...phanTrang.value, pageIndex: n - 1 } })
const cau = computed(() => cauSoDong(phanTrang.value.pageIndex, chiaTrang.value ? phanTrang.value.pageSize : 0, dongLoc.value.length, props.dong.length))
const hienPhanTrang = computed(() => chiaTrang.value && props.dong.length > CO_TRANG[0])

// ---- thanh công cụ
const coTim = computed(() => !props.khongTim && !props.keoTha && props.dong.length > NGUONG_TIM)
const coMenuCot = computed(() => cotDuLieu.value.length > NGUONG_AN_COT)
const coThanh = computed(() => coTim.value || coMenuCot.value || cotLoc.value.length > 0 || (!!props.tenCsv && props.dong.length > 0) || !!slots['cong-cu'])

function taiCsv() {
  const cot = cotDuLieu.value.filter(c => hienCot.value[c.khoa] !== false)
  const blob = new Blob([noiDungCsv(cot, dongLoc.value)], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  const n = new Date(); const p2 = (x: number) => String(x).padStart(2, '0')
  a.download = `${props.tenCsv || 'bang'}_${n.getFullYear()}-${p2(n.getMonth() + 1)}-${p2(n.getDate())}_${p2(n.getHours())}${p2(n.getMinutes())}.csv`  // ngày ISO cuối tên
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), TRE_THU_HOI_URL_MS)
}

const sapTheo = (id: string) => bang.value?.tableApi?.getColumn(id)?.getIsSorted() || false
function bamTieuDe(id: string) {
  bang.value?.tableApi?.getColumn(id)?.toggleSorting(undefined, false)
}
function iconSap(id: string) {
  const s = sapTheo(id)
  return bieuTuong(s === 'asc' ? 'sap_tang' : s === 'desc' ? 'sap_giam' : 'sap_xep')
}

// ---- kéo thả đổi thứ tự dòng: SortableJS trên <tbody>; thả xong trả DOM về chỗ cũ rồi phát thứ tự mới để Vue tự vẽ lại theo dữ liệu
let keo: Sortable | null = null
function boKeo() {
  keo?.destroy()
  keo = null
}
watch(() => [props.keoTha, bang.value?.tableRef] as const, ([bat, tb]) => {
  boKeo()
  const than = bat ? tb?.querySelector('tbody') : null
  if (!than) return
  keo = Sortable.create(than, {
    handle: '.gtdd-bdl-tay-keo', animation: 150, forceFallback: true,
    onEnd: e => {
      const tu = e.oldIndex ?? -1, den = e.newIndex ?? -1
      if (tu === den || tu < 0 || den < 0) return
      e.item.remove()
      e.from.insertBefore(e.item, e.from.children[tu] ?? null)
      emit('sap-lai', doiCho(props.dong, tu, den))
    },
  })
}, { immediate: true, flush: 'post' })
onBeforeUnmount(boKeo)

const META = computed(() => ({ class: { tr: (row: Row<T>) => props.lopDong?.(row.original) ?? '' } }))
const chonDongBang = computed(() => (props.onBam ? (_e: Event, row: Row<T>) => props.onBam!(row.original) : undefined))
const kieuCao = computed(() => (!props.cao ? undefined : { maxHeight: typeof props.cao === 'number' ? `${props.cao}px` : props.cao }))
const UI = computed(() => ({
  th: 'py-1.5 px-2.5 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]',
  td: `py-1.5 px-2.5 text-sm ${props.xuongDong ? 'whitespace-pre-line [overflow-wrap:anywhere] align-top' : 'whitespace-nowrap'}`,
  tr: 'hover:bg-[var(--gtdd-nen-re-bang)]',
}))
</script>

<template>
  <div class="gtdd-bdl flex min-w-0 flex-col gap-2" :aria-busy="dangTai || undefined">
    <div v-if="coThanh" class="flex flex-wrap items-center gap-2">
      <UInput v-if="coTim" v-model="tim" :icon="bieuTuong('search')" :placeholder="chuI18n('bang.tim')" size="sm" class="w-56" :aria-label="chuI18n('bang.tim')" />
      <template v-for="c in cotLoc" :key="c.khoa">
        <USelectMenu v-if="c.loc === 'chon'" :model-value="(giaTriLoc(c.khoa) as string[] | undefined) ?? []" :items="luaChonLoc[c.khoa]" multiple
                     :placeholder="c.nhan" size="sm" class="w-48" :aria-label="chuI18n('bang.loc_theo', { cot: c.nhan })"
                     @update:model-value="(v: string[]) => datLoc(c.khoa, v)" />
        <UInput v-else :model-value="chu(giaTriLoc(c.khoa))" :placeholder="c.nhan" size="sm" class="w-40" :aria-label="chuI18n('bang.loc_theo', { cot: c.nhan })"
                @update:model-value="(v: string | number) => datLoc(c.khoa, String(v))" />
      </template>
      <div class="ml-auto flex items-center gap-1">
        <UButton v-if="tenCsv && dong.length" :label="chuI18n('bang.tai_csv')" :icon="bieuTuong('tai')" color="neutral" variant="ghost" size="sm" @click="taiCsv" />
        <UDropdownMenu v-if="coMenuCot" :items="menuCot" :content="{ align: 'end' }" :ui="{ content: 'max-h-96 overflow-auto' }">
          <UTooltip :text="chuI18n('bang.an_hien_cot')">
            <UButton :icon="bieuTuong('view_column')" color="neutral" variant="ghost" size="sm" :aria-label="chuI18n('bang.an_hien_cot')" />
          </UTooltip>
        </UDropdownMenu>
        <slot name="cong-cu" />
      </div>
    </div>

    <UTable ref="bang" :data="dong" :columns="cotBang" :get-row-id="khoaCua" :meta="META" v-model:global-filter="tim" v-model:column-filters="locCot"
            v-model:column-visibility="hienCot" v-model:pagination="phanTrang" v-model:expanded="moRong" :row-pinning="ghimDong"
            :global-filter-options="timOptions" :pagination-options="chiaTrang ? trangOptions : undefined" :loading="dangTai"
            :sticky="cao ? 'header' : false" :on-select="chonDongBang" class="gtdd-bdl__khung" :style="kieuCao" :ui="UI">
      <template v-for="c in cot" :key="c.khoa" #[`${c.khoa}-header`]>
        <template v-if="c.thaoTac" />
        <UTooltip v-else :text="c.goiY" :disabled="!c.goiY">
          <span v-if="c.khongSap || khongSapXep" :class="{ 'cursor-help': c.goiY }">{{ c.nhan }}</span>
          <UButton v-else :label="c.nhan" :icon="c.so ? iconSap(c.khoa) : undefined" :trailing-icon="c.so ? undefined : iconSap(c.khoa)"
                   color="neutral" variant="ghost" size="xs" class="-mx-2 gap-0.5 text-xs font-medium"
                   :ui="{ leadingIcon: !sapTheo(c.khoa) ? 'opacity-[var(--gtdd-do-mo-30)]' : '', trailingIcon: !sapTheo(c.khoa) ? 'opacity-[var(--gtdd-do-mo-30)]' : '' }"
                   :aria-label="chuI18n('bang.sap_xep_theo', { cot: c.nhan })" @click="bamTieuDe(c.khoa)" />
        </UTooltip>
      </template>
      <template v-for="c in cot" :key="`o-${c.khoa}`" #[`${c.khoa}-cell`]="{ row }">
        <slot v-if="slots[`o-${c.khoa}`]" :name="`o-${c.khoa}`" :dong="row.original" :vi-tri="row.index" />
        <template v-else>{{ chu(giaTriCot(row.original, c)) }}</template>
      </template>
      <template #__keo-cell>
        <UIcon :name="bieuTuong('drag_indicator')" class="gtdd-bdl-tay-keo size-5 cursor-grab text-[var(--gtdd-chu-phu)]" :aria-label="chuI18n('bang.keo_doi_thu_tu')" />
      </template>
      <template #__chon-header>
        <UTooltip :text="goiYChon" :disabled="!goiYChon">
          <UCheckbox :model-value="tatCa" :disabled="!chonDuocLoc.length" :label="nhanChon || undefined" :aria-label="chuI18n('bang.chon_moi_dong')"
                     :ui="{ label: 'text-xs font-medium' }" @update:model-value="(v: boolean | 'indeterminate') => chonTatCa(v === true)" />
        </UTooltip>
      </template>
      <template #__chon-cell="{ row }">
        <UCheckbox :model-value="chonSet.has(khoaCua(row.original, row.index))" :disabled="!chonDuoc(row.original)" :aria-label="chuI18n('bang.chon_dong', { dong: nhanDong(row.original) })"
                   @update:model-value="(v: boolean | 'indeterminate') => chonDong(row.original, v === true)" />
      </template>
      <template #__mo-cell="{ row }">
        <UButton v-if="moRongDuoc(row.original)" :icon="bieuTuong(row.getIsExpanded() ? 'keyboard_arrow_down' : 'chevron_right')" color="neutral" variant="ghost" size="xs"
                 :aria-expanded="row.getIsExpanded()" :aria-label="chuI18n(row.getIsExpanded() ? 'bang.thu_chi_tiet' : 'bang.mo_chi_tiet', { dong: nhanDong(row.original) })" @click="row.toggleExpanded()" />
      </template>
      <template v-if="coMoRong" #expanded="{ row }"><slot name="mo-rong" :dong="row.original" /></template>
      <template #empty>
        <slot name="trong"><UEmpty :icon="bieuTuong('inbox')" :title="trong || chuI18n('bang.trong_mac_dinh')" variant="naked" size="sm" /></slot>
      </template>
    </UTable>

    <div v-if="hienPhanTrang" class="flex flex-wrap items-center gap-2">
      <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
      <USelect :model-value="phanTrang.pageSize" :items="luaChonCoTrang" size="sm" class="w-40" :aria-label="chuI18n('bang.so_dong_moi_trang')"
               @update:model-value="(v: number) => (phanTrang = { pageIndex: 0, pageSize: v })" />
      <UPagination v-if="soTrang > 1" class="ml-auto" :page="phanTrang.pageIndex + 1" :total="dongLoc.length" :items-per-page="phanTrang.pageSize"
                   :sibling-count="1" show-edges size="sm" color="neutral" variant="ghost" active-color="primary" active-variant="solid"
                   :aria-label="chuI18n('chung.phan_trang')" @update:page="(p: number) => (phanTrang = { ...phanTrang, pageIndex: p - 1 })" />
    </div>
  </div>
</template>

<style scoped>
.gtdd-bdl__khung { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); }
/* Màn cảm ứng (#1049): nút / ô nhập trong bảng cao tối thiểu 40 px cho dễ chạm; ô chọn dòng giữ nguyên cỡ. */
@media (pointer: coarse) {
  .gtdd-bdl :deep(button:not([role="checkbox"])), .gtdd-bdl :deep(input:not([type="checkbox"])) { min-height: var(--gtdd-o-bang-cham-cao-toi-thieu); }
}
</style>
