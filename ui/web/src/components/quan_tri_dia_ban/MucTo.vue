<script setup lang="ts">
// Mục Tờ bản đồ của trang Quản trị (13/11/2026) — hai tab của địa bàn ĐANG LÀM:
//   Bảng tờ: UTable CHỈ ĐỌC, mỗi tờ bản đồ một dòng (tờ đã đọc ở mục Bộ bản đồ + tờ đã gán cho thôn — GET /to): thôn có tờ (tờ chung
//     thuộc nhiều thôn), bộ bản đồ đã đọc tờ, tờ ghi trên GCN cũ theo bảng quy đổi, cột thao tác Gán thôn mở hộp tích các thôn của tờ.
//     Nút Thêm tờ (tờ chưa đọc bản đồ) mở hộp gõ số tờ / dãy tờ + tích thôn. Hàng ô số + ô Lọc (chưa gán thôn, tờ chung, chưa đọc bản
//     đồ) + ô Tìm. Lưu trong hộp ghi NGAY (PUT /to gửi cả bảng đã áp lần gán — máy chủ ghi lại tờ của MỌI thôn vào thon.json; cùng dữ
//     liệu với cột Tờ bản đồ ở mục Thôn / TDP, đây là chiều ngược).
//   Quy đổi tờ: bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính (TabQuyDoiTo).
// Lệnh ghi qua cổng ngữ cảnh (tab trình duyệt khác đổi địa bàn → 409); đang chạy việc → nút khóa (máy chủ cũng 423).
import { computed, onMounted, ref } from 'vue'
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
import { demTo, docDayTo, ganThon, LOC, locTo, thanGuiTo, type DongTo, type LocTo } from './to-ban-do'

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
const loc = ref<LocTo>('tat_ca')
const tim = ref('')

function nhan(d: { dong: DongTo[]; thon: string[] }) {
  ds.value = d.dong
  thon.value = d.thon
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

const dem = computed(() => demTo(ds.value))
const dongHien = computed(() => {
  const hien = new Set(locTo(ds.value, loc.value, tim.value))
  return ds.value.filter(d => hien.has(d.to))
})
const luaChonLoc = computed(() => LOC.map(l => ({ label: `${l.nhan} (${dem.value[l.ma]})`, value: l.ma })))
const COT = computed<TableColumn<DongTo>[]>(() => [
  { accessorKey: 'to', header: 'Tờ', size: 70 },
  { id: 'thon', header: chuThon(props.capXa), size: 360 },
  { id: 'bo', header: 'Bản đồ đã đọc', size: 200 },
  { id: 'tu', header: 'Tờ trên GCN cũ', size: 200 },
  { id: 'thao_tac', header: '', size: 130 },
])

// ---- hộp Gán thôn (một tờ có sẵn) / Thêm tờ (tờ chưa có trong bảng: gõ số tờ, dãy tờ)
const hop = ref<{ to: string | null; chuoi: string; thon: string[] } | null>(null)
const mo = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
const loiHop = ref('')
function moGan(d: DongTo) {
  loiHop.value = ''
  hop.value = { to: d.to, chuoi: '', thon: [...d.thon] }
}
function moThem() {
  loiHop.value = ''
  hop.value = { to: null, chuoi: '', thon: [] }
}
const toCuaHop = computed(() => (!hop.value ? { to: [], loi: [] } : hop.value.to !== null ? { to: [hop.value.to], loi: [] } : docDayTo(hop.value.chuoi)))
const khoaLuu = computed(() => !hop.value || dangChay.value || !toCuaHop.value.to.length || !!toCuaHop.value.loi.length
  || (hop.value.to === null && !hop.value.thon.length))
const luu = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  loiHop.value = ''
  const thuTu = thon.value.filter(t => h.thon.includes(t))                    // giữ thứ tự của danh sách thôn
  const cacTo = toCuaHop.value.to
  try {
    nhan(await api.put<{ dong: DongTo[]; thon: string[] }>('/api/quan-tri-dia-ban/to', thanGuiTo(ganThon(ds.value, cacTo, thuTu))))
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) {
      loiHop.value = e.loi
      return
    }
    throw e
  }
  hop.value = null
  thongBao(h.to !== null ? `Đã lưu thôn của tờ ${h.to}.` : `Đã thêm ${cacTo.length} tờ.`, 'success')
  emit('doi')
})
/** Bảng quy đổi vừa lưu: cột Tờ trên GCN cũ đổi theo — đọc lại bảng tờ. */
function sauQuyDoi() {
  void nap()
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
            <Metric nhan="Tờ bản đồ" :gia-tri="dem.tat_ca" goi-y="Tờ đã đọc ở mục Bộ bản đồ và tờ đã gán cho thôn" />
            <Metric nhan="Đã gán thôn" :gia-tri="dem.da_gan" />
            <Metric nhan="Chưa gán thôn" :gia-tri="dem.chua_gan" goi-y="Thửa của tờ chưa gán không về thôn nào ở trang Tiến độ, Báo cáo ngày" />
            <Metric nhan="Tờ chung nhiều thôn" :gia-tri="dem.chung" goi-y="Thửa của tờ chung tính cho mọi thôn có tờ đó" />
            <Metric nhan="Chưa đọc bản đồ" :gia-tri="dem.chua_doc" goi-y="Tờ đã gán thôn nhưng chưa đọc file bản đồ ở mục Bộ bản đồ" />
          </div>
          <UAlert v-if="!thon.length" color="neutral" variant="subtle"
                  description="Địa bàn chưa có thôn nào — khai danh sách thôn ở mục Thôn / TDP rồi mới gán tờ cho thôn." />
          <div class="flex flex-wrap items-end gap-2">
            <UFormField label="Lọc"><USelect v-model="loc" :items="luaChonLoc" class="w-56" /></UFormField>
            <UFormField label="Tìm" class="min-w-48 flex-1">
              <UInput v-model="tim" :icon="bieuTuong('search')" placeholder="Số tờ, tên thôn, tờ cũ" class="w-full" />
            </UFormField>
            <UButton label="Thêm tờ" :icon="bieuTuong('add')" color="primary" :disabled="dangChay || !thon.length" @click="moThem" />
          </div>
          <UTable :data="dongHien" :columns="COT" :get-row-id="(d: DongTo) => d.to" :virtualize="{ estimateSize: 41, overscan: 8 }"
                  sticky="header" class="gtdd-qt-bang" :style="{ maxHeight: 'max(320px, calc(100vh - 430px))' }"
                  :ui="{ th: 'py-1.5 px-3 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'py-1.5 px-3 text-sm' }">
            <template #to-cell="{ row }"><span class="font-medium tabular-nums">{{ row.original.to }}</span></template>
            <template #thon-cell="{ row }">
              <div v-if="row.original.thon.length" class="flex flex-wrap gap-1">
                <UBadge v-for="t in row.original.thon" :key="t" :label="t" color="neutral" variant="subtle" size="sm" />
              </div>
              <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa gán</span>
            </template>
            <template #bo-cell="{ row }">
              <span v-if="row.original.bo.length">{{ row.original.bo.join(', ') }}</span>
              <UBadge v-else label="Chưa đọc" color="neutral" variant="outline" size="sm" />
            </template>
            <template #tu-cell="{ row }"><span class="text-[var(--gtdd-chu-phu)]">{{ row.original.tu.join(' · ') }}</span></template>
            <template #thao_tac-cell="{ row }">
              <div class="flex justify-end">
                <UButton label="Gán thôn" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay || !thon.length"
                         :aria-label="`Gán thôn cho tờ ${row.original.to}`" @click="moGan(row.original)" />
              </div>
            </template>
            <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Không có tờ nào khớp." variant="naked" size="sm" /></template>
          </UTable>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            Đang hiện {{ dongHien.length }} / {{ dem.tat_ca }} tờ. Gán cả một dãy tờ cho một thôn thì sửa thôn đó ở mục Thôn / TDP (gõ ví dụ
            234-236) sẽ nhanh hơn.
          </p>
        </template>

        <UModal v-model:open="mo" :title="hop?.to != null ? `Gán thôn cho tờ ${hop.to}` : 'Thêm tờ'" :ui="{ content: 'max-w-md' }">
          <template #body>
            <div v-if="hop" class="flex flex-col gap-3">
              <UFormField v-if="hop.to === null" label="Số tờ" help="Tờ chưa có trong bảng (chưa đọc bản đồ). Nhiều tờ cách nhau dấu phẩy, dãy liền ghi 260-262."
                          :error="toCuaHop.loi.length ? `Không đọc được: ${toCuaHop.loi.join(', ')}` : undefined">
                <UInput v-model="hop.chuoi" placeholder="251, 260-262" class="w-full" />
              </UFormField>
              <UFormField :label="`${chuThon(capXa)} có tờ này`" help="Tờ chung thì tích mọi thôn có tờ đó — thửa của tờ tính cho từng thôn. Bỏ hết dấu tích = tờ không gán cho thôn nào.">
                <UCheckboxGroup v-model="hop.thon" :items="thon" class="gtdd-qt-o-tich" />
              </UFormField>
              <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
            </div>
          </template>
          <template #footer>
            <div class="flex w-full gap-2">
              <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="khoaLuu" :loading="luu.dang.value" @click="luu.chay()" />
              <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
            </div>
          </template>
        </UModal>
      </div>
    </template>
    <template #quy_doi><TabQuyDoiTo @doi="sauQuyDoi" /></template>
  </UTabs>
</template>

<style scoped>
.gtdd-qt-o-tich :deep(fieldset) { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 16px; }
</style>
