<script setup lang="ts">
// Khung kết quả lần chạy gần nhất (03 mục 3.10, D.43–D.48): việc của luồng này xong → câu xong + đường dẫn kết quả (máy chủ giữ — mọi
// tab thấy đúng), 📂 Mở thư mục (máy) hoặc Mở trên Drive + ⬇ Tải về (kho, đọc kho lúc bấm), ≤ 3 dòng thống kê, câu "Tiếp theo", nút Sang
// bước kế; lỗi → câu dừng vì lỗi + ≤ 3 dòng lỗi (không mã thoát, không tên lỗi Python); người dùng tự bấm ⏹ Dừng (da_dung) → hộp vàng
// "đã dừng theo yêu cầu", không dòng lỗi; việc của luồng kia / không phải bước → một dòng
// trỏ trang. Đọc /ket-qua khi mở trang, khi việc đổi / xong (không theo nhịp hỏi 1 s — link Drive không dựng mỗi giây).
import { computed, ref, watch } from 'vue'
import { api } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import type { Luong } from './trang-thai'

const props = defineProps<{ luong: Luong; buocHien: number; lanNap: number }>()
const emit = defineEmits<{ sangBuoc: [n: number] }>()

interface KetQua {
  loai: 'trong' | 'cua_luong' | 'luong_kia' | 'khong_phai_buoc'
  nhan?: string; dang_chay?: boolean; da_chay?: string; buoc?: number; xong?: boolean; kho?: boolean
  duong_dan?: string; link?: string | null; ten_tai_ve?: string; dong_thong_ke?: string[]; dong_loi?: string[]; da_dung?: boolean
  cau_ocr?: string; chi_tao_ra_soat?: boolean; co_buoc_2?: boolean; buoc_ke?: number | null; nhan_buoc_ke?: string; trang?: string; day_tiep?: boolean
}

const goc = computed(() => (props.luong === 'excel' ? '/api/luong-excel' : '/api/luong-ocr'))
const v = useViec()
const kq = ref<KetQua | null>(null)
async function nap() {
  try {
    kq.value = await api.get<KetQua>(`${goc.value}/ket-qua`)
  } catch {
    kq.value = null
  }
}
watch(() => [v.tt?.ma_viec, v.tt?.dang_chay, props.lanNap, trangThai.lanDoiNguCanh], () => { void nap() }, { immediate: true })

function trangCua(ma: string | undefined) {
  const t = trangThai.khoiDong?.trang.find(x => x.ma === ma)
  return t ? { ten: t.tieu_de, duong: t.duong_dan } : null
}
const trangKia = computed(() => trangCua(kq.value?.trang))
const xong = computed(() => (kq.value?.loai === 'cua_luong' && !kq.value.dang_chay ? kq.value : null))

const moThuMuc = useHanhDong(() => api.post(`${goc.value}/mo-thu-muc`))
const taiVe = useHanhDong(() => api.taiFile(`${goc.value}/tai-ve-ket-qua`, kq.value?.ten_tai_ve || 'ket_qua'))
const rsLink = computed(() => trangCua('ra_soat_ocr')?.duong ?? '/ra_soat_ocr')
const soLink = computed(() => trangCua('so_theo_doi')?.duong ?? '/so_theo_doi')
const hdLink = computed(() => trangCua('huong_dan')?.duong ?? '/huong_dan')
const ndLink = computed(() => trangCua('nhap_don')?.duong ?? '/nhap_don')
</script>

<template>
  <section v-if="xong && xong.xong" class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <UAlert color="success" variant="subtle" class="min-w-0 flex-1 basis-80">
        <template #description>
          <template v-if="xong.kho">
            {{ xong.nhan }} — xong sau {{ xong.da_chay }}<template v-if="xong.duong_dan">. Kết quả trên kho: <code class="break-all">{{ xong.duong_dan }}</code></template>
          </template>
          <template v-else>
            {{ xong.nhan }} — xong sau {{ xong.da_chay }}<template v-if="xong.duong_dan">. Kết quả: <code class="break-all">{{ xong.duong_dan }}</code></template>
          </template>
        </template>
      </UAlert>
      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <template v-if="xong.kho && xong.link">
          <UButton label="Mở trên Drive" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline" :to="xong.link" target="_blank" />
          <UTooltip :text="`Lưu ${xong.ten_tai_ve} về máy này — đọc thẳng từ kho lúc bấm, không cần mở Drive`">
            <UButton label="⬇ Tải về" color="neutral" variant="outline" :loading="taiVe.dang.value" @click="taiVe.chay()" />
          </UTooltip>
        </template>
        <UButton v-else-if="!xong.kho && xong.duong_dan" label="📂 Mở thư mục" color="neutral" variant="outline" :loading="moThuMuc.dang.value"
                 @click="moThuMuc.chay()" />
      </div>
    </div>
    <p v-for="(d, i) in xong.dong_thong_ke ?? []" :key="i" class="text-sm text-[var(--gtdd-chu-phu)]">{{ d }}</p>
    <template v-if="xong.buoc === 4 && !xong.chi_tao_ra_soat">
      <p v-if="xong.cau_ocr">{{ xong.cau_ocr }}</p>
      <p>
        Tiếp theo: <RouterLink :to="rsLink" class="font-semibold underline">Rà soát OCR</RouterLink> đối chiếu từng dòng mới với ảnh, rồi chọn
        <strong>Bước 5 — Báo cáo Excel</strong> trên thanh bước để xuất (báo cáo gồm mọi hồ sơ của phiên; chọn "(cả xã)" ở ô Địa bàn làm việc đầu trang để gom
        nhiều thôn).
      </p>
    </template>
    <p v-else-if="xong.buoc === 1 && xong.co_buoc_2">
      Sổ theo dõi đã cập nhật thửa mới (Bước 2 chạy kèm). Tiếp theo: nhập cột vàng ở trang <RouterLink :to="soLink" class="underline">Sổ theo
      dõi</RouterLink>; đơn đăng ký làm từng người ở trang <RouterLink :to="ndLink" class="underline">Nhập đơn đăng ký</RouterLink>.
    </p>
    <p v-else-if="xong.buoc === 5" class="text-sm text-[var(--gtdd-chu-phu)]">
      Xong — Bước 5 cũng đánh dấu "Đã thu GCN" vào sổ theo dõi theo mã tờ-thửa (kết quả ở mục [5] của Log). Bàn giao file báo cáo và thư mục hồ
      sơ của phiên (trang <RouterLink :to="hdLink" class="underline">Hỏi đáp</RouterLink> → Hướng dẫn chi tiết mục 7); mang đi rồi thì bấm
      <strong>Đánh dấu đã bàn giao</strong> ở bảng Báo cáo đã xuất — lần xuất sau không có lại các hồ sơ này.
    </p>
    <div v-if="xong.buoc_ke !== null && xong.buoc_ke !== undefined && xong.buoc_ke !== buocHien">
      <UButton :label="`Sang ${xong.nhan_buoc_ke}`" :icon="bieuTuong('arrow_forward')" color="neutral" variant="outline"
               @click="emit('sangBuoc', xong.buoc_ke!)" />
    </div>
  </section>
  <section v-else-if="xong" class="rounded-xl border border-[var(--gtdd-vien)] p-4">
    <!-- tự bấm ⏹ Dừng không phải lỗi: hộp vàng, không kèm dòng lỗi, không bảo "sửa" (12/11/2026) -->
    <UAlert v-if="xong.da_dung" color="warning" variant="subtle"
            :description="`${xong.nhan} — đã dừng theo yêu cầu sau ${xong.da_chay}. Bấm ▶ Chạy khi muốn chạy lại`
              + (xong.buoc === 4 ? ' — hồ sơ đã OCR xong được giữ, lần chạy sau làm tiếp phần còn lại.' : '.')" />
    <UAlert v-else color="error" variant="subtle">
      <template #description>
        {{ xong.nhan }} — dừng vì lỗi sau {{ xong.da_chay }}. Dòng lỗi dưới đây và khối Log nói nguyên nhân — sửa rồi bấm ▶ Chạy lại.
        <div v-for="(d, i) in xong.dong_loi ?? []" :key="i" class="mt-1"><code>{{ d }}</code></div>
      </template>
    </UAlert>
  </section>
  <p v-else-if="kq?.loai === 'khong_phai_buoc'" class="text-sm text-[var(--gtdd-chu-phu)]">
    Việc {{ kq.dang_chay ? 'đang chạy' : 'gần nhất' }} là "{{ kq.nhan }}"<template v-if="kq.day_tiep"> — log ở khối Log bên dưới.</template><template
      v-else-if="trangKia"> — log ở trang <RouterLink :to="trangKia.duong" class="underline">{{ trangKia.ten }}</RouterLink>.</template><template
      v-else>.</template>
  </p>
  <p v-else-if="kq?.loai === 'luong_kia' && !kq.dang_chay" class="text-sm text-[var(--gtdd-chu-phu)]">
    Việc gần nhất là "{{ kq.nhan }}" — kết quả và log ở trang <RouterLink :to="trangKia?.duong ?? '/'" class="underline">{{ trangKia?.ten }}</RouterLink>.
  </p>
</template>
