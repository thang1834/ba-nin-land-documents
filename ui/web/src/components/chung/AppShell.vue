<script setup lang="ts">
// Vỏ ứng dụng: khởi động (danh sách trang, ngữ cảnh; tự chọn địa bàn đầu khi chưa ghi — POST, không GET có tác dụng phụ), thanh bên,
// dải cảnh báo "đổi ở tab khác", nhắc tải lại khi máy chủ lên bản giao diện mới, thông báo "Đã cập nhật giao diện bản mới" sau
// khi sửa .py → F5 (api/nap-lai.ts), dải đỏ "Mất kết nối với máy chủ — đang thử lại…" (api/viec.ts ketNoi: mấy nhịp hỏi trạng thái
// việc liên tiếp không tới được máy chủ; dính đầu vùng trang để cuộn xuống vẫn thấy, tự mất khi nối lại), dải vàng "Việc … đã bị ngắt"
// (việc đang chạy thì máy chủ tắt / khởi động lại; hiện tới khi bấm đóng), vùng trang. Trang chỉ vẽ sau khi khởi động xong (mọi
// yêu cầu của trang đã mang ngữ cảnh). Thanh bên mở thì ĐẨY vùng trang sang phải (lề trái = bề rộng thanh bên), thu gọn thì lề 60 px.
// Chế độ kho: trạng thái khối Kho Drive nạp ngay lúc khởi động (thanh bên ẩn khối địa bàn khi chưa đăng nhập — 01 mục 3.2).
// Hàng đầu vùng trang (thành phần Nuxt UI), dồn về bên phải: UBadge địa bàn đang làm việc (thanh bên luôn thu gọn nên tên địa bàn phải
// thấy được ở đây; bản có trang Địa bàn làm việc: nhãn là liên kết sang trang đó — nơi đổi địa bàn / thôn từ 11/11/2026), nút Tìm trang + UKbd Ctrl K mở UCommandPalette (gõ vài chữ của tên trang rồi Enter; bản một trang không có nút
// này). Không có gì để hiện (bản một trang chưa chọn địa bàn) thì bỏ cả hàng. Đang khởi động: khung chờ USkeleton; khởi động lỗi:
// UError + nút Tải lại trang.
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { defineShortcuts, useToast } from '@nuxt/ui/composables'
import { api, LoiApi } from '../../api/client'
import { napKho } from '../../api/kho'
import { CAU_CAN_KHOI_DONG_LAI, CAU_NAP_LAI, CAU_NAP_LAI_LOI, vuaNapLai } from '../../api/nap-lai'
import { ganToast, thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type KhoiDong, type NguCanh } from '../../api/trang-thai'
import { CAU_MAT_KET_NOI, CAU_MAT_KET_NOI_GIAI_THICH, CAU_VIEC_NGAT, ketNoi, tieuDeViecNgat } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { khongDau } from './chu'
import ContextChangedBanner from './ContextChangedBanner.vue'
import KhungCho from './KhungCho.vue'
import ThanhBen from './ThanhBen.vue'
import TrangKhongCo from '../../pages/[...duong_dan].vue'

ganToast(useToast())
const sanSang = ref(false)
const loi = ref('')
const maLoi = ref(0)                                         // mã HTTP của lỗi khởi động (0: không tới được máy chủ)
const moThanhBen = ref(false)                                // luôn thu gọn mỗi lần tải trang (01 mục 3.1, D.87)
const moTim = ref(false)
const route = useRoute()

const dsTrang = computed(() => trangThai.khoiDong?.trang ?? [])
const trang = computed(() => dsTrang.value.find(t => t.duong_dan === route.path))
// Trang có file .vue trong bản dựng chung nhưng máy chủ không đưa vào danh sách của bản này (Quản trị kho ở bản đóng gói, Đổi tên theo
// mã GCN ở bản không chạy OCR): gõ thẳng đường dẫn thì ra trang 404, không vẽ vỏ trang mà mọi lời gọi máy chủ đều 404. Bản một trang
// (danh sách chỉ một trang) để nguyên.
const khongCoTrang = computed(() => !trang.value && dsTrang.value.length > 1)
const nhanDiaBan = computed(() => {
  const nc = trangThai.nguCanh
  return nc?.dia_ban ? [nc.ten_xa, nc.tdp].filter(Boolean).join(' · ') : ''
})
// 12/11/2026: gợi ý cũ "đổi ở thanh bên" chỉ sai chỗ — từ 11/11 đổi địa bàn / thôn ở trang Địa bàn làm việc (khối ở thanh bên chỉ còn
// hiện chữ). Bản có trang đó: nhãn là liên kết sang trang; bản một trang (chỉ Rà soát OCR) vẫn chọn địa bàn ở khối Địa bàn làm việc của
// thanh bên (bản đó không có ô thôn) — phải mở thanh bên; bản không có ô địa bàn (chỉ Đổi tên) thì chỉ nói đây là địa bàn đang làm việc.
const trangDiaBan = computed(() => dsTrang.value.find(t => t.ma === 'quan_tri_dia_ban'))
const GOI_Y_DIA_BAN_TRANG = 'Địa bàn đang làm việc — bấm để đổi địa bàn / thôn'
const GOI_Y_DIA_BAN_THANH_BEN = 'Địa bàn đang làm việc — mở thanh bên để đổi địa bàn'
const GOI_Y_DIA_BAN = 'Địa bàn đang làm việc'
const goiYDiaBan = computed(() => (trangDiaBan.value ? GOI_Y_DIA_BAN_TRANG
  : trangThai.nguCanh?.co_o_dia_ban ? GOI_Y_DIA_BAN_THANH_BEN : GOI_Y_DIA_BAN))
const nhomTim = computed(() => {
  const out: { id: string; label: string; items: { label: string; khong_dau: string; icon: string; to: string }[] }[] = []
  for (const t of dsTrang.value) {
    const muc = { label: t.tieu_de, khong_dau: khongDau(t.tieu_de), icon: bieuTuong(t.bieu_tuong), to: t.duong_dan }
    const n = out.find(x => x.id === t.nhom)
    if (n) n.items.push(muc)
    else out.push({ id: t.nhom, label: t.nhom, items: [muc] })
  }
  return out
})
const coTim = computed(() => dsTrang.value.length > 1)
const TIM = { fuseOptions: { keys: ['label', 'khong_dau'], ignoreLocation: true, threshold: 0.3 } }    // gõ không dấu vẫn ra trang
defineShortcuts({ meta_k: { usingInput: true, handler: () => { if (coTim.value) moTim.value = !moTim.value } } })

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
    loi.value = e instanceof LoiApi ? e.loi : 'Không tới được máy chủ giao diện — kiểm tra cửa sổ chay_giao_dien.bat còn mở rồi tải lại trang (F5).'
    maLoi.value = e instanceof LoiApi ? e.status : 0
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
      <header v-if="sanSang && (nhanDiaBan || coTim)" class="gtdd-vo__dau">
        <UTooltip v-if="nhanDiaBan" :text="goiYDiaBan">
          <RouterLink v-if="trangDiaBan" :to="trangDiaBan.duong_dan" class="flex min-w-0 rounded-full">
            <UBadge :label="nhanDiaBan" :icon="bieuTuong('location_on')" color="neutral" variant="subtle" class="max-w-[40vw] rounded-full" />
          </RouterLink>
          <UBadge v-else :label="nhanDiaBan" :icon="bieuTuong('location_on')" color="neutral" variant="subtle" class="max-w-[40vw] rounded-full" />
        </UTooltip>
        <UButton v-if="coTim" label="Tìm trang" :icon="bieuTuong('search')" color="neutral" variant="outline" size="sm"
                 aria-label="Tìm trang (Ctrl K)" @click="moTim = true">
          <template #trailing><span class="flex items-center gap-0.5"><UKbd value="meta" size="sm" /><UKbd value="K" size="sm" /></span></template>
        </UButton>
      </header>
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
      <div v-if="ketNoi.mat" class="gtdd-vo__mat" role="alert">
        <UAlert color="error" variant="subtle" :icon="bieuTuong('link_off')" :title="CAU_MAT_KET_NOI"
                :description="CAU_MAT_KET_NOI_GIAI_THICH" />
      </div>
      <UAlert v-if="ketNoi.viecNgat" color="warning" variant="subtle" :icon="bieuTuong('warning')" :title="tieuDeViecNgat(ketNoi.viecNgat)"
              :description="CAU_VIEC_NGAT" close @update:open="ketNoi.viecNgat = ''" />
      <ContextChangedBanner />
      <UError v-if="loi" as="section" :icon="bieuTuong('error')" :clear="false" class="min-h-[60vh]"
              :error="{ statusCode: maLoi || undefined, statusMessage: 'Không mở được giao diện', message: loi }"
              :ui="{ statusMessage: 'text-2xl sm:text-3xl', message: 'text-base max-w-2xl' }">
        <template #links>
          <UButton label="Tải lại trang" :icon="bieuTuong('doc_lai')" color="primary" size="lg" @click="taiLai" />
        </template>
      </UError>
      <KhungCho v-else-if="!sanSang" kieu="bang" cau="Đang mở giao diện…" />
      <TrangKhongCo v-if="sanSang && khongCoTrang" />
      <RouterView v-else-if="sanSang" />
    </main>
    <UModal v-if="coTim" v-model:open="moTim" title="Tìm trang" description="Gõ vài chữ của tên trang rồi Enter"
            :ui="{ content: 'sm:max-w-xl' }">
      <template #content>
        <UCommandPalette :groups="nhomTim" :fuse="TIM" placeholder="Tìm trang…" :icon="bieuTuong('search')" close class="h-96"
                         @update:model-value="moTim = false" @update:open="moTim = $event" />
      </template>
    </UModal>
  </div>
</template>

<style scoped>
/* Vùng trang là một cột: dải cảnh báo của vỏ và thân trang cùng bề rộng, cách nhau 1rem (không trộn mb-* lẻ) */
.gtdd-vo__trang { display: flex; flex-direction: column; gap: 1rem; margin-left: var(--gtdd-dai-thu-gon); padding: .75rem 1.5rem 2rem;
  min-height: 100vh; min-width: 0; }
/* hàng đầu cao 28 px + khe 1rem − đệm trên bớt .75rem = thân trang thấp xuống 32 px so với trước (các calc(100vh − …) đã cộng 32) */
.gtdd-vo__dau { display: flex; align-items: center; justify-content: flex-end; gap: .75rem; min-height: 28px; min-width: 0; }
.gtdd-vo__trang--mo { margin-left: var(--gtdd-thanh-ben-rong); }
/* dải mất kết nối dính đầu vùng trang (đang xem log ở cuối trang vẫn thấy); nền đặc để chữ của trang không lộ qua nền mờ của UAlert */
.gtdd-vo__mat { position: sticky; top: .5rem; z-index: 30; border-radius: var(--ui-radius, .5rem); background: var(--ui-bg, #fff); }
</style>
