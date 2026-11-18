<script setup lang="ts">
// Bảng lớn sửa được (EditableGrid — 10-tong-hop mục 2; thay st.data_editor của trang Sổ theo dõi). UTable cuộn ảo (chỉ vẽ các dòng
// đang thấy — 500 dòng × 30 cột vẫn nhẹ), sửa theo KHÓA dòng (không theo vị trí), ô sửa bằng phần tử gốc <input> / <select> (nhận giá trị
// khi rời ô; ô gõ: Enter / ↓ sang ô cùng cột ở dòng kế, Shift+Enter / ↑ dòng trước — luoi-phim.ts; ô chọn giữ phím của nó), ô đã sửa
// chưa lưu tô nền và phủ lên giá trị sổ, cột khóa chỉ đọc, cột ghim trái, ẩn / hiện cột (menu ⫼, nhớ
// theo trình duyệt ở khóa `nhoCot`). Đệm do trang giữ (dem-sua.ts): bảng chỉ phát `sua(khoa, cot, moi, dong)`.
// Ô thêm của trang (Mở hồ sơ…): cột `rieng: true` + slot `#o-<khóa cột>`.
// 13/11/2026 (bảng dùng chung — "tất cả table phải có cột stt"): cột STT ghim đầu bảng (`sttDau` = số dòng của các trang trước, trang
// chia ở máy chủ); bấm tiêu đề cột phát `sap(cột)` — trang gửi lên máy chủ để sắp trên cả sổ, `sapTheo` là cột đang sắp để vẽ mũi tên.
// 18/11/2026 (chế độ Bảng của Rà soát OCR — thêm, Sổ theo dõi không dùng): ô khóa riêng từng ô (`khoaO`), ô tô cam (`oCanh`), cột ô lịch
// (`kieu: 'ngay'`), `chon(khóa, cột)` khi ô sửa được nhận tiêu điểm, `day` = cao vừa khối cha. Ô chọn mà giá trị đang có ngoài danh sách
// thì giá trị đó đứng thêm một mục (trước đây ô hiện trống như chưa chọn).
import { computed, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { bieuTuong } from '../../bieu-tuong'
import { ID_STT } from './bang/bang-du-lieu'
import { daSua, giaTriO, type DemSua } from './dem-sua'
import { huongDong } from './luoi-phim'

export interface CotSua {
  khoa: string
  nhan: string
  sua?: boolean                 // sửa được
  luaChon?: string[] | null     // ô chọn (cho để trống)
  anSan?: boolean               // ẩn sẵn, bật lại ở menu cột
  ghim?: boolean                // ghim trái
  rieng?: boolean               // ô do trang vẽ (slot #o-<khoa>)
  rong?: number
  goiY?: string                 // tooltip tiêu đề cột
  kieu?: 'ngay'                 // ô lịch (giá trị yyyy-mm-dd)
}

type Dong = Record<string, unknown>

const props = withDefaults(defineProps<{
  cot: CotSua[]; dong: Dong[]; khoaDong: string; dem: DemSua; cao?: string; nhoCot?: string; trong?: string; dangTai?: boolean
  oLoi?: Set<string>             // 'khóa|cột' cần tô đỏ (ô bị ghi ngoài của lần Lưu vừa lỗi)
  sttDau?: number                // STT dòng đầu trang = sttDau + 1
  sapTheo?: { cot: string; giam: boolean } | null   // có prop này (kể cả null) thì tiêu đề cột bấm được để sắp
  khoaO?: Set<string>            // 'khóa|cột' chỉ đọc dù cột sửa được
  oCanh?: Set<string>            // 'khóa|cột' tô cam (cảnh báo, vẫn sửa được)
  day?: boolean                  // cao vừa khối cha (bỏ qua `cao`)
}>(), { cao: 'max(320px, calc(100vh - 292px))', nhoCot: '', trong: 'Không có dòng nào.', dangTai: false, oLoi: () => new Set<string>(),
  sttDau: 0, sapTheo: undefined, khoaO: () => new Set<string>(), oCanh: () => new Set<string>(), day: false })
const emit = defineEmits<{ sua: [khoa: string, cot: string, moi: string, dong: Dong]; sap: [cot: string]; chon: [khoa: string, cot: string] }>()

function docNho(): Record<string, boolean> | null {
  if (!props.nhoCot) return null
  try {
    const s = localStorage.getItem(props.nhoCot)
    return s ? JSON.parse(s) as Record<string, boolean> : null
  } catch {
    return null
  }
}

const hienCot = ref<Record<string, boolean>>(docNho() ?? Object.fromEntries(props.cot.filter(c => c.anSan).map(c => [c.khoa, false])))
watch(hienCot, v => {
  if (!props.nhoCot) return
  try { localStorage.setItem(props.nhoCot, JSON.stringify(v)) } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
}, { deep: true })

const ghim = computed(() => ({ left: [ID_STT, ...props.cot.filter(c => c.ghim).map(c => c.khoa)], right: [] as string[] }))

function khoaCua(d: Dong, i: number) {
  const k = d[props.khoaDong]
  return k === null || k === undefined ? `__${i}` : String(k)
}

const cotBang = computed<TableColumn<Dong>[]>(() => [{
  id: ID_STT, header: 'STT', size: 56, enableHiding: false,
  // rộng đúng `size` (cột ghim trái kế tiếp đặt left theo size — hẹp hơn thì cột Mở hồ sơ đè lên cột sau)
  meta: { class: { th: 'text-right w-14 min-w-14 max-w-14', td: 'gtdd-o-stt w-14 min-w-14 max-w-14' } },
  cell: ({ row, table }) => String(props.sttDau + table.getRowModel().rows.findIndex(r => r.id === row.id) + 1),
}, ...props.cot.map(c => ({
  id: c.khoa,
  accessorFn: (d: Dong) => d[c.khoa],
  header: c.nhan,
  size: c.rong,
  meta: { class: { td: c.sua ? 'gtdd-o-sua-td' : '' } },
}))])
const sapDuoc = computed(() => props.sapTheo !== undefined)
function iconSap(k: string) {
  const s = props.sapTheo
  return bieuTuong(s?.cot !== k ? 'sap_xep' : s.giam ? 'sap_giam' : 'sap_tang')
}

const menuCot = computed(() => [props.cot.filter(c => !c.rieng).map(c => ({
  label: c.nhan, type: 'checkbox' as const, checked: hienCot.value[c.khoa] !== false,
  onUpdateChecked: (v: boolean) => { hienCot.value = { ...hienCot.value, [c.khoa]: v } },
  onSelect: (e: Event) => e.preventDefault(),
}))])

function datGiaTri(d: Dong, cot: string, e: Event) {
  emit('sua', String(d[props.khoaDong] ?? ''), cot, (e.target as HTMLInputElement | HTMLSelectElement).value, d)
}

// 12/11/2026: Enter / ↓ sang ô gõ cùng cột ở dòng kế, Shift+Enter / ↑ dòng trước, bôi đen cả ô như lưới nhiều thửa của Nhập đơn (trước
// đó Enter chỉ nhả ô). Rời ô là ô tự ghi giá trị (sự kiện change). Dòng kế chưa vẽ (cuộn ảo, hết trang) hoặc ô đó khóa: Enter chỉ nhả ô
// như cũ, mũi tên để nguyên.
function phimO(e: KeyboardEvent) {
  const huong = huongDong(e)
  if (!huong) return
  const o = e.target as HTMLInputElement
  const td = o.closest('td')
  const tr = td?.parentElement
  const ke = (huong > 0 ? tr?.nextElementSibling : tr?.previousElementSibling) as HTMLTableRowElement | null | undefined
  const den = td ? ke?.cells?.[td.cellIndex]?.querySelector<HTMLInputElement>('input.gtdd-o') : null
  if (den) {
    e.preventDefault()
    den.focus()
    den.select()
  } else if (e.key === 'Enter') o.blur()
}

const theoKhoa = computed(() => Object.fromEntries(props.cot.map(c => [c.khoa, c])))
const khoaCuaDong = (d: Dong) => String(d[props.khoaDong] ?? '')
/** Mục của ô chọn: giá trị đang có ngoài danh sách đứng thêm một mục (máy đọc ghi chữ khác danh mục) — ô không hiện trống. */
function mucChon(ds: string[], hien: string) {
  return hien && !ds.includes(hien) ? [hien, ...ds] : ds
}
</script>

<template>
  <div class="gtdd-luoi flex flex-col gap-1" :class="{ 'gtdd-luoi--day': day }">
    <div class="flex justify-end">
      <UDropdownMenu :items="menuCot" :content="{ align: 'end' }" :ui="{ content: 'max-h-96 overflow-auto' }">
        <UTooltip text="Ẩn / hiện cột">
          <UButton :icon="bieuTuong('view_column')" color="neutral" variant="ghost" size="sm" aria-label="Ẩn / hiện cột" />
        </UTooltip>
      </UDropdownMenu>
    </div>
    <UTable :data="dong" :columns="cotBang" :get-row-id="khoaCua" :virtualize="{ estimateSize: 34, overscan: 8 }" sticky="header"
            :watch-options="{ deep: false }" v-model:column-visibility="hienCot" :column-pinning="ghim" :loading="dangTai"
            :empty="trong" class="gtdd-luoi__khung" :style="day ? undefined : { height: cao }"
            :ui="{ th: 'py-1.5 px-2 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'p-0 text-sm whitespace-nowrap' }">
      <template v-for="c in cot" :key="c.khoa" #[`${c.khoa}-header`]>
        <span class="inline-flex items-center gap-0.5">
          <UTooltip v-if="c.goiY" :text="c.goiY"><span class="cursor-help">{{ c.nhan }}</span></UTooltip>
          <span v-else>{{ c.nhan }}</span>
          <button v-if="sapDuoc && !c.rieng" type="button" class="inline-flex" :aria-label="`Sắp xếp theo ${c.nhan}`" @click="emit('sap', c.khoa)">
            <UIcon :name="iconSap(c.khoa)" class="size-4" :class="{ 'opacity-30': sapTheo?.cot !== c.khoa }" />
          </button>
        </span>
      </template>
      <template v-for="c in cot" :key="`o-${c.khoa}`" #[`${c.khoa}-cell`]="{ row }">
        <slot v-if="c.rieng" :name="`o-${c.khoa}`" :dong="row.original" />
        <!-- dòng không có khóa (Mã tờ-thửa trống: dòng gõ tay dưới bảng, GCN chưa có tờ/thửa ở HỒ SƠ OCR) chỉ đọc: đệm theo khóa ''
             sẽ dùng chung cho mọi dòng như vậy và máy chủ từ chối cả lô (11/11/2026) -->
        <UTooltip v-else-if="theoKhoa[c.khoa]?.sua && String(row.original[khoaDong] ?? '') === ''"
                  text="Không có Mã tờ-thửa — sửa trong Excel">
          <span class="gtdd-o gtdd-o--khoa">{{ row.original[c.khoa] ?? '' }}</span>
        </UTooltip>
        <span v-else-if="theoKhoa[c.khoa]?.sua && khoaO.has(`${khoaCuaDong(row.original)}|${c.khoa}`)" class="gtdd-o gtdd-o--khoa">
          {{ row.original[c.khoa] ?? '' }}</span>
        <template v-else-if="theoKhoa[c.khoa]?.sua">
          <select v-if="c.luaChon" class="gtdd-o" :class="{ 'gtdd-o--da-sua': daSua(dem, String(row.original[khoaDong] ?? ''), c.khoa),
                                                    'gtdd-o--loi': oLoi.has(`${row.original[khoaDong] ?? ''}|${c.khoa}`),
                                                    'gtdd-o--canh': oCanh.has(`${khoaCuaDong(row.original)}|${c.khoa}`) }"
                  :value="giaTriO(dem, String(row.original[khoaDong] ?? ''), row.original, c.khoa)" :aria-label="c.nhan"
                  @change="datGiaTri(row.original, c.khoa, $event)" @focus="emit('chon', khoaCuaDong(row.original), c.khoa)">
            <option value="" />
            <option v-for="x in mucChon(c.luaChon, giaTriO(dem, khoaCuaDong(row.original), row.original, c.khoa))" :key="x" :value="x">{{ x }}</option>
          </select>
          <input v-else class="gtdd-o" :class="{ 'gtdd-o--da-sua': daSua(dem, String(row.original[khoaDong] ?? ''), c.khoa),
                                           'gtdd-o--loi': oLoi.has(`${row.original[khoaDong] ?? ''}|${c.khoa}`),
                                           'gtdd-o--canh': oCanh.has(`${khoaCuaDong(row.original)}|${c.khoa}`) }"
                 :type="c.kieu === 'ngay' ? 'date' : undefined" :min="c.kieu === 'ngay' ? '1800-01-01' : undefined"
                 :max="c.kieu === 'ngay' ? '2100-12-31' : undefined"
                 :value="giaTriO(dem, String(row.original[khoaDong] ?? ''), row.original, c.khoa)" :aria-label="c.nhan"
                 @change="datGiaTri(row.original, c.khoa, $event)" @keydown="phimO" @focus="emit('chon', khoaCuaDong(row.original), c.khoa)" />
        </template>
        <span v-else class="gtdd-o gtdd-o--khoa">{{ row.original[c.khoa] ?? '' }}</span>
      </template>
      <template #empty><UEmpty :icon="bieuTuong('inbox')" :title="trong" variant="naked" size="sm" /></template>
    </UTable>
  </div>
</template>

<style scoped>
/* scroll-padding-top: ô nhận tiêu điểm bằng phím ↑ không nằm khuất dưới hàng tiêu đề dính (12/11/2026) */
.gtdd-luoi__khung { border: 1px solid var(--gtdd-vien); border-radius: 12px; scroll-padding-top: 36px; }
.gtdd-o { display: block; width: 100%; min-width: 7rem; height: 33px; padding: 0 8px; background: transparent; border: 0; outline: 0;
  font: inherit; color: inherit; line-height: 33px; overflow: hidden; text-overflow: ellipsis; }
.gtdd-o:focus { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); background: #fff; }
.gtdd-o--khoa { color: #4b5563; }
:deep(.gtdd-o-stt) { padding: 0 8px; text-align: right; color: var(--gtdd-chu-phu); font-variant-numeric: tabular-nums; }
.gtdd-o--da-sua { background: #fef3c7; }
.gtdd-o--loi { box-shadow: inset 0 0 0 2px #dc2626; }
.gtdd-o--canh { background: #ffedd5; box-shadow: inset 0 0 0 1px #f97316; }
.gtdd-luoi--day { height: 100%; min-height: 0; }
.gtdd-luoi--day .gtdd-luoi__khung { flex: 1 1 0; min-height: 0; }
</style>
