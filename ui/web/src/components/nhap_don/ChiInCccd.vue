<script setup lang="ts">
// Chỉ in CCCD (29/12/2026, Walter chốt): tab cạnh Đơn đăng ký / Thông báo kết quả ở trang Nhập đơn — chụp hai mặt thẻ
// rồi in một tờ A4, không điền thửa, không tạo đơn, mặc định không lưu hồ sơ. Mỗi người một phiên đơn đang mở riêng
// (nhap-don/phien), hai nút icon góc phải trên cạnh nút Người tiếp theo (Walter 30/12/2026): chụp (tripod nếu đang
// ghép, không thì camera máy tính getUserMedia mở modal xem trước) và tải ảnh/PDF lên — đều cho mặt tiếp theo
// (chi-in-cccd.ts matChupTiep), chụp liên tiếp mặt trước → mặt sau. Chụp xong là chụp tiếp ngay: cắt/nắn thẻ + đọc QR/chữ in
// chạy nền ở máy chủ (hỏi phiên theo nhịp), xong thì xem trước tự cập nhật. Nhiều người mỗi người một trang; xoay/
// phóng-kéo cắt lại từng mặt; In / Lưu PDF; Lưu kèm người gắn hai mặt vào đơn đang nhập ở form (hỏi xác nhận).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { anhDonRust } from '../../api/anh-don'
import { bieuTuong } from '../../bieu-tuong'
import { NHIP_HOI_PHIEN_CCCD_MS } from '../../thoi-gian'
import { chu, ngonNgu } from '../../ngon-ngu'
import { NUT_CHAM } from '../chung/man-hep'
import PrintFrame from '../chung/PrintFrame.vue'
import { anhDeGui } from '../chup/cat_anh/gui_anh'
import { coKhung, nhanCanhBaoAnhThe } from '../chup/chup'
import { CAO_CAMERA_TRIPOD, RONG_CAMERA_TRIPOD } from '../../kich-thuoc'
import { cauDaChup } from '../tiep_nhan/tripod'
import type { PhienDon } from './don'
import {
  CAC_MAT, CHINH_MAC_DINH, chuanChinh, DAY_KHUNG_PHAN_TRAM, inDuoc, KHOANG_HAI_MAT_MM, LE_TRANG_IN,
  matChupTiep, nguoiMoi, PHONG_TOI_DA, thanPdf, THE_CAO_MM, THE_RONG_MM, TO_A4_CAO_MM, TO_A4_RONG_MM,
  type ChinhMat, type MatThe, type NguoiIn,
} from './chi-in-cccd'

const props = defineProps<{
  active: boolean
  diaBanId: number
  tripod: boolean
  donFormId: string
  mucGiay: { label: string; value: string }[]
  /** Trang Điện thoại (#1767, 30/12/2026): không tab giấy/Lưu kèm người, danh sách người hiện tại chỗ,
   *  nút chụp mở camera sau của điện thoại. */
  dienThoai?: boolean
}>()
const emit = defineEmits<{ doiGiay: [v: 'don' | 'tb']; daGan: [] }>()

const NUT_CHUP = computed(() => chu('nd.nut_chup_cccd'))
const TEN_MAT = computed(() => ({ truoc: chu('nd.mat_truoc'), sau: chu('nd.mat_sau') }))
const NHAN_MAT = computed(() => ({ truoc: chu('nd.nhan_mat_truoc'), sau: chu('nd.nhan_mat_sau') }))

const ds = ref<NguoiIn[]>([])
const chon = ref(0)
const nguoi = computed(() => ds.value[chon.value] ?? null)
const matTiep = computed(() => matChupTiep(nguoi.value?.anh))
const NHAN_CHUP = computed(() => chu(
  nguoi.value?.anh.truoc && nguoi.value?.anh.sau ? 'nd.chup_lai_cccd_mat' : 'nd.chup_cccd_mat',
  { mat: TEN_MAT.value[matTiep.value] }))
const rev = new Map<string, number>()
const anhUrl = ref<Record<string, string>>({})          // `${donId}:${mat}` → URL blob ảnh đã cắt/nắn
const oTep = ref<HTMLInputElement | null>(null)
const moCamera = ref(false)
const videoCamera = ref<HTMLVideoElement | null>(null)
let luongCamera: MediaStream | null = null
const khungIn = ref<InstanceType<typeof PrintFrame> | null>(null)
const htmlIn = ref('')
const moGan = ref(false)

function boAnhUrl(donId: string) {
  for (const m of CAC_MAT) {
    const k = `${donId}:${m}`
    if (anhUrl.value[k]) URL.revokeObjectURL(anhUrl.value[k])
    delete anhUrl.value[k]
  }
}
onBeforeUnmount(() => { dungCamera(); for (const u of Object.values(anhUrl.value)) URL.revokeObjectURL(u) })

async function taiAnh(n: NguoiIn, m: MatThe) {
  try {
    const b = await trungTam.blob(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/anh-the/${m}?don_id=${n.donId}`)
    const k = `${n.donId}:${m}`
    if (anhUrl.value[k]) URL.revokeObjectURL(anhUrl.value[k])
    anhUrl.value = { ...anhUrl.value, [k]: URL.createObjectURL(b) }
  } catch { /* ảnh chưa xử lý xong / vừa xóa: nhịp hỏi sau tải lại */ }
}

/** Áp trạng thái phiên máy chủ trả về cho một người; rev đổi thì tải lại ảnh hai mặt. */
function apPhien(n: NguoiIn, p: PhienDon) {
  n.anh = Object.fromEntries(CAC_MAT.filter(m => p.anh[m]).map(m => [m, p.anh[m]]))
  if (p.cccd.ho_ten) n.hoTen = p.cccd.ho_ten
  if (rev.get(n.donId) !== p.rev) {
    rev.set(n.donId, p.rev)
    for (const m of CAC_MAT) if (n.anh[m]) void taiAnh(n, m)
  }
}

async function hoiNguoi(n: NguoiIn) {
  try {
    apPhien(n, await trungTam.get<PhienDon>(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/phien`, { id: n.donId }, { thuLai: false }))
  } catch { /* nhịp sau hỏi lại */ }
}

// Nhịp hỏi phiên người đang chọn khi còn thiếu mặt / ảnh đang xử lý nền (2 giây như nhịp dày của trang Nhập đơn)
let hen: ReturnType<typeof setInterval> | undefined
onMounted(() => {
  hen = setInterval(() => {
    const n = nguoi.value
    if (props.active && n && document.visibilityState === 'visible'
      && (CAC_MAT.some(m => !n.anh[m]) || CAC_MAT.some(m => n.anh[m]?.cho))) void hoiNguoi(n)
  }, NHIP_HOI_PHIEN_CCCD_MS)
})
// chỉ mở phiên người đầu tiên khi vào chế độ lần đầu (trang giữ component sống bằng v-show để danh sách người
// không mất khi chuyển tab đi/về; chưa vào chế độ thì không đụng đơn đang mở của form)
watch(() => props.active, bat => { if (bat && !ds.value.length) void themNguoi.chay() }, { immediate: true })
onBeforeUnmount(() => clearInterval(hen))

const themNguoi = useHanhDong(async () => {
  const p = await trungTam.post<PhienDon>(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/phien`, {})
  const n = nguoiMoi(p.id)
  ds.value.push(n)
  chon.value = ds.value.length - 1
  apPhien(n, p)
})

/** Chọn người: đặt phiên của người đó là đơn đang mở mới nhất (điện thoại ghép/tripod chụp vào đúng người). */
const chonNguoi = useHanhDong(async (i: number) => {
  chon.value = i
  const n = ds.value[i]
  if (!n) return
  apPhien(n, await trungTam.post<PhienDon>(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/phien`, { id: n.donId }))
})

function baoKetQuaChup(n: NguoiIn, m: MatThe) {
  const a = n.anh[m]
  const chuaDat = [...(a && !a.cat && !a.cho ? [chu('nd.khong_thay_vien')] : []), ...(a?.canh_bao ?? []).map(nhanCanhBaoAnhThe)]
  if (chuaDat.length) thongBao(chu('nd.da_chup_chua_dat', { mat: TEN_MAT.value[m], ly_do: chuaDat.join(', ') }), 'warning', 8)
}

/** Một nút Chụp CCCD: chụp mặt tiếp theo. Ảnh về máy chủ là nút sẵn sàng ngay — cắt thẻ/OCR chạy nền (hoiNguoi),
 *  không chờ như luồng cũ (await hỏi phiên khóa nút suốt lúc xử lý). */
const chup = useHanhDong(async () => {
  const n = nguoi.value
  if (!n) return
  const m = matTiep.value
  if (!props.tripod) { await moChupCamera.chay(); return }
  const r = await trungTam.post<{ anh_goc: { rong: number; cao: number; kieu: string } }>(
    `/api/v1/dia-ban/${props.diaBanId}/tripod/chup`, { kieu: 'don', don_mo_id: Number(n.donId), loai: m })
  n.anh = { ...n.anh, [m]: { cat: false, cho: true } }       // mặt này đã có ảnh gốc: bấm tiếp là mặt còn lại
  thongBao(cauDaChup(TEN_MAT.value[m], { ...r.anh_goc, canh_bao: '' }), 'success', 3)
  void hoiNguoi(n).then(() => baoKetQuaChup(n, m))
})

/** Gửi một ảnh mặt tiếp theo (tệp tải lên hoặc khung camera máy tính) qua cùng đường nhap-don/anh. */
async function guiAnh(tep: File) {
  const n = nguoi.value
  if (!n) return
  const m = matTiep.value
  const g = anhDonRust() ? await anhDeGui(tep, 'GT', true) : { anh: tep, ten: tep.name, qr: [] as Blob[] }
  const form = new FormData()
  form.append('don_id', n.donId)
  form.append('loai', m)
  form.append('tep', g.anh, g.ten)
  for (const v of g.qr) form.append('qr', v, 'qr.jpg')
  apPhien(n, await trungTam.guiForm<PhienDon>(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/anh`, form))
  baoKetQuaChup(n, m)
}

const napTep = useHanhDong(async (e: Event) => {
  const o = e.target as HTMLInputElement
  const tep = o.files?.[0]
  o.value = ''
  if (tep) await guiAnh(tep)
})

// ---- camera máy tính (getUserMedia): modal xem trước, chụp khung hiện tại cho mặt tiếp theo, giữ mở để lật thẻ chụp mặt còn lại
function dungCamera() {
  for (const t of luongCamera?.getTracks() ?? []) t.stop()
  luongCamera = null
  if (videoCamera.value) videoCamera.value.srcObject = null
}
watch(moCamera, mo => { if (!mo) dungCamera() })
watch(() => props.active, bat => { if (!bat) moCamera.value = false })

const moChupCamera = useHanhDong(async () => {
  if (!nguoi.value) return
  if (!navigator.mediaDevices?.getUserMedia) { thongBao(chu('chup.trinh_duyet_khong_camera'), 'warning', 8); return }
  moCamera.value = true
  try {
    await nextTick()
    luongCamera = await navigator.mediaDevices.getUserMedia({ audio: false,
      video: { facingMode: { ideal: 'environment' }, width: { ideal: RONG_CAMERA_TRIPOD }, height: { ideal: CAO_CAMERA_TRIPOD } } })
    if (!moCamera.value) { dungCamera(); return }       // đã đóng modal trong lúc chờ quyền camera
    const v = videoCamera.value!
    v.srcObject = luongCamera
    await v.play()
  } catch (e) {
    moCamera.value = false
    const ten = (e as { name?: string })?.name
    thongBao(ten === 'NotAllowedError' ? chu('chup.chua_cho_phep_camera') : chu('chup.khong_mo_camera'), 'warning', 8)
  }
})

const chupCamera = useHanhDong(async () => {
  const v = videoCamera.value
  const k = v && coKhung(v)
  if (!v || !k) { thongBao(chu('chup.camera_chua_san_sang'), 'warning'); return }
  const c = document.createElement('canvas')
  c.width = k.rong
  c.height = k.cao
  c.getContext('2d')!.drawImage(v, 0, 0, k.rong, k.cao)
  const anh = await new Promise<Blob | null>(r => c.toBlob(r, 'image/jpeg', 0.92))
  if (!anh) { thongBao(chu('chup.khong_dung_anh'), 'warning'); return }
  await guiAnh(new File([anh], 'camera.jpg', { type: 'image/jpeg' }))
  // modal giữ mở, tiêu đề tự chuyển mặt tiếp theo để lật thẻ chụp tiếp; đủ hai mặt thì đóng
  if (nguoi.value?.anh.truoc && nguoi.value?.anh.sau) moCamera.value = false
})

const xoaMat = useHanhDong(async (m: MatThe) => {
  const n = nguoi.value
  if (!n) return
  await trungTam.del(`/api/v1/don-mo/${n.donId}/anh/${m}`)
  const anh = { ...n.anh }
  delete anh[m]
  n.anh = anh
  n.chinh[m] = CHINH_MAC_DINH()
  boAnhUrl(n.donId)
  void hoiNguoi(n)
})

const xoaNguoi = useHanhDong(async (i: number) => {
  const n = ds.value[i]
  if (!n) return
  await trungTam.post(`/api/v1/don-mo/${n.donId}/dong`).catch(() => undefined)
  boAnhUrl(n.donId)
  ds.value.splice(i, 1)
  if (chon.value >= ds.value.length) chon.value = Math.max(0, ds.value.length - 1)
  if (!ds.value.length) await themNguoi.chay()
  else void chonNguoi.chay(chon.value)
})

function trangThai(n: NguoiIn): string {
  if (CAC_MAT.some(m => n.anh[m]?.cho)) return chu('nd.cccd_dang_xu_ly')
  const co = CAC_MAT.filter(m => n.anh[m]).length
  return co === 2 ? chu('nd.cccd_du_hai_mat') : co === 1 ? chu('nd.cccd_mot_mat') : chu('nd.cccd_chua_chup')
}
const tenNguoi = (n: NguoiIn, i: number) => n.hoTen || chu('nd.cccd_nguoi_thu', { so: i + 1 })

// ---- xoay / phóng-kéo cắt lại từng mặt của người đang chọn
function chinhMat(m: MatThe, doi: Partial<ChinhMat>) {
  const n = nguoi.value
  if (n) n.chinh[m] = chuanChinh({ ...n.chinh[m], ...doi })
}
const xoay = (m: MatThe, buoc: number) => chinhMat(m, { xoay: (nguoi.value?.chinh[m].xoay ?? 0) + buoc })
let keo: { m: MatThe; x: number; y: number; dx: number; dy: number; rong: number; cao: number } | null = null
function batDauKeo(m: MatThe, e: PointerEvent) {
  const n = nguoi.value
  const hop = (e.currentTarget as HTMLElement).getBoundingClientRect()
  if (!n || n.chinh[m].phong <= 1) return
  keo = { m, x: e.clientX, y: e.clientY, dx: n.chinh[m].dx, dy: n.chinh[m].dy, rong: hop.width, cao: hop.height }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function dangKeo(e: PointerEvent) {
  const n = nguoi.value
  if (!keo || !n) return
  const phong = n.chinh[keo.m].phong
  chinhMat(keo.m, {
    dx: keo.dx - (e.clientX - keo.x) / keo.rong * phong,
    dy: keo.dy - (e.clientY - keo.y) / keo.cao * phong,
  })
}
const thoiKeo = () => { keo = null }
const kieuAnh = (c: ChinhMat) => ({
  transform: `translate(${-c.dx * 100 / c.phong}%, ${-c.dy * 100 / c.phong}%) scale(${c.phong}) rotate(${c.xoay}deg)`,
})

// ---- In (trình duyệt, mọi người mỗi người một trang A4) / Lưu PDF (máy chủ dựng) / Lưu kèm người
const coAnhIn = computed(() => ds.value.some(inDuoc))
function htmlTrangIn(): string {
  const trang = ds.value.filter(inDuoc).map(n => {
    const mat = CAC_MAT.map(m => {
      const u = anhUrl.value[`${n.donId}:${m}`]
      if (!n.anh[m] || !u) return '<div class="hop"></div>'
      const c = n.chinh[m]
      return `<div class="hop"><img src="${u}" style="transform:translate(${-c.dx * 100 / c.phong}%,${-c.dy * 100 / c.phong}%) scale(${c.phong}) rotate(${c.xoay}deg)"></div>`
    }).join('')
    return `<section class="trang">${mat}</section>`
  }).join('')
  // lang + tiêu đề tờ in theo ngôn ngữ đang chọn (#1046 đợt 141); nội dung tờ chỉ có ảnh hai mặt thẻ
  return `<!DOCTYPE html><html lang="${ngonNgu.value}"><head><meta charset="utf-8"><title>${chu('nd.giay_cccd')}</title><style>`
    + `@page{size:A4;margin:${LE_TRANG_IN}}*{margin:${LE_TRANG_IN};padding:${LE_TRANG_IN};box-sizing:border-box}`
    + `.trang{width:${TO_A4_RONG_MM}mm;height:${TO_A4_CAO_MM}mm;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${KHOANG_HAI_MAT_MM}mm;page-break-after:always}`
    + `.trang:last-child{page-break-after:auto}.hop{width:${THE_RONG_MM}mm;height:${THE_CAO_MM}mm;overflow:hidden}`
    + `.hop img{width:${DAY_KHUNG_PHAN_TRAM}%;height:${DAY_KHUNG_PHAN_TRAM}%;object-fit:contain}`
    + `</style></head><body>${trang}</body></html>`
}
const inCccd = useHanhDong(async () => {
  if (!coAnhIn.value) { thongBao(chu('nd.cccd_chua_co_anh_in'), 'warning'); return }
  for (const n of ds.value.filter(inDuoc)) {
    for (const m of CAC_MAT) if (n.anh[m] && !anhUrl.value[`${n.donId}:${m}`]) await taiAnh(n, m)
  }
  htmlIn.value = htmlTrangIn()
  await nextTick()
  await khungIn.value?.inKhung()
})
const luuPdf = useHanhDong(async () => {
  if (!coAnhIn.value) { thongBao(chu('nd.cccd_chua_co_anh_in'), 'warning'); return }
  await trungTam.taiFilePost(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/chi-in-cccd/pdf`, thanPdf(ds.value), 'CCCD.pdf')
})
const luuKem = useHanhDong(async () => {
  const n = nguoi.value
  if (!n || !props.donFormId) return
  await trungTam.post(`/api/v1/dia-ban/${props.diaBanId}/nhap-don/chi-in-cccd/gan`,
    { tu_don_id: n.donId, den_don_id: props.donFormId })
  moGan.value = false
  emit('daGan')
  thongBao(chu('nd.cccd_da_luu_kem'), 'success', 6)
})

watch(() => props.diaBanId, () => {
  for (const n of ds.value) boAnhUrl(n.donId)
  ds.value = []
  chon.value = 0
  if (props.active) void themNguoi.chay()
})

defineExpose({ chup: () => chup.chay(), inCccd: () => inCccd.chay() })
</script>

<template>
  <div class="flex min-w-0 flex-1 flex-col gap-3">
    <div class="flex min-h-9 flex-wrap items-center gap-1">
      <UTabs v-if="!dienThoai" :model-value="'cccd'" :items="mucGiay" :content="false" variant="pill" size="xs" :aria-label="chu('nd.giay_dang_xem')"
             @update:model-value="(v: string | number) => { if (v === 'don' || v === 'tb') emit('doiGiay', v) }" />
      <input ref="oTep" type="file" accept="image/jpeg,image/png,application/pdf" class="hidden"
             :capture="dienThoai ? 'environment' : undefined"
             :aria-label="NUT_CHUP" @change="napTep.chay($event)">
      <span class="flex-1" />
      <UTooltip :text="NHAN_CHUP">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('photo_camera')" color="primary" variant="ghost"
                 :aria-label="NHAN_CHUP" :loading="chup.dang.value || moChupCamera.dang.value" :disabled="!nguoi" @click="chup.chay()" />
      </UTooltip>
      <UTooltip :text="chu('nd.cccd_tai_anh_mat', { mat: TEN_MAT[matTiep] })">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('upload')" color="neutral" variant="ghost"
                 :aria-label="chu('nd.cccd_tai_anh_mat', { mat: TEN_MAT[matTiep] })"
                 :loading="napTep.dang.value" :disabled="!nguoi" @click="oTep?.click()" />
      </UTooltip>
      <UTooltip :text="chu('nd.cccd_nguoi_tiep')">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('add')" color="neutral" variant="ghost"
                 :aria-label="chu('nd.cccd_nguoi_tiep')" :loading="themNguoi.dang.value" @click="themNguoi.chay()" />
      </UTooltip>
      <UTooltip v-if="!dienThoai" :text="chu('nd.cccd_luu_kem')">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('save')" color="neutral" variant="ghost"
                 :aria-label="chu('nd.cccd_luu_kem')" :disabled="!nguoi || !inDuoc(nguoi) || !donFormId" @click="moGan = true" />
      </UTooltip>
      <UTooltip :text="chu('nd.cccd_luu_pdf')">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('picture_as_pdf')" color="neutral" variant="ghost"
                 :aria-label="chu('nd.cccd_luu_pdf')" :loading="luuPdf.dang.value" :disabled="!coAnhIn" @click="luuPdf.chay()" />
      </UTooltip>
      <UTooltip :text="chu('nd.cccd_in')">
        <UButton :class="NUT_CHAM" :icon="bieuTuong('print')" color="primary" :aria-label="chu('nd.cccd_in')"
                 :loading="inCccd.dang.value" :disabled="!coAnhIn" @click="inCccd.chay()" />
      </UTooltip>
    </div>

    <!-- điện thoại: nút chụp lớn một nút hai mặt (desktop dùng icon ở hàng nút, #1845) -->
    <UButton v-if="dienThoai" :label="NHAN_CHUP" :icon="bieuTuong('photo_camera')" size="xl" color="primary"
             class="min-h-[var(--gtdd-khoang-64)] w-full justify-center text-base"
             :loading="chup.dang.value || moChupCamera.dang.value" :disabled="!nguoi" @click="chup.chay()" />

    <!-- danh sách người nằm trong thanh bên trái chung danh sách đơn (Teleport tới #nd-cccd-ds, Walter 30/12/2026);
         v-if active vì nội dung Teleport không theo v-show của gốc component -->
    <Teleport v-if="active || dienThoai" :disabled="dienThoai" to="#nd-cccd-ds">
      <div class="flex flex-col gap-1">
        <div v-for="(n, i) in ds" :key="n.donId" class="flex items-center gap-1">
          <UButton class="min-w-0 flex-1 justify-start" :color="i === chon ? 'primary' : 'neutral'"
                   :variant="i === chon ? 'soft' : 'ghost'" size="sm" @click="chonNguoi.chay(i)">
            <span class="min-w-0 truncate text-left">{{ tenNguoi(n, i) }}</span>
            <span class="shrink-0 text-xs opacity-[var(--gtdd-do-mo-70)]">{{ trangThai(n) }}</span>
          </UButton>
          <UTooltip :text="chu('nd.cccd_xoa_nguoi')">
            <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs"
                     :aria-label="chu('nd.cccd_xoa_nguoi')" @click="xoaNguoi.chay(i)" />
          </UTooltip>
        </div>
      </div>
    </Teleport>

    <div class="flex min-h-0 flex-1 gap-3">
      <!-- tờ A4 xem trước của người đang chọn: hai mặt đúng cỡ thẻ thật -->
      <div class="flex min-w-0 flex-1 items-start justify-center overflow-auto">
        <div v-if="nguoi" class="flex aspect-[var(--gtdd-ti-le-a4)] w-[var(--gtdd-to-cccd-rong)] flex-col items-center justify-center gap-8 border border-[var(--gtdd-vien-luoi-dam)] bg-[var(--gtdd-nen-giay)] p-4">
          <div v-for="m in CAC_MAT" :key="m" class="flex flex-col items-center gap-1">
            <div class="flex aspect-[var(--gtdd-ti-le-the-cccd)] w-[var(--gtdd-the-cccd-rong)] items-center justify-center overflow-hidden border border-dashed border-[var(--gtdd-vien-luoi-dam)]"
                 :class="{ 'cursor-grab touch-none': nguoi.chinh[m].phong > 1 }"
                 @pointerdown="batDauKeo(m, $event)" @pointermove="dangKeo" @pointerup="thoiKeo" @pointercancel="thoiKeo">
              <img v-if="anhUrl[`${nguoi.donId}:${m}`]" :src="anhUrl[`${nguoi.donId}:${m}`]" :alt="NHAN_MAT[m]"
                   class="h-full w-full object-contain select-none" draggable="false" :style="kieuAnh(nguoi.chinh[m])">
              <span v-else class="text-xs text-[var(--gtdd-chu-phu)]">
                {{ nguoi.anh[m] ? chu('nd.cccd_dang_xu_ly') : NHAN_MAT[m] }}
              </span>
            </div>
            <div v-if="nguoi.anh[m]" class="flex items-center gap-1">
              <UTooltip :text="chu('nd.cccd_xoay_trai', { mat: TEN_MAT[m] })">
                <UButton :icon="bieuTuong('rotate_left')" color="neutral" variant="ghost" size="xs"
                         :aria-label="chu('nd.cccd_xoay_trai', { mat: TEN_MAT[m] })" @click="xoay(m, -90)" />
              </UTooltip>
              <UTooltip :text="chu('nd.cccd_xoay_phai', { mat: TEN_MAT[m] })">
                <UButton :icon="bieuTuong('rotate_right')" color="neutral" variant="ghost" size="xs"
                         :aria-label="chu('nd.cccd_xoay_phai', { mat: TEN_MAT[m] })" @click="xoay(m, 90)" />
              </UTooltip>
              <UTooltip :text="chu('nd.cccd_phong', { mat: TEN_MAT[m] })">
                <USlider :model-value="nguoi.chinh[m].phong" :min="1" :max="PHONG_TOI_DA" :step="0.05" class="w-24"
                         :aria-label="chu('nd.cccd_phong', { mat: TEN_MAT[m] })"
                         @update:model-value="(v: number | undefined) => chinhMat(m, { phong: v ?? 1 })" />
              </UTooltip>
              <UTooltip :text="chu('nd.cccd_dat_lai_mat', { mat: TEN_MAT[m] })">
                <UButton :icon="bieuTuong('reset_image')" color="neutral" variant="ghost" size="xs"
                         :aria-label="chu('nd.cccd_dat_lai_mat', { mat: TEN_MAT[m] })" @click="chinhMat(m, CHINH_MAC_DINH())" />
              </UTooltip>
              <UTooltip :text="chu('nd.cccd_xoa_mat', { mat: TEN_MAT[m] })">
                <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs"
                         :aria-label="chu('nd.cccd_xoa_mat', { mat: TEN_MAT[m] })" @click="xoaMat.chay(m)" />
              </UTooltip>
            </div>
            <p v-for="(c, i) in nguoi.anh[m]?.canh_bao ?? []" :key="i" class="text-xs text-[var(--ui-warning)]">
              {{ nhanCanhBaoAnhThe(c) }}
            </p>
          </div>
        </div>
      </div>
    </div>

    <div v-if="htmlIn" class="h-0 overflow-hidden" aria-hidden="true">
      <PrintFrame ref="khungIn" :html="htmlIn" :tieu-de="chu('nd.giay_cccd')" />
    </div>
    <UModal v-model:open="moCamera" :title="NHAN_CHUP" :ui="{ content: 'max-w-2xl' }">
      <template #body>
        <video ref="videoCamera" muted playsinline autoplay class="w-full rounded-[var(--gtdd-bo-goc)] bg-[var(--gtdd-nen-khung-quay)]" />
      </template>
      <template #footer>
        <div class="flex justify-end">
          <UTooltip :text="NHAN_CHUP">
            <UButton :class="NUT_CHAM" :icon="bieuTuong('photo_camera')" color="primary" :aria-label="NHAN_CHUP"
                     :loading="chupCamera.dang.value" @click="chupCamera.chay()" />
          </UTooltip>
        </div>
      </template>
    </UModal>
    <UModal v-model:open="moGan" :title="chu('nd.cccd_luu_kem')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p class="text-sm">{{ chu('nd.cccd_luu_kem_hoi', { ten: nguoi ? tenNguoi(nguoi, chon) : '' }) }}</p>
      </template>
      <template #footer>
        <div class="flex justify-end gap-2">
          <UButton :label="chu('nd.nut_o_lai')" color="neutral" variant="ghost" @click="moGan = false" />
          <UButton :label="chu('nd.cccd_luu_kem')" color="primary" :loading="luuKem.dang.value" @click="luuKem.chay()" />
        </div>
      </template>
    </UModal>
  </div>
</template>

