<script setup lang="ts">
// Mục Hồ sơ của trang Điện thoại (TrangChup.vue — 19/11/2026, người dùng: iPhone chưa build được app Bá Nin Quét vì không có máy Mac,
// "mở thêm 1 cách kết nối và chạy trên web rồi gửi thông tin lên như khi trước"): chụp hồ sơ cho trang Tiếp nhận trên trình duyệt điện
// thoại, như trang điện thoại 8510 cũ và app Bá Nin Quét, gọi cùng tuyến của máy chủ trung tâm (trung_tam/routers/tiep_nhan.py):
// - Danh sách: ô Thôn (nhớ trên máy này), Hồ sơ mới, Chụp bổ sung hồ sơ chưa chuyển (của mọi điện thoại), hồ sơ hôm nay của tài khoản.
// - Một hồ sơ: mã (máy chủ đọc từ bìa sau khi gửi trang GCN 1; sửa tay được), hai nhóm GCN / GT — Chụp (máy ảnh, capture=environment) hoặc
//   Ảnh (chọn nhiều ảnh có sẵn, gửi lần lượt), chạm ảnh để Chụp lại / Xóa trang; Dùng GT của hồ sơ khác khi chưa có GT; Hồ sơ kế tiếp,
//   Hủy hồ sơ. Bỏ bước Hoàn tất (20/11/2026, người dùng: "bỏ cái trạng thái đang chụp đi … đỡ mất công 1 lần ấn hoàn tất"): máy chủ tự coi
//   hồ sơ là xong khi 2 phút không nhận ảnh mới; chụp thêm vào hồ sơ đã chuyển thì máy chủ tự thu hồi và OCR lại ở lần chuyển sau.
// Trước khi gửi, mỗi ảnh được cắt trên máy như app Android (cat_anh/: GT → thẻ 1012 × 638, GCN → tờ giấy nắn ≤ 2500 px, không thấy →
// toàn ảnh ≤ 2500 px; hỏng → ảnh gốc). Ảnh đã cắt vào hàng đợi gửi bền (hang-doi-gui.ts — 28/11/2026, CN-7: IndexedDB theo người đăng
// nhập, tối đa 24 giờ) rồi gửi lần lượt, mỗi ảnh kèm `op` riêng: mất mạng / máy chủ bận thì giữ và tự gửi lại cùng op (máy chủ trả trang
// đã nhận, không thêm trang trùng) khi có mạng, khi trang hiện lại, theo nhịp giãn dần; tải lại trang vẫn còn. Ảnh chờ hiện trong lưới
// (dấu đồng hồ) và dòng "N ảnh đang chờ gửi"; ảnh máy chủ từ chối (hồ sơ đã hủy…) dừng, chờ Thử lại / Bỏ. Lệnh đổi hồ sơ gửi kèm
// `rev`; máy tính vừa đổi hồ sơ (409 du_lieu_doi) → nạp lại bản mới, báo làm lại. Ảnh xem trước tải bằng phiên (URL blob, không lưu).
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { trungTam, type DiaBanTt } from '../../api/trung-tam'
import { phienWeb, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_3 } from '../../gioi-han'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import { type DsTt, duongAnhTrang, type HoSoTt, maHien, nhanThieuTrang, type TrangTt } from '../tiep_nhan/trung-tam'
import { nhanCanhBaoTrang, nhanLyDoKiemMa } from '../tiep_nhan/nhan-kiem-lo'
import { anhDeGui } from './cat_anh/gui_anh'
import { cauDangGui, dongHoSo, khoaAnh, KHOA_THON_CHUP, nhanTrangThaiHoSo, trangNhom } from './chup'
import { cauLoiCho, choGuiLai, docQuaHan, donCho, guiHangDoi, HAN_CHO_MS, type KhoCho, khoCho, type MucCho, themCho } from './hang-doi-gui'

type Loai = 'GCN' | 'GT'
interface HoSoKhac { id: number; ma: string | null; thon: string; so_trang: { GCN: number; GT: number }; thieu: string; thiet_bi: string
  cua_toi: boolean; gio: string }

const props = defineProps<{ diaBan: number }>()
const NHIP_MS = 5000
const KHOA_HO_SO = 'banin_chup_ho_so'
const NHOM = computed<{ loai: Loai; ten: string }[]>(() => [{ loai: 'GCN', ten: 'GCN' }, { loai: 'GT', ten: chu('chup.gt_the') }])

const xem = ref<'ds' | 'ho_so' | 'bo_sung' | 'gt_khac'>('ds')
const ds = ref<HoSoTt[] | null>(null)
const dsThon = ref<string[]>([])
const capXa = ref('')                                    // 'Xã' / 'Phường'…: ô Thôn hay TDP (27/11/2026; trang điện thoại không có ô Địa bàn)
const thon = ref(doc(localStorage, KHOA_THON_CHUP) ?? '')
const hs = ref<HoSoTt | null>(null)
const khac = ref<HoSoKhac[] | null>(null)
const loiDs = ref('')
const dang = ref('')                                     // việc đang chạy (nhãn) — khóa các nút khác
const cat = ref<{ xong: number; tong: number } | null>(null)  // đang cắt ảnh trên máy trước khi vào hàng đợi
const suaMa = ref(false)
const oMa = ref('')
const hoiHuy = ref(false)
const anh = reactive<Record<number, { khoa: string; url: string }>>({})
const oTep = reactive<Record<string, HTMLInputElement | null>>({})
let thay: number | null = null                           // trang đang chụp lại (Chụp lại một ảnh)

const dangChup = computed(() => !!hs.value && hs.value.trang_thai !== 'huy')     // chụp / sửa được: mọi hồ sơ chưa hủy
const ban = computed(() => !!dang.value || !!cat.value)
const dsHien = computed(() => (ds.value ?? []).filter(h => h.trang_thai !== 'huy'))

function doc(kho: Storage, k: string) { try { return kho.getItem(k) } catch { return null } }
function ghi(kho: Storage, k: string, v: string | null) {
  try { if (v === null) kho.removeItem(k); else kho.setItem(k, v) } catch { /* trình duyệt chặn lưu */ }
}
watch(thon, v => ghi(localStorage, KHOA_THON_CHUP, v || null))

function baoLoi(e: unknown) {
  if (!phienWeb()) return                                // 401: trung-tam.ts đã bỏ phiên → TrangChup về màn quét mã
  if (e instanceof LoiApi && e.ma === 'du_lieu_doi' && e.than.hien_tai) {
    datHs(e.than.hien_tai as HoSoTt)
    thongBao(chu('chup.ho_so_vua_doi'), 'warning')
    return
  }
  thongBao(e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu'), 'error')
}
async function lam(viec: string, f: () => Promise<void>) {
  if (ban.value) return
  dang.value = viec
  try { await f() } catch (e) { baoLoi(e) } finally { dang.value = '' }
}

// ---------------------------------------------------------------------------------------------------- danh sách
async function napDs() {
  try {
    // danh sách và hồ sơ đang mở hỏi theo nhịp NHIP_MS (capNhat): lượt sau là lần thử lại → tắt thử lại của lớp gọi chung
    const r = await trungTam.get<DsTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { cua_toi: 1 }, { thuLai: false })
    ds.value = r.ho_so
    dsThon.value = r.thon
    if (!r.thon.includes(thon.value)) thon.value = r.thon[0] ?? ''
    loiDs.value = ''
  } catch (e) {
    if (phienWeb() && ds.value === null) loiDs.value = e instanceof LoiApi ? e.loi : chu('chup.khong_toi_may_chu')
  }
}

function veDs() {
  xem.value = 'ds'
  hs.value = null
  suaMa.value = false
  ghi(sessionStorage, KHOA_HO_SO, null)
  boAnh(new Set())
  void napDs()
}

// ---------------------------------------------------------------------------------------------------- một hồ sơ
function datHs(h: HoSoTt) {
  hs.value = h
  ghi(sessionStorage, KHOA_HO_SO, String(h.id))
  void napAnh(h)
}
async function moHs(id: number) {
  const h = await trungTam.get<HoSoTt>(`/api/v1/tiep-nhan/${id}`)
  xem.value = 'ho_so'
  suaMa.value = false
  datHs(h)
}
const taoMoi = (t = thon.value) => lam('tao', async () => {
  if (!t) throw new LoiApi(422, 'thieu_thon', chu('chup.chon_thon_truoc', { thon: chuThonNho(capXa.value) }))
  boAnh(new Set())
  await moHs((await trungTam.post<HoSoTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { thon: t })).id)
})

function boAnh(con: Set<number>) {
  for (const k of Object.keys(anh).map(Number)) {
    if (con.has(k)) continue
    URL.revokeObjectURL(anh[k]!.url)
    delete anh[k]
  }
}
/** Ảnh xem trước (cạnh 320) của các trang chưa có / vừa xoay, nắn ở máy tính. */
async function napAnh(h: HoSoTt) {
  boAnh(new Set(h.trang.map(t => t.id)))
  for (const t of h.trang) {
    const k = khoaAnh(t)
    if (anh[t.id]?.khoa === k) continue
    try {
      const b = await trungTam.blob(duongAnhTrang(h.id, t, 320))
      if (hs.value?.id !== h.id) return
      const cu = anh[t.id]
      anh[t.id] = { khoa: k, url: URL.createObjectURL(b) }
      if (cu) URL.revokeObjectURL(cu.url)
    } catch { /* ảnh xem trước không tải được: ô trống, không chặn việc */ }
  }
}

function chup(loai: Loai, album = false, t: TrangTt | null = null) {
  thay = t?.id ?? null
  oTep[`${album ? 'album' : 'chup'}-${loai}`]?.click()
}
function chonTep(loai: Loai, e: Event) {
  const o = e.target as HTMLInputElement
  const tep = [...(o.files ?? [])]
  o.value = ''
  const t = thay
  thay = null
  if (tep.length) void guiAnh(loai, tep, t)
}
async function guiAnh(loai: Loai, tep: File[], thayId: number | null) {
  const h = hs.value
  if (!h || ban.value) return
  const k = kho.value ??= await khoCho()
  cat.value = { xong: 0, tong: tep.length }
  try {
    for (const [i, f] of tep.entries()) {
      const a = await anhDeGui(f, loai)                   // cắt / thu nhỏ trên máy như app Android; hỏng thì gửi ảnh gốc
      await themCho(k, { nguoi: web.email, diaBan: props.diaBan, hoSo: h.id, nhan: maHien(h), loai, op: crypto.randomUUID(),
        thay: thayId && i === 0 ? thayId : null, anh: a.anh, tao: Date.now() })
      cat.value.xong = i + 1
      await napCho()
      void bom()                                          // gửi ngay trong lúc cắt ảnh sau
    }
  } catch (e) {
    baoLoi(e)
  } finally {
    cat.value = null
  }
}

// ---------------------------------------------------------------------------------------------------- hàng đợi gửi
interface AnhCho { id: number; hoSo: number; nhan: string; loai: Loai; url: string; loi?: string; loiMa?: string; loiStatus?: number; loiGoc?: string }
const kho = shallowRef<KhoCho | null>(null)
const cho = ref<AnhCho[]>([])                            // ảnh chờ của người đang đăng nhập (URL blob từ hàng đợi)
const dangGuiId = ref<number | null>(null)
const tinhMang = ref<'' | 'mat_mang' | 'ban'>('')        // lần gửi gần nhất lỗi tạm: mất mạng / máy chủ bận
let lanTam = 0
let henGui: ReturnType<typeof setTimeout> | null = null
let dangBom = false
let bomLai = false
let daGo = false

const soCho = computed(() => cho.value.filter(c => !c.loi).length)
const choDung = computed(() => cho.value.filter(c => c.loi))
const choCua = (loai: Loai) => cho.value.filter(c => c.hoSo === hs.value?.id && c.loai === loai)
const dongCho = computed(() => {
  if (cat.value) return cauDangGui(cat.value.xong, cat.value.tong, true)
  if (!soCho.value) return ''
  if (dangGuiId.value !== null) return soCho.value > 1 ? `${cauDangGui(0, 1)} · ${chu('chup.anh_cho', { so: soCho.value })}` : cauDangGui(0, 1)
  const dau = chu('chup.anh_dang_cho_gui', { so: soCho.value })
  return tinhMang.value ? `${dau} · ${chu(tinhMang.value === 'mat_mang' ? 'chup.mat_mang' : 'chup.may_chu_ban')}` : dau
})

async function napCho() {
  if (!kho.value) return
  const ds = (await kho.value.tatCa()).filter(m => m.nguoi === web.email)
  const cu = new Map(cho.value.map(c => [c.id, c.url]))
  cho.value = ds.map(m => ({ id: m.id, hoSo: m.hoSo, nhan: m.nhan, loai: m.loai, loi: m.loi, loiMa: m.loiMa, loiStatus: m.loiStatus, loiGoc: m.loiGoc, url: cu.get(m.id) ?? URL.createObjectURL(m.anh) }))
  const con = new Set(ds.map(m => m.id))
  for (const [id, url] of cu) if (!con.has(id)) URL.revokeObjectURL(url)
}
async function guiMot(m: MucCho) {
  const d = new FormData()
  d.append('anh', m.anh, 'trang.jpg')                     // không gửi / không giữ tên tệp gốc
  d.append('loai', m.loai)
  d.append('op', m.op)                                    // gửi lại cùng op: máy chủ trả trang đã nhận, không thêm trang trùng
  if (m.thay) d.append('thay', String(m.thay))
  await trungTam.guiForm(`/api/v1/tiep-nhan/${m.hoSo}/trang`, d)
}
/** Gửi các ảnh chờ (một lượt chạy một lúc; gọi khi đang chạy thì chạy thêm một lượt sau). Lỗi tạm → hẹn lượt sau giãn dần. */
async function bom() {
  if (henGui) clearTimeout(henGui)
  henGui = null
  const k = kho.value
  if (!k || daGo || !phienWeb()) return
  if (dangBom) {
    bomLai = true
    return
  }
  dangBom = true
  try {
    for (let lai = true; lai;) {
      bomLai = false
      const kq = await guiHangDoi(k, web.email, guiMot, m => { dangGuiId.value = m.id })
      dangGuiId.value = null
      const quaHan = docQuaHan()                          // trang mở liền quá hạn lưu: ảnh quá hạn bị bỏ ngay trong lượt gửi
      if (quaHan) thongBao(chu('chup.bo_anh_qua_han', { so: quaHan, gio: HAN_CHO_MS / 3600_000 }), 'warning')
      await napCho()
      if (kq.daGui.length) {
        lanTam = 0
        tinhMang.value = ''
        if (kq.daGui.length > 1) thongBao(chu('chup.da_gui_anh', { so: kq.daGui.length }), 'success')
      }
      if (kq.dung[0]) thongBao(kq.dung[0].loi, 'error')
      if ([...kq.daGui, ...kq.dung.map(d => d.m)].some(m => m.hoSo === hs.value?.id)) void lamMoiHs()
      if (kq.tam) {
        lanTam++
        tinhMang.value = kq.tam.status === 0 ? 'mat_mang' : 'ban'
        if (!daGo) henGui = setTimeout(() => { void bom() }, choGuiLai(lanTam, kq.tam.doi))
      }
      lai = bomLai && !kq.tam && !kq.hetPhien
    }
  } finally {
    dangBom = false
    dangGuiId.value = null
  }
}
function thuLaiNgay() {
  lanTam = 0
  void bom()
}
async function thuLaiAnh(c: AnhCho) {
  await kho.value?.datLoi(c.id, undefined)
  await napCho()
  void bom()
}
async function boAnhCho(c: AnhCho) {
  await kho.value?.xoa(c.id)
  await napCho()
  void bom()                                              // ảnh sau của cùng hồ sơ hết bị chặn
}
const khiCoMang = () => { void bom() }
/** Không lưu bền được (IndexedDB hỏng) mà còn ảnh chờ: hỏi trước khi rời trang. */
const khiRoi = (e: BeforeUnloadEvent) => {
  if (kho.value && !kho.value.ben && cho.value.length) e.preventDefault()
}
const xoaTrang = (t: TrangTt) => lam('xoa', async () => {
  const r = await trungTam.del<{ ho_so: HoSoTt }>(`/api/v1/tiep-nhan/${hs.value!.id}/trang/${t.id}`)
  datHs(r.ho_so)
})
const menuTrang = (t: TrangTt) => [[
  { label: chu('chup.chup_lai'), icon: bieuTuong('add_a_photo'), onSelect: () => chup(t.loai, false, t) },
  { label: chu('chup.xoa_trang'), icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { void xoaTrang(t) } },
]]

function batSuaMa() {
  oMa.value = hs.value?.ma ?? hs.value?.ma_goi_y ?? ''
  suaMa.value = true
}
const luuMa = () => lam('ma', async () => {
  const ma = oMa.value.trim()
  if (!ma) throw new LoiApi(422, 'thieu_ma', chu('chup.nhap_ma_ho_so'))
  datHs(await trungTam.put<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/ma`, { ma, rev: hs.value!.rev, boi: 'dien_thoai' }))
  suaMa.value = false
})
const keTiep = () => lam('ke_tiep', async () => {
  const thonHs = hs.value!.thon
  boAnh(new Set())
  await moHs((await trungTam.post<HoSoTt>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan`, { thon: thonHs })).id)
})
const huy = () => lam('huy', async () => {
  hoiHuy.value = false
  await trungTam.del(`/api/v1/tiep-nhan/${hs.value!.id}`)
  thongBao(chu('chup.da_huy_ho_so'), 'info')
  veDs()
})

// ---------------------------------------------------------------------------------------------------- chụp bổ sung, GT của hồ sơ khác
const moBoSung = () => lam('bo_sung', async () => {
  khac.value = null
  xem.value = 'bo_sung'
  khac.value = (await trungTam.get<{ ho_so: HoSoKhac[] }>(`/api/v1/dia-ban/${props.diaBan}/tiep-nhan/bo-sung`)).ho_so
})
const chonBoSung = (k: HoSoKhac) => lam('mo_lai', async () => {
  await trungTam.post(`/api/v1/tiep-nhan/${k.id}/mo-lai`, {})
  boAnh(new Set())
  await moHs(k.id)
})
const moGtKhac = () => lam('gt_khac', async () => {
  khac.value = null
  xem.value = 'gt_khac'
  khac.value = (await trungTam.get<{ ho_so: HoSoKhac[] }>(`/api/v1/tiep-nhan/${hs.value!.id}/nguon-gt`)).ho_so
})
const chonGt = (k: HoSoKhac) => lam('gt_khac', async () => {
  xem.value = 'ho_so'
  datHs(await trungTam.post<HoSoTt>(`/api/v1/tiep-nhan/${hs.value!.id}/gt-tu/${k.id}`, { rev: hs.value!.rev }))
  thongBao(chu('chup.da_dung_gt', { ma: k.ma ?? chu('chup.ho_so_khac') }), 'success')
})
const dongKhac = (k: HoSoKhac) =>
  [k.thon, `GCN ${k.so_trang.GCN} · GT ${k.so_trang.GT}`, k.cua_toi ? chu('chup.may_nay') : k.thiet_bi, k.gio].filter(Boolean).join(' · ')

// ---------------------------------------------------------------------------------------------------- tự cập nhật
let hen: ReturnType<typeof setInterval> | null = null
async function capNhat() {
  if (document.visibilityState !== 'visible' || ban.value || suaMa.value) return
  if (xem.value === 'ds') return napDs()
  if (xem.value === 'ho_so' && hs.value) await lamMoiHs()
}
/** Đọc lại hồ sơ đang mở (sau nhịp tự cập nhật, sau khi hàng đợi gửi xong ảnh của hồ sơ này). */
async function lamMoiHs() {
  const id = hs.value?.id
  if (!id || xem.value !== 'ho_so') return
  try {
    const h = await trungTam.get<HoSoTt>(`/api/v1/tiep-nhan/${id}`, undefined, { thuLai: false })
    if (hs.value?.id === h.id && !ban.value) datHs(h)
  } catch { /* lượt sau thử lại */ }
}
const khiHien = () => {
  void capNhat()
  if (document.visibilityState === 'visible') void bom()
}

onMounted(async () => {
  void trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
    .then(ds => { capXa.value = ds.find(d => d.id === props.diaBan)?.cap_xa ?? '' }).catch(() => {})     // đọc không được: chữ chung Thôn / TDP
  void (async () => {                                     // hàng đợi: bỏ ảnh của người khác / quá hạn, rồi gửi tiếp ảnh còn chờ
    const k = kho.value ??= await khoCho()
    await donCho(k, web.email)
    const quaHan = docQuaHan()
    if (quaHan) thongBao(chu('chup.bo_anh_qua_han', { so: quaHan, gio: HAN_CHO_MS / 3600_000 }), 'warning')
    await napCho()
    void bom()
  })()
  await napDs()
  const id = Number(doc(sessionStorage, KHOA_HO_SO))
  if (id) {
    try { await moHs(id) } catch { ghi(sessionStorage, KHOA_HO_SO, null) }
  }
  hen = setInterval(() => { void capNhat() }, NHIP_MS)
  document.addEventListener('visibilitychange', khiHien)
  addEventListener('online', khiCoMang)
  addEventListener('beforeunload', khiRoi)
})
onBeforeUnmount(() => {
  daGo = true
  if (hen) clearInterval(hen)
  if (henGui) clearTimeout(henGui)
  document.removeEventListener('visibilitychange', khiHien)
  removeEventListener('online', khiCoMang)
  removeEventListener('beforeunload', khiRoi)
  boAnh(new Set())
  for (const c of cho.value) URL.revokeObjectURL(c.url)
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <!-- ======================================================================================= hàng đợi gửi (mọi màn của mục) -->
    <p v-if="kho && !kho.ben" class="text-xs text-[var(--ui-warning)]">{{ chu('chup.khong_luu_duoc_anh') }}</p>
    <div v-if="dongCho" class="flex items-center gap-2 text-sm" role="status">
      <UIcon :name="bieuTuong(dangGuiId !== null || cat ? 'autorenew' : 'schedule')" class="size-5 shrink-0"
             :class="{ 'animate-spin': dangGuiId !== null || cat }" />
      <span class="min-w-0 flex-1">{{ dongCho }}</span>
      <UButton v-if="!cat && dangGuiId === null" :label="chu('chup.thu_lai_ngay')" color="neutral" variant="outline" size="sm" @click="thuLaiNgay" />
    </div>
    <div v-for="c in choDung" :key="`d${c.id}`" class="flex items-center gap-2 rounded-md border border-[var(--ui-border)] p-2">
      <img :src="c.url" alt="" class="size-12 shrink-0 rounded-sm object-cover">
      <span class="min-w-0 flex-1 text-xs">
        <b class="block truncate">{{ c.nhan }} · {{ c.loai }}</b>
        <span class="text-[var(--ui-error)]">{{ cauLoiCho(c) }}</span>
      </span>
      <UButton :label="chu('chung.thu_lai')" color="neutral" variant="outline" size="sm" @click="thuLaiAnh(c)" />
      <UButton :label="chu('chup.bo')" color="error" variant="ghost" size="sm" @click="boAnhCho(c)" />
    </div>

    <!-- ======================================================================================= danh sách -->
    <template v-if="xem === 'ds'">
      <p v-if="loiDs" class="text-sm text-[var(--ui-error)]">{{ loiDs }}</p>
      <UFormField :label="chuThon(capXa)">
        <USelect v-model="thon" :items="dsThon" :placeholder="chu('chup.chon_thon', { thon: chuThonNho(capXa) })" size="lg" class="w-full" />
      </UFormField>
      <UButton :label="chu('chup.ho_so_moi')" :icon="bieuTuong('add')" size="xl" block :loading="dang === 'tao'" :disabled="ban || !thon"
               @click="taoMoi()" />
      <UButton :label="chu('chup.chup_bo_sung_ho_so_khac')" :icon="bieuTuong('add_a_photo')" color="neutral" variant="outline" size="lg" block
               :disabled="ban" @click="moBoSung" />
      <h2 class="mt-2 text-sm font-semibold">{{ chu('chup.ho_so_hom_nay') }}</h2>
      <div v-if="ds === null && !loiDs" class="flex flex-col gap-2">
        <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-14 w-full" />
      </div>
      <p v-else-if="!dsHien.length" class="text-sm text-[var(--ui-text-muted)]">{{ chu('chup.chua_co_ho_so_hom_nay') }}</p>
      <UButton v-for="h in dsHien" :key="h.id" color="neutral" variant="outline" size="lg" block class="justify-start text-left"
               :disabled="ban" @click="lam('mo', () => moHs(h.id))">
        <span class="min-w-0 flex-1">
          <b class="block truncate">{{ maHien(h) }}</b>
          <span class="block truncate text-xs text-[var(--ui-text-muted)]">{{ dongHoSo(h) }}</span>
        </span>
      </UButton>
    </template>

    <!-- ======================================================================================= chụp bổ sung / GT hồ sơ khác -->
    <template v-else-if="xem === 'bo_sung' || xem === 'gt_khac'">
      <div class="flex items-center gap-2">
        <UButton :icon="bieuTuong('arrow_back')" color="neutral" variant="ghost" :aria-label="chu('chup.quay_lai')"
                 @click="xem === 'bo_sung' ? veDs() : (xem = 'ho_so')" />
        <h2 class="text-base font-semibold">{{ xem === 'bo_sung' ? chu('chup.chup_bo_sung') : chu('chup.dung_gt_ho_so_khac') }}</h2>
      </div>
      <p class="text-sm text-[var(--ui-text-muted)]">
        {{ xem === 'bo_sung' ? chu('chup.bo_sung_mo_ta') : chu('chup.gt_khac_mo_ta') }}
      </p>
      <div v-if="khac === null" class="flex flex-col gap-2">
        <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-14 w-full" />
      </div>
      <p v-else-if="!khac.length" class="text-sm text-[var(--ui-text-muted)]">
        {{ xem === 'bo_sung' ? chu('chup.chua_co_ho_so_chua_chuyen') : chu('chup.chua_co_ho_so_gt') }}
      </p>
      <UButton v-for="k in khac ?? []" :key="k.id" color="neutral" variant="outline" size="lg" block class="justify-start text-left"
               :disabled="ban" @click="xem === 'bo_sung' ? chonBoSung(k) : chonGt(k)">
        <span class="min-w-0 flex-1">
          <b class="block truncate">{{ k.ma || chu('chup.chua_co_ma') }}</b>
          <span class="block truncate text-xs text-[var(--ui-text-muted)]">{{ dongKhac(k) }}</span>
          <span v-if="xem === 'bo_sung' && k.thieu" class="block text-xs text-[var(--ui-warning)]">{{ nhanThieuTrang(k.thieu) }}</span>
        </span>
      </UButton>
    </template>

    <!-- ======================================================================================= một hồ sơ -->
    <template v-else-if="hs">
      <div class="flex items-center gap-2">
        <UButton :icon="bieuTuong('arrow_back')" color="neutral" variant="ghost" :aria-label="chu('chup.ve_danh_sach')" :disabled="ban" @click="veDs" />
        <span class="min-w-0 flex-1 truncate text-sm text-[var(--ui-text-muted)]">{{ hs.thon }}</span>
        <UBadge v-if="['da_chuyen', 'huy'].includes(hs.trang_thai)" :label="nhanTrangThaiHoSo(hs)" color="neutral" variant="subtle" />
      </div>

      <UCard :ui="{ body: 'p-3 sm:p-3' }">
        <div class="text-xs text-[var(--ui-text-muted)]">{{ chu('chup.ma_ho_so') }}</div>
        <form v-if="suaMa" class="mt-1 flex gap-2" @submit.prevent="luuMa">
          <UInput v-model="oMa" :placeholder="chu('chup.vi_du_ma')" size="lg" class="flex-1" autofocus
                  :ui="{ base: 'uppercase' }" autocapitalize="characters" />
          <UButton type="submit" :label="chu('chup.luu')" size="lg" :loading="dang === 'ma'" />
          <UButton :label="chu('chup.huy')" color="neutral" variant="ghost" size="lg" @click="suaMa = false" />
        </form>
        <div v-else class="mt-1 flex items-center gap-2">
          <b class="min-w-0 flex-1 truncate text-lg" :class="{ 'text-[var(--ui-text-muted)]': !hs.ma }">{{ maHien(hs) }}</b>
          <UButton v-if="hs.trang_thai !== 'da_chuyen' && hs.trang_thai !== 'huy'" :label="hs.ma ? chu('chup.sua_ma') : chu('chup.nhap_ma')"
                   :icon="bieuTuong('edit')" color="neutral" variant="outline" :disabled="ban" @click="batSuaMa" />
        </div>
        <p v-if="!hs.ma && hs.ma_goi_y && !suaMa" class="mt-1 text-xs text-[var(--ui-text-muted)]">{{ chu('chup.may_doc_duoc', { ma: hs.ma_goi_y }) }}</p>
        <p v-if="hs.can_kiem && hs.ly_do_kiem" class="mt-1 text-xs text-[var(--ui-warning)]">{{ nhanLyDoKiemMa(hs.ly_do_kiem) }}</p>
        <p v-if="hs.thieu" class="mt-1 text-xs text-[var(--ui-warning)]">{{ nhanThieuTrang(hs.thieu) }}</p>
      </UCard>

      <UCard v-for="n in NHOM" :key="n.loai" :ui="{ body: 'p-3 sm:p-3' }">
        <div class="flex items-center gap-2">
          <h2 class="flex-1 font-semibold">{{ n.ten }} <span class="font-normal text-[var(--ui-text-muted)]">· {{ chu('chup.so_trang', { so: hs.so_trang[n.loai] }) }}</span></h2>
          <template v-if="dangChup">
            <UButton :label="chu('chup.anh')" :icon="bieuTuong('upload')" color="neutral" variant="outline" :disabled="ban" @click="chup(n.loai, true)" />
            <UButton :label="chu('chup.chup')" :icon="bieuTuong('add_a_photo')" size="lg" :disabled="ban" @click="chup(n.loai)" />
          </template>
        </div>
        <div v-if="trangNhom(hs, n.loai).length || choCua(n.loai).length" class="tn-dt__luoi">
          <UDropdownMenu v-for="t in trangNhom(hs, n.loai)" :key="t.id" :items="menuTrang(t)" :disabled="!dangChup || ban">
            <UButton color="neutral" variant="outline" class="tn-dt__o" :aria-label="chu('chup.nhom_trang', { nhom: n.ten, so: t.stt })">
              <img v-if="anh[t.id]" :src="anh[t.id]!.url" alt="">
              <span class="tn-dt__so">{{ t.stt }}</span>
              <UIcon v-if="t.canh_bao.length" :name="bieuTuong('warning')" class="tn-dt__canh text-[var(--ui-warning)]" />
            </UButton>
          </UDropdownMenu>
          <div v-for="c in choCua(n.loai)" :key="`c${c.id}`" class="tn-dt__o tn-dt__cho" role="img"
               :aria-label="chu(c.loi ? 'chup.anh_khong_gui_duoc' : 'chup.anh_cho_gui', { nhom: n.ten })">
            <img :src="c.url" alt="">
            <UIcon :name="bieuTuong(c.loi ? 'error' : 'schedule')" class="tn-dt__canh"
                   :class="c.loi ? 'text-[var(--ui-error)]' : 'text-white'" />
          </div>
        </div>
        <template v-for="t in trangNhom(hs, n.loai)" :key="`c${t.id}`">
          <p v-for="(c, i) in t.canh_bao" :key="i" class="mt-1 text-xs text-[var(--ui-warning)]">{{ chu('chup.trang_canh_bao', { so: t.stt, canh: nhanCanhBaoTrang(c) }) }}</p>
        </template>
        <UButton v-if="n.loai === 'GT' && dangChup && !hs.so_trang.GT" :label="chu('chup.dung_gt_ho_so_khac')" color="neutral" variant="link"
                 class="mt-1 px-0" :disabled="ban" @click="moGtKhac" />
        <input :ref="el => { oTep[`chup-${n.loai}`] = el as HTMLInputElement | null }" type="file" accept="image/jpeg,image/png"
               capture="environment" class="hidden" @change="chonTep(n.loai, $event)">
        <input :ref="el => { oTep[`album-${n.loai}`] = el as HTMLInputElement | null }" type="file" accept="image/jpeg,image/png" multiple
               class="hidden" @change="chonTep(n.loai, $event)">
      </UCard>

      <div v-if="dangChup" class="flex flex-col gap-2">
        <UButton :label="chu('chup.ho_so_ke_tiep')" :icon="bieuTuong('arrow_forward')" size="xl" block :loading="dang === 'ke_tiep'"
                 :disabled="ban" @click="keTiep" />
        <UButton v-if="hs.trang_thai !== 'da_chuyen'" :label="chu('chup.huy_ho_so')" :icon="bieuTuong('delete')" color="error" variant="ghost" size="lg"
                 block :disabled="ban" @click="hoiHuy = true" />
      </div>
      <p v-else class="text-sm text-[var(--ui-text-muted)]">{{ chu('chup.ho_so_khong_chup_them', { trang_thai: nhanTrangThaiHoSo(hs).toLowerCase() }) }}</p>
    </template>

    <UModal v-model:open="hoiHuy" :title="chu('chup.huy_ho_so_nay')" :ui="{ content: 'max-w-sm' }">
      <template #body>
        <p class="text-sm">{{ chu('chup.huy_ho_so_mo_ta', { ma: hs ? maHien(hs) : '' }) }}</p>
      </template>
      <template #footer>
        <div class="flex w-full justify-end gap-2">
          <UButton :label="chu('chup.khong_huy')" color="neutral" variant="ghost" @click="hoiHuy = false" />
          <UButton :label="chu('chup.huy_ho_so')" color="error" :loading="dang === 'huy'" @click="huy" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
.tn-dt__luoi { display: grid; grid-template-columns: var(--gtdd-luoi-3); gap: var(--gtdd-khoang-8); margin-top: var(--gtdd-khoang-8); }
.tn-dt__o { position: relative; display: block; width: var(--gtdd-khoang-100-phan-tram); aspect-ratio: var(--gtdd-ti-le-anh); padding: var(--gtdd-khoang-0); overflow: hidden; border-radius: var(--gtdd-bo-goc-nho);
  background: var(--ui-bg-muted); touch-action: manipulation; }
.tn-dt__o img { width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-100-phan-tram); object-fit: cover; }
.tn-dt__so { position: absolute; left: var(--gtdd-khoang-4); top: var(--gtdd-khoang-4); min-width: var(--gtdd-so-anh-chup-rong-toi-thieu); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5);; border-radius: var(--gtdd-bo-goc-10); background: var(--gtdd-nen-nhan-anh);
  color: var(--gtdd-chu-tren-mau); font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-khoang-20); }
.tn-dt__canh { position: absolute; right: var(--gtdd-khoang-4); top: var(--gtdd-khoang-4); width: var(--gtdd-khoang-20); height: var(--gtdd-khoang-20); }
.tn-dt__cho img { opacity: var(--gtdd-do-mo-60); }
.tn-dt__cho .tn-dt__canh { border-radius: var(--gtdd-bo-goc-10); background: var(--gtdd-nen-nhan-anh); }
</style>
