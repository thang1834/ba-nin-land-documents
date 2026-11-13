<script setup lang="ts">
// Trang Quản trị — của quản trị viên, không có ở bản đóng gói (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user
// không bao giờ gửi kèm"). 13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … giống admin dashboard. Có phần quản trị cho
// thành phố, xã, thôn, tờ bản đồ" → trang có VỎ RIÊNG: ở đường dẫn này AppShell ẩn thanh bên và hàng đầu của chương trình, trang vẽ
// thanh bên quản trị (cố định bên trái, rộng --gtdd-quan-tri-rong) + hàng đầu (đường dẫn mục · ô Địa bàn làm việc) + thân mục. Cùng
// ngày: "đổi thành /quan_tri, tích hợp cả phần quản trị kho vào đây" → đường dẫn /quan_tri (đường dẫn cũ /quan_tri_dia_ban,
// /quan_tri_kho chuyển sang — main.ts), nhóm Kho Drive ở thanh bên (chỉ khi máy ở chế độ kho; components/quan_tri_kho/MucKho.vue).
// Mục chọn bằng tham số `muc` của đường dẫn (/quan_tri?muc=xa — F5 vẫn ở đúng mục; quan-tri.ts MUC):
//   Tổng quan · Tỉnh / thành phố · Xã / phường · Thôn / TDP · Bộ bản đồ · Tờ bản đồ · [Kho Drive: Địa bàn & thành viên · Việc nền · Khóa ·
//   Chế độ kho]. Bộ bản đồ (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn"): bộ, file .dgn, đọc bản đồ của địa
//   bàn đang làm — trước đó là tab Quản lý bản đồ của trang Bản đồ (components/quan_tri_ban_do/MucBoBanDo.vue, /api/quan-tri-ban-do/…).
// Các bảng đều là UTable chỉ đọc, sửa qua cột thao tác mở hộp (người dùng: "sử dụng component table với các cột action"); không có
// nút Chọn trong bảng — đổi địa bàn / thôn đang làm ở ô Địa bàn làm việc trên hàng đầu. Mọi khai báo địa bàn qua
// /api/quan-tri-dia-ban/…; mục Thôn, Bộ bản đồ và Tờ bản đồ (và hai tab khai báo ở mục Xã) sửa địa bàn ĐANG LÀM — đổi địa bàn thì các mục dựng lại
// (:key) nên luôn đọc đúng file của địa bàn mới. Mục đã mở được giữ nguyên khi sang mục khác (v-show); bảng thôn và bảng tờ cùng ghi
// thon.json nên lưu ở mục này thì mục kia dựng lại. Trang miễn cổng địa bàn (máy mới chưa có địa bàn). Đang chạy việc → máy chủ 423; các
// nút đổi khóa theo trạng thái việc, thanh bên quản trị ghi dòng việc đang chạy.
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import type { BreadcrumbItem, NavigationMenuItem } from '@nuxt/ui'
import { api, LoiApi } from '../api/client'
import { trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { bieuTuong } from '../bieu-tuong'
import { chuThon } from '../components/chung/cap-don-vi'
import ChonDiaBan from '../components/chung/ChonDiaBan.vue'
import KhoiKhoDrive from '../components/chung/KhoiKhoDrive.vue'
import HopThemDiaBan from '../components/quan_tri_dia_ban/HopThemDiaBan.vue'
import MucThon from '../components/quan_tri_dia_ban/MucThon.vue'
import MucTinh from '../components/quan_tri_dia_ban/MucTinh.vue'
import MucTo from '../components/quan_tri_dia_ban/MucTo.vue'
import MucTongQuan from '../components/quan_tri_dia_ban/MucTongQuan.vue'
import MucXa from '../components/quan_tri_dia_ban/MucXa.vue'
import { MUC, mucHien, mucTu, nhomTinh, tenXa, type DiaBan, type MaMuc, type MaMucKho } from '../components/quan_tri_dia_ban/quan-tri'
import MucBoBanDo from '../components/quan_tri_ban_do/MucBoBanDo.vue'
import MucKho from '../components/quan_tri_kho/MucKho.vue'

const DUONG_DAN = '/quan_tri'
const route = useRoute()
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const ds = ref<DiaBan[]>([])
const loi = ref('')
const trenKho = ref(false)
const daNap = ref(false)

async function nap() {
  try {
    const d = await api.get<{ ds: DiaBan[]; loi: string; tren_kho: boolean }>('/api/quan-tri-dia-ban/tong-quan')
    ds.value = d.ds
    loi.value = d.loi
    trenKho.value = d.tren_kho
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách địa bàn.'
  } finally {
    daNap.value = true
  }
}
watch(() => [trangThai.lanDoiNguCanh, nc.value?.dia_ban], () => { void nap() }, { immediate: true })

// ---- mục đang mở (tham số `muc`); mục đã mở giữ nguyên trạng thái khi sang mục khác
const coKho = computed(() => trangThai.khoiDong?.che_do_kho === 'drive')
const muc = computed(() => mucTu(route.query.muc, coKho.value))
const laMucKho = computed(() => muc.value.startsWith('kho_'))
const theoDiaBan = computed(() => muc.value === 'thon' || muc.value === 'to' || muc.value === 'bo_ban_do')     // mục sửa địa bàn ĐANG LÀM
const mucDangMo = computed(() => MUC.find(m => m.ma === muc.value)!)
const daMo = reactive(new Set<MaMuc>())
watch(muc, m => { daMo.add(m.startsWith('kho_') ? 'kho_thanh_vien' : m) }, { immediate: true })     // nhóm Kho Drive: một thành phần cho cả bốn mục
const toi = (m: MaMuc) => ({ path: DUONG_DAN, query: m === 'tong_quan' ? {} : { muc: m } })

const dangChon = computed(() => ds.value.find(d => d.ma === nc.value?.dia_ban))
const capXa = computed(() => dangChon.value?.cap_xa ?? '')
const tenDangLam = computed(() => tenXa({ cap_xa: capXa.value, ten_xa: dangChon.value?.ten_xa ?? nc.value?.ten_xa ?? '' }))
const soCua: Partial<Record<MaMuc, () => number | undefined>> = {
  tinh: () => nhomTinh(ds.value).length || undefined,
  xa: () => ds.value.length || undefined,
  thon: () => dangChon.value?.so_thon || undefined,
  to: () => dangChon.value?.so_to || undefined,
}
const menu = computed<NavigationMenuItem[]>(() => {
  const out: NavigationMenuItem[] = []
  let nhom = ''
  for (const m of mucHien(coKho.value)) {
    if (m.nhom && m.nhom !== nhom) out.push({ label: m.nhom, type: 'label' })
    nhom = m.nhom
    out.push({ label: m.ma === 'thon' ? chuThon(capXa.value) : m.nhan, icon: bieuTuong(m.bieu_tuong), to: toi(m.ma), active: muc.value === m.ma,
      badge: soCua[m.ma]?.() })
  }
  return out
})
const duongDan = computed<BreadcrumbItem[]>(() => [{ label: 'Quản trị', to: toi('tong_quan') }, { label: mucDangMo.value.nhan }])

// bảng thôn và bảng tờ cùng ghi thon.json: lưu ở mục này thì mục kia dựng lại để đọc bản mới
const lanThon = ref(0)
const lanTo = ref(0)
function sauThon() { lanTo.value++; void nap() }
function sauTo() { lanThon.value++; void nap() }

// ---- hộp Thêm địa bàn (mục Xã; mục Tỉnh mở kèm tên tỉnh điền sẵn)
const moThem = ref(false)
const tinhSan = ref('')
function them(tenTinh = '') {
  tinhSan.value = tenTinh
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
          <div class="text-xs text-[var(--gtdd-chu-phu)]">GTDD · quản trị viên</div>
        </div>
      </div>
      <UNavigationMenu orientation="vertical" :items="menu" color="neutral" class="gtdd-qt__menu" />
      <div class="mt-auto flex flex-col gap-2">
        <!-- chế độ kho: khối đăng nhập / trạng thái Kho Drive (thanh bên của chương trình đang ẩn ở trang này) -->
        <template v-if="coKho"><USeparator /><KhoiKhoDrive /></template>
        <div v-if="dangChay" class="gtdd-qt__chay" role="status">Đang chạy: {{ v.tt?.nhan }} — chờ xong mới sửa được khai báo.</div>
        <USeparator />
        <UButton label="Về chương trình" :icon="bieuTuong('arrow_back')" to="/" color="neutral" variant="ghost" class="justify-start" />
      </div>
    </aside>

    <header class="gtdd-qt__dau">
      <UBreadcrumb :items="duongDan" class="min-w-0 flex-1" />
      <ChonDiaBan />
    </header>

    <div>
      <h1 class="text-xl font-semibold">
        {{ muc === 'thon' ? chuThon(capXa) : mucDangMo.nhan }}
        <span v-if="theoDiaBan && nc?.dia_ban" class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— {{ tenDangLam }}, địa bàn đang làm</span>
      </h1>
      <p class="mt-1 text-sm text-[var(--gtdd-chu-phu)]">{{ mucDangMo.mo_ta }}</p>
    </div>

    <MucTongQuan v-if="daMo.has('tong_quan')" v-show="muc === 'tong_quan'" :ds="ds" :da-nap="daNap" @mo="$router.push(toi($event))" />
    <MucTinh v-if="daMo.has('tinh')" v-show="muc === 'tinh'" :ds="ds" :dang-chay="dangChay" @doi="nap" @them-xa="them" />
    <MucXa v-if="daMo.has('xa')" v-show="muc === 'xa'" :ds="ds" :loi="loi" :tren-kho="trenKho" :da-nap="daNap" :dang-chay="dangChay"
           @doi="nap" @them="them()" />
    <template v-if="nc?.dia_ban">
      <section v-if="daMo.has('thon') && nc.co_o_thon" v-show="muc === 'thon'" class="gtdd-qt-the">
        <MucThon :key="`${nc.dia_ban}:${lanThon}`" :cap-xa="capXa" @doi="sauThon" />
      </section>
      <!-- bộ / tờ vừa đổi (thêm, bỏ bộ, đọc xong): bảng Tờ bản đồ có cột bộ đã đọc tờ nên dựng lại -->
      <MucBoBanDo v-if="daMo.has('bo_ban_do')" v-show="muc === 'bo_ban_do'" :key="nc.dia_ban" @doi="lanTo++" />
      <section v-if="daMo.has('to')" v-show="muc === 'to'" class="gtdd-qt-the">
        <MucTo :key="`${nc.dia_ban}:${lanTo}`" :cap-xa="capXa" @doi="sauTo" />
      </section>
    </template>
    <UEmpty v-if="theoDiaBan && daNap && (!nc?.dia_ban || (muc === 'thon' && !nc.co_o_thon))"
            :icon="bieuTuong('add_location_alt')" :title="nc?.dia_ban ? 'Bản này không chia thôn' : 'Chưa chọn địa bàn'"
            :description="nc?.dia_ban ? '' : 'Mục này sửa địa bàn đang làm — thêm hoặc chọn địa bàn ở mục Xã / phường trước.'" variant="naked">
      <template v-if="!nc?.dia_ban" #actions>
        <UButton label="Mở mục Xã / phường" color="neutral" variant="outline" size="sm" :to="toi('xa')" />
      </template>
    </UEmpty>

    <MucKho v-if="coKho && daMo.has('kho_thanh_vien')" v-show="laMucKho" :muc="laMucKho ? (muc as MaMucKho) : 'kho_thanh_vien'" />

    <HopThemDiaBan v-model:open="moThem" :tinh-san="tinhSan" />
  </div>
</template>

<style scoped>
.gtdd-qt { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
.gtdd-qt__ben { position: fixed; inset: 0 auto 0 0; z-index: 20; display: flex; flex-direction: column; gap: 12px; width: var(--gtdd-quan-tri-rong);
  padding: 14px 12px 12px; overflow: hidden auto; background: var(--gtdd-thanh-ben); border-right: 1px solid var(--gtdd-thanh-ben-vien); }
.gtdd-qt__ten { display: flex; align-items: center; gap: 10px; padding: 2px 8px 10px; border-bottom: 1px solid var(--gtdd-thanh-ben-vien); }
.gtdd-qt__chay { padding: 6px 10px; border-radius: 8px; background: #fef9c3; font-size: 13px; }
.gtdd-qt__dau { display: flex; align-items: center; gap: .75rem; min-height: 28px; min-width: 0; }
</style>

<!-- Dùng chung cho các mục / tab (thành phần con): khối của mục, bảng UTable trong khối, khung trong tab và bảng nhỏ nhập liệu.
     Khối của mục KHÔNG viền, không lề trong (13/11/2026, người dùng: "bỏ cái viền này đi. Tất cả page thuộc quản trị luôn nhé") — trước
     đó là thẻ viền bo 12 px bọc cả mục, lồng thêm một lớp viền quanh bảng và khung bên trong. -->
<style>
.gtdd-qt-the { display: flex; flex-direction: column; gap: 12px; }
.gtdd-qt-bang { border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang tr.gtdd-qt-dang-lam td { background: var(--gtdd-nen-phu); }
.gtdd-qt-chua { color: var(--gtdd-chu-phu); font-weight: 400; }
.gtdd-qt-khung { display: flex; flex-direction: column; gap: 10px; padding: 14px; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang-nho { align-self: flex-start; max-width: 100%; overflow-x: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-qt-bang-nho table { border-collapse: collapse; font-size: 14px; }
.gtdd-qt-bang-nho th { padding: 5px 8px; text-align: left; font-size: 12.5px; font-weight: 500; color: var(--gtdd-chu-phu);
  background: var(--gtdd-nen-phu); white-space: nowrap; }
.gtdd-qt-bang-nho td { padding: 3px 8px; border-top: 1px solid var(--gtdd-vien); vertical-align: middle; }
</style>
