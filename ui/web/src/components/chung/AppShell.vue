<script setup lang="ts">
// Vỏ ứng dụng (giao diện chạy dưới /lam-viec/ của máy chủ trung tâm — api/web.ts; giao diện cục bộ 8501 đã gỡ 24/11/2026): khởi động,
// thanh bên, vùng trang. Thẻ chưa có phiên → màn đăng nhập (DangNhapWeb); có phiên → danh sách trang cố định (TRANG_WEB; + Quản trị cho
// quản trị viên, + Cài đặt trong app), địa bàn = danh sách được cấp trên máy chủ (ô ChonDiaBanWeb), thanh bên có Gmail + Đăng xuất. Hết
// phiên giữa chừng (401 ở bất kỳ lời gọi nào) → về màn đăng nhập. Trong app Bá Nin (trongApp): phiên do app trao (không localStorage); app
// chưa có phiên → màn đăng nhập chỉ có nút xin app đăng nhập.
// Trang chỉ vẽ sau khi khởi động xong. Thanh bên mở thì ĐẨY vùng trang sang phải (lề trái = bề rộng thanh bên), thu gọn thì lề 60 px.
// Hàng đầu vùng trang (thành phần Nuxt UI), dồn về bên phải: ô Địa bàn làm việc (nút ghi xã · thôn đang làm, bấm mở khung chọn; chỗ DUY
// NHẤT đổi địa bàn, thôn), nút Tìm trang + UKbd Ctrl K mở UCommandPalette (gõ vài chữ của tên trang rồi Enter). 18/11/2026 (phím tắt chung
// — api/phim-trang.ts): Ctrl K có thêm nhóm "Trang này" (lệnh trang khai bằng usePhimTrang), mục trang ghi phím g + chữ; `?` mở hộp Phím
// tắt (HopPhimTat — nút mở ở trang Hỏi đáp); g rồi chữ sang trang; Ctrl/⌘ S chạy lệnh Lưu của trang (không có thì chỉ chặn hộp Lưu trang
// của trình duyệt). Đang khởi động: khung chờ USkeleton; khởi động lỗi: UError + nút Tải lại trang.
// Có bản mới (api/ban-web.ts — máy chủ trung tâm đã lên bản dựng khác trang đang chạy): trang không còn việc dở (conViecDo) thì tự tải
// lại ngầm (tab vừa hiện lại, hoặc người dùng đang rảnh); chỉ khi chưa tải được (banWeb.bao) mới hiện thông báo nổi "Có bản mới" không tự
// tắt, nút Tải lại (19/11/2026).
// 28/11/2026 (tìm toàn cục — tim-toan-cuc.ts): đã chọn địa bàn mà gõ từ 2 ký tự thì Ctrl K hiện thêm nhóm hồ sơ (Tiếp nhận, Nhập đơn, Rà
// soát OCR, Sổ theo dõi) theo mã GCN / tờ–thửa / tên chủ dưới các nhóm trang; chọn một dòng là sang đúng trang, mở đúng mục.
// 15/12/2026 (#1046/#1047): chuỗi của vỏ qua khóa i18n (ngon-ngu.ts, khu vực mẫu), hàng đầu có nút chuyển ngôn ngữ +
// sáng/tối và luôn hiện khi đã khởi động (trừ trang Quản trị) để nút luôn với tới được.
// 29/11/2026 (UX-6 — man-hep.ts): cửa sổ dưới 860 px thì vùng trang không chừa lề thanh bên, đệm hai bên 16 px; hàng đầu luôn hiện, đầu
// hàng là nút ☰ "Mở danh sách trang" (mở ngăn trượt của ThanhBen); đổi bề rộng qua mốc thì thanh bên / ngăn trượt đóng lại.
// 16/12/2026 (UX-6): trang Quản trị cũng vậy — thanh bên riêng 248 px thành ngăn trượt của chính trang (pages/quan_tri.vue), vùng
// trang bỏ lề trái ở màn hẹp như mọi trang.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { defineShortcuts, useToast } from '@nuxt/ui/composables'
import { LoiApi } from '../../api/client'
import { baoBanDoNgoaiTuyen } from '../../api/app-ba-nin'
import { banWeb, ganTheoDoiBanWeb, maBanTrang } from '../../api/ban-web'
import { themTrangQuanTri } from '../../api/quan-tri-goi'
import { coNgoaiTuyen, dangKySw, luuVo, ngoaiTuyen, tepDaTai } from '../../api/ngoai-tuyen'
import { taiSanBanDo } from '../../api/tai-san-ban-do'
import { layPhien, trungTam, type DiaBanTt } from '../../api/trung-tam'
import { CAU_CHUA_CO_DIA_BAN } from '../../api/dia-ban-tt'
import { trongApp as laTrongApp } from '../../api/app-ba-nin'
import { chonDiaBanDau, chuyenPhienCu, GOC_WEB, khoiDongWeb, napNguoiWeb, nguCanhWeb, phienWeb, themTrangCaiDat, web } from '../../api/web'
import { ganToast } from '../../api/thong-bao'
import { chayLuu, laPhimHoi, moHopPhim, phimTrang, useBatPhim } from '../../api/phim-trang'
import { hienPhim, PHIM_CHUNG_K, PHIM_NHAY_TRANG } from '../../api/bang-phim'
import { datNguCanh, tenNhomTrang, tenTrang, trangCuaDuong, trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import ChonDiaBanWeb from './ChonDiaBanWeb.vue'
import DangNhapWeb from './DangNhapWeb.vue'
import TaiKhoanWeb from './TaiKhoanWeb.vue'
import { khongDau } from './chu'
import { gonChu, type KetQuaTim, nhomKetQua, taoBoTim, TIM_TOI_THIEU } from './tim-toan-cuc'
import { conViecDo } from './hoi-roi-trang'
import { ganDongNganTruot, useManHep } from './man-hep'
import { chu, dinhDangNgayGio } from '../../ngon-ngu'
import HopPhimTat from './HopPhimTat.vue'
import NutNgonNguCheDo from './NutNgonNguCheDo.vue'
import KhungCho from './KhungCho.vue'
import ThanhBen from './ThanhBen.vue'
import TrangKhongCo from '../../pages/[...duong_dan].vue'

const toast = useToast()
ganToast(toast)
const sanSang = ref(false)
const loi = ref('')
const maLoi = ref(0)                                         // mã HTTP của lỗi khởi động (0: không tới được máy chủ)
const moThanhBen = ref(false)                                // luôn thu gọn mỗi lần tải trang (01 mục 3.1, D.87)
const moTim = ref(false)
const route = useRoute()
const router = useRouter()
const hep = useManHep()
ganDongNganTruot(moThanhBen, hep, () => route.path)

const dsTrang = computed(() => trangThai.khoiDong?.trang ?? [])
const trang = computed(() => trangCuaDuong(dsTrang.value, route.path))
// Trang có file .vue trong bản dựng chung nhưng máy chủ không đưa vào danh sách của bản này (Đổi tên theo
// mã GCN ở bản không chạy OCR): gõ thẳng đường dẫn thì ra trang 404, không vẽ vỏ trang mà mọi lời gọi máy chủ đều 404. Bản một trang
// (danh sách chỉ một trang) để nguyên.
const khongCoTrang = computed(() => !trang.value && dsTrang.value.length > 1)
// Trang Quản trị là giao diện quản trị RIÊNG (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt"): ở trang đó ẩn
// thanh bên và hàng đầu của chương trình — trang tự vẽ thanh bên quản trị (rộng --gtdd-quan-tri-rong) và hàng đầu của nó. Thanh bên chỉ
// ẩn bằng v-show: vẫn theo dõi việc đang chạy (thông báo nổi khi việc xong) và đăng nhập kho. Ctrl K vẫn mở Tìm trang.
const voQuanTri = computed(() => trang.value?.ma === 'quan_tri')
const coODiaBan = computed(() => !!trangThai.nguCanh?.co_o_dia_ban)
type MucTim = { label: string; khong_dau: string; icon?: string; to?: string; kbds?: string[]; onSelect?: () => void }
const nhomTim = computed(() => {
  const out: { id: string; label: string; items: MucTim[] }[] = []
  // lệnh của trang đang mở (bấm = bấm nút của trang) đứng đầu
  const lenh = phimTrang.value.filter(p => p.chay).map((p): MucTim => ({ label: p.nhan, khong_dau: khongDau(p.nhan), icon: p.icon, kbds: hienPhim(p.kbds ?? []),
    onSelect: () => { moTim.value = false; p.chay!() } }))
  if (lenh.length) out.push({ id: '_trang_nay', label: chu('vo.trang_nay'), items: lenh })
  for (const t of dsTrang.value) {
    const muc: MucTim = { label: tenTrang(t), khong_dau: khongDau(tenTrang(t)) + ' ' + khongDau(t.tieu_de), icon: bieuTuong(t.bieu_tuong), to: t.duong_dan, kbds: hienPhim(PHIM_NHAY_TRANG[t.ma] ?? []) }
    const n = out.find(x => x.id === t.nhom)
    if (n) n.items.push(muc)
    else out.push({ id: t.nhom, label: tenNhomTrang(t), items: [muc] })
  }
  return out
})
const coTim = computed(() => dsTrang.value.length > 1)
const TIM = { fuseOptions: { keys: ['label', 'khong_dau'], ignoreLocation: true, threshold: 0.3 } }    // gõ không dấu vẫn ra trang
// tìm hồ sơ của địa bàn đang làm (tim-toan-cuc.ts): mỗi lần ô tìm / địa bàn đổi; đóng bảng thì thôi
const tuTim = ref('')
const boTim = taoBoTim((id, q, huy) => trungTam.get<KetQuaTim>(`/api/v1/dia-ban/${id}/tim`, { q }, { huy, thuLai: false }))
const diaBanTim = computed(() => web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id ?? null)
const timHoSo = computed(() => diaBanTim.value != null && gonChu(tuTim.value).length >= TIM_TOI_THIEU)
watch([tuTim, diaBanTim], ([q, id]) => boTim.dat(id, q))
watch(moTim, mo => { if (!mo) tuTim.value = '' })
onBeforeUnmount(boTim.dung)
const nhomTimDu = computed(() => [...nhomTim.value, ...(timHoSo.value ? nhomKetQua(boTim.tt.ketQua, dsTrang.value, boTim.tt.loi) : [])])
// g rồi chữ: sang trang (không đang gõ trong ô); Ctrl/⌘ S: Lưu của trang (cả khi đang gõ trong ô). `?` (hộp Phím tắt) bắt riêng ở
// `hoiPhim` dưới: chạy cả khi đang gõ trong ô một dòng (laPhimHoi)
const phimVo = computed(() => {
  const out: Record<string, unknown> = {
    [PHIM_CHUNG_K.tim.join('_')]: { usingInput: true, handler: () => { if (coTim.value) moTim.value = !moTim.value } },
    [PHIM_CHUNG_K.luu.join('_')]: { usingInput: true, handler: () => { chayLuu() } },
  }
  for (const t of dsTrang.value) {
    const k = PHIM_NHAY_TRANG[t.ma]
    if (k && dsTrang.value.length > 1) out[k.join('-')] = () => { if (sanSang.value) void router.push(t.duong_dan) }
  }
  return out
})
defineShortcuts(phimVo as never)
function hoiPhim(e: KeyboardEvent) {
  if (!sanSang.value || !laPhimHoi(e, document.activeElement)) return
  e.preventDefault()
  moHopPhim.value = !moHopPhim.value
}
useBatPhim(hoiPhim)

// Máy chủ chưa có địa bàn nào (chỉ quản trị viên qua được khởi động): trang cần địa bàn thay bằng lời dẫn sang trang Quản trị.
const chuaCoDiaBanWeb = computed(() => sanSang.value && !web.dsDiaBan.length && !!trang.value?.can_dia_ban)

/** Khởi động: thẻ có phiên → đọc địa bàn được cấp trên máy chủ, chọn địa bàn mở lần trước. Hết phiên (401) → màn đăng nhập. */
async function khoiDongBanWeb() {
  document.title = 'Bá Nin'                              // màn đăng nhập: thẻ trình duyệt không ghi tên mặc định của index.html
  loi.value = ''
  sanSang.value = false
  const trongApp = laTrongApp()
  // trong app: phiên của app (lệnh phien_trung_tam); trình duyệt: dấu đăng nhập (chuỗi phiên trong cookie HttpOnly) — chuỗi phiên của
  // giao diện cũ còn trong localStorage thì đổi sang cookie trước (web.ts chuyenPhienCu)
  if (!trongApp) {
    try {
      await chuyenPhienCu()
    } catch (e) {
      loi.value = e instanceof LoiApi ? e.loi : chu('vo.khong_toi_duoc_may_chu')
      maLoi.value = e instanceof LoiApi ? e.status : 0
      return
    }
  }
  if (trongApp ? !(await layPhien(true)) : !phienWeb()) {
    web.canDangNhap = true
    return
  }
  web.canDangNhap = false
  napNguoiWeb()
  await layPhien(true)
  try {
    trangThai.khoiDong = khoiDongWeb()
    if (trongApp) web.email = (await trungTam.get<{ nguoi: { email: string } }>('/api/v1/toi')).nguoi.email
    web.dsDiaBan = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
    datNguCanh(nguCanhWeb(chonDiaBanDau(web.dsDiaBan)), false)
    await themTrangQuanTri()                             // Gmail quản trị viên máy chủ trung tâm: thêm trang Quản trị
    themTrangCaiDat()                                    // trong app: trang Cài đặt (khối App Bá Nin)
    // chưa có địa bàn nào: người thường dừng ở câu báo; quản trị viên vẫn vào được để thêm xã đầu tiên ở trang Quản trị (17/11/2026)
    if (!web.dsDiaBan.length && !dsTrang.value.some(t => t.ma === 'quan_tri')) {
      loi.value = chu(CAU_CHUA_CO_DIA_BAN)
      maLoi.value = 403
      return
    }
    sanSang.value = true
  } catch (e) {
    if (e instanceof LoiApi && e.status === 401) return     // trung-tam.ts đã bỏ phiên → màn đăng nhập
    loi.value = e instanceof LoiApi ? e.loi : chu('vo.khong_toi_duoc_may_chu')
    maLoi.value = e instanceof LoiApi ? e.status : 0
  }
}
// Bản đồ không cần mạng trong cửa sổ app (19/11/2026 — api/ngoai-tuyen.ts): mở có mạng thì đăng ký service worker, tải sẵn bản đồ của
// địa bàn đang chọn (và lại khi đổi địa bàn), lưu khung trang + trang Bản đồ, rồi báo app (mất mạng lúc mở app → vào thẳng trang Bản đồ).
// Đang xem bản lưu (mất mạng) thì không tải.
async function chuanBiNgoaiTuyen() {
  if (!coNgoaiTuyen() || ngoaiTuyen.luc) return
  const db = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)
  if (!db) return
  try {
    await dangKySw()
    await taiSanBanDo(db.id)
    await import('../../pages/ban_do.vue')              // chunk của trang Bản đồ (và thư viện bản đồ) có trong khung trang lưu
    await luuVo(maBanTrang(), GOC_WEB, tepDaTai(GOC_WEB))
    await baoBanDoNgoaiTuyen(new Date().toISOString())
  } catch { /* mất mạng giữa chừng: lần mở sau tải tiếp */ }
}
watch(() => (sanSang.value ? trangThai.nguCanh?.dia_ban ?? '' : ''), ma => { if (ma) void chuanBiNgoaiTuyen() })
const lucLuu = computed(() => {
  const d = new Date(ngoaiTuyen.luc)
  return Number.isNaN(d.getTime()) ? '' : dinhDangNgayGio(d, { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' })
})

// hết phiên giữa chừng: bỏ trang đang mở (dữ liệu của phiên cũ); đăng nhập xong (phiên vừa ghi) thì khởi động lại. 18/11/2026: trước đó
// màn đăng nhập phát `xong` sau khi ghi phiên — lúc đó nó đã bị gỡ (canDangNhap = false), Vue bỏ sự kiện của thành phần đã gỡ → vỏ treo ở
// "Đang mở giao diện…" tới khi F5.
watch(() => web.canDangNhap, can => {
  if (can) sanSang.value = false
  else void khoiDongBanWeb()
})

// so mã bản dựng của trang với máy chủ (api/ban-web.ts); có bản mới → tự tải lại ngầm khi được, chưa được → thông báo nổi không tự tắt,
// nút Tải lại
const thoiTheoDoiBan = ganTheoDoiBanWeb({ conViecDo })
onBeforeUnmount(thoiTheoDoiBan)
watch(() => banWeb.bao, bao => {
  if (!bao) return
  toast.add({ id: 'ban-web-moi', title: chu('vo.co_ban_moi'), description: chu('vo.co_ban_moi_mo_ta'),
    icon: 'material-symbols-light:autorenew', duration: 0,
    actions: [{ label: chu('vo.tai_lai'), color: 'neutral', variant: 'outline', size: 'sm', onClick: () => taiLai() }] })
})

onMounted(() => { void khoiDongBanWeb() })

function taiLai() {
  window.location.reload()
}
</script>

<template>
  <DangNhapWeb v-if="web.canDangNhap" />
  <div v-else class="gtdd-vo">
    <ThanhBen v-if="sanSang" v-show="!voQuanTri" v-model:mo="moThanhBen" :hep="hep" />
    <main class="gtdd-vo__trang" :class="{ 'gtdd-vo__trang--mo': moThanhBen && !voQuanTri && !hep, 'gtdd-vo__trang--quan-tri': voQuanTri }">
      <header v-if="sanSang && !voQuanTri" class="gtdd-vo__dau">
        <UButton v-if="hep" :icon="bieuTuong('menu')" color="neutral" variant="ghost" square class="mr-auto size-10 justify-center"
                 :aria-label="chu('vo.mo_danh_sach_trang')" @click="moThanhBen = true" />
        <ChonDiaBanWeb v-if="coODiaBan" />
        <UButton v-if="coTim" :label="chu('vo.tim_trang')" :icon="bieuTuong('search')" color="neutral" variant="outline" size="sm"
                 @click="moTim = true">
          <template #trailing><span class="flex items-center gap-0.5"><UKbd v-for="k in hienPhim(PHIM_CHUNG_K.tim)" :key="k" :value="k" size="sm" /></span></template>
        </UButton>
        <NutNgonNguCheDo />
      </header>
      <UAlert v-if="ngoaiTuyen.luc" color="warning" variant="subtle" :icon="bieuTuong('link_off')" :title="chu('vo.khong_co_mang')"
              :description="chu('vo.xem_ban_do_luu', { luc: lucLuu ? chu('vo.xem_ban_do_luu_luc', { luc: lucLuu }) : '' })" />
      <UError v-if="loi" as="section" :icon="bieuTuong('error')" :clear="false" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]"
              :error="{ statusCode: maLoi || undefined, statusMessage: chu('vo.khong_mo_duoc'), message: loi }"
              :ui="{ statusMessage: 'text-2xl sm:text-3xl', message: 'text-base max-w-2xl' }">
        <template #links>
          <UButton :label="chu('vo.tai_lai_trang')" :icon="bieuTuong('doc_lai')" color="primary" size="lg" @click="taiLai" />
          <TaiKhoanWeb />
        </template>
      </UError>
      <KhungCho v-else-if="!sanSang" kieu="bang" :cau="chu('vo.dang_mo')" />
      <TrangKhongCo v-if="sanSang && khongCoTrang" />
      <UEmpty v-else-if="chuaCoDiaBanWeb" :icon="bieuTuong('add_location_alt')" :title="chu('vo.chua_co_dia_ban')"
              :description="chu('vo.them_xa_dau')" variant="naked" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]">
        <template #actions>
          <UButton :label="chu('vo.mo_quan_tri')" color="primary" to="/quan_tri/xa" />
        </template>
      </UEmpty>
      <RouterView v-else-if="sanSang" />
    </main>
    <HopPhimTat v-if="sanSang" v-model:mo="moHopPhim" :ds-trang="dsTrang" :ten-trang="trang ? tenTrang(trang) : undefined" />
    <UModal v-if="coTim" v-model:open="moTim" :title="chu('vo.tim_trang')" :description="chu('vo.tim_trang_mo_ta')"
            :ui="{ content: 'sm:max-w-xl' }">
      <template #content>
        <UCommandPalette v-model:search-term="tuTim" :groups="nhomTimDu" :fuse="TIM" :loading="timHoSo && boTim.tt.dang"
                         :placeholder="chu(diaBanTim != null ? 'vo.tim_day' : 'vo.tim_ngan')" :icon="bieuTuong('search')"
                         close class="h-96" @update:model-value="moTim = false" @update:open="moTim = $event">
          <template v-if="timHoSo" #empty>
            <p class="py-6 text-center text-sm text-muted">{{ boTim.tt.dang ? chu('vo.dang_tim') : chu('vo.khong_thay', { tu: gonChu(tuTim) }) }}</p>
          </template>
        </UCommandPalette>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
/* Vùng trang là một cột: dải cảnh báo của vỏ và thân trang cùng bề rộng, cách nhau 1rem (không trộn mb-* lẻ) */
.gtdd-vo__trang { display: flex; flex-direction: column; gap: var(--gtdd-khoang-1-rem); margin-left: var(--gtdd-dai-thu-gon); padding: var(--gtdd-khoang-0-75-rem) var(--gtdd-khoang-1-5-rem) var(--gtdd-khoang-2-rem);
  min-height: var(--gtdd-vo-trang-cao-toi-thieu); min-width: var(--gtdd-khoang-0); }
/* hàng đầu cao 28 px + khe 1rem − đệm trên bớt .75rem = thân trang thấp xuống 32 px so với trước (các calc(100vh − …) đã cộng 32) */
.gtdd-vo__dau { display: flex; align-items: center; justify-content: flex-end; gap: var(--gtdd-khoang-0-75-rem); min-height: var(--gtdd-vo-dau-cao-toi-thieu); min-width: var(--gtdd-khoang-0); }
.gtdd-vo__trang--mo { margin-left: var(--gtdd-thanh-ben-rong); }
.gtdd-vo__trang--quan-tri { margin-left: var(--gtdd-quan-tri-rong); }
/* màn hẹp (man-hep.ts): không có dải thanh bên (kể cả thanh bên Quản trị 248 px — thành ngăn trượt) — vùng trang sát mép, đệm 16 px;
   hàng đầu cao 40 px (nút ☰) */
@media (max-width: 859px) {
  .gtdd-vo__trang { margin-left: var(--gtdd-khoang-0); padding-left: var(--gtdd-khoang-1-rem); padding-right: var(--gtdd-khoang-1-rem); }
  .gtdd-vo__dau { min-height: var(--gtdd-vo-dau-hep-cao-toi-thieu); gap: var(--gtdd-khoang-0-5-rem); }
}
</style>
