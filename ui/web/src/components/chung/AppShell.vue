<script setup lang="ts">
// Vỏ ứng dụng: khởi động (danh sách trang, ngữ cảnh; tự chọn địa bàn đầu khi chưa ghi — POST, không GET có tác dụng phụ), thanh bên,
// dải cảnh báo "đổi ở tab khác", nhắc tải lại khi máy chủ lên bản giao diện mới, thông báo "Đã cập nhật giao diện bản mới" sau
// khi sửa .py → F5 (api/nap-lai.ts), dải đỏ "Mất kết nối với máy chủ — đang thử lại…" (api/viec.ts ketNoi: mấy nhịp hỏi trạng thái
// việc liên tiếp không tới được máy chủ; dính đầu vùng trang để cuộn xuống vẫn thấy, tự mất khi nối lại), dải vàng "Việc … đã bị ngắt"
// (việc đang chạy thì máy chủ tắt / khởi động lại; hiện tới khi bấm đóng), vùng trang. Trang chỉ vẽ sau khi khởi động xong (mọi
// yêu cầu của trang đã mang ngữ cảnh). Thanh bên mở thì ĐẨY vùng trang sang phải (lề trái = bề rộng thanh bên), thu gọn thì lề 60 px.
// Chế độ kho: trạng thái khối Kho Drive nạp ngay lúc khởi động (ô Địa bàn ở hàng đầu ẩn khi chưa đăng nhập — 01 mục 3.2).
// Hàng đầu vùng trang (thành phần Nuxt UI), dồn về bên phải: ô Địa bàn làm việc (ChonDiaBan — nút ghi xã · thôn đang làm, bấm mở khung
// chọn tỉnh / xã / thôn; từ 12/11/2026 đây là chỗ DUY NHẤT đổi địa bàn, thôn — khối ở thanh bên đã bỏ), nút Tìm trang + UKbd Ctrl K mở
// UCommandPalette (gõ vài chữ của tên trang rồi Enter; bản một trang không có nút này). Không có gì để hiện (bản chỉ Đổi tên theo mã
// GCN: không ô địa bàn, không nút tìm) thì bỏ cả hàng. 18/11/2026 (phím tắt chung — api/phim-trang.ts): Ctrl K có thêm nhóm "Trang này"
// (lệnh trang khai bằng usePhimTrang), mục trang ghi phím g + chữ; `?` mở hộp Phím tắt (HopPhimTat — nút bàn phím ở hàng đầu bỏ 19/11/2026, nút mở ở trang Hỏi đáp); g rồi chữ sang trang; Ctrl/⌘ S
// chạy lệnh Lưu của trang (không có thì chỉ chặn hộp Lưu trang của trình duyệt). Đang khởi động: khung chờ USkeleton; khởi động lỗi:
// UError + nút Tải lại trang.
// Bản web (api/web.ts — trang dưới /lam-viec/ của máy chủ trung tâm): không gọi máy chủ giao diện trên máy. Thẻ chưa có phiên → màn
// đăng nhập (DangNhapWeb); có phiên → danh sách trang cố định (TRANG_WEB; + Quản trị cho quản trị viên), địa bàn = danh sách được cấp
// trên máy chủ (ô ChonDiaBanWeb),
// thanh bên có Gmail + Đăng xuất. Hết phiên giữa chừng (401 ở bất kỳ lời gọi nào) → về màn đăng nhập.
// Bản web trong app Bá Nin 0.7.0 (trongAppWeb): phiên do app trao (không localStorage); app chưa có phiên → màn đăng nhập của bản web
// chỉ có nút xin app đăng nhập; có thêm trang Cài đặt (khối App Bá Nin).
// Bản web có bản mới (api/ban-web.ts — máy chủ trung tâm đã lên bản dựng khác trang đang chạy): trang không còn việc dở (conViecDo)
// thì tự tải lại ngầm (tab vừa hiện lại, hoặc người dùng đang rảnh); chỉ khi chưa tải được (banWeb.bao) mới hiện thông báo nổi
// "Có bản mới" không tự tắt, nút Tải lại (19/11/2026).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { defineShortcuts, useToast } from '@nuxt/ui/composables'
import { api, LoiApi } from '../../api/client'
import { baoBanDoNgoaiTuyen } from '../../api/app-ba-nin'
import { banWeb, ganTheoDoiBanWeb, maBanTrang } from '../../api/ban-web'
import { napKho } from '../../api/kho'
import { themTrangCaiDat } from '../../api/noi-lam'
import { themTrangQuanTri } from '../../api/quan-tri-goi'
import { GOC_WEB, laWeb } from '../../api/la-web'
import { coNgoaiTuyen, dangKySw, luuVo, ngoaiTuyen, tepDaTai } from '../../api/ngoai-tuyen'
import { taiSanBanDo } from '../../api/tai-san-ban-do'
import { layPhien, trungTam, type DiaBanTt } from '../../api/trung-tam'
import { CAU_CHUA_CO_DIA_BAN } from '../../api/noi-lam'
import { chonDiaBanDau, khoiDongWeb, napNguoiWeb, nguCanhWeb, phienWeb, trongAppWeb, web } from '../../api/web'
import { CAU_CAN_KHOI_DONG_LAI, CAU_NAP_LAI, CAU_NAP_LAI_LOI, vuaNapLai } from '../../api/nap-lai'
import { ganToast, thongBao } from '../../api/thong-bao'
import { CHU_TRANG, chayLuu, laPhimHoi, moHopPhim, phimTrang } from '../../api/phim-trang'
import { datNguCanh, trangCuaDuong, trangThai, type KhoiDong, type NguCanh } from '../../api/trang-thai'
import { CAU_MAT_KET_NOI, CAU_MAT_KET_NOI_GIAI_THICH, CAU_VIEC_NGAT, ketNoi, tieuDeViecNgat } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import ChonDiaBan from './ChonDiaBan.vue'
import ChonDiaBanWeb from './ChonDiaBanWeb.vue'
import DangNhapWeb from './DangNhapWeb.vue'
import TaiKhoanWeb from './TaiKhoanWeb.vue'
import { khongDau } from './chu'
import { conViecDo } from './hoi-roi-trang'
import ContextChangedBanner from './ContextChangedBanner.vue'
import HopPhimTat from './HopPhimTat.vue'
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

const dsTrang = computed(() => trangThai.khoiDong?.trang ?? [])
const trang = computed(() => trangCuaDuong(dsTrang.value, route.path))
// Trang có file .vue trong bản dựng chung nhưng máy chủ không đưa vào danh sách của bản này (Quản trị kho ở bản đóng gói, Đổi tên theo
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
  const lenh = phimTrang.value.filter(p => p.chay).map((p): MucTim => ({ label: p.nhan, khong_dau: khongDau(p.nhan), icon: p.icon, kbds: p.kbds,
    onSelect: () => { moTim.value = false; p.chay!() } }))
  if (lenh.length) out.push({ id: '_trang_nay', label: 'Trang này', items: lenh })
  for (const t of dsTrang.value) {
    const chu = CHU_TRANG[t.ma]
    const muc: MucTim = { label: t.tieu_de, khong_dau: khongDau(t.tieu_de), icon: bieuTuong(t.bieu_tuong), to: t.duong_dan, kbds: chu ? ['g', chu] : undefined }
    const n = out.find(x => x.id === t.nhom)
    if (n) n.items.push(muc)
    else out.push({ id: t.nhom, label: t.nhom, items: [muc] })
  }
  return out
})
const coTim = computed(() => dsTrang.value.length > 1)
const TIM = { fuseOptions: { keys: ['label', 'khong_dau'], ignoreLocation: true, threshold: 0.3 } }    // gõ không dấu vẫn ra trang
// g rồi chữ: sang trang (không đang gõ trong ô); Ctrl/⌘ S: Lưu của trang (cả khi đang gõ trong ô). `?` (hộp Phím tắt) bắt riêng ở
// `hoiPhim` dưới: chạy cả khi đang gõ trong ô một dòng (laPhimHoi)
const phimVo = computed(() => {
  const out: Record<string, unknown> = {
    meta_k: { usingInput: true, handler: () => { if (coTim.value) moTim.value = !moTim.value } },
    meta_s: { usingInput: true, handler: () => { chayLuu() } },
  }
  for (const t of dsTrang.value) {
    const chu = CHU_TRANG[t.ma]
    if (chu && dsTrang.value.length > 1) out[`g-${chu}`] = () => { if (sanSang.value) void router.push(t.duong_dan) }
  }
  return out
})
defineShortcuts(phimVo as never)
function hoiPhim(e: KeyboardEvent) {
  if (!sanSang.value || !laPhimHoi(e, document.activeElement)) return
  e.preventDefault()
  moHopPhim.value = !moHopPhim.value
}
onMounted(() => window.addEventListener('keydown', hoiPhim))
onBeforeUnmount(() => window.removeEventListener('keydown', hoiPhim))

const coWeb = laWeb()
// Bản web, máy chủ chưa có địa bàn nào (chỉ quản trị viên qua được khởi động): trang cần địa bàn thay bằng lời dẫn sang trang Quản trị.
const chuaCoDiaBanWeb = computed(() => coWeb && sanSang.value && !web.dsDiaBan.length && !!trang.value?.can_dia_ban)

/** Khởi động bản web: thẻ có phiên → đọc địa bàn được cấp trên máy chủ, chọn địa bàn mở lần trước. Hết phiên (401) → màn đăng nhập. */
async function khoiDongBanWeb() {
  document.title = 'Bá Nin'                              // màn đăng nhập: thẻ trình duyệt không ghi tên mặc định của index.html
  loi.value = ''
  sanSang.value = false
  const trongApp = trongAppWeb()
  // trong app: phiên của app (lệnh phien_trung_tam); trình duyệt: phiên nhớ trên máy (localStorage) hoặc của thẻ (mã ghép)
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
    await themTrangCaiDat()                              // trong app: trang Cài đặt (khối App Bá Nin)
    // chưa có địa bàn nào: người thường dừng ở câu báo; quản trị viên vẫn vào được để thêm xã đầu tiên ở trang Quản trị (17/11/2026)
    if (!web.dsDiaBan.length && !dsTrang.value.some(t => t.ma === 'quan_tri')) {
      loi.value = CAU_CHUA_CO_DIA_BAN
      maLoi.value = 403
      return
    }
    sanSang.value = true
  } catch (e) {
    if (e instanceof LoiApi && e.status === 401) return     // trung-tam.ts đã bỏ phiên → màn đăng nhập
    loi.value = e instanceof LoiApi ? e.loi : 'Không tới được máy chủ — kiểm mạng rồi tải lại trang (F5).'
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
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' })
})

// hết phiên giữa chừng: bỏ trang đang mở (dữ liệu của phiên cũ); đăng nhập xong (phiên vừa ghi) thì khởi động lại. 18/11/2026: trước đó
// màn đăng nhập phát `xong` sau khi ghi phiên — lúc đó nó đã bị gỡ (canDangNhap = false), Vue bỏ sự kiện của thành phần đã gỡ → vỏ treo ở
// "Đang mở giao diện…" tới khi F5.
watch(() => web.canDangNhap, can => {
  if (can) sanSang.value = false
  else if (coWeb) void khoiDongBanWeb()
})

// bản web: so mã bản dựng của trang với máy chủ (api/ban-web.ts); có bản mới → tự tải lại ngầm khi được, chưa được → thông báo nổi
// không tự tắt, nút Tải lại
const thoiTheoDoiBan = coWeb ? ganTheoDoiBanWeb({ conViecDo }) : () => {}
onBeforeUnmount(thoiTheoDoiBan)
watch(() => banWeb.bao, bao => {
  if (!bao) return
  toast.add({ id: 'ban-web-moi', title: 'Có bản mới', description: 'Tải lại trang để dùng bản mới (thao tác chưa lưu sẽ mất).',
    icon: 'material-symbols-light:autorenew', duration: 0,
    actions: [{ label: 'Tải lại', color: 'neutral', variant: 'outline', size: 'sm', onClick: () => taiLai() }] })
})

onMounted(async () => {
  if (coWeb) {
    await khoiDongBanWeb()
    return
  }
  try {
    trangThai.khoiDong = await api.get<KhoiDong>('/api/he-thong/khoi-dong')
    if (vuaNapLai(trangThai.khoiDong.nap_lai ?? '')) thongBao(CAU_NAP_LAI, 'success')
    await themTrangCaiDat()                              // trang Cài đặt (Nơi làm) chỉ có trong app trao được phiên máy chủ trung tâm
    await themTrangQuanTri()                             // bản đóng gói: trang Quản trị chỉ cho Gmail quản trị viên
    if (trangThai.khoiDong.che_do_kho === 'drive') await napKho()
    let nc = await api.get<NguCanh>('/api/ngu-canh')
    if (!nc.dia_ban && nc.co_o_dia_ban) nc = await api.post<NguCanh>('/api/ngu-canh/tu-chon')
    datNguCanh(nc, false)
    sanSang.value = true
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không tới được máy chủ giao diện — kiểm chay_giao_dien.bat còn chạy rồi tải lại trang (F5).'
    maLoi.value = e instanceof LoiApi ? e.status : 0
  }
})

function taiLai() {
  window.location.reload()
}
</script>

<template>
  <DangNhapWeb v-if="coWeb && web.canDangNhap" />
  <div v-else class="gtdd-vo">
    <ThanhBen v-if="sanSang" v-show="!voQuanTri" v-model:mo="moThanhBen" />
    <main class="gtdd-vo__trang" :class="{ 'gtdd-vo__trang--mo': moThanhBen && !voQuanTri, 'gtdd-vo__trang--quan-tri': voQuanTri }">
      <header v-if="sanSang && (coODiaBan || coTim) && !voQuanTri" class="gtdd-vo__dau">
        <ChonDiaBanWeb v-if="coWeb && coODiaBan" />
        <ChonDiaBan v-else-if="coODiaBan" />
        <UButton v-if="coTim" label="Tìm trang" :icon="bieuTuong('search')" color="neutral" variant="outline" size="sm"
                 @click="moTim = true">
          <template #trailing><span class="flex items-center gap-0.5"><UKbd value="meta" size="sm" /><UKbd value="K" size="sm" /></span></template>
        </UButton>
      </header>
      <UAlert v-if="trangThai.banMoi" color="neutral" variant="subtle" icon="material-symbols-light:autorenew"
              description="Đã có bản mới — tải lại trang để dùng (thao tác chưa lưu sẽ mất).">
        <template #actions>
          <UButton label="Tải lại trang" color="neutral" variant="outline" size="sm" @click="taiLai" />
        </template>
      </UAlert>
      <UAlert v-if="trangThai.khoiDong?.nap_lai_loi" color="warning" variant="subtle" icon="material-symbols-light:warning-outline"
              :description="CAU_NAP_LAI_LOI" />
      <UAlert v-if="trangThai.khoiDong?.can_khoi_dong_lai" color="neutral" variant="subtle" icon="material-symbols-light:autorenew"
              :description="CAU_CAN_KHOI_DONG_LAI" />
      <div v-if="ketNoi.mat" class="gtdd-vo__mat" role="alert">
        <UAlert color="error" variant="subtle" :icon="bieuTuong('link_off')" :title="CAU_MAT_KET_NOI"
                :description="CAU_MAT_KET_NOI_GIAI_THICH" />
      </div>
      <UAlert v-if="ketNoi.viecNgat" color="warning" variant="subtle" :icon="bieuTuong('warning')" :title="tieuDeViecNgat(ketNoi.viecNgat)"
              :description="CAU_VIEC_NGAT" close @update:open="ketNoi.viecNgat = ''" />
      <UAlert v-if="ngoaiTuyen.luc" color="warning" variant="subtle" :icon="bieuTuong('link_off')" title="Không có mạng"
              :description="`Đang xem bản đồ lưu trên máy${lucLuu ? ` lúc ${lucLuu}` : ''}. Có mạng lại thì bấm F5 để đọc bản mới.`" />
      <ContextChangedBanner />
      <UError v-if="loi" as="section" :icon="bieuTuong('error')" :clear="false" class="min-h-[60vh]"
              :error="{ statusCode: maLoi || undefined, statusMessage: 'Không mở được giao diện', message: loi }"
              :ui="{ statusMessage: 'text-2xl sm:text-3xl', message: 'text-base max-w-2xl' }">
        <template #links>
          <UButton label="Tải lại trang" :icon="bieuTuong('doc_lai')" color="primary" size="lg" @click="taiLai" />
          <TaiKhoanWeb v-if="coWeb" />
        </template>
      </UError>
      <KhungCho v-else-if="!sanSang" kieu="bang" cau="Đang mở giao diện…" />
      <TrangKhongCo v-if="sanSang && khongCoTrang" />
      <UEmpty v-else-if="chuaCoDiaBanWeb" :icon="bieuTuong('add_location_alt')" title="Máy chủ chưa có địa bàn nào"
              description="Thêm xã / phường đầu tiên ở trang Quản trị." variant="naked" class="min-h-[60vh]">
        <template #actions>
          <UButton label="Mở trang Quản trị" color="primary" to="/quan_tri/xa" />
        </template>
      </UEmpty>
      <RouterView v-else-if="sanSang" />
    </main>
    <HopPhimTat v-if="sanSang" v-model:mo="moHopPhim" :ds-trang="dsTrang" :ten-trang="trang?.tieu_de" />
    <UModal v-if="coTim" v-model:open="moTim" title="Tìm trang" description="Gõ tên trang rồi Enter"
            :ui="{ content: 'sm:max-w-xl' }">
      <template #content>
        <UCommandPalette :groups="nhomTim" :fuse="TIM" placeholder="Tìm trang…" :icon="bieuTuong('search')" close class="h-96"
                         @update:model-value="moTim = false" @update:open="moTim = $event" />
      </template>
    </UModal>
  </div>
</template>

<style scoped>
/* Vùng trang là một cột: dải cảnh báo của vỏ và thân trang cùng bề rộng, cách nhau 1rem (không trộn mb-* lẻ) */
.gtdd-vo__trang { display: flex; flex-direction: column; gap: 1rem; margin-left: var(--gtdd-dai-thu-gon); padding: .75rem 1.5rem 2rem;
  min-height: 100vh; min-width: 0; }
/* hàng đầu cao 28 px + khe 1rem − đệm trên bớt .75rem = thân trang thấp xuống 32 px so với trước (các calc(100vh − …) đã cộng 32) */
.gtdd-vo__dau { display: flex; align-items: center; justify-content: flex-end; gap: .75rem; min-height: 28px; min-width: 0; }
.gtdd-vo__trang--mo { margin-left: var(--gtdd-thanh-ben-rong); }
.gtdd-vo__trang--quan-tri { margin-left: var(--gtdd-quan-tri-rong); }
/* dải mất kết nối dính đầu vùng trang (đang xem log ở cuối trang vẫn thấy); nền đặc để chữ của trang không lộ qua nền mờ của UAlert */
.gtdd-vo__mat { position: sticky; top: .5rem; z-index: 30; border-radius: var(--ui-radius, .5rem); background: var(--ui-bg, #fff); }
</style>
