<script setup lang="ts">
// Dòng thôn của khung "Địa bàn làm việc" (DiaBanPicker; 01 mục 3.4, D.100–D.101): chữ cấp thật — "Thôn" khi địa bàn là xã, "TDP" khi là
// phường, chưa biết thì "Thôn / TDP" (11/11/2026) — · ô chọn "(cả xã)" + thôn của thon.json (rỗng → TDP có phiên Bước 1; thôn đang lưu
// không còn trong danh sách vẫn ở cuối — máy chủ dựng) · nút ✎ mở hộp sửa danh sách thôn. Đổi thôn: PUT /api/thon/dang-chon (đang chạy
// việc → 423).
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon, NHAN_THON } from './cap-don-vi'
import HopDanhSachThon from './HopDanhSachThon.vue'

// capXa: 'Xã' / 'Phường' / … của địa bàn đang chọn ('' = chưa biết); chiXem: chỉ hiện tên thôn đang làm (khối ở thanh bên)
const props = defineProps<{ capXa?: string; chiXem?: boolean }>()
const NUT_DS = 'Danh sách thôn / TDP'
const CA_XA = '(cả xã)'
const GIA_TRI_CA_XA = '__ca_xa__'        // ô chọn không nhận giá trị rỗng (Reka SelectItem) — máy chủ: '' = cả xã
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<string[]>([])
const moHop = ref(false)

async function nap() {
  ds.value = nc.value?.dia_ban ? (await api.get<{ lua_chon: string[] }>('/api/thon/danh-sach')).lua_chon : []
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap().catch(() => {}) }, { immediate: true })

const luaChon = computed(() => [{ label: CA_XA, value: GIA_TRI_CA_XA }, ...ds.value.map(t => ({ label: t, value: t }))])
const doi = useHanhDong(async (tdp: string) => {
  if (tdp === (nc.value?.tdp ?? '')) return
  datNguCanh(await api.put<NguCanh>('/api/thon/dang-chon', { tdp }))
  trangThai.canhBaoDoi = ''
})
</script>

<template>
  <div class="gtdd-db__dong">
    <span class="gtdd-db__cap" :title="NHAN_THON">{{ chuThon(props.capXa) }}</span>
    <span v-if="props.chiXem" class="gtdd-db__chu">{{ nc?.tdp || CA_XA }}</span>
    <template v-else>
      <USelect :model-value="nc?.tdp || GIA_TRI_CA_XA" :items="luaChon" variant="ghost" :disabled="dangChay || doi.dang.value"
               class="gtdd-db__o" :ui="{ content: 'min-w-44' }" :aria-label="NHAN_THON"
               @update:model-value="doi.chay($event === GIA_TRI_CA_XA ? '' : String($event ?? ''))" />
      <UTooltip :text="NUT_DS">
        <UButton :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="sm" square class="gtdd-db__nut" :aria-label="NUT_DS"
                 :disabled="dangChay" @click="moHop = true" />
      </UTooltip>
      <HopDanhSachThon v-model:open="moHop" @luu="nap" />
    </template>
  </div>
</template>
