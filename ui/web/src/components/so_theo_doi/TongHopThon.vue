<script setup lang="ts">
// Bảng tổng hợp theo thôn / thôn cũ của trang Sổ theo dõi (20/11/2026 — chỉ máy chủ trung tâm): mỗi thôn số thửa, đã nộp hồ sơ GCN/GT,
// đã nộp đơn ĐKĐĐ, còn thiếu (chưa nộp cả hai), tỷ lệ xong — số của CẢ sheet đang xem, không theo các ô lọc khác. Bấm dòng = chọn /
// bỏ chọn thôn đó (bảng thửa bên dưới chỉ còn thửa của thôn); bấm số Còn thiếu = chọn thôn + lọc Chưa nộp ở cả hai ô.
import { computed } from 'vue'
import { capXaDangChon } from '../../api/web'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import type { NhomThon } from './nguon'

const props = defineProps<{ nhom: NhomThon[]; theo: string; chon: string; dangTai?: boolean }>()
const emit = defineEmits<{ chon: [string]; thieu: [string] }>()

type Dong = NhomThon & { xong: string }
const nghin = (n: number) => n.toLocaleString('vi-VN')
const dong = computed<Dong[]>(() => props.nhom.map(n => ({ ...n, xong: n.tong ? `${Math.round(((n.tong - n.thieu) / n.tong) * 1000) / 10}%` : '—' })))
const cot = computed<Cot<Dong>[]>(() => [
  { khoa: 'ten', nhan: props.theo === 'thon_cu' ? 'Thôn cũ' : chuThon(capXaDangChon()),
    goiY: props.theo === 'thon_cu' ? 'Thửa ở tờ chung của nhiều thôn cũ tính cho mọi thôn cũ có tờ đó'
      : `Thửa ở tờ chung của nhiều ${chuThonNho(capXaDangChon())} tính cho mọi ${chuThonNho(capXaDangChon())} có tờ đó` },
  { khoa: 'tong', nhan: 'Số thửa', so: true, giaTri: d => d.tong },
  { khoa: 'gcn', nhan: 'Đã nộp GCN/GT', so: true, giaTri: d => d.gcn, goiY: 'Có mã hồ sơ GCN/GT hoặc đã thu GCN' },
  { khoa: 'don', nhan: 'Đã nộp đơn ĐKĐĐ', so: true, giaTri: d => d.don, goiY: 'Có mã đơn ĐKĐĐ hoặc đã thu CCCD' },
  { khoa: 'thieu', nhan: 'Còn thiếu', so: true, giaTri: d => d.thieu, goiY: 'Chưa nộp hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ — bấm số để xem các thửa' },
  { khoa: 'xong', nhan: 'Xong', so: true, giaTri: d => (d.tong ? (d.tong - d.thieu) / d.tong : -1) },
])
</script>

<template>
  <!-- không chia trang có chủ đích: mỗi thôn / thôn cũ của xã một dòng (vài chục là nhiều nhất), cuộn trong khung 300 px -->
  <BangDuLieu class="max-w-4xl" :cot="cot" :dong="dong" khoa-dong="ten" :co-trang="0" khong-tim :cao="300" :dang-tai="dangTai"
              :lop-dong="d => (d.ten === chon ? 'gtdd-thon-chon' : 'cursor-pointer')" @bam="d => emit('chon', d.ten === chon ? '' : d.ten)">
    <template #o-xong="{ dong: d }">{{ d.xong }}</template>
    <template #o-tong="{ dong: d }">{{ nghin(d.tong) }}</template>
    <template #o-gcn="{ dong: d }">{{ nghin(d.gcn) }}</template>
    <template #o-don="{ dong: d }">{{ nghin(d.don) }}</template>
    <template #o-thieu="{ dong: d }">
      <button v-if="d.thieu" type="button" class="gtdd-o-thieu" :aria-label="`Xem ${d.thieu} thửa còn thiếu của ${d.ten}`"
              @click.stop="emit('thieu', d.ten)">{{ nghin(d.thieu) }}</button>
      <span v-else>0</span>
    </template>
  </BangDuLieu>
</template>

<style scoped>
.gtdd-o-thieu { font-weight: 600; text-decoration: underline; color: var(--gtdd-chinh); cursor: pointer; }
:deep(.gtdd-thon-chon) { background: var(--gtdd-nen-chon, color-mix(in oklab, var(--gtdd-chinh) 12%, transparent)); cursor: pointer; }
</style>
