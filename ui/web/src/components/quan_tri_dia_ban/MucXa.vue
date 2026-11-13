<script setup lang="ts">
// Mục Xã / phường của giao diện quản trị địa bàn (13/11/2026 — bảng Các địa bàn của trang cũ): mỗi xã / phường là một địa bàn
// (thư mục data/<tỉnh>/<xã>/). Bảng mọi địa bàn (tên xã, dưới là tỉnh và thư mục dữ liệu) kèm số thôn, tờ đã gán thôn, hồ sơ quét, phiên và các khai báo đã có; nút Thêm địa bàn;
// mỗi dòng Chọn (chuyển sang làm địa bàn đó — như ô Địa bàn làm việc) và Cất (đổi tên thư mục sang data/_cu_/…, không xóa — POST /cat,
// hỏi lại trước khi làm; chỉ chế độ máy). Bên dưới là khai báo của địa bàn ĐANG LÀM, hai tab: Thông tin (tên hiển thị, mã xã, danh sách
// đã làm) · Địa chỉ 2 cấp — đổi địa bàn thì hai tab dựng lại (:key) nên luôn đọc đúng file của địa bàn mới.
import { computed, ref } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { tenXa, viecKhai, type DiaBan } from './quan-tri'
import TabDiaChi from './TabDiaChi.vue'
import TabThongTin from './TabThongTin.vue'

const props = defineProps<{ ds: DiaBan[]; loi: string; trenKho: boolean; daNap: boolean; dangChay: boolean }>()
const emit = defineEmits<{ doi: []; them: [] }>()
const nc = computed(() => trangThai.nguCanh)
const dangChon = computed(() => props.ds.find(d => d.ma === nc.value?.dia_ban))
const tenDangLam = computed(() => tenXa({ cap_xa: dangChon.value?.cap_xa ?? '', ten_xa: dangChon.value?.ten_xa ?? nc.value?.ten_xa ?? '' }))

const so = { class: { th: 'text-right', td: 'text-right tabular-nums' } }
const COT: TableColumn<DiaBan>[] = [
  { id: 'xa', header: 'Xã / phường' },
  { accessorKey: 'so_thon', header: 'Thôn', meta: so },
  { accessorKey: 'so_to', header: 'Tờ đã gán', meta: so },
  { accessorKey: 'so_ho_so', header: 'Hồ sơ quét', meta: so },
  { accessorKey: 'so_phien', header: 'Phiên', meta: so },
  { id: 'khai_bao', header: 'Khai báo' },
  { id: 'thao_tac', header: '' },
]
const META = { class: { tr: (row: { original: DiaBan }) => (row.original.ma === nc.value?.dia_ban ? 'gtdd-qt-dang-lam' : '') } }

const TABS = [{ label: 'Thông tin', value: 'thong_tin', slot: 'thong_tin' as const }, { label: 'Địa chỉ 2 cấp', value: 'dia_chi', slot: 'dia_chi' as const }]
const tab = ref('thong_tin')

const chonDiaBan = useHanhDong(async (ma: string) => {
  datNguCanh(await api.put<NguCanh>('/api/dia-ban/dang-chon', { dia_ban: ma }))
  trangThai.canhBaoDoi = ''
})

// ---- cất địa bàn (hỏi lại trước khi làm)
const canCat = ref<DiaBan | null>(null)
const moCat = computed({ get: () => !!canCat.value, set: m => { if (!m) canCat.value = null } })
const cat = useHanhDong(async () => {
  const d = canCat.value
  if (!d) return
  const r = await api.post<NguCanh & { cat_vao: string }>('/api/quan-tri-dia-ban/cat', { dia_ban: d.ma })
  canCat.value = null
  datNguCanh(r)
  trangThai.canhBaoDoi = ''
  thongBao(`Đã cất địa bàn ${d.ten_xa} vào ${r.cat_vao} — không xóa gì; đổi tên thư mục về chỗ cũ là dùng lại được.`, 'success', 10)
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="gtdd-qt-the">
      <div class="flex flex-wrap items-center gap-2">
        <h2 class="min-w-0 flex-1 font-semibold">Các địa bàn</h2>
        <UButton label="Thêm địa bàn" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="emit('them')" />
      </div>
      <UAlert v-if="loi" color="warning" variant="subtle" :description="loi" />
      <UTable v-if="ds.length" :data="ds" :columns="COT" :meta="META" class="gtdd-qt-bang"
              :ui="{ th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-2 px-3 text-sm align-middle' }">
        <template #xa-cell="{ row }">
          <div>
            <span class="mr-1.5 text-xs text-[var(--gtdd-chu-phu)]">{{ chuXa(row.original.cap_xa) }}</span>
            <span class="font-medium">{{ row.original.ten_xa }}</span>
          </div>
          <div class="text-xs text-[var(--gtdd-chu-phu)]">
            {{ chuTinh(row.original.cap_tinh) }} {{ row.original.ten_tinh }} · <code>data/{{ row.original.ma }}/</code>
            <template v-if="!row.original.tren_may"> · chưa có trên máy</template>
          </div>
        </template>
        <template #so_thon-cell="{ row }">{{ row.original.so_thon || '' }}</template>
        <template #so_to-cell="{ row }">{{ row.original.so_to || '' }}</template>
        <template #so_ho_so-cell="{ row }">{{ row.original.so_ho_so || '' }}</template>
        <template #so_phien-cell="{ row }">{{ row.original.so_phien || '' }}</template>
        <template #khai_bao-cell="{ row }">
          <div class="flex min-w-[250px] flex-wrap gap-1">
            <UBadge v-for="k in viecKhai(row.original)" :key="k.nhan" :label="k.ngan"
                    :title="`${k.nhan}: ${k.co ? 'đã khai' : 'chưa khai'} — ${k.goi_y}`"
                    :color="k.co ? 'success' : 'neutral'" :variant="k.co ? 'subtle' : 'outline'" size="sm"
                    :class="{ 'gtdd-qt-chua': !k.co }" />
          </div>
        </template>
        <template #thao_tac-cell="{ row }">
          <div class="flex items-center justify-end gap-1 whitespace-nowrap">
            <UBadge v-if="row.original.ma === nc?.dia_ban" label="Đang làm" color="neutral" variant="subtle" />
            <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonDiaBan.dang.value"
                     :aria-label="`Chọn địa bàn ${row.original.ten_xa}`" @click="chonDiaBan.chay(row.original.ma)" />
            <UButton v-if="!trenKho && row.original.tren_may" label="Cất" color="neutral" variant="ghost" size="xs" :disabled="dangChay"
                     :aria-label="`Cất địa bàn ${row.original.ten_xa}`" @click="canCat = row.original" />
          </div>
        </template>
      </UTable>
      <UEmpty v-else-if="daNap && !loi" :icon="bieuTuong('add_location_alt')" title="Chưa có địa bàn nào"
              description="Bấm Thêm địa bàn để tạo địa bàn đầu tiên." variant="naked" />
    </section>

    <section v-if="nc?.dia_ban" class="gtdd-qt-the">
      <h2 class="font-semibold">{{ tenDangLam }} <span class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— khai báo của địa bàn đang làm</span></h2>
      <UTabs :key="nc.dia_ban" v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
        <template #thong_tin><TabThongTin @doi="emit('doi')" /></template>
        <template #dia_chi><TabDiaChi @doi="emit('doi')" /></template>
      </UTabs>
    </section>

    <UModal v-model:open="moCat" title="Cất địa bàn" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canCat" class="text-sm">
          Cất địa bàn <strong>{{ canCat.ten_xa }}</strong> (<code>{{ canCat.ma }}</code>): thư mục dữ liệu được <strong>đổi tên</strong> sang
          <code>data/_cu_/{{ canCat.ma }}_&lt;ngày giờ&gt;/</code> và địa bàn không còn trong danh sách. Không xóa gì — muốn dùng lại thì đổi tên
          thư mục về <code>data/{{ canCat.ma }}/</code>.
          <template v-if="canCat.ma === nc?.dia_ban"> Đây là địa bàn đang làm: sau khi cất, giao diện chuyển sang địa bàn còn lại đầu tiên.</template>
        </p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Cất địa bàn" color="primary" class="flex-1 justify-center" :disabled="dangChay" :loading="cat.dang.value" @click="cat.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canCat = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
