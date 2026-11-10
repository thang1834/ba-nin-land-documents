<script setup lang="ts">
// Khung việc của một trang (07 mục 12 "Khung chạy việc", 02 D.76–D.80): việc của trang (theo nhãn) đang chạy → câu đang chạy + N dòng log
// cuối (tăng dần qua /api/viec/log) + ⏹ Dừng → Xác nhận dừng; việc của trang vừa xong → hộp kết quả (xong / dừng / có lỗi) + khối gập log
// (mở sẵn khi lỗi). Việc do tab khác bấm vẫn hiện (trạng thái lấy từ máy chủ). Nút ▶ chạy thuộc trang (mỗi trang một điều kiện).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../../api/client'
import { capNhatViec, useViec, type DongLog, type TrangThaiViec } from '../../api/viec'
import ConfirmPopover from './ConfirmPopover.vue'
import HopThongBao from './HopThongBao.vue'
import LogView from './LogView.vue'

const props = withDefaults(defineProps<{
  nhan: string
  canhBaoDung: string
  cauDangChay?: (tt: TrangThaiViec) => string
  cauKetQua?: (tt: TrangThaiViec) => string
  tieuDeLog?: string
  soDongChay?: number
  soDongXong?: number
  /** mức hộp "đang chạy" (Quản trị kho: vàng như khối trạng thái ở thanh bên — 07 D.92) */
  mucDangChay?: 'info' | 'warning'
}>(), { tieuDeLog: 'Log', soDongChay: 30, soDongXong: 60, mucDangChay: 'info' })

const v = useViec()
const tt = computed(() => (v.tt && v.tt.nhan === props.nhan ? v.tt : null))
const dangChay = computed(() => !!tt.value?.dang_chay)
const daXong = computed(() => !!tt.value && !tt.value.dang_chay && !!tt.value.ket_qua)
const dong = ref<DongLog[]>([])
const moLog = ref(false)
let maViec = ''
let sau = 0
let hen: ReturnType<typeof setTimeout> | null = null

let dangLay = false
let layLai = false

async function layLog(): Promise<void> {
  if (!tt.value) return
  if (dangLay) {                                  // một lần lấy một lúc (hai lần chồng nhau cùng `sau` nhân đôi dòng); lấy thêm sau
    layLai = true
    return
  }
  if (tt.value.ma_viec !== maViec) {
    maViec = tt.value.ma_viec
    sau = 0
    dong.value = []
  }
  dangLay = true
  try {
    const kq = await api.get<{ dong: DongLog[]; tong: number; ma_viec: string }>('/api/viec/log', { sau })
    if (kq.ma_viec !== maViec) return
    const moi = kq.dong.filter(d => d.so > sau)
    if (moi.length) {
      sau = moi[moi.length - 1]!.so
      dong.value = [...dong.value, ...moi].slice(-Math.max(props.soDongChay, props.soDongXong))
    }
  } catch {
    /* lỗi tạm thời: lần hỏi sau thử lại */
  } finally {
    dangLay = false
  }
  if (layLai) {
    layLai = false
    await layLog()
  }
}

function lich() {
  if (hen) clearTimeout(hen)
  if (dangChay.value) hen = setTimeout(async () => { await layLog(); lich() }, 1000)
}

watch(() => [tt.value?.ma_viec, tt.value?.dang_chay], () => {
  moLog.value = !!tt.value && tt.value.ket_qua !== null && tt.value.ket_qua !== 'xong'
  void layLog().then(lich)
}, { immediate: true })
onBeforeUnmount(() => { if (hen) clearTimeout(hen) })

const dongHien = computed(() => dong.value.slice(-(dangChay.value ? props.soDongChay : props.soDongXong)))
const cauChay = computed(() => tt.value && (props.cauDangChay?.(tt.value)
  ?? `Đang chạy ${tt.value.nhan} — ${tt.value.tien_do?.thong_diep ?? 'đang chạy'} — ${tt.value.da_chay}`))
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
    <HopThongBao :muc="mucDangChay" :cau="cauChay ?? ''" />
    <LogView :dong="dongHien" :cao="420" />
    <div>
      <ConfirmPopover nhan-nut="⏹ Dừng" xac-nhan="Xác nhận dừng" :canh-bao="canhBaoDung" :hanh-dong="dung" />
    </div>
  </div>
  <div v-else-if="daXong && ketQua" class="flex flex-col gap-3">
    <HopThongBao :muc="ketQua.muc" :cau="ketQua.cau">
      <ul v-if="tt?.dong_loi?.length" class="mt-1 list-disc pl-5">
        <li v-for="(d, i) in tt.dong_loi" :key="i">{{ d }}</li>
      </ul>
    </HopThongBao>
    <UCollapsible v-model:open="moLog">
      <UButton :label="tieuDeLog" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
      <template #content>
        <LogView :dong="dongHien" :cao="420" trong="(không có log)" />
      </template>
    </UCollapsible>
  </div>
</template>
