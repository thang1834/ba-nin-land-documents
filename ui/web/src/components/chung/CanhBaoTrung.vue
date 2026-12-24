<script setup lang="ts">
// Cảnh báo trùng xuyên trang cạnh một ô nhập (CN-5 — kiem-trung.ts): có nơi khác đã có đúng mã / tờ–thửa / CCCD thì hiện nút vàng nhỏ,
// bấm xem danh sách và mở bản kia. Không có gì / lỗi → không hiện gì. Chỉ cảnh báo, không chặn lưu.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { trangThai } from '../../api/trang-thai'
import { trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { ariaCanhBao, type KetQuaKiem, nhanCanhBao, nhomCanhBao, type OKiem, taoBoKiem } from './kiem-trung'

const p = defineProps<OKiem & { diaBanId: number | null | undefined }>()
// POST thân JSON: số CCCD không nằm trong địa chỉ (nhật ký proxy, lịch sử trình duyệt); POST không tự thử lại
const bo = taoBoKiem((id, tham, huy) => trungTam.post<KetQuaKiem>(`/api/v1/dia-ban/${id}/kiem-trung`, tham, { huy }))
watch(() => [p.diaBanId, p.ma, p.to, p.thua, p.cccd, p.boQuaDon, p.boQuaTn], () => bo.dat(p.diaBanId, p), { immediate: true })
onBeforeUnmount(bo.dung)
const nhom = computed(() => nhomCanhBao(bo.tt.ketQua, trangThai.khoiDong?.trang ?? []))
const mo = ref(false)
</script>

<template>
  <UPopover v-if="nhom.length" v-model:open="mo" :content="{ align: 'start' }">
    <UButton :label="nhanCanhBao(nhom)" :aria-label="ariaCanhBao(nhom)" :icon="bieuTuong('warning')" color="warning" variant="soft" size="xs" class="kt-canh-bao" />
    <template #content>
      <div class="flex max-h-80 max-w-sm flex-col gap-2 overflow-auto p-3 text-sm">
        <div v-for="n in nhom" :key="n.ma">
          <p class="font-medium">{{ n.tieuDe }}</p>
          <div v-for="(d, i) in n.ds" :key="i" class="flex flex-col">
            <UButton v-if="d.to" :label="d.nhan" :to="d.to" color="neutral" variant="link" size="xs" class="p-0" @click="mo = false" />
            <span v-else>{{ d.nhan }}</span>
            <span class="text-xs text-muted">{{ d.phu }}</span>
          </div>
          <p v-if="n.conNua" class="text-xs text-muted">{{ chu('trung.con_nua') }}</p>
        </div>
      </div>
    </template>
  </UPopover>
</template>
