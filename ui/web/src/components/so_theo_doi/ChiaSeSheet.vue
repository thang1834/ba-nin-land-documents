<script setup lang="ts">
// Hộp Chia sẻ Google Sheet "Sổ theo dõi theo thôn" (20/11/2026 — người có quyền sửa địa bàn, máy chủ trung tâm): link, danh sách Gmail xem
// được, thêm / bỏ một Gmail (chỉ quyền xem; Google gửi thư kèm link). Cùng cách với hộp Chia sẻ của Báo cáo ngày (tien_do/BaoCaoNgay.vue).
// 23/12/2026 (#1046): chữ mặc định qua khóa cs.* của ngon-ngu.ts (vi nguyên văn); tieuDe/moTa trang truyền riêng.
// Đợt 86: câu kết quả chia sẻ máy chủ trả hiện theo ngôn ngữ (nhanCauChiaSe, email giữ nguyên, câu lạ nguyên văn).
// 21/11/2026: dùng chung cho Sheet "Danh sách phân loại" của trang Chạy bước Excel (may_tho/Buoc1TrungTam.vue) — props nguon / tieuDe / moTa.
import { computed, ref, watch } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_3 } from '../../gioi-han'
import { chuThonNho } from '../chung/cap-don-vi'
import { nhanCauChiaSe } from '../chung/nhan-chia-se'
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
  thongBao(nhanCauChiaSe(cau), 'success')
  emailGo.value = ''
  await nap.chay()
})
const bo = useHanhDong(async (email: string) => {
  const { cau } = await goi.value.bo(email)
  thongBao(nhanCauChiaSe(cau), 'success')
  await nap.chay()
})
async function chepLink() {
  if (!chiaSe.value) return
  try {
    await navigator.clipboard.writeText(chiaSe.value.url)
    thongBao(chu('cs.da_chep'), 'success')
  } catch {
    thongBao(chu('cs.khong_chep_duoc'), 'warning')
  }
}
</script>

<template>
  <UModal v-model:open="mo" :title="tieuDe ?? chu('cs.tieu_de', { thon: thonNho })" :ui="{ content: 'max-w-lg' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ moTa ?? chu('cs.mo_ta', { thon: thonNho }) }}
        </p>
        <KhungCho v-if="!chiaSe" :dong="DONG_CHO_3" :cau="chu('cs.dang_doc')" />
        <template v-else>
          <div class="flex gap-2">
            <UInput :model-value="chiaSe.url" readonly class="flex-1" :aria-label="chu('cs.aria_link')" @focus="($event.target as HTMLInputElement).select()" />
            <UButton :label="chu('cs.chep_link')" :icon="bieuTuong('content_copy')" color="neutral" variant="outline" @click="chepLink" />
          </div>
          <ul class="flex flex-col divide-y divide-[var(--gtdd-vien)] rounded-xl border border-[var(--gtdd-vien)]">
            <li v-for="n in chiaSe.nguoi" :key="n.email" class="flex items-center gap-3 px-3 py-2 text-sm">
              <span class="flex-1 truncate">{{ n.email }}</span>
              <span class="text-[var(--gtdd-chu-phu)]">{{ n.vai === 'owner' ? chu('cs.vai_chu') : n.vai === 'reader' ? chu('cs.vai_xem') : chu('cs.vai_sua') }}</span>
              <UButton v-if="n.vai !== 'owner'" :label="chu('cs.bo')" color="neutral" variant="ghost" size="xs" :loading="bo.dang.value" @click="bo.chay(n.email)" />
            </li>
          </ul>
          <form class="flex gap-2" @submit.prevent="emailGo.trim() && them.chay()">
            <UInput v-model="emailGo" type="email" :placeholder="chu('cs.gmail_placeholder')" class="flex-1" :aria-label="chu('cs.aria_gmail')" />
            <UButton type="submit" :label="chu('cs.chia_se')" color="primary" :loading="them.dang.value" :disabled="!emailGo.trim()" />
          </form>
        </template>
      </div>
    </template>
  </UModal>
</template>
