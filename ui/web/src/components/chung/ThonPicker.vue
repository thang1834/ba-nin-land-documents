<script setup lang="ts">
// Ô Thôn / TDP + nút Danh sách (01 mục 3.4, D.100–D.101): "(cả xã)" + thôn của thon.json (rỗng → TDP có phiên Bước 1; thôn đang lưu
// không còn trong danh sách vẫn ở cuối — máy chủ dựng). Đổi thôn: PUT /api/thon/dang-chon (đang chạy việc → 423). Nút Danh sách mở hộp
// sửa danh sách thôn.
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import HopDanhSachThon from './HopDanhSachThon.vue'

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
  <div class="flex items-end gap-1">
    <label class="gtdd-nhan min-w-0 flex-1">Thôn / TDP
      <USelect :model-value="nc?.tdp || GIA_TRI_CA_XA" :items="luaChon" :disabled="dangChay || doi.dang.value" class="w-full"
               @update:model-value="doi.chay($event === GIA_TRI_CA_XA ? '' : String($event ?? ''))" />
    </label>
    <UButton label="Danh sách" :icon="bieuTuong('edit')" color="neutral" variant="ghost" class="gtdd-nut-chu" :disabled="dangChay"
             @click="moHop = true" />
    <HopDanhSachThon v-model:open="moHop" @luu="nap" />
  </div>
</template>

<style scoped>
.gtdd-nhan { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 500; color: var(--gtdd-chu-phu); }
.gtdd-nut-chu { height: 36px; padding: 0 12px 0 8px; font-size: 13px; white-space: nowrap; }
</style>
