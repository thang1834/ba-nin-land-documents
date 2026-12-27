<script setup lang="ts">
// Hộp Ghép điện thoại (29/11/2026, UX-5 — chung cho cột Theo ngày của Nhập đơn `nhap_don/DonTrungTam.vue` và trang Tiếp nhận
// `TiepNhanTrungTam.vue`, trước là hai bản chép): POST /api/v1/ma-ghep lấy mã QR một lần (hạn 10 phút) — điện thoại vào bằng tài khoản của
// chính người đang dùng app; `trang` = trang Điện thoại của bản web mở sau khi quét ('chup': chụp CCCD + ký của Nhập đơn, 'ho_so': chụp
// hồ sơ của Tiếp nhận); app Bá Nin Quét quét mã trong app như trước. `dem-nguoc` (Tiếp nhận): đếm giờ còn lại, hết hạn thì ẩn mã, nút
// Chép liên kết + Tạo mã mới. Lỗi gọi máy chủ phát `loi` cho thành phần cha báo theo cách của nó. Mở hộp: `mo()` qua ref.
import { onBeforeUnmount, ref } from 'vue'
import { thongBao } from '../../api/thong-bao'
import { layPhien, trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { NHIP_GIAY_MS } from '../../thoi-gian'

/** Mã ghép một lần máy chủ trả (POST /api/v1/ma-ghep): `giay` = số giây còn hạn, `qr` = ảnh mã QR (data URL), `lien_ket` = liên kết mở trang Điện thoại. */
interface MaGhep { ma: string; het_han_luc: string; giay: number; lien_ket?: string; qr?: string }

const props = defineProps<{ diaBan: number | null | undefined; trang: 'chup' | 'ho_so'; tieuDe: string; cau?: string; demNguoc?: boolean }>()
const emit = defineEmits<{ loi: [e: unknown] }>()

const ghep = ref<MaGhep | null>(null)
const conGiay = ref(0)
let hen: ReturnType<typeof setInterval> | undefined
async function mo() {
  try {
    const p = await layPhien()
    ghep.value = await trungTam.post<MaGhep>('/api/v1/ma-ghep', { dia_ban_id: props.diaBan, goc: p?.may_chu, trang: props.trang })
    if (!props.demNguoc) return
    conGiay.value = ghep.value.giay
    clearInterval(hen)
    hen = setInterval(() => { if (--conGiay.value <= 0) clearInterval(hen) }, NHIP_GIAY_MS)
  } catch (e) { emit('loi', e) }
}
function chepLienKet() {
  if (ghep.value?.lien_ket) void navigator.clipboard?.writeText(ghep.value.lien_ket).then(() => thongBao(chu('gd.da_chep'), 'success'))
}
onBeforeUnmount(() => clearInterval(hen))
defineExpose({ mo })
</script>

<template>
  <UModal :open="!!ghep" :title="tieuDe" :ui="{ content: 'max-w-sm' }" @update:open="(v: boolean) => { if (!v) ghep = null }">
    <template #body>
      <div v-if="ghep" class="flex flex-col items-center gap-3 text-sm">
        <img v-if="ghep.qr && (!demNguoc || conGiay > 0)" :src="ghep.qr" :alt="chu('gd.aria_qr')" class="size-56">
        <template v-if="demNguoc">
          <p v-if="conGiay > 0">{{ chu('gd.quet', { thoi_gian: `${Math.floor(conGiay / 60)}:${String(conGiay % 60).padStart(2, '0')}` }) }}</p>
          <p v-else class="text-warning">{{ chu('gd.het_han') }}</p>
        </template>
        <p v-else>{{ cau }}</p>
      </div>
    </template>
    <template #footer>
      <div v-if="demNguoc" class="flex w-full justify-end gap-2">
        <UButton v-if="ghep?.lien_ket && conGiay > 0" :label="chu('gd.chep_lien_ket')" :icon="bieuTuong('content_copy')" color="neutral" variant="ghost" @click="chepLienKet" />
        <UButton :label="chu('gd.tao_ma_moi')" color="neutral" variant="outline" @click="mo" />
        <UButton :label="chu('gd.xong')" @click="ghep = null" />
      </div>
      <div v-else class="flex w-full justify-end"><UButton :label="chu('gd.xong')" @click="ghep = null" /></div>
    </template>
  </UModal>
</template>
