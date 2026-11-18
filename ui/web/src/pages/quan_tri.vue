<script setup lang="ts">
// Trang Quản trị — của quản trị viên (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm";
// 16/11/2026: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần admin" → gói CÓ trang này, chỉ
// hiện cho Gmail đăng nhập app là quản trị viên máy chủ trung tâm — api/quan-tri-goi.ts; tuyến /api/quan-tri-… của gói tự kiểm phiên;
// mục Đóng gói không có ở gói). 13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … giống admin dashboard. Có phần quản trị cho
// thành phố, xã, thôn, tờ bản đồ" → trang có VỎ RIÊNG: ở đường dẫn này AppShell ẩn thanh bên và hàng đầu của chương trình, trang vẽ
// thanh bên quản trị (cố định bên trái, rộng --gtdd-quan-tri-rong) + hàng đầu (chỉ ô Địa bàn làm việc, dồn phải) + thân mục — không có
// đường dẫn mục, tiêu đề / mô tả mục hay số đếm ở thanh bên (người dùng 13/11/2026: "bỏ đi, cho tất cả các page thuộc /quan_tri"):
// mục đang mở đã tô ở thanh bên. Cùng
// ngày: "đổi thành /quan_tri, tích hợp cả phần quản trị kho vào đây" → đường dẫn /quan_tri (đường dẫn cũ /quan_tri_dia_ban,
// /quan_tri_kho chuyển sang — main.ts), nhóm Kho Drive ở thanh bên (components/quan_tri_kho/MucKho.vue) — luôn hiện: quản trị viên chạy
// chế độ máy vẫn quản trị kho cho các máy thành viên dùng Drive (máy cần token tài khoản kho, không thì mục báo cách đăng nhập).
// Mục là đường con của trang (/quan_tri/xa — F5 vẫn ở đúng mục; Tổng quan ở /quan_tri; quan-tri.ts MUC, duongMuc). 13/11/2026, người
// dùng: "sao hiện tại vào các page thuộc admin lại truyền parameter nhỉ lẽ ra phải kiểu /quan_tri/tinh chứ" → definePage đặt đường dẫn
// /quan_tri/:muc? cho chính file này (tên file giữ nguyên nên chunk vẫn là quan_tri-*.js — dong_goi.TRANG_QUAN_TRI_WEB); url cũ ?muc=<mục>
// chuyển sang ở main.ts, mục lạ về /quan_tri:
//   Tổng quan · Tỉnh / thành phố · Xã / phường · Thôn / TDP · Bộ bản đồ · Tờ bản đồ · [Kho Drive: Địa bàn & thành viên · Việc nền · Khóa ·
//   Chế độ kho]. Bộ bản đồ (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn"): bộ, file .dgn, đọc bản đồ của địa
//   bàn đang làm — trước đó là tab Quản lý bản đồ của trang Bản đồ (components/quan_tri_ban_do/MucBoBanDo.vue, /api/quan-tri-ban-do/…).
//   Nơi làm = Máy chủ trung tâm (trang Cài đặt): bộ / .dgn trên máy chủ, đọc ở máy thợ — chỗ đọc DGN duy nhất, trang Bản đồ chỉ xem /
//   quy chủ (16/11/2026); từ 18/11/2026 cùng màn hình MucBoBanDo.vue với nguồn máy chủ trung tâm (quan_tri_ban_do/nguon.ts).
// Các bảng đều là UTable chỉ đọc, sửa qua cột thao tác mở hộp (người dùng: "sử dụng component table với các cột action"); không có
// nút Chọn trong bảng — đổi địa bàn / thôn đang làm ở ô Địa bàn làm việc trên hàng đầu. Mọi khai báo địa bàn qua
// /api/quan-tri-dia-ban/…; mục Tỉnh thêm tỉnh, mục Xã thêm xã (chọn tỉnh), mục Thôn làm trên MỌI xã (13/11/2026: trang quản trị chung cho
// mọi địa bàn); Bộ bản đồ và Tờ bản đồ (và hai tab khai báo ở mục Xã) sửa địa bàn ĐANG LÀM — đổi địa bàn thì các mục dựng lại (:key) nên
// luôn đọc đúng file của địa bàn mới. Mục đã mở được giữ nguyên khi sang mục khác (v-show); bảng thôn và bảng tờ cùng ghi thon.json nên lưu
// ở mục này thì mục kia dựng lại. Trang miễn cổng địa bàn (máy mới chưa có địa bàn). Đang chạy việc → máy chủ 423; các nút đổi khóa theo
// trạng thái việc, thanh bên quản trị ghi dòng việc đang chạy.
// Bản web (16/11/2026, GĐ9-2 — api/la-web.ts): chỉ quản trị viên máy chủ trung tâm thấy trang; các mục MUC_QUAN_TRI_WEB đọc / ghi máy chủ
// trung tâm — Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ (16/11/2026 tối, người dùng: "Phần quản trị chưa đầy đủ
// nhỉ" → "Tất cả"; cùng màn hình với bản trên máy, nguồn đổi ở components/quan_tri_dia_ban/nguon.ts), Bộ bản đồ, Người dùng, Thiết bị,
// Nhật ký; ô Địa bàn là ChonDiaBanWeb. Nút Cất của dòng xã có trên web từ 18/11/2026 (cất mềm trên máy chủ). Không có trên web: nhóm
// Kho Drive, Đóng gói, Địa chỉ máy chủ.
// 18/11/2026 — bản web: dải "Đang chạy: …" theo việc mở của địa bàn đang chọn trên máy chủ trung tâm (api/viec-web.ts); việc ở máy thợ /
// máy chủ không khóa sửa nên dải không kèm "chờ xong mới sửa được" và không khóa nút (dangChay chỉ theo việc của máy chủ 8501).
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { NavigationMenuItem } from '@nuxt/ui'
import { LoiApi } from '../api/client'
import { trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { useViecWeb } from '../api/viec-web'
import { bieuTuong } from '../bieu-tuong'
import ChonDiaBan from '../components/chung/ChonDiaBan.vue'
import ChonDiaBanWeb from '../components/chung/ChonDiaBanWeb.vue'
import KhoiKhoDrive from '../components/chung/KhoiKhoDrive.vue'
import HopThemDiaBan from '../components/quan_tri_dia_ban/HopThemDiaBan.vue'
import MucThon from '../components/quan_tri_dia_ban/MucThon.vue'
import MucTinh from '../components/quan_tri_dia_ban/MucTinh.vue'
import MucTo from '../components/quan_tri_dia_ban/MucTo.vue'
import MucTongQuan from '../components/quan_tri_dia_ban/MucTongQuan.vue'
import MucXa from '../components/quan_tri_dia_ban/MucXa.vue'
import { duongMuc, MUC, mucTu, type DiaBan, type MaMuc, type MaMucKho, type TinhTq } from '../components/quan_tri_dia_ban/quan-tri'
import KhungNoiLam from '../components/may_tho/KhungNoiLam.vue'
import MucBoBanDo from '../components/quan_tri_ban_do/MucBoBanDo.vue'
import MucDongGoi from '../components/quan_tri_dong_goi/MucDongGoi.vue'
import MucKho from '../components/quan_tri_kho/MucKho.vue'
import MucMayChu from '../components/quan_tri_trung_tam/MucMayChu.vue'
import MucNguoiDung from '../components/quan_tri_trung_tam/MucNguoiDung.vue'
import MucNhatKy from '../components/quan_tri_trung_tam/MucNhatKy.vue'
import MucThietBi from '../components/quan_tri_trung_tam/MucThietBi.vue'
import { trongApp } from '../api/app-ba-nin'
import { laWeb } from '../api/la-web'
import { MUC_QUAN_TRI_WEB } from '../api/web'
import { qt } from '../components/quan_tri_dia_ban/nguon'

definePage({ path: '/quan_tri/:muc?' })

const route = useRoute()
const router = useRouter()
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<DiaBan[]>([])
const dsTinh = ref<TinhTq[]>([])
const loi = ref('')
const trenKho = ref(false)
const daNap = ref(false)

const coWeb = laWeb()
const MUC_WEB: readonly string[] = MUC_QUAN_TRI_WEB
const vw = coWeb ? useViecWeb() : null
const chayWeb = computed(() => (vw?.tt?.dang_chay ? vw.tt.nhan : ''))

async function nap() {
  try {                                                  // bản web: tổng quan của máy chủ trung tâm (components/quan_tri_dia_ban/nguon.ts)
    const d = await qt.get<{ ds: DiaBan[]; tinh: TinhTq[]; loi: string; tren_kho: boolean }>('/tong-quan')
    ds.value = d.ds
    dsTinh.value = d.tinh
    loi.value = d.loi
    trenKho.value = d.tren_kho
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách địa bàn.'
  } finally {
    daNap.value = true
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap() }, { immediate: true })

// ---- mục đang mở (phần sau /quan_tri/ của đường dẫn); mục đã mở giữ nguyên trạng thái khi sang mục khác
const cheDoKho = computed(() => trangThai.khoiDong?.che_do_kho === 'drive')        // khối đăng nhập Kho Drive chỉ có nghĩa ở chế độ kho
const thamSo = computed(() => (route.params as { muc?: string }).muc)
const muc = computed(() => {
  const m = mucTu(thamSo.value)
  return coWeb && !MUC_WEB.includes(m) ? MUC_QUAN_TRI_WEB[0] : m
})
// /quan_tri/<mục lạ> → /quan_tri; /quan_tri/kho (đường dẫn cũ của trang Quản trị kho) → mục đầu của nhóm Kho Drive
watch(thamSo, p => { if ((p || coWeb) && route.path !== duongMuc(muc.value)) void router.replace(duongMuc(muc.value)) }, { immediate: true })
const laMucKho = computed(() => muc.value.startsWith('kho_'))
const theoDiaBan = computed(() => muc.value === 'to' || muc.value === 'bo_ban_do')     // mục sửa địa bàn ĐANG LÀM
const daMo = reactive(new Set<MaMuc>())
watch(muc, m => { daMo.add(m.startsWith('kho_') ? 'kho_thanh_vien' : m) }, { immediate: true })     // nhóm Kho Drive: một thành phần cho cả bốn mục

const coApp = trongApp()
const banGoi = computed(() => !!trangThai.khoiDong?.ban_phat_hanh)
const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const menu = computed<NavigationMenuItem[]>(() => {
  const out: NavigationMenuItem[] = []
  let nhom = ''
  for (const m of MUC) {
    if (coWeb ? !MUC_WEB.includes(m.ma) : m.ma.startsWith('tt_') && !coApp) continue   // nhóm Máy chủ trung tâm: trong app hoặc bản web
    if (m.ma === 'dong_goi' && banGoi.value) continue      // gói: không có mục Đóng gói (cần mã nguồn + Nuitka)
    if (m.nhom && m.nhom !== nhom) out.push({ label: m.nhom, type: 'label' })
    nhom = m.nhom
    out.push({ label: m.nhan, icon: bieuTuong(m.bieu_tuong), to: duongMuc(m.ma), active: muc.value === m.ma })
  }
  return out
})

// bảng thôn và bảng tờ cùng ghi thon.json: lưu ở mục này thì mục kia dựng lại để đọc bản mới
const lanThon = ref(0)
const lanTo = ref(0)
function sauThon() { lanTo.value++; void nap() }
function sauTo() { lanThon.value++; void nap() }

// ---- hộp Thêm xã / phường (mục Xã): tỉnh chọn sẵn là tỉnh của địa bàn đang làm
const moThem = ref(false)
const tinhSan = ref('')
function them() {
  tinhSan.value = nc.value?.dia_ban?.split('/')[0] ?? ''
  moThem.value = true
}
</script>

<template>
  <div class="gtdd-qt">
    <aside class="gtdd-qt__ben" aria-label="Quản trị">
      <div class="gtdd-qt__ten">
        <UIcon :name="bieuTuong('admin_panel_settings')" class="size-6" />
        <div>
          <div class="text-sm font-semibold leading-tight">Quản trị</div>
          <div class="text-xs text-[var(--gtdd-chu-phu)]">{{ coWeb ? 'Bá Nin' : 'GTDD' }} · quản trị viên</div>
        </div>
      </div>
      <UNavigationMenu orientation="vertical" :items="menu" color="neutral" class="gtdd-qt__menu" />
      <div class="mt-auto flex flex-col gap-2">
        <!-- chế độ kho: khối đăng nhập / trạng thái Kho Drive (thanh bên của chương trình đang ẩn ở trang này) -->
        <template v-if="cheDoKho"><USeparator /><KhoiKhoDrive /></template>
        <div v-if="dangChay" class="gtdd-qt__chay" role="status">Đang chạy: {{ v.tt?.nhan }} — chờ xong mới sửa được.</div>
        <div v-else-if="chayWeb" class="gtdd-qt__chay" role="status">Đang chạy: {{ chayWeb }}</div>
        <USeparator />
        <UButton label="Về chương trình" :icon="bieuTuong('arrow_back')" to="/" color="neutral" variant="ghost" class="justify-start" />
      </div>
    </aside>

    <header class="gtdd-qt__dau">
      <ChonDiaBanWeb v-if="coWeb" />
      <ChonDiaBan v-else />
    </header>

    <MucTongQuan v-if="daMo.has('tong_quan')" v-show="muc === 'tong_quan'" :ds="ds" :ds-tinh="dsTinh" :da-nap="daNap"
                 @mo="$router.push(duongMuc($event))" />
    <MucTinh v-if="daMo.has('tinh')" v-show="muc === 'tinh'" :ds="ds" :ds-tinh="dsTinh" :dang-chay="dangChay" @doi="nap" />
    <MucXa v-if="daMo.has('xa')" v-show="muc === 'xa'" :ds="ds" :loi="loi" :tren-kho="trenKho" :da-nap="daNap" :dang-chay="dangChay"
           @doi="nap" @them="them" />
    <!-- thôn của mọi xã: không cần địa bàn đang làm; lưu bảng tờ thì dựng lại (cùng ghi thon.json) -->
    <section v-if="daMo.has('thon') && (coWeb || nc?.co_o_thon)" v-show="muc === 'thon'" class="gtdd-qt-the">
      <MucThon :key="lanThon" :ds-xa="ds" @doi="sauThon" />
    </section>
    <template v-if="nc?.dia_ban">
      <!-- bộ / tờ vừa đổi (thêm, bỏ bộ, đọc xong): bảng Tờ bản đồ có cột bộ đã đọc tờ nên dựng lại -->
      <!-- Nơi làm = Máy chủ trung tâm (trang Cài đặt): bộ / .dgn trên máy chủ, đọc ở máy thợ — chỗ đọc DGN duy nhất (16/11/2026) -->
      <div v-if="daMo.has('bo_ban_do')" v-show="muc === 'bo_ban_do'" :key="nc.dia_ban">
        <KhungNoiLam>
          <MucBoBanDo @doi="lanTo++" />
          <template #trung-tam="{ diaBanId }"><MucBoBanDo :dia-ban-id="diaBanId" @doi="lanTo++" /></template>
        </KhungNoiLam>
      </div>
      <section v-if="daMo.has('to')" v-show="muc === 'to'" class="gtdd-qt-the">
        <MucTo :key="`${nc.dia_ban}:${lanTo}`" :cap-xa="capXa" @doi="sauTo" />
      </section>
    </template>
    <UEmpty v-if="theoDiaBan && daNap && !nc?.dia_ban" :icon="bieuTuong('add_location_alt')" title="Chưa chọn địa bàn"
            description="Thêm hoặc chọn địa bàn trước." variant="naked">
      <template #actions>
        <UButton label="Mở mục Xã / phường" color="neutral" variant="outline" size="sm" :to="duongMuc('xa')" />
      </template>
    </UEmpty>

    <MucKho v-if="daMo.has('kho_thanh_vien')" v-show="laMucKho" :muc="laMucKho ? (muc as MaMucKho) : 'kho_thanh_vien'" />
    <!-- đóng gói: không theo địa bàn (dựng từ mã của thư mục đang chạy) -->
    <MucDongGoi v-if="daMo.has('dong_goi') && !banGoi" v-show="muc === 'dong_goi'" />
    <!-- máy chủ trung tâm: gọi thẳng máy chủ bằng phiên app trao (api/trung-tam.ts) -->
    <MucNguoiDung v-if="daMo.has('tt_nguoi_dung')" v-show="muc === 'tt_nguoi_dung'" />
    <MucThietBi v-if="daMo.has('tt_thiet_bi')" v-show="muc === 'tt_thiet_bi'" />
    <MucNhatKy v-if="daMo.has('tt_nhat_ky')" v-show="muc === 'tt_nhat_ky'" />
    <MucMayChu v-if="daMo.has('tt_may_chu')" v-show="muc === 'tt_may_chu'" />

    <HopThemDiaBan v-model:open="moThem" :tinh-san="tinhSan" :ds-tinh="dsTinh" />
  </div>
</template>

<style scoped>
.gtdd-qt { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
.gtdd-qt__ben { position: fixed; inset: 0 auto 0 0; z-index: 20; display: flex; flex-direction: column; gap: 12px; width: var(--gtdd-quan-tri-rong);
  padding: 14px 12px 12px; overflow: hidden auto; background: var(--gtdd-thanh-ben); border-right: 1px solid var(--gtdd-thanh-ben-vien); }
.gtdd-qt__ten { display: flex; align-items: center; gap: 10px; padding: 2px 8px 10px; border-bottom: 1px solid var(--gtdd-thanh-ben-vien); }
.gtdd-qt__chay { padding: 6px 10px; border-radius: 8px; background: #fef9c3; font-size: 13px; }
.gtdd-qt__dau { display: flex; align-items: center; justify-content: flex-end; gap: .75rem; min-height: 28px; min-width: 0; }
</style>

<!-- Dùng chung cho các mục / tab (thành phần con): khối của mục, bảng UTable trong khối, khung trong tab và bảng nhỏ nhập liệu.
     Khối của mục KHÔNG viền, không lề trong (13/11/2026, người dùng: "bỏ cái viền này đi. Tất cả page thuộc quản trị luôn nhé") — trước
     đó là thẻ viền bo 12 px bọc cả mục, lồng thêm một lớp viền quanh bảng và khung bên trong. -->
<style>
.gtdd-qt-the { display: flex; flex-direction: column; gap: 12px; }
.gtdd-qt-bang { border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang tr.gtdd-qt-dang-lam td, .gtdd-bdl tr.gtdd-qt-dang-lam td { background: var(--gtdd-nen-phu); }
.gtdd-qt-chua { color: var(--gtdd-chu-phu); font-weight: 400; }
.gtdd-qt-bang-nho { align-self: flex-start; max-width: 100%; overflow-x: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang-nho table { border-collapse: collapse; font-size: 14px; }
.gtdd-qt-bang-nho th { padding: 5px 8px; text-align: left; font-size: 12.5px; font-weight: 500; color: var(--gtdd-chu-phu);
  background: var(--gtdd-nen-phu); white-space: nowrap; }
.gtdd-qt-bang-nho td { padding: 3px 8px; border-top: 1px solid var(--gtdd-vien); vertical-align: middle; }
</style>
