<script setup lang="ts">
// Mục Tỉnh / thành phố của giao diện quản trị địa bàn (13/11/2026): mỗi tỉnh / thành phố là thư mục cha data/<tỉnh>/ của các xã. Cùng ngày,
// người dùng: mục này "dùng để thêm tỉnh / thành phố", chọn "Thêm tỉnh, bỏ Thêm xã ở dòng" → nút Thêm tỉnh / thành phố (hộp: tên có dấu +
// cấp — POST /tinh ghi data/<tỉnh>/tinh.json), tỉnh chưa có xã vẫn có dòng; thêm xã ở mục Xã / phường (chọn tỉnh trong danh sách). Bảng theo
// danh sách tỉnh của GET /tong-quan (quan-tri.ts nhomTinh): chữ cấp, tên có dấu, các xã, tổng thôn / tờ / hồ sơ / phiên (không có cột thư
// mục dữ liệu — người dùng bỏ 13/11/2026: "không cần cột Thư mục dữ liệu"). Sửa (hộp UModal): tên có dấu và chữ cấp (Tỉnh / Thành phố) —
// PUT /tinh ghi tinh.json của tỉnh và dia_ban.json của MỌI xã của tỉnh có thư mục trên máy; tỉnh mới trong Địa chỉ 2 cấp của các xã đã khai
// (in trên đơn, báo cáo) ghi lại theo cấp + tên này (14/11/2026 — khối sửa riêng phần tên ở mục Xã / phường đã bỏ).
import { computed, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { LoiApi } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { type NguCanh } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chuTinh, chuXa } from '../chung/cap-don-vi'
import { nhomTinh, tenXa, type DiaBan, type Tinh, type TinhTq } from './quan-tri'

const CAP = ['Tỉnh', 'Thành phố']

const props = defineProps<{ ds: DiaBan[]; dsTinh: TinhTq[]; dangChay: boolean }>()
const emit = defineEmits<{ doi: [] }>()

const bang = computed(() => nhomTinh(props.ds, props.dsTinh))
// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm; bấm vào dòng = Sửa
const COT: Cot<Tinh>[] = [
  { khoa: 'ten', nhan: 'Tỉnh / thành phố' },
  { khoa: 'xa', nhan: 'Xã / phường', giaTri: t => t.xa.map(x => x.ten_xa).join(', '), lop: 'whitespace-normal' },
  { khoa: 'so_thon', nhan: 'Thôn', so: true },
  { khoa: 'so_to', nhan: 'Tờ đã gán', so: true },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ quét', so: true },
  { khoa: 'so_phien', nhan: 'Phiên', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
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
    const r = await qt.post<{ ma: string; ten: string; cap: string }>('/tinh', { ten: tenMoi.value, cap: capMoi.value })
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
const coWeb = laWeb()                                   // bản web: xã nằm trên máy chủ trung tâm, không có "thư mục trên máy"
const xaTrenMay = computed(() => dangSua.value?.xa.filter(x => x.tren_may) ?? [])
const daDoi = computed(() => !!dangSua.value && (ten.value.trim() !== dangSua.value.ten || cap.value !== dangSua.value.cap || !!dangSua.value.ten_khac.length))
const luu = useHanhDong(async () => {
  const t = dangSua.value
  if (!t) return
  const r = await qt.put<NguCanh & { doi_ten: string[]; doi_cap: string[] }>('/tinh', { tinh: t.ma, ten: ten.value, cap: cap.value })
  await apNguCanh(r, false)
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
    <BangDuLieu v-if="bang.length" :cot="COT" :dong="bang" khoa-dong="ma" :nhan-dong="t => t.ten" @bam="t => { if (!dangChay) sua(t) }">
      <template #o-ten="{ dong }">
        <div class="flex items-baseline gap-1.5">
          <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ chuTinh(dong.cap) }}</span>
          <span class="font-medium">{{ dong.ten }}</span>
        </div>
        <div v-if="dong.ten_khac.length" class="text-xs text-[var(--ui-warning)]">
          Có xã đang ghi tên tỉnh là {{ dong.ten_khac.join(', ') }} — bấm Sửa rồi Lưu để thống nhất.
        </div>
      </template>
      <template #o-xa="{ dong }">
        <div v-if="dong.xa.length" class="flex flex-wrap gap-1">
          <UBadge v-for="x in dong.xa" :key="x.ma" :label="tenXa(x)" color="neutral" variant="subtle" size="sm"
                  :title="`${chuXa(x.cap_xa)} ${x.ten_xa}`" />
        </div>
        <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa có xã / phường</span>
      </template>
      <template #o-so_thon="{ dong }">{{ dong.so_thon || '' }}</template>
      <template #o-so_to="{ dong }">{{ dong.so_to || '' }}</template>
      <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so || '' }}</template>
      <template #o-so_phien="{ dong }">{{ dong.so_phien || '' }}</template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                   :aria-label="`Sửa ${dong.ten}`" @click="sua(dong)" />
        </div>
      </template>
    </BangDuLieu>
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
          <UFormField label="Cấp" help="Xã đã khai Địa chỉ 2 cấp: tỉnh / thành phố trong địa chỉ ghi lại theo cấp và tên này.">
            <USelect v-model="cap" :items="CAP" placeholder="chưa biết" class="w-full" />
          </UFormField>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            <template v-if="xaTrenMay.length">Ghi vào khai báo của {{ xaTrenMay.length }} xã / phường{{ coWeb ? '' : ' có thư mục trên máy' }}: {{ xaTrenMay.map(x => x.ten_xa).join(', ') }}.</template>
            <template v-else>Tỉnh chưa có xã / phường nào{{ coWeb ? '' : ' trên máy' }} — chỉ lưu tên và cấp của tỉnh.</template>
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
