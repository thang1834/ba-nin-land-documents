<script setup lang="ts">
// Màn hình So sánh / Gộp bảng trả về (trang Rà soát OCR — 13/11/2026): chọn các bảng rà soát đồng nghiệp gửi về → chọn xong
// là nạp và so luôn (không có bước bấm Nạp / So sánh — người dùng 13/11: "đã chọn file rồi thì không cần ấn nạp bảng nữa", "button so
// sánh hiện tại chẳng có tác dụng gì"). Máy chủ so ba chiều (bản gốc lúc chia · bảng chính hiện tại · từng bảng trả về); bảng không có
// dấu chia (đồng nghiệp sửa thẳng bản chép cả phiên) so thẳng với bảng chính hiện tại, đổi cột So với sang bản sao lưu lúc chép thì so
// ba chiều — đổi là so lại ngay.
// Kết quả chia ba tab có số đếm: Ô khác nhau (lọc Tất cả / Xung đột / Tự gộp; ô xung đột phải bấm chọn giá trị) · Dòng thêm · Dòng xóa.
// Mỗi bảng cuộn trong khung của nó (tiêu đề dính) và chia trang 50 dòng — nhiều dòng không đẩy nút Ghi ra khỏi màn hình. Ghi một lần vào
// bảng chính. Máy chủ trung tâm (chia-gop-nguon.ts — …/chia-gop/nap · so-sanh · ghi, 16/11/2026): lúc ghi máy chủ kiểm từng ô, ô người
// khác vừa sửa trong lúc gộp thì giữ của họ và hiện ở khối cảnh báo sau khi ghi.
import { computed, ref, watch } from 'vue'
import { CAO_BANG_BAN_GOP } from '../../kich-thuoc'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { baoLoi, thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import type { TepChon } from '../../api/tai-len'
import Uploader from '../chung/Uploader.vue'
import { CHUA_SO_SANH, type NguonChiaGop } from './chia-gop-nguon'
import { nhanLyDoKhongXoaRs, nhanTrangThaiRs } from './ra-soat'
import { nhanCanhBaoGop, nhanCotGop, nhanLyDoBoQua, nhanThongBaoGop, nhanUngVienGoc } from './nhan-gop'
import { CHINH, chonCua, conThieu, datHetThem, datHetXoa, GOC, layHetTheo, locO, tabDau, themKhong, thieuTheoTab, tomTatGhi, type BanNap, type Chon,
  type DongThem, type DongXoa, type KetQuaNap, type KetQuaSo, type LocO, type OGop, type TabGop } from './chia-gop'

const props = defineProps<{ phien: string; bang: string; nguon: NguonChiaGop }>()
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

// nhãn ứng viên bản gốc máy chủ dựng hiện theo ngôn ngữ (#1046 đợt 110); dữ liệu gốc giữ nguyên để đổi ngôn ngữ vẽ lại
const ungVienHien = computed(() => (nap.value?.ung_vien ?? []).map(u => ({ ...u, nhan: nhanUngVienGoc(u.nhan) })))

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
  return con ? { label: chu('rsgb.con_chua_chon', { so, con }), color: 'error' as const, variant: 'solid' as const }
    : { label: String(so), color: 'neutral' as const, variant: 'subtle' as const }
}
const TABS = computed(() => (kq.value ? [
  { label: chu('rsgb.tab_o'), value: 'o' as const, icon: bieuTuong('compare_arrows'), badge: nhanSo('o', kq.value.o.length) },
  { label: chu('rsgb.tab_them'), value: 'them' as const, icon: bieuTuong('add'), badge: nhanSo('them', kq.value.them.length) },
  { label: chu('rsgb.tab_xoa'), value: 'xoa' as const, icon: bieuTuong('delete'), badge: nhanSo('xoa', kq.value.xoa.length) },
] : []))
const LOC = computed(() => (kq.value ? [
  { label: chu('rsgb.loc_tat_ca', { so: kq.value.o.length }), value: 'tat_ca' as const },
  { label: chu('rsgb.loc_xung_dot', { so: kq.value.thong_ke.xung_dot }), value: 'xung_dot' as const },
  { label: chu('rsgb.loc_tu_gop', { so: kq.value.thong_ke.tu_gop }), value: 'tu_gop' as const },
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
    thongBao(chu('rsgb.may_chu_khoi_dong_lai'), 'warning', 10)
    return
  }
  hoiGhi.value = false
  thongBao(nhanThongBaoGop(r.thong_bao), 'success', 8)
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
  { label: chu('rsgb.menu_giu_chinh'), onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, CHINH) } },
  ...(kq.value?.so_thang ? [] : [{ label: chu('rsgb.menu_ve_goc'), onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, GOC) } }]),
  ...(kq.value?.nguon ?? []).map(n => ({ label: chu('rsgb.menu_theo', { nhan: n.nhan }), onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, n.ma) } })),
]])

// Cột có nút chọn (So với, Thêm, Xử lý) không sắp: bấm chọn không làm dòng nhảy chỗ. Cột Loại sắp theo loại ô (Tự gộp / Xung đột),
// không theo việc đã chọn hay chưa.
const COT_BAN = computed<Cot<BanNap>[]>(() => [
  { khoa: 'ten_tep', nhan: chu('rsgb.cot_file') },
  { khoa: 'nguoi', nhan: chu('rsgb.cot_phan') },
  { khoa: 'so_dong', nhan: chu('rsgb.cot_so_dong'), so: true },
  { khoa: 'goc', nhan: chu('rsgb.cot_so_voi'), khongSap: true },
])
const cotO = computed<Cot<OGop>[]>(() => [
  { khoa: 'ma', nhan: chu('rsgb.cot_ma_ho_so') },
  { khoa: 'id', nhan: chu('rsgb.cot_id_dong') },
  { khoa: 'cot', nhan: chu('rsgb.cot_cot'), giaTri: o => nhanCotGop(o.cot) },
  { khoa: 'loai', nhan: chu('rsgb.cot_loai'), giaTri: o => (o.loai === 'tu_gop' ? chu('rsgb.loai_tu_gop') : chu('rsgb.loai_xung_dot')) },
  ...(kq.value?.so_thang ? [] : [{ khoa: GOC, nhan: chu('rsgb.cot_ban_goc') }]),      // so thẳng hai bảng: bản gốc chính là bảng chính, không hiện hai lần
  { khoa: CHINH, nhan: chu('rsgb.cot_bang_chinh') },
  ...(kq.value?.nguon ?? []).map((n): Cot<OGop> => ({ khoa: n.ma, nhan: n.nhan, giaTri: o => o.ban[n.ma] })),
])
const COT_THEM = computed<Cot<DongThem>[]>(() => [
  { khoa: 'nguoi', nhan: chu('rsgb.cot_them_o_bang') },
  { khoa: 'ma', nhan: chu('rsgb.cot_ma_ho_so') },
  { khoa: 'trang_thai', nhan: chu('rsgb.cot_trang_thai'), giaTri: t => nhanTrangThaiRs(t.trang_thai) },
  { khoa: 'o', nhan: chu('rsgb.cot_noi_dung_dong'), lop: 'whitespace-normal', giaTri: t => t.o.map(([c, v]) => `${nhanCotGop(c)}: ${v}`).join(' · ') },
  { khoa: 'them', nhan: chu('rsgb.cot_them'), khongSap: true },
])
const COT_XOA = computed<Cot<DongXoa>[]>(() => [
  { khoa: 'ma', nhan: chu('rsgb.cot_ma_ho_so') },
  { khoa: 'id', nhan: chu('rsgb.cot_id_dong') },
  { khoa: 'ten', nhan: chu('rsgb.cot_ho_ten') },
  { khoa: 'nguoi', nhan: chu('rsgb.cot_xoa_o_bang'), giaTri: x => x.nguoi.join(', ') },
  { khoa: 'ghi_chu', nhan: chu('rsgb.cot_luu_y'), lop: 'whitespace-normal', giaTri: x => (x.ly_do ? nhanLyDoKhongXoaRs(x.ly_do) : '') || (x.chinh_da_sua ? chu('rsgb.chinh_da_sua') : '') },
  { khoa: 'chon', nhan: chu('rsgb.cot_xu_ly'), khongSap: true },
])
const chuTrong = (v: string) => (v === '' ? chu('rsgb.trong') : v)
// bảng kết quả cuộn trong khung: trừ đầu hộp, khối bảng trả về, hàng tab, thanh lọc, hàng chia trang và chân hộp
const CAO = 'max(var(--gtdd-khoang-220), calc(var(--gtdd-khoang-100-dvh) - var(--gtdd-khoang-490)))'
</script>

<template>
  <UModal v-model:open="mo" fullscreen :title="chu('rsgb.tieu_de', { bang, phien })">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-for="(c, i) in canhBaoGhi" :key="`g${i}`" color="warning" variant="subtle" :description="nhanCanhBaoGop(c)" />

        <!-- chưa nạp bảng nào: một nút chọn file, chọn xong là nạp và so luôn -->
        <UEmpty v-if="!nap" :icon="bieuTuong('compare_arrows')" :title="chu('rsgb.chon_bang_tieu_de')"
                :description="chu('rsgb.chon_bang_mo_ta')" variant="naked"
                class="py-16">
          <template #actions>
            <Uploader :gui="guiBang" accept=".xlsx" kieu="mot_nut" chinh :nhan-nut="chu('rsgb.chon_bang_tra_ve')" :cau-dang="chu('rsgb.dang_nap')" @xong="daNap"
                      @loi="(e: LoiApi) => baoLoi(e)" />
          </template>
        </UEmpty>

        <template v-else>
          <!-- bảng đã nạp -->
          <div class="flex flex-col gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-medium">{{ chu('rsgb.bang_tra_ve') }}</span>
              <UBadge :label="String(nap.ban.length)" color="neutral" variant="subtle" size="sm" />
              <span class="flex-1" />
              <UTooltip :text="chu('rsgb.so_sanh_lai')">
                <UButton :label="chu('rsgb.so_sanh_lai')" :icon="bieuTuong('autorenew')" color="neutral" variant="ghost" size="sm" :loading="soSanh.dang.value"
                         @click="soSanh.chay()" />
              </UTooltip>
              <Uploader :gui="guiBang" accept=".xlsx" kieu="mot_nut" :nhan-nut="chu('rsgb.chon_bang_khac')" :cau-dang="chu('rsgb.dang_nap')" @xong="daNap"
                        @loi="(e: LoiApi) => baoLoi(e)" />
            </div>
            <!-- không chia trang có chủ đích: các bảng trả về của một lần chia (mỗi phần một bảng), cuộn trong khung -->
            <BangDuLieu :cot="COT_BAN" :dong="nap.ban" :cao="CAO_BANG_BAN_GOP" :co-trang="0" khong-tim>
              <template #o-ten_tep="{ dong }"><span class="font-medium">{{ dong.ten_tep }}</span></template>
              <template #o-nguoi="{ dong }">
                <span>{{ dong.nguoi || '—' }}</span>
                <UBadge v-if="dong.da_gop" :label="chu('rsgb.da_gop', { luc: dong.da_gop })" color="warning" variant="subtle" size="sm" class="ml-2" />
              </template>
              <template #o-goc="{ dong, viTri }">
                <USelect v-if="dong.can_goc" :model-value="gocChon[String(viTri)]" :items="ungVienHien" value-key="khoa" label-key="nhan"
                         :placeholder="chu('rsgb.chon_ban_de_so')" size="xs" class="w-80" :disabled="soSanh.dang.value" :aria-label="chu('rsgb.aria_so_voi', { ten_tep: dong.ten_tep })"
                         @update:model-value="(v: string) => doiGoc(viTri, v)" />
                <span v-else class="text-[var(--gtdd-chu-phu)]">{{ chu('rsgb.bang_luc_chia') }}</span>
              </template>
            </BangDuLieu>
            <UAlert v-for="b in nap.bo_qua" :key="b.ten" color="warning" variant="subtle" :description="chu('rsgb.khong_nap', { ten: b.ten, ly_do: nhanLyDoBoQua(b.ly_do) })" />
          </div>

          <div v-if="!kq && soSanh.dang.value" class="flex flex-col gap-2 py-6">
            <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('rsgb.dang_so_sanh') }}</span>
            <UProgress size="sm" />
          </div>

          <!-- kết quả so sánh: ba tab -->
          <template v-if="kq">
            <UAlert v-for="(c, i) in kq.canh_bao" :key="`c${i}`" color="warning" variant="subtle" :description="nhanCanhBaoGop(c)" />
            <UTabs v-model="tab" :items="TABS" :content="false" variant="link" class="w-full" />

            <div v-show="tab === 'o'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <UTabs v-model="loc" :items="LOC" :content="false" variant="pill" size="xs" :aria-label="chu('rsgb.aria_loc_o')" />
                <span class="flex-1" />
                <UDropdownMenu :items="menuLayHet" :disabled="!kq.thong_ke.xung_dot">
                  <UButton :label="chu('rsgb.lay_het')" color="neutral" variant="outline" size="sm" :disabled="!kq.thong_ke.xung_dot"
                           :trailing-icon="bieuTuong('keyboard_arrow_down')" />
                </UDropdownMenu>
              </div>
              <BangDuLieu :cot="cotO" :dong="oHien" khoa-dong="khoa" :cao="CAO" :dang-tai="soSanh.dang.value">
                <template #o-loai="{ dong }">
                  <UBadge v-if="dong.loai === 'tu_gop'" :label="chu('rsgb.loai_tu_gop')" color="success" variant="subtle" size="sm" />
                  <UBadge v-else-if="chonCua(dong, chon) === null" :label="chu('rsgb.chua_chon')" color="error" variant="solid" size="sm" />
                  <UBadge v-else :label="chu('rsgb.loai_xung_dot')" color="warning" variant="subtle" size="sm" />
                </template>
                <template #o-goc="{ dong }">
                  <UButton :label="chuTrong(dong.goc)" size="xs" class="max-w-64 truncate" :color="chonCua(dong, chon) === GOC ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === GOC ? 'solid' : 'ghost'" :title="chu('rsgb.lay_gia_tri_goc', { gia_tri: chuTrong(dong.goc) })"
                           @click="chonO(dong, GOC)" />
                </template>
                <template #o-chinh="{ dong }">
                  <UButton :label="chuTrong(dong.chinh)" size="xs" class="max-w-64 truncate" :color="chonCua(dong, chon) === CHINH ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === CHINH ? 'solid' : 'ghost'" :title="chu('rsgb.giu_bang_chinh', { gia_tri: chuTrong(dong.chinh) })"
                           @click="chonO(dong, CHINH)" />
                </template>
                <template v-for="n in kq.nguon" :key="n.ma" #[`o-${n.ma}`]="{ dong }">
                  <UButton v-if="n.ma in dong.ban" :label="chuTrong(dong.ban[n.ma]!)" size="xs" class="max-w-64 truncate"
                           :color="chonCua(dong, chon) === n.ma ? 'primary' : 'neutral'"
                           :variant="chonCua(dong, chon) === n.ma ? 'solid' : 'outline'" :title="chu('rsgb.lay_theo', { nhan: n.nhan, gia_tri: chuTrong(dong.ban[n.ma]!) })"
                           @click="chonO(dong, n.ma)" />
                </template>
                <template #trong>
                  <UEmpty :icon="bieuTuong('task_alt')" variant="naked" size="sm"
                          :title="!kq.o.length ? chu('rsgb.trong_khong_khac') : loc === 'xung_dot' ? chu('rsgb.trong_khong_xung_dot') : chu('rsgb.trong_khong_tu_gop')" />
                </template>
              </BangDuLieu>
            </div>

            <div v-show="tab === 'them'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('rsgb.dong_them_tay') }}</span>
                <span class="flex-1" />
                <UButton :label="chu('rsgb.them_het')" color="neutral" variant="outline" size="sm" :disabled="!kq.them.length"
                         @click="chon = datHetThem(kq, chon, true)" />
                <UButton :label="chu('rsgb.bo_het')" color="neutral" variant="outline" size="sm" :disabled="!kq.them.length"
                         @click="chon = datHetThem(kq, chon, false)" />
              </div>
              <BangDuLieu :cot="COT_THEM" :dong="kq.them" khoa-dong="khoa" :cao="CAO" :trong="chu('rsgb.trong_them')">
                <template #o-o="{ dong }">
                  <div class="flex flex-wrap gap-1">
                    <UBadge v-for="[c, v] in dong.o" :key="c" :label="`${c}: ${v}`" color="neutral" variant="subtle" size="sm" />
                  </div>
                </template>
                <template #o-them="{ dong }">
                  <USwitch :model-value="themKhong(dong, chon)" :aria-label="chu('rsgb.aria_them_dong', { nguoi: dong.nguoi, ma: dong.ma })"
                           @update:model-value="(v: boolean) => datThem(dong, v)" />
                </template>
              </BangDuLieu>
            </div>

            <div v-show="tab === 'xoa'" class="flex flex-col gap-2">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('rsgb.dong_da_xoa') }}</span>
                <span class="flex-1" />
                <UButton :label="chu('rsgb.xoa_het')" color="neutral" variant="outline" size="sm" :disabled="!kq.xoa.length"
                         @click="chon = datHetXoa(kq, chon, 'xoa')" />
                <UButton :label="chu('rsgb.giu_het')" color="neutral" variant="outline" size="sm" :disabled="!kq.xoa.length"
                         @click="chon = datHetXoa(kq, chon, 'giu')" />
              </div>
              <BangDuLieu :cot="COT_XOA" :dong="kq.xoa" khoa-dong="khoa" :cao="CAO" :trong="chu('rsgb.trong_xoa')">
                <template #o-ghi_chu="{ dong }">
                  <span v-if="dong.ly_do" class="text-[var(--gtdd-chu-phu)]">{{ nhanLyDoKhongXoaRs(dong.ly_do) }}</span>
                  <UBadge v-else-if="dong.chinh_da_sua" :label="chu('rsgb.chinh_da_sua')" color="warning" variant="subtle" size="sm" />
                </template>
                <template #o-chon="{ dong }">
                  <UFieldGroup>
                    <UButton :label="chu('rsgb.xoa')" size="xs" :disabled="!!dong.ly_do" :color="chonCua(dong, chon) === 'xoa' ? 'primary' : 'neutral'"
                             :variant="chonCua(dong, chon) === 'xoa' ? 'solid' : 'outline'" @click="chonXoa(dong, 'xoa')" />
                    <UButton :label="chu('rsgb.giu')" size="xs" :color="chonCua(dong, chon) === 'giu' ? 'primary' : 'neutral'"
                             :variant="chonCua(dong, chon) === 'giu' ? 'solid' : 'outline'" @click="chonXoa(dong, 'giu')" />
                  </UFieldGroup>
                  <UBadge v-if="chonCua(dong, chon) === null" :label="chu('rsgb.chua_chon')" color="error" variant="solid" size="sm" class="ml-2" />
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
            <span><b>{{ chu('rsgb.con_cho', { so: thieu }) }}</b>{{ chu('rsgb.bam_gia_tri') }}</span>
            <UButton :label="chu('rsgb.toi_cho_chua_chon')" color="neutral" variant="link" size="sm" class="px-0" @click="toiChoThieu" />
          </template>
          <template v-else-if="coViec">{{ chu('rsgb.se_ghi', { o: tomTat.o, them: tomTat.them, xoa: tomTat.xoa }) }}</template>
          <template v-else>{{ chu('rsgb.khong_co_gi_ghi') }}</template>
        </span>
        <span v-else class="flex-1" />
        <UButton :label="chu('chung.huy')" color="neutral" variant="outline" @click="mo = false" />
        <UButton :label="chu('rsgb.ghi_vao_bang_chinh')" :icon="bieuTuong('call_merge')" color="primary" :disabled="!kq || !!thieu || !coViec" @click="hoiGhi = true" />
      </div>
    </template>
  </UModal>

  <UModal v-model:open="hoiGhi" :title="chu('rsgb.hoi_ghi_tieu_de')" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-2 text-sm">
        <p>{{ chu('rsgb.hoi_ghi_sua') }} <b>{{ tomTat.o }}</b> {{ chu('rsgb.hoi_ghi_o_them') }} <b>{{ tomTat.them }}</b> {{ chu('rsgb.hoi_ghi_dong_xoa') }} <b>{{ tomTat.xoa }}</b> {{ chu('rsgb.hoi_ghi_dong_trong') }} <b>{{ bang }}</b> {{ chu('rsgb.hoi_ghi_cua_phien', { phien }) }}</p>
        <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('rsgb.hoi_ghi_luu_y') }}</p>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoiGhi = false" />
        <UButton :label="chu('rsgb.ghi')" color="primary" class="flex-1 justify-center" :loading="ghi.dang.value" @click="ghi.chay()" />
      </div>
    </template>
  </UModal>
</template>
