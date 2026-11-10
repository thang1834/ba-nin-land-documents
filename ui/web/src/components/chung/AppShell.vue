<script setup lang="ts">
// Vỏ ứng dụng: khởi động (danh sách trang, ngữ cảnh; tự chọn địa bàn đầu khi chưa ghi — POST, không GET có tác dụng phụ), thanh bên,
// dải cảnh báo "đổi ở tab khác", nhắc tải lại khi máy chủ lên bản giao diện mới, vùng trang. Trang chỉ vẽ sau khi khởi động xong (mọi
// yêu cầu của trang đã mang ngữ cảnh).
import { onMounted, ref } from 'vue'
import { useToast } from '@nuxt/ui/composables'
import { api, LoiApi } from '../../api/client'
import { ganToast } from '../../api/thong-bao'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh } from '../../api/trang-thai'
import ContextChangedBanner from './ContextChangedBanner.vue'
import HopThongBao from './HopThongBao.vue'
import ThanhBen from './ThanhBen.vue'

ganToast(useToast())
const sanSang = ref(false)
const loi = ref('')

onMounted(async () => {
  try {
    trangThai.khoiDong = await api.get<KhoiDong>('/api/he-thong/khoi-dong')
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
    <ThanhBen v-if="sanSang" />
    <main class="gtdd-vo__trang">
      <UAlert v-if="trangThai.banMoi" color="neutral" variant="subtle" icon="material-symbols-light:autorenew" class="mb-4"
              description="Đã có bản giao diện mới trên máy chủ — tải lại trang để dùng bản mới (thao tác đang dở trên trang này chưa lưu sẽ mất).">
        <template #actions>
          <UButton label="Tải lại trang" color="neutral" variant="outline" size="sm" @click="taiLai" />
        </template>
      </UAlert>
      <ContextChangedBanner />
      <HopThongBao v-if="loi" muc="error" :cau="loi" />
      <RouterView v-if="sanSang" />
    </main>
  </div>
</template>

<style scoped>
.gtdd-vo__trang { margin-left: var(--gtdd-dai-thu-gon); padding: 1.5rem 1.5rem 2rem; min-height: 100vh; }
</style>
