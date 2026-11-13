<script setup lang="ts">
// Mục Xã / phường của giao diện quản trị địa bàn (13/11/2026 — bảng Các địa bàn của trang cũ): mỗi xã / phường là một địa bàn
// (thư mục data/<tỉnh>/<xã>/). Bảng mọi địa bàn (tên xã, dưới là tỉnh và thư mục dữ liệu) kèm số thôn, tờ đã gán thôn, hồ sơ quét, phiên và các khai báo đã có; nút Thêm xã / phường
// (13/11/2026 — trước là Thêm địa bàn; hộp chọn tỉnh đã thêm ở mục Tỉnh / thành phố, gõ tên xã);
// cột thao tác của mỗi dòng: Sửa (hộp tên xã có dấu + mã xã 5 chữ số — PUT /xa ghi dia_ban.json của xã đó, không cần là địa bàn đang
// làm; 13/11/2026, người dùng bỏ khung Tên hiển thị và Mã xã của tab Thông tin: "khi edit thông tin xã thì điền mã luôn" — tên tỉnh sửa ở
// mục Tỉnh / thành phố), Cất (đổi tên thư mục sang data/_cu_/…, không xóa — POST /cat, hỏi lại trước khi làm; chỉ chế độ máy). Không
// có nút Chọn (13/11/2026, người dùng: "bỏ cái action chọn này đi vì ở các page có thể chọn qua select ở góc phải rồi") — đổi địa bàn
// đang làm ở ô Địa bàn làm việc trên hàng đầu; dòng đang làm có nhãn Đang làm. Bên dưới là khai báo Địa chỉ 2 cấp của địa bàn ĐANG LÀM
// (đổi địa bàn thì dựng lại — :key). Tab Thông tin bỏ 13/11/2026: tên + mã vào hộp Sửa, danh sách đã làm về ô Tổng hợp thửa đã xử lý
// của Bước 1 (người dùng: "Gộp về Bước 1, bỏ ở Quản trị").
import { computed, ref } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { tenXa, viecKhai, type DiaBan } from './quan-tri'
import TabDiaChi from './TabDiaChi.vue'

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

// ---- hộp Sửa xã / phường: tên có dấu + mã xã (trống = giữ mã đang có)
const sua = ref<{ d: DiaBan; ten: string; ma: string } | null>(null)
const moSua = computed({ get: () => !!sua.value, set: m => { if (!m) sua.value = null } })
const loiSua = ref('')
function moHopSua(d: DiaBan) {
  loiSua.value = ''
  sua.value = { d, ten: d.ten_xa, ma: d.ma_xa }
}
const maSua = computed(() => sua.value?.ma.trim() ?? '')
const loiMa = computed(() => (maSua.value && !/^\d{5}$/.test(maSua.value)
  ? `Mã xã "${maSua.value}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)` : ''))
const daDoiSua = computed(() => !!sua.value && (sua.value.ten.trim() !== sua.value.d.ten_xa || (!!maSua.value && maSua.value !== sua.value.d.ma_xa)))
const luuSua = useHanhDong(async () => {
  const h = sua.value
  if (!h) return
  loiSua.value = ''
  try {
    datNguCanh(await api.put<NguCanh>('/api/quan-tri-dia-ban/xa', { dia_ban: h.d.ma, ten: h.ten, ma_xa: maSua.value }), false)
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) { loiSua.value = e.loi; return }
    throw e
  }
  sua.value = null
  thongBao(`Đã lưu ${tenXa({ cap_xa: h.d.cap_xa, ten_xa: h.ten.trim() })}.`, 'success')
  emit('doi')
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
        <UButton label="Thêm xã / phường" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay" @click="emit('them')" />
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
            <UButton v-if="row.original.tren_may" label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                     :aria-label="`Sửa ${row.original.ten_xa}`" @click="moHopSua(row.original)" />
            <UButton v-if="!trenKho && row.original.tren_may" label="Cất" :icon="bieuTuong('drive_file_move')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                     :aria-label="`Cất địa bàn ${row.original.ten_xa}`" @click="canCat = row.original" />
          </div>
        </template>
      </UTable>
      <UEmpty v-else-if="daNap && !loi" :icon="bieuTuong('add_location_alt')" title="Chưa có địa bàn nào"
              description="Bấm Thêm xã / phường để tạo địa bàn đầu tiên." variant="naked" />
    </section>

    <section v-if="nc?.dia_ban" class="gtdd-qt-the">
      <h2 class="font-semibold">{{ tenDangLam }} <span class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— khai báo của địa bàn đang làm (đổi địa bàn ở ô Địa bàn làm việc góc trên bên phải)</span></h2>
      <TabDiaChi :key="nc.dia_ban" @doi="emit('doi')" />
    </section>

    <UModal v-model:open="moSua" :title="`Sửa ${sua ? tenXa(sua.d) : ''}`" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="sua" class="flex flex-col gap-3">
          <UFormField label="Tên xã / phường (có dấu)"><UInput v-model="sua.ten" class="w-full" /></UFormField>
          <UFormField label="Mã xã (5 chữ số)"><UInput v-model="sua.ma" :maxlength="5" placeholder="chưa khai" class="w-full" /></UFormField>
          <UAlert v-if="loiMa" color="error" variant="subtle" :description="loiMa" />
          <UAlert v-if="loiSua" color="error" variant="subtle" :description="loiSua" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="dangChay || !daDoiSua || !sua?.ten.trim() || !!loiMa"
                   :loading="luuSua.dang.value" @click="luuSua.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="sua = null" />
        </div>
      </template>
    </UModal>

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
