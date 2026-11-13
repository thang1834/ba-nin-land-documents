<script setup lang="ts">
// Hộp "Thêm địa bàn" (01 mục 4.1, D.20–D.25, D.68–D.71, D.106–D.109): ba ô Tỉnh / Phường / Mã xã; mỗi lần gõ máy chủ kiểm
// (POST /api/quan-tri-dia-ban/kiem-ten — câu lỗi, mã, đã có, nhánh). Nhánh máy: Chuyển sang / Tạo địa bàn + Hủy. Nhánh kho: đã có → chỉ một câu;
// máy quản trị → ô Chia sẻ cho Gmail + Tạo trên kho; máy thành viên → Gửi yêu cầu cho quản trị (gửi xong hộp vẫn mở). Đang chạy việc
// → nút chính khóa (máy chủ cũng 423). Tạo / chuyển xong: ngữ cảnh mới, hộp đóng.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

interface KiemTen {
  tinh: string; phuong: string; loi: string[]; ma: string; du: boolean; da_co: boolean
  nhanh: 'may' | 'kho_quan_tri' | 'kho_thanh_vien'; chu_thich: string; chu_thich_dau?: string; nut?: string; email?: string
  yeu_cau_dang_cho?: string
  /** Q8: "Chuyển sang" sẽ ghi đè tên có dấu / mã xã đang có — câu cũ → mới */
  ghi_de?: string[]
}

const mo = defineModel<boolean>('open', { default: false })
const props = defineProps<{ tinhSan?: string }>()             // tên tỉnh điền sẵn (nút Thêm xã ở mục Tỉnh / thành phố)
const v = useViec()
const dangChay = computed(() => !!v.tt?.dang_chay)

const tinh = ref('')
const phuong = ref('')
const maXa = ref('')
const chiaSe = ref('')
const kq = ref<KiemTen | null>(null)
const loiKiem = ref('')
const daGui = ref('')
let hen: ReturnType<typeof setTimeout> | null = null
let lanKiem = 0

async function kiem() {
  const so = ++lanKiem
  try {
    const d = await api.post<KiemTen>('/api/quan-tri-dia-ban/kiem-ten', { tinh: tinh.value, phuong: phuong.value, ma_xa: maXa.value })
    if (so !== lanKiem) return
    if (d.nhanh === 'kho_quan_tri' && !chiaSe.value && d.email) chiaSe.value = d.email      // điền sẵn Gmail đang đăng nhập (D.108)
    kq.value = d
    loiKiem.value = ''
  } catch (e) {
    if (so === lanKiem) loiKiem.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch([tinh, phuong, maXa], () => {
  daGui.value = ''
  if (hen) clearTimeout(hen)
  hen = setTimeout(() => { void kiem() }, 250)
})
watch(mo, m => {
  if (!m) return
  phuong.value = maXa.value = chiaSe.value = daGui.value = ''
  tinh.value = props.tinhSan ?? ''
  kq.value = null
  void kiem()
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })        // ngữ cảnh đổi: bỏ hộp đang mở (D.3)

const coChu = computed(() => !!(tinh.value.trim() || phuong.value.trim()))
const nhanh = computed(() => kq.value?.nhanh ?? (trangThai.khoiDong?.che_do_kho === 'drive' ? 'kho_thanh_vien' : 'may'))

const tao = useHanhDong(async () => {
  const url = nhanh.value === 'may' ? '/api/quan-tri-dia-ban/tao' : '/api/quan-tri-dia-ban/tao-tren-kho'
  const nc = await api.post<NguCanh & { ghi_de?: string[] }>(url, { tinh: tinh.value, phuong: phuong.value, ma_xa: maXa.value,
    chia_se: chiaSe.value })
  datNguCanh(nc)
  for (const c of nc.ghi_de ?? []) thongBao(c, 'warning', 10)
  trangThai.canhBaoDoi = ''
  mo.value = false
})
const gui = useHanhDong(async () => {
  const r = await api.post<{ cau: string }>('/api/quan-tri-dia-ban/yeu-cau', { tinh: tinh.value, phuong: phuong.value })
  daGui.value = r.cau
  await kiem()
})
</script>

<template>
  <UModal v-model:open="mo" title="Thêm địa bàn" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <UFormField label="Tỉnh / thành phố"><UInput v-model="tinh" placeholder="Bắc Ninh" class="w-full" /></UFormField>
        <UFormField label="Phường / xã"><UInput v-model="phuong" placeholder="Việt Yên" class="w-full" /></UFormField>
        <UFormField v-if="nhanh !== 'kho_thanh_vien'" label="Mã xã (5 chữ số, bỏ trống nếu chưa biết)">
          <UInput v-model="maXa" :maxlength="5" class="w-full" />
        </UFormField>
        <template v-if="coChu">
          <UAlert v-for="l in kq?.loi ?? []" :key="l" color="error" variant="subtle" :description="l" />
        </template>
        <UAlert v-if="loiKiem" color="error" variant="subtle" :description="loiKiem" />

        <template v-if="kq && nhanh === 'may'">
          <p v-if="kq.du" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="kq.chu_thich" /></p>
          <UAlert v-for="c in kq.ghi_de ?? []" :key="c" color="warning" variant="subtle" :description="c" />
        </template>
        <template v-else-if="kq && kq.da_co">
          <UAlert color="neutral" variant="subtle" description="Địa bàn này đã có trong ô Địa bàn — chọn ở đó." />
        </template>
        <template v-else-if="kq && nhanh === 'kho_quan_tri'">
          <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="kq.chu_thich_dau ?? ''" /></p>
          <UFormField label="Chia sẻ cho Gmail"
                      help="Nhiều Gmail cách nhau dấu phẩy. App Google đang ở chế độ thử: Gmail mới phải có trong Test users (Google Auth Platform → Audience) mới đăng nhập được.">
            <UInput v-model="chiaSe" class="w-full" />
          </UFormField>
          <p v-if="kq.chu_thich" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="kq.chu_thich" /></p>
        </template>
        <template v-else-if="kq && nhanh === 'kho_thanh_vien'">
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ kq.chu_thich_dau }}</p>
          <UAlert v-if="daGui" color="success" variant="subtle" :description="daGui" />
          <UAlert v-else-if="kq.yeu_cau_dang_cho" color="neutral" variant="subtle" :description="kq.yeu_cau_dang_cho" />
          <p v-if="kq.chu_thich" class="text-sm text-[var(--gtdd-chu-phu)]">{{ kq.chu_thich }}</p>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <template v-if="nhanh === 'may'">
          <UButton :label="kq?.nut ?? 'Tạo địa bàn'" color="primary" class="flex-1 justify-center" :disabled="!kq?.du || dangChay"
                   :loading="tao.dang.value" @click="tao.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="mo = false" />
        </template>
        <UButton v-else-if="nhanh === 'kho_quan_tri' && !kq?.da_co" label="Tạo trên kho" color="primary" block
                 :disabled="!kq?.du || dangChay" :loading="tao.dang.value" @click="tao.chay()" />
        <UButton v-else-if="nhanh === 'kho_thanh_vien' && !kq?.da_co" label="Gửi yêu cầu cho quản trị" color="primary" block
                 :disabled="!kq?.du || !!kq?.yeu_cau_dang_cho || dangChay" :loading="gui.dang.value" @click="gui.chay()" />
      </div>
    </template>
  </UModal>
</template>
