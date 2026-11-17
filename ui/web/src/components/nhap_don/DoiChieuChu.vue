<script setup lang="ts">
// Hộp "Đối chiếu chủ" của trang Nhập đơn (14/11/2026 — người dùng: đơn làm ở trang Nhập đơn là chính xác; Thông tin chủ trong danh sách
// phân loại khác tên trên đơn thì "lập bảng so sánh"): mọi thửa của đơn đã lưu có ô Thông tin chủ (đã có tên) khác họ tên trên đơn sau
// chuẩn hóa (hoa / thường, chỗ đặt dấu thanh, "Ông / Bà" không tính). Mỗi dòng: Dùng tên trên đơn (ghi qua nhật ký quy chủ — như quy chủ
// trên Bản đồ) hoặc Giữ nguyên (không hiện lại tới khi một trong hai tên đổi); chọn nhiều dòng để áp một lần; Tải CSV.
// Máy chủ: GET /api/nhap-don/doi-chieu-chu, POST …/dung-ten-don, …/giu-nguyen (ui/api/routers/nhap_don_doi_chieu.py).
// 17/11/2026 — cả khi Nơi làm = Máy chủ trung tâm / bản web (prop diaBan: cột đơn trên máy chủ, DonTrungTam.vue): cùng màn hình, nguồn
// đổi theo bản (doi-chieu-nguon.ts — trung_tam/routers/doi_chieu_chu.py, ghi vào quy chủ trên máy chủ như thẻ thửa trang Bản đồ).
// Họ tên là dữ liệu: chỉ hiện bằng {{ }}.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { dongApMotLan, nhanNgay, thuaTrungTen, type BangLech, type DongLech } from './doi-chieu'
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
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng đối chiếu — tải lại trang (F5).'
  } finally {
    dangTai.value = false
  }
}
watch(mo, v => { if (v) void nap() }, { immediate: true })

const dong = computed(() => bang.value?.dong ?? [])
const COT: Cot<DongLech>[] = [
  { khoa: 'ma_thua', nhan: 'Tờ / thửa', giaTri: d => `${d.to}/${d.thua}` },
  { khoa: 'sheet', nhan: 'Sheet', loc: 'chon' },
  { khoa: 'chu_hien', nhan: 'Thông tin chủ hiện tại', lop: 'whitespace-normal' },
  { khoa: 'ten_don', nhan: 'Tên trên đơn', lop: 'whitespace-normal' },
  { khoa: 'nhan_kieu', nhan: 'Kiểu lệch', loc: 'chon', goiY: 'Khác cách viết: gõ thiếu / sai dấu, cùng một người. Tên này chứa tên kia: '
    + 'đứng tên chung (vợ chồng). Nhiều đơn cùng thửa: các đơn khác tên khai cùng thửa — chọn một.' },
  { khoa: 'ma_don', nhan: 'Đơn', giaTri: d => `${d.ma_don} ${nhanNgay(d.ngay)}`, lop: 'whitespace-normal' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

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
  hoiDung([d.id], `Thửa ${d.to}/${d.thua}: Thông tin chủ "${d.chu_hien}" → "${d.ten_don}"?`)
}
function giuMot(d: DongLech) {
  hoiGiu([d.id], `Thửa ${d.to}/${d.thua}: giữ "${d.chu_hien}", không dùng "${d.ten_don}" — dòng không hiện lại tới khi một trong hai tên đổi.`)
}
const ghi = useHanhDong(async () => {
  const h = hoi.value
  if (!h) return
  try {
    if (h.kieu === 'dung') {
      const r = await nguon.value.dungTenDon(h.ids)
      thongBao(`Đã ghi tên trên đơn cho ${r.so_thua} thửa${r.bo_qua ? ` (${r.bo_qua} dòng đã đổi từ lúc mở bảng — bỏ qua)` : ''}`, 'success')
    } else {
      const r = await nguon.value.giuNguyen(h.ids)
      thongBao(`Đã giữ nguyên ${r.so_dong} dòng`, 'success')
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
  <UModal v-model:open="mo" title="Đối chiếu chủ" :ui="{ content: 'max-w-6xl w-[96vw]' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <p class="text-sm text-[var(--gtdd-chu-phu)]">
          Thửa của đơn đã lưu có Thông tin chủ trong danh sách phân loại khác họ tên trên đơn (không tính hoa / thường, chỗ đặt dấu thanh,
          chữ Ông / Bà; ô trống đã tự điền khi lưu đơn). Thông tin chủ ghi <b>người đang sử dụng</b> — người khai đơn — nên tên trên
          đơn là tên cần dùng. <b>Dùng tên trên đơn</b> ghi qua nhật ký quy chủ như quy chủ trên Bản đồ;
          <b>Giữ nguyên</b> ẩn dòng tới khi một trong hai tên đổi.
          <template v-if="bang?.da_giu"> Đã giữ nguyên {{ bang.da_giu }} dòng.</template>
        </p>
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
        <div v-if="dong.length" class="flex flex-wrap items-center gap-2">
          <UButton :label="`Dùng tên trên đơn cho ${chon.length} dòng chọn`" :icon="bieuTuong('done_all')" color="primary" size="sm"
                   :disabled="!chon.length || !!trung.length" @click="hoiDung(chon, `Ghi tên trên đơn cho ${chon.length} dòng đã chọn?`)" />
          <UButton :label="`Giữ nguyên ${chon.length} dòng chọn`" color="neutral" variant="outline" size="sm" :disabled="!chon.length"
                   @click="hoiGiu(chon, `Giữ nguyên Thông tin chủ cho ${chon.length} dòng đã chọn?`)" />
          <UButton v-if="apMotLan.length" :label="`Dùng tên trên đơn cho mọi thửa một đơn (${apMotLan.length})`" color="neutral"
                   variant="outline" size="sm"
                   @click="hoiDung(apMotLan, `Ghi tên trên đơn (người đang sử dụng) cho ${apMotLan.length} thửa chỉ có một đơn — khác cách viết, `
                     + `chứa nhau và khác người?${soNhieuDon ? ` ${soNhieuDon} dòng nhiều đơn cùng thửa để lại, chọn tay.` : ''}`)" />
          <span v-if="trung.length" class="text-xs text-error">Thửa {{ trung.join(', ') }} đang chọn hai tên khác nhau — bỏ chọn bớt một.</span>
        </div>
        <BangDuLieu v-if="dong.length || dangTai" v-model:chon="chon" :cot="COT" :dong="dong" khoa-dong="id" :dang-tai="dangTai" cao="60vh"
                    ten-csv="doi_chieu_chu" :nhan-dong="d => `thửa ${d.to}/${d.thua}, ${d.ten_don}`" nhan-chon="Chọn">
          <template #o-ten_don="{ dong: d }">
            <span>{{ d.ten_don }}</span>
            <span v-if="d.ten_khac.length" class="block text-xs text-[var(--gtdd-chu-phu)]">Đơn khác: {{ d.ten_khac.join(', ') }}</span>
          </template>
          <template #o-ma_don="{ dong: d }">
            <code class="text-xs">{{ d.ma_don }}</code> <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ nhanNgay(d.ngay) }}</span>
          </template>
          <template #o-thao_tac="{ dong: d }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Dùng tên trên đơn" color="neutral" variant="outline" size="xs" :aria-label="`Dùng tên trên đơn cho thửa ${d.to}/${d.thua}`"
                       @click="dungMot(d)" />
              <UButton label="Giữ nguyên" color="neutral" variant="ghost" size="xs" :aria-label="`Giữ nguyên thửa ${d.to}/${d.thua}`" @click="giuMot(d)" />
            </div>
          </template>
        </BangDuLieu>
        <UEmpty v-else-if="bang && !loi" :icon="bieuTuong('check_circle')" title="Không có thửa nào khác tên"
                description="Họ tên trên mọi đơn đã lưu khớp Thông tin chủ trong danh sách phân loại (hoặc đã giữ nguyên)." />
      </div>

      <UModal v-model:open="moHoi" :title="hoi?.kieu === 'giu' ? 'Giữ nguyên Thông tin chủ' : 'Dùng tên trên đơn'" :ui="{ content: 'max-w-md' }">
        <template #body>
          <div v-if="hoi" class="flex flex-col gap-2 text-sm">
            <p>{{ hoi.cau }}</p>
            <p v-if="hoi.kieu === 'dung'" class="text-xs text-[var(--gtdd-chu-phu)]">{{ nguon.cauGhi }}</p>
            <UAlert v-if="loiHoi" color="error" variant="subtle" :description="loiHoi" />
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton :label="hoi?.kieu === 'giu' ? 'Giữ nguyên' : 'Dùng tên trên đơn'" color="primary" class="flex-1 justify-center"
                     :loading="ghi.dang.value" @click="ghi.chay()" />
            <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHoi = false" />
          </div>
        </template>
      </UModal>
    </template>
  </UModal>
</template>
