<script setup lang="ts">
// Bước 5 trang Chạy bước OCR (03 mục 3.7): "(cả xã)" có thon.json → chọn các thôn đã OCR xong để gom một báo cáo; còn lại chọn một phiên
// Bước 4 đã xong + bảng rà soát. Chế độ xuất (tách dòng chưa đạt) và Xuất kèm hồ sơ GCN/GT (khóa ở chế độ kho — máy chủ cũng bỏ).
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { trangThai } from '../../api/trang-thai'
import OTruong from '../chung/OTruong.vue'
import type { NguCanhTrang } from './kieu'
import { mucPhien, UI_O_PHIEN } from './nhan-phien'
import { trangThaiLuong } from './trang-thai'

const props = defineProps<{ nc: NguCanhTrang; lanNap: number }>()
const st = trangThaiLuong('ocr')
const kho = computed(() => props.nc.che_do === 'drive')
const caXa = computed(() => !!props.nc.don_vi?.ca_xa)
const xong = computed(() => props.nc.thon5?.xong ?? [])
const chua = computed(() => props.nc.thon5?.chua ?? [])
const phien5 = computed(() => props.nc.phien5 ?? [])
// Bản không chạy OCR (không có Bước 4): phiên OCR do máy chạy OCR tạo, không bảo người dùng chạy Bước 4 ở đây
const khongOcr = computed(() => !!trangThai.khoiDong?.khong_ocr)
const CHUA_OCR_CA_XA = 'Chưa thôn nào OCR xong — chọn một thôn ở ô Địa bàn làm việc đầu trang và chạy Bước 4 trước.'
const CHUA_OCR_PHIEN = 'Chưa có phiên OCR (Bước 4) nào xong — chạy Bước 4 (chọn 4 · OCR trên thanh bước) trước.'
const CHUA_OCR_BAN_NAY = 'Chưa có phiên OCR nào xong — bản này không chạy Bước 4: phiên OCR do máy chạy OCR tạo.'

const thon = computed({ get: () => st.ts.thon5 ?? xong.value, set: (x: string[]) => { st.ts.thon5 = x } })
watch(xong, ds => { if (st.ts.thon5) st.ts.thon5 = st.ts.thon5.filter(t => ds.includes(t)) })
watch(phien5, ds => {
  if (!st.ts.phien5 || !ds.includes(st.ts.phien5)) st.ts.phien5 = ds[0] ?? null
}, { immediate: true })
const phien = computed({ get: () => st.ts.phien5 ?? undefined, set: (x: string | undefined) => { st.ts.phien5 = x ?? null } })
// 12/11/2026: mục ghi kèm thôn / TDP và bước đã có của phiên (trước chỉ mã trần ocr_<thôn>); giá trị vẫn là mã
const luaChonPhien5 = computed(() => phien5.value.map(ma => mucPhien(ma, props.nc.phien5_tt?.find(p => p.ma === ma))))

const bang = ref<string[]>([])
async function napBang() {
  if (caXa.value || !st.ts.phien5) {
    bang.value = []
    return
  }
  const p = st.ts.phien5
  try {
    const kq = await api.get<{ bang: string[] }>('/api/luong-ocr/bang-ra-soat', { phien: p })
    if (p !== st.ts.phien5) return
    bang.value = kq.bang
    if (!st.ts.ra_soat || !kq.bang.includes(st.ts.ra_soat)) st.ts.ra_soat = kq.bang[0] ?? null
  } catch {
    bang.value = []
  }
}
watch(() => [st.ts.phien5, props.lanNap, caXa.value], () => { void napBang() }, { immediate: true })
const raSoat = computed({ get: () => st.ts.ra_soat ?? undefined, set: (x: string | undefined) => { st.ts.ra_soat = x ?? null } })

const CHE_DO_XUAT = ['Chỉ xuất khi mọi dòng đạt chuẩn', 'Tách: dòng chưa đạt sang sheet riêng']
const cheDoXuat = computed({ get: () => CHE_DO_XUAT[st.ts.tach_chua_dat ? 1 : 0]!, set: (x: string) => { st.ts.tach_chua_dat = x.startsWith('Tách') } })
const XUAT = [{ label: 'Không xuất', value: 'khong' }, { label: 'Mỗi hồ sơ một thư mục', value: 'theo-ho-so' },
  { label: 'Chung một thư mục', value: 'chung' }]
const xuat = computed({ get: () => (kho.value ? 'khong' : st.ts.xuat_ho_so), set: (x: string) => { st.ts.xuat_ho_so = x as typeof st.ts.xuat_ho_so } })
const helpXuat = computed(() => 'Chép file GCN, GT của các hồ sơ có trong báo cáo vào thư mục "<tên báo cáo>_ho_so" cạnh file báo cáo (file gốc '
  + 'giữ nguyên). Mỗi hồ sơ một thư mục: thư mục con đặt theo mã hồ sơ (ví dụ "AA 123456"). Chung một thư mục: tên file mở đầu bằng mã hồ '
  + 'sơ, không đè nhau.' + (kho.value ? ' Chưa dùng được trên kho Drive.' : ''))
</script>

<template>
  <div class="flex flex-col gap-3">
    <template v-if="caXa">
      <UAlert v-if="!xong.length" color="warning" variant="subtle"
              :description="khongOcr ? CHUA_OCR_BAN_NAY : CHUA_OCR_CA_XA" />
      <OTruong v-else nhan="Thôn đưa vào báo cáo gom"
               goi-y="Mỗi thôn dùng bảng ra_soat.xlsx của phiên ocr_<thôn>; một thôn → báo cáo của thôn đó, nhiều thôn → một báo cáo gom ở bao_cao_ocr/ của xã">
        <USelectMenu v-model="thon" :items="xong" multiple class="w-full" />
      </OTruong>
      <p v-if="chua.length" class="text-sm text-[var(--gtdd-chu-phu)]">Thôn chưa OCR xong (không có trong báo cáo): {{ chua.join(', ') }}</p>
    </template>
    <template v-else>
      <UAlert v-if="!phien5.length" color="warning" variant="subtle"
              :description="khongOcr ? CHUA_OCR_BAN_NAY : CHUA_OCR_PHIEN" />
      <div v-else class="grid gap-3 md:grid-cols-2">
        <!-- 12/11/2026: nhãn cũ "Phiên OCR đã rà soát" sai — danh sách là mọi phiên Bước 4 đã xong, chưa chắc đã rà soát -->
        <OTruong nhan="Phiên OCR (Bước 4 đã xong)">
          <USelect v-model="phien" :items="luaChonPhien5" :ui="UI_O_PHIEN" class="w-full" />
        </OTruong>
        <OTruong v-if="bang.length" nhan="Bảng rà soát"><USelect v-model="raSoat" :items="bang" class="w-full" /></OTruong>
      </div>
    </template>
    <div class="grid gap-3 md:grid-cols-2">
      <OTruong nhan="Chế độ xuất" goi-y="Đạt chuẩn = Đã kiểm và đủ C, D, I, J. Chế độ tách đưa dòng chưa đạt vào sheet &quot;Chưa đạt chuẩn&quot;.">
        <USelect v-model="cheDoXuat" :items="CHE_DO_XUAT" class="w-full" />
      </OTruong>
      <OTruong nhan="Xuất kèm hồ sơ GCN/GT" :goi-y="helpXuat">
        <USelect v-model="xuat" :items="XUAT" :disabled="kho" class="w-full" />
      </OTruong>
    </div>
  </div>
</template>
