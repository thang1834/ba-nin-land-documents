<script setup lang="ts">
// Khung "đang chạy" của một việc chạy NGAY trên máy chủ trung tâm (Bước 1 của trang Chạy bước Excel, 18/11/2026) — như JobPanel.vue của
// trang trên máy: câu "Đang chạy {việc} trên máy chủ — {thông điệp} — {đã trôi}", khối Log tự cập nhật (nhật ký máy chủ gửi dần —
// nhat-ky-viec.ts), ⏹ Dừng → Xác nhận dừng (hủy việc: máy chủ dừng script ở lần gửi nhật ký kế, không ghi file nào).
import { computed, onBeforeUnmount, ref } from 'vue'
import { CAO_KHUNG_420 } from '../../kich-thuoc'
import { thongBao } from '../../api/thong-bao'
import { chu } from '../../ngon-ngu'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import LogView from '../chung/LogView.vue'
import { huyViec, luuNhatKy, moTa, nhanThongBaoViec, thoiGian, type ViecTho } from './may-tho'
import { useNhatKyViec } from './nhat-ky-viec'
import { NHIP_GIAY_MS } from '../../thoi-gian'

const props = defineProps<{ viec: ViecTho }>()
const emit = defineEmits<{ dung: [] }>()
const CANH_BAO_DUNG = computed(() => chu('b1.canh_bao_dung'))

const { nk, loi } = useNhatKyViec(() => props.viec)
const bayGio = ref(Date.now())
const dongHo = setInterval(() => { bayGio.value = Date.now() }, NHIP_GIAY_MS)
onBeforeUnmount(() => clearInterval(dongHo))
const cau = computed(() => {
  const v = props.viec
  if (v.trang_thai === 'cho') return chu('b1.cho', { ten: moTa(v) })
  const troi = v.bat_dau_luc ? ` — ${thoiGian(Math.max(0, Math.round((bayGio.value - Date.parse(v.bat_dau_luc)) / 1000)))}` : ''
  return chu('b1.dang_chay', { ten: moTa(v), thong_bao: v.thong_bao && !v.thong_bao.startsWith('Máy chủ đang chạy') ? ` — ${nhanThongBaoViec(v.thong_bao)}` : '', troi })
})
async function dung() {
  await huyViec(props.viec.id)
  thongBao(chu('b1.da_dung'))
  emit('dung')
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <HopThongBao muc="info" :cau="cau" />
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <LogView :dong="nk.dong" :cao="CAO_KHUNG_420" :cho-tai="nk.dong.length > 0" :trong="chu('b1.chua_co_log')"
             :tai-ve="() => luuNhatKy(nk.dong, `buoc_1_${String(viec.tham_so.dot ?? viec.id)}.txt`)" />
    <div>
      <ConfirmPopover :nhan-nut="chu('b1.dung')" :xac-nhan="chu('b1.xac_nhan_dung')" :canh-bao="CANH_BAO_DUNG" :hanh-dong="dung" />
    </div>
  </div>
</template>
