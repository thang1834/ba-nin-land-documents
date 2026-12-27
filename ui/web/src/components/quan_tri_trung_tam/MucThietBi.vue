<script setup lang="ts">
// Mục Thiết bị của máy chủ trung tâm ở trang Quản trị: mọi máy đã đăng nhập app (còn hiệu lực trước, dùng gần nhất trước) — tên máy, số,
// loại, bản app, Gmail, lần dùng cuối, lúc thu hồi. Thu hồi (bấm hai lần: lần đầu nút thành "Bấm lần nữa để thu hồi") làm mọi phiên của
// máy đó hết hiệu lực ngay. Trước app 0.5.0 là phần Thiết bị của thẻ Quản trị trong cửa sổ vỏ (vo_app QuanTri.vue); 16/11/2026 người dùng:
// "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ không để ở màn chờ này nha" → chuyển vào trang Quản trị, gọi
// thẳng máy chủ trung tâm (quan-tri-trung-tam.ts). Bảng chỉ đọc (BangDuLieu), nút Thu hồi ở cột thao tác. Tự nạp khi mở mục và sau Thu hồi;
// 28/11/2026 bỏ nút Tải lại (người dùng: "bỏ cái nút tải lại đi vì đâu cần đâu") — máy mới đăng nhập ở nơi khác hiện khi mở lại mục / F5.
// Nút Mã cài máy thợ (28/11/2026, BM-5): mã ghép một lần, hạn 10 phút, cho bộ cài banin-cai (`banin-cai cai --ma-ghep <mã>`) — chỉ phiên
// của mã này cấp được khóa thợ; mã QR Ghép điện thoại của trang Tiếp nhận / Nhập đơn thì không.
import { computed, onMounted } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { gio, taoHaiLan, taoQuanTri, tenBan, type ThietBi } from './quan-tri-trung-tam'

const { tt, napThietBi, thuHoi, taoMaCai, emailCua } = taoQuanTri()
const haiLan = taoHaiLan()
onMounted(napThietBi)

// giá trị sắp của cột giờ là chuỗi ISO (đúng thứ tự thời gian); ô hiện giờ Việt Nam qua slot
const COT = computed<Cot<ThietBi>[]>(() => [
  { khoa: 'ten', nhan: chu('qttb.cot_may'), giaTri: t => `${t.ten} ${t.id}` },
  { khoa: 'nguoi', nhan: chu('qttb.cot_gmail'), giaTri: t => emailCua(t.nguoi_dung_id) },
  { khoa: 'loai', nhan: chu('qttb.cot_loai') },
  { khoa: 'ban_app', nhan: chu('qttb.cot_ban_app'), so: true, giaTri: t => t.ban_app },
  { khoa: 'dung_cuoi_luc', nhan: chu('qttb.cot_dung_cuoi') },
  { khoa: 'thu_hoi_luc', nhan: chu('qttb.thu_hoi') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

function chepMa(ma: string) {
  navigator.clipboard?.writeText(ma).then(() => thongBao(chu('qttb.da_chep_ma'), 'success'), () => {})
}

function bamThuHoi(t: ThietBi) {
  haiLan.bam(`thu_hoi:${t.id}`, async () => {
    if (await thuHoi(t)) thongBao(tt.xong, 'success')
  })
}
</script>

<template>
  <section class="gtdd-qt-the" :aria-label="chu('qttb.aria_thiet_bi')">
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />
    <div v-if="tt.maCai" class="mb-3 flex flex-wrap items-center gap-2" :aria-label="chu('qttb.ma_cai')">
      <span class="text-sm">{{ chu('qttb.ma_cai') }}</span>
      <code class="rounded-sm bg-[var(--gtdd-nen-phu)] px-2 py-1 text-sm select-all">{{ tt.maCai.ma }}</code>
      <UButton :label="chu('qttb.chep')" :icon="bieuTuong('content_copy')" color="neutral" variant="ghost" size="xs" @click="chepMa(tt.maCai.ma)" />
      <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('qttb.ma_cai_het_han', { gio: gio(tt.maCai.het_han_luc) }) }}</span>
    </div>

    <BangDuLieu v-if="tt.thietBi.length || !tt.daNap" :cot="COT" :dong="tt.thietBi" :khoa-dong="t => String(t.id)" :nhan-dong="t => t.ten"
                :dang-tai="!tt.daNap" :lop-dong="t => (t.thu_hoi_luc ? 'gtdd-qt-chua' : '')">
      <template #cong-cu>
        <UTooltip :text="chu('qttb.ma_cai')">
          <UButton :icon="bieuTuong('add')" color="primary" size="sm" :aria-label="chu('qttb.ma_cai')" :disabled="tt.dang" @click="taoMaCai" />
        </UTooltip>
      </template>
      <template #o-ten="{ dong }">
        <span class="font-medium">{{ dong.ten }}</span>
        <span class="ml-1.5 text-xs text-[var(--gtdd-chu-phu)]">{{ chu('qttb.so_may', { id: dong.id }) }}</span>
      </template>
      <template #o-ban_app="{ dong }">{{ tenBan(dong.ban_app) }}</template>
      <template #o-dung_cuoi_luc="{ dong }">{{ gio(dong.dung_cuoi_luc) }}</template>
      <template #o-thu_hoi_luc="{ dong }">
        <template v-if="dong.thu_hoi_luc">{{ gio(dong.thu_hoi_luc) }}</template>
      </template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UBadge v-if="dong.thu_hoi_luc" :label="chu('qttb.da_thu_hoi')" color="neutral" variant="subtle" />
          <UButton v-else :label="haiLan.cho.value === `thu_hoi:${dong.id}` ? chu('qttb.bam_lan_nua') : chu('qttb.thu_hoi')" :icon="bieuTuong('block')"
                   color="error" variant="outline" size="xs" :disabled="tt.dang" :aria-label="chu('qttb.aria_thu_hoi_may', { ten: dong.ten })"
                   @click="bamThuHoi(dong)" />
        </div>
      </template>
    </BangDuLieu>
    <UEmpty v-else-if="!tt.loi" :icon="bieuTuong('smartphone')" :title="chu('qttb.chua_co_may')" variant="naked" />
  </section>
</template>
