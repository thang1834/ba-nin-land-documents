<script setup lang="ts">
// Khung kết quả Bước 0 — Kiểm tra của bản web (trang Chạy bước Excel, Nơi làm = Máy chủ trung tâm): như KetQuaChay.vue + khối Log của
// trang trên máy — câu xong / dừng vì lỗi, ≤ 3 dòng lỗi, rồi toàn bộ nhật ký của scripts/0_kiem_tra.py trong LogView (Chỉ cảnh báo & lỗi,
// ⬇ Tải log). Bước 0 chạy ngay trên máy chủ (trung_tam/may_tho.kiem_buoc_0) nên kết quả về cùng lời gọi, không qua bảng việc.
import { computed, ref } from 'vue'
import LogView from '../chung/LogView.vue'
import { khungKetQuaBuoc0, luuNhatKy, type KetQuaBuoc0 } from './may-tho'

const props = defineProps<{ kq: KetQuaBuoc0; phien: string }>()
const k = computed(() => khungKetQuaBuoc0(props.kq))
const mo = ref(true)
</script>

<template>
  <section class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <UAlert :color="k.muc" variant="subtle">
      <template #description>
        {{ k.cau }}
        <div v-for="(d, i) in k.dongLoi" :key="i" class="mt-1"><code>{{ d }}</code></div>
      </template>
    </UAlert>
    <UCollapsible v-model:open="mo">
      <UButton label="Log" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <div class="pt-2">
          <LogView :dong="kq.nhat_ky" :cao="420" :tai-ve="() => luuNhatKy(kq.nhat_ky, `buoc_0_${phien}.txt`)" />
        </div>
      </template>
    </UCollapsible>
  </section>
</template>
