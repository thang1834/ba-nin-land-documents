<script setup lang="ts">
// Trang Tiếp nhận hồ sơ — chỉ còn phần máy chủ trung tâm (16/11/2026: máy chủ tiếp nhận 8510 chạy trên máy tính đã bỏ, cùng chế độ
// "Trên máy này" đọc vùng chờ do nó ghi). Hồ sơ điện thoại Bá Nin Quét gửi qua Internet vào máy chủ trung tâm;
// components/tiep_nhan/TiepNhanTrungTam.vue làm cả trang (ba cột Theo ngày · hồ sơ của ngày · chi tiết, sửa trang, Chuyển vào OCR,
// tripod…). Trang không theo Nơi làm của trang Cài đặt: luôn là máy chủ trung tâm, địa bàn theo ô Địa bàn làm việc góc phải trên (dòng chỉ
// đọc ONoiLam co-dinh — không ghi Nơi làm đã chọn). Không có phiên máy chủ trung tâm (mở bằng trình duyệt thường, chưa đăng nhập trong app Bá Nin) → câu
// nhắc đăng nhập + nút Thử lại (hỏi lại app phiên mới sau khi đăng nhập ở cửa sổ Bá Nin).
import { ref } from 'vue'
import { LoiApi } from '../api/client'
import { TRUNG_TAM, useNoiLam } from '../api/noi-lam'
import { bieuTuong } from '../bieu-tuong'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import ONoiLam from '../components/chung/ONoiLam.vue'
import TiepNhanTrungTam from '../components/tiep_nhan/TiepNhanTrungTam.vue'

const CAU_CHUA_DANG_NHAP = 'Trang Tiếp nhận hồ sơ chỉ dùng trong app Bá Nin đã đăng nhập máy chủ trung tâm: hồ sơ điện thoại (Bá Nin Quét) '
  + 'gửi lên máy chủ trung tâm. Mở app Bá Nin, đăng nhập máy chủ trung tâm rồi bấm Thử lại.'

const nl = useNoiLam()
nl.tt.noiLam = TRUNG_TAM                  // chỉ trong trang này — không gọi nl.chon nên không đổi Nơi làm đã nhớ của trang khác
const sanSang = ref(false)
const loiTt = ref('')
const dangThu = ref(false)

async function napDiaBanTt() {
  try {
    await nl.napDiaBan()
    loiTt.value = ''
  } catch (e) {
    loiTt.value = e instanceof LoiApi ? e.loi : 'Không đọc được địa bàn trên máy chủ trung tâm.'
  }
}
void nl.sanSang.then(async () => {
  if (nl.tt.coTrungTam) await napDiaBanTt()
  sanSang.value = true
})
async function thuLai() {
  dangThu.value = true
  try {
    nl.tt.coTrungTam = !!(await nl.hoiLaiApp())
    if (nl.tt.coTrungTam) await napDiaBanTt()
  } finally { dangThu.value = false }
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <KhungCho v-if="!sanSang" kieu="chia" cau="Đang kiểm phiên máy chủ trung tâm…" />
    <template v-else-if="!nl.tt.coTrungTam">
      <HopThongBao muc="info" :cau="CAU_CHUA_DANG_NHAP" />
      <div><UButton label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" :loading="dangThu" @click="thuLai" /></div>
    </template>
    <template v-else>
      <ONoiLam :nl="nl" :co-loi="!!loiTt" co-dinh @doi="napDiaBanTt" @thu-lai="thuLai" />
      <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
      <TiepNhanTrungTam v-else-if="nl.tt.diaBanId != null" :nl="nl" @loi="(c: string) => loiTt = c" />
      <KhungCho v-else kieu="chia" cau="Đang đọc địa bàn trên máy chủ trung tâm…" />
    </template>
  </div>
</template>
