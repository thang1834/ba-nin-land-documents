<script setup lang="ts">
// Hộp "Mã xã" (01 mục 4.3, D.17, D.74, D.113): mở ra luôn điền mã đang có (sửa lỗi Streamlit mở lại bị trống — B12); trống hoặc không
// đúng 5 chữ số → Lưu khóa (máy chủ kiểm lại, 422). Lưu qua cổng ngữ cảnh: tab khác vừa đổi địa bàn → 409, không ghi.
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

const CHU_THICH = 'Mã đơn vị hành chính cấp xã sau sáp nhập, đúng 5 chữ số (Cẩm Lý `07519`). Máy điền vào cột B *Mã ĐVHC cấp xã* của '
  + 'báo cáo BIEU 01 và dùng đặt mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` cho đơn đăng ký chưa có GCN.'

const mo = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ luu: [] }>()
const v = useViec()
const ma = ref('')

watch(mo, async m => {
  if (!m) return
  ma.value = ''
  try {
    ma.value = (await api.get<{ ma_xa: string }>('/api/quan-tri-dia-ban/khai-bao')).ma_xa
  } catch { /* chưa đọc được: ô trống */ }
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })

const s = computed(() => ma.value.trim())
const loi = computed(() => (s.value && !/^\d{5}$/.test(s.value)
  ? `Mã xã "${s.value}" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã (ví dụ 07519)` : ''))
const luu = useHanhDong(async () => {
  await api.put('/api/quan-tri-dia-ban/ma-xa', { ma_xa: s.value })
  emit('luu')
  mo.value = false
})
</script>

<template>
  <UModal v-model:open="mo" title="Mã xã" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>
        <UFormField label="Mã xã"><UInput v-model="ma" :maxlength="5" class="w-full" /></UFormField>
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="!s || !!loi || !!v.tt?.dang_chay"
                 :loading="luu.dang.value" @click="luu.chay()" />
        <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="mo = false" />
      </div>
    </template>
  </UModal>
</template>
