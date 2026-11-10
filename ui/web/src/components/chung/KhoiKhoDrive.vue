<script setup lang="ts">
// Khối ☁ Kho Drive ở thanh bên (chỉ chế độ kho — 01 mục 3.2, D.119–D.127): năm trạng thái theo thứ tự — đang chờ đăng nhập (Hủy
// đăng nhập), kết quả đăng nhập lỗi của tab này, chưa có token (Đăng nhập Google), đọc số liệu lỗi (Đăng nhập lại), đã đăng nhập (Gmail
// + đăng xuất, dung lượng mình / kho, file chờ, khóa máy này giữ + Giải phóng, lần chạy dở + ⬆ Đẩy tiếp lên kho, Mở địa bàn trên
// Drive). Mọi câu do máy chủ dựng; Gmail, tên khóa chỉ hiện dạng văn bản. Khóa khi đang chạy việc: đăng xuất, Giải phóng, Đẩy tiếp
// (máy chủ cũng từ chối 423); Đăng nhập / Hủy / Mở trên Drive không khóa (bảng 3.7).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { dangNhap, dangXuat, huyDangNhap, kho, napTomTat } from '../../api/kho'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { capNhatViec, useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'

const v = useViec(() => { void napTomTat() })
const dangChay = computed(() => !!v.tt?.dang_chay)
const moChiTiet = ref(false)
const moKhoa = ref(false)
let hen: ReturnType<typeof setInterval> | null = null

onMounted(() => {                                            // AppShell đã napKho lúc khởi động
  hen = setInterval(() => { void napTomTat() }, 30_000)
})
onBeforeUnmount(() => { if (hen) clearInterval(hen) })

const nutDangNhap = useHanhDong(dangNhap)
const nutHuy = useHanhDong(huyDangNhap)
const nutDangXuat = useHanhDong(dangXuat)
const nutGiaiPhong = useHanhDong(async () => {
  try {
    const r = await api.post<{ cau: string }>('/api/kho/giai-phong-khoa')
    thongBao(r.cau, 'success')
  } finally {
    await napTomTat()
  }
})
const nutDayTiep = useHanhDong(async () => {
  await api.post('/api/kho/day-tiep')
  await capNhatViec()
})

const tt = computed(() => kho.tomTat)
const chuaDangNhap = computed(() => kho.tt && !kho.tt.da_dang_nhap && !kho.tt.dang_cho_dang_nhap)
const urlDiaBan = computed(() => (tt.value && trangThai.nguCanh?.dia_ban ? tt.value.drive_url : ''))
</script>

<template>
  <section class="gtdd-kho flex flex-col gap-2 text-sm">
    <div class="font-semibold">☁ Kho Drive</div>

    <template v-if="kho.tt?.dang_cho_dang_nhap">
      <UAlert color="neutral" variant="subtle" description="Đang chờ bạn đăng nhập Google trong cửa sổ trình duyệt vừa mở…" />
      <UButton label="Hủy đăng nhập" color="neutral" variant="outline" block :loading="nutHuy.dang.value" @click="nutHuy.chay()" />
    </template>
    <template v-else>
      <template v-if="kho.ketQua">
        <UAlert color="error" variant="subtle" :description="kho.ketQua.loi" />
        <UCollapsible v-if="kho.ketQua.chi_tiet" v-model:open="moChiTiet">
          <UButton label="Chi tiết" color="neutral" variant="ghost" size="xs" :trailing-icon="bieuTuong('mo_rong')" />
          <template #content><pre class="gtdd-log mt-1">{{ kho.ketQua.chi_tiet }}</pre></template>
        </UCollapsible>
      </template>

      <template v-if="chuaDangNhap">
        <UAlert color="warning" variant="subtle" description="Máy này chưa đăng nhập Gmail của bạn." />
        <UButton label="Đăng nhập Google" color="primary" block title="Mở trang đăng nhập Google trong trình duyệt; mật khẩu chỉ gõ trên trang của Google"
                 :loading="nutDangNhap.dang.value" @click="nutDangNhap.chay()" />
      </template>
      <template v-else-if="kho.loi">
        <UAlert color="error" variant="subtle" :description="kho.loi" />
        <UButton label="Đăng nhập lại" color="neutral" variant="outline" block title="Đăng nhập hết hạn (app đang ở chế độ thử: 7 ngày)"
                 :loading="nutDangNhap.dang.value" @click="nutDangNhap.chay()" />
      </template>
      <template v-else-if="tt">
        <div class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate text-[var(--gtdd-chu-phu)]">Gmail: <strong class="text-[var(--gtdd-chu)]">{{ tt.email }}</strong></span>
          <UButton :icon="bieuTuong('logout')" color="neutral" variant="ghost" size="sm" aria-label="Đăng xuất"
                   title="Đăng xuất — bỏ đăng nhập Gmail này trên máy này" :disabled="dangChay" :loading="nutDangXuat.dang.value"
                   @click="nutDangXuat.chay()" />
        </div>
        <div v-for="d in [tt.ca_nhan, tt.kho].filter(Boolean)" :key="d!.chu" class="flex flex-col gap-1">
          <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ d!.chu }}</span>
          <UProgress v-if="d!.ty_le !== null" :model-value="Math.round(d!.ty_le * 100)" size="xs" />
        </div>
        <UAlert v-for="c in tt.canh_bao" :key="c.cau" :color="c.muc" variant="subtle" :description="c.cau" />
        <p v-for="c in tt.chu_thich" :key="c" class="text-xs text-[var(--gtdd-chu-phu)]">{{ c }}</p>
        <UCollapsible v-if="tt.khoa.length" v-model:open="moKhoa">
          <UButton :label="`Khóa máy này đang giữ (${tt.khoa.length})`" color="neutral" variant="ghost" size="xs"
                   :trailing-icon="bieuTuong('mo_rong')" />
          <template #content>
            <div class="mt-1 flex flex-col gap-1">
              <p v-for="k in tt.khoa" :key="k.ten" class="text-xs"><code>{{ k.ten }}</code> — hết hạn {{ k.het_han }}</p>
              <UButton label="Giải phóng khóa của máy này" color="neutral" variant="outline" size="sm" block
                       title="Sau khi bấm Dừng hoặc máy treo: bỏ khóa để người khác làm được ngay, khỏi chờ 10 phút"
                       :disabled="dangChay" :loading="nutGiaiPhong.dang.value" @click="nutGiaiPhong.chay()" />
            </div>
          </template>
        </UCollapsible>
        <template v-if="tt.chay_do">
          <UAlert color="warning" variant="subtle" :description="tt.cau_chay_do" />
          <UButton label="⬆ Đẩy tiếp lên kho" color="neutral" variant="outline" block :disabled="dangChay"
                   :loading="nutDayTiep.dang.value" @click="nutDayTiep.chay()" />
        </template>
        <UButton v-if="urlDiaBan" label="Mở địa bàn trên Drive" :to="urlDiaBan" target="_blank" rel="noopener noreferrer" color="neutral"
                 variant="outline" block :trailing-icon="bieuTuong('open_in_new')" />
      </template>
    </template>
  </section>
</template>
