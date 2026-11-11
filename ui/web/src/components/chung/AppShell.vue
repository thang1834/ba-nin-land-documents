<script setup lang="ts">
// Vỏ ứng dụng: khởi động (danh sách trang, ngữ cảnh; tự chọn địa bàn đầu khi chưa ghi — POST, không GET có tác dụng phụ), thanh bên,
// dải cảnh báo "đổi ở tab khác", nhắc tải lại khi máy chủ lên bản giao diện mới, thông báo "Đã cập nhật giao diện bản mới" sau
// khi sửa .py → F5 (api/nap-lai.ts), vùng trang. Trang chỉ vẽ sau khi khởi động xong (mọi
// yêu cầu của trang đã mang ngữ cảnh). Thanh bên mở thì ĐẨY vùng trang sang phải (lề trái = bề rộng thanh bên), thu gọn thì lề 60 px.
// Chế độ kho: trạng thái khối Kho Drive nạp ngay lúc khởi động (thanh bên ẩn khối địa bàn khi chưa đăng nhập — 01 mục 3.2).
import { onMounted, ref } from 'vue'
import { useToast } from '@nuxt/ui/composables'
import { api, LoiApi } from '../../api/client'
import { napKho } from '../../api/kho'
import { CAU_CAN_KHOI_DONG_LAI, CAU_NAP_LAI, CAU_NAP_LAI_LOI, vuaNapLai } from '../../api/nap-lai'
import { ganToast, thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh } from '../../api/trang-thai'
import ContextChangedBanner from './ContextChangedBanner.vue'
import HopThongBao from './HopThongBao.vue'
import ThanhBen from './ThanhBen.vue'

ganToast(useToast())
const sanSang = ref(false)
const loi = ref('')
const moThanhBen = ref(false)                                // luôn thu gọn mỗi lần tải trang (01 mục 3.1, D.87)

onMounted(async () => {
  try {
    trangThai.khoiDong = await api.get<KhoiDong>('/api/he-thong/khoi-dong')
    if (vuaNapLai(trangThai.khoiDong.nap_lai ?? '')) thongBao(CAU_NAP_LAI, 'success')
    if (trangThai.khoiDong.che_do_kho === 'drive') await napKho()
    let nc = await api.get<NguCanh>('/api/ngu-canh')
    if (!nc.dia_ban && nc.co_o_dia_ban) nc = await api.post<NguCanh>('/api/ngu-canh/tu-chon')
    datNguCanh(nc, false)
    sanSang.value = true
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không mở được giao diện — tải lại trang (F5).'
  }
})

function taiLai() {
  window.location.reload()
}
</script>

<template>
  <div class="gtdd-vo">
    <ThanhBen v-if="sanSang" v-model:mo="moThanhBen" />
    <main class="gtdd-vo__trang" :class="{ 'gtdd-vo__trang--mo': moThanhBen }">
      <UAlert v-if="trangThai.banMoi" color="neutral" variant="subtle" icon="material-symbols-light:autorenew"
              description="Đã có bản giao diện mới trên máy chủ — tải lại trang để dùng bản mới (thao tác đang dở trên trang này chưa lưu sẽ mất).">
        <template #actions>
          <UButton label="Tải lại trang" color="neutral" variant="outline" size="sm" @click="taiLai" />
        </template>
      </UAlert>
      <UAlert v-if="trangThai.khoiDong?.nap_lai_loi" color="warning" variant="subtle" icon="material-symbols-light:warning-outline"
              :description="CAU_NAP_LAI_LOI" />
      <UAlert v-if="trangThai.khoiDong?.can_khoi_dong_lai" color="neutral" variant="subtle" icon="material-symbols-light:autorenew"
              :description="CAU_CAN_KHOI_DONG_LAI" />
      <ContextChangedBanner />
      <HopThongBao v-if="loi" muc="error" :cau="loi" />
      <RouterView v-if="sanSang" />
    </main>
  </div>
</template>

<style scoped>
/* Vùng trang là một cột: dải cảnh báo của vỏ và thân trang cùng bề rộng, cách nhau 1rem (không trộn mb-* lẻ) */
.gtdd-vo__trang { display: flex; flex-direction: column; gap: 1rem; margin-left: var(--gtdd-dai-thu-gon); padding: 1.5rem 1.5rem 2rem;
  min-height: 100vh; min-width: 0; }
.gtdd-vo__trang--mo { margin-left: var(--gtdd-thanh-ben-rong); }
</style>
