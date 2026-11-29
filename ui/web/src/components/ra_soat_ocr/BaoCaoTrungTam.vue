<script setup lang="ts">
// Hộp "Báo cáo Bước 5" của trang Rà soát OCR trên máy chủ trung tâm (15/11/2026): xuất báo cáo của phiên + bảng đang mở (việc
// do máy chủ làm — bao-cao-tt.ts), tải về, đánh dấu / bỏ đánh dấu đã bàn giao. Nhãn dùng chung với form Bước 5 của trang Chạy bước OCR
// (chay_buoc/bao-cao.ts).
// 17/11/2026: ô "Xuất kèm hồ sơ GCN/GT" như Bước 5 trên máy (ở Phiên này và (cả xã)) — máy chủ xếp file GCN / GT theo quy tắc của Bước 5,
// trang báo cỡ ước lượng của gói theo Phạm vi; báo cáo có gói thì thêm nút Hồ sơ: xin vé tải rồi trình duyệt tải thẳng file ZIP xuống
// đĩa (dạng luồng, như Tải ZIP của Chia phiên). 24/11/2026: vé dùng được 12 giờ, đứt mạng thì trình duyệt tải tiếp từ chỗ đứt; gói lớn
// thì câu báo nhắc để máy không ngủ (cauDangTai).
// 17/11/2026: ô "Báo cáo của" — Phiên này (phiên + bảng đang mở, như trước) hay (cả xã): một báo cáo gom các thôn đã OCR xong + ô Kèm
// đơn ĐKĐĐ, cùng chữ và cùng cách chọn với Bước 5 trên máy khi ô Địa bàn ở "(cả xã)" (FormOcr5.vue); bảng Phiên đưa vào báo cáo; ba ô số
// Đã kiểm / Chưa kiểm / Loại bỏ ở cả hai chế độ.
// 16/11/2026: số hồ sơ đã bàn giao / chờ bàn giao của bảng, cảnh báo hồ sơ sửa sau bàn giao (như thẻ Tiến độ rà soát của Bước 5 trên
// máy) và bảng "Hồ sơ của bảng" — từng hồ sơ đang ở tình trạng nào, bàn giao trong báo cáo nào.
// 16/11/2026: phiên đơn ĐKĐĐ (ddk_<thôn>) → ô Kèm Thông báo kết quả đăng ký đất đai (+ số bắt đầu, ngày) như Bước 5 trên máy; báo cáo
// có thông báo thì thêm nút tải file Word đó.
// 24/11/2026: máy chủ chép mỗi báo cáo vừa xuất (kèm Thông báo, gói hồ sơ) lên Drive, thư mục "Bàn giao tự động — <xã>" — hàng báo
// cáo có nút Drive mở thư mục của báo cáo; còn đang chép thì nhãn "Đang lên Drive n/N", hộp hỏi lại mỗi 15 giây.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { CHE_DO_XUAT, HELP_CHE_DO_XUAT, HELP_PHAM_VI, ngayVn, NHAN_PHAM_VI, PHAM_VI, XUAT_HO_SO } from '../chay_buoc/bao-cao'
import type { Cot } from '../chung/bang'
import { chuCaXa, chuThon, chuThonNho } from '../chung/cap-don-vi'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import { banGiaoDrive, banGiaoPhien, baoCaoGom, boDanhDau, CAU_KHONG_CO_GOI, cauConChuaKiem, cauDongHoSo, cauDriveCho, cauGoiThieu, cauSuaSauBanGiao,
  cauUocKem, cauViec, choViec, coHien, dangMo, danhDau, dsBaoCao, gioMay, HELP_XUAT_HO_SO, MAU_TINH_TRANG, ngayBanGiao, NHAN_TINH_TRANG, NHIP_DRIVE_MS,
  phienGom, soBanGiao, taiThongBao, taiVe, thonChuaXong, thonConChuaKiem, thonXong, tongCuaBang, tongGom, uocKem, veTaiHoSo, viecDangMo, xuat, xuatGom,
  cauBanGiaoKhiXong, GOI_Y_BAN_GIAO_KHI_XONG, NHAN_BAN_GIAO_KHI_XONG,
  type BanGiaoDrive, type BanGiaoPhien, type BaoCaoGom, type BaoCaoTt, type DongGom, type HoSoBg, type SoBanGiao, type ViecTt } from './bao-cao-tt'
import { cauDangTai, moLienKetTai } from './chia-gop-nguon'

const props = defineProps<{ diaBanId: number; phienId: number; phien: string; bang: string; chuaKiem: number }>()
const mo = defineModel<boolean>('open', { required: true })

const tach = ref(false)
const phamVi = ref('chua-ban-giao')
const xuatHoSo = ref('khong')
const cheDoXuat = computed({ get: () => CHE_DO_XUAT[tach.value ? 1 : 0]!, set: (x: string) => { tach.value = x.startsWith('Tách') } })
// ---- (cả xã): gom các thôn đã OCR xong vào một báo cáo (17/11/2026)
const caXaChu = computed(() => `(${chuCaXa(capXaDangChon())})`)       // "(cả xã)" / "(cả phường)" (28/11/2026)
const CUA = computed(() => [{ label: 'Phiên này', value: 'phien' }, { label: caXaChu.value, value: 'ca_xa' }])
const cua = ref<'phien' | 'ca_xa'>('phien')
const caXa = computed(() => cua.value === 'ca_xa')
const gom = ref<BaoCaoGom | null>(null)
const xong = computed(() => thonXong(gom.value?.thon ?? []))
const chuaXong = computed(() => thonChuaXong(gom.value?.thon ?? []))
const thonChon = ref<string[] | null>(null)          // null: chưa chọn tay — mọi thôn gom được (đã OCR xong, có bảng ra_soat.xlsx)
const thon = computed({
  get: () => (thonChon.value ?? (gom.value?.thon ?? []).filter(t => t.ocr && !t.ocr.loi).map(t => t.ten)).filter(t => xong.value.includes(t)),
  set: (x: string[]) => { thonChon.value = x },
})
const kemDdk = ref(false)
const coThonDdk = computed(() => (gom.value?.thon ?? []).some(t => t.ocr && t.ddk))
const thonDdk = computed(() => (gom.value?.thon ?? []).filter(t => t.ddk && thon.value.includes(t.ten)).map(t => t.ten))
const dsGom = computed(() => phienGom(gom.value?.thon ?? [], thon.value, kemDdk.value))
const motPhien = computed(() => (caXa.value && dsGom.value.length === 1 ? dsGom.value[0]!.id : null))   // một thôn → báo cáo của riêng phiên đó
const dsMot = ref<BaoCaoTt[]>([])
const coDdk = computed(() => (caXa.value ? dsGom.value.some(p => p.don) : props.phien.startsWith('ddk_')))
const kemTb = ref(false)
const banGiaoKhiXong = ref(false)                    // CN-4: tắt sẵn; mỗi lần bấm Xuất xong thì tắt lại (không đánh dấu nhầm lần sau)
const soTb = ref<number | null>(null)
const ngayTb = ref('')
const ds = ref<BaoCaoTt[]>([])
const so = ref<SoBanGiao | null>(null)
const bg = ref<BanGiaoPhien | null>(null)            // hồ sơ của bảng đối chiếu với sổ bàn giao
const moHoSo = ref(false)
const dangTai = ref(false)
const loi = ref('')
const viec = ref<ViecTt | null>(null)
const loiViec = ref('')

// mỗi lần mở hộp / đổi phiên là một "lượt": phản hồi và việc đang theo dõi của lượt trước không ghi vào lượt sau
let luot = 0
// bàn giao tự động lên Drive: còn báo cáo đang chép thì hỏi lại theo nhịp, chỉ khi hộp đang mở
const drive = ref<BanGiaoDrive | null>(null)
const driveCua = (b: BaoCaoTt) => (drive.value?.bat ? drive.value.bao_cao[String(b.id)] : undefined)
let henDrive: ReturnType<typeof setTimeout> | undefined
async function napDrive() {
  const l = luot
  const d = await banGiaoDrive(props.diaBanId).catch(() => null)    // không hỏi được: coi như chưa bật bàn giao Drive, lần nạp sau hỏi lại
  if (l === luot) drive.value = d
}
watch(drive, d => {
  clearTimeout(henDrive)
  if (d?.bat && Object.values(d.bao_cao).some(x => x.trang_thai === 'cho')) henDrive = setTimeout(() => { if (mo.value) void napDrive() }, NHIP_DRIVE_MS)
})
onBeforeUnmount(() => clearTimeout(henDrive))
async function nap() {
  const l = luot
  void napDrive()
  dangTai.value = true
  try {
    if (caXa.value) {
      const [g, s] = await Promise.all([baoCaoGom(props.diaBanId), soBanGiao(props.diaBanId)])
      if (l !== luot) return
      gom.value = g
      so.value = s
      void napMot()
    } else {
      const [bc, s, b] = await Promise.all([dsBaoCao(props.phienId), soBanGiao(props.diaBanId), banGiaoPhien(props.phienId, props.bang)])
      if (l !== luot) return
      ds.value = bc
      so.value = s
      bg.value = b
    }
    loi.value = ''
  } catch (e) {
    if (l === luot) loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách báo cáo.'
  } finally {
    if (l === luot) dangTai.value = false
  }
}
async function theoDoi(v: ViecTt) {
  const l = luot
  viec.value = v
  loiViec.value = ''
  try {
    const cuoi = await choViec(v, { capNhat: x => { if (l === luot) viec.value = x }, conTheoDoi: () => l === luot && mo.value })
    if (!cuoi || l !== luot) return
    viec.value = null
    // xin xuất kèm hồ sơ mà máy chủ không có tệp nào của các hồ sơ đó: báo cáo vẫn có, không có gói
    if (cuoi.trang_thai === 'xong' && cuoi.ket_qua && 'ho_so_kem' in cuoi.ket_qua && !cuoi.ket_qua.ho_so_kem) thongBao(CAU_KHONG_CO_GOI, 'warning', 8)
    else if (cuoi.trang_thai === 'xong') thongBao(`Đã xuất ${String(cuoi.ket_qua?.ten ?? 'báo cáo')}`, 'success')
    const bg = cuoi.trang_thai === 'xong' ? cauBanGiaoKhiXong(cuoi.ket_qua) : null
    if (bg) thongBao(bg.cau, bg.muc, bg.muc === 'warning' ? 8 : undefined)
    else loiViec.value = cuoi.trang_thai === 'huy' ? 'Việc xuất báo cáo đã bị hủy.' : (cuoi.loi || 'Máy chủ không xuất được báo cáo — thử lại.')
    await nap()
  } catch (e) {
    if (l !== luot) return
    viec.value = null
    loiViec.value = e instanceof LoiApi ? e.loi : 'Không hỏi được tiến độ xuất báo cáo — thử lại.'
  }
}
// (cả xã) mà chỉ ra một phiên (một thôn, không kèm đơn): báo cáo là của riêng phiên đó — bảng Báo cáo đã xuất liệt kê báo cáo của nó
async function napMot() {
  const id = motPhien.value
  const bc = id === null ? [] : await dsBaoCao(id).catch(() => [])  // bảng phụ: lỗi thì để trống — lỗi mạng đã hiện ở loi (nap)
  if (id === motPhien.value) dsMot.value = bc
}
watch(motPhien, () => { void napMot() })
watch(() => props.diaBanId, () => {
  gom.value = null
  thonChon.value = null
  cua.value = 'phien'
})
watch(() => [mo.value, props.phienId, props.bang, cua.value], async ([dang]) => {
  luot++
  viec.value = null
  loiViec.value = ''
  if (!dang) return
  const l = luot
  ds.value = []
  bg.value = null
  void nap()
  // người khác vừa bấm xuất, hay mình đóng hộp giữa chừng
  const v = await viecDangMo(props.diaBanId, caXa.value ? null : props.phienId).catch(() => null)   // không hỏi được: coi như không có việc đang xuất
  if (v && l === luot) void theoDoi(v)
}, { immediate: true })

const bamXuat = useHanhDong(async () => {
  loiViec.value = ''
  const tb = coDdk.value && kemTb.value ? { thong_bao: true, tb_so_dau: soTb.value || null, tb_ngay: ngayTb.value || null } : {}
  const chung = { tach_chua_dat: tach.value, pham_vi: phamVi.value, ...(xuatHoSo.value !== 'khong' ? { xuat_ho_so: xuatHoSo.value } : {}), ...tb,
    ...(banGiaoKhiXong.value ? { ban_giao: {} } : {}) }
  banGiaoKhiXong.value = false
  void theoDoi(caXa.value ? await xuatGom(props.diaBanId, { thon: thon.value, kem_ddk: kemDdk.value, ...chung })
    : await xuat(props.phienId, { bang: props.bang, ...chung }))
})
const dangXuat = computed(() => bamXuat.dang.value || dangMo(viec.value))
const dsHien = computed(() => (!caXa.value ? ds.value : motPhien.value !== null ? dsMot.value : gom.value?.bao_cao ?? []))
// số của các bảng sẽ xuất: bảng đang mở, hoặc ra_soat.xlsx của từng phiên được gom
const tong = computed(() => (caXa.value ? (dsGom.value.length ? tongGom(dsGom.value) : null) : bg.value ? tongCuaBang(bg.value) : null))
const conChuaKiem = computed(() => (caXa.value ? tong.value?.chua ?? 0 : props.chuaKiem))
// cỡ ước lượng của gói hồ sơ GCN / GT theo Phạm vi đang chọn (máy chủ tính sẵn cho từng bảng)
const uoc = computed(() => (xuatHoSo.value === 'khong' ? null
  : uocKem(caXa.value ? dsGom.value.map(p => p.ho_so_kem) : [bg.value?.ho_so_kem], phamVi.value)))

const dangTaiVe = ref<string | null>(null)
const tai = useHanhDong(async (bc: BaoCaoTt, tb = false) => {
  dangTaiVe.value = `${bc.id}${tb ? 'tb' : ''}`
  try {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await (tb ? taiThongBao(bc.id) : taiVe(bc.id)))
    a.download = tb ? bc.thong_bao?.ten || 'ThongBao_KetQua.docx' : bc.ten
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
  } finally {
    dangTaiVe.value = null
  }
})

// gói hồ sơ GCN / GT: xin vé tải rồi cho trình duyệt tải thẳng file ZIP xuống đĩa (dạng luồng — gói nhiều GB cũng được)
const taiHoSo = useHanhDong(async (bc: BaoCaoTt) => {
  dangTaiVe.value = `${bc.id}hs`
  try {
    const v = await veTaiHoSo(bc.id)
    moLienKetTai(v.url, v.ten)
    const [cau, giay] = cauDangTai(v.ten, v.co, 'nút Hồ sơ')
    thongBao(cau, 'success', giay)
  } finally {
    dangTaiVe.value = null
  }
})

const COT: Cot<BaoCaoTt>[] = [
  { khoa: 'ten', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: 'Xuất lúc', giaTri: b => gioMay(b.tao_luc) },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'ban_giao', nhan: 'Bàn giao', giaTri: b => b.ban_giao?.ngay ?? '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

const COT_HS: Cot<HoSoBg>[] = [
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'so_dong', nhan: 'Dòng', giaTri: cauDongHoSo },
  { khoa: 'tinh_trang', nhan: 'Bàn giao', loc: 'chon', giaTri: h => NHAN_TINH_TRANG[h.tinh_trang] },
  { khoa: 'ngay', nhan: 'Ngày bàn giao', giaTri: ngayBanGiao },
  { khoa: 'bao_cao', nhan: 'Báo cáo', lop: 'whitespace-normal' },
  { khoa: 'ghi_chu', nhan: 'Ghi chú', lop: 'whitespace-normal' },
]
// chữ thôn theo cấp địa bàn: 'Thôn' / 'TDP' (27/11/2026)
const chuT = computed(() => chuThon(capXaDangChon()))
const chuTn = computed(() => chuThonNho(capXaDangChon()))
const COT_GOM = computed<Cot<DongGom>[]>(() => [
  { khoa: 'thon', nhan: chuT.value },
  { khoa: 'ma', nhan: 'Phiên' },
  { khoa: 'da_kiem', nhan: 'Đã kiểm', so: true },
  { khoa: 'chua_kiem', nhan: 'Chưa kiểm', so: true },
  { khoa: 'loai_bo', nhan: 'Loại bỏ', so: true },
  { khoa: 'ghi_chu', nhan: 'Ghi chú', lop: 'whitespace-normal', giaTri: p => p.loi || p.canh_bao },
])
const nghin = (n: number) => n.toLocaleString('vi-VN')

// hộp Đánh dấu đã bàn giao / Bỏ đánh dấu (như form Bước 5 trên máy)
const hop = ref<{ kieu: 'danh' | 'bo'; bc: BaoCaoTt } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: (x: boolean) => { if (!x) hop.value = null } })
const ngayBg = ref('')
const ghiChuBg = ref('')
const loiHop = ref('')
function moDanhDau(bc: BaoCaoTt) {
  hop.value = { kieu: 'danh', bc }
  ngayBg.value = bc.ban_giao?.ngay || new Date().toLocaleDateString('sv')    // YYYY-MM-DD theo giờ máy
  ghiChuBg.value = bc.ban_giao?.ghi_chu ?? ''
  loiHop.value = ''
}
function moBo(bc: BaoCaoTt) {
  hop.value = { kieu: 'bo', bc }
  loiHop.value = ''
}
const ghiHop = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  try {
    if (h.kieu === 'danh') {
      const r = await danhDau(h.bc.id, ngayBg.value || null, ghiChuBg.value)
      thongBao(`Đã đánh dấu bàn giao ${r.so_ho_so} hồ sơ`, 'success')
    } else {
      const r = await boDanhDau(h.bc.id)
      thongBao(`Đã bỏ đánh dấu bàn giao ${r.so_ho_so} hồ sơ`)
    }
    hop.value = null
  } catch (e) {
    if (e instanceof LoiApi) {
      loiHop.value = e.loi
      return
    }
    throw e
  }
  await nap()
})
</script>

<template>
  <UModal v-model:open="mo" :title="`Báo cáo Bước 5 — ${caXa ? caXaChu : phien}`" :description="caXa ? `Các ${chuTn} đã OCR xong` : bang"
          :ui="{ content: 'max-w-5xl' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <div class="grid items-end gap-3 md:grid-cols-[1fr_1.4fr_1.4fr_auto]">
          <OTruong nhan="Báo cáo của" :goi-y="`${caXaChu}: gom các ${chuTn} đã OCR xong`">
            <USelect v-model="cua" :items="CUA" class="w-full" />
          </OTruong>
          <OTruong nhan="Chế độ xuất" :goi-y="HELP_CHE_DO_XUAT">
            <USelect v-model="cheDoXuat" :items="CHE_DO_XUAT" class="w-full" />
          </OTruong>
          <OTruong nhan="Phạm vi" :goi-y="HELP_PHAM_VI">
            <USelect v-model="phamVi" :items="PHAM_VI" class="w-full" />
          </OTruong>
          <UButton label="Xuất báo cáo" :icon="bieuTuong('description')" color="primary" :loading="dangXuat" :disabled="caXa && !dsGom.length"
                   @click="bamXuat.chay()" />
        </div>
        <div class="grid items-end gap-3 md:grid-cols-[1fr_2.8fr]">
          <OTruong nhan="Xuất kèm hồ sơ GCN/GT" :goi-y="HELP_XUAT_HO_SO">
            <USelect v-model="xuatHoSo" :items="XUAT_HO_SO" class="w-full" />
          </OTruong>
          <p v-if="uoc" class="pb-1.5 text-sm text-[var(--gtdd-chu-phu)]">{{ cauUocKem(uoc) }}</p>
        </div>
        <template v-if="caXa && gom">
          <UAlert v-if="!xong.length" color="warning" variant="subtle"
                  :description="`Chưa ${chuTn} nào OCR xong — chạy Bước 4 trước.`" />
          <OTruong v-else :nhan="`${chuT} đưa vào báo cáo gom`"
                   :goi-y="`Một ${chuTn}: báo cáo riêng; nhiều ${chuTn}: một báo cáo gom`">
            <USelectMenu v-model="thon" :items="xong" multiple class="w-full" />
          </OTruong>
          <p v-if="chuaXong.length" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chuT }} chưa OCR xong (không có trong báo cáo): {{ chuaXong.join(', ') }}</p>
          <div v-if="coThonDdk" class="flex items-center gap-1">
            <UCheckbox v-model="kemDdk" :label="`Kèm đơn ĐKĐĐ (chưa có GCN) của ${chuTn} chọn`" />
            <span class="text-sm text-[var(--gtdd-chu-phu)]">— {{ thonDdk.length ? thonDdk.join(', ') : `${chuTn} chọn chưa có phiên đơn` }}</span>
          </div>
          <template v-if="dsGom.length">
            <p class="text-sm font-medium">Phiên đưa vào báo cáo</p>
            <!-- không chia trang có chủ đích: mỗi thôn chọn một, hai dòng (kèm đơn) — vài chục dòng là nhiều nhất, cuộn trong khung -->
            <BangDuLieu :cot="COT_GOM" :dong="dsGom" khoa-dong="ma" :nhan-dong="p => p.ma" :co-trang="0" :cao="240" khong-tim />
            <UAlert v-for="p in dsGom.filter(x => x.loi)" :key="`loi-${p.ma}`" color="error" variant="subtle"
                    :description="`Bảng rà soát ${p.thon}${p.don ? ' (đơn)' : ''}: ${p.loi} — bỏ ${chuTn} đó khỏi báo cáo gom.`" />
            <UAlert v-for="p in dsGom.filter(x => x.canh_bao)" :key="`cb-${p.ma}`" color="warning" variant="subtle"
                    :description="`${p.thon}${p.don ? ' (đơn)' : ''}: ${p.canh_bao}`" />
          </template>
        </template>
        <template v-if="coDdk">
          <UCheckbox v-model="kemTb" label="Kèm Thông báo kết quả đăng ký đất đai"
                     description="Mỗi hồ sơ đơn một thông báo, gộp một file Word để in." />
          <div v-if="kemTb" class="grid gap-3 md:grid-cols-2">
            <OTruong nhan="Số thông báo bắt đầu" goi-y="Để trống: tiếp sau số đã cấp; không cấp trùng">
              <UInputNumber v-model="soTb" :min="1" placeholder="Tự động" class="w-full" />
            </OTruong>
            <OTruong nhan="Ngày thông báo" goi-y="Để trống: hôm nay"><UInput v-model="ngayTb" type="date" class="w-full" /></OTruong>
          </div>
        </template>
        <UCheckbox v-model="banGiaoKhiXong" :label="NHAN_BAN_GIAO_KHI_XONG" :description="GOI_Y_BAN_GIAO_KHI_XONG" />
        <UAlert v-if="conChuaKiem && !tach" color="warning" variant="subtle"
                :description="cauConChuaKiem(conChuaKiem, caXa ? thonConChuaKiem(dsGom) : [])" />
        <div v-if="tong" class="flex flex-wrap gap-2">
          <Metric nhan="Đã kiểm" :gia-tri="nghin(tong.da)" />
          <Metric nhan="Chưa kiểm" :gia-tri="nghin(tong.chua)" goi-y="Bước 5 coi là chưa đạt chuẩn" />
          <Metric nhan="Loại bỏ" :gia-tri="nghin(tong.loai)" goi-y="Không vào báo cáo" />
          <Metric nhan="Hồ sơ chưa kiểm hết" :gia-tri="`${nghin(tong.hsChua)} / ${nghin(tong.hs)}`" />
          <Metric nhan="Đã bàn giao" :gia-tri="nghin(tong.daBg)" goi-y="Không xuất lại (trừ Phạm vi Tất cả)" />
          <Metric nhan="Chờ bàn giao" :gia-tri="nghin(tong.choBg)" goi-y="Lần xuất tới có các hồ sơ này" />
        </div>
        <UAlert v-if="tong?.sua && phamVi !== 'sua-sau-ban-giao'" color="warning" variant="subtle"
                :description="cauSuaSauBanGiao({ sua_sau_ban_giao: tong.sua, ma_sua: tong.maSua })" />
        <UAlert v-if="viec && dangMo(viec)" color="info" variant="subtle" :icon="bieuTuong('hourglass_top')" :description="cauViec(viec)" />
        <UAlert v-if="loiViec" color="error" variant="subtle" :description="loiViec" class="whitespace-pre-line" />
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />

        <p class="text-sm font-medium">Báo cáo đã xuất{{ caXa && motPhien === null ? ` (gom nhiều ${chuTn})` : '' }}</p>
        <BangDuLieu :cot="COT" :dong="dsHien" khoa-dong="id" :nhan-dong="b => b.ten" :dang-tai="dangTai" khong-tim
                    :trong="caXa && motPhien === null ? 'Chưa xuất báo cáo gom nào' : 'Phiên này chưa xuất báo cáo nào'">
          <template #o-ten="{ dong }">
            <span>{{ dong.ten }}</span>
            <UBadge v-if="NHAN_PHAM_VI[dong.pham_vi ?? '']" :label="NHAN_PHAM_VI[dong.pham_vi ?? '']" color="neutral" variant="subtle" size="sm" class="ml-1.5" />
            <UBadge v-if="dong.dat_kiem_cong_thuc === false" label="chưa đạt kiểm công thức" color="warning" variant="subtle" size="sm" class="ml-1.5" />
            <UBadge v-if="dong.ho_so_kem && cauGoiThieu(dong.ho_so_kem)" :label="`gói hồ sơ: ${cauGoiThieu(dong.ho_so_kem)}`" color="warning" variant="subtle"
                    size="sm" class="ml-1.5" />
            <UBadge v-if="driveCua(dong)?.so_thieu" :label="`Drive: thiếu ${driveCua(dong)!.so_thieu} tệp`" color="warning" variant="subtle" size="sm"
                    class="ml-1.5" />
          </template>
          <template #o-ban_giao="{ dong }">
            <span v-if="dong.ban_giao" class="text-[var(--ui-success)]">
              Đã bàn giao {{ ngayVn(dong.ban_giao.ngay) }}<span v-if="dong.ban_giao.ghi_chu" class="text-[var(--gtdd-chu-phu)]"> · {{ dong.ban_giao.ghi_chu }}</span>
            </span>
            <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa bàn giao</span>
          </template>
          <template #o-thao_tac="{ dong }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Tải về" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === `${dong.id}`"
                       :aria-label="`Tải về ${dong.ten}`" @click="tai.chay(dong)" />
              <UButton v-if="dong.ho_so_kem" :label="`Hồ sơ${dong.ho_so_kem.co ? ` (${coHien(dong.ho_so_kem.co)})` : ''}`" :icon="bieuTuong('tai')"
                       color="neutral" variant="outline" size="xs" :loading="dangTaiVe === `${dong.id}hs`"
                       :aria-label="`Tải gói hồ sơ GCN/GT của ${dong.ten}`" @click="taiHoSo.chay(dong)" />
              <UButton v-if="dong.thong_bao" label="Thông báo" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs"
                       :loading="dangTaiVe === `${dong.id}tb`" :aria-label="`Tải Thông báo kết quả của ${dong.ten}`" @click="tai.chay(dong, true)" />
              <UButton v-if="driveCua(dong)?.trang_thai === 'xong' && driveCua(dong)!.url" label="Drive" :icon="bieuTuong('open_in_new')" color="neutral"
                       variant="outline" size="xs" :to="driveCua(dong)!.url!" target="_blank" :aria-label="`Mở thư mục bàn giao của ${dong.ten} trên Drive`" />
              <UTooltip v-else-if="driveCua(dong)" :text="driveCua(dong)!.loi" :disabled="!driveCua(dong)!.loi">
                <UBadge :label="cauDriveCho(driveCua(dong)!)" color="neutral" variant="subtle" size="sm" class="self-center" />
              </UTooltip>
              <UButton v-if="!dong.ban_giao" label="Đánh dấu đã bàn giao" :icon="bieuTuong('check_circle')" color="neutral" variant="outline" size="xs"
                       :disabled="!dong.so_ho_so" :aria-label="`Đánh dấu đã bàn giao ${dong.ten}`" @click="moDanhDau(dong)" />
              <template v-else>
                <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="xs" :aria-label="`Sửa ngày bàn giao ${dong.ten}`"
                         @click="moDanhDau(dong)" />
                <UButton label="Bỏ đánh dấu" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ đánh dấu bàn giao ${dong.ten}`" @click="moBo(dong)" />
              </template>
            </div>
          </template>
        </BangDuLieu>
        <p v-if="so" class="text-sm text-[var(--gtdd-chu-phu)]">
          Sổ bàn giao của địa bàn: {{ so.so_ho_so.toLocaleString('vi-VN') }} hồ sơ đã bàn giao trong {{ so.bao_cao.length }} báo cáo.
        </p>

        <template v-if="!caXa && bg && bg.ho_so.length">
          <div class="flex items-center justify-between gap-2">
            <p class="text-sm font-medium">Hồ sơ của bảng</p>
            <UButton :label="moHoSo ? 'Ẩn danh sách' : `Xem ${nghin(bg.ho_so.length)} hồ sơ`" :icon="bieuTuong('mo_rong')" :ui="{ leadingIcon: moHoSo ? 'rotate-180' : '' }"
                     color="neutral" variant="ghost" size="xs" @click="moHoSo = !moHoSo" />
          </div>
          <BangDuLieu v-if="moHoSo" :cot="COT_HS" :dong="bg.ho_so" khoa-dong="ma" :nhan-dong="h => h.ma" :co-trang="20" :cao="360"
                      ten-csv="ho_so_ban_giao" trong="Bảng chưa có hồ sơ nào">
            <template #o-tinh_trang="{ dong }">
              <UBadge :label="NHAN_TINH_TRANG[dong.tinh_trang]" :color="MAU_TINH_TRANG[dong.tinh_trang]" variant="subtle" size="sm" />
            </template>
          </BangDuLieu>
        </template>

        <UModal v-model:open="moHop" :title="hop?.kieu === 'bo' ? 'Bỏ đánh dấu bàn giao?' : 'Đánh dấu đã bàn giao'" :ui="{ content: 'max-w-md' }">
          <template #body>
            <div v-if="hop" class="flex flex-col gap-3">
              <p class="text-sm">
                <strong>{{ hop.bc.ten }}</strong> — {{ hop.bc.so_ho_so }} hồ sơ.
                <template v-if="hop.kieu === 'danh'">Các hồ sơ này vào sổ bàn giao; lần xuất Bước 5 sau không có lại chúng.</template>
                <template v-else>Các hồ sơ này ra khỏi sổ bàn giao; lần xuất Bước 5 sau có lại chúng.</template>
              </p>
              <template v-if="hop.kieu === 'danh'">
                <UFormField label="Ngày bàn giao"><UInput v-model="ngayBg" type="date" class="w-full" /></UFormField>
                <UFormField label="Ghi chú" help="Ví dụ người nhận, nơi nhận (không bắt buộc).">
                  <UInput v-model="ghiChuBg" maxlength="300" placeholder="VPĐK" class="w-full" />
                </UFormField>
              </template>
              <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
            </div>
          </template>
          <template #footer>
            <div class="flex w-full gap-2">
              <UButton :label="hop?.kieu === 'bo' ? 'Bỏ đánh dấu' : 'Đánh dấu đã bàn giao'" :color="hop?.kieu === 'bo' ? 'error' : 'primary'"
                       class="flex-1 justify-center" :loading="ghiHop.dang.value" @click="ghiHop.chay()" />
              <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHop = false" />
            </div>
          </template>
        </UModal>
      </div>
    </template>
  </UModal>
</template>
