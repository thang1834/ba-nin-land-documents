<script setup lang="ts">
// Khung "đang chạy" của một việc chạy NGAY trên máy chủ trung tâm (Bước 1 của trang Chạy bước Excel, 18/11/2026) — như JobPanel.vue của
// trang trên máy: câu "Đang chạy {việc} trên máy chủ — {thông điệp} — {đã trôi}", khối Log tự cập nhật (nhật ký máy chủ gửi dần —
// nhat-ky-viec.ts), ⏹ Dừng → Xác nhận dừng (hủy việc: máy chủ dừng script ở lần gửi nhật ký kế, không ghi file nào).
import { computed, onBeforeUnmount, ref } from 'vue'
import { thongBao } from '../../api/thong-bao'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import LogView from '../chung/LogView.vue'
import { huyViec, luuNhatKy, moTa, thoiGian, type ViecTho } from './may-tho'
import { useNhatKyViec } from './nhat-ky-viec'

const props = defineProps<{ viec: ViecTho }>()
const emit = defineEmits<{ dung: [] }>()
const CANH_BAO_DUNG = 'Dừng giữa chừng: máy chủ bỏ kết quả của lần chạy này, danh sách phân loại giữ như trước. Bấm ▶ Chạy Bước 1 khi muốn chạy lại.'

const { nk, loi } = useNhatKyViec(() => props.viec)
const bayGio = ref(Date.now())
const dongHo = setInterval(() => { bayGio.value = Date.now() }, 1000)
onBeforeUnmount(() => clearInterval(dongHo))
const cau = computed(() => {
  const v = props.viec
  if (v.trang_thai === 'cho') return `Đã gửi ${moTa(v)} — chờ máy chủ bắt đầu chạy…`
  const troi = v.bat_dau_luc ? ` — ${thoiGian(Math.max(0, Math.round((bayGio.value - Date.parse(v.bat_dau_luc)) / 1000)))}` : ''
  return `Đang chạy ${moTa(v)} trên máy chủ${v.thong_bao && !v.thong_bao.startsWith('Máy chủ đang chạy') ? ` — ${v.thong_bao}` : ''}${troi}`
})
async function dung() {
  await huyViec(props.viec.id)
  thongBao('Đã dừng Bước 1')
  emit('dung')
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <HopThongBao muc="info" :cau="cau" />
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <LogView :dong="nk.dong" :cao="420" :cho-tai="nk.dong.length > 0" trong="Chưa có log — máy chủ gửi dần vài giây một lần khi script in ra."
             :tai-ve="() => luuNhatKy(nk.dong, `buoc_1_${String(viec.tham_so.dot ?? viec.id)}.txt`)" />
    <div>
      <ConfirmPopover nhan-nut="⏹ Dừng" xac-nhan="Xác nhận dừng" :canh-bao="CANH_BAO_DUNG" :hanh-dong="dung" />
    </div>
  </div>
</template>
