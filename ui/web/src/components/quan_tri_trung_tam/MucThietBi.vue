<script setup lang="ts">
// Mục Thiết bị của máy chủ trung tâm ở trang Quản trị: mọi máy đã đăng nhập app (còn hiệu lực trước, dùng gần nhất trước) — tên máy, số,
// loại, bản app, Gmail, lần dùng cuối, lúc thu hồi. Thu hồi (bấm hai lần: lần đầu nút thành "Bấm lần nữa để thu hồi") làm mọi phiên của
// máy đó hết hiệu lực ngay. Trước app 0.5.0 là phần Thiết bị của thẻ Quản trị trong cửa sổ vỏ (vo_app QuanTri.vue); 16/11/2026 người dùng:
// "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ không để ở màn chờ này nha" → chuyển vào trang Quản trị, gọi
// thẳng máy chủ trung tâm (quan-tri-trung-tam.ts). Bảng chỉ đọc (BangDuLieu), nút Thu hồi ở cột thao tác.
import { onMounted } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { gio, taoHaiLan, taoQuanTri, tenBan, type ThietBi } from './quan-tri-trung-tam'

const { tt, napThietBi, thuHoi, emailCua } = taoQuanTri()
const haiLan = taoHaiLan()
onMounted(napThietBi)

// giá trị sắp của cột giờ là chuỗi ISO (đúng thứ tự thời gian); ô hiện giờ Việt Nam qua slot
const COT: Cot<ThietBi>[] = [
  { khoa: 'ten', nhan: 'Máy', giaTri: t => `${t.ten} ${t.id}` },
  { khoa: 'nguoi', nhan: 'Gmail', giaTri: t => emailCua(t.nguoi_dung_id) },
  { khoa: 'loai', nhan: 'Loại' },
  { khoa: 'ban_app', nhan: 'Bản app', so: true, giaTri: t => t.ban_app },
  { khoa: 'dung_cuoi_luc', nhan: 'Dùng cuối' },
  { khoa: 'thu_hoi_luc', nhan: 'Thu hồi' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

async function lamMoi() {
  haiLan.huy()
  await napThietBi()
}
function bamThuHoi(t: ThietBi) {
  haiLan.bam(`thu_hoi:${t.id}`, async () => {
    if (await thuHoi(t)) thongBao(tt.xong, 'success')
  })
}
</script>

<template>
  <section class="gtdd-qt-the">
    <div class="flex flex-wrap items-center gap-2">
      <h2 class="min-w-0 flex-1 font-semibold">Thiết bị</h2>
      <UButton label="Tải lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="sm" :loading="tt.dang" @click="lamMoi" />
    </div>
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />

    <BangDuLieu v-if="tt.thietBi.length || !tt.daNap" :cot="COT" :dong="tt.thietBi" :khoa-dong="t => String(t.id)" :nhan-dong="t => t.ten"
                :dang-tai="!tt.daNap" :lop-dong="t => (t.thu_hoi_luc ? 'gtdd-qt-chua' : '')">
      <template #o-ten="{ dong }">
        <span class="font-medium">{{ dong.ten }}</span>
        <span class="ml-1.5 text-xs text-[var(--gtdd-chu-phu)]">số {{ dong.id }}</span>
      </template>
      <template #o-ban_app="{ dong }">{{ tenBan(dong.ban_app) }}</template>
      <template #o-dung_cuoi_luc="{ dong }">{{ gio(dong.dung_cuoi_luc) }}</template>
      <template #o-thu_hoi_luc="{ dong }">
        <template v-if="dong.thu_hoi_luc">{{ gio(dong.thu_hoi_luc) }}</template>
      </template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UBadge v-if="dong.thu_hoi_luc" label="Đã thu hồi" color="neutral" variant="subtle" />
          <UButton v-else :label="haiLan.cho.value === `thu_hoi:${dong.id}` ? 'Bấm lần nữa để thu hồi' : 'Thu hồi'" :icon="bieuTuong('block')"
                   color="error" variant="outline" size="xs" :disabled="tt.dang" :aria-label="`Thu hồi máy ${dong.ten}`"
                   @click="bamThuHoi(dong)" />
        </div>
      </template>
    </BangDuLieu>
    <UEmpty v-else-if="!tt.loi" :icon="bieuTuong('smartphone')" title="Chưa có máy nào đăng nhập" variant="naked" />
  </section>
</template>
