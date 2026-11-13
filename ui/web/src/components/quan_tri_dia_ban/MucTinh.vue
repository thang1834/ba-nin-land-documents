<script setup lang="ts">
// Mục Tỉnh / thành phố của giao diện quản trị địa bàn (13/11/2026): mỗi tỉnh / thành phố là thư mục cha data/<tỉnh>/ của các xã. Cùng ngày,
// người dùng: mục này "dùng để thêm tỉnh / thành phố", chọn "Thêm tỉnh, bỏ Thêm xã ở dòng" → nút Thêm tỉnh / thành phố (hộp: tên có dấu +
// cấp — POST /tinh ghi data/<tỉnh>/tinh.json), tỉnh chưa có xã vẫn có dòng; thêm xã ở mục Xã / phường (chọn tỉnh trong danh sách). Bảng theo
// danh sách tỉnh của GET /tong-quan (quan-tri.ts nhomTinh): chữ cấp, tên có dấu, các xã, tổng thôn / tờ / hồ sơ / phiên (không có cột thư
// mục dữ liệu — người dùng bỏ 13/11/2026: "không cần cột Thư mục dữ liệu"). Sửa (hộp UModal): tên có dấu và chữ cấp (Tỉnh / Thành phố) —
// PUT /tinh ghi tinh.json của tỉnh và dia_ban.json của MỌI xã của tỉnh có thư mục trên máy; chữ cấp vào Địa chỉ 2 cấp của các xã đã khai
// (phần tên trong địa chỉ — in trên đơn, báo cáo — sửa ở mục Xã / phường).
import { computed, ref } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, type NguCanh } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { nhomTinh, tenXa, type DiaBan, type Tinh, type TinhTq } from './quan-tri'

const CAP = ['Tỉnh', 'Thành phố']

const props = defineProps<{ ds: DiaBan[]; dsTinh: TinhTq[]; dangChay: boolean }>()
const emit = defineEmits<{ doi: [] }>()

const bang = computed(() => nhomTinh(props.ds, props.dsTinh))
const so = { class: { th: 'text-right', td: 'text-right tabular-nums' } }
const COT: TableColumn<Tinh>[] = [
  { id: 'ten', header: 'Tỉnh / thành phố' },
  { id: 'xa', header: 'Xã / phường' },
  { accessorKey: 'so_thon', header: 'Thôn', meta: so },
  { accessorKey: 'so_to', header: 'Tờ đã gán', meta: so },
  { accessorKey: 'so_ho_so', header: 'Hồ sơ quét', meta: so },
  { accessorKey: 'so_phien', header: 'Phiên', meta: so },
  { id: 'thao_tac', header: '' },
]

// ---- hộp Thêm tỉnh / thành phố
const moThem = ref(false)
const tenMoi = ref('')
const capMoi = ref('Tỉnh')
const loiThem = ref('')
function moHopThem() {
  tenMoi.value = ''
  capMoi.value = 'Tỉnh'
  loiThem.value = ''
  moThem.value = true
}
const them = useHanhDong(async () => {
  loiThem.value = ''
  try {
    const r = await api.post<{ ma: string; ten: string; cap: string }>('/api/quan-tri-dia-ban/tinh', { ten: tenMoi.value, cap: capMoi.value })
    moThem.value = false
    thongBao(`Đã thêm ${chuTinh(r.cap).toLowerCase()} ${r.ten} — thêm xã / phường ở mục Xã / phường.`, 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') { loiThem.value = e.loi; return }
    throw e
  }
}, { imLang: true })

// ---- hộp Sửa tỉnh / thành phố
const dangSua = ref<Tinh | null>(null)
const mo = computed({ get: () => !!dangSua.value, set: m => { if (!m) dangSua.value = null } })
const ten = ref('')
const cap = ref('')
function sua(t: Tinh) {
  ten.value = t.ten
  cap.value = t.cap
  dangSua.value = t
}
const xaTrenMay = computed(() => dangSua.value?.xa.filter(x => x.tren_may) ?? [])
const daDoi = computed(() => !!dangSua.value && (ten.value.trim() !== dangSua.value.ten || cap.value !== dangSua.value.cap || !!dangSua.value.ten_khac.length))
const luu = useHanhDong(async () => {
  const t = dangSua.value
  if (!t) return
  const r = await api.put<NguCanh & { doi_ten: string[]; doi_cap: string[] }>('/api/quan-tri-dia-ban/tinh', { tinh: t.ma, ten: ten.value, cap: cap.value })
  datNguCanh(r, false)
  dangSua.value = null
  const so = new Set([...r.doi_ten, ...r.doi_cap]).size
  thongBao(`Đã lưu ${chuTinh(cap.value).toLowerCase()} ${ten.value.trim()}${so ? ` — ghi vào khai báo của ${so} xã / phường` : ''}.`, 'success')
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex justify-end">
      <UButton label="Thêm tỉnh / thành phố" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="moHopThem" />
    </div>
    <UTable v-if="bang.length" :data="bang" :columns="COT" class="gtdd-qt-bang"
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
      <template #xa-cell="{ row }">
        <div v-if="row.original.xa.length" class="flex flex-wrap gap-1">
          <UBadge v-for="x in row.original.xa" :key="x.ma" :label="tenXa(x)" color="neutral" variant="subtle" size="sm"
                  :title="`${chuXa(x.cap_xa)} ${x.ten_xa}`" />
        </div>
        <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa có xã / phường</span>
      </template>
      <template #so_thon-cell="{ row }">{{ row.original.so_thon || '' }}</template>
      <template #so_to-cell="{ row }">{{ row.original.so_to || '' }}</template>
      <template #so_ho_so-cell="{ row }">{{ row.original.so_ho_so || '' }}</template>
      <template #so_phien-cell="{ row }">{{ row.original.so_phien || '' }}</template>
      <template #thao_tac-cell="{ row }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                   :aria-label="`Sửa ${row.original.ten}`" @click="sua(row.original)" />
        </div>
      </template>
    </UTable>
    <UEmpty v-else :icon="bieuTuong('location_city')" title="Chưa có tỉnh / thành phố nào"
            description="Bấm Thêm tỉnh / thành phố để thêm tỉnh đầu tiên, rồi thêm xã / phường ở mục Xã / phường." variant="naked" />

    <UModal v-model:open="moThem" title="Thêm tỉnh / thành phố" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3">
          <UFormField label="Tên có dấu" help="Hiện ở ô Địa bàn làm việc, tiêu đề tab trình duyệt và báo cáo.">
            <UInput v-model="tenMoi" placeholder="Bắc Ninh" class="w-full" />
          </UFormField>
          <UFormField label="Cấp">
            <USelect v-model="capMoi" :items="CAP" class="w-full" />
          </UFormField>
          <UAlert v-if="loiThem" color="error" variant="subtle" :description="loiThem" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Thêm tỉnh / thành phố" color="primary" class="flex-1 justify-center" :disabled="dangChay || !tenMoi.trim()"
                   :loading="them.dang.value" @click="them.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moThem = false" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="mo" :title="`Sửa ${dangSua ? chuTinh(dangSua.cap).toLowerCase() + ' ' + dangSua.ten : ''}`" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="dangSua" class="flex flex-col gap-3">
          <UFormField label="Tên có dấu" help="Hiện ở ô Địa bàn làm việc, tiêu đề tab trình duyệt và báo cáo. Thư mục dữ liệu không đổi tên.">
            <UInput v-model="ten" class="w-full" />
          </UFormField>
          <UFormField label="Cấp" help="Xã đã khai Địa chỉ 2 cấp: thay chữ cấp đứng đầu tên tỉnh trong địa chỉ, phần tên trong địa chỉ giữ nguyên.">
            <USelect v-model="cap" :items="CAP" placeholder="chưa biết" class="w-full" />
          </UFormField>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            <template v-if="xaTrenMay.length">Ghi vào khai báo của {{ xaTrenMay.length }} xã / phường có thư mục trên máy: {{ xaTrenMay.map(x => x.ten_xa).join(', ') }}.</template>
            <template v-else>Tỉnh chưa có xã / phường nào trên máy — chỉ lưu tên và cấp của tỉnh.</template>
          </p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Lưu tỉnh / thành phố" color="primary" class="flex-1 justify-center" :disabled="dangChay || !daDoi || !ten.trim()"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="dangSua = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
