<script setup lang="ts">
// Hộp "Thêm xã / phường" (01 mục 4.1, D.20–D.25, D.68–D.71, D.106–D.109 — tên cũ "Thêm địa bàn"): ô Tỉnh / thành phố, ô Xã / phường, ô Mã
// xã; mỗi lần đổi máy chủ kiểm (POST /api/quan-tri-dia-ban/kiem-ten — câu lỗi, mã, đã có, nhánh). 13/11/2026, người dùng: tỉnh thêm ở mục
// Tỉnh / thành phố, hộp này "Chọn tỉnh có sẵn, gõ xã" → ô tỉnh là ô CHỌN trong danh sách tỉnh (GET /tong-quan `tinh`), gửi mã thư mục của
// tỉnh (`tinh_ma`); chưa có tỉnh nào thì hộp nhắc thêm tỉnh trước. Nhánh máy: Chuyển sang / Tạo địa bàn + Hủy. Nhánh kho: đã có → chỉ một
// câu; máy quản trị → ô Chia sẻ cho Gmail + Tạo trên kho; máy thành viên → Gửi yêu cầu cho quản trị (gửi xong hộp vẫn mở). Đang chạy việc
// → nút chính khóa (máy chủ cũng 423). Tạo / chuyển xong: ngữ cảnh mới, hộp đóng.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai, type NguCanh } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { duongMuc, tenTinh, type TinhTq } from './quan-tri'

interface KiemTen {
  tinh: string; phuong: string; loi: string[]; ma: string; du: boolean; da_co: boolean
  nhanh: 'may' | 'kho_quan_tri' | 'kho_thanh_vien'; chu_thich: string; chu_thich_dau?: string; nut?: string; email?: string
  yeu_cau_dang_cho?: string
  /** Q8: "Chuyển sang" sẽ ghi đè tên có dấu / mã xã đang có — câu cũ → mới */
  ghi_de?: string[]
}

const mo = defineModel<boolean>('open', { default: false })
const props = defineProps<{ dsTinh: TinhTq[]; tinhSan?: string }>()     // tinhSan: mã tỉnh chọn sẵn (tỉnh của địa bàn đang làm)
const v = useViec()
const dangChay = computed(() => !!v.tt?.dang_chay)

const tinhMa = ref('')
const phuong = ref('')
const maXa = ref('')
const chiaSe = ref('')
const kq = ref<KiemTen | null>(null)
const loiKiem = ref('')
const daGui = ref('')
let hen: ReturnType<typeof setTimeout> | null = null
let lanKiem = 0
const lcTinh = computed(() => props.dsTinh.map(t => ({ value: t.ma, label: tenTinh(t) })))

async function kiem() {
  const so = ++lanKiem
  try {
    const d = await qt.post<KiemTen>('/kiem-ten', { tinh_ma: tinhMa.value, phuong: phuong.value, ma_xa: maXa.value })
    if (so !== lanKiem) return
    if (d.nhanh === 'kho_quan_tri' && !chiaSe.value && d.email) chiaSe.value = d.email      // điền sẵn Gmail đang đăng nhập (D.108)
    kq.value = d
    loiKiem.value = ''
  } catch (e) {
    if (so === lanKiem) loiKiem.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch([tinhMa, phuong, maXa], () => {
  daGui.value = ''
  if (hen) clearTimeout(hen)
  hen = setTimeout(() => { void kiem() }, 250)
})
watch(mo, m => {
  if (!m) return
  phuong.value = maXa.value = chiaSe.value = daGui.value = ''
  const co = props.dsTinh.map(t => t.ma)
  tinhMa.value = props.tinhSan && co.includes(props.tinhSan) ? props.tinhSan : co.length === 1 ? co[0]! : ''
  kq.value = null
  void kiem()
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })        // ngữ cảnh đổi: bỏ hộp đang mở (D.3)

const coChu = computed(() => !!(tinhMa.value || phuong.value.trim()))
const nhanh = computed(() => kq.value?.nhanh ?? (trangThai.khoiDong?.che_do_kho === 'drive' ? 'kho_thanh_vien' : 'may'))

const tao = useHanhDong(async () => {
  const than = { tinh_ma: tinhMa.value, phuong: phuong.value, ma_xa: maXa.value, chia_se: chiaSe.value }
  type Tra = NguCanh & { ghi_de?: string[] }
  const nc = nhanh.value === 'may' ? await qt.post<Tra>('/tao', than) : await api.post<Tra>('/api/quan-tri-dia-ban/tao-tren-kho', than)
  await apNguCanh(nc, true, nc.dia_ban ?? undefined)       // bản web: chuyển sang địa bàn vừa tạo
  for (const c of nc.ghi_de ?? []) thongBao(c, 'warning', 10)
  trangThai.canhBaoDoi = ''
  mo.value = false
})
const gui = useHanhDong(async () => {
  const r = await api.post<{ cau: string }>('/api/quan-tri-dia-ban/yeu-cau', { tinh_ma: tinhMa.value, phuong: phuong.value })
  daGui.value = r.cau
  await kiem()
})
</script>

<template>
  <UModal v-model:open="mo" title="Thêm xã / phường" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <UAlert v-if="!dsTinh.length" color="neutral" variant="subtle" description="Chưa có tỉnh / thành phố nào — thêm tỉnh ở mục Tỉnh / thành phố trước.">
          <template #actions>
            <UButton label="Mở mục Tỉnh / thành phố" :icon="bieuTuong('location_city')" color="neutral" variant="outline" size="sm"
                     :to="duongMuc('tinh')" @click="mo = false" />
          </template>
        </UAlert>
        <UFormField label="Tỉnh / thành phố">
          <USelect v-model="tinhMa" :items="lcTinh" placeholder="Chọn tỉnh / thành phố" :disabled="!dsTinh.length" class="w-full" />
        </UFormField>
        <UFormField label="Xã / phường"><UInput v-model="phuong" placeholder="Việt Yên" class="w-full" /></UFormField>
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
