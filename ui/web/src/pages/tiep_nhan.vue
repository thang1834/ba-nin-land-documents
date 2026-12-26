<script setup lang="ts">
// Trang Tiếp nhận hồ sơ — trên máy chủ trung tâm (16/11/2026: máy chủ tiếp nhận 8510 chạy trên máy tính đã bỏ). Hồ sơ điện thoại Bá Nin
// Quét gửi qua Internet vào máy chủ trung tâm; components/tiep_nhan/TiepNhanTrungTam.vue làm cả trang (ba cột Theo ngày · hồ sơ của
// ngày · chi tiết, sửa trang, Chuyển vào OCR, tripod…). Địa bàn theo ô Địa bàn làm việc góc phải trên (HangDiaBanTt để nút Thử lại).
import { ref } from 'vue'
import { LoiApi } from '../api/client'
import { useDiaBanTt } from '../api/dia-ban-tt'
import { chu } from '../ngon-ngu'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import TiepNhanTrungTam from '../components/tiep_nhan/TiepNhanTrungTam.vue'

const db = useDiaBanTt()
const sanSang = ref(false)
const loiTt = ref('')

async function napDiaBanTt() {
  try {
    await db.napDiaBan()
    loiTt.value = ''
  } catch (e) {
    loiTt.value = e instanceof LoiApi ? e.loi : chu('tn.loi_doc_dia_ban')
  }
}
void napDiaBanTt().finally(() => { sanSang.value = true })
async function thuLai() {
  await db.hoiLaiApp()
  await napDiaBanTt()
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <KhungCho v-if="!sanSang" kieu="chia" :cau="chu('tn.dang_doc_dia_ban')" />
    <template v-else>
      <HangDiaBanTt :co-loi="!!loiTt" @doi="napDiaBanTt" @thu-lai="thuLai" />
      <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
      <TiepNhanTrungTam v-else-if="db.tt.diaBanId != null" :db="db" @loi="(c: string) => loiTt = c" />
      <KhungCho v-else kieu="chia" :cau="chu('tn.dang_doc_dia_ban')" />
    </template>
  </div>
</template>
