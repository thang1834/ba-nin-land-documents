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
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { baoHeThong } from '../../api/bao-he-thong'
import { baoViecXong, duongDanCuaViec, tieuDeKhiChay } from '../../api/bao-viec'
import { trangThai, type Trang } from '../../api/trang-thai'
import type { TrangThaiViec } from '../../api/viec'
import { nhacMuc, useViecTon, type NhacMuc } from '../../api/viec-ton'
import { useViecWeb } from '../../api/viec-web'
import { bieuTuong } from '../../bieu-tuong'
import HuyHieuMuc from './HuyHieuMuc.vue'
import TaiKhoanWeb from './TaiKhoanWeb.vue'
import NhacDocBanDo from './NhacDocBanDo.vue'

const mo = defineModel<boolean>('mo', { default: false })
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
const nhanMuc = (t: Trang) => (nhac.value[t.ma] ? `${t.tieu_de} · ${nhac.value[t.ma]!.cau}` : t.tieu_de)
const motTrang = computed(() => (trangThai.khoiDong?.trang.length ?? 0) <= 1)

const dongViec = computed(() => {
  const t = v.tt
  if (!t || !t.nhan) return null
  if (t.dang_chay) return { muc: 'chay', cau: `Đang chạy: ${t.nhan} (${t.da_chay})` }
  if (t.ket_qua) return { muc: 'xong', cau: `Việc gần nhất: ${t.nhan} — ${t.ket_qua === 'xong' ? 'xong' : 'dừng / có lỗi'}` }
  return null
})
const trangViec = computed(() => duongDanCuaViec(v.tt, trangThai.khoiDong?.trang ?? []))
</script>

<template>
  <aside class="gtdd-tb" :class="{ 'gtdd-tb--mo': mo }">
    <UButton v-if="!mo" class="gtdd-tb__mo" :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" aria-label="Mở thanh bên"
             @click="mo = true" />
    <UButton v-else class="gtdd-tb__thu" :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" aria-label="Thu gọn thanh bên"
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

    <div v-show="mo" class="gtdd-tb__noi-dung">
      <div class="gtdd-tb__logo">
        <img :src="LOGO" alt="" width="24" height="24">
        <span>Bá Nin</span>
      </div>
      <nav v-if="!motTrang">
        <div v-for="n in nhom" :key="n.ten">
          <div class="gtdd-tb__nhom">{{ n.ten }}</div>
          <RouterLink v-for="t in n.trang" :key="t.ma" :to="t.duong_dan" class="gtdd-tb__muc" exact-active-class="dang-mo">
            <UIcon :name="bieuTuong(t.bieu_tuong)" class="size-[18px]" />
            <span>{{ t.tieu_de }}</span>
            <HuyHieuMuc roi :nhac="nhac[t.ma]" />
          </RouterLink>
        </div>
      </nav>
      <hr v-if="!motTrang" class="gtdd-tb__vach">

      <div v-if="dongViec" class="mt-3 text-sm" :class="dongViec.muc === 'chay' ? 'gtdd-tb__chay' : 'text-[var(--gtdd-chu-phu)]'">
        {{ dongViec.cau }}
      </div>
      <NhacDocBanDo class="mt-2" />
      <TaiKhoanWeb class="mt-3" />
    </div>
  </aside>
</template>

<style scoped>
.gtdd-tb { position: fixed; inset: 0 auto 0 0; width: var(--gtdd-dai-thu-gon); background: var(--gtdd-thanh-ben);
  border-right: 1px solid var(--gtdd-thanh-ben-vien); z-index: 20; overflow: hidden auto; }
.gtdd-tb--mo { width: var(--gtdd-thanh-ben-rong); }
.gtdd-tb__mo { position: absolute; top: 16px; left: 14px; }
.gtdd-tb__thu { position: absolute; top: 8px; right: 8px; z-index: 1; }
.gtdd-tb__dai { display: flex; flex-direction: column; align-items: center; gap: 2px; padding-top: 60px; }
.gtdd-tb__bieu-tuong { display: flex; align-items: center; justify-content: center; width: 40px; height: 36px; border-radius: 8px;
  color: var(--gtdd-bieu-tuong); }
.gtdd-tb__bieu-tuong:hover { background: var(--gtdd-muc-re); color: var(--gtdd-chu); }
.gtdd-tb__bieu-tuong.dang-mo { background: var(--gtdd-muc-mo); color: var(--gtdd-chu); }
.gtdd-tb__dang-chay { margin-top: 8px; color: var(--gtdd-chu); }
.gtdd-tb__noi-dung { padding: 12px 12px 16px; }
.gtdd-tb__logo { display: flex; align-items: center; gap: 8px; padding: 0 10px 4px; font-size: 16px; font-weight: 600;
  letter-spacing: -0.02em; color: var(--gtdd-chu); }
.gtdd-tb__nhom { color: var(--gtdd-chu-phu); font-size: 12px; font-weight: 500; padding: 8px 10px 2px; }
.gtdd-tb__nhom:first-child { padding-right: 40px; }
.gtdd-tb__muc { display: flex; align-items: center; gap: 10px; padding: 3px 10px; min-height: 34px; margin-top: 1px; border-radius: 8px;
  font-size: 14px; color: var(--gtdd-chu); }
.gtdd-tb__muc :deep(svg) { color: var(--gtdd-bieu-tuong); }
.gtdd-tb__muc:hover { background: var(--gtdd-muc-re); }
.gtdd-tb__muc.dang-mo { background: var(--gtdd-muc-mo); font-weight: 500; }
.gtdd-tb__muc.dang-mo :deep(svg) { color: var(--gtdd-chu); }
.gtdd-tb__vach { margin: 8px 0; border-color: var(--gtdd-thanh-ben-vien); }
.gtdd-tb__chay { background: #fef9c3; border-radius: 8px; padding: 6px 10px; }
</style>
