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
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { capXaChung, chuThon, chuTinh, chuXa } from '../chung/cap-don-vi'
import { cauLoiQuanTriDiaBan, nhomTinh, tenXa, type DiaBan, type Tinh, type TinhTq } from './quan-tri'

const CAP = computed(() => [{ label: chu('cap.tinh'), value: 'Tỉnh' }, { label: chu('cap.thanh_pho'), value: 'Thành phố' }])

const props = defineProps<{ ds: DiaBan[]; dsTinh: TinhTq[] }>()
const emit = defineEmits<{ doi: [] }>()

const bang = computed(() => nhomTinh(props.ds, props.dsTinh))
// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm; bấm vào dòng = Sửa
const COT = computed<Cot<Tinh>[]>(() => [
  { khoa: 'ten', nhan: chu('qtti.tinh') },
  { khoa: 'xa', nhan: chu('qtti.xa'), giaTri: t => t.xa.map(x => x.ten_xa).join(', '), lop: 'whitespace-normal' },
  { khoa: 'so_thon', nhan: chuThon(capXaChung(props.ds.map(d => d.cap_xa))), so: true },
  { khoa: 'so_to', nhan: chu('qtti.to_da_gan'), so: true },
  { khoa: 'so_ho_so', nhan: chu('qtti.ho_so_quet'), so: true },
  { khoa: 'so_phien', nhan: chu('qtti.phien'), so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

// ---- hộp Thêm tỉnh / thành phố
const moThem = ref(false)
const tenMoi = ref('')
const capMoi = ref('Tỉnh')
const loiThemApi = ref<LoiApi | null>(null)   // giữ lỗi gốc: câu hiện theo ngôn ngữ đang chọn (#1046 đợt 136)
const loiThem = computed(() => (loiThemApi.value ? cauLoiQuanTriDiaBan(loiThemApi.value) : ''))
function moHopThem() {
  tenMoi.value = ''
  capMoi.value = 'Tỉnh'
  loiThemApi.value = null
  moThem.value = true
}
const them = useHanhDong(async () => {
  loiThemApi.value = null
  try {
    const r = await qt.post<{ ma: string; ten: string; cap: string }>('/tinh', { ten: tenMoi.value, cap: capMoi.value })
    moThem.value = false
    thongBao(chu('qtti.da_them', { cap: chuTinh(r.cap).toLowerCase(), ten: r.ten }), 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') { loiThemApi.value = e; return }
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
  const r = await qt.put<{ doi_ten: string[]; doi_cap: string[] }>('/tinh', { tinh: t.ma, ten: ten.value, cap: cap.value })
  await apNguCanh(false)
  dangSua.value = null
  const so = new Set([...r.doi_ten, ...r.doi_cap]).size
  thongBao(chu('qtti.da_luu', { cap: chuTinh(cap.value).toLowerCase(), ten: ten.value.trim(), xa: so ? chu('qtti.da_luu_xa', { so }) : '' }), 'success')
  emit('doi')
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <BangDuLieu :cot="COT" :dong="bang" khoa-dong="ma" :nhan-dong="t => t.ten" @bam="t => { sua(t) }">
      <template #cong-cu>
        <UTooltip :text="chu('qtti.them')">
          <UButton :icon="bieuTuong('add')" color="primary" size="sm" :aria-label="chu('qtti.them')" @click="moHopThem" />
        </UTooltip>
      </template>
      <template #o-ten="{ dong }">
        <div class="flex items-baseline gap-1.5">
          <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ chuTinh(dong.cap) }}</span>
          <span class="font-medium">{{ dong.ten }}</span>
        </div>
        <div v-if="dong.ten_khac.length" class="text-xs text-[var(--ui-warning)]">
          {{ chu('qtti.ten_khac', { ten: dong.ten_khac.join(', ') }) }}
        </div>
      </template>
      <template #o-xa="{ dong }">
        <div v-if="dong.xa.length" class="flex flex-wrap gap-1">
          <UTooltip v-for="x in dong.xa" :key="x.ma" :text="`${chuXa(x.cap_xa)} ${x.ten_xa}`">
            <UBadge :label="tenXa(x)" color="neutral" variant="subtle" size="sm" />
          </UTooltip>
        </div>
        <span v-else class="text-[var(--gtdd-chu-phu)]">{{ chu('qtti.chua_co_xa') }}</span>
      </template>
      <template #o-so_thon="{ dong }">{{ dong.so_thon || '' }}</template>
      <template #o-so_to="{ dong }">{{ dong.so_to || '' }}</template>
      <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so || '' }}</template>
      <template #o-so_phien="{ dong }">{{ dong.so_phien || '' }}</template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton :label="chu('qtti.sua')" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs"
                   :aria-label="chu('qtti.aria_sua', { ten: dong.ten })" @click="sua(dong)" />
        </div>
      </template>
      <template #trong>
        <UEmpty :icon="bieuTuong('location_city')" :title="chu('qtti.trong')" :description="chu('qtti.trong_mo_ta')"
                variant="naked" size="sm" />
      </template>
    </BangDuLieu>

    <UModal v-model:open="moThem" :title="chu('qtti.them')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3">
          <UFormField :label="chu('qtti.ten')">
            <UInput v-model="tenMoi" :placeholder="chu('qtti.vi_du_ten_tinh')" class="w-full" />
          </UFormField>
          <UFormField :label="chu('qtti.cap')">
            <USelect v-model="capMoi" :items="CAP" class="w-full" />
          </UFormField>
          <UAlert v-if="loiThem" color="error" variant="subtle" :description="loiThem" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('qtti.luu')" color="primary" class="flex-1 justify-center" :disabled="!tenMoi.trim()"
                   :loading="them.dang.value" @click="them.chay()" />
          <UButton :label="chu('qtti.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moThem = false" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="mo" :title="dangSua ? chu('qtti.sua_tieu_de', { cap: chuTinh(dangSua.cap).toLowerCase(), ten: dangSua.ten }) : ''" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="dangSua" class="flex flex-col gap-3">
          <UFormField :label="chu('qtti.ten')">
            <UInput v-model="ten" class="w-full" />
          </UFormField>
          <UFormField :label="chu('qtti.cap')">
            <USelect v-model="cap" :items="CAP" :placeholder="chu('qtti.chua_biet')" class="w-full" />
          </UFormField>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            <template v-if="xaTrenMay.length">{{ chu('qtti.ghi_vao_xa', { so: xaTrenMay.length, ds: xaTrenMay.map(x => x.ten_xa).join(', ') }) }}</template>
            <template v-else>{{ chu('qtti.tinh_chua_co_xa') }}</template>
          </p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('qtti.luu')" color="primary" class="flex-1 justify-center" :disabled="!daDoi || !ten.trim()"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton :label="chu('qtti.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="dangSua = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
