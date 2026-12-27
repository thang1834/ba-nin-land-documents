<script setup lang="ts">
// Mục Ký bù của trang Điện thoại (TrangChup.vue — 19/11/2026, như màn Ký bù đơn đã lưu của trang 8510 cũ và app Bá Nin Quét): đơn làm
// trên máy tính đã lưu mà chưa ký (GET /api/v1/dia-ban/{id}/don/chua-ky — đơn của tài khoản này; quản trị viên: của mọi người), chạm một
// đơn → ký toàn màn hình → POST /api/v1/don/{id}/chu-ky-cho. Máy chủ giữ chữ ký chờ; người ở máy tính bấm Ghép chữ ký ở trang Nhập đơn
// để dựng lại đơn kèm chữ ký (giữ ngày lưu).
import { computed, onMounted, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { phienWeb } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_3 } from '../../gioi-han'
import KyToanMan from './KyToanMan.vue'

interface DonChuaKy { id: number; ho_ten: string; ma: string; thon: string; so_thua: string; ngay: string }
const props = defineProps<{ diaBan: number }>()

const ds = ref<DonChuaKy[] | null>(null)
const loi = ref('')
const tim = ref('')
const chon = ref<DonChuaKy | null>(null)
const dangGui = ref(false)
const moKy = computed({ get: () => !!chon.value, set: v => { if (!v && !dangGui.value) chon.value = null } })
const loc = computed(() => {
  const t = tim.value.trim().toLowerCase()
  return (ds.value ?? []).filter(d => !t || `${d.ho_ten} ${d.ma} ${d.thon}`.toLowerCase().includes(t))
})

async function nap() {
  try {
    ds.value = (await trungTam.get<{ ds: DonChuaKy[] }>(`/api/v1/dia-ban/${props.diaBan}/don/chua-ky`)).ds
    loi.value = ''
  } catch (e) {
    if (phienWeb()) loi.value = e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu')
  }
}
onMounted(nap)

async function gui(anh: Blob) {
  const d = chon.value
  if (!d) return
  dangGui.value = true
  try {
    const f = new FormData()
    f.append('anh', anh, 'chu_ky.png')
    await trungTam.guiForm(`/api/v1/don/${d.id}/chu-ky-cho`, f)
    thongBao(chu('chup.da_gui_ky_bu', { ma: d.ma }), 'success')
    ds.value = (ds.value ?? []).filter(x => x.id !== d.id)
    dangGui.value = false
    chon.value = null
  } catch (e) {
    dangGui.value = false
    if (e instanceof LoiApi && e.status === 409) {
      thongBao(e.loi, 'warning')
      chon.value = null
      void nap()
    } else if (phienWeb()) thongBao(e instanceof LoiApi ? e.loi : chu('chup.gui_khong_duoc'), 'error')
  }
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-center gap-2">
      <UInput v-model="tim" :icon="bieuTuong('search')" :placeholder="chu('chup.tim_goi_y')" size="lg" class="flex-1" />
      <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="lg" :aria-label="chu('chup.doc_lai')" @click="nap" />
    </div>
    <p v-if="loi" class="text-sm text-[var(--ui-error)]">{{ loi }}</p>
    <div v-if="ds === null && !loi" class="flex flex-col gap-2">
      <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-14 w-full" />
    </div>
    <UEmpty v-else-if="ds && !ds.length" :icon="bieuTuong('task_alt')" :title="chu('chup.khong_co_don_ky_bu')"
            :description="chu('chup.moi_don_da_ky')" variant="naked" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu-thap)]" />
    <template v-else>
      <p class="text-sm text-[var(--ui-text-muted)]">{{ chu('chup.cham_don_ky') }}</p>
      <UButton v-for="d in loc" :key="d.id" color="neutral" variant="outline" size="lg" block class="justify-start gap-3 text-left"
               @click="chon = d">
        <span class="min-w-0 flex-1 text-left">
          <b class="block truncate">{{ d.ho_ten || chu('chup.chua_co_ten') }}</b>
          <span class="block truncate text-xs text-[var(--ui-text-muted)]">{{ [d.ma, d.thon, d.so_thua && chu('chup.thua', { so: d.so_thua }), d.ngay].filter(Boolean).join(' · ') }}</span>
        </span>
        <UIcon :name="bieuTuong('ky')" class="size-6 flex-none" />
      </UButton>
    </template>
    <KyToanMan v-model:open="moKy" :dang="dangGui" @xong="gui" />
  </div>
</template>
