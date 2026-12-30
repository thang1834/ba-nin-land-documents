<script setup lang="ts">
// HopInTo — hộp In tờ bản đồ (nút máy in trên MapView): chọn khổ giấy A0–A4 + hướng, bấm In → in-to.ts dựng trang in (ảnh nền đang
// chọn, thửa + nhãn như màn hình, tiêu đề, thước tỷ lệ, hướng Bắc), chờ ảnh nền rồi mở hộp in của trình duyệt.
import { computed, ref } from 'vue'
import { inTo, khoGiayMm, KHO_GIAY, type HuongGiay, type KhoGiay } from './ban-do/in-to'
import type { DuLieuIn } from './ban-do/ban-do-leaflet'
import { chu, dinhDangNgayGio } from '../../ngon-ngu'

const props = defineProps<{ layDuLieu: () => DuLieuIn | null; tenDiaBan: string }>()
const mo = defineModel<boolean>('open', { default: false })

const LC_KHO = (Object.keys(KHO_GIAY) as KhoGiay[]).map(k => ({ value: k, label: k }))
const LC_HUONG = computed<{ value: HuongGiay; label: string }[]>(() => [
  { value: 'tu_dong', label: chu('chung.huong_tu_dong') }, { value: 'ngang', label: chu('chung.huong_ngang') },
  { value: 'doc', label: chu('chung.huong_doc') }])
const kho = ref<KhoGiay>('A1')
const huong = ref<HuongGiay>('tu_dong')
const dang = ref(false)
const tienDo = ref('')
const loi = ref('')

const coGiay = computed(() => {
  const [a, b] = khoGiayMm(kho.value, false)
  return `${a} × ${b} mm`
})

async function bamIn() {
  const du = props.layDuLieu()
  if (!du) { loi.value = chu('chung.chua_mo_to'); return }
  loi.value = ''; dang.value = true; tienDo.value = chu('chung.dang_dung_ban_in')
  const bo = du.d.bo.chinh.ten
  const ngay = dinhDangNgayGio(new Date(), { day: '2-digit', month: '2-digit', year: 'numeric' })
  try {
    await inTo(du, {
      kho: kho.value, huong: huong.value,
      tieuDe: chu('bdo.in_tieu_de', { to: du.d.to, hai_cap: du.d.cach === 'hai_cap' ? chu('bdo.in_hai_cap') : '', bo: bo ? chu('bdo.in_bo', { bo }) : '' }),
      phuDe: [props.tenDiaBan, chu('bdo.in_nen', { nen: du.nen.khoa ? chu(du.nen.khoa) : du.nen.ten }),
        chu('bdo.in_so_thua', { n: du.thua.length }), chu('bdo.in_ngay', { ngay })].filter(Boolean).join(' · '),
    }, c => { tienDo.value = c })
    mo.value = false
  } catch (e) {
    loi.value = chu('chung.khong_dung_duoc_ban_in', { loi: e instanceof Error ? e.message : String(e) })
  } finally {
    dang.value = false; tienDo.value = ''
  }
}
</script>

<template>
  <UModal v-model:open="mo" :title="chu('chung.in_to')" :dismissible="!dang"
          :description="chu('chung.in_to_mo_ta')">
    <template #body>
      <div class="flex flex-col gap-4">
        <div class="grid grid-cols-2 gap-3">
          <UFormField :label="chu('chung.kho_giay')" :help="coGiay">
            <USelect v-model="kho" :items="LC_KHO" class="w-full" :disabled="dang" />
          </UFormField>
          <UFormField :label="chu('chung.huong_giay')">
            <USelect v-model="huong" :items="LC_HUONG" class="w-full" :disabled="dang" />
          </UFormField>
        </div>
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
        <div class="flex items-center justify-end gap-3">
          <span v-if="tienDo" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tienDo }}</span>
          <UButton :label="chu('chung.huy')" color="neutral" variant="ghost" :disabled="dang" @click="mo = false" />
          <UButton :label="chu('chung.in')" :loading="dang" @click="bamIn" />
        </div>
      </div>
    </template>
  </UModal>
</template>
