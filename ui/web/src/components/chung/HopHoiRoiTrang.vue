<script setup lang="ts">
// Hộp hỏi lại khi chuyển trang trong ứng dụng mà trang còn việc chưa lưu (13/11/2026 — thay window.confirm của trình duyệt). Mở bằng
// useOverlay (hoi-roi-trang.ts): phát close(true) = rời trang, close(false) = ở lại; Esc / bấm ra ngoài / nút × = ở lại.
// `tieuDe` / `nhanRoi`: cùng hộp cho việc đổi địa bàn khi trang còn việc dở ("Đổi địa bàn?" — 17/11/2026).
withDefaults(defineProps<{ cau: string; tieuDe?: string; nhanRoi?: string }>(), { tieuDe: 'Rời trang?', nhanRoi: 'Rời trang' })
const emit = defineEmits<{ close: [roi: boolean] }>()
</script>

<template>
  <UModal :title="tieuDe" :ui="{ content: 'max-w-md' }" :close="{ onClick: () => emit('close', false) }">
    <template #body>
      <p class="text-sm">{{ cau }}</p>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Ở lại" color="neutral" variant="outline" class="flex-1 justify-center" @click="emit('close', false)" />
        <UButton :label="nhanRoi" color="error" class="flex-1 justify-center" @click="emit('close', true)" />
      </div>
    </template>
  </UModal>
</template>
