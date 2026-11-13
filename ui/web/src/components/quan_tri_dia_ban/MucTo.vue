<script setup lang="ts">
// Mục Tờ bản đồ của giao diện quản trị địa bàn (13/11/2026) — hai tab của địa bàn ĐANG LÀM:
//   Bảng tờ: mỗi tờ bản đồ một dòng (tờ đã đọc ở trang Bản đồ + tờ đã gán cho thôn — GET /to): cột thôn có tờ (chọn nhiều — tờ chung
//     thuộc nhiều thôn), bộ bản đồ đã đọc tờ, tờ ghi trên GCN cũ theo bảng quy đổi. Hàng ô số + bộ lọc (chưa gán thôn, tờ chung, chưa
//     đọc bản đồ) + ô tìm; ô Thêm tờ cho tờ chưa đọc bản đồ. Bảng lọc theo trạng thái lúc bấm lọc — tờ vừa gán không biến mất giữa
//     chừng. Lưu (PUT /to) ghi lại tờ của MỌI thôn vào thon.json (cùng dữ liệu với cột Tờ bản đồ ở mục Thôn / TDP — đây là chiều ngược).
//   Quy đổi tờ: bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính (TabQuyDoiTo).
// Lệnh ghi qua cổng ngữ cảnh (tab khác đổi địa bàn → 409); đang chạy việc → nút Lưu khóa (máy chủ cũng 423).
import { computed, onMounted, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon } from '../chung/cap-don-vi'
import Metric from '../chung/Metric.vue'
import TabQuyDoiTo from './TabQuyDoiTo.vue'
import { demTo, docDayTo, LOC, locTo, thanGuiTo, themTo, type DongTo, type LocTo } from './to-ban-do'

const props = defineProps<{ capXa?: string }>()
const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const dangChay = computed(() => !!(v.tt?.dang_chay ?? trangThai.nguCanh?.dang_chay))

const TABS = [{ label: 'Bảng tờ', value: 'bang', slot: 'bang' as const }, { label: 'Quy đổi tờ', value: 'quy_doi', slot: 'quy_doi' as const }]
const tab = ref('bang')

const ds = ref<DongTo[]>([])
const thon = ref<string[]>([])
const loiNap = ref('')
const daNap = ref(false)
const goc = ref('')
const loc = ref<LocTo>('tat_ca')
const tim = ref('')
const hien = ref<Set<string>>(new Set())          // số tờ của các dòng đang hiện — chỉ tính lại khi đổi lọc / tìm / nạp, không theo từng lần gán
const oThem = ref('')

function tinhHien() {
  hien.value = new Set(locTo(ds.value, loc.value, tim.value))
}
function nhan(d: { dong: DongTo[]; thon: string[] }) {
  ds.value = d.dong
  thon.value = d.thon
  goc.value = JSON.stringify(thanGuiTo(d.dong))
  tinhHien()
}
async function nap() {
  loiNap.value = ''
  try {
    nhan(await api.get<{ dong: DongTo[]; thon: string[] }>('/api/quan-tri-dia-ban/to'))
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng tờ bản đồ.'
  }
}
onMounted(nap)
watch([loc, tim], tinhHien)

const dem = computed(() => demTo(ds.value))
const dongHien = computed(() => ds.value.filter(d => hien.value.has(d.to)))
const daDoi = computed(() => daNap.value && JSON.stringify(thanGuiTo(ds.value)) !== goc.value)
const luaChonLoc = computed(() => LOC.map(l => ({ label: `${l.nhan} (${dem.value[l.ma]})`, value: l.ma })))
const COT = computed<TableColumn<DongTo>[]>(() => [
  { accessorKey: 'to', header: 'Tờ', size: 70 },
  { id: 'thon', header: chuThon(props.capXa), size: 360 },
  { id: 'bo', header: 'Bản đồ đã đọc', size: 200 },
  { id: 'tu', header: 'Tờ trên GCN cũ', size: 200 },
])

function datThon(to: string, moi: string[]) {
  const thuTu = thon.value.filter(t => moi.includes(t))                       // giữ thứ tự của danh sách thôn
  ds.value = ds.value.map(d => (d.to === to ? { ...d, thon: thuTu } : d))
}
function them() {
  const { to, loi } = docDayTo(oThem.value)
  if (loi.length) {
    thongBao(`Không đọc được: ${loi.join(', ')} — ghi số tờ, dãy liền ghi 234-236.`, 'error')
    return
  }
  const r = themTo(ds.value, to)
  if (!r.moi.length) {
    thongBao(to.length ? 'Các tờ này đã có trong bảng.' : 'Gõ số tờ cần thêm.', 'info')
    return
  }
  ds.value = r.ds
  hien.value = new Set([...hien.value, ...r.moi])
  oThem.value = ''
  thongBao(`Đã thêm ${r.moi.length} tờ vào bảng — chọn thôn cho tờ rồi bấm Lưu (tờ không gán thôn nào thì không được ghi).`, 'info', 8)
}

const luu = useHanhDong(async () => {
  nhan(await api.put<{ dong: DongTo[]; thon: string[] }>('/api/quan-tri-dia-ban/to', thanGuiTo(ds.value)))
  thongBao('Đã lưu bảng tờ bản đồ.', 'success')
  emit('doi')
})
/** Bảng quy đổi vừa lưu: cột Tờ trên GCN cũ đổi theo — đọc lại bảng tờ, trừ khi bảng đang sửa dở (giữ phần đang sửa). */
function sauQuyDoi() {
  if (!daDoi.value) void nap()
  emit('doi')
}
</script>

<template>
  <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
    <template #bang>
      <div class="flex flex-col gap-3 pt-3">
        <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
        <template v-if="daNap">
          <div class="flex flex-wrap gap-3">
            <Metric nhan="Tờ bản đồ" :gia-tri="dem.tat_ca" goi-y="Tờ đã đọc ở trang Bản đồ và tờ đã gán cho thôn" />
            <Metric nhan="Đã gán thôn" :gia-tri="dem.da_gan" />
            <Metric nhan="Chưa gán thôn" :gia-tri="dem.chua_gan" goi-y="Thửa của tờ chưa gán không về thôn nào ở trang Tiến độ, Báo cáo ngày" />
            <Metric nhan="Tờ chung nhiều thôn" :gia-tri="dem.chung" goi-y="Thửa của tờ chung tính cho mọi thôn có tờ đó" />
            <Metric nhan="Chưa đọc bản đồ" :gia-tri="dem.chua_doc" goi-y="Tờ đã gán thôn nhưng chưa đọc file bản đồ ở trang Bản đồ" />
          </div>
          <UAlert v-if="!thon.length" color="neutral" variant="subtle"
                  description="Địa bàn chưa có thôn nào — khai danh sách thôn ở mục Thôn / TDP rồi mới gán tờ cho thôn." />
          <div class="flex flex-wrap items-end gap-2">
            <UFormField label="Lọc"><USelect v-model="loc" :items="luaChonLoc" class="w-56" /></UFormField>
            <UFormField label="Tìm" class="min-w-48 flex-1">
              <UInput v-model="tim" :icon="bieuTuong('search')" placeholder="Số tờ, tên thôn, tờ cũ" class="w-full" />
            </UFormField>
            <UFormField label="Thêm tờ chưa có trong bảng">
              <UFieldGroup>
                <UInput v-model="oThem" placeholder="251, 260-262" class="w-40" @keydown.enter="them" />
                <UButton label="Thêm tờ" :icon="bieuTuong('add')" color="neutral" variant="outline" @click="them" />
              </UFieldGroup>
            </UFormField>
          </div>
          <UTable :data="dongHien" :columns="COT" :get-row-id="(d: DongTo) => d.to" :virtualize="{ estimateSize: 41, overscan: 8 }"
                  sticky="header" class="gtdd-qt-bang" :style="{ maxHeight: 'max(320px, calc(100vh - 470px))' }"
                  :ui="{ th: 'py-1.5 px-3 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'py-1 px-3 text-sm' }">
            <template #to-cell="{ row }"><span class="font-medium tabular-nums">{{ row.original.to }}</span></template>
            <template #thon-cell="{ row }">
              <USelectMenu :model-value="row.original.thon" :items="thon" multiple :search-input="thon.length > 8" size="sm" class="w-full"
                           variant="ghost" placeholder="Chưa gán" :disabled="!thon.length"
                           :aria-label="`Thôn có tờ ${row.original.to}`" @update:model-value="datThon(row.original.to, $event as string[])" />
            </template>
            <template #bo-cell="{ row }">
              <span v-if="row.original.bo.length">{{ row.original.bo.join(', ') }}</span>
              <UBadge v-else label="Chưa đọc" color="neutral" variant="outline" size="sm" />
            </template>
            <template #tu-cell="{ row }"><span class="text-[var(--gtdd-chu-phu)]">{{ row.original.tu.join(' · ') }}</span></template>
            <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Không có tờ nào khớp." variant="naked" size="sm" /></template>
          </UTable>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            Đang hiện {{ dongHien.length }} / {{ dem.tat_ca }} tờ. Gán cả một dãy tờ cho một thôn thì gõ ở cột Tờ bản đồ của mục Thôn / TDP
            (ví dụ 234-236) sẽ nhanh hơn.
          </p>
          <div class="flex items-center gap-2">
            <UButton label="Lưu bảng tờ" color="primary" size="sm" :disabled="!daDoi || dangChay" :loading="luu.dang.value" @click="luu.chay()" />
            <UButton v-if="daDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="nap" />
            <span v-if="daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Bảng đã sửa, chưa lưu.</span>
          </div>
        </template>
      </div>
    </template>
    <template #quy_doi><TabQuyDoiTo @doi="sauQuyDoi" /></template>
  </UTabs>
</template>