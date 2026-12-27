<script setup lang="ts">
// Hộp "Thêm xã / phường" (01 mục 4.1, D.20–D.25, D.68–D.71, D.106–D.109 — tên cũ "Thêm địa bàn"): ô Tỉnh / thành phố, ô Xã / phường, ô Mã
// xã; mỗi lần đổi máy chủ kiểm (POST /api/quan-tri-dia-ban/kiem-ten — câu lỗi, mã, đã có). 13/11/2026, người dùng: tỉnh thêm ở mục
// Tỉnh / thành phố, hộp này "Chọn tỉnh có sẵn, gõ xã" → ô tỉnh là ô CHỌN trong danh sách tỉnh (GET /tong-quan `tinh`), gửi mã thư mục của
// tỉnh (`tinh_ma`); chưa có tỉnh nào thì hộp nhắc thêm tỉnh trước. Nút Chuyển sang / Đưa lại (địa bàn đã có / đã cất) hay Lưu (tạo mới — 28/11/2026, trước là Tạo địa bàn) + Hủy. Đang chạy việc
// → nút chính khóa (máy chủ cũng 423). Tạo / chuyển xong: ngữ cảnh mới, hộp đóng.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DAI_MA_DVHC } from '../../gioi-han'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { duongMuc, nhanChuThichThemDiaBan, nhanLoiThemDiaBan, nhanNutThemDiaBan, tenTinh, type TinhTq } from './quan-tri'
import { TRE_NAP_MS } from '../../thoi-gian'

interface KiemTen {
  tinh: string; phuong: string; loi: string[]; ma: string; du: boolean; da_co: boolean
  chu_thich: string; nut?: string
  /** Q8: "Chuyển sang" sẽ ghi đè tên có dấu / mã xã đang có — câu cũ → mới */
  ghi_de?: string[]
}

const mo = defineModel<boolean>('open', { default: false })
const props = defineProps<{ dsTinh: TinhTq[]; tinhSan?: string }>()     // tinhSan: mã tỉnh chọn sẵn (tỉnh của địa bàn đang làm)

const tinhMa = ref('')
const phuong = ref('')
const maXa = ref('')
const kq = ref<KiemTen | null>(null)
const loiKiem = ref('')
let hen: ReturnType<typeof setTimeout> | null = null
let lanKiem = 0
const lcTinh = computed(() => props.dsTinh.map(t => ({ value: t.ma, label: tenTinh(t) })))

async function kiem() {
  const so = ++lanKiem
  try {
    const d = await qt.post<KiemTen>('/kiem-ten', { tinh_ma: tinhMa.value, phuong: phuong.value, ma_xa: maXa.value })
    if (so !== lanKiem) return
    kq.value = d
    loiKiem.value = ''
  } catch (e) {
    if (so === lanKiem) loiKiem.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch([tinhMa, phuong, maXa], () => {
  if (hen) clearTimeout(hen)
  hen = setTimeout(() => { void kiem() }, TRE_NAP_MS)
})
watch(mo, m => {
  if (!m) return
  phuong.value = maXa.value = ''
  const co = props.dsTinh.map(t => t.ma)
  tinhMa.value = props.tinhSan && co.includes(props.tinhSan) ? props.tinhSan : co.length === 1 ? co[0]! : ''
  kq.value = null
  void kiem()
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })        // ngữ cảnh đổi: bỏ hộp đang mở (D.3)

const coChu = computed(() => !!(tinhMa.value || phuong.value.trim()))

const tao = useHanhDong(async () => {
  const nc = await qt.post<{ dia_ban: string | null; ghi_de?: string[] }>('/tao', { tinh_ma: tinhMa.value, phuong: phuong.value, ma_xa: maXa.value })
  await apNguCanh(true, nc.dia_ban ?? undefined)            // chuyển sang địa bàn vừa tạo
  for (const c of nc.ghi_de ?? []) thongBao(c, 'warning', 10)
  mo.value = false
})
</script>

<template>
  <UModal v-model:open="mo" :title="chu('tdb.tieu_de')" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <UAlert v-if="!dsTinh.length" color="neutral" variant="subtle" :description="chu('tdb.chua_co_tinh')">
          <template #actions>
            <UButton :label="chu('tdb.mo_muc_tinh')" :icon="bieuTuong('location_city')" color="neutral" variant="outline" size="sm"
                     :to="duongMuc('tinh')" @click="mo = false" />
          </template>
        </UAlert>
        <UFormField :label="chu('tdb.tinh')">
          <USelect v-model="tinhMa" :items="lcTinh" :placeholder="chu('tdb.chon_tinh')" :disabled="!dsTinh.length" class="w-full" />
        </UFormField>
        <UFormField :label="chu('tdb.xa')"><UInput v-model="phuong" :placeholder="chu('tdb.vi_du_xa')" class="w-full" /></UFormField>
        <UFormField :label="chu('tdb.ma_dvhc')">
          <UInput v-model="maXa" :maxlength="DAI_MA_DVHC" :placeholder="chu('tdb.ma_dvhc_ph')" class="w-full" />
        </UFormField>
        <template v-if="coChu">
          <UAlert v-for="l in kq?.loi ?? []" :key="l" color="error" variant="subtle" :description="nhanLoiThemDiaBan(l)" />
        </template>
        <UAlert v-if="loiKiem" color="error" variant="subtle" :description="loiKiem" />

        <template v-if="kq">
          <p v-if="kq.du" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="nhanChuThichThemDiaBan(kq.chu_thich)" /></p>
          <UAlert v-for="c in kq.ghi_de ?? []" :key="c" color="warning" variant="subtle" :description="c" />
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton :label="nhanNutThemDiaBan(kq?.nut)" color="primary" class="flex-1 justify-center" :disabled="!kq?.du"
                 :loading="tao.dang.value" @click="tao.chay()" />
        <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="mo = false" />
      </div>
    </template>
  </UModal>
</template>
