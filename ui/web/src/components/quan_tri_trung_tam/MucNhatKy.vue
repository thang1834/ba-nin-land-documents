<script setup lang="ts">
// Mục Nhật ký của máy chủ trung tâm ở trang Quản trị: 50 dòng mới nhất (giờ Việt Nam, Gmail + số máy, việc đã làm), lọc theo người, nút
// Xem cũ hơn tải tiếp 50 dòng trước dòng cuối đang có. Trước app 0.5.0 là phần Nhật ký của thẻ Quản trị trong cửa sổ vỏ (vo_app
// QuanTri.vue); 16/11/2026 người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ không để ở màn chờ này
// nha" → chuyển vào trang Quản trị, gọi thẳng máy chủ trung tâm (quan-tri-trung-tam.ts). Bảng chỉ đọc (BangDuLieu), không chia trang:
// các trang cũ hơn nối vào cuối bảng.
import { computed, onMounted } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { bieuTuong } from '../../bieu-tuong'
import { gio, moTaNhatKy, taoQuanTri, type DongNhatKy } from './quan-tri-trung-tam'

const { tt, napNhatKy, emailCua } = taoQuanTri()
onMounted(() => napNhatKy())

const nguoiCua = (d: DongNhatKy) => emailCua(d.nguoi_dung_id) || 'lệnh trên máy chủ'
const COT: Cot<DongNhatKy>[] = [
  { khoa: 'luc', nhan: 'Lúc' },
  { khoa: 'nguoi', nhan: 'Người', giaTri: nguoiCua },
  { khoa: 'thiet_bi_id', nhan: 'Máy số', so: true },
  { khoa: 'viec', nhan: 'Việc', giaTri: moTaNhatKy, lop: 'whitespace-normal' },
]

// 0 = mọi người (USelect cần giá trị, không nhận null)
const CHON_NGUOI = computed(() => [{ label: 'Mọi người', value: 0 }, ...tt.nguoi.map(n => ({ label: n.email, value: n.id }))])
const loc = computed({
  get: () => tt.locNguoi ?? 0,
  set: v => {
    tt.locNguoi = Number(v) || null
    void napNhatKy()
  },
})
</script>

<template>
  <section class="gtdd-qt-the">
    <div class="flex flex-wrap items-center gap-2">
      <h2 class="min-w-0 flex-1 font-semibold">Nhật ký</h2>
      <USelect v-model="loc" :items="CHON_NGUOI" class="w-64 max-w-full" aria-label="Lọc theo người" />
      <UButton label="Tải lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="sm" :loading="tt.dang" @click="napNhatKy()" />
    </div>
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />

    <BangDuLieu v-if="tt.nhatKy.length || !tt.daNap" :cot="COT" :dong="tt.nhatKy" :khoa-dong="d => String(d.id)" :co-trang="0"
                :nhan-dong="d => `dòng ${d.id}`" :dang-tai="!tt.daNap" nho-loc="quan_tri_nhat_ky">
      <template #o-luc="{ dong }">{{ gio(dong.luc) }}</template>
      <template #o-nguoi="{ dong }">
        <span :class="{ 'text-[var(--gtdd-chu-phu)]': dong.nguoi_dung_id == null }">{{ nguoiCua(dong) }}</span>
      </template>
      <template #o-thiet_bi_id="{ dong }">{{ dong.thiet_bi_id ?? '' }}</template>
    </BangDuLieu>
    <UEmpty v-else-if="!tt.loi" :icon="bieuTuong('schedule')" title="Chưa có gì trong nhật ký" variant="naked" />

    <div v-if="tt.conNhatKy">
      <UButton label="Xem cũ hơn" :icon="bieuTuong('keyboard_arrow_down')" color="neutral" variant="outline" size="sm" :loading="tt.dang"
               @click="napNhatKy(true)" />
    </div>
  </section>
</template>
