<script setup lang="ts">
// Khung việc của một trang (07 mục 12 "Khung chạy việc", 02 D.76–D.80, 03 mục 3.3): việc của trang (theo nhãn, hoặc hàm `thuoc` — trang
// Chạy bước nhận mọi bước của luồng mình) đang chạy → câu "Đang chạy {nhãn} — {thông điệp} — {đã trôi}", dải pha của bộ chạy kho
// (✓ Kéo về → ● Chạy → ○ Đẩy lên → ○ Kiểm), thanh i/N hồ sơ (chỉ khi không qua kho hoặc đang ở pha Chạy — sang đẩy / kiểm mà vẫn "N/N"
// thì tưởng xong), N dòng log cuối (tăng dần), ⏹ Dừng → Xác nhận dừng; việc vừa xong → hộp kết quả (xong / dừng / có lỗi) + khối gập
// log. Việc do tab khác bấm vẫn hiện (trạng thái lấy từ máy chủ). Nút ▶ chạy thuộc trang. `co-log` / `co-ket-qua` = false: trang tự vẽ
// log / khung kết quả (Chạy bước).
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useLogViec } from '../../api/log-viec'
import { capNhatViec, useViec, type TrangThaiViec } from '../../api/viec'
import ConfirmPopover from './ConfirmPopover.vue'
import HopThongBao from './HopThongBao.vue'
import LogView from './LogView.vue'

const props = withDefaults(defineProps<{
  nhan?: string
  thuoc?: (tt: TrangThaiViec) => boolean
  canhBaoDung: string
  cauDangChay?: (tt: TrangThaiViec) => string
  cauKetQua?: (tt: TrangThaiViec) => string
  tieuDeLog?: string
  soDongChay?: number
  soDongXong?: number
  coLog?: boolean
  coKetQua?: boolean
  /** mức hộp "đang chạy" (Quản trị kho: vàng như khối trạng thái ở thanh bên — 07 D.92) */
  mucDangChay?: 'info' | 'warning'
}>(), { nhan: '', tieuDeLog: 'Log', soDongChay: 30, soDongXong: 60, coLog: true, coKetQua: true, mucDangChay: 'info' })

const v = useViec()
const cuaTrang = (t: TrangThaiViec) => (props.thuoc ? props.thuoc(t) : t.nhan === props.nhan)
const tt = computed(() => (v.tt && cuaTrang(v.tt) ? v.tt : null))
const dangChay = computed(() => !!tt.value?.dang_chay)
const daXong = computed(() => !!tt.value && !tt.value.dang_chay && !!tt.value.ket_qua)
const { dong } = useLogViec(() => Math.max(props.soDongChay, props.soDongXong), t => props.coLog && cuaTrang(t))
const moLog = ref(false)

watch(() => [tt.value?.ma_viec, tt.value?.dang_chay], () => {
  moLog.value = !!tt.value && tt.value.ket_qua !== null && tt.value.ket_qua !== 'xong'
}, { immediate: true })

const dongHien = computed(() => dong.value.slice(-(dangChay.value ? props.soDongChay : props.soDongXong)))
const cauChay = computed(() => tt.value && (props.cauDangChay?.(tt.value)
  ?? `Đang chạy ${tt.value.nhan} — ${tt.value.tien_do?.thong_diep ?? 'đang chạy'} — ${tt.value.da_chay}`))
const tienDo = computed(() => {
  const td = tt.value?.tien_do
  if (!td) return null
  const phaChay = td.pha_kho === null || td.pha_kho === 'chay'
  return {
    thanhPha: td.thanh_pha ?? '',
    i: phaChay && td.i !== null && td.n ? td.i : null,
    n: td.n ?? 0,
    pha: phaChay && (td.i === null || !td.n) ? td.pha : '',
  }
})
const ketQua = computed(() => {
  const t = tt.value
  if (!t || !t.ket_qua) return null
  return {
    muc: t.ket_qua === 'xong' ? 'success' as const : 'warning' as const,
    cau: props.cauKetQua?.(t) ?? (t.ket_qua === 'xong' ? `${t.nhan} — xong sau ${t.da_chay}.` : `${t.nhan} — dừng / có lỗi sau ${t.da_chay}.`),
  }
})

async function dung() {
  await api.post('/api/viec/dung')
  await capNhatViec()
}
</script>

<template>
  <div v-if="dangChay" class="flex flex-col gap-3">
    <HopThongBao :muc="mucDangChay" :cau="cauChay ?? ''">
      <div v-if="tienDo" class="mt-1 flex flex-col gap-1">
        <span v-if="tienDo.thanhPha" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tienDo.thanhPha }}</span>
        <template v-if="tienDo.i !== null">
          <UProgress :model-value="tienDo.i" :max="tienDo.n" size="sm" />
          <span class="text-sm">{{ tienDo.i }} / {{ tienDo.n }} hồ sơ</span>
        </template>
        <span v-else-if="tienDo.pha" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tienDo.pha }}</span>
      </div>
    </HopThongBao>
    <LogView v-if="coLog" :dong="dongHien" :cao="420" />
    <div>
      <ConfirmPopover nhan-nut="⏹ Dừng" xac-nhan="Xác nhận dừng" :canh-bao="canhBaoDung" :hanh-dong="dung" />
    </div>
  </div>
  <div v-else-if="coKetQua && daXong && ketQua" class="flex flex-col gap-3">
    <HopThongBao :muc="ketQua.muc" :cau="ketQua.cau">
      <ul v-if="tt?.dong_loi?.length" class="mt-1 list-disc pl-5">
        <li v-for="(d, i) in tt.dong_loi" :key="i">{{ d }}</li>
      </ul>
    </HopThongBao>
    <UCollapsible v-if="coLog" v-model:open="moLog">
      <UButton :label="tieuDeLog" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <LogView :dong="dongHien" :cao="420" trong="(không có log)" />
      </template>
    </UCollapsible>
  </div>
</template>
