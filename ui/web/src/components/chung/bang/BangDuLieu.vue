<script setup lang="ts">
// Bảng dùng chung của cả giao diện (13/11/2026, người dùng: "tất cả table phải có cột stt" — mọi bảng cả chương trình — và "tham khảo các
// action có thể dùng với table … sử dụng cho toàn bộ project"): bọc UTable của Nuxt UI (TanStack Table). Mọi bảng đi qua đây (BangChiDoc,
// BangTinh là vỏ của nó) để cùng có:
//   - cột STT: số dòng đang hiện, đánh tiếp qua các trang, đánh lại khi lọc / sắp xếp;
//   - bấm tiêu đề cột để sắp xếp (tăng → giảm → thứ tự gốc; chữ theo tiếng Việt, số theo giá trị, ô trống luôn xuống cuối);
//   - ô Tìm trong bảng (khi hơn NGUONG_TIM dòng; không phân biệt dấu) và ô lọc riêng của cột khai `loc` ('chon' / 'chu');
//   - menu Ẩn / hiện cột (khi hơn NGUONG_AN_COT cột; nhớ theo trình duyệt nếu có `nhoCot`); nút Tải CSV (dòng / cột đang hiện);
//   - phân trang 20 / 50 / 100 dòng (mặc định CO_TRANG_MAC_DINH; `coTrang` 0 = không chia trang);
//   - tiêu đề dính khi bảng có chiều cao tối đa (`cao`), dòng tô khi rê chuột, trạng thái đang nạp (`dangTai`), khung trống;
//   - (tùy bảng) cột chọn dòng sau STT: `v-model:chon` = khóa các dòng đang chọn (`khoaDong`), `chonDuoc` = dòng nào chọn được, ô ở tiêu
//     đề chọn / bỏ mọi dòng chọn được trong các dòng đang lọc (mọi trang); ô do trang tự vẽ: slot `#o-<khoa cột>` nhận `{ dong }`;
//     gợi ý tiêu đề `Cot.goiY`, cột không sắp `Cot.khongSap`.
// Ô là văn bản thuần (không v-html). Logic thuần ở bang-du-lieu.ts.
import { computed, ref, useTemplateRef, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { getPaginationRowModel, type Row, type Table } from '@tanstack/vue-table'
import { bieuTuong } from '../../../bieu-tuong'
import type { Cot } from '../bang'
import {
  CO_TRANG, CO_TRANG_MAC_DINH, ID_CHON, ID_STT, NGUONG_AN_COT, NGUONG_TIM, cauSoDong, chu, giaTriKhac, giaTriSap, khop, noiDungCsv, soSanh, soThuTu,
  type Dong,
} from './bang-du-lieu'

const props = withDefaults(defineProps<{
  cot: Cot[]; dong: Dong[]
  cao?: number                  // chiều cao tối đa (px) rồi cuộn trong bảng, tiêu đề dính; 0 = cao theo nội dung
  tenCsv?: string               // có thì hiện nút Tải CSV (tên file không đuôi)
  trong?: string                // chữ khung trống
  dangTai?: boolean
  coTrang?: number              // số dòng mỗi trang lúc đầu; 0 = không chia trang
  xuongDong?: boolean           // ô tự xuống dòng (giữ dấu xuống dòng trong ô) thay vì một dòng
  nhoCot?: string               // khóa localStorage nhớ cột ẩn / hiện
  khoaDong?: string             // trường làm khóa dòng (chọn dòng, STT ổn định); bỏ trống = vị trí trong dong
  chon?: string[]               // có prop này thì có cột chọn dòng (v-model:chon)
  chonDuoc?: (d: Dong) => boolean
  nhanDong?: (d: Dong) => string // tên dòng cho ô chọn (đọc màn hình)
  goiYChon?: string             // chữ khi rê chuột lên ô chọn ở tiêu đề
  nhanChon?: string             // nhãn cột chọn, hiện cạnh ô chọn ở tiêu đề (ví dụ "Đổi")
}>(), { cao: 0, tenCsv: '', trong: 'Chưa có dữ liệu', dangTai: false, coTrang: CO_TRANG_MAC_DINH, xuongDong: false, nhoCot: '', khoaDong: '',
  chon: undefined, chonDuoc: () => true, nhanDong: () => 'dòng', goiYChon: '', nhanChon: '' })
const emit = defineEmits<{ 'update:chon': [string[]] }>()

const bang = useTemplateRef<{ tableApi?: Table<Dong> }>('bang')
const idDong = (d: Dong, i: number) => (props.khoaDong ? chu(d[props.khoaDong]) || `__${i}` : String(i))

// ---- chọn dòng (cột sau STT)
const coChon = computed(() => props.chon !== undefined)
const chonSet = computed(() => new Set(props.chon ?? []))
const chonDuocLoc = computed(() => dongLoc.value.filter(d => props.chonDuoc(d)).map(d => chu(d[props.khoaDong])))
const tatCa = computed<boolean | 'indeterminate'>(() => {
  const n = chonDuocLoc.value.filter(k => chonSet.value.has(k)).length
  return n === 0 ? false : n === chonDuocLoc.value.length ? true : 'indeterminate'
})
function chonTatCa(bat: boolean) {
  const loc = new Set(chonDuocLoc.value)
  emit('update:chon', bat ? [...new Set([...(props.chon ?? []), ...loc])] : (props.chon ?? []).filter(k => !loc.has(k)))
}
function chonDong(d: Dong, bat: boolean) {
  const k = chu(d[props.khoaDong])
  emit('update:chon', bat ? [...new Set([...(props.chon ?? []), k])] : (props.chon ?? []).filter(x => x !== k))
}

// ---- cột: STT + cột dữ liệu (sắp bằng giá trị đã chuẩn hóa, hiện bằng chữ gốc)
const cotBang = computed<TableColumn<Dong>[]>(() => [
  { id: ID_STT, header: 'STT', enableSorting: false, enableHiding: false, enableGlobalFilter: false,
    meta: { class: { th: 'w-12 text-right', td: 'text-right tabular-nums text-[var(--gtdd-chu-phu)]' } },
    cell: ({ row, table }) => {
      const p = table.getState().pagination
      return String(soThuTu(table.getRowModel().rows.findIndex(r => r.id === row.id), p?.pageIndex ?? 0, chiaTrang.value ? p?.pageSize ?? 0 : 0))
    } },
  ...(coChon.value ? [{ id: ID_CHON, enableSorting: false, enableHiding: false, enableGlobalFilter: false,
    meta: { class: { th: 'w-10 whitespace-nowrap', td: 'w-10' } } } as TableColumn<Dong>] : []),
  ...props.cot.map((c): TableColumn<Dong> => ({
    id: c.khoa,
    accessorFn: (d: Dong) => giaTriSap(d[c.khoa], c.so),
    header: c.nhan,
    sortUndefined: 'last',
    sortDescFirst: false,
    enableSorting: !c.khongSap,
    sortingFn: (a: Row<Dong>, b: Row<Dong>, id: string) => soSanh(a.getValue(id) as string | number, b.getValue(id) as string | number),
    filterFn: (r: Row<Dong>, id: string, v: unknown) => (Array.isArray(v) ? !v.length || v.includes(chu(r.original[id]).trim()) : khop(r.original[id], chu(v))),
    cell: ({ row }) => chu(row.original[c.khoa]),
    meta: { class: { th: c.so ? 'text-right' : '', td: c.so ? 'text-right tabular-nums whitespace-nowrap' : '' } },
  })),
])

// ---- tìm chung + lọc theo cột
const tim = ref('')
const locCot = ref<{ id: string; value: unknown }[]>([])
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
  globalFilterFn: (r: Row<Dong>, id: string, v: unknown) => khop(r.original[id], chu(v)),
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
const menuCot = computed(() => [props.cot.map(c => ({
  label: c.nhan, type: 'checkbox' as const, checked: hienCot.value[c.khoa] !== false,
  onUpdateChecked: (v: boolean) => { hienCot.value = { ...hienCot.value, [c.khoa]: v } },
  onSelect: (e: Event) => e.preventDefault(),
}))])

// ---- phân trang
const chiaTrang = computed(() => props.coTrang > 0)
const phanTrang = ref({ pageIndex: 0, pageSize: props.coTrang || CO_TRANG_MAC_DINH })
const trangOptions = { getPaginationRowModel: getPaginationRowModel(), autoResetPageIndex: false }
watch([tim, locCot, () => props.dong], () => { phanTrang.value = { ...phanTrang.value, pageIndex: 0 } })
const luaChonCoTrang: { label: string; value: number }[] = CO_TRANG.map(n => ({ label: `${n} dòng / trang`, value: n }))

// ---- số dòng sau lọc (đếm qua bảng của UTable) → câu số dòng, số trang
const dongLoc = computed<Dong[]>(() => {
  void tim.value; void locCot.value; void hienCot.value
  return bang.value?.tableApi?.getPrePaginationRowModel().rows.map(r => r.original) ?? props.dong
})
const soTrang = computed(() => Math.max(1, Math.ceil(dongLoc.value.length / phanTrang.value.pageSize)))
watch(soTrang, n => { if (phanTrang.value.pageIndex >= n) phanTrang.value = { ...phanTrang.value, pageIndex: n - 1 } })
const cau = computed(() => cauSoDong(phanTrang.value.pageIndex, chiaTrang.value ? phanTrang.value.pageSize : 0, dongLoc.value.length, props.dong.length))
const hienPhanTrang = computed(() => chiaTrang.value && props.dong.length > CO_TRANG[0])

// ---- thanh công cụ
const coTim = computed(() => props.dong.length > NGUONG_TIM)
const coMenuCot = computed(() => props.cot.length > NGUONG_AN_COT)
const coThanh = computed(() => coTim.value || coMenuCot.value || cotLoc.value.length > 0 || (!!props.tenCsv && props.dong.length > 0))

function taiCsv() {
  const cot = props.cot.filter(c => hienCot.value[c.khoa] !== false)
  const blob = new Blob([noiDungCsv(cot, dongLoc.value)], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${props.tenCsv || 'bang'}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}

const sapTheo = (id: string) => bang.value?.tableApi?.getColumn(id)?.getIsSorted() || false
function bamTieuDe(id: string) {
  bang.value?.tableApi?.getColumn(id)?.toggleSorting(undefined, false)
}
function iconSap(id: string) {
  const s = sapTheo(id)
  return bieuTuong(s === 'asc' ? 'sap_tang' : s === 'desc' ? 'sap_giam' : 'sap_xep')
}
const UI = computed(() => ({
  th: 'py-1.5 px-2.5 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]',
  td: `py-1.5 px-2.5 text-sm ${props.xuongDong ? 'whitespace-pre-line [overflow-wrap:anywhere] align-top' : 'whitespace-nowrap'}`,
  tr: 'hover:bg-[#fafafa]',
}))
</script>

<template>
  <div class="gtdd-bdl flex min-w-0 flex-col gap-2">
    <div v-if="coThanh" class="flex flex-wrap items-center gap-2">
      <UInput v-if="coTim" v-model="tim" :icon="bieuTuong('search')" placeholder="Tìm trong bảng" size="sm" class="w-56" aria-label="Tìm trong bảng" />
      <template v-for="c in cotLoc" :key="c.khoa">
        <USelectMenu v-if="c.loc === 'chon'" :model-value="(giaTriLoc(c.khoa) as string[] | undefined) ?? []" :items="luaChonLoc[c.khoa]" multiple
                     :placeholder="c.nhan" size="sm" class="w-48" :aria-label="`Lọc theo ${c.nhan}`"
                     @update:model-value="(v: string[]) => datLoc(c.khoa, v)" />
        <UInput v-else :model-value="chu(giaTriLoc(c.khoa))" :placeholder="c.nhan" size="sm" class="w-40" :aria-label="`Lọc theo ${c.nhan}`"
                @update:model-value="(v: string | number) => datLoc(c.khoa, String(v))" />
      </template>
      <div class="ml-auto flex items-center gap-1">
        <UButton v-if="tenCsv && dong.length" label="Tải CSV" :icon="bieuTuong('tai')" color="neutral" variant="ghost" size="sm" @click="taiCsv" />
        <UDropdownMenu v-if="coMenuCot" :items="menuCot" :content="{ align: 'end' }" :ui="{ content: 'max-h-96 overflow-auto' }">
          <UTooltip text="Ẩn / hiện cột">
            <UButton :icon="bieuTuong('view_column')" color="neutral" variant="ghost" size="sm" aria-label="Ẩn / hiện cột" />
          </UTooltip>
        </UDropdownMenu>
      </div>
    </div>

    <UTable ref="bang" :data="dong" :columns="cotBang" :get-row-id="idDong" v-model:global-filter="tim" v-model:column-filters="locCot"
            v-model:column-visibility="hienCot" v-model:pagination="phanTrang" :global-filter-options="timOptions"
            :pagination-options="chiaTrang ? trangOptions : undefined" :loading="dangTai" :sticky="cao ? 'header' : false"
            class="gtdd-bdl__khung" :style="cao ? { maxHeight: `${cao}px` } : undefined" :ui="UI">
      <template v-for="c in cot" :key="c.khoa" #[`${c.khoa}-header`]>
        <UTooltip :text="c.goiY" :disabled="!c.goiY">
          <span v-if="c.khongSap" :class="{ 'cursor-help': c.goiY }">{{ c.nhan }}</span>
          <button v-else type="button" class="inline-flex items-center gap-0.5 hover:text-[var(--gtdd-chu)]" :class="{ 'flex-row-reverse': c.so }"
                  :aria-label="`Sắp xếp theo ${c.nhan}`" @click="bamTieuDe(c.khoa)">
            {{ c.nhan }}<UIcon :name="iconSap(c.khoa)" class="size-4 shrink-0" :class="{ 'opacity-30': !sapTheo(c.khoa) }" />
          </button>
        </UTooltip>
      </template>
      <template v-for="c in cot" :key="`o-${c.khoa}`" #[`${c.khoa}-cell`]="{ row }">
        <slot v-if="$slots[`o-${c.khoa}`]" :name="`o-${c.khoa}`" :dong="row.original" />
        <template v-else>{{ chu(row.original[c.khoa]) }}</template>
      </template>
      <template #__chon-header>
        <UTooltip :text="goiYChon" :disabled="!goiYChon">
          <UCheckbox :model-value="tatCa" :disabled="!chonDuocLoc.length" :label="nhanChon || undefined" aria-label="Chọn mọi dòng đang hiện"
                     :ui="{ label: 'text-xs font-medium' }" @update:model-value="(v: boolean | 'indeterminate') => chonTatCa(v === true)" />
        </UTooltip>
      </template>
      <template #__chon-cell="{ row }">
        <UCheckbox :model-value="chonSet.has(chu(row.original[khoaDong]))" :disabled="!chonDuoc(row.original)" :aria-label="`Chọn ${nhanDong(row.original)}`"
                   @update:model-value="(v: boolean | 'indeterminate') => chonDong(row.original, v === true)" />
      </template>
      <template #empty><UEmpty :icon="bieuTuong('inbox')" :title="trong" variant="naked" size="sm" /></template>
    </UTable>

    <div v-if="hienPhanTrang" class="flex flex-wrap items-center gap-2">
      <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
      <USelect :model-value="phanTrang.pageSize" :items="luaChonCoTrang" size="sm" class="w-40" aria-label="Số dòng mỗi trang"
               @update:model-value="(v: number) => (phanTrang = { pageIndex: 0, pageSize: v })" />
      <UPagination v-if="soTrang > 1" class="ml-auto" :page="phanTrang.pageIndex + 1" :total="dongLoc.length" :items-per-page="phanTrang.pageSize"
                   :sibling-count="1" show-edges size="sm" color="neutral" variant="ghost" active-color="primary" active-variant="solid"
                   aria-label="Phân trang" @update:page="(p: number) => (phanTrang = { ...phanTrang, pageIndex: p - 1 })" />
    </div>
  </div>
</template>

<style scoped>
.gtdd-bdl__khung { border: 1px solid var(--gtdd-vien); border-radius: 12px; }
</style>
