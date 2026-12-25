<script setup lang="ts">
// Ruột thanh bên Quản trị (UX-6, 16/12/2026): tên + danh sách mục + dải việc đang chạy + nút Về chương trình. Màn rộng nằm trong
// thanh bên cố định 248 px của pages/quan_tri.vue; màn hẹp (dưới 860 px — chung/man-hep.ts) nằm trong ngăn trượt USlideover của
// trang đó (như ThanhBenMuc của thanh bên chương trình). Bấm một mục (hay Về chương trình) thì phát `chon` để ngăn trượt đóng lại,
// kể cả bấm mục đang mở.
import type { NavigationMenuItem } from '@nuxt/ui'
import { bieuTuong } from '../../bieu-tuong'

// anTen: trong ngăn trượt màn hẹp, tiêu đề ngăn đã là "Quản trị" nên bỏ khối tên trùng
defineProps<{ menu: NavigationMenuItem[]; chayWeb: string; anTen?: boolean }>()
const emit = defineEmits<{ chon: [] }>()

function bam(e: MouseEvent) {
  if ((e.target as HTMLElement).closest('a')) emit('chon')
}
</script>

<template>
  <div class="gtdd-qtb" @click="bam">
    <div v-if="!anTen" class="gtdd-qtb__ten">
      <UIcon :name="bieuTuong('admin_panel_settings')" class="size-6" />
      <div>
        <div class="text-sm font-semibold leading-tight">Quản trị</div>
        <div class="text-xs text-[var(--gtdd-chu-phu)]">Bá Nin · quản trị viên</div>
      </div>
    </div>
    <UNavigationMenu orientation="vertical" :items="menu" color="neutral" />
    <div class="mt-auto flex flex-col gap-2">
      <div v-if="chayWeb" class="gtdd-qtb__chay" role="status">Đang chạy: {{ chayWeb }}</div>
      <USeparator />
      <!-- 28/11/2026, người dùng "bỏ text đi": chỉ mũi tên, tên ở tooltip / aria-label -->
      <UTooltip text="Về chương trình">
        <UButton :icon="bieuTuong('arrow_back')" to="/" color="neutral" variant="ghost" class="self-start" aria-label="Về chương trình" />
      </UTooltip>
    </div>
  </div>
</template>

<style scoped>
.gtdd-qtb { display: flex; flex: 1; flex-direction: column; gap: var(--gtdd-khoang-12); min-height: 0; }
.gtdd-qtb__ten { display: flex; align-items: center; gap: var(--gtdd-khoang-10); padding: 2px 8px 10px; border-bottom: 1px solid var(--gtdd-thanh-ben-vien); }
.gtdd-qtb__chay { padding: 6px 10px; border-radius: var(--gtdd-bo-goc); background: var(--gtdd-nen-dang-chay); font-size: var(--gtdd-co-chu-13); }
</style>
