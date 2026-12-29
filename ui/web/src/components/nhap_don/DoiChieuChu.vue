<script setup lang="ts">
// Hộp "Đối chiếu chủ" của trang Nhập đơn (14/11/2026 — người dùng: đơn làm ở trang Nhập đơn là chính xác; Thông tin chủ trong danh sách
// phân loại khác tên trên đơn thì "lập bảng so sánh"): mọi thửa của đơn đã lưu có ô Thông tin chủ (đã có tên) khác họ tên trên đơn sau
// chuẩn hóa (hoa / thường, chỗ đặt dấu thanh, "Ông / Bà" không tính). Mỗi dòng: Dùng tên trên đơn (ghi qua nhật ký quy chủ — như quy chủ
// trên Bản đồ) hoặc Giữ nguyên (không hiện lại tới khi một trong hai tên đổi); chọn nhiều dòng để áp một lần; Tải CSV.
// Máy chủ trung tâm (17/11/2026 — prop diaBan: cột đơn trên máy chủ, DonTrungTam.vue): doi-chieu-nguon.ts → trung_tam/routers/
// doi_chieu_chu.py (GET …/doi-chieu-chu, POST …/dung-ten-don, …/giu-nguyen), ghi vào quy chủ trên máy chủ như thẻ thửa trang Bản đồ.
// Họ tên là dữ liệu: chỉ hiện bằng {{ }}.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { dongApMotLan, nhanKieuLech, nhanNgay, thuaTrungTen, type BangLech, type DongLech } from './doi-chieu'
import { nguonDoiChieu } from './doi-chieu-nguon'

const mo = defineModel<boolean>('open', { required: true })
const props = defineProps<{ diaBan?: number | null }>()
const nguon = computed(() => nguonDoiChieu(props.diaBan))

const bang = ref<BangLech | null>(null)
const loi = ref('')
const dangTai = ref(false)
const chon = ref<string[]>([])
async function nap() {
  dangTai.value = true
  try {
    bang.value = await nguon.value.bang()
    loi.value = ''
    const co = new Set(bang.value.dong.map(d => d.id))
    chon.value = chon.value.filter(k => co.has(k))
  } catch (e) {
    bang.value = null
    loi.value = e instanceof LoiApi ? e.loi : chu('dcc.loi_doc')
  } finally {
    dangTai.value = false
  }
}
watch(mo, v => { if (v) void nap() }, { immediate: true })

const dong = computed(() => bang.value?.dong ?? [])
const COT = computed<Cot<DongLech>[]>(() => [
  { khoa: 'ma_thua', nhan: chu('dcc.cot_to_thua'), giaTri: d => `${d.to}/${d.thua}` },
  { khoa: 'sheet', nhan: chu('dcc.cot_sheet'), loc: 'chon' },
  { khoa: 'chu_hien', nhan: chu('dcc.cot_chu_hien'), lop: 'whitespace-normal' },
  { khoa: 'ten_don', nhan: chu('dcc.cot_ten_don'), lop: 'whitespace-normal' },
  { khoa: 'nhan_kieu', nhan: chu('dcc.cot_kieu'), loc: 'chon', goiY: chu('dcc.goi_y_kieu'), giaTri: d => nhanKieuLech(d.kieu, d.nhan_kieu) },
  { khoa: 'ma_don', nhan: chu('dcc.cot_don'), giaTri: d => `${d.ma_don} ${nhanNgay(d.ngay)}`, lop: 'whitespace-normal' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

const trung = computed(() => thuaTrungTen(dong.value, chon.value))
// 14/11/2026: người dùng chốt Thông tin chủ = người đang sử dụng (người khai đơn) → áp tên trên đơn một lần cho mọi dòng chỉ có một đơn
// (khác cách viết, chứa nhau, khác người); "nhiều đơn cùng thửa" vẫn chọn tay. Trước chỉ có nút cho dòng khác cách viết.
const apMotLan = computed(() => dongApMotLan(dong.value))
const soNhieuDon = computed(() => dong.value.length - apMotLan.value.length)

// hộp hỏi lại trước khi ghi
const hoi = ref<{ kieu: 'dung' | 'giu'; ids: string[]; cau: string } | null>(null)
const moHoi = computed({ get: () => !!hoi.value, set: (v: boolean) => { if (!v) hoi.value = null } })
const loiHoi = ref('')
function hoiDung(ids: string[], cau: string) {
  hoi.value = { kieu: 'dung', ids, cau }
  loiHoi.value = ''
}
function hoiGiu(ids: string[], cau: string) {
  hoi.value = { kieu: 'giu', ids, cau }
  loiHoi.value = ''
}
function dungMot(d: DongLech) {
  hoiDung([d.id], chu('dcc.hoi_dung_mot', { to: d.to, thua: d.thua, chu_hien: d.chu_hien, ten_don: d.ten_don }))
}
function giuMot(d: DongLech) {
  hoiGiu([d.id], chu('dcc.hoi_giu_mot', { to: d.to, thua: d.thua, chu_hien: d.chu_hien, ten_don: d.ten_don }))
}
const ghi = useHanhDong(async () => {
  const h = hoi.value
  if (!h) return
  try {
    if (h.kieu === 'dung') {
      const r = await nguon.value.dungTenDon(h.ids)
      thongBao(chu('dcc.da_ghi', { so: r.so_thua }) + (r.bo_qua ? chu('dcc.da_ghi_bo_qua', { so: r.bo_qua }) : ''), 'success')
    } else {
      const r = await nguon.value.giuNguyen(h.ids)
      thongBao(chu('dcc.da_giu', { so: r.so_dong }), 'success')
    }
    hoi.value = null
  } catch (e) {
    if (e instanceof LoiApi) {
      loiHoi.value = e.loi
      return
    }
    throw e
  }
  chon.value = chon.value.filter(k => !h.ids.includes(k))
  await nap()
})
</script>

<template>
  <UModal v-model:open="mo" :title="chu('dcc.tieu_de')" :ui="{ content: 'max-w-6xl w-[var(--gtdd-hop-thoai-rong)]' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ chu('dcc.mo_ta_dau') }}
          <b>{{ chu('dcc.dung_ten') }}</b> {{ chu('dcc.mo_ta_giua') }} <b>{{ chu('dcc.giu_nguyen') }}</b> {{ chu('dcc.mo_ta_cuoi') }}
          <template v-if="bang?.da_giu"> {{ chu('dcc.da_giu_dong', { so: bang.da_giu }) }}</template>
        </p>
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
        <div v-if="dong.length" class="flex flex-wrap items-center gap-2">
          <UButton :label="chu('dcc.nut_dung_chon', { so: chon.length })" :icon="bieuTuong('done_all')" color="primary" size="sm"
                   :disabled="!chon.length || !!trung.length" @click="hoiDung(chon, chu('dcc.hoi_dung_chon', { so: chon.length }))" />
          <UButton :label="chu('dcc.nut_giu_chon', { so: chon.length })" color="neutral" variant="outline" size="sm" :disabled="!chon.length"
                   @click="hoiGiu(chon, chu('dcc.hoi_giu_chon', { so: chon.length }))" />
          <UButton v-if="apMotLan.length" :label="chu('dcc.nut_dung_mot_don', { so: apMotLan.length })" color="neutral"
                   variant="outline" size="sm"
                   @click="hoiDung(apMotLan, chu('dcc.hoi_dung_mot_don', { so: apMotLan.length })
                     + (soNhieuDon ? chu('dcc.hoi_nhieu_don', { so: soNhieuDon }) : ''))" />
          <span v-if="trung.length" class="text-xs text-error">{{ chu('dcc.trung_ten', { ds: trung.join(', ') }) }}</span>
        </div>
        <BangDuLieu v-if="dong.length || dangTai" v-model:chon="chon" :cot="COT" :dong="dong" khoa-dong="id" :dang-tai="dangTai" cao="var(--gtdd-khoang-60-vh)"
                    ten-csv="doi_chieu_chu" :nhan-dong="d => chu('dcc.nhan_dong', { to: d.to, thua: d.thua, ten: d.ten_don })" :nhan-chon="chu('dcc.chon')">
          <template #o-ten_don="{ dong: d }">
            <span>{{ d.ten_don }}</span>
            <span v-if="d.ten_khac.length" class="block text-xs text-[var(--gtdd-chu-phu)]">{{ chu('dcc.don_khac', { ds: d.ten_khac.join(', ') }) }}</span>
          </template>
          <template #o-ma_don="{ dong: d }">
            <code class="text-xs">{{ d.ma_don }}</code> <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ nhanNgay(d.ngay) }}</span>
          </template>
          <template #o-thao_tac="{ dong: d }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton :label="chu('dcc.dung_ten')" color="neutral" variant="outline" size="xs" :aria-label="chu('dcc.dung_ten_aria', { to: d.to, thua: d.thua })"
                       @click="dungMot(d)" />
              <UButton :label="chu('dcc.giu_nguyen')" color="neutral" variant="ghost" size="xs" :aria-label="chu('dcc.giu_aria', { to: d.to, thua: d.thua })" @click="giuMot(d)" />
            </div>
          </template>
        </BangDuLieu>
        <UEmpty v-else-if="bang && !loi" :icon="bieuTuong('check_circle')" :title="chu('dcc.trong_tieu_de')"
                :description="chu('dcc.trong_mo_ta')" />
      </div>

      <UModal v-model:open="moHoi" :title="hoi?.kieu === 'giu' ? chu('dcc.hoi_giu_tieu_de') : chu('dcc.dung_ten')" :ui="{ content: 'max-w-md' }">
        <template #body>
          <div v-if="hoi" class="flex flex-col gap-2 text-sm">
            <p>{{ hoi.cau }}</p>
            <p v-if="hoi.kieu === 'dung'" class="text-xs text-[var(--gtdd-chu-phu)]">{{ nguon.cauGhi }}</p>
            <UAlert v-if="loiHoi" color="error" variant="subtle" :description="loiHoi" />
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton :label="hoi?.kieu === 'giu' ? chu('dcc.giu_nguyen') : chu('dcc.dung_ten')" color="primary" class="flex-1 justify-center"
                     :loading="ghi.dang.value" @click="ghi.chay()" />
            <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHoi = false" />
          </div>
        </template>
      </UModal>
    </template>
  </UModal>
</template>
