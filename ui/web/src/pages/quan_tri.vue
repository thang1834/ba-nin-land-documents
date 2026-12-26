<script setup lang="ts">
// Trang Quản trị — của quản trị viên (12/11/2026): chỉ hiện cho Gmail là quản trị viên máy chủ trung tâm (api/quan-tri-goi.ts).
// 13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … giống admin dashboard. Có phần quản trị cho thành phố, xã, thôn, tờ
// bản đồ" → trang có VỎ RIÊNG: ở đường dẫn này AppShell ẩn thanh bên và hàng đầu của chương trình, trang vẽ thanh bên quản trị (cố định
// bên trái, rộng --gtdd-quan-tri-rong) + hàng đầu (chỉ ô Địa bàn làm việc, dồn phải) + thân mục — không có đường dẫn mục, tiêu đề / mô tả
// mục hay số đếm ở thanh bên (người dùng 13/11/2026: "bỏ đi, cho tất cả các page thuộc /quan_tri"): mục đang mở đã tô ở thanh bên. Cùng
// ngày: "đổi thành /quan_tri …" → đường dẫn /quan_tri (đường dẫn cũ /quan_tri_dia_ban chuyển sang — main.ts); nhóm Kho Drive gỡ 22/11/2026.
// Mục là đường con của trang (/quan_tri/xa — F5 vẫn ở đúng mục; Tổng quan ở /quan_tri; quan-tri.ts MUC, duongMuc). 13/11/2026, người
// dùng: "sao hiện tại vào các page thuộc admin lại truyền parameter nhỉ lẽ ra phải kiểu /quan_tri/tinh chứ" → definePage đặt đường dẫn
// /quan_tri/:muc? cho chính file này; url cũ ?muc=<mục> chuyển sang ở main.ts, mục lạ về /quan_tri. Mọi mục đọc / ghi máy chủ trung tâm:
//   Tổng quan · Tỉnh / thành phố · Xã / phường · Thôn / TDP (16/11/2026, nguồn components/quan_tri_dia_ban/nguon.ts) · Bộ bản đồ (bộ /
//   .dgn trên máy chủ, đọc ở máy thợ — chỗ đọc DGN duy nhất, trang Bản đồ chỉ xem / quy chủ; components/quan_tri_ban_do/MucBoBanDo.vue) ·
//   Tờ bản đồ · Người dùng · Thiết bị · Nhật ký · Hạn lưu (BM-13, 29/11/2026: xóa theo hồ sơ, ảnh đã bàn giao quá 12 tháng). Mục Địa chỉ máy chủ và Đóng gói gỡ cùng giao diện cục bộ 8501 (24/11/2026).
// Các bảng đều là UTable chỉ đọc, sửa qua cột thao tác mở hộp (người dùng: "sử dụng component table với các cột action"); không có
// nút Chọn trong bảng — đổi địa bàn / thôn đang làm ở ô Địa bàn làm việc trên hàng đầu (ChonDiaBanWeb). Mục Tỉnh thêm tỉnh, mục Xã thêm xã
// (chọn tỉnh; nút Cất của dòng xã — cất mềm trên máy chủ, 18/11/2026), mục Thôn làm trên MỌI xã (13/11/2026: trang quản trị chung cho mọi
// địa bàn); Bộ bản đồ và Tờ bản đồ (và hai tab khai báo ở mục Xã) sửa địa bàn ĐANG LÀM — đổi địa bàn thì các mục dựng lại (:key) nên luôn
// đọc đúng dữ liệu của địa bàn mới. Mục đã mở được giữ nguyên khi sang mục khác (v-show); bảng thôn và bảng tờ cùng ghi danh sách thôn
// nên lưu ở mục này thì mục kia dựng lại. Trang miễn cổng địa bàn (máy chủ chưa có địa bàn).
// 18/11/2026 — dải "Đang chạy: …" theo việc mở của địa bàn đang chọn trên máy chủ trung tâm (api/viec-web.ts); việc ở máy thợ / máy chủ
// không khóa sửa nên dải không kèm "chờ xong mới sửa được" và không khóa nút.
// 16/12/2026 (UX-6 — chung/man-hep.ts): cửa sổ dưới 860 px không có thanh bên cố định 248 px, ruột thanh bên
// (quan_tri_dia_ban/ThanhBenQuanTri.vue) thành ngăn trượt USlideover bên trái mở bằng nút ☰ ở hàng đầu của trang; chọn một mục /
// Esc / chạm ngoài thì đóng, vùng trang không chừa lề trái (AppShell). Màn rộng giữ như cũ.
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { NavigationMenuItem } from '@nuxt/ui'
import { LoiApi } from '../api/client'
import { trangThai } from '../api/trang-thai'
import { useViecWeb } from '../api/viec-web'
import { bieuTuong } from '../bieu-tuong'
import ChonDiaBanWeb from '../components/chung/ChonDiaBanWeb.vue'
import { ganDongNganTruot, useManHep } from '../components/chung/man-hep'
import HopThemDiaBan from '../components/quan_tri_dia_ban/HopThemDiaBan.vue'
import MucThon from '../components/quan_tri_dia_ban/MucThon.vue'
import MucTinh from '../components/quan_tri_dia_ban/MucTinh.vue'
import MucTo from '../components/quan_tri_dia_ban/MucTo.vue'
import MucTongQuan from '../components/quan_tri_dia_ban/MucTongQuan.vue'
import MucXa from '../components/quan_tri_dia_ban/MucXa.vue'
import ThanhBenQuanTri from '../components/quan_tri_dia_ban/ThanhBenQuanTri.vue'
import { duongMuc, MUC, mucTu, type DiaBan, type MaMuc, type TinhTq } from '../components/quan_tri_dia_ban/quan-tri'
import KhungDiaBanTt from '../components/may_tho/KhungDiaBanTt.vue'
import MucBoBanDo from '../components/quan_tri_ban_do/MucBoBanDo.vue'
import MucNguoiDung from '../components/quan_tri_trung_tam/MucNguoiDung.vue'
import MucHanLuu from '../components/quan_tri_trung_tam/MucHanLuu.vue'
import MucNhatKy from '../components/quan_tri_trung_tam/MucNhatKy.vue'
import MucThietBi from '../components/quan_tri_trung_tam/MucThietBi.vue'
import { qt } from '../components/quan_tri_dia_ban/nguon'
import { chu } from '../ngon-ngu'

definePage({ path: '/quan_tri/:muc?' })

const route = useRoute()
const router = useRouter()
const nc = computed(() => trangThai.nguCanh)
const ds = ref<DiaBan[]>([])
const dsTinh = ref<TinhTq[]>([])
const loi = ref('')
const daNap = ref(false)

const vw = useViecWeb()
const chayWeb = computed(() => (vw.tt?.dang_chay ? vw.tt.nhan : ''))

async function nap() {
  try {                                                  // tổng quan của máy chủ trung tâm (components/quan_tri_dia_ban/nguon.ts)
    const d = await qt.get<{ ds: DiaBan[]; tinh: TinhTq[] }>('/tong-quan')
    ds.value = d.ds
    dsTinh.value = d.tinh
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : chu('qtb.loi_nap')
  } finally {
    daNap.value = true
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap() }, { immediate: true })

// ---- mục đang mở (phần sau /quan_tri/ của đường dẫn); mục đã mở giữ nguyên trạng thái khi sang mục khác
const thamSo = computed(() => (route.params as { muc?: string }).muc)
const muc = computed(() => mucTu(thamSo.value))
// /quan_tri/<mục lạ> → /quan_tri
watch(thamSo, () => { if (route.path !== duongMuc(muc.value)) void router.replace(duongMuc(muc.value)) }, { immediate: true })
const theoDiaBan = computed(() => muc.value === 'to' || muc.value === 'bo_ban_do' || muc.value === 'tt_han_luu')     // mục sửa địa bàn ĐANG LÀM
const daMo = reactive(new Set<MaMuc>())
watch(muc, m => { daMo.add(m) }, { immediate: true })

// màn hẹp (dưới 860 px): thanh bên thành ngăn trượt, mở bằng nút ☰ ở hàng đầu; chọn mục / đổi bề rộng qua mốc thì đóng (man-hep.ts)
const hep = useManHep()
const moBen = ref(false)
ganDongNganTruot(moBen, hep, () => route.path)

const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const menu = computed<NavigationMenuItem[]>(() => {
  const out: NavigationMenuItem[] = []
  let nhom = ''
  for (const m of MUC) {
    if (m.nhom && m.nhom !== nhom) out.push({ label: chu(m.nhom), type: 'label' })
    nhom = m.nhom
    out.push({ label: chu(m.nhan), icon: bieuTuong(m.bieu_tuong), to: duongMuc(m.ma), active: muc.value === m.ma })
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
    <!-- màn hẹp (dưới 860 px — man-hep.ts): không có thanh bên cố định, ruột thanh bên nằm trong ngăn trượt bên trái, mở bằng nút ☰
         ở hàng đầu; chọn một mục thì đóng -->
    <USlideover v-if="hep" v-model:open="moBen" side="left" :title="chu('qtb.quan_tri')"
                :ui="{ content: 'max-w-[var(--gtdd-thanh-ben-rong)] bg-[var(--gtdd-thanh-ben)]', body: 'flex p-3 sm:p-3' }">
      <template #body>
        <ThanhBenQuanTri :menu="menu" :chay-web="chayWeb" an-ten @chon="moBen = false" />
      </template>
    </USlideover>
    <aside v-else class="gtdd-qt__ben" :aria-label="chu('qtb.quan_tri')">
      <ThanhBenQuanTri :menu="menu" :chay-web="chayWeb" />
    </aside>

    <header class="gtdd-qt__dau">
      <UButton v-if="hep" :icon="bieuTuong('menu')" color="neutral" variant="ghost" square class="mr-auto size-10 justify-center"
               :aria-label="chu('qtb.mo_danh_sach')" @click="moBen = true" />
      <ChonDiaBanWeb />
    </header>

    <MucTongQuan v-if="daMo.has('tong_quan')" v-show="muc === 'tong_quan'" :ds="ds" :ds-tinh="dsTinh" :da-nap="daNap"
                 @mo="$router.push(duongMuc($event))" />
    <MucTinh v-if="daMo.has('tinh')" v-show="muc === 'tinh'" :ds="ds" :ds-tinh="dsTinh" @doi="nap" />
    <MucXa v-if="daMo.has('xa')" v-show="muc === 'xa'" :ds="ds" :loi="loi" :da-nap="daNap" @doi="nap" @them="them" />
    <!-- thôn của mọi xã: không cần địa bàn đang làm; lưu bảng tờ thì dựng lại (cùng ghi thon.json) -->
    <section v-if="daMo.has('thon')" v-show="muc === 'thon'" class="gtdd-qt-the">
      <MucThon :key="lanThon" :ds-xa="ds" @doi="sauThon" />
    </section>
    <template v-if="nc?.dia_ban">
      <!-- bộ / tờ vừa đổi (thêm, bỏ bộ, đọc xong): bảng Tờ bản đồ có cột bộ đã đọc tờ nên dựng lại -->
      <!-- bộ / .dgn trên máy chủ trung tâm, đọc ở máy thợ — chỗ đọc DGN duy nhất (16/11/2026) -->
      <div v-if="daMo.has('bo_ban_do')" v-show="muc === 'bo_ban_do'" :key="nc.dia_ban">
        <KhungDiaBanTt v-slot="{ diaBanId }">
          <MucBoBanDo :dia-ban-id="diaBanId" @doi="lanTo++" />
        </KhungDiaBanTt>
      </div>
      <section v-if="daMo.has('to')" v-show="muc === 'to'" class="gtdd-qt-the">
        <MucTo :key="`${nc.dia_ban}:${lanTo}`" :cap-xa="capXa" @doi="sauTo" />
      </section>
    </template>
    <UEmpty v-if="theoDiaBan && daNap && !nc?.dia_ban" :icon="bieuTuong('add_location_alt')" :title="chu('qttq.chua_chon')"
            :description="chu('qtb.chua_chon_mo_ta')" variant="naked">
      <template #actions>
        <UButton :label="chu('qtb.mo_muc_xa')" color="neutral" variant="outline" size="sm" :to="duongMuc('xa')" />
      </template>
    </UEmpty>

    <!-- máy chủ trung tâm: người dùng, thiết bị, nhật ký (api/trung-tam.ts) -->
    <MucNguoiDung v-if="daMo.has('tt_nguoi_dung')" v-show="muc === 'tt_nguoi_dung'" />
    <MucThietBi v-if="daMo.has('tt_thiet_bi')" v-show="muc === 'tt_thiet_bi'" />
    <MucNhatKy v-if="daMo.has('tt_nhat_ky')" v-show="muc === 'tt_nhat_ky'" />
    <!-- Hạn lưu (BM-13): xóa theo hồ sơ / ảnh đã bàn giao quá 12 tháng của địa bàn đang làm -->
    <div v-if="nc?.dia_ban && daMo.has('tt_han_luu')" v-show="muc === 'tt_han_luu'" :key="`han_luu:${nc.dia_ban}`">
      <KhungDiaBanTt v-slot="{ diaBanId }">
        <MucHanLuu :dia-ban-id="diaBanId" />
      </KhungDiaBanTt>
    </div>

    <HopThemDiaBan v-model:open="moThem" :tinh-san="tinhSan" :ds-tinh="dsTinh" />
  </div>
</template>

<style scoped>
.gtdd-qt { display: flex; flex-direction: column; gap: var(--gtdd-khoang-1-rem); min-width: var(--gtdd-khoang-0); }
.gtdd-qt__ben { position: fixed; inset: var(--gtdd-khoang-0) auto var(--gtdd-khoang-0) var(--gtdd-khoang-0); z-index: var(--gtdd-tang-quan-tri-ben); display: flex; flex-direction: column; gap: var(--gtdd-khoang-12); width: var(--gtdd-quan-tri-rong);
  padding: var(--gtdd-khoang-14) var(--gtdd-khoang-12) var(--gtdd-khoang-12); overflow: hidden auto; background: var(--gtdd-thanh-ben); border-right: var(--gtdd-khoang-1) solid var(--gtdd-thanh-ben-vien); }
.gtdd-qt__dau { display: flex; align-items: center; justify-content: flex-end; gap: var(--gtdd-khoang-0-75-rem); min-height: var(--gtdd-quan-tri-dau-cao-toi-thieu); min-width: var(--gtdd-khoang-0); }
</style>

<!-- Dùng chung cho các mục / tab (thành phần con): khối của mục, bảng UTable trong khối, khung trong tab và bảng nhỏ nhập liệu.
     Khối của mục KHÔNG viền, không lề trong (13/11/2026, người dùng: "bỏ cái viền này đi. Tất cả page thuộc quản trị luôn nhé") — trước
     đó là thẻ viền bo 12 px bọc cả mục, lồng thêm một lớp viền quanh bảng và khung bên trong. -->
<style>
.gtdd-qt-the { display: flex; flex-direction: column; gap: var(--gtdd-khoang-12); }
.gtdd-qt-bang { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); }
.gtdd-qt-bang tr.gtdd-qt-dang-lam td, .gtdd-bdl tr.gtdd-qt-dang-lam td { background: var(--gtdd-nen-phu); }
.gtdd-qt-chua { color: var(--gtdd-chu-phu); font-weight: var(--gtdd-dam-400); }
.gtdd-qt-bang-nho { align-self: flex-start; max-width: var(--gtdd-khoang-100-phan-tram); overflow-x: auto; border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); }
.gtdd-qt-bang-nho table { border-collapse: collapse; font-size: var(--gtdd-co-chu-14); }
.gtdd-qt-bang-nho th { padding: var(--gtdd-khoang-5) var(--gtdd-khoang-8); text-align: left; font-size: var(--gtdd-co-chu-12-5); font-weight: var(--gtdd-dam-500); color: var(--gtdd-chu-phu);
  background: var(--gtdd-nen-phu); white-space: nowrap; }
.gtdd-qt-bang-nho td { padding: var(--gtdd-khoang-3) var(--gtdd-khoang-8); border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien); vertical-align: middle; }
</style>
