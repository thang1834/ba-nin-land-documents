<script setup lang="ts">
// Thanh bên (01 mục 3, D.87–D.88, D.96): LUÔN thu gọn mỗi lần tải trang (người dùng chốt 04/11/2026) — dải 60 px: nút mở + cột biểu
// tượng trang, rê chuột hiện tên trang; mở: đẩy vùng trang sang phải (như Streamlit — AppShell đổi lề), thứ tự từ trên xuống: logo
// (biểu tượng chữ T public/favicon.svg + chữ "Bá Nin" — thay "thangdz" 28/11/2026, người dùng: "Thay bằng Bá Nin") → danh sách trang theo nhóm → vạch → trạng thái việc + nhắc Đọc bản đồ xong → Gmail +
// Đăng xuất. Khối Địa bàn làm việc từng ở đây đã bỏ (12/11/2026): chọn địa bàn / thôn ở ô đầu trang (ChonDiaBanWeb), khai báo ở trang
// Quản trị địa bàn. Chuyển trang
// KHÔNG thu lại thanh bên đang mở. Phần mở chỉ ẩn bằng v-show khi thu gọn. Gọn để không phải cuộn
// (port #131: mục 34 px, khe 8 px).
// 12/11/2026 — việc chạy lâu thấy được ở mọi trang dù thanh bên thu gọn (api/bao-viec.ts): cuối cột biểu tượng của dải thu gọn có vòng
// quay khi đang chạy việc (rê chuột: "Đang chạy: <nhãn> (<thời gian>)", bấm sang trang của việc nếu máy chủ xác định được); việc kết
// thúc lúc đang ở trang khác → thông báo nổi một lần "<nhãn> — xong / đã dừng / có lỗi".
// 18/11/2026 — các tín hiệu đó từ hàng việc của máy chủ trung tâm cho địa bàn đang chọn (api/viec-web.ts — việc ở máy thợ / máy chủ;
// thông báo chỉ cho việc chính người này xếp), nhắc Đọc bản đồ xong qua NhacDocBanDo.
// 28/11/2026 — việc tồn + máy thợ của địa bàn đang chọn (api/viec-ton.ts, HuyHieuMuc.vue): chấm ở mục Chạy bước OCR (xanh: máy thợ đang
// chạy, xám: đang tắt), huy hiệu số ở Tiếp nhận hồ sơ (hồ sơ chưa chuyển quá hạn) và Rà soát OCR (báo cáo chờ bàn giao — số dòng
// chưa kiểm chỉ ghi ở câu); câu đầy đủ ở tooltip + aria-label của mục. Việc của tôi xong lúc đang ở tab khác: thông báo của trình duyệt nếu đã bật Báo khi
// xong (api/bao-he-thong.ts).
// 29/11/2026 (UX-6 — man-hep.ts): phần mở tách sang ThanhBenMuc.vue; cửa sổ dưới 860 px không có dải 60 px, phần mở là ngăn trượt
// USlideover bên trái (nút ☰ ở hàng đầu vùng trang — AppShell), bấm một trang / Esc / chạm ngoài thì đóng. Màn cảm ứng: biểu tượng
// và mục trang cao 40 px.
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { baoHeThong } from '../../api/bao-he-thong'
import { baoViecXong, duongDanCuaViec, tieuDeKhiChay } from '../../api/bao-viec'
import { tenTrang, trangThai, type Trang } from '../../api/trang-thai'
import type { TrangThaiViec } from '../../api/viec'
import { nhacMuc, useViecTon, type NhacMuc } from '../../api/viec-ton'
import { useViecWeb } from '../../api/viec-web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { CO_LOGO } from '../../kich-thuoc'
import HuyHieuMuc from './HuyHieuMuc.vue'
import ThanhBenMuc from './ThanhBenMuc.vue'

const mo = defineModel<boolean>('mo', { default: false })
// hep: cửa sổ dưới 860 px (AppShell — man-hep.ts) → phần mở là ngăn trượt, không có dải 60 px
defineProps<{ hep?: boolean }>()
// logo tương đối theo <base href> (public/favicon.svg): đúng cả ở '/' lẫn '/lam-viec/'; viết qua biến để trình dịch không coi là import
const LOGO = 'favicon.svg'
const route = useRoute()
const router = useRouter()
const bao = (tt: TrangThaiViec) => {
  baoViecXong(tt, route.path, trangThai.khoiDong?.trang ?? [], d => void router.push(d))
  baoHeThong(tt)
}
const v = useViecWeb(bao)
// 18/11/2026: việc đang chạy → tiêu đề thẻ "⏳ 45% · …" (thấy được tiến độ khi đang ở thẻ khác)
watchEffect(() => {
  const goc = trangThai.nguCanh?.tieu_de_tab
  if (goc) document.title = tieuDeKhiChay(goc, v.tt)
})

const nhom = computed(() => {
  const out: { ten: string; trang: Trang[] }[] = []
  for (const t of trangThai.khoiDong?.trang ?? []) {
    const n = out.find(x => x.ten === t.nhom)
    if (n) n.trang.push(t)
    else out.push({ ten: t.nhom, trang: [t] })
  }
  return out
})
const vt = useViecTon()
const nhac = computed<Record<string, NhacMuc | null>>(() =>
  Object.fromEntries((trangThai.khoiDong?.trang ?? []).map(t => [t.ma, nhacMuc(t.ma, vt.dl)])))
const nhanMuc = (t: Trang) => (nhac.value[t.ma] ? `${tenTrang(t)} · ${nhac.value[t.ma]!.cau}` : tenTrang(t))
const motTrang = computed(() => (trangThai.khoiDong?.trang.length ?? 0) <= 1)

const dongViec = computed(() => {
  const t = v.tt
  if (!t || !t.nhan) return null
  if (t.dang_chay) return { muc: 'chay', cau: chu('tb.dang_chay', { nhan: t.nhan, thoi_gian: t.da_chay }) }
  if (t.ket_qua) return { muc: 'xong', cau: chu('tb.viec_gan_nhat', { nhan: t.nhan, ket_qua: chu(t.ket_qua === 'xong' ? 'tb.xong' : 'tb.dung_loi') }) }
  return null
})
const trangViec = computed(() => duongDanCuaViec(v.tt, trangThai.khoiDong?.trang ?? []))
</script>

<template>
  <div v-if="hep" class="contents">
    <!-- màn hẹp (dưới 860 px — man-hep.ts): không có dải 60 px, phần mở nằm trong ngăn trượt bên trái, mở bằng nút ☰ của AppShell; bọc
         div để v-show của AppShell (ẩn ở trang Quản trị) có phần tử để gắn -->
    <USlideover v-model:open="mo" side="left" title="Bá Nin" :ui="{ content: 'max-w-[var(--gtdd-thanh-ben-rong)] bg-[var(--gtdd-thanh-ben)]', body: 'p-3 sm:p-3' }">
      <template #title>
        <span class="flex items-center gap-2"><img :src="LOGO" alt="" :width="CO_LOGO" :height="CO_LOGO"><span>Bá Nin</span></span>
      </template>
      <template #body>
        <ThanhBenMuc :nhom="nhom" :nhac="nhac" :mot-trang="motTrang" :dong-viec="dongViec" cham @chon="mo = false" />
      </template>
    </USlideover>
  </div>
  <aside v-else class="gtdd-tb" :class="{ 'gtdd-tb--mo': mo }">
    <UButton v-if="!mo" class="gtdd-tb__mo" :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" :aria-label="chu('tb.mo_thanh_ben')"
             @click="mo = true" />
    <UButton v-else class="gtdd-tb__thu" :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" :aria-label="chu('tb.thu_thanh_ben')"
             @click="mo = false" />

    <nav v-show="!mo" class="gtdd-tb__dai">
      <template v-if="!motTrang">
        <UTooltip v-for="t in trangThai.khoiDong?.trang ?? []" :key="t.ma" :text="nhanMuc(t)" :content="{ side: 'right' }">
          <RouterLink :to="t.duong_dan" class="gtdd-tb__bieu-tuong" :aria-label="nhanMuc(t)" active-class="" exact-active-class="dang-mo">
            <HuyHieuMuc :nhac="nhac[t.ma]"><UIcon :name="bieuTuong(t.bieu_tuong)" class="size-5" /></HuyHieuMuc>
          </RouterLink>
        </UTooltip>
      </template>
      <!-- 12/11/2026: việc đang chạy thấy được khi thanh bên thu gọn; biết trang của việc thì bấm sang trang đó -->
      <UTooltip v-if="dongViec?.muc === 'chay'" :text="dongViec.cau" :content="{ side: 'right' }">
        <RouterLink v-if="trangViec" :to="trangViec" class="gtdd-tb__bieu-tuong gtdd-tb__dang-chay" :aria-label="dongViec.cau"
                    active-class="" exact-active-class="">
          <UIcon :name="bieuTuong('dang_cho')" class="size-5 animate-spin" />
        </RouterLink>
        <span v-else class="gtdd-tb__bieu-tuong gtdd-tb__dang-chay" role="status" :aria-label="dongViec.cau">
          <UIcon :name="bieuTuong('dang_cho')" class="size-5 animate-spin" />
        </span>
      </UTooltip>
    </nav>

    <ThanhBenMuc v-show="mo" :nhom="nhom" :nhac="nhac" :mot-trang="motTrang" :dong-viec="dongViec" co-logo />
  </aside>
</template>

<style scoped>
.gtdd-tb { position: fixed; inset: var(--gtdd-khoang-0) auto var(--gtdd-khoang-0) var(--gtdd-khoang-0); width: var(--gtdd-dai-thu-gon); background: var(--gtdd-thanh-ben);
  border-right: var(--gtdd-khoang-1) solid var(--gtdd-thanh-ben-vien); z-index: var(--gtdd-tang-thanh-ben); overflow: hidden auto; }
.gtdd-tb--mo { width: var(--gtdd-thanh-ben-rong); }
.gtdd-tb__mo { position: absolute; top: var(--gtdd-khoang-16); left: var(--gtdd-khoang-14); }
.gtdd-tb__thu { position: absolute; top: var(--gtdd-khoang-8); right: var(--gtdd-khoang-8); z-index: var(--gtdd-tang-thanh-ben-thu); }
.gtdd-tb__dai { display: flex; flex-direction: column; align-items: center; gap: var(--gtdd-khoang-2); padding-top: var(--gtdd-khoang-60); }
.gtdd-tb__bieu-tuong { display: flex; align-items: center; justify-content: center; width: var(--gtdd-khoang-40); height: var(--gtdd-khoang-36); border-radius: var(--gtdd-bo-goc);
  transition: background-color var(--gtdd-thoi-luong-nhanh), color var(--gtdd-thoi-luong-nhanh);
  color: var(--gtdd-bieu-tuong); }
.gtdd-tb__bieu-tuong:hover { background: var(--gtdd-muc-re); color: var(--gtdd-chu); }
.gtdd-tb__bieu-tuong.dang-mo { background: var(--gtdd-muc-mo); color: var(--gtdd-chu); }
.gtdd-tb__dang-chay { margin-top: var(--gtdd-khoang-8); color: var(--gtdd-chu); }
/* máy tính bảng nằm ngang (≥ 860 px, màn cảm ứng): biểu tượng trang cao 40 px cho dễ chạm */
@media (pointer: coarse) { .gtdd-tb__bieu-tuong { height: var(--gtdd-cham-toi-thieu); } }
</style>
