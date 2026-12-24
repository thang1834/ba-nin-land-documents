<script setup lang="ts">
// Nhắc "Đọc bản đồ xong" khi đang ở trang khác (01 mục 3.5, D.117–D.118; 18/11/2026): việc Đọc bản đồ DGN ở máy thợ do chính người này
// xếp vừa kết thúc (api/viec-web.ts `viecWeb.banDo`, theo id việc) → thông báo nổi MỘT lần + khối nhắc (xanh / vàng) + liên kết "Xem kết
// quả ở Quản trị › Bộ bản đồ" (chỉ khi có trang Quản trị — quản trị viên). Thôi nhắc khi đã mở mục Bộ bản đồ của trang Quản trị. "Đã
// toast" và "đã xem" theo tab (bộ nhớ của tab, theo id việc).
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { useViecWeb } from '../../api/viec-web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'

const TRANG = '/quan_tri/bo_ban_do'
const route = useRoute()
const dangXem = computed(() => route.path === TRANG)
const coLienKet = computed(() => !!trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri'))
const nhac = ref<{ so_viec_xong: number; cau: string; muc: 'success' | 'warning' } | null>(null)
const daToast = new Set<number>()
const daXem = ref(new Set<number>())

const vw = useViecWeb()
watch(() => vw.banDo, b => { nhac.value = b ? { so_viec_xong: b.id, cau: b.cau, muc: b.muc } : null }, { immediate: true })

watch(() => [dangXem.value, nhac.value?.so_viec_xong], () => {
  const n = nhac.value
  if (!n) return
  if (dangXem.value) {
    daXem.value = new Set([...daXem.value, n.so_viec_xong])
    return
  }
  if (!daXem.value.has(n.so_viec_xong) && !daToast.has(n.so_viec_xong)) {
    daToast.add(n.so_viec_xong)
    thongBao(chu('chung.doc_ban_do_xong', { cau: n.cau }), n.muc === 'success' ? 'success' : 'error')
  }
}, { immediate: true })

const hien = computed(() => nhac.value && !dangXem.value && !daXem.value.has(nhac.value.so_viec_xong) ? nhac.value : null)
</script>

<template>
  <div v-if="hien" class="flex flex-col gap-1">
    <UAlert :color="hien.muc" variant="subtle" :description="chu('chung.doc_ban_do_xong_khoi', { cau: hien.cau })" />
    <RouterLink v-if="coLienKet" :to="TRANG" class="flex items-center gap-1 text-sm underline">
      <UIcon :name="bieuTuong('map')" class="size-4" /> {{ chu('chung.xem_ket_qua') }}
    </RouterLink>
  </div>
</template>
