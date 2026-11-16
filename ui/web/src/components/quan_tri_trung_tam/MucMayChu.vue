<script setup lang="ts">
// Mục Máy chủ trung tâm của trang Quản trị: ô địa chỉ máy chủ trung tâm mà app Bá Nin dùng. Trước app 0.5.0 là phần "Nâng cao (quản trị
// viên)" ở cửa sổ vỏ (16/11/2026, người dùng: "phần này cho vào quản trị nhé", rồi "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page
// của quản trị"). Địa chỉ lưu trong cài đặt của app, không phải của trang: bấm Lưu thì xin cửa sổ Bá Nin đổi (api/app-ba-nin.ts `veVo`)
// — vỏ kiểm địa chỉ (chỉ https://), lưu, có phiên ở máy chủ mới thì mở lại giao diện, không thì hiện màn đăng nhập.
import { onMounted, ref } from 'vue'
import { thongTinApp, trongApp, veVo } from '../../api/app-ba-nin'

const coApp = trongApp()
const dangDung = ref('')
const nhap = ref('')
const loi = ref('')

onMounted(async () => {
  if (!coApp) return
  try {
    dangDung.value = nhap.value = (await thongTinApp()).may_chu
  } catch (e) {
    loi.value = e instanceof Error ? e.message : 'Không đọc được cài đặt của app.'
  }
})

async function luu() {
  loi.value = ''
  try {
    await veVo('doi_may_chu', nhap.value.trim())
  } catch (e) {
    loi.value = e instanceof Error ? e.message : 'Không đổi được — thử lại.'
  }
}
</script>

<template>
  <section class="gtdd-qt-the" data-thu="muc-may-chu">
    <UAlert v-if="!coApp" color="neutral" variant="subtle"
            description="Địa chỉ máy chủ trung tâm là cài đặt của app Bá Nin — mở trang này trong app để đổi." />
    <template v-else>
      <UFormField label="Địa chỉ máy chủ trung tâm" :error="loi || undefined"
                  help="Xóa trống rồi Lưu = về máy chủ mặc định. Lưu xong app mở lại; máy chủ mới chưa đăng nhập thì app hỏi đăng nhập.">
        <div class="flex max-w-xl gap-2">
          <UInput v-model="nhap" placeholder="https://…" class="flex-1" @keydown.enter="luu" />
          <UButton label="Lưu" color="neutral" variant="outline" :disabled="nhap.trim() === dangDung" @click="luu" />
        </div>
      </UFormField>
    </template>
  </section>
</template>
