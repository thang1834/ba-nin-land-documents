<script setup lang="ts">
// Trang Chạy bước OCR, Nơi làm = Máy chủ trung tâm: Bước 4 OCR chạy ở MÁY THỢ (máy Windows quản trị có GPU / RapidOCR / 9router đang
// chạy `python -m trung_tam.tho`). Hồ sơ quét chờ OCR nằm trên máy chủ theo đơn vị (thôn) — lên từ trang Tiếp nhận (điện thoại), nút
// Đưa thư mục hồ sơ lên (DuaHoSoQuet.vue) hoặc `day_len --ho-so-quet`; mỗi đơn vị một nút Xếp OCR. Kết quả vào bảng rà soát của phiên ocr_<đơn vị> / ddk_<đơn vị> trên máy chủ (trang
// Rà soát OCR). Bước 5 làm ở trang Rà soát OCR (nút Báo cáo Bước 5). Ô "Chia cho N máy thợ": máy chủ chia hồ sơ chưa OCR thành lô, mỗi
// lô một việc cho một máy thợ (trung_tam/may_tho.py xep_ocr).
import { ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import DuaHoSoQuet from './DuaHoSoQuet.vue'
import { cauDaXepOcr, dsDonViQuet, moTa, xepOcr, type DonViQuet } from './may-tho'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number }>()

const ds = ref<DonViQuet[]>([])
const dangTai = ref(true)
const loi = ref('')
const epLai = ref(false)
const keCa = ref(false)
const soMay = ref(1)
const lanNap = ref(0)

async function nap() {
  dangTai.value = true
  try {
    ds.value = await dsDonViQuet(props.diaBanId)
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được hồ sơ quét trên máy chủ.'
  } finally {
    dangTai.value = false
  }
}
watch(() => props.diaBanId, () => { ds.value = []; void nap() }, { immediate: true })

const khoa = (d: DonViQuet) => `${d.loai}|${d.don_vi}`
const dangXep = ref('')
const xep = useHanhDong(async (d: DonViQuet) => {
  dangXep.value = khoa(d)
  try {
    const r = await xepOcr(props.diaBanId, { don_vi: d.don_vi, loai: d.loai, ghi_de: epLai.value, ke_ca_da_lam: keCa.value,
      so_may: epLai.value ? 1 : soMay.value })
    thongBao(cauDaXepOcr(r), r.daCo ? 'info' : 'success')
    epLai.value = false
    lanNap.value++
  } finally {
    dangXep.value = ''
  }
})

const COT: Cot<DonViQuet>[] = [
  { khoa: 'don_vi', nhan: 'Đơn vị' },
  { khoa: 'loai', nhan: 'Loại', giaTri: d => (d.loai === 'ddk' ? 'Đơn ĐKĐĐ' : 'Hồ sơ GCN') },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'so_tep', nhan: 'Tệp', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Bước 4 — OCR ở máy thợ</h4>
        <div class="flex flex-wrap items-center gap-2">
          <DuaHoSoQuet :dia-ban-id="diaBanId" @xong="nap()" />
          <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" :loading="dangTai" @click="nap()" />
        </div>
      </div>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Hồ sơ quét đã có trên máy chủ (gửi từ trang Tiếp nhận, hoặc nút Đưa thư mục hồ sơ lên). Bấm Xếp OCR — máy thợ đang chạy nhận việc, OCR rồi đưa kết quả vào trang
        <RouterLink to="/ra_soat_ocr" class="underline">Rà soát OCR</RouterLink> (Nơi làm = Máy chủ trung tâm). Mỗi lần chỉ OCR hồ sơ chưa có kết quả.
      </p>
      <div class="flex flex-wrap gap-4">
        <UCheckbox v-model="epLai" label="Ép chạy lại: OCR lại tất cả hồ sơ của đơn vị" />
        <UCheckbox v-model="keCa" label="Kể cả hồ sơ đã làm (Biểu 1)" />
        <UTooltip text="Hồ sơ chưa OCR chia đều thành lô, mỗi máy thợ đang chạy nhận một lô — nhanh hơn khi có nhiều máy thợ. Ép chạy lại luôn chạy một máy.">
          <div class="flex items-center gap-2 text-sm">
            <span>Chia cho</span>
            <UInputNumber v-model="soMay" :min="1" :max="8" class="w-24" :disabled="epLai" aria-label="Số máy thợ chia việc" />
            <span>máy thợ</span>
          </div>
        </UTooltip>
      </div>
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      <BangDuLieu :cot="COT" :dong="ds" :khoa-dong="khoa" :nhan-dong="d => d.don_vi" :dang-tai="dangTai" :co-trang="0" khong-tim
                  trong="Máy chủ chưa có hồ sơ quét nào chờ OCR của địa bàn này.">
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end">
            <UButton label="Xếp OCR" :icon="bieuTuong('document_scanner')" color="primary" size="xs" :loading="dangXep === khoa(dong)"
                     :disabled="!!dangXep" :aria-label="`Xếp OCR ${dong.don_vi}`" @click="xep.chay(dong)" />
          </div>
        </template>
      </BangDuLieu>
    </section>
    <ViecMayTho :dia-ban-id="diaBanId" :loai="['ocr']" :lan-nap="lanNap" @xong="v => thongBao(`${moTa(v)}: xong — xem ở trang Rà soát OCR`, 'success')" />
  </div>
</template>
