<script setup lang="ts">
// Khung "Nơi làm" cho các trang có việc chạy ở máy thợ (Chạy bước OCR / Excel, Đổi tên theo mã GCN): hàng nút / Thử lại dùng chung (ONoiLam,
// api/noi-lam.ts — Nơi làm chọn ở trang Cài đặt) + khe mặc định (Trên máy này — trang như cũ) hoặc khe #trung-tam="{ diaBanId }" (Máy chủ
// trung tâm, địa bàn theo ô Địa bàn làm việc góc phải trên; đổi xã thì dựng lại khe cho địa bàn mới). Mở bằng trình duyệt thường (không
// có phiên máy chủ trung tâm) thì chỉ có khe mặc định. Chờ biết Nơi làm rồi mới vẽ khe, để trang trên máy không mở rồi đóng.
import { computed, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { TRUNG_TAM, useNoiLam } from '../../api/noi-lam'
import { trangThai } from '../../api/trang-thai'
import HopThongBao from '../chung/HopThongBao.vue'
import ONoiLam from '../chung/ONoiLam.vue'

// `chiOcr`: trang chỉ có việc OCR (Đổi tên theo mã GCN) — gói không kèm OCR (16/11/2026, khong_ocr của /khoi-dong) thì khe "Trên máy này"
// thay bằng câu báo: OCR của gói chỉ chạy ở máy chủ trung tâm (máy thợ)
const props = defineProps<{ chiOcr?: boolean }>()
const KHONG_OCR_TREN_MAY = 'Gói này không có OCR trên máy — việc đọc mã chạy ở **máy chủ trung tâm** (máy thợ). Vào trang **Cài đặt**, '
  + 'chọn Nơi làm = *Máy chủ trung tâm*.'
const nl = useNoiLam()
const tren = computed(() => nl.tt.noiLam === TRUNG_TAM)
const khongOcrTrenMay = computed(() => !!props.chiOcr && !!trangThai.khoiDong?.khong_ocr)
const sanSang = ref(false)
const loi = ref('')

async function nap() {
  loi.value = ''
  if (!tren.value) return
  try {
    await nl.napDiaBan()
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách địa bàn trên máy chủ trung tâm.'
  }
}
void nl.sanSang.then(nap).finally(() => { sanSang.value = true })
async function thuLai() {
  await nl.hoiLaiApp()
  await nap()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ONoiLam :nl="nl" :co-loi="!!loi" @doi="nap" @thu-lai="thuLai" />
    <template v-if="sanSang">
      <HopThongBao v-if="!tren && khongOcrTrenMay" muc="info" :cau="KHONG_OCR_TREN_MAY" />
      <slot v-else-if="!tren" />
      <HopThongBao v-else-if="loi" muc="error" :cau="loi" />
      <div v-else-if="nl.tt.diaBanId != null" :key="nl.tt.diaBanId" class="contents">
        <slot name="trung-tam" :dia-ban-id="nl.tt.diaBanId" />
      </div>
    </template>
  </div>
</template>
