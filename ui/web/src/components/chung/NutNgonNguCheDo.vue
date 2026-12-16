<script setup lang="ts">
// Nút chuyển ngôn ngữ vi/en và chế độ sáng/tối ở hàng đầu của vỏ (15/12/2026 — #1046/#1047): ngôn ngữ bấm là qua
// lại vi ↔ en; chế độ bấm vòng theo hệ thống → sáng → tối. Lựa chọn lưu ở localStorage (ngon-ngu.ts / sang-toi.ts).
import { computed } from 'vue'
import { chu, datNgonNgu, ngonNgu } from '../../ngon-ngu'
import { cheDo, cheDoKeTiep, datCheDo } from '../../sang-toi'
import { bieuTuong } from '../../bieu-tuong'

const ngonNguKe = computed(() => (ngonNgu.value === 'vi' ? 'en' : 'vi'))
const nhanNgonNgu = computed(() => chu('nut.doi_ngon_ngu', { ngon_ngu: chu(`nut.ten_ngon_ngu_${ngonNguKe.value}`) }))
const bieuTuongCheDo = computed(() => bieuTuong({ 'he-thong': 'che_do_he_thong', sang: 'che_do_sang', toi: 'che_do_toi' }[cheDo.value]))
const KHOA_CHE_DO = { 'he-thong': 'nut.che_do_he_thong', sang: 'nut.che_do_sang', toi: 'nut.che_do_toi' } as const
const nhanCheDo = computed(() => chu('nut.che_do', { che_do: chu(KHOA_CHE_DO[cheDo.value]) }))
</script>

<template>
  <span class="flex items-center gap-1">
    <UButton color="neutral" variant="ghost" size="sm" :icon="bieuTuong('ngon_ngu')" :label="ngonNgu.toUpperCase()"
             :aria-label="nhanNgonNgu" @click="datNgonNgu(ngonNguKe)" />
    <UButton color="neutral" variant="ghost" size="sm" square :icon="bieuTuongCheDo"
             :aria-label="nhanCheDo" @click="datCheDo(cheDoKeTiep(cheDo))" />
  </span>
</template>
