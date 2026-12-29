<script setup lang="ts">
// Bảng lớn sửa được (EditableGrid — 10-tong-hop mục 2, đã xoá 17/12/2026; thay st.data_editor của trang Sổ theo dõi). UTable cuộn ảo (chỉ vẽ các dòng
// đang thấy — 500 dòng × 30 cột vẫn nhẹ), sửa theo KHÓA dòng (không theo vị trí), ô sửa bằng phần tử gốc <input> / <select> (nhận giá trị
// khi rời ô; ô gõ: Enter / ↓ sang ô cùng cột ở dòng kế, Shift+Enter / ↑ dòng trước — luoi-phim.ts; ô chọn giữ phím của nó), ô đã sửa
// chưa lưu tô nền và phủ lên giá trị sổ, cột khóa chỉ đọc, cột ghim trái, ẩn / hiện cột (menu ⫼, nhớ
// theo trình duyệt ở khóa `nhoCot`). Đệm do trang giữ (dem-sua.ts): bảng chỉ phát `sua(khoa, cot, moi, dong)`.
// Ô thêm của trang (Mở hồ sơ…): cột `rieng: true` + slot `#o-<khóa cột>`.
// 13/11/2026 (bảng dùng chung — "tất cả table phải có cột stt"): cột STT ghim đầu bảng (`sttDau` = số dòng của các trang trước, trang
// chia ở máy chủ); bấm tiêu đề cột phát `sap(cột)` — trang gửi lên máy chủ để sắp trên cả sổ, `sapTheo` là cột đang sắp để vẽ mũi tên.
// 18/11/2026 (gõ như Excel, như lưới Nhập đơn / chế độ Bảng của Rà soát OCR): ← → sang ô sửa được bên cạnh khi con trỏ chữ đã ở mép ô hoặc
// cả ô đang bôi đen (huongRoiO); Ctrl / ⌘ + D chép ô phía trên; Ctrl / ⌘ + V một khối nhiều ô (chép từ Excel) trải sang phải / xuống dưới
// trên các dòng đang có (luoi-dan.ts). Ô tìm theo data-dong / data-cot (dòng cuộn ảo không theo thứ tự DOM). Mọi thay đổi vẫn qua `sua`.
import { computed, ref, useTemplateRef, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { huongRoiO, laKhoiDan, tachDan } from '../nhap_don/bo-cuc'
import { ID_STT } from './bang/bang-du-lieu'
import { daSua, giaTriO, type DemSua } from './dem-sua'
import { cauDan, traiKhoi } from './luoi-dan'
import { huongDong } from './luoi-phim'

// Hình học bảng đợt 70 (#1049): TanStack Table / cuộn ảo nhận số trực tiếp (không đọc var() CSS)
// nên rộng cột STT, cao dòng ước lượng và đệm dòng cuộn ảo là hằng số JS đúng giá trị cũ.
const RONG_COT_STT = 56
const CAO_DONG_AO = 34
const DEM_DONG_AO = 8

export interface CotSua {
  khoa: string
  nhan: string
  sua?: boolean                 // sửa được
  luaChon?: string[] | null     // ô chọn (cho để trống)
  nhanGiaTri?: (v: string) => string   // nhãn hiển thị của giá trị (ô chọn / ô khóa); giá trị gửi/lưu giữ nguyên
  anSan?: boolean               // ẩn sẵn, bật lại ở menu cột
  ghim?: boolean                // ghim trái
  rieng?: boolean               // ô do trang vẽ (slot #o-<khoa>)
  rong?: number
  goiY?: string                 // tooltip tiêu đề cột
}

type Dong = Record<string, unknown>

const props = withDefaults(defineProps<{
  cot: CotSua[]; dong: Dong[]; khoaDong: string; dem: DemSua; cao?: string; nhoCot?: string; trong?: string; dangTai?: boolean
  oLoi?: Set<string>             // 'khóa|cột' cần tô đỏ (ô bị ghi ngoài của lần Lưu vừa lỗi)
  sttDau?: number                // STT dòng đầu trang = sttDau + 1
  sapTheo?: { cot: string; giam: boolean } | null   // có prop này (kể cả null) thì tiêu đề cột bấm được để sắp
}>(), { cao: 'max(var(--gtdd-khoang-320), calc(var(--gtdd-khoang-100-vh) - var(--gtdd-khoang-292)))', nhoCot: '', dangTai: false, oLoi: () => new Set<string>(),
  sttDau: 0, sapTheo: undefined })
const emit = defineEmits<{ sua: [khoa: string, cot: string, moi: string, dong: Dong]; sap: [cot: string] }>()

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
  id: ID_STT, header: 'STT', size: RONG_COT_STT, enableHiding: false,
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
// như cũ, mũi tên để nguyên. Ô chọn giữ phím của nó (↑ ↓ ← → đổi giá trị) — chỉ nhận Ctrl + D, dán.
const khung = useTemplateRef<HTMLElement>('khung')
const khoaCuaDong = (i: number) => String(props.dong[i]?.[props.khoaDong] ?? '')
/** Ô sửa được (input / select) của dòng `i` (vị trí trong `dong`), cột `cot` — chỉ ô đang vẽ. */
function timO(i: number, cot: string): HTMLInputElement | HTMLSelectElement | null {
  const ds = khung.value?.querySelectorAll<HTMLInputElement | HTMLSelectElement>(`.gtdd-o[data-dong="${i}"]`) ?? []
  return [...ds].find(o => o.dataset.cot === cot) ?? null
}
/** Ô sửa được kế bên trong cùng dòng (thứ tự trên màn hình), bỏ qua ô chỉ đọc. */
function oNgang(o: HTMLElement, huong: 1 | -1): HTMLInputElement | HTMLSelectElement | null {
  const ds = [...(o.closest('tr')?.querySelectorAll<HTMLInputElement | HTMLSelectElement>('input.gtdd-o, select.gtdd-o') ?? [])]
  const i = ds.indexOf(o as HTMLInputElement)
  return i < 0 ? null : ds[i + huong] ?? null
}
function vaoO(o: HTMLInputElement | HTMLSelectElement) {
  o.focus()
  if (o instanceof HTMLInputElement) o.select()
}
/** Ctrl + D: ô (i, cot) nhận giá trị đang hiện của ô cùng cột ở dòng trên (kể cả giá trị chưa lưu). */
function chepTren(i: number, cot: string, o: HTMLInputElement | HTMLSelectElement) {
  const tren = props.dong[i - 1], d = props.dong[i]
  if (!tren || !d || khoaCuaDong(i) === '') return
  const v = giaTriO(props.dem, khoaCuaDong(i - 1), tren, cot)
  o.value = v
  emit('sua', khoaCuaDong(i), cot, v, d)
  if (o instanceof HTMLInputElement) o.select()
}
function phimO(e: KeyboardEvent, i: number, cot: string) {
  if (e.isComposing) return                             // đang gõ dấu tiếng Việt: Enter là chốt chữ
  const o = e.target as HTMLInputElement | HTMLSelectElement
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd') {
    e.preventDefault()                                  // trình duyệt: Ctrl / ⌘ + D = đánh dấu trang
    chepTren(i, cot, o)
    return
  }
  if (!(o instanceof HTMLInputElement)) return          // ô chọn giữ phím của nó
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const ngang = huongRoiO(e.key, o.selectionStart, o.selectionEnd, o.value.length)
    const den = ngang ? oNgang(o, ngang) : null
    if (!den) return
    e.preventDefault()
    vaoO(den)
    return
  }
  const huong = huongDong(e)
  if (!huong) return
  const den = timO(i + huong, cot)
  if (den) {
    e.preventDefault()
    vaoO(den)
  } else if (e.key === 'Enter') o.blur()
}
/** Ctrl + V một khối nhiều ô: trải sang các cột sửa được đang hiện, xuống các dòng đang có; một ô thì để ô tự dán như thường. */
function dan(e: ClipboardEvent, i: number, cot: string) {
  const khoi = tachDan(e.clipboardData?.getData('text/plain') ?? '')
  if (!laKhoiDan(khoi)) return
  e.preventDefault()
  const cotSua = props.cot.filter(c => c.sua && !c.rieng && hienCot.value[c.khoa] !== false)
  const kq = traiKhoi(khoi, i, props.dong.length, cot, cotSua, j => khoaCuaDong(j) === '')
  for (const x of kq.o) {
    const d = props.dong[x.dong]!
    emit('sua', khoaCuaDong(x.dong), x.cot, x.moi, d)
    const o = timO(x.dong, x.cot)
    if (o && o !== e.target) o.value = x.moi
  }
  const dau = kq.o.find(x => x.dong === i && x.cot === cot)
  if (dau) (e.target as HTMLInputElement | HTMLSelectElement).value = dau.moi
  thongBao(cauDan(kq), kq.boDanhMuc || kq.ngoaiBang ? 'warning' : 'success')
}

const theoKhoa = computed(() => Object.fromEntries(props.cot.map(c => [c.khoa, c])))
</script>

<template>
  <div ref="khung" class="gtdd-luoi flex flex-col gap-1" :aria-busy="dangTai || undefined">
    <div class="flex justify-end">
      <UDropdownMenu :items="menuCot" :content="{ align: 'end' }" :ui="{ content: 'max-h-96 overflow-auto' }">
        <UTooltip :text="chu('bang.an_hien_cot')">
          <UButton :icon="bieuTuong('view_column')" color="neutral" variant="ghost" size="sm" :aria-label="chu('bang.an_hien_cot')" />
        </UTooltip>
      </UDropdownMenu>
    </div>
    <UTable :data="dong" :columns="cotBang" :get-row-id="khoaCua" :virtualize="{ estimateSize: CAO_DONG_AO, overscan: DEM_DONG_AO }" sticky="header"
            :watch-options="{ deep: false }" v-model:column-visibility="hienCot" :column-pinning="ghim" :loading="dangTai"
            :empty="trong ?? chu('bang.khong_dong')" class="gtdd-luoi__khung" :style="{ height: cao }"
            :ui="{ th: 'py-1.5 px-2 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'p-0 text-sm whitespace-nowrap' }">
      <template v-for="c in cot" :key="c.khoa" #[`${c.khoa}-header`]>
        <span class="inline-flex items-center gap-0.5">
          <UTooltip v-if="c.goiY" :text="c.goiY"><span class="cursor-help">{{ c.nhan }}</span></UTooltip>
          <span v-else>{{ c.nhan }}</span>
          <UButton v-if="sapDuoc && !c.rieng" :icon="iconSap(c.khoa)" color="neutral" variant="ghost" size="xs" square class="p-0"
                   :ui="{ leadingIcon: sapTheo?.cot !== c.khoa ? 'opacity-[var(--gtdd-do-mo-30)]' : '' }" :aria-label="chu('bang.sap_xep_theo', { cot: c.nhan })"
                   @click="emit('sap', c.khoa)" />
        </span>
      </template>
      <template v-for="c in cot" :key="`o-${c.khoa}`" #[`${c.khoa}-cell`]="{ row }">
        <slot v-if="c.rieng" :name="`o-${c.khoa}`" :dong="row.original" />
        <!-- dòng không có khóa (Mã tờ-thửa trống: dòng gõ tay dưới bảng, GCN chưa có tờ/thửa ở HỒ SƠ OCR) chỉ đọc: đệm theo khóa ''
             sẽ dùng chung cho mọi dòng như vậy và máy chủ từ chối cả lô (11/11/2026) -->
        <UTooltip v-else-if="theoKhoa[c.khoa]?.sua && String(row.original[khoaDong] ?? '') === ''"
                  :text="chu('bang.khong_ma_to_thua')">
          <span class="gtdd-o gtdd-o--khoa">{{ c.nhanGiaTri ? c.nhanGiaTri(String(row.original[c.khoa] ?? '')) : row.original[c.khoa] ?? '' }}</span>
        </UTooltip>
        <template v-else-if="theoKhoa[c.khoa]?.sua">
          <select v-if="c.luaChon" class="gtdd-o" :class="{ 'gtdd-o--da-sua': daSua(dem, String(row.original[khoaDong] ?? ''), c.khoa),
                                                    'gtdd-o--loi': oLoi.has(`${row.original[khoaDong] ?? ''}|${c.khoa}`) }"
                  :value="giaTriO(dem, String(row.original[khoaDong] ?? ''), row.original, c.khoa)" :aria-label="c.nhan"
                  :data-dong="row.index" :data-cot="c.khoa"
                  @change="datGiaTri(row.original, c.khoa, $event)" @keydown="phimO($event, row.index, c.khoa)"
                  @paste="dan($event, row.index, c.khoa)">
            <option value="" />
            <option v-for="x in c.luaChon" :key="x" :value="x">{{ c.nhanGiaTri ? c.nhanGiaTri(x) : x }}</option>
          </select>
          <input v-else class="gtdd-o" :class="{ 'gtdd-o--da-sua': daSua(dem, String(row.original[khoaDong] ?? ''), c.khoa),
                                           'gtdd-o--loi': oLoi.has(`${row.original[khoaDong] ?? ''}|${c.khoa}`) }"
                 :value="giaTriO(dem, String(row.original[khoaDong] ?? ''), row.original, c.khoa)" :aria-label="c.nhan"
                 :data-dong="row.index" :data-cot="c.khoa"
                 @change="datGiaTri(row.original, c.khoa, $event)" @keydown="phimO($event, row.index, c.khoa)"
                 @paste="dan($event, row.index, c.khoa)" />
        </template>
        <span v-else class="gtdd-o gtdd-o--khoa">{{ row.original[c.khoa] ?? '' }}</span>
      </template>
      <template #empty><UEmpty :icon="bieuTuong('inbox')" :title="trong" variant="naked" size="sm" /></template>
    </UTable>
  </div>
</template>

<style scoped>
/* scroll-padding-top: ô nhận tiêu điểm bằng phím ↑ không nằm khuất dưới hàng tiêu đề dính (12/11/2026) */
.gtdd-luoi__khung { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); scroll-padding-top: var(--gtdd-khoang-36); }
.gtdd-o { display: block; width: var(--gtdd-khoang-100-phan-tram); min-width: var(--gtdd-o-luoi-rong-toi-thieu); height: var(--gtdd-khoang-33); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-8); background: transparent; border: var(--gtdd-khoang-0); outline: var(--gtdd-khoang-0);
  font: inherit; color: inherit; line-height: var(--gtdd-khoang-33); overflow: hidden; text-overflow: ellipsis; }
.gtdd-o:focus { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--gtdd-chinh); background: var(--gtdd-nen); }
.gtdd-o--khoa { color: var(--gtdd-bieu-tuong); }
:deep(.gtdd-o-stt) { padding: var(--gtdd-khoang-0) var(--gtdd-khoang-8); text-align: right; color: var(--gtdd-chu-phu); font-variant-numeric: tabular-nums; }
.gtdd-o--da-sua { background: var(--gtdd-nen-o-da-sua); }
.gtdd-o--loi { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--ui-error); }
/* Màn cảm ứng (#1049 đợt 2 còn thiếu): ô nhập / ô chọn trong lưới cao 40 px cho dễ chạm, như BangDuLieu. */
@media (pointer: coarse) {
  .gtdd-o { height: var(--gtdd-khoang-40); line-height: var(--gtdd-khoang-40); }
}
</style>
