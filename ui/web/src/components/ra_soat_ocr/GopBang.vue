<script setup lang="ts">
// Màn hình So sánh / Gộp bảng trả về (trang Rà soát OCR, chế độ máy — 13/11/2026): chọn các bảng rà soát đồng nghiệp gửi về → chọn xong
// là nạp và so luôn (không có bước bấm Nạp / So sánh — người dùng 13/11: "đã chọn file rồi thì không cần ấn nạp bảng nữa", "button so
// sánh hiện tại chẳng có tác dụng gì"). Máy chủ so ba chiều (bản gốc lúc chia · bảng chính hiện tại · từng bảng trả về); bảng không có
// dấu chia (đồng nghiệp sửa thẳng bản chép cả phiên) so thẳng với bảng chính hiện tại, đổi cột So với sang bản sao lưu lúc chép thì so
// ba chiều — đổi là so lại ngay.
// Kết quả chia ba tab có số đếm: Ô khác nhau (lọc Tất cả / Xung đột / Tự gộp; ô xung đột phải bấm chọn giá trị) · Dòng thêm · Dòng xóa.
// Mỗi bảng cuộn trong khung của nó (tiêu đề dính) và chia trang 50 dòng — nhiều dòng không đẩy nút Ghi ra khỏi màn hình. Ghi một lần vào
// bảng chính (máy chủ sao lưu trước). Máy chủ: /api/ra-soat/chia-gop/nap · so-sanh · ghi.
// 16/11/2026: bảng ở máy chủ trung tâm (`nguon.trenTrungTam`, chia-gop-nguon.ts) dùng nguyên màn hình này; lúc ghi máy chủ kiểm từng ô,
// ô người khác vừa sửa trong lúc gộp thì giữ của họ và hiện ở khối cảnh báo sau khi ghi.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { baoLoi, thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import type { TepChon } from '../../api/tai-len'
import Uploader from '../chung/Uploader.vue'
import { CHUA_SO_SANH, nguonChiaGopMay, type NguonChiaGop } from './chia-gop-nguon'
import { CHINH, chonCua, conThieu, datHetThem, datHetXoa, GOC, layHetTheo, locO, tabDau, themKhong, thieuTheoTab, tomTatGhi, type BanNap, type Chon,
  type DongThem, type DongXoa, type KetQuaNap, type KetQuaSo, type LocO, type OGop, type TabGop } from './chia-gop'

const props = withDefaults(defineProps<{ phien: string; bang: string; nguon?: NguonChiaGop }>(), { nguon: () => nguonChiaGopMay })
const emit = defineEmits<{ xong: [] }>()
const mo = defineModel<boolean>('open', { required: true })

const nap = ref<KetQuaNap | null>(null)
const gocChon = ref<Record<string, string>>({})
const kq = ref<KetQuaSo | null>(null)
const chon = ref<Chon>({})
const tab = ref<TabGop>('o')
const loc = ref<LocO>('tat_ca')
const hoiGhi = ref(false)
const canhBaoGhi = ref<string[]>([])

function datLai() {
  nap.value = null
  gocChon.value = {}
  kq.value = null
  chon.value = {}
  hoiGhi.value = false
  canhBaoGhi.value = []
}
watch(mo, v => { if (v) datLai() })

const guiBang = (ds: TepChon[], tienDo: (da: number, tong: number) => void) => props.nguon.nap(props.phien, props.bang, ds, tienDo)

function daNap(ketQua: unknown[]) {
  const r = ketQua[ketQua.length - 1] as KetQuaNap | undefined
  if (!r) return
  nap.value = r
  canhBaoGhi.value = []
  // bảng không có dấu chia (đồng nghiệp sửa thẳng bản chép): so thẳng với bảng chính trước, muốn so ba chiều thì đổi ở cột So với
  gocChon.value = Object.fromEntries(r.ban.flatMap((b, i) => (b.can_goc && r.ung_vien.some(u => u.khoa === CHINH) ? [[String(i), CHINH]] : [])))
  kq.value = null
  chon.value = {}
  void soSanh.chay()
}

const soSanh = useHanhDong(async () => {
  if (!nap.value) return
  const r = await props.nguon.soSanh(nap.value.token, gocChon.value)
  kq.value = r
  chon.value = {}
  tab.value = tabDau(r, {})
  loc.value = r.thong_ke.xung_dot > 0 ? 'xung_dot' : 'tat_ca'
})
function doiGoc(viTri: number, khoa: string) {
  gocChon.value = { ...gocChon.value, [String(viTri)]: khoa }
  void soSanh.chay()
}

const thieu = computed(() => (kq.value ? conThieu(kq.value, chon.value) : 0))
const thieuTab = computed(() => (kq.value ? thieuTheoTab(kq.value, chon.value) : { o: 0, them: 0, xoa: 0 }))
const tomTat = computed(() => (kq.value ? tomTatGhi(kq.value, chon.value) : { o: 0, them: 0, xoa: 0 }))
const coViec = computed(() => tomTat.value.o + tomTat.value.them + tomTat.value.xoa > 0)
const oHien = computed<OGop[]>(() => (kq.value ? locO(kq.value.o, loc.value) : []))

// nhãn số ở tab: số mục; còn chỗ chưa chọn thì nhãn đỏ ghi rõ còn mấy chỗ
function nhanSo(t: TabGop, so: number) {
  const con = thieuTab.value[t]
  return con ? { label: `${so} · còn ${con} chưa chọn`, color: 'error' as const, variant: 'solid' as const }
    : { label: String(so), color: 'neutral' as const, variant: 'subtle' as const }
}
const TABS = computed(() => (kq.value ? [
  { label: 'Ô khác nhau', value: 'o' as const, icon: bieuTuong('compare_arrows'), badge: nhanSo('o', kq.value.o.length) },
  { label: 'Dòng thêm', value: 'them' as const, icon: bieuTuong('add'), badge: nhanSo('them', kq.value.them.length) },
  { label: 'Dòng xóa', value: 'xoa' as const, icon: bieuTuong('delete'), badge: nhanSo('xoa', kq.value.xoa.length) },
] : []))
const LOC = computed(() => (kq.value ? [
  { label: `Tất cả ${kq.value.o.length}`, value: 'tat_ca' as const },
  { label: `Xung đột ${kq.value.thong_ke.xung_dot}`, value: 'xung_dot' as const },
  { label: `Tự gộp ${kq.value.thong_ke.tu_gop}`, value: 'tu_gop' as const },
] : []))
function toiChoThieu() {
  if (!kq.value) return
  tab.value = thieuTab.value.o ? 'o' : 'xoa'
  if (tab.value === 'o') loc.value = 'xung_dot'
}

const ghi = useHanhDong(async () => {
  if (!kq.value || thieu.value) return
  let r: { thong_bao: string; canh_bao: string[] }
  try {
    r = await props.nguon.ghi(kq.value.token, chon.value)
  } catch (e) {
    // máy chủ trung tâm vừa khởi động lại: các bảng đã nạp vẫn còn, chỉ mất kết quả so — so lại, giữ lựa chọn của mục còn nguyên
    if (!(e instanceof LoiApi) || e.ma !== CHUA_SO_SANH || !nap.value) throw e
    const moi = await props.nguon.soSanh(nap.value.token, gocChon.value)
    const con = new Set([...moi.o, ...moi.xoa, ...moi.them].map(x => x.khoa))
    chon.value = Object.fromEntries(Object.entries(chon.value).filter(([k]) => con.has(k)))
    kq.value = moi
    hoiGhi.value = false
    thongBao('Máy chủ vừa khởi động lại nên đã so sánh lại — xem lại rồi bấm Ghi vào bảng chính lần nữa.', 'warning', 10)
    return
  }
  hoiGhi.value = false
  thongBao(r.thong_bao, 'success', 8)
  emit('xong')
  if (r.canh_bao.length) {                                // có dòng không xóa được: ở lại cho người dùng đọc
    canhBaoGhi.value = r.canh_bao
    nap.value = null
    kq.value = null
  } else mo.value = false
})

function chonO(o: OGop, nguon: string) {
  chon.value = { ...chon.value, [o.khoa]: nguon }
}
function chonXoa(x: DongXoa, v: 'xoa' | 'giu') {
  chon.value = { ...chon.value, [x.khoa]: v }
}
function datThem(t: DongThem, v: boolean) {
  chon.value = { ...chon.value, [t.khoa]: v }
}
const menuLayHet = computed(() => [[
  { label: 'Giữ bảng chính', onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, CHINH) } },
  ...(kq.value?.so_thang ? [] : [{ label: 'Về bản gốc', onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, GOC) } }]),
  ...(kq.value?.nguon ?? []).map(n => ({ label: `Theo ${n.nhan}`, onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, n.ma) } })),
]])

// Cột có nút chọn (So với, Thêm, Xử lý) không sắp: bấm chọn không làm dòng nhảy chỗ. Cột Loại sắp theo loại ô (Tự gộp / Xung đột),
// không theo việc đã chọn hay chưa.
const COT_BAN: Cot<BanNap>[] = [
  { khoa: 'ten_tep', nhan: 'File' },
  { khoa: 'nguoi', nhan: 'Phần' },
  { khoa: 'so_dong', nhan: 'Số dòng', so: true },
  { khoa: 'goc', nhan: 'So với', khongSap: true },
]
const cotO = computed<Cot<OGop>[]>(() => [
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'id', nhan: 'ID dòng' },
  { khoa: 'cot', nhan: 'Cột' },
  { khoa: 'loai', nhan: 'Loại', giaTri: o => (o.loai === 'tu_gop' ? 'Tự gộp' : 'Xung đột') },
  ...(kq.value?.so_thang ? [] : [{ khoa: GOC, nhan: 'Bản gốc' }]),      // so thẳng hai bảng: bản gốc chính là bảng chính, không hiện hai lần
  { khoa: CHINH, nhan: 'Bảng chính' },
  ...(kq.value?.nguon ?? []).map((n): Cot<OGop> => ({ khoa: n.ma, nhan: n.nhan, giaTri: o => o.ban[n.ma] })),
])
const COT_THEM: Cot<DongThem>[] = [
  { khoa: 'nguoi', nhan: 'Thêm ở bảng' },
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'trang_thai', nhan: 'Trạng thái' },
  { khoa: 'o', nhan: 'Nội dung dòng', lop: 'whitespace-normal', giaTri: t => t.o.map(([c, v]) => `${c}: ${v}`).join(' · ') },
  { khoa: 'them', nhan: 'Thêm', khongSap: true },
]
const COT_XOA: Cot<DongXoa>[] = [
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'id', nhan: 'ID dòng' },
  { khoa: 'ten', nhan: 'Họ và tên' },
  { khoa: 'nguoi', nhan: 'Xóa ở bảng', giaTri: x => x.nguoi.join(', ') },
  { khoa: 'ghi_chu', nhan: 'Lưu ý', lop: 'whitespace-normal', giaTri: x => x.ly_do || (x.chinh_da_sua ? 'Bảng chính đã sửa dòng này sau khi chia' : '') },
  { khoa: 'chon', nhan: 'Xử lý', khongSap: true },
]
const chu = (v: string) => (v === '' ? '(trống)' : v)
// bảng kết quả cuộn trong khung: trừ đầu hộp, khối bảng trả về, hàng tab, thanh lọc, hàng chia trang và chân hộp
const CAO = 'max(220px, calc(100dvh - 490px))'
</script>

<template>
  <UModal v-model:open="mo" fullscreen :title="`So sánh / Gộp bảng trả về — ${bang} · phiên ${phien}`">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-for="(c, i) in canhBaoGhi" :key="`g${i}`" color="warning" variant="subtle" :description="c" />

        <!-- chưa nạp bảng nào: một nút chọn file, chọn xong là nạp và so luôn -->
        <UEmpty v-if="!nap" :icon="bieuTuong('compare_arrows')" title="Chọn bảng rà soát đồng nghiệp gửi về"
                description="Chọn được nhiều file .xlsx. Chọn xong máy so ngay với bảng chính; chỉ ghi khi bạn bấm Ghi vào bảng chính." variant="naked"
                class="py-16">
          <template #actions>
            <Uploader :gui="guiBang" accept=".xlsx" kieu="mot_nut" chinh nhan-nut="Chọn bảng trả về" cau-dang="Đang nạp {n} bảng…" @xong="daNap"
                      @loi="(e: LoiApi) => baoLoi(e)" />
          </template>
        </UEmpty>

        <template v-else>
          <!-- bảng đã nạp -->
          <div class="flex flex-col gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-medium">Bảng trả về</span>
              <UBadge :label="String(nap.ban.length)" color="neutral" variant="subtle" size="sm" />
              <span class="flex-1" />
              <UTooltip text="So lại với bảng chính vừa đọc từ đĩa (khi bảng chính vừa được sửa ở nơi khác)">
                <UButton label="So sánh lại" :icon="bieuTuong('autorenew')" color="neutral" variant="ghost" size="sm" :loading="soSanh.dang.value"
                         @click="soSanh.chay()" />
              </UTooltip>
              <Uploader :gui="guiBang" accept=".xlsx" kieu="mot_nut" nhan-nut="Chọn bảng khác" cau-dang="Đang nạp {n} bảng…" @xong="daNap"
                        @loi="(e: LoiApi) => baoLoi(e)" />
            </div>
            <BangDuLieu :cot="COT_BAN" :dong="nap.ban" :cao="168" :co-trang="0" khong-tim>
              <template #o-ten_tep="{ dong }"><span class="font-medium">{{ dong.ten_tep }}</span></template>
              <template #o-nguoi="{ dong }">
                <span>{{ dong.nguoi || '—' }}</span>
                <UBadge v-if="dong.da_gop" :label="`đã gộp ${dong.da_gop}`" color="warning" variant="subtle" size="sm" class="ml-2" />
              </template>
              <template #o-goc="{ dong, viTri }">
                <USelect v-if="dong.can_goc" :model-value="gocChon[String(viTri)]" :items="nap.ung_vien" value-key="khoa" label-key="nhan"
                         placeholder="Chọn bản để so" size="xs" class="w-80" :disabled="soSanh.dang.value" :aria-label="`So ${dong.ten_tep} với`"
                         @update:model-value="(v: string) => doiGoc(viTri, v)" />
                <span v-else class="text-[var(--gtdd-chu-phu)]">Bảng lúc chia</span>
              </template>
            </BangDuLieu>
            <UAlert v-for="b in nap.bo_qua" :key="b.ten" color="warning" variant="subtle" :description="`Không nạp ${b.ten}: ${b.ly_do}`" />
          </div>

          <div v-if="!kq && soSanh.dang.value" class="flex flex-col gap-2 py-6">
            <span class="text-sm text-[var(--gtdd-chu-phu)]">Đang so sánh với bảng chính…</span>
            <UProgress size="sm" />
          </div>

          <!-- kết quả so sánh: ba tab -->
          <template v-if="kq">
            <UAlert v-for="(c, i) in kq.canh_bao" :key="`c${i}`" color="warning" variant="subtle" :description="c" />
            <UTabs v-model="tab" :items="TABS" :content="false" variant="link" class="w-full" />

            <div v-show="tab === 'o'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <UTabs v-model="loc" :items="LOC" :content="false" variant="pill" size="xs" aria-label="Lọc ô theo loại" />
                <span class="flex-1" />
                <UDropdownMenu :items="menuLayHet" :disabled="!kq.thong_ke.xung_dot">
                  <UButton label="Ô xung đột: lấy hết…" color="neutral" variant="outline" size="sm" :disabled="!kq.thong_ke.xung_dot"
                           :trailing-icon="bieuTuong('keyboard_arrow_down')" />
                </UDropdownMenu>
              </div>
              <BangDuLieu :cot="cotO" :dong="oHien" khoa-dong="khoa" :cao="CAO" :dang-tai="soSanh.dang.value">
                <template #o-loai="{ dong }">
                  <UBadge v-if="dong.loai === 'tu_gop'" label="Tự gộp" color="success" variant="subtle" size="sm" />
                  <UBadge v-else-if="chonCua(dong, chon) === null" label="Chưa chọn" color="error" variant="solid" size="sm" />
                  <UBadge v-else label="Xung đột" color="warning" variant="subtle" size="sm" />
                </template>
                <template #o-goc="{ dong }">
                  <UButton :label="chu(dong.goc)" size="xs" class="max-w-64 truncate" :color="chonCua(dong, chon) === GOC ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === GOC ? 'solid' : 'ghost'" :title="`Lấy giá trị gốc: ${chu(dong.goc)}`"
                           @click="chonO(dong, GOC)" />
                </template>
                <template #o-chinh="{ dong }">
                  <UButton :label="chu(dong.chinh)" size="xs" class="max-w-64 truncate" :color="chonCua(dong, chon) === CHINH ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === CHINH ? 'solid' : 'ghost'" :title="`Giữ bảng chính: ${chu(dong.chinh)}`"
                           @click="chonO(dong, CHINH)" />
                </template>
                <template v-for="n in kq.nguon" :key="n.ma" #[`o-${n.ma}`]="{ dong }">
                  <UButton v-if="n.ma in dong.ban" :label="chu(dong.ban[n.ma]!)" size="xs" class="max-w-64 truncate"
                           :color="chonCua(dong, chon) === n.ma ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === n.ma ? 'solid' : 'outline'" :title="`Lấy theo ${n.nhan}: ${chu(dong.ban[n.ma]!)}`"
                           @click="chonO(dong, n.ma)" />
                </template>
                <template #trong>
                  <UEmpty :icon="bieuTuong('task_alt')" variant="naked" size="sm"
                          :title="!kq.o.length ? 'Không có ô nào khác bảng chính.' : loc === 'xung_dot' ? 'Không có ô xung đột.' : 'Không có ô tự gộp.'" />
                </template>
              </BangDuLieu>
            </div>

            <div v-show="tab === 'them'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-sm text-[var(--gtdd-chu-phu)]">Dòng thêm tay ở bảng trả về</span>
                <span class="flex-1" />
                <UButton label="Thêm hết" color="neutral" variant="outline" size="sm" :disabled="!kq.them.length"
                         @click="chon = datHetThem(kq, chon, true)" />
                <UButton label="Bỏ hết" color="neutral" variant="outline" size="sm" :disabled="!kq.them.length"
                         @click="chon = datHetThem(kq, chon, false)" />
              </div>
              <BangDuLieu :cot="COT_THEM" :dong="kq.them" khoa-dong="khoa" :cao="CAO" trong="Không có dòng thêm tay nào.">
                <template #o-o="{ dong }">
                  <div class="flex flex-wrap gap-1">
                    <UBadge v-for="[c, v] in dong.o" :key="c" :label="`${c}: ${v}`" color="neutral" variant="subtle" size="sm" />
                  </div>
                </template>
                <template #o-them="{ dong }">
                  <USwitch :model-value="themKhong(dong, chon)" :aria-label="`Thêm dòng của ${dong.nguoi} vào hồ sơ ${dong.ma}`"
                           @update:model-value="(v: boolean) => datThem(dong, v)" />
                </template>
              </BangDuLieu>
            </div>

            <div v-show="tab === 'xoa'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-sm text-[var(--gtdd-chu-phu)]">Dòng có ở bảng chính mà không còn ở bảng trả về</span>
                <span class="flex-1" />
                <UButton label="Xóa hết" color="neutral" variant="outline" size="sm" :disabled="!kq.xoa.length"
                         @click="chon = datHetXoa(kq, chon, 'xoa')" />
                <UButton label="Giữ hết" color="neutral" variant="outline" size="sm" :disabled="!kq.xoa.length"
                         @click="chon = datHetXoa(kq, chon, 'giu')" />
              </div>
              <BangDuLieu :cot="COT_XOA" :dong="kq.xoa" khoa-dong="khoa" :cao="CAO" trong="Không có dòng nào bị xóa ở bảng trả về.">
                <template #o-ghi_chu="{ dong }">
                  <span v-if="dong.ly_do" class="text-[var(--gtdd-chu-phu)]">{{ dong.ly_do }}</span>
                  <UBadge v-else-if="dong.chinh_da_sua" label="Bảng chính đã sửa dòng này sau khi chia" color="warning" variant="subtle" size="sm" />
                </template>
                <template #o-chon="{ dong }">
                  <UFieldGroup>
                    <UButton label="Xóa" size="xs" :disabled="!!dong.ly_do" :color="chonCua(dong, chon) === 'xoa' ? 'primary' : 'neutral'"
                             :variant="chonCua(dong, chon) === 'xoa' ? 'solid' : 'outline'" @click="chonXoa(dong, 'xoa')" />
                    <UButton label="Giữ" size="xs" :color="chonCua(dong, chon) === 'giu' ? 'primary' : 'neutral'"
                             :variant="chonCua(dong, chon) === 'giu' ? 'solid' : 'outline'" @click="chonXoa(dong, 'giu')" />
                  </UFieldGroup>
                  <UBadge v-if="chonCua(dong, chon) === null" label="Chưa chọn" color="error" variant="solid" size="sm" class="ml-2" />
                </template>
              </BangDuLieu>
            </div>
          </template>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full items-center gap-3">
        <span v-if="kq" class="flex min-w-0 flex-1 flex-wrap items-center gap-2 text-sm">
          <template v-if="thieu">
            <span><b>Còn {{ thieu }} chỗ xung đột chưa chọn</b> — bấm vào giá trị muốn giữ.</span>
            <UButton label="Tới chỗ chưa chọn" color="neutral" variant="link" size="sm" class="px-0" @click="toiChoThieu" />
          </template>
          <template v-else-if="coViec">Sẽ ghi: sửa {{ tomTat.o }} ô, thêm {{ tomTat.them }} dòng, xóa {{ tomTat.xoa }} dòng.</template>
          <template v-else>Không có gì phải ghi — bảng chính đã đủ.</template>
        </span>
        <span v-else class="flex-1" />
        <UButton label="Đóng" color="neutral" variant="outline" @click="mo = false" />
        <UButton label="Ghi vào bảng chính" :icon="bieuTuong('call_merge')" color="primary" :disabled="!kq || !!thieu || !coViec" @click="hoiGhi = true" />
      </div>
    </template>
  </UModal>

  <UModal v-model:open="hoiGhi" title="Ghi kết quả gộp vào bảng chính" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-2 text-sm">
        <p>Sửa <b>{{ tomTat.o }}</b> ô, thêm <b>{{ tomTat.them }}</b> dòng, xóa <b>{{ tomTat.xoa }}</b> dòng trong <b>{{ bang }}</b> của phiên {{ phien }}?</p>
        <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ nguon.trenTrungTam ? 'Ô người khác vừa sửa trên máy chủ trong lúc gộp được giữ nguyên và báo lại.' : 'Bảng được sao lưu trước khi ghi.' }} Ô đang gõ dở trên form Rà soát của phiên này sẽ nạp lại theo bảng mới.</p>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoiGhi = false" />
        <UButton label="Ghi" color="primary" class="flex-1 justify-center" :loading="ghi.dang.value" @click="ghi.chay()" />
      </div>
    </template>
  </UModal>
</template>
