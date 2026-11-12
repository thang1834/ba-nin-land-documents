<script setup lang="ts">
// Hộp "Danh sách đã làm" (01 mục 4.4, D.18–D.19, D.114): "— không —" + file *.xls* trong dau_vao/excel/ TRÊN MÁY; chọn file / đổi
// sheet là đọc thử ngay (lần đầu ~10 giây) → "Đọc được N mã GCN …" hoặc câu lỗi; file đã chọn mà đọc lỗi → Lưu khóa. File đang khai
// không còn trong thư mục → cảnh báo rõ (A2). Lưu qua cổng ngữ cảnh (409 khi tab khác đổi địa bàn).
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

const KHONG = '— không —'
const CHU_THICH = 'Báo cáo BIEU 01 của những hồ sơ GCN **đã thu, đã nhập trước đây** (Biểu 1), đặt trong `dau_vao/excel/` của địa bàn. '
  + 'Hồ sơ có mã trong file này: Bước 4 không OCR, Bước 5 không xuất và không đánh dấu sổ, trang Rà soát báo. Chọn *— không —* để bỏ.'

interface DaLam { tep: string[]; file_chon: string; sheet: string; sheet_mac_dinh: string; canh_bao: string }

const mo = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ luu: [] }>()
const v = useViec()
const d = ref<DaLam | null>(null)
const file = ref(KHONG)
const sheet = ref('')
const docThu = ref<{ cau: string } | null>(null)
const loiDoc = ref('')
const dangDoc = ref(false)
let lan = 0

watch(mo, async m => {
  if (!m) return
  d.value = null
  try {
    d.value = await api.get<DaLam>('/api/quan-tri-dia-ban/da-lam')
    file.value = d.value.file_chon || KHONG
    sheet.value = d.value.sheet
  } catch (e) {
    loiDoc.value = e instanceof LoiApi ? e.loi : ''
  }
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })

let hen: ReturnType<typeof setTimeout> | null = null
watch([file, sheet], () => {
  docThu.value = null
  loiDoc.value = ''
  if (hen) clearTimeout(hen)
  if (file.value === KHONG) return
  hen = setTimeout(async () => {
    const so = ++lan
    dangDoc.value = true
    try {
      const r = await api.post<{ cau: string }>('/api/quan-tri-dia-ban/da-lam/doc-thu', { file: file.value, sheet: sheet.value })
      if (so === lan) docThu.value = r
    } catch (e) {
      if (so === lan) loiDoc.value = e instanceof LoiApi ? e.loi : 'Không đọc được file.'
    } finally {
      if (so === lan) dangDoc.value = false
    }
  }, 300)
})

const luaChon = computed(() => [KHONG, ...(d.value?.tep ?? [])])
const luu = useHanhDong(async () => {
  await api.put('/api/quan-tri-dia-ban/da-lam', { file: file.value === KHONG ? null : file.value, sheet: sheet.value })
  emit('luu')
  mo.value = false
})
const khoaLuu = computed(() => !d.value || !!v.tt?.dang_chay || (file.value !== KHONG && (!docThu.value || dangDoc.value)))
</script>

<template>
  <UModal v-model:open="mo" title="Danh sách đã làm" :ui="{ content: 'max-w-lg' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>
        <UAlert v-if="d?.canh_bao" color="warning" variant="subtle" :description="d.canh_bao" />
        <UFormField label="File đã làm (trong dau_vao/excel/)"><USelect v-model="file" :items="luaChon" class="w-full" /></UFormField>
        <UFormField label="Sheet"><UInput v-model="sheet" :placeholder="d?.sheet_mac_dinh" class="w-full" /></UFormField>
        <p v-if="dangDoc" class="text-sm text-[var(--gtdd-chu-phu)]">Đang đọc thử file…</p>
        <p v-else-if="docThu" class="text-sm text-[var(--gtdd-chu-phu)]">{{ docThu.cau }}</p>
        <UAlert v-if="loiDoc" color="error" variant="subtle" :description="loiDoc" />
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="khoaLuu" :loading="luu.dang.value" @click="luu.chay()" />
        <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="mo = false" />
      </div>
    </template>
  </UModal>
</template>
