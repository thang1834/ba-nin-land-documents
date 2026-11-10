<script setup lang="ts">
// Khung log (thay iframe logview.render): tô màu theo logview.classify của máy chủ (trường `lop`), lọc "Chỉ cảnh báo & lỗi", bám đuôi
// khi đang ở cách đáy < 40 px, giữ vị trí cuộn khi có dòng mới mà người dùng đang đọc phía trên; chữ log chỉ là văn bản (không v-html).
// Gom theo hồ sơ Bước 4 / danh sách ↳ dưới ⚠ (logview.nhom_ho_so, nhom_chi_tiet): phiên C2 thêm khi port trang Chạy bước.
import { computed, nextTick, ref, watch } from 'vue'
import { api } from '../../api/client'
import type { DongLog } from '../../api/viec'
import { useHanhDong } from '../../api/hanh-dong'

const props = withDefaults(defineProps<{ dong: DongLog[]; cao?: number; choTai?: boolean; trong?: string }>(),
  { cao: 360, choTai: true, trong: '(chưa có log)' })

const khung = ref<HTMLElement | null>(null)
const chiLoi = ref(false)
const hien = computed(() => (chiLoi.value ? props.dong.filter(d => d.lop === 'err' || d.lop === 'warn') : props.dong))
const tai = useHanhDong(() => api.taiFile('/api/viec/log/tai', 'log.txt'))

watch(() => props.dong.length, async () => {
  const k = khung.value
  const cuoi = !k || k.scrollHeight - k.scrollTop - k.clientHeight < 40
  await nextTick()
  if (cuoi && khung.value) khung.value.scrollTop = khung.value.scrollHeight
})
</script>

<template>
  <div class="flex flex-col gap-2">
    <div class="flex items-center gap-3">
      <UCheckbox v-model="chiLoi" label="Chỉ cảnh báo & lỗi" />
      <UButton v-if="choTai" label="⬇ Tải log" color="neutral" variant="ghost" size="sm" :loading="tai.dang.value" @click="tai.chay()" />
    </div>
    <div ref="khung" class="gtdd-log" :style="{ maxHeight: `${cao}px` }">
      <template v-if="hien.length">
        <div v-for="d in hien" :key="d.so" :class="d.lop">{{ d.chu || ' ' }}</div>
      </template>
      <div v-else class="dim">{{ trong }}</div>
    </div>
  </div>
</template>
