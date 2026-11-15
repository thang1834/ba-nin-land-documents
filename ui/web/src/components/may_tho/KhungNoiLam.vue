<script setup lang="ts">
// Khung "Nơi làm" cho các trang có việc chạy ở máy thợ (Chạy bước OCR / Excel, Đổi tên theo mã GCN): hàng ô chọn dùng chung (ONoiLam,
// api/noi-lam.ts) + khe mặc định (Trên máy này — trang như cũ) hoặc khe #trung-tam="{ diaBanId }" (Máy chủ trung tâm). Mở bằng trình duyệt
// thường (không có phiên máy chủ trung tâm) thì chỉ có khe mặc định. Chờ biết Nơi làm rồi mới vẽ khe, để trang trên máy không mở rồi đóng.
import { computed, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { TRUNG_TAM, useNoiLam } from '../../api/noi-lam'
import HopThongBao from '../chung/HopThongBao.vue'
import ONoiLam from '../chung/ONoiLam.vue'

const nl = useNoiLam()
const tren = computed(() => nl.tt.noiLam === TRUNG_TAM)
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
      <slot v-if="!tren" />
      <HopThongBao v-else-if="loi" muc="error" :cau="loi" />
      <slot v-else-if="nl.tt.diaBanId != null" name="trung-tam" :dia-ban-id="nl.tt.diaBanId" />
    </template>
  </div>
</template>
