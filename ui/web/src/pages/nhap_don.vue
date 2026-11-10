<script setup lang="ts">
// Trang Nhập đơn đăng ký — máy chủ: ui/api/routers/nhap_don.py (không ghi gì). Form là trạng thái của trình duyệt (F5 = form trống);
// mỗi lần đổi ô, sau 250 ms gửi cả form lấy bản xem trước (HTML của don_dang_ky.html_don dựng từ chính file Word đã điền), bỏ kết quả
// của lời gọi cũ về muộn. 🖨 In đơn: lấy bản xem trước của ĐÚNG trạng thái form lúc bấm rồi mới gọi hộp in trên khung (ND-02). Đổi mẫu
// giữ ô đã gõ (Q9); đổi địa bàn → đặt lại Kính gửi / Địa danh / địa chỉ thôn / mã loại đất theo địa bàn mới và báo (Q9, ND-04).
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { trangThai } from '../api/trang-thai'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import OChon, { type MucChon } from '../components/chung/OChon.vue'
import PrintFrame from '../components/chung/PrintFrame.vue'

type MaMau = 'dat_o' | 'nn1' | 'nnN'
interface MacDinh {
  dia_ban: string; mau: { ma: MaMau; nhan: string }[]; kinh_gui: string; dia_danh: string; hom_nay: string; dia_chi_thon: string[]
  khac: string; loai_dat: Record<MaMau, [string, string][]>; loai_dat_mac_dinh: Record<MaMau, string>; thoi_han: string[]
  nguon_goc: string[]; giay_to_mac_dinh: string[]
}
interface DongThua { thua: string; to: string; dia_chi: string; dien_tich: string; loai_dat: string; thoi_han: string; nguon_goc: string }

const CHU_THICH = 'Gõ thông tin người kê khai và thửa đất — máy điền vào mẫu **đơn đăng ký đất đai** (ba mẫu Word của Bước 3) để in '
  + 'ngay, người dân chỉ còn ký. Ô bỏ trống in thành dòng chấm để viết tay. Ô chọn: gõ vài chữ để lọc rồi Enter; Tab sang ô kế.'
const KHAC = 'Khác — gõ tay…'
const CHI_NAM: string = 'Chỉ năm'
const NGAY_THANG_NAM: string = 'Ngày tháng năm'

const cong = ref<LoiApi | null>(null)
const md = ref<MacDinh | null>(null)
const baoDoi = ref('')
const dongTrong = (): DongThua => ({ thua: '', to: '', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: '', nguon_goc: '' })
const f = reactive({
  mau: 'dat_o' as MaMau, kinh_gui: '', dia_danh: '', ngay: '', ho_ten: '', cccd: '', dia_chi: '', dia_chi_go: '', dien_thoai: '',
  email: '', thua: '', to: '', dien_tich: '', dia_chi_thua: '', dia_chi_thua_go: '', loai: { dat_o: [], nn1: [], nnN: [] } as Record<MaMau, string[]>, loaiGo: { dat_o: '', nn1: '', nnN: '' } as Record<MaMau, string>,
  thoi_diem: '', thoi_diem_ngay: '', thoi_diem_kieu: CHI_NAM, thoi_han: '', thoi_han_go: '', nguon_goc: '', nguon_goc_go: '', gt: ['CCCD', '', ''], bang: [dongTrong(), dongTrong()],
})

// Mục đích sử dụng của mẫu một thửa (PR #138): nhiều mã theo thứ tự chọn ("ODT+CLN"), mục Khác mở ô gõ mã ngoài danh sách
function macDinhLoai(d: MacDinh): Record<MaMau, string[]> {
  return { dat_o: d.loai_dat_mac_dinh.dat_o ? [d.loai_dat_mac_dinh.dat_o] : [], nn1: d.loai_dat_mac_dinh.nn1 ? [d.loai_dat_mac_dinh.nn1] : [],
    nnN: [] }
}
const themLoai = ref('')
watch(themLoai, v => {
  if (v && !f.loai[f.mau].includes(v)) f.loai[f.mau] = [...f.loai[f.mau], v]
  if (v) setTimeout(() => { themLoai.value = '' })
})
function boLoai(m: string) { f.loai[f.mau] = f.loai[f.mau].filter(x => x !== m) }
const loaiGhep = computed(() => [...f.loai[f.mau].filter(m => m !== KHAC), ...(f.loai[f.mau].includes(KHAC) ? [f.loaiGo[f.mau].trim()] : [])]
  .filter(Boolean).join('+'))
const tenLoai = computed(() => Object.fromEntries(md.value?.loai_dat[f.mau] ?? []))

async function napMacDinh(doiDiaBan: boolean) {
  try {
    const d = await api.get<MacDinh>('/api/nhap-don/mac-dinh')
    cong.value = null
    const cu = md.value
    md.value = d
    if (!cu) {
      Object.assign(f, { kinh_gui: d.kinh_gui, dia_danh: d.dia_danh, ngay: d.hom_nay })
      f.gt = [...d.giay_to_mac_dinh]
      f.loai = macDinhLoai(d)
    } else if (doiDiaBan && cu.dia_ban !== d.dia_ban) {
      // Q9: mọi thứ theo địa bàn đặt lại; ô đã gõ khác giữ nguyên
      const thonCu = new Set(cu.dia_chi_thon)
      Object.assign(f, { kinh_gui: d.kinh_gui, dia_danh: d.dia_danh })
      if (thonCu.has(f.dia_chi)) f.dia_chi = ''
      if (thonCu.has(f.dia_chi_thua)) f.dia_chi_thua = ''
      for (const r of f.bang) if (thonCu.has(r.dia_chi)) r.dia_chi = ''
      f.loai = macDinhLoai(d)
      baoDoi.value = 'Địa bàn vừa đổi: Kính gửi, Địa danh, địa chỉ theo thôn và mã loại đất đã đặt lại theo địa bàn mới — kiểm lại trước khi in.'
    }
    for (const m of ['dat_o', 'nn1', 'nnN'] as MaMau[]) {               // mã không còn trong danh mục → về trống
      f.loai[m] = f.loai[m].filter(x => x === KHAC || d.loai_dat[m].some(([ma]) => ma === x))
    }
  } catch (e) {
    if (laCong(e)) cong.value = e
    else if (e instanceof LoiApi) loiXem.value = e.loi
  }
}
let lanNguCanh = -1
watch(() => trangThai.lanDoiNguCanh, n => { void napMacDinh(lanNguCanh >= 0 && n !== lanNguCanh); lanNguCanh = n }, { immediate: true })

const dsThon = computed(() => md.value?.dia_chi_thon ?? [])
const dsLoai = computed<MucChon[]>(() => (md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => ({ value: m, label: `${m} — ${t}` })))
const thonNgan = computed<MucChon[]>(() => dsThon.value.map(a => ({ value: a, label: a.split(',')[0]! })))
const goiYLoai = computed(() => 'Mã loại đất: ' + (md.value?.loai_dat.nnN ?? []).map(([m, t]) => `${m} — ${t}`).join(', '))

const chon = (v: string, go: string) => v === KHAC ? go : v
const duLieu = computed(() => {
  const d: Record<string, unknown> = {
    kinh_gui: f.kinh_gui, dia_danh: f.dia_danh, ngay: f.ngay, ho_ten: f.ho_ten, cccd: f.cccd, dia_chi: chon(f.dia_chi, f.dia_chi_go),
    dien_thoai: f.dien_thoai, email: f.email, giay_to: [...f.gt],
  }
  if (f.mau === 'nnN') d.cac_thua = f.bang.map(r => ({ ...r }))
  else {
    Object.assign(d, { thua: f.thua, to: f.to, dien_tich: f.dien_tich, dia_chi_thua: chon(f.dia_chi_thua, f.dia_chi_thua_go),
      loai_dat: loaiGhep.value, thoi_diem: f.thoi_diem_kieu === CHI_NAM ? f.thoi_diem : '',
      thoi_diem_ngay: f.thoi_diem_kieu === NGAY_THANG_NAM ? f.thoi_diem_ngay : '', thoi_han: chon(f.thoi_han, f.thoi_han_go),
      nguon_goc: chon(f.nguon_goc, f.nguon_goc_go) })
  }
  return { mau: f.mau, du_lieu: d }
})

// ---- xem trước: trễ 250 ms khi đang gõ; bỏ kết quả cũ về muộn
const html = ref('')
const tenFile = ref('')
const loiMau = ref('')
const loiXem = ref('')
let lan = 0
let hen: ReturnType<typeof setTimeout> | undefined
async function xemTruoc() {
  if (!md.value) return
  const so = ++lan
  try {
    const d = await api.post<{ html: string; ten_file: string }>('/api/nhap-don/xem-truoc', duLieu.value)
    if (so !== lan) return
    html.value = d.html
    tenFile.value = d.ten_file
    loiMau.value = ''
    loiXem.value = ''
  } catch (e) {
    if (so !== lan || !(e instanceof LoiApi) || e.ma === 'dang_gui') return
    if (e.ma === 'mau_loi') { loiMau.value = e.loi; html.value = '' } else if (e.ma !== 'ngu_canh_doi') loiXem.value = e.loi
  }
}
watch([duLieu, md], () => {
  clearTimeout(hen)
  hen = setTimeout(() => { void xemTruoc() }, 250)
}, { deep: true })

const khung = ref<InstanceType<typeof PrintFrame> | null>(null)
const inDon = useHanhDong(async () => {
  clearTimeout(hen)
  await xemTruoc()                                 // bản của đúng trạng thái form lúc bấm (ô vừa gõ chưa rời ô vẫn có)
  if (loiMau.value || !html.value) return
  await nextTick()
  await khung.value?.inKhung()
})
const taiWord = useHanhDong(() => api.taiFilePost('/api/nhap-don/word', duLieu.value, tenFile.value || 'Don_dang_ky.docx'))

function donMoi() {
  const d = md.value
  Object.assign(f, { ho_ten: '', cccd: '', dien_thoai: '', email: '', thua: '', to: '', dien_tich: '', thoi_diem: '', thoi_diem_ngay: '', thoi_han: '',
    thoi_han_go: '', nguon_goc: '', nguon_goc_go: '' })
  f.gt = ['CCCD', '', '']
  f.loai = d ? macDinhLoai(d) : { dat_o: [], nn1: [], nnN: [] }
  f.loaiGo = { dat_o: '', nn1: '', nnN: '' }
  f.bang = [dongTrong(), dongTrong()]
}

const MAU_CHON = computed(() => md.value?.mau ?? [])
</script>

<template>
  <div class="flex max-w-7xl flex-col gap-4">
    <h1 class="text-2xl font-semibold">Nhập đơn đăng ký</h1>
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else-if="md">
      <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>
      <HopThongBao v-if="baoDoi" muc="warning" :cau="baoDoi" />
      <HopThongBao v-if="loiXem" muc="error" :cau="''">{{ loiXem }}</HopThongBao>

      <div class="grid grid-cols-1 gap-6 xl:grid-cols-11">
        <!-- ============ cột trái: form -->
        <form class="flex flex-col gap-3 xl:col-span-6" autocomplete="off" @submit.prevent>
          <div class="flex flex-col gap-1 text-sm">Mẫu đơn
            <UFieldGroup class="w-full">
              <UButton v-for="m in MAU_CHON" :key="m.ma" :label="m.nhan" color="neutral" class="flex-1 justify-center"
                       :variant="f.mau === m.ma ? 'solid' : 'outline'" @click="f.mau = m.ma" />
            </UFieldGroup>
          </div>
          <div class="grid grid-cols-11 gap-3">
            <label class="col-span-5 flex flex-col gap-1 text-sm">Kính gửi<UInput v-model="f.kinh_gui" /></label>
            <label class="col-span-3 flex flex-col gap-1 text-sm">Địa danh (dòng ký)<UInput v-model="f.dia_danh" /></label>
            <label class="col-span-3 flex flex-col gap-1 text-sm">Ngày làm đơn<UInput v-model="f.ngay" type="date" /></label>
          </div>

          <p class="mt-2 font-semibold">1. Người sử dụng đất</p>
          <div class="grid grid-cols-5 gap-3">
            <label class="col-span-3 flex flex-col gap-1 text-sm">Họ và tên<UInput v-model="f.ho_ten" placeholder="Gõ thường, đơn tự in hoa" /></label>
            <label class="col-span-2 flex flex-col gap-1 text-sm">Số CCCD<UInput v-model="f.cccd" /></label>
          </div>
          <label class="flex flex-col gap-1 text-sm">Địa chỉ<OChon v-model="f.dia_chi" :items="dsThon" :khac="KHAC" aria-label="Địa chỉ" /></label>
          <label v-if="f.dia_chi === KHAC" class="flex flex-col gap-1 text-sm">Địa chỉ (gõ tay)<UInput v-model="f.dia_chi_go" /></label>
          <div class="grid grid-cols-2 gap-3">
            <label class="flex flex-col gap-1 text-sm">Điện thoại<UInput v-model="f.dien_thoai" /></label>
            <label class="flex flex-col gap-1 text-sm">Hộp thư điện tử<UInput v-model="f.email" /></label>
          </div>

          <p class="mt-2 font-semibold">2. Thửa đất đăng ký</p>
          <template v-if="f.mau === 'nnN'">
            <table class="gtdd-bang-thua">
              <thead>
                <tr>
                  <th title="Thửa đất số">Thửa</th><th title="Tờ bản đồ số">Tờ</th><th title="Địa chỉ thửa đất (chọn thôn)">Địa chỉ</th>
                  <th title="Diện tích (m²)">DT (m²)</th><th :title="goiYLoai">Mục đích</th>
                  <th title="Thời hạn đề nghị, ví dụ: Lâu dài, 50 năm">Thời hạn</th><th title="Nguồn gốc sử dụng">Nguồn gốc</th><th />
                </tr>
              </thead>
              <tbody>
                <tr v-for="(r, i) in f.bang" :key="i">
                  <td class="w-16"><UInput v-model="r.thua" size="sm" aria-label="Thửa đất số" /></td>
                  <td class="w-14"><UInput v-model="r.to" size="sm" aria-label="Tờ bản đồ số" /></td>
                  <td class="w-36">
                    <OChon v-if="dsThon.length" v-model="r.dia_chi" :items="thonNgan" aria-label="Địa chỉ thửa đất (chọn thôn)" />
                    <UInput v-else v-model="r.dia_chi" size="sm" aria-label="Địa chỉ thửa đất" />
                  </td>
                  <td class="w-20"><UInput v-model="r.dien_tich" size="sm" aria-label="Diện tích (m²)" /></td>
                  <td class="w-28"><OChon v-model="r.loai_dat" :items="dsLoai.map(x => ({ value: x.value, label: x.value }))" aria-label="Mục đích" /></td>
                  <td class="w-24"><UInput v-model="r.thoi_han" size="sm" aria-label="Thời hạn đề nghị" /></td>
                  <td><UInput v-model="r.nguon_goc" size="sm" aria-label="Nguồn gốc sử dụng" /></td>
                  <td class="w-8"><UButton icon="material-symbols-light:close" color="neutral" variant="ghost" size="xs" tabindex="-1"
                                           aria-label="Xóa dòng" @click="f.bang.splice(i, 1)" /></td>
                </tr>
              </tbody>
            </table>
            <div><UButton label="＋ Thêm dòng" color="neutral" variant="outline" size="sm" @click="f.bang.push(dongTrong())" /></div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="Mỗi dòng một thửa; thêm dòng ở cuối bảng. Thửa ghi ở trang **Danh sách các thửa đất** của đơn, tổng số thửa tự đếm." /></p>
          </template>
          <template v-else>
            <div class="grid grid-cols-3 gap-3">
              <label class="flex flex-col gap-1 text-sm">Thửa đất số<UInput v-model="f.thua" /></label>
              <label class="flex flex-col gap-1 text-sm">Tờ bản đồ số<UInput v-model="f.to" /></label>
              <label class="flex flex-col gap-1 text-sm">Diện tích (m²)<UInput v-model="f.dien_tich" placeholder="Ví dụ: 150,5" /></label>
            </div>
            <label class="flex flex-col gap-1 text-sm">Địa chỉ thửa đất<OChon v-model="f.dia_chi_thua" :items="dsThon" :khac="KHAC" aria-label="Địa chỉ thửa đất" /></label>
            <label v-if="f.dia_chi_thua === KHAC" class="flex flex-col gap-1 text-sm">Địa chỉ thửa đất (gõ tay)<UInput v-model="f.dia_chi_thua_go" /></label>
            <div class="grid grid-cols-2 gap-3">
              <div class="flex flex-col gap-1 text-sm">
                <label class="flex flex-col gap-1">Mục đích sử dụng (loại đất)
                  <OChon v-model="themLoai" :items="dsLoai" :khac="KHAC" placeholder="Chọn một hay nhiều mã" aria-label="Mục đích sử dụng (loại đất)" />
                </label>
                <div v-if="f.loai[f.mau].length" class="flex flex-wrap gap-1">
                  <span v-for="m in f.loai[f.mau]" :key="m" class="nd-the">{{ tenLoai[m] ? `${m} — ${tenLoai[m]}` : m }}
                    <button type="button" tabindex="-1" :aria-label="`Bỏ ${m}`" @click="boLoai(m)">×</button></span>
                </div>
                <label v-if="f.loai[f.mau].includes(KHAC)" class="flex flex-col gap-1">Mã loại đất khác (gõ tay)
                  <UInput v-model="f.loaiGo[f.mau]" placeholder="Ví dụ: TMD" /></label>
              </div>
              <div class="flex flex-col gap-1 text-sm">
                <label v-if="f.thoi_diem_kieu === CHI_NAM" class="flex flex-col gap-1">Sử dụng từ thời điểm<UInput v-model="f.thoi_diem" placeholder="Ví dụ: 1993" /></label>
                <label v-else class="flex flex-col gap-1">Sử dụng từ thời điểm<UInput v-model="f.thoi_diem_ngay" type="date" min="1900-01-01" :max="md.hom_nay" /></label>
                <URadioGroup v-model="f.thoi_diem_kieu" :items="[CHI_NAM, NGAY_THANG_NAM]" orientation="horizontal" size="sm" aria-label="Kiểu thời điểm" />
              </div>
            </div>
            <div class="grid grid-cols-5 gap-3">
              <div class="col-span-2 flex flex-col gap-3">
                <label class="flex flex-col gap-1 text-sm">Thời hạn đề nghị<OChon v-model="f.thoi_han" :items="md.thoi_han" :khac="KHAC" aria-label="Thời hạn đề nghị" /></label>
                <label v-if="f.thoi_han === KHAC" class="flex flex-col gap-1 text-sm">Thời hạn đề nghị (gõ tay)<UInput v-model="f.thoi_han_go" /></label>
              </div>
              <div class="col-span-3 flex flex-col gap-3">
                <label class="flex flex-col gap-1 text-sm">Nguồn gốc sử dụng<OChon v-model="f.nguon_goc" :items="md.nguon_goc" :khac="KHAC" aria-label="Nguồn gốc sử dụng" /></label>
                <label v-if="f.nguon_goc === KHAC" class="flex flex-col gap-1 text-sm">Nguồn gốc sử dụng (gõ tay)<UInput v-model="f.nguon_goc_go" /></label>
              </div>
            </div>
          </template>
          <p v-if="!dsThon.length" class="text-sm text-[var(--gtdd-chu-phu)]">Địa bàn chưa có danh sách thôn — khai ở thanh bên (ô Thôn / TDP → ✎ Danh sách) để chọn địa chỉ theo thôn.</p>

          <p class="mt-2 font-semibold">3. Giấy tờ nộp kèm</p>
          <div class="grid grid-cols-3 gap-3">
            <label class="flex flex-col gap-1 text-sm">(1)<UInput v-model="f.gt[0]" /></label>
            <label class="flex flex-col gap-1 text-sm">(2)<UInput v-model="f.gt[1]" /></label>
            <label class="flex flex-col gap-1 text-sm">(3)<UInput v-model="f.gt[2]" /></label>
          </div>
        </form>

        <!-- ============ cột phải: nút + bản xem trước -->
        <div class="flex flex-col gap-3 xl:col-span-5">
          <HopThongBao v-if="loiMau" muc="error" :cau="''">{{ loiMau }}</HopThongBao>
          <template v-else>
            <div class="grid grid-cols-3 gap-2">
              <UTooltip text="Mở hộp in của trình duyệt (khổ A4) với đúng bản xem trước bên dưới">
                <UButton label="🖨 In đơn" color="primary" block :loading="inDon.dang.value" :disabled="!html" @click="inDon.chay()" />
              </UTooltip>
              <UTooltip text="Tải file .docx để sửa thêm trong Word">
                <UButton label="⬇ Tải Word" color="neutral" variant="outline" block :loading="taiWord.dang.value" :disabled="!html"
                         @click="taiWord.chay()" />
              </UTooltip>
              <UTooltip text="Xóa thông tin người, thửa và giấy tờ để nhập đơn tiếp theo; giữ mẫu, kính gửi, địa danh, ngày và địa chỉ thôn">
                <UButton label="↺ Đơn mới" color="neutral" variant="outline" block @click="donMoi" />
              </UTooltip>
            </div>
            <PrintFrame v-if="html" ref="khung" :html="html" :tieu-de="tenFile.replace(/\.docx$/, '')" />
          </template>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.gtdd-bang-thua { width: 100%; border-collapse: collapse; font-size: 13px; }
.nd-the { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: 999px; background: var(--gtdd-nen-phu); font-size: 12px; }
.nd-the button { color: var(--gtdd-chu-phu); }
.gtdd-bang-thua th { text-align: left; font-weight: 500; padding: 4px; border-bottom: 1px solid var(--gtdd-vien); cursor: help; }
.gtdd-bang-thua td { padding: 2px; vertical-align: top; }
</style>
