<script setup lang="ts">
// HopInTo — hộp In tờ bản đồ (nút máy in trên MapView): chọn khổ giấy A0–A4 + hướng, bấm In → in-to.ts dựng trang in (ảnh nền đang
// chọn, thửa + nhãn như màn hình, tiêu đề, thước tỷ lệ, hướng Bắc), chờ ảnh nền rồi mở hộp in của trình duyệt.
import { computed, ref } from 'vue'
import { inTo, khoGiayMm, KHO_GIAY, type DuLieuIn, type HuongGiay, type KhoGiay } from './ban-do/in-to'

const props = defineProps<{ layDuLieu: () => DuLieuIn | null; tenDiaBan: string }>()
const mo = defineModel<boolean>('open', { default: false })

const LC_KHO = (Object.keys(KHO_GIAY) as KhoGiay[]).map(k => ({ value: k, label: k }))
const LC_HUONG: { value: HuongGiay; label: string }[] = [
  { value: 'tu_dong', label: 'Theo hình tờ' }, { value: 'ngang', label: 'Ngang' }, { value: 'doc', label: 'Dọc' }]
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
  if (!du) { loi.value = 'Chưa mở tờ nào.'; return }
  loi.value = ''; dang.value = true; tienDo.value = 'Đang dựng bản in…'
  const bo = du.d.bo.chinh.ten
  const ngay = new Date().toLocaleDateString('vi-VN')
  try {
    await inTo(du, {
      kho: kho.value, huong: huong.value,
      tieuDe: `Tờ bản đồ số ${du.d.to}${du.d.cach === 'hai_cap' ? ' (2 cấp)' : ''}${bo ? ' — ' + bo : ''}`,
      phuDe: [props.tenDiaBan, `Nền: ${du.nen.ten}`, `${du.thua.length} thửa`, `In ngày ${ngay}`].filter(Boolean).join(' · '),
    }, c => { tienDo.value = c })
    mo.value = false
  } catch (e) {
    loi.value = 'Không dựng được bản in: ' + (e instanceof Error ? e.message : String(e))
  } finally {
    dang.value = false; tienDo.value = ''
  }
}
</script>

<template>
  <UModal v-model:open="mo" title="In tờ bản đồ" :dismissible="!dang"
          description="In cả tờ đang mở kèm ảnh nền đang chọn. Khổ lớn (A0–A2): chọn “Lưu thành PDF” trong hộp in rồi mang đi in.">
    <template #body>
      <div class="flex flex-col gap-4">
        <div class="grid grid-cols-2 gap-3">
          <UFormField label="Khổ giấy" :help="coGiay">
            <USelect v-model="kho" :items="LC_KHO" class="w-full" :disabled="dang" />
          </UFormField>
          <UFormField label="Hướng giấy">
            <USelect v-model="huong" :items="LC_HUONG" class="w-full" :disabled="dang" />
          </UFormField>
        </div>
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
        <div class="flex items-center justify-end gap-3">
          <span v-if="tienDo" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tienDo }}</span>
          <UButton label="Đóng" color="neutral" variant="ghost" :disabled="dang" @click="mo = false" />
          <UButton label="In" :loading="dang" @click="bamIn" />
        </div>
      </div>
    </template>
  </UModal>
</template>
