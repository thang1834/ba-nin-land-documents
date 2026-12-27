<script setup lang="ts">
// Khung cho các trang có việc chạy ở máy chủ trung tâm / máy thợ (Chạy bước OCR / Excel, Đổi tên theo mã GCN): hàng nút / Thử lại dùng
// chung (HangDiaBanTt) + khe mặc định `{ diaBanId }` — địa bàn theo ô Địa bàn làm việc góc phải trên; đổi xã thì dựng lại khe cho địa bàn
// mới. Chờ đọc xong địa bàn rồi mới vẽ khe.
import { ref } from 'vue'
import { LoiApi } from '../../api/client'
import { useDiaBanTt } from '../../api/dia-ban-tt'
import { chu } from '../../ngon-ngu'
import HopThongBao from '../chung/HopThongBao.vue'
import HangDiaBanTt from '../chung/HangDiaBanTt.vue'

const db = useDiaBanTt()
const sanSang = ref(false)
const loi = ref('')

async function nap() {
  loi.value = ''
  try {
    await db.napDiaBan()
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : chu('b1tt.loi_doc_dia_ban')
  }
}
void nap().finally(() => { sanSang.value = true })
async function thuLai() {
  await db.hoiLaiApp()
  await nap()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <HangDiaBanTt :co-loi="!!loi" @doi="nap" @thu-lai="thuLai" />
    <template v-if="sanSang">
      <HopThongBao v-if="loi" muc="error" :cau="loi" />
      <div v-else-if="db.tt.diaBanId != null" :key="db.tt.diaBanId" class="contents">
        <slot :dia-ban-id="db.tt.diaBanId" />
      </div>
    </template>
  </div>
</template>
