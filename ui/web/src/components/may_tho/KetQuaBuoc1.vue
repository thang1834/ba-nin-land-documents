<script setup lang="ts">
// Khung kết quả lần chạy Bước 1 gần nhất trên máy chủ (trang Chạy bước Excel, máy chủ trung tâm) — như KetQuaChay.vue của trang
// trên máy: câu xong / dừng vì lỗi, dòng thống kê của script, dòng lỗi, câu "Tiếp theo". Nội dung dựng ở may-tho.ts (khungKetQuaBuoc1)
// từ `ket_qua` của việc: máy chủ đã tóm tắt nhật ký (dong_thong_ke / dong_loi) và ghi bảng Bước 1 của địa bàn (phan_loai).
import { computed } from 'vue'
import { capXaDangChon } from '../../api/web'
import { chu } from '../../ngon-ngu'
import { chuThonNho } from '../chung/cap-don-vi'
import { khungKetQuaBuoc1, type ViecTho } from './may-tho'

const props = defineProps<{ viec: ViecTho }>()
const k = computed(() => khungKetQuaBuoc1(props.viec))
</script>

<template>
  <section class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <UAlert :color="k.muc" variant="subtle">
      <template #description>
        {{ k.cau }}
        <div v-for="(d, i) in k.dongLoi" :key="i" class="mt-1"><code>{{ d }}</code></div>
      </template>
    </UAlert>
    <p v-for="(d, i) in k.dong" :key="i" class="text-sm text-[var(--gtdd-chu-phu)]">{{ d }}</p>
    <UAlert v-if="k.phanLoaiLoi" color="warning" variant="subtle" :description="k.phanLoai" />
    <p v-else-if="k.phanLoai" class="text-sm text-[var(--gtdd-chu-phu)]">{{ k.phanLoai }}</p>
    <UAlert v-if="k.xungDot.length" color="warning" variant="subtle"
            :description="chu('b1.xung_dot', { ds: k.xungDot.join(', ') })" />
    <p v-if="k.tiepTheo === 'so_theo_doi'">
      {{ chu('b1.tiep_so_truoc') }}<RouterLink to="/so_theo_doi" class="underline">{{ chu('b1.tiep_so_link') }}</RouterLink>{{ chu('b1.tiep_so_giua') }}<RouterLink to="/nhap_don" class="underline">{{ chu('b1.tiep_don_link') }}</RouterLink>.
    </p>
    <p v-else-if="k.tiepTheo === 'tach'" class="text-sm text-[var(--gtdd-chu-phu)]">
      {{ chu('b1.tiep_tach', { cap: chuThonNho(capXaDangChon()) }) }}
    </p>
  </section>
</template>
