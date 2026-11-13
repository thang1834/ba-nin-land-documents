<script setup lang="ts">
// Mục Tỉnh / thành phố của giao diện quản trị địa bàn (13/11/2026): mỗi tỉnh / thành phố là thư mục cha data/<tỉnh>/ của các xã — không
// có file riêng. Bảng gom các địa bàn theo tỉnh (quan-tri.ts nhomTinh): chữ cấp, tên có dấu, thư mục, các xã, tổng thôn / tờ / hồ sơ /
// phiên. Sửa (hộp UModal): tên có dấu và chữ cấp (Tỉnh / Thành phố) — PUT /tinh ghi vào dia_ban.json của MỌI xã của tỉnh có thư mục trên
// máy. Chữ cấp là chữ đầu "tỉnh mới" trong Địa chỉ 2 cấp của từng xã: tỉnh chưa có xã nào khai thì ô cấp khóa kèm câu nhắc; đổi cấp
// không đổi phần tên trong địa chỉ (in trên đơn, báo cáo — sửa ở mục Xã / phường). Thêm xã: mở hộp Thêm địa bàn điền sẵn tên tỉnh.
import { computed, ref } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, type NguCanh } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { nhomTinh, tenXa, type DiaBan, type Tinh } from './quan-tri'

const CAP = ['Tỉnh', 'Thành phố']

const props = defineProps<{ ds: DiaBan[]; dangChay: boolean }>()
const emit = defineEmits<{ doi: []; themXa: [tenTinh: string] }>()

const dsTinh = computed(() => nhomTinh(props.ds))
const COT: TableColumn<Tinh>[] = [
  { id: 'ten', header: 'Tỉnh / thành phố' },
  { accessorKey: 'ma', header: 'Thư mục dữ liệu' },
  { id: 'xa', header: 'Xã / phường' },
  { accessorKey: 'so_thon', header: 'Thôn', meta: { class: { th: 'text-right', td: 'text-right tabular-nums' } } },
  { accessorKey: 'so_to', header: 'Tờ đã gán', meta: { class: { th: 'text-right', td: 'text-right tabular-nums' } } },
  { accessorKey: 'so_ho_so', header: 'Hồ sơ quét', meta: { class: { th: 'text-right', td: 'text-right tabular-nums' } } },
  { accessorKey: 'so_phien', header: 'Phiên', meta: { class: { th: 'text-right', td: 'text-right tabular-nums' } } },
  { id: 'thao_tac', header: '' },
]

const dangSua = ref<Tinh | null>(null)
const mo = computed({ get: () => !!dangSua.value, set: m => { if (!m) dangSua.value = null } })
const ten = ref('')
const cap = ref('')
function sua(t: Tinh) {
  ten.value = t.ten
  cap.value = t.cap
  dangSua.value = t
}
const soXaTrenMay = computed(() => dangSua.value?.xa.filter(x => x.tren_may).length ?? 0)
const daDoi = computed(() => !!dangSua.value && (ten.value.trim() !== dangSua.value.ten || cap.value !== dangSua.value.cap || !!dangSua.value.ten_khac.length))
const luu = useHanhDong(async () => {
  const t = dangSua.value
  if (!t) return
  const r = await api.put<NguCanh & { doi_ten: string[]; doi_cap: string[] }>('/api/quan-tri-dia-ban/tinh', { tinh: t.ma, ten: ten.value, cap: cap.value })
  datNguCanh(r, false)
  dangSua.value = null
  const so = new Set([...r.doi_ten, ...r.doi_cap]).size
  thongBao(so ? `Đã lưu ${chuTinh(cap.value).toLowerCase()} ${ten.value.trim()} — ghi vào khai báo của ${so} xã / phường.` : 'Không có gì đổi.', so ? 'success' : 'info')
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <UTable v-if="dsTinh.length" :data="dsTinh" :columns="COT" class="gtdd-qt-bang"
            :ui="{ th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-2 px-3 text-sm align-middle' }">
      <template #ten-cell="{ row }">
        <div class="flex items-baseline gap-1.5">
          <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ chuTinh(row.original.cap) }}</span>
          <span class="font-medium">{{ row.original.ten }}</span>
        </div>
        <div v-if="row.original.ten_khac.length" class="text-xs text-[var(--ui-warning)]">
          Có xã đang ghi tên tỉnh là {{ row.original.ten_khac.join(', ') }} — bấm Sửa rồi Lưu để thống nhất.
        </div>
      </template>
      <template #ma-cell="{ row }"><code class="text-[12.5px] text-[var(--gtdd-chu-phu)]">data/{{ row.original.ma }}/</code></template>
      <template #xa-cell="{ row }">
        <div class="flex flex-wrap gap-1">
          <UBadge v-for="x in row.original.xa" :key="x.ma" :label="tenXa(x)" color="neutral" variant="subtle" size="sm"
                  :title="`${chuXa(x.cap_xa)} ${x.ten_xa} — thư mục ${x.ma}`" />
        </div>
      </template>
      <template #thao_tac-cell="{ row }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Thêm xã" :icon="bieuTuong('add')" color="neutral" variant="ghost" size="xs" :disabled="dangChay"
                   :aria-label="`Thêm xã / phường vào ${row.original.ten}`" @click="emit('themXa', row.original.ten)" />
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                   :aria-label="`Sửa ${row.original.ten}`" @click="sua(row.original)" />
        </div>
      </template>
    </UTable>
    <UEmpty v-else :icon="bieuTuong('location_city')" title="Chưa có tỉnh / thành phố nào"
            description="Tỉnh / thành phố có khi thêm địa bàn đầu tiên của tỉnh — bấm Thêm địa bàn ở mục Xã / phường." variant="naked" />

    <UModal v-model:open="mo" :title="`Sửa ${dangSua ? chuTinh(dangSua.cap).toLowerCase() + ' ' + dangSua.ten : ''}`" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="dangSua" class="flex flex-col gap-3">
          <UFormField label="Tên có dấu" help="Hiện ở ô Địa bàn làm việc, tiêu đề tab trình duyệt và báo cáo. Thư mục dữ liệu không đổi tên.">
            <UInput v-model="ten" class="w-full" />
          </UFormField>
          <UFormField label="Cấp"
                      :help="dangSua.cap ? 'Thay chữ cấp đứng đầu tên tỉnh trong Địa chỉ 2 cấp của các xã đã khai; phần tên trong địa chỉ giữ nguyên.'
                        : 'Chữ cấp lấy từ Địa chỉ 2 cấp của các xã, mà tỉnh này chưa có xã nào khai — khai ở mục Xã / phường trước.'">
            <USelect v-model="cap" :items="CAP" :disabled="!dangSua.cap" placeholder="chưa biết" class="w-full" />
          </UFormField>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            Ghi vào khai báo của {{ soXaTrenMay }} xã / phường có thư mục trên máy: {{ dangSua.xa.filter(x => x.tren_may).map(x => x.ten_xa).join(', ') || '—' }}.
          </p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Lưu tỉnh / thành phố" color="primary" class="flex-1 justify-center" :disabled="dangChay || !daDoi || !ten.trim() || !soXaTrenMay"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="dangSua = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
