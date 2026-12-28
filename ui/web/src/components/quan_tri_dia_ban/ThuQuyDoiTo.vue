<script setup lang="ts">
// Khung "Thử quy đổi tờ" ở mục Tổng quan của trang Quản trị (13/11/2026, người dùng chọn khung "Thử theo bảng đang gõ" cuối tab Quy đổi
// tờ rồi bảo "đưa sang phần tổng quan"): tờ ghi trên GCN (+ xã cũ trong địa chỉ thửa khi bảng theo xã cũ) → tờ bản đồ địa chính, tính
// bằng đúng hàm của Bước 4 theo bảng quy đổi ĐÃ LƯU của địa bàn đang làm — địa bàn chưa khai thì bảng có sẵn trong chương trình
// (POST /quy-doi-to/thu không gửi bảng). Danh sách xã cũ của ô chọn lấy từ bảng đang hiệu lực (GET /quy-doi-to).
import { computed, onMounted, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { qt } from './nguon'
import { useHanhDong } from '../../api/hanh-dong'
import { chu } from '../../ngon-ngu'
import { nhanLoiThuQuyDoi, nhanLyDoQuyDoiTo } from './quan-tri'

const KHONG_CHON = '__khong__'

const xaCu = ref<string[]>([])
onMounted(async () => {
  try {
    const p = await qt.get<{ bang: { xa_cu?: { ten?: string }[] } }>('/quy-doi-to')
    xaCu.value = (p.bang.xa_cu ?? []).map(m => String(m.ten ?? '').trim()).filter(Boolean)
  } catch { /* không đọc được danh sách xã cũ: vẫn tính thử được theo địa chỉ */ }
})
const luaChonXa = computed(() => [{ label: chu('qtqd.theo_dia_chi'), value: KHONG_CHON }, ...xaCu.value.map(t => ({ label: t, value: t }))])

const to = ref('')
const xa = ref(KHONG_CHON)
const ketQua = ref<{ to: string; ly_do: string } | null>(null)
const loi = ref('')
const thu = useHanhDong(async () => {
  loi.value = ''
  ketQua.value = null
  try {
    ketQua.value = await qt.post<{ to: string; ly_do: string }>('/quy-doi-to/thu',
      { to: to.value, xa_cu: xa.value === KHONG_CHON ? '' : xa.value })
  } catch (e) {
    // Khớp câu gốc tiếng Việt (loiGoc): e.loi đã dịch chung theo mã du_lieu_sai ở English nên không còn câu nguồn để khớp (#1046 đợt 91)
    if (e instanceof LoiApi && e.status === 422) loi.value = nhanLoiThuQuyDoi(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiThuQuyDoi(e.loiGoc)
    else throw e
  }
})
</script>

<template>
  <section class="gtdd-qt-the">
    <h2 class="font-semibold">{{ chu('qtqd.tieu_de') }}</h2>
    <div class="flex flex-wrap items-end gap-3">
      <UFormField :label="chu('qtqd.to_tren_gcn')"><UInput v-model="to" class="w-32" @keyup.enter="thu.chay()" /></UFormField>
      <UFormField v-if="xaCu.length" :label="chu('qtqd.xa_cu')">
        <USelect v-model="xa" :items="luaChonXa" class="w-64" :aria-label="chu('qtqd.xa_cu')" />
      </UFormField>
      <UButton :label="chu('qtqd.tinh_thu')" color="neutral" variant="outline" :disabled="!to.trim()" :loading="thu.dang.value" @click="thu.chay()" />
    </div>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <p v-else-if="ketQua?.to" class="text-sm">{{ chu('qtqd.ket_qua') }} <strong>{{ ketQua.to }}</strong></p>
    <p v-else-if="ketQua" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('qtqd.de_trong', { ly_do: nhanLyDoQuyDoiTo(ketQua.ly_do) || chu('qtqd.to_khong_phai_so') }) }}</p>
  </section>
</template>
