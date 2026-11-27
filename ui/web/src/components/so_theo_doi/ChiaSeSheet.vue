<script setup lang="ts">
// Hộp Chia sẻ Google Sheet "Sổ theo dõi theo thôn" (20/11/2026 — người có quyền sửa địa bàn, máy chủ trung tâm): link, danh sách Gmail xem
// được, thêm / bỏ một Gmail (chỉ quyền xem; Google gửi thư kèm link). Cùng cách với hộp Chia sẻ của Báo cáo ngày (tien_do/BaoCaoNgay.vue).
// 21/11/2026: dùng chung cho Sheet "Danh sách phân loại" của trang Chạy bước Excel (may_tho/Buoc1TrungTam.vue) — props nguon / tieuDe / moTa.
import { computed, ref, watch } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThonNho } from '../chung/cap-don-vi'
import KhungCho from '../chung/KhungCho.vue'
import { sheetSo, type ChiaSeSheet, type NguonChiaSe } from './nguon'

const props = defineProps<{ diaBanId: number; nguon?: NguonChiaSe; tieuDe?: string; moTa?: string }>()
const goi = computed<NguonChiaSe>(() => props.nguon ?? sheetSo(props.diaBanId))
const thonNho = computed(() => chuThonNho(capXaDangChon()))      // 'thôn' / 'TDP' theo cấp địa bàn (27/11/2026)
const mo = defineModel<boolean>('open', { default: false })

const chiaSe = ref<ChiaSeSheet | null>(null)
const emailGo = ref('')
const nap = useHanhDong(async () => { chiaSe.value = await goi.value.chiaSe() })
watch(mo, m => {
  if (!m) return
  chiaSe.value = null
  void nap.chay()
}, { immediate: true })
const them = useHanhDong(async () => {
  const { cau } = await goi.value.them(emailGo.value.trim())
  thongBao(cau, 'success')
  emailGo.value = ''
  await nap.chay()
})
const bo = useHanhDong(async (email: string) => {
  const { cau } = await goi.value.bo(email)
  thongBao(cau, 'success')
  await nap.chay()
})
async function chepLink() {
  if (!chiaSe.value) return
  try {
    await navigator.clipboard.writeText(chiaSe.value.url)
    thongBao('Đã chép link Google Sheet.', 'success')
  } catch {
    thongBao('Trình duyệt không cho chép — bôi đen link rồi Ctrl C.', 'warning')
  }
}
</script>

<template>
  <UModal v-model:open="mo" :title="tieuDe ?? `Chia sẻ sổ theo ${thonNho} trên Google Sheets`" :ui="{ content: 'max-w-lg' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ moTa ?? `Người được chia sẻ mở link bằng Gmail của mình và chỉ xem được: tab Tổng hợp và mỗi ${thonNho} một tab các thửa còn thiếu. `
            + 'Google Sheet tự cập nhật vài phút một lần khi sổ đổi; link không đổi.' }}
        </p>
        <KhungCho v-if="!chiaSe" :dong="3" cau="Đang đọc danh sách chia sẻ…" />
        <template v-else>
          <div class="flex gap-2">
            <UInput :model-value="chiaSe.url" readonly class="flex-1" aria-label="Link Google Sheet" @focus="($event.target as HTMLInputElement).select()" />
            <UButton label="Chép link" :icon="bieuTuong('content_copy')" color="neutral" variant="outline" @click="chepLink" />
          </div>
          <ul class="flex flex-col divide-y divide-[var(--gtdd-vien)] rounded-xl border border-[var(--gtdd-vien)]">
            <li v-for="n in chiaSe.nguoi" :key="n.email" class="flex items-center gap-3 px-3 py-2 text-sm">
              <span class="flex-1 truncate">{{ n.email }}</span>
              <span class="text-[var(--gtdd-chu-phu)]">{{ n.vai === 'owner' ? 'Chủ (tài khoản kho)' : n.vai === 'reader' ? 'Xem' : 'Sửa' }}</span>
              <UButton v-if="n.vai !== 'owner'" label="Bỏ" color="neutral" variant="ghost" size="xs" :loading="bo.dang.value" @click="bo.chay(n.email)" />
            </li>
          </ul>
          <form class="flex gap-2" @submit.prevent="emailGo.trim() && them.chay()">
            <UInput v-model="emailGo" type="email" placeholder="Gmail của người cần xem" class="flex-1" aria-label="Gmail cần chia sẻ" />
            <UButton type="submit" label="Chia sẻ" color="primary" :loading="them.dang.value" :disabled="!emailGo.trim()" />
          </form>
        </template>
      </div>
    </template>
  </UModal>
</template>
