<script setup lang="ts">
// Khung "Thử quy đổi tờ" ở mục Tổng quan của trang Quản trị (13/11/2026, người dùng chọn khung "Thử theo bảng đang gõ" cuối tab Quy đổi
// tờ rồi bảo "đưa sang phần tổng quan"): tờ ghi trên GCN (+ xã cũ trong địa chỉ thửa khi bảng theo xã cũ) → tờ bản đồ địa chính, tính
// bằng đúng hàm của Bước 4 theo bảng quy đổi ĐÃ LƯU của địa bàn đang làm — địa bàn chưa khai thì bảng có sẵn trong chương trình
// (POST /quy-doi-to/thu không gửi bảng). Danh sách xã cũ của ô chọn lấy từ bảng đang hiệu lực (GET /quy-doi-to).
import { computed, onMounted, ref } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'

const KHONG_CHON = '__khong__'

const xaCu = ref<string[]>([])
onMounted(async () => {
  try {
    const p = await api.get<{ bang: { xa_cu?: { ten?: string }[] } }>('/api/quan-tri-dia-ban/quy-doi-to')
    xaCu.value = (p.bang.xa_cu ?? []).map(m => String(m.ten ?? '').trim()).filter(Boolean)
  } catch { /* không đọc được danh sách xã cũ: vẫn tính thử được theo địa chỉ */ }
})
const luaChonXa = computed(() => [{ label: '— theo địa chỉ trên GCN —', value: KHONG_CHON }, ...xaCu.value.map(t => ({ label: t, value: t }))])

const to = ref('')
const xa = ref(KHONG_CHON)
const ketQua = ref<{ to: string; ly_do: string } | null>(null)
const loi = ref('')
const thu = useHanhDong(async () => {
  loi.value = ''
  ketQua.value = null
  try {
    ketQua.value = await api.post<{ to: string; ly_do: string }>('/api/quan-tri-dia-ban/quy-doi-to/thu',
      { to: to.value, xa_cu: xa.value === KHONG_CHON ? '' : xa.value })
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) loi.value = e.loi
    else throw e
  }
})
</script>

<template>
  <section class="gtdd-qt-the">
    <h2 class="font-semibold">Thử quy đổi tờ</h2>
    <div class="flex flex-wrap items-end gap-3">
      <UFormField label="Tờ ghi trên GCN"><UInput v-model="to" class="w-32" @keyup.enter="thu.chay()" /></UFormField>
      <UFormField v-if="xaCu.length" label="Xã cũ trong địa chỉ thửa">
        <USelect v-model="xa" :items="luaChonXa" class="w-64" aria-label="Xã cũ trong địa chỉ thửa" />
      </UFormField>
      <UButton label="Tính thử" color="neutral" variant="outline" :disabled="!to.trim()" :loading="thu.dang.value" @click="thu.chay()" />
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <p v-else-if="ketQua?.to" class="text-sm">Tờ bản đồ địa chính: <strong>{{ ketQua.to }}</strong></p>
    <p v-else-if="ketQua" class="text-sm text-[var(--gtdd-chu-phu)]">Để trống — {{ ketQua.ly_do || 'tờ không phải số' }}</p>
  </section>
</template>
