<script setup lang="ts">
// Hộp hỏi lại khi chuyển trang trong ứng dụng mà trang còn việc chưa lưu (13/11/2026 — thay window.confirm của trình duyệt). Mở bằng
// useOverlay (hoi-roi-trang.ts): phát close(true) = rời trang, close(false) = ở lại; Esc / bấm ra ngoài / nút × = ở lại.
// `tieuDe` / `nhanRoi`: cùng hộp cho việc đổi địa bàn khi trang còn việc dở ("Đổi địa bàn?" — 17/11/2026); `nhanO` / `mau`: hỏi lại trước khi
// khôi phục ở khung Lịch sử (lich_su/LichSu.vue — 23/11/2026).
import { computed } from 'vue'
import { chu } from '../../ngon-ngu'

const props = withDefaults(defineProps<{ cau: string; tieuDe?: string; nhanRoi?: string; nhanO?: string; mau?: 'error' | 'primary' }>(),
  { mau: 'error' })
// Mặc định theo khóa i18n chung.* (#1046) qua computed để đổi ngôn ngữ lúc hộp đang mở vẫn vẽ lại; chỗ gọi truyền nhãn riêng thì giữ nguyên nhãn đó.
const tieuDeHien = computed(() => props.tieuDe ?? chu('chung.roi_trang_hoi'))
const nhanRoiHien = computed(() => props.nhanRoi ?? chu('chung.roi_trang'))
const nhanOHien = computed(() => props.nhanO ?? chu('chung.o_lai'))
const emit = defineEmits<{ close: [roi: boolean] }>()
</script>

<template>
  <UModal :title="tieuDeHien" :ui="{ content: 'max-w-md' }" :close="{ onClick: () => emit('close', false) }">
    <template #body>
      <p class="text-sm">{{ cau }}</p>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton :label="nhanOHien" color="neutral" variant="outline" class="flex-1 justify-center" @click="emit('close', false)" />
        <UButton :label="nhanRoiHien" :color="mau" class="flex-1 justify-center" @click="emit('close', true)" />
      </div>
    </template>
  </UModal>
</template>
