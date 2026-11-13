<script setup lang="ts">
// Nhắc "Đọc bản đồ xong" khi đang ở trang khác (01 mục 3.5, D.117–D.118): việc gần nhất là Đọc bản đồ vừa xong (≤ 30 phút — máy chủ
// xét) → thông báo nổi MỘT lần + khối nhắc (xanh / vàng) + liên kết "Xem kết quả ở Quản trị › Bộ bản đồ". Thôi nhắc khi đã mở mục Bộ
// bản đồ của trang Quản trị (13/11/2026: kết quả lần đọc hiện ở đó; trước là tab Quản lý bản đồ của trang Bản đồ). "Đã toast" và "đã
// xem" theo tab (bộ nhớ của tab, theo số việc đã xong).
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'

const NHAN = 'Đọc bản đồ'
const TRANG = { path: '/quan_tri', query: { muc: 'bo_ban_do' } }
const route = useRoute()
const dangXem = computed(() => route.path === TRANG.path && route.query.muc === TRANG.query.muc)
const v = useViec()
const nhac = ref<{ so_viec_xong: number; cau: string; muc: 'success' | 'warning' } | null>(null)
const daToast = new Set<number>()
const daXem = ref(new Set<number>())

watch(() => [v.tt?.nhan, v.tt?.dang_chay, v.tt?.so_viec_xong], async () => {
  const t = v.tt
  if (!t || t.nhan !== NHAN || t.dang_chay || !t.ket_qua) {
    nhac.value = null
    return
  }
  try {
    const d = await api.get<{ co: boolean; so_viec_xong?: number; cau?: string; muc?: 'success' | 'warning' }>('/api/vo/doc-ban-do')
    nhac.value = d.co ? { so_viec_xong: d.so_viec_xong!, cau: d.cau!, muc: d.muc! } : null
  } catch {
    nhac.value = null
  }
}, { immediate: true })

watch(() => [dangXem.value, nhac.value?.so_viec_xong], () => {
  const n = nhac.value
  if (!n) return
  if (dangXem.value) {
    daXem.value = new Set([...daXem.value, n.so_viec_xong])
    return
  }
  if (!daXem.value.has(n.so_viec_xong) && !daToast.has(n.so_viec_xong)) {
    daToast.add(n.so_viec_xong)
    thongBao(`Đọc bản đồ xong — ${n.cau}`, n.muc === 'success' ? 'success' : 'error')
  }
}, { immediate: true })

const hien = computed(() => nhac.value && !dangXem.value && !daXem.value.has(nhac.value.so_viec_xong) ? nhac.value : null)
</script>

<template>
  <div v-if="hien" class="flex flex-col gap-1">
    <UAlert :color="hien.muc" variant="subtle" :description="`Đọc bản đồ xong: ${hien.cau}`" />
    <RouterLink :to="TRANG" class="flex items-center gap-1 text-sm underline">
      <UIcon :name="bieuTuong('map')" class="size-4" /> Xem kết quả ở Quản trị › Bộ bản đồ
    </RouterLink>
  </div>
</template>
