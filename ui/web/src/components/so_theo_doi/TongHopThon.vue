<script setup lang="ts">
// Bảng tổng hợp theo thôn / thôn cũ của trang Sổ theo dõi (20/11/2026 — chỉ máy chủ trung tâm): mỗi thôn số thửa, đã nộp hồ sơ GCN/GT,
// đã nộp đơn ĐKĐĐ, còn thiếu (chưa nộp cả hai), tỷ lệ xong — số của CẢ sheet đang xem, không theo các ô lọc khác. Bấm dòng = chọn /
// bỏ chọn thôn đó (bảng thửa bên dưới chỉ còn thửa của thôn); bấm số Còn thiếu = chọn thôn + lọc Chưa nộp ở cả hai ô.
import { computed } from 'vue'
import { CAO_BANG_TONG_HOP_THON } from '../../kich-thuoc'
import { capXaDangChon } from '../../api/web'
import { chu, dinhDangSo } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import { nhanNhomThon, type NhomThon } from './nguon'

const props = defineProps<{ nhom: NhomThon[]; theo: string; chon: string; dangTai?: boolean }>()
const emit = defineEmits<{ chon: [string]; thieu: [string] }>()

type Dong = NhomThon & { xong: string }
const nghin = (n: number) => dinhDangSo(n)
const dong = computed<Dong[]>(() => props.nhom.map(n => ({ ...n, xong: n.tong ? `${Math.round(((n.tong - n.thieu) / n.tong) * 1000) / 10}%` : '—' })))
const cot = computed<Cot<Dong>[]>(() => [
  { khoa: 'ten', giaTri: d => nhanNhomThon(d.ten), nhan: props.theo === 'thon_cu' ? chu('tht.thon_cu') : chuThon(capXaDangChon()),
    goiY: props.theo === 'thon_cu' ? chu('tht.goi_y_thon_cu')
      : chu('tht.goi_y_thon', { thon: chuThonNho(capXaDangChon()) }) },
  { khoa: 'tong', nhan: chu('tht.so_thua'), so: true, giaTri: d => d.tong },
  { khoa: 'gcn', nhan: chu('tht.da_nop_gcn'), so: true, giaTri: d => d.gcn, goiY: chu('tht.goi_y_gcn') },
  { khoa: 'don', nhan: chu('tht.da_nop_don'), so: true, giaTri: d => d.don, goiY: chu('tht.goi_y_don') },
  { khoa: 'thieu', nhan: chu('tht.con_thieu'), so: true, giaTri: d => d.thieu, goiY: chu('tht.goi_y_thieu') },
  { khoa: 'xong', nhan: chu('tht.xong'), so: true, giaTri: d => (d.tong ? (d.tong - d.thieu) / d.tong : -1) },
])
</script>

<template>
  <!-- không chia trang có chủ đích: mỗi thôn / thôn cũ của xã một dòng (vài chục là nhiều nhất), cuộn trong khung 300 px -->
  <BangDuLieu class="max-w-4xl" :cot="cot" :dong="dong" khoa-dong="ten" :co-trang="0" khong-tim :cao="CAO_BANG_TONG_HOP_THON" :dang-tai="dangTai"
              :lop-dong="d => (d.ten === chon ? 'gtdd-thon-chon' : 'cursor-pointer')" @bam="d => emit('chon', d.ten === chon ? '' : d.ten)">
    <template #o-xong="{ dong: d }">{{ d.xong }}</template>
    <template #o-tong="{ dong: d }">{{ nghin(d.tong) }}</template>
    <template #o-gcn="{ dong: d }">{{ nghin(d.gcn) }}</template>
    <template #o-don="{ dong: d }">{{ nghin(d.don) }}</template>
    <template #o-thieu="{ dong: d }">
      <UButton v-if="d.thieu" :label="nghin(d.thieu)" color="primary" variant="link" size="xs" class="p-0 font-semibold underline"
               :aria-label="chu('tht.aria_xem_thieu', { so: d.thieu, ten: nhanNhomThon(d.ten) })" @click.stop="emit('thieu', d.ten)" />
      <span v-else>0</span>
    </template>
  </BangDuLieu>
</template>

<style scoped>
:deep(.gtdd-thon-chon) { background: var(--gtdd-nen-chon, color-mix(in oklab, var(--gtdd-chinh) var(--gtdd-khoang-12-phan-tram), transparent)); cursor: pointer; }
</style>
