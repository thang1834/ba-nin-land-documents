<script setup lang="ts">
// Dòng máy thợ nhận việc gọi 9router của quản trị viên + "9router trên máy này: sẵn sàng / không kết nối được (lý do)" — máy thợ báo khi hỏi
// việc (máy chủ không tự gọi 9router). Không có máy thợ đang chạy: câu của máy chủ kèm lệnh bật máy thợ. Thay nút Kiểm kết nối OCR của
// trang trên máy. Lệnh bật máy thợ CHỈ quản trị viên thấy (máy chủ cũng chỉ trả câu đó cho quản trị viên); 28/11/2026 — người khác: khi
// không máy thợ nào còn hỏi việc (api/viec-ton.ts, thanh bên đang đọc) chỉ một câu "Máy thợ đang tắt — nhờ quản trị viên bật".
import { computed } from 'vue'
import { viecTon } from '../../api/viec-ton'
import { chu } from '../../ngon-ngu'
import { bieuTuong } from '../../bieu-tuong'
import { cau9Router, cauMayDich, type TinhTrangMayTho } from './may-tho'
import { nhanCauChuaMayTho } from './nhan-may-tho'

const props = defineProps<{ tt: TinhTrangMayTho | null; tenMay: string }>()
const dich = computed(() => props.tt?.dich ?? null)
const ok = computed(() => !!dich.value?.llm?.ok)
const tatVoiNguoiThuong = computed(() => props.tt?.quan_tri === false && viecTon.dl?.may_tho.song === false)
</script>

<template>
  <div v-if="tt?.quan_tri" class="flex flex-col gap-1 text-sm">
    <template v-if="dich">
      <span class="text-[var(--gtdd-chu-phu)]">{{ cauMayDich(tt, tenMay) }}</span>
      <span class="flex items-center gap-1" :class="ok ? '' : 'text-[var(--ui-warning)]'">
        <UIcon :name="bieuTuong(ok ? 'check_circle' : 'warning')" class="size-4 shrink-0" />{{ cau9Router(dich) }}
      </span>
    </template>
    <UAlert v-else color="warning" variant="subtle" :description="nhanCauChuaMayTho(tt.cau)" />
  </div>
  <span v-else-if="tatVoiNguoiThuong" class="flex items-center gap-1 text-sm text-[var(--ui-warning)]">
    <UIcon :name="bieuTuong('warning')" class="size-4 shrink-0" />{{ chu('vt.may_tho_tat_nho') }}
  </span>
</template>
