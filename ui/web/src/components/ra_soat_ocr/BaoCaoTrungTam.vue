<script setup lang="ts">
// Hộp "Báo cáo Bước 5" của trang Rà soát OCR khi Nơi làm = Máy chủ trung tâm (15/11/2026): xuất báo cáo của phiên + bảng đang mở (việc
// do máy chủ làm — bao-cao-tt.ts), tải về, đánh dấu / bỏ đánh dấu đã bàn giao. Nhãn dùng chung với form Bước 5 của trang Chạy bước OCR
// (chay_buoc/bao-cao.ts). Khác bản trên máy: không "Xuất kèm hồ sơ GCN/GT", không gom nhiều thôn — mỗi lần một phiên.
// 16/11/2026: số hồ sơ đã bàn giao / chờ bàn giao của bảng, cảnh báo hồ sơ sửa sau bàn giao (như thẻ Tiến độ rà soát của Bước 5 trên
// máy) và bảng "Hồ sơ của bảng" — từng hồ sơ đang ở tình trạng nào, bàn giao trong báo cáo nào.
// 16/11/2026: phiên đơn ĐKĐĐ (ddk_<thôn>) → ô Kèm Thông báo kết quả đăng ký đất đai (+ số bắt đầu, ngày) như Bước 5 trên máy; báo cáo
// có thông báo thì thêm nút tải file Word đó.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { CHE_DO_XUAT, HELP_CHE_DO_XUAT, HELP_PHAM_VI, ngayVn, NHAN_PHAM_VI, PHAM_VI } from '../chay_buoc/bao-cao'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import { banGiaoPhien, boDanhDau, cauDongHoSo, cauSuaSauBanGiao, cauViec, choViec, dangMo, danhDau, dsBaoCao, gioMay, MAU_TINH_TRANG, ngayBanGiao,
  NHAN_TINH_TRANG, soBanGiao, taiThongBao, taiVe, viecDangMo, xuat, type BanGiaoPhien, type BaoCaoTt, type HoSoBg, type SoBanGiao, type ViecTt } from './bao-cao-tt'

const props = defineProps<{ diaBanId: number; phienId: number; phien: string; bang: string; chuaKiem: number }>()
const mo = defineModel<boolean>('open', { required: true })

const tach = ref(false)
const phamVi = ref('chua-ban-giao')
const cheDoXuat = computed({ get: () => CHE_DO_XUAT[tach.value ? 1 : 0]!, set: (x: string) => { tach.value = x.startsWith('Tách') } })
const coDdk = computed(() => props.phien.startsWith('ddk_'))
const kemTb = ref(false)
const soTb = ref<number | null>(null)
const ngayTb = ref('')
const ds = ref<BaoCaoTt[]>([])
const so = ref<SoBanGiao | null>(null)
const bg = ref<BanGiaoPhien | null>(null)            // hồ sơ của bảng đối chiếu với sổ bàn giao
const moHoSo = ref(false)
const dangTai = ref(false)
const loi = ref('')
const viec = ref<ViecTt | null>(null)
const loiViec = ref('')

// mỗi lần mở hộp / đổi phiên là một "lượt": phản hồi và việc đang theo dõi của lượt trước không ghi vào lượt sau
let luot = 0
async function nap() {
  const l = luot
  dangTai.value = true
  try {
    const [bc, s, b] = await Promise.all([dsBaoCao(props.phienId), soBanGiao(props.diaBanId), banGiaoPhien(props.phienId, props.bang)])
    if (l !== luot) return
    ds.value = bc
    so.value = s
    bg.value = b
    loi.value = ''
  } catch (e) {
    if (l === luot) loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách báo cáo.'
  } finally {
    if (l === luot) dangTai.value = false
  }
}
async function theoDoi(v: ViecTt) {
  const l = luot
  viec.value = v
  loiViec.value = ''
  try {
    const cuoi = await choViec(v, { capNhat: x => { if (l === luot) viec.value = x }, conTheoDoi: () => l === luot && mo.value })
    if (!cuoi || l !== luot) return
    viec.value = null
    if (cuoi.trang_thai === 'xong') thongBao(`Đã xuất ${String(cuoi.ket_qua?.ten ?? 'báo cáo')}`, 'success')
    else loiViec.value = cuoi.trang_thai === 'huy' ? 'Việc xuất báo cáo đã bị hủy.' : (cuoi.loi || 'Máy chủ không xuất được báo cáo — thử lại.')
    await nap()
  } catch (e) {
    if (l !== luot) return
    viec.value = null
    loiViec.value = e instanceof LoiApi ? e.loi : 'Không hỏi được máy chủ về việc xuất báo cáo.'
  }
}
watch(() => [mo.value, props.phienId, props.bang], async ([dang]) => {
  luot++
  viec.value = null
  loiViec.value = ''
  if (!dang) return
  const l = luot
  ds.value = []
  bg.value = null
  void nap()
  const v = await viecDangMo(props.diaBanId, props.phienId).catch(() => null)      // người khác vừa bấm xuất, hay mình đóng hộp giữa chừng
  if (v && l === luot) void theoDoi(v)
}, { immediate: true })

const bamXuat = useHanhDong(async () => {
  loiViec.value = ''
  const tb = coDdk.value && kemTb.value ? { thong_bao: true, tb_so_dau: soTb.value || null, tb_ngay: ngayTb.value || null } : {}
  void theoDoi(await xuat(props.phienId, { bang: props.bang, tach_chua_dat: tach.value, pham_vi: phamVi.value, ...tb }))
})
const dangXuat = computed(() => bamXuat.dang.value || dangMo(viec.value))

const dangTaiVe = ref<string | null>(null)
const tai = useHanhDong(async (bc: BaoCaoTt, tb = false) => {
  dangTaiVe.value = `${bc.id}${tb ? 'tb' : ''}`
  try {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await (tb ? taiThongBao(bc.id) : taiVe(bc.id)))
    a.download = tb ? bc.thong_bao?.ten || 'ThongBao_KetQua.docx' : bc.ten
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  } finally {
    dangTaiVe.value = null
  }
})

const COT: Cot<BaoCaoTt>[] = [
  { khoa: 'ten', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: 'Xuất lúc', giaTri: b => gioMay(b.tao_luc) },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'ban_giao', nhan: 'Bàn giao', giaTri: b => b.ban_giao?.ngay ?? '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

const COT_HS: Cot<HoSoBg>[] = [
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'so_dong', nhan: 'Dòng', giaTri: cauDongHoSo },
  { khoa: 'tinh_trang', nhan: 'Bàn giao', loc: 'chon', giaTri: h => NHAN_TINH_TRANG[h.tinh_trang] },
  { khoa: 'ngay', nhan: 'Ngày bàn giao', giaTri: ngayBanGiao },
  { khoa: 'bao_cao', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'ghi_chu', nhan: 'Ghi chú', lop: 'whitespace-normal' },
]
const nghin = (n: number) => n.toLocaleString('vi-VN')

// hộp Đánh dấu đã bàn giao / Bỏ đánh dấu (như form Bước 5 trên máy)
const hop = ref<{ kieu: 'danh' | 'bo'; bc: BaoCaoTt } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: (x: boolean) => { if (!x) hop.value = null } })
const ngayBg = ref('')
const ghiChuBg = ref('')
const loiHop = ref('')
function moDanhDau(bc: BaoCaoTt) {
  hop.value = { kieu: 'danh', bc }
  ngayBg.value = bc.ban_giao?.ngay || new Date().toLocaleDateString('sv')    // YYYY-MM-DD theo giờ máy
  ghiChuBg.value = bc.ban_giao?.ghi_chu ?? ''
  loiHop.value = ''
}
function moBo(bc: BaoCaoTt) {
  hop.value = { kieu: 'bo', bc }
  loiHop.value = ''
}
const ghiHop = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  try {
    if (h.kieu === 'danh') {
      const r = await danhDau(h.bc.id, ngayBg.value || null, ghiChuBg.value)
      thongBao(`Đã đánh dấu bàn giao ${r.so_ho_so} hồ sơ — lần xuất sau không có lại các hồ sơ này`, 'success')
    } else {
      const r = await boDanhDau(h.bc.id)
      thongBao(`Đã bỏ đánh dấu bàn giao ${r.so_ho_so} hồ sơ — lần xuất sau có lại các hồ sơ này`)
    }
    hop.value = null
  } catch (e) {
    if (e instanceof LoiApi) {
      loiHop.value = e.loi
      return
    }
    throw e
  }
  await nap()
})
</script>

<template>
  <UModal v-model:open="mo" :title="`Báo cáo Bước 5 — ${phien}`" :description="bang" :ui="{ content: 'max-w-5xl' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <div class="grid items-end gap-3 md:grid-cols-[1fr_1fr_auto]">
          <OTruong nhan="Chế độ xuất" :goi-y="HELP_CHE_DO_XUAT">
            <USelect v-model="cheDoXuat" :items="CHE_DO_XUAT" class="w-full" />
          </OTruong>
          <OTruong nhan="Phạm vi" :goi-y="HELP_PHAM_VI">
            <USelect v-model="phamVi" :items="PHAM_VI" class="w-full" />
          </OTruong>
          <UButton label="Xuất báo cáo" :icon="bieuTuong('description')" color="primary" :loading="dangXuat" @click="bamXuat.chay()" />
        </div>
        <template v-if="coDdk">
          <UCheckbox v-model="kemTb" label="Kèm Thông báo kết quả đăng ký đất đai"
                     description="Mỗi hồ sơ đơn ĐKĐĐ trong báo cáo một thông báo, gộp một file Word để in; số tự đánh, không cấp trùng, hồ sơ đã có số giữ số cũ." />
          <div v-if="kemTb" class="grid gap-3 md:grid-cols-2">
            <OTruong nhan="Số thông báo bắt đầu" goi-y="Để trống: tiếp sau số lớn nhất đã cấp trong năm. Số đã cấp thì bỏ qua, không cấp trùng.">
              <UInputNumber v-model="soTb" :min="1" placeholder="Tự động" class="w-full" />
            </OTruong>
            <OTruong nhan="Ngày thông báo" goi-y="Để trống: hôm nay"><UInput v-model="ngayTb" type="date" class="w-full" /></OTruong>
          </div>
        </template>
        <UAlert v-if="chuaKiem && !tach" color="warning" variant="subtle"
                :description="`Còn ${chuaKiem.toLocaleString('vi-VN')} dòng chưa kiểm — chế độ Chỉ xuất khi mọi dòng đạt chuẩn sẽ dừng, không tạo file. Rà soát tiếp, hoặc chọn chế độ Tách.`" />
        <div v-if="bg" class="flex flex-wrap gap-2">
          <Metric nhan="Hồ sơ chưa kiểm hết" :gia-tri="`${nghin(bg.tong.ho_so_chua_kiem_het)} / ${nghin(bg.tong.ho_so)}`" />
          <Metric nhan="Đã bàn giao" :gia-tri="nghin(bg.tong.da_ban_giao)" goi-y="Hồ sơ có trong sổ bàn giao — không xuất lại (trừ Phạm vi Tất cả)" />
          <Metric nhan="Chờ bàn giao" :gia-tri="nghin(bg.tong.cho_ban_giao)" goi-y="Hồ sơ có dòng Đã kiểm, chưa bàn giao — lần xuất tới có các hồ sơ này" />
        </div>
        <UAlert v-if="bg?.tong.sua_sau_ban_giao && phamVi !== 'sua-sau-ban-giao'" color="warning" variant="subtle" :description="cauSuaSauBanGiao(bg.tong)" />
        <UAlert v-if="viec && dangMo(viec)" color="info" variant="subtle" :icon="bieuTuong('hourglass_top')" :description="cauViec(viec)" />
        <UAlert v-if="loiViec" color="error" variant="subtle" :description="loiViec" class="whitespace-pre-line" />
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />

        <p class="text-sm font-medium">Báo cáo đã xuất</p>
        <BangDuLieu :cot="COT" :dong="ds" khoa-dong="id" :nhan-dong="b => b.ten" :dang-tai="dangTai" :co-trang="0" khong-tim
                    trong="Phiên này chưa xuất báo cáo nào trên máy chủ">
          <template #o-ten="{ dong }">
            <span>{{ dong.ten }}</span>
            <UBadge v-if="NHAN_PHAM_VI[dong.pham_vi ?? '']" :label="NHAN_PHAM_VI[dong.pham_vi ?? '']" color="neutral" variant="subtle" size="sm" class="ml-1.5" />
            <UBadge v-if="dong.dat_kiem_cong_thuc === false" label="chưa đạt kiểm công thức" color="warning" variant="subtle" size="sm" class="ml-1.5" />
          </template>
          <template #o-ban_giao="{ dong }">
            <span v-if="dong.ban_giao" class="text-[var(--ui-success)]">
              Đã bàn giao {{ ngayVn(dong.ban_giao.ngay) }}<span v-if="dong.ban_giao.ghi_chu" class="text-[var(--gtdd-chu-phu)]"> · {{ dong.ban_giao.ghi_chu }}</span>
            </span>
            <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa bàn giao</span>
          </template>
          <template #o-thao_tac="{ dong }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Tải về" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === `${dong.id}`"
                       :aria-label="`Tải về ${dong.ten}`" @click="tai.chay(dong)" />
              <UButton v-if="dong.thong_bao" label="Thông báo" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs"
                       :loading="dangTaiVe === `${dong.id}tb`" :aria-label="`Tải Thông báo kết quả của ${dong.ten}`" @click="tai.chay(dong, true)" />
              <UButton v-if="!dong.ban_giao" label="Đánh dấu đã bàn giao" :icon="bieuTuong('check_circle')" color="neutral" variant="outline" size="xs"
                       :disabled="!dong.so_ho_so" :aria-label="`Đánh dấu đã bàn giao ${dong.ten}`" @click="moDanhDau(dong)" />
              <template v-else>
                <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="xs" :aria-label="`Sửa ngày bàn giao ${dong.ten}`"
                         @click="moDanhDau(dong)" />
                <UButton label="Bỏ đánh dấu" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ đánh dấu bàn giao ${dong.ten}`" @click="moBo(dong)" />
              </template>
            </div>
          </template>
        </BangDuLieu>
        <p v-if="so" class="text-sm text-[var(--gtdd-chu-phu)]">
          Sổ bàn giao của địa bàn: {{ so.so_ho_so.toLocaleString('vi-VN') }} hồ sơ đã bàn giao trong {{ so.bao_cao.length }} báo cáo.
        </p>

        <template v-if="bg && bg.ho_so.length">
          <div class="flex items-center justify-between gap-2">
            <p class="text-sm font-medium">Hồ sơ của bảng</p>
            <UButton :label="moHoSo ? 'Ẩn danh sách' : `Xem ${nghin(bg.ho_so.length)} hồ sơ`" :icon="bieuTuong('mo_rong')" :ui="{ leadingIcon: moHoSo ? 'rotate-180' : '' }"
                     color="neutral" variant="ghost" size="xs" @click="moHoSo = !moHoSo" />
          </div>
          <BangDuLieu v-if="moHoSo" :cot="COT_HS" :dong="bg.ho_so" khoa-dong="ma" :nhan-dong="h => h.ma" :co-trang="20" :cao="360"
                      ten-csv="ho_so_ban_giao" trong="Bảng chưa có hồ sơ nào">
            <template #o-tinh_trang="{ dong }">
              <UBadge :label="NHAN_TINH_TRANG[dong.tinh_trang]" :color="MAU_TINH_TRANG[dong.tinh_trang]" variant="subtle" size="sm" />
            </template>
          </BangDuLieu>
        </template>

        <UModal v-model:open="moHop" :title="hop?.kieu === 'bo' ? 'Bỏ đánh dấu bàn giao?' : 'Đánh dấu đã bàn giao'" :ui="{ content: 'max-w-md' }">
          <template #body>
            <div v-if="hop" class="flex flex-col gap-3">
              <p class="text-sm">
                <strong>{{ hop.bc.ten }}</strong> — {{ hop.bc.so_ho_so }} hồ sơ.
                <template v-if="hop.kieu === 'danh'">Các hồ sơ này vào sổ bàn giao; lần xuất Bước 5 sau không có lại chúng.</template>
                <template v-else>Các hồ sơ này ra khỏi sổ bàn giao; lần xuất Bước 5 sau có lại chúng.</template>
              </p>
              <template v-if="hop.kieu === 'danh'">
                <UFormField label="Ngày bàn giao"><UInput v-model="ngayBg" type="date" class="w-full" /></UFormField>
                <UFormField label="Ghi chú" help="Ví dụ người nhận, nơi nhận (không bắt buộc).">
                  <UInput v-model="ghiChuBg" maxlength="300" placeholder="VPĐK" class="w-full" />
                </UFormField>
              </template>
              <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
            </div>
          </template>
          <template #footer>
            <div class="flex w-full gap-2">
              <UButton :label="hop?.kieu === 'bo' ? 'Bỏ đánh dấu' : 'Đánh dấu đã bàn giao'" :color="hop?.kieu === 'bo' ? 'error' : 'primary'"
                       class="flex-1 justify-center" :loading="ghiHop.dang.value" @click="ghiHop.chay()" />
              <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHop = false" />
            </div>
          </template>
        </UModal>
      </div>
    </template>
  </UModal>
</template>
