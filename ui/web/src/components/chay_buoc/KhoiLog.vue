<script setup lang="ts">
// Khối Log cuối trang Chạy bước (03 mục 3.11, D.49–D.50): log của việc đang chạy / vừa xong của CẢ ứng dụng (có thể là việc của trang
// khác), 2000 dòng cuối (một lần đọc /api/viec/log trả tối đa DONG_TOI_DA = 2000 dòng; đặc tả D.49 ghi 3000 — soát PR #145), mở sẵn
// khi việc gần nhất thuộc luồng này; lọc Chỉ cảnh báo & lỗi, ⬇ Tải log (.txt), gom theo hồ sơ (LogView).
import { computed, ref, watch } from 'vue'
import { useLogViec } from '../../api/log-viec'
import { useViec } from '../../api/viec'
import LogView from '../chung/LogView.vue'
import type { Luong } from './trang-thai'

const props = defineProps<{ luong: Luong }>()
const v = useViec()
const { dong } = useLogViec(() => 2000)
const cua = computed(() => !!v.tt?.buoc && (v.tt.buoc.luong === props.luong || v.tt.buoc.luong === null))
const mo = ref(false)
watch(() => v.tt?.ma_viec, () => { mo.value = !!v.tt?.ma_viec && cua.value }, { immediate: true })
</script>

<template>
  <UCollapsible v-model:open="mo">
    <UButton label="Log" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
    <template #content>
      <div class="pt-2">
        <LogView :dong="dong" :cao="520" :cho-tai="!!v.tt?.ma_viec" trong="(chưa có)" />
      </div>
    </template>
  </UCollapsible>
</template>
