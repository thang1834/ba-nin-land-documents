<script setup lang="ts">
// Một hàng hồ sơ phiên đơn ĐKĐĐ ở cột Theo ngày (DonDaLuu.vue trên máy, DonTrungTam.vue máy chủ trung tâm — ho-so-ddk.ts): bấm → phát
// `nap` (cột tải kết quả đọc, trang nạp vào form như đơn mới — 18/11/2026); chuột phải (phím Menu / Shift + F10): Xem PDF đơn / CCCD,
// Xuất PDF (tải về). Họ tên, mã là dữ
// liệu: chỉ hiện bằng {{ }}.
import { bieuTuong } from '../../bieu-tuong'
import { MUC_XEM_CCCD, MUC_XEM_PDF, MUC_XUAT_PDF } from './da-luu'
import { CAU_LOAI, cauHoSo, type HoSoDdk, NHAN_LOAI, nhanPhuHoSo } from './ho-so-ddk'

const props = defineProps<{ h: HoSoDdk; nhanNgay?: string; chon?: boolean }>()
const phat = defineEmits<{ nap: []; mo: [loai: 'don' | 'cccd']; tai: [] }>()
const muc = () => [
  ...(props.h.co_don ? [{ label: MUC_XEM_PDF, icon: bieuTuong('picture_as_pdf'), onSelect: () => phat('mo', 'don') }] : []),
  ...(props.h.co_gt ? [{ label: MUC_XEM_CCCD, icon: bieuTuong('description'), onSelect: () => phat('mo', 'cccd') }] : []),
  ...(props.h.co_don ? [{ label: MUC_XUAT_PDF, icon: bieuTuong('tai'), onSelect: () => phat('tai') }] : []),
]
</script>

<template>
  <UContextMenu :items="muc()">
    <div class="dl-hang">
      <button type="button" class="dl-mo" :class="{ chon }" :title="cauHoSo(h)" @click="phat('nap')">
        <span class="dl-ten">
          <strong>{{ h.ho_ten || '(chưa đọc được họ tên)' }}</strong>
          <small class="dl-loai" :title="CAU_LOAI">{{ NHAN_LOAI }}</small>
        </span>
        <span class="dl-ma">{{ h.ma }}</span>
        <small>{{ nhanPhuHoSo(h, nhanNgay) }}</small>
      </button>
    </div>
  </UContextMenu>
</template>

<style scoped>
/* như hàng đơn của DonDaLuu.vue / DonTrungTam.vue */
.dl-hang { display: flex; border-radius: 8px; }
.dl-hang:hover { background: #f4f4f4; }
.dl-hang:has(.chon) { background: #ececec; }
.dl-mo { display: flex; flex: 1 1 0; min-width: 0; flex-direction: column; gap: 1px; padding: 7px 10px; text-align: left; font-size: 13px; }
.dl-mo strong, .dl-mo span, .dl-mo small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl-mo strong { font-weight: 500; font-size: 14px; }
.dl-ma { color: #5d5d5d; font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; }
.dl-ten { display: flex; align-items: baseline; gap: 8px; }
.dl-ten strong { flex: 1 1 0; min-width: 0; }
.dl-loai { flex: none; padding: 0 6px; border: 1px solid #d9d9d9; border-radius: 999px; font-size: 11px; color: #5d5d5d; }
.dl-mo small { font-size: 12px; color: #8f8f8f; }
</style>
