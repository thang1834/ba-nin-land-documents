<script setup lang="ts">
// Hộp Phiếu kê thửa của trang Nhập đơn (24/11/2026 — logic + lời gọi ở phieu-ke-thua.ts). Hai phần:
//  1. In phiếu trắng cho bà con tự ghi (STT, Tờ, Thửa, Diện tích, Xứ đồng): số trang, họ tên chủ lấy sẵn từ ô Họ và tên của form (sửa
//     được; trống thì phiếu để dòng chấm) — In (khung in như In đơn), Word, PDF. Không cần đơn đã lưu.
//  2. Đọc phiếu đã ghi: chọn ảnh chụp / PDF (điện thoại mở trang này thì chụp thẳng bằng máy ảnh) → máy chủ đọc Tờ / Thửa từng dòng (RapidOCR
//     trước, ô không chắc mới nhờ model OCR — 27/11/2026) → bảng để soát / sửa: ô đọc không chắc tô vàng (sửa ô thì thôi tô), cột chọn dòng sẽ áp dụng → nút Áp
//     dụng vào đơn phát `ap` (trang điền vào form — phieu-ke-thua.ts: apDungPhieu). Diện tích, xứ đồng không đọc.
//     Máy chủ bật đọc trên máy thợ (02/12/2026): trả việc `doc_phieu` → dải "Đang chờ máy thợ…" + nút Hủy lượt đọc, chờ việc xong (choDocPhieu)
//     rồi hiện bảng như trên; đóng hộp / Đọc phiếu khác khi đang chờ thì hủy việc. Không có máy thợ đang chạy → báo nổi (409).
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import type { Cot } from '../chung/bang'
import PrintFrame from '../chung/PrintFrame.vue'
import { huyViec, type ViecTho } from '../may_tho/may-tho'
import {
  cauChoPhieu, choDocPhieu, type DongPhieu, docPhieu, type KetQuaDoc, ketQuaViec, layPhieu, nghiNgo, nhanCanhBaoPhieu, SO_TRANG_MAC_DINH, SO_TRANG_TOI_DA, soDong,
  taiPhieu,
} from './phieu-ke-thua'

// hoiDe: câu hỏi lại khi áp các dòng này sẽ thay / bỏ thửa đơn đang có (phieu-ke-thua.ts: cauDeThua) — '' thì áp ngay
const props = defineProps<{ diaBan: number | null; hoTen: string; hoiDe?: (dong: DongPhieu[]) => string }>()
const emit = defineEmits<{ ap: [dong: DongPhieu[]] }>()
const mo = defineModel<boolean>('open', { default: false })

// ---- in phiếu trắng
const soTrang = ref(SO_TRANG_MAC_DINH)
const ten = ref('')
const htmlIn = ref('')
const khungIn = ref<InstanceType<typeof PrintFrame> | null>(null)
const than = () => ({ ho_ten: ten.value.trim(), so_trang: Math.min(Math.max(1, Math.floor(soTrang.value || SO_TRANG_MAC_DINH)), SO_TRANG_TOI_DA) })
const inPhieu = useHanhDong(async () => {
  htmlIn.value = (await layPhieu(props.diaBan, than())).html
  await nextTick()
  await khungIn.value?.inKhung()
})
const tai = useHanhDong((kieu: 'word' | 'pdf') => taiPhieu(props.diaBan, kieu, than()))

// ---- đọc phiếu đã ghi
const tep = ref<File[] | null | undefined>(null)
const kq = ref<KetQuaDoc | null>(null)
const dong = ref<(DongPhieu & { khoa: string })[]>([])
const goc = ref<Record<string, DongPhieu>>({})
const chon = ref<string[]>([])
// việc đọc phiếu trên máy thợ đang chờ (máy chủ bật bản Rust của tuyến đọc)
const viecDoc = ref<ViecTho | null>(null)
const doc = useHanhDong(async () => {
  const ds = tep.value ?? []
  if (!ds.length) throw new LoiApi(0, 'chua_chon', chu('pkt.chua_chon_anh'))
  const tl = await docPhieu(props.diaBan, ds)
  let r: KetQuaDoc
  if ('viec' in tl) {
    const id = tl.viec.id
    viecDoc.value = tl.viec
    const v = await choDocPhieu(id, { conTheoDoi: () => mo.value && viecDoc.value?.id === id, capNhat: x => { viecDoc.value = x } })
      .finally(() => { if (viecDoc.value?.id === id) viecDoc.value = null })
    if (!v || v.trang_thai === 'huy') return                // đóng hộp / bấm Hủy lượt đọc: thôi, không báo
    r = ketQuaViec(v)
  } else {
    r = tl
  }
  kq.value = r
  dong.value = r.dong.map((d, i) => ({ ...d, khoa: String(i) }))
  goc.value = Object.fromEntries(r.dong.map((d, i) => [String(i), { ...d }]))
  chon.value = dong.value.filter(d => d.to.trim() && d.thua.trim()).map(d => d.khoa)
})
const nhieuTrang = computed(() => (kq.value?.so_trang ?? 0) > 1)
const cot = computed<Cot<DongPhieu & { khoa: string }>[]>(() => [
  { khoa: 'phieu', nhan: chu('pkt.cot_dong'), so: true, goiY: chu('pkt.goi_y_cot'),
    giaTri: d => (nhieuTrang.value ? d.trang * 1000 : 0) + (d.stt ?? 0) },
  { khoa: 'to', nhan: chu('pkt.to'), khongSap: true },
  { khoa: 'thua', nhan: chu('pkt.thua'), khongSap: true },
])
const soNghi = computed(() => dong.value.filter(d => nghiNgo(d, goc.value[d.khoa], 'to') || nghiNgo(d, goc.value[d.khoa], 'thua')).length)
const cauNguon = computed<Record<KetQuaDoc['nguon'], string>>(() => ({ llm: chu('pkt.nguon_llm'), rapidocr: 'RapidOCR', ca_hai: chu('pkt.nguon_ca_hai') }))
const dongChon = computed(() => dong.value.filter(d => chon.value.includes(d.khoa)))
const cauDe = computed(() => (dongChon.value.length && props.hoiDe?.(dongChon.value)) || '')
const moHoi = ref(false)
function apDung() {
  moHoi.value = false
  emit('ap', dongChon.value)
}
/** Hủy việc đọc phiếu đang chờ máy thợ (lặng lẽ: việc vừa xong / đã hủy thì thôi). */
function huyDoc() {
  const v = viecDoc.value
  viecDoc.value = null
  if (v) huyViec(v.id).catch(() => {})
}
function datLai() {
  huyDoc()
  tep.value = null
  kq.value = null
  dong.value = []
  chon.value = []
}

// Mở hộp: họ tên lấy theo ô Họ và tên đang gõ
watch(mo, v => {
  if (v) ten.value = props.hoTen
  else huyDoc()                                             // đóng hộp khi máy thợ chưa đọc xong: hủy việc
}, { immediate: true })
// rời trang khi máy thợ chưa đọc xong: thôi chờ, hủy việc
onBeforeUnmount(huyDoc)
defineExpose({ datLai })
</script>

<template>
  <UModal v-model:open="mo" :title="chu('pkt.tieu_de')" :description="chu('pkt.mo_ta')"
          :ui="{ content: 'sm:max-w-2xl' }">
    <template #body>
      <div class="flex flex-col gap-5">
        <section class="flex flex-col gap-2">
          <h3 class="text-sm font-medium">{{ chu('pkt.in_trang') }}</h3>
          <div class="flex flex-wrap items-end gap-3">
            <UFormField :label="chu('pkt.ho_ten_chu')" class="min-w-[var(--gtdd-o-chu-phieu-ke-thua-rong-toi-thieu)] flex-1" :hint="chu('pkt.trong_dong_cham')">
              <UInput v-model="ten" :placeholder="chu('pkt.viet_tay')" class="w-full" />
            </UFormField>
            <UFormField :label="chu('pkt.so_trang')" :hint="chu('pkt.so_dong', { so: soDong(than().so_trang) })">
              <UInputNumber v-model="soTrang" :min="1" :max="SO_TRANG_TOI_DA" class="w-28" />
            </UFormField>
          </div>
          <div class="flex flex-wrap gap-2">
            <UButton :icon="bieuTuong('print')" :label="chu('pkt.in_phieu')" :loading="inPhieu.dang.value" @click="inPhieu.chay()" />
            <UButton :icon="bieuTuong('description')" :label="chu('pkt.word')" color="neutral" variant="outline" :loading="tai.dang.value" @click="tai.chay('word')" />
            <UButton :icon="bieuTuong('picture_as_pdf')" :label="chu('pkt.pdf')" color="neutral" variant="outline" :loading="tai.dang.value" @click="tai.chay('pdf')" />
          </div>
          <!-- khung in ẩn: chỉ để gọi hộp in của trình duyệt với HTML phiếu máy chủ dựng -->
          <div v-if="htmlIn" class="h-0 overflow-hidden" aria-hidden="true">
            <PrintFrame ref="khungIn" :html="htmlIn" :tieu-de="chu('pkt.tieu_de')" />
          </div>
        </section>

        <USeparator />

        <section class="flex flex-col gap-2">
          <h3 class="text-sm font-medium">{{ chu('pkt.doc_da_ghi') }}</h3>
          <UFileUpload v-model="tep" multiple accept="image/jpeg,image/png,application/pdf" :icon="bieuTuong('document_scanner')"
                       :label="chu('pkt.chon_anh')" :description="chu('pkt.chon_anh_mo_ta')"
                       layout="list" class="w-full" />
          <div class="flex flex-wrap gap-2">
            <UButton :icon="bieuTuong('document_scanner')" :label="chu('pkt.doc_phieu')" :loading="doc.dang.value" :disabled="!tep?.length"
                     @click="doc.chay()" />
            <UButton v-if="viecDoc" :label="chu('pkt.huy_luot_doc')" color="neutral" variant="ghost" @click="huyDoc()" />
            <UButton v-if="kq" :label="chu('pkt.doc_khac')" color="neutral" variant="ghost" @click="datLai()" />
          </div>
          <UAlert v-if="viecDoc" color="info" variant="subtle" :icon="bieuTuong('hourglass_top')" :title="cauChoPhieu(viecDoc)"
                  :description="chu('pkt.cho_mo_ta')" />
          <template v-if="kq">
            <UAlert v-for="c in kq.canh_bao" :key="c" color="warning" variant="subtle" :icon="bieuTuong('warning')" :title="nhanCanhBaoPhieu(c)" />
            <p class="text-sm text-muted">
              {{ chu('pkt.doc_bang', { nguon: cauNguon[kq.nguon], so: dong.length }) }}<template v-if="soNghi">{{ chu('pkt.doc_nghi', { so: soNghi }) }}</template>{{ chu('pkt.sua_trong_bang') }}
            </p>
            <!-- không chia trang có chủ đích: lưới sửa Tờ / Thửa dò từng dòng với phiếu giấy (tối đa 10 trang), cuộn trong khung -->
            <BangDuLieu v-if="dong.length" v-model:chon="chon" :cot="cot" :dong="dong" khoa-dong="khoa" :co-trang="0" khong-tim cao="var(--gtdd-khoang-45-vh)"
                        :nhan-dong="d => chu('pkt.nhan_dong', { stt: d.stt ?? '' })" :nhan-chon="chu('pkt.dua_vao')">
              <template #o-phieu="{ dong: d }">
                {{ nhieuTrang ? chu('pkt.trang', { trang: d.trang }) : '' }}{{ d.stt ?? '—' }}
              </template>
              <template #o-to="{ dong: d }">
                <UInput v-model="d.to" size="sm" class="w-24" :aria-label="chu('pkt.to')" :color="nghiNgo(d, goc[d.khoa], 'to') ? 'warning' : 'neutral'"
                        :highlight="nghiNgo(d, goc[d.khoa], 'to')" :ui="{ base: nghiNgo(d, goc[d.khoa], 'to') ? 'bg-warning/15' : '' }" />
              </template>
              <template #o-thua="{ dong: d }">
                <UInput v-model="d.thua" size="sm" class="w-24" :aria-label="chu('pkt.thua')" :color="nghiNgo(d, goc[d.khoa], 'thua') ? 'warning' : 'neutral'"
                        :highlight="nghiNgo(d, goc[d.khoa], 'thua')" :ui="{ base: nghiNgo(d, goc[d.khoa], 'thua') ? 'bg-warning/15' : '' }" />
              </template>
            </BangDuLieu>
          </template>
        </section>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton :label="chu('chung.huy')" color="neutral" variant="ghost" @click="mo = false" />
        <UPopover v-if="cauDe" v-model:open="moHoi">
          <UButton :label="chu('pkt.ap_dung')" :icon="bieuTuong('check_circle')" :disabled="!chon.length" />
          <template #content>
            <div class="flex max-w-sm flex-col gap-3 p-3">
              <UAlert color="warning" variant="subtle" :icon="bieuTuong('warning')" :description="cauDe" />
              <UButton :label="chu('pkt.van_ap_dung')" color="primary" @click="apDung()" />
            </div>
          </template>
        </UPopover>
        <UButton v-else :label="chu('pkt.ap_dung')" :icon="bieuTuong('check_circle')" :disabled="!chon.length" @click="apDung()" />
      </div>
    </template>
  </UModal>
</template>
