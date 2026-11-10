<script setup lang="ts">
// Trang Nhập đơn đăng ký — máy chủ: ui/api/routers/nhap_don.py (không ghi gì). Form là trạng thái của trình duyệt (F5 = form trống);
// mỗi lần đổi ô, sau 250 ms gửi cả form lấy bản xem trước (HTML của don_dang_ky.html_don dựng từ chính file Word đã điền), bỏ kết quả
// của lời gọi cũ về muộn — logic ở components/nhap_don/don.ts. 🖨 In đơn: lấy bản xem trước của ĐÚNG trạng thái form lúc bấm rồi mới gọi hộp in trên khung (ND-02). Đổi mẫu
// giữ ô đã gõ (Q9); đổi địa bàn → đặt lại Kính gửi / Địa danh / địa chỉ thôn / mã loại đất theo địa bàn mới và báo (Q9, ND-04).
import { computed, nextTick, ref, watch } from 'vue'
import { api } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { trangThai } from '../api/trang-thai'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import OChon, { type MucChon } from '../components/chung/OChon.vue'
import PrintFrame from '../components/chung/PrintFrame.vue'
import { CHI_NAM, dongTrong, KHAC, NGAY_THANG_NAM, taoDon } from '../components/nhap_don/don'

const CHU_THICH = 'Gõ thông tin người kê khai và thửa đất — máy điền vào mẫu **đơn đăng ký đất đai** (ba mẫu Word của Bước 3) để in '
  + 'ngay, người dân chỉ còn ký. Ô bỏ trống in thành dòng chấm để viết tay. Ô chọn: gõ vài chữ để lọc rồi Enter; Tab sang ô kế.'

const { cong, md, baoDoi, loiNap, f, html, tenFile, loiMau, loiXem, duLieu, napMacDinh, chuanBiIn, donMoi } = taoDon(api)
let lanNguCanh = -1
watch(() => trangThai.lanDoiNguCanh, n => { void napMacDinh(lanNguCanh >= 0 && n !== lanNguCanh); lanNguCanh = n }, { immediate: true })

// Mục đích sử dụng của mẫu một thửa (PR #138): nhiều mã theo thứ tự chọn ("ODT+CLN"), mục Khác mở ô gõ mã ngoài danh sách
const themLoai = ref('')
watch(themLoai, v => {
  if (v && !f.loai[f.mau].includes(v)) f.loai[f.mau] = [...f.loai[f.mau], v]
  if (v) setTimeout(() => { themLoai.value = '' })
})
function boLoai(m: string) { f.loai[f.mau] = f.loai[f.mau].filter(x => x !== m) }
const tenLoai = computed(() => Object.fromEntries(md.value?.loai_dat[f.mau] ?? []))
const dsThon = computed(() => md.value?.dia_chi_thon ?? [])
const dsLoai = computed<MucChon[]>(() => (md.value?.loai_dat[f.mau] ?? []).map(([m, t]) => ({ value: m, label: `${m} — ${t}` })))
const thonNgan = computed<MucChon[]>(() => dsThon.value.map(a => ({ value: a, label: a.split(',')[0]! })))
const goiYLoai = computed(() => 'Mã loại đất: ' + (md.value?.loai_dat.nnN ?? []).map(([m, t]) => `${m} — ${t}`).join(', '))

const khung = ref<InstanceType<typeof PrintFrame> | null>(null)
const inDon = useHanhDong(async () => {
  if (!(await chuanBiIn())) return                // chỉ in bản xem trước của đúng trạng thái form lúc bấm (ND-02)
  await nextTick()
  await khung.value?.inKhung()
})
const taiWord = useHanhDong(() => api.taiFilePost('/api/nhap-don/word', duLieu.value, tenFile.value || 'Don_dang_ky.docx'))

const MAU_CHON = computed(() => md.value?.mau ?? [])
</script>

<template>
  <div class="flex max-w-7xl flex-col gap-4">
    <h1 class="text-2xl font-semibold">Nhập đơn đăng ký</h1>
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <HopThongBao v-else-if="loiNap && !md" muc="error" :cau="''">{{ loiNap }}</HopThongBao>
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
