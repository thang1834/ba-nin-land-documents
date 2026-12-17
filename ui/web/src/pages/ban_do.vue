<script setup lang="ts">
// Trang Bản đồ (06-ban-do.md, đã xoá 17/12/2026) — máy chủ trung tâm: trung_tam/routers/ban_do.py (xem, quy chủ — components/ban_do/nguon.ts). Quản lý bản đồ
// (bộ, file .dgn, đọc) từ 13/11/2026 là mục Bộ bản đồ của trang Quản trị (người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn",
// chỉ quản trị viên) — trang này chỉ xem và quy chủ. Bố cục phẳng cũ / chưa có bộ / chưa có tờ → khung trống kèm nút mở mục Bộ bản đồ
// (người không có trang Quản trị: câu nhờ quản trị viên).
// Thân trang: hai cột 7 : 3 cao 560 px — trái MapView (Leaflet), phải ô Tờ + So với bộ, thẻ Cần quy chủ, thẻ thửa (cột tự cuộn; toàn màn
// hình thì ghim 30vw bên phải); cửa sổ dưới 1024 px (máy tính bảng dọc, điện thoại — UX-6, 29/11/2026) một cột: bản đồ trên, ô Tờ +
// thẻ dưới (cột không tự cuộn; toàn màn hình dưới 860 px thì thẻ ghim nửa dưới màn hình — ban-do.css). Đổi tờ / bộ chính / địa bàn → bỏ thửa đang chọn; đổi địa bàn còn bỏ cả tờ, tìm, Cần quy chủ (D.51).
// Cách xem (12/11/2026, địa bàn có bảng xã cũ + bộ thuộc xã cũ — tq.hai_cap): "Tờ 2 cấp" (mặc định) — ô Tờ theo số tờ sau sáp nhập, mỗi tờ
// lấy bản vẽ bộ xã cũ (thửa mang số tờ 2 cấp nên ghép Bước 1, quy chủ được), "So với bộ" chỉ gồm bộ khác cùng có tờ đó; "Theo bộ" — như cũ.
// Công tắc "Hiện tất cả tờ" (13/11/2026, người dùng: "option turn on tất cả tờ bản đồ lên cùng lúc"): nạp dần mọi tờ của cách xem đang chọn
// (2 cấp: mọi tờ 2 cấp; theo bộ: các tờ của bộ chính) qua GET /nhieu-to (thuộc tính gọn, không bộ so sánh) từng lô LO_TAT_CA tờ, tờ gần
// tờ đang mở trước, vẽ dưới tờ đang mở. Tờ đang
// mở vẫn là tờ của ô Tờ (nhãn số thửa, tìm, chú giải, so sánh, Cần quy chủ như cũ); bấm thửa của tờ khác → mở tờ đó, giữ khung nhìn, chọn
// thửa. Bật bằng tay thì nạp xong phóng vừa cả xã (trừ khi đã kéo / phóng / bấm trong lúc nạp); lựa chọn nhớ trong phiên trình duyệt.
// 18/11/2026 bỏ công tắc, ô Phạm vi thay (người dùng: "MẶC ĐỊNH có thể chọn phạm vi là không( tức nghĩa là xem lẻ), cả xã để hiển thị
// hết các tờ và cuối cùng là theo thôn. không cần dùng button để hiển thị tất cả tờ nữa"): "Không" (mặc định — một tờ) / "Cả xã" / từng
// thôn; chọn Cả xã hay thôn = bật lớp tất cả tờ (tatCa). Đổi thôn ở khung Địa bàn làm việc khi đang xem nhiều tờ → theo thôn mới.
// Ô Phạm vi (14/11/2026, người dùng: "hiển thị theo các tờ của thôn"): "Cả xã" hoặc một thôn — chỉ nạp các tờ đã gán cho
// thôn đó (thon.json "to_ban_do", tờ 2 cấp; cách xem Theo bộ đổi sang tờ bộ chính qua nguồn của tờ 2 cấp). Mặc định thôn đang chọn ở
// khung Địa bàn làm việc nếu thôn đó có tờ; đổi phạm vi thì nạp lại và phóng vừa các tờ đó.
// Phạm vi theo bộ (27/11/2026, người dùng: "cho phép xem toàn bộ tờ bản đồ theo bộ"): "Bộ <tên> · N tờ" — mọi tờ của bộ đó (theo bộ: các
// tờ của bộ; 2 cấp: tờ 2 cấp có bộ đó trong nguồn), vẽ bản của bộ đó (GET /nhieu-to?bo=). Bộ không phải lớp chính của tờ (theo bộ: bộ
// phụ; 2 cấp: nguồn sau) chỉ là bản vẽ như lớp so sánh — bấm thửa của nó → mở tờ đó với So với bộ = bộ đó và chọn thửa ở lớp so sánh.
// Đổi thôn ở khung Địa bàn làm việc khi đang xem theo bộ thì giữ bộ.
// Máy chủ trung tâm (15/11/2026, GĐ4): nhiều người cùng xem, tìm thửa trên bản đồ quản trị viên đã đẩy lên (components/ban_do/nguon.ts);
// quản trị viên đẩy bản mới thì trang tự đọc lại.
// 16/11/2026: quy chủ trên thẻ thửa ghi vào máy chủ (người có quyền sửa địa bàn; quyền xem thì thẻ chỉ xem) — người khác quy chủ thì
// trang vá thửa đó (sự kiện 'quy_chu', gom 0,5 giây); lọc theo TDP (máy chủ có phiên Bước 1 riêng của TDP — tq.tdp_ds) như khung Địa
// bàn làm việc: thửa TDP khác tô xám, Cần quy chủ trong TDP — theo thôn đang chọn ở khung Địa bàn làm việc nếu máy chủ có phiên
// Bước 1 riêng của thôn đó, không thì cả xã. 17/11/2026 (bản web có ô Thôn / TDP ở đầu trang): đổi thôn ở khung Địa bàn làm việc thì
// TDP lọc và Phạm vi của trang theo thôn mới — lựa chọn tự đặt ở ô Phạm vi chỉ nhớ trong lúc còn ở thôn ấy. 18/11/2026 bỏ ô Thôn / TDP
// riêng ở khung phải (người dùng: "có mỗi cả xã và cẩm lý là sao, loại bỏ đi" — thôn đã chọn ở ô đầu trang, tờ theo thôn ở ô Phạm vi).
// 18/11/2026: tờ / thửa đang chọn nằm trên địa chỉ (?to=<số tờ>&thua=<mã tờ-thửa>) — F5 hay mở địa chỉ chép được là mở lại tờ đó, chọn
// + phóng tới thửa đó (như bấm ở Cần quy chủ). Số tờ theo cách xem đang chọn; tờ không có trong danh sách thì bỏ qua (về tờ đã nhớ).
import { computed, inject, markRaw, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { routerKey } from 'vue-router'
import { LoiApi } from '../api/client'
import { useDiaBanTt } from '../api/dia-ban-tt'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import type { TongQuan } from '../components/ban_do/tong-quan'
import TheCanQuyChu, { type CanQuyChu } from '../components/ban_do/TheCanQuyChu.vue'
import { taoNguonTrungTam, type MotTo, type ToTatCaVe } from '../components/ban_do/nguon'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MapView from '../components/chung/MapView.vue'
import HangDiaBanTt from '../components/chung/HangDiaBanTt.vue'
import TheThua from '../components/chung/TheThua.vue'
import LichSu from '../components/lich_su/LichSu.vue'
import { phamViDiaBan, type PhamVi } from '../components/lich_su/lich-su'
import { xuDongCuaThua, type DuLieuTo, type ThuocTinh, type ToTatCa } from '../components/chung/ban-do/ban-do-leaflet'
import { cungQuery } from '../components/chung/nho-phien'
import { MOI_TO_TV_MS, apLenhTv, lenhTuPhimTv, toKeTiepTv } from '../components/ban_do/tv-kiosk'
import { useBatPhim } from '../api/phim-trang'

// tv: tab Bản đồ TV (16/12/2026) — màn hình trưng bày chỉ xem cho người dân: tự trình chiếu luân phiên từng tờ,
// nhãn số thửa lớn, số tờ hiện rõ; không ô tìm/chọn tờ/thẻ thửa. Remote cho cán bộ: ←/→ tờ trước/sau, OK dừng/tiếp, Back chạy tiếp
const props = defineProps<{ tv?: boolean }>()

const KHONG = '__khong__'
const NHO = 'gtdd_ban_do_trang'          // cách xem / tờ / bộ so sánh / tất cả tờ đang xem, nhớ trong phiên trình duyệt theo địa bàn
const HAI_CAP = 'hai_cap'
const THEO_BO = 'bo'
const LC_CACH = [{ value: HAI_CAP, label: 'Tờ 2 cấp' }, { value: THEO_BO, label: 'Theo bộ' }]
const LO_TAT_CA = 20                     // tất cả tờ: số tờ một lần xin (máy chủ nhận tối đa 40) — mỗi lô về là vẽ, có tiến độ
const LUONG_TAT_CA = 2                   // số lô xin song song (máy chủ Python một lõi: thêm luồng không nhanh hơn, chỉ để lô sau khỏi chờ mạng)

const loiTt = ref('')                    // máy chủ trung tâm: chưa đăng nhập / chưa có địa bàn / mất kết nối (khung đỏ + nút Thử lại)
const db = useDiaBanTt()
const tenDiaBan = computed(() => {      // dòng phụ của bản in tờ: "Xã Cẩm Lý, Tỉnh Bắc Ninh"
  const d = db.tt.dsDiaBan.find(x => x.id === db.tt.diaBanId)
  return d ? `${d.cap_xa || 'Xã'} ${d.ten_xa}, ${d.cap_tinh || 'Tỉnh'} ${d.ten_tinh}` : ''
})
const CA_XA = '__ca_xa__'
const tdpTt = ref('')                    // TDP lọc (máy chủ trung tâm): TDP trong tq.tdp_ds khớp thôn ở khung Địa bàn làm việc, '' = cả xã
const nguon = taoNguonTrungTam(() => db.tt.diaBanId, () => tdpTt.value)
const tq = ref<TongQuan | null>(null)
const cach = ref(THEO_BO)
const to = ref('')
const boPhu = ref(KHONG)
const duLieu = ref<DuLieuTo | null>(null)
const loiTo = ref<string[]>([])
const canhBaoTo = ref<string[]>([])      // cách xem 2 cấp: tờ đã đánh lại số thửa sau sáp nhập
const loiDung = ref('')                  // lỗi đọc nhật ký quy chủ / bảng cập nhật: tab Bản đồ dừng ở khung đỏ (D.46)
const chon = ref<ThuocTinh | null>(null)
const phuRieng = ref<ThuocTinh | null>(null)
const qc = ref<CanQuyChu | null>(null)
const full = ref(false)
const cotHien = ref(false)
const ban = ref<InstanceType<typeof MapView> | null>(null)
const theQc = ref<InstanceType<typeof TheCanQuyChu> | null>(null)
const KHONG_PV = '__khong_pv__'          // ô Phạm vi "Không": xem lẻ từng tờ (mặc định)
const BO_PV = '__bo__:'                  // ô Phạm vi "Bộ …": BO_PV + mã bộ
const phamVi = ref(KHONG_PV)   // TV trình chiếu từng tờ lẻ (phóng vừa tờ, nhãn đọc được), không lớp cả xã             // ô Phạm vi: KHONG_PV, CA_XA, tên thôn hoặc BO_PV + mã bộ
const tatCa = computed(() => phamVi.value !== KHONG_PV)   // lớp tất cả tờ (Cả xã / một thôn / một bộ)
const boPv = computed(() => (phamVi.value.startsWith(BO_PV) ? phamVi.value.slice(BO_PV.length) : ''))   // mã bộ của ô Phạm vi
const toTatCa = shallowRef<ToTatCa[]>([])           // tờ đã nạp của lớp tất cả tờ (markRaw: hàng chục nghìn thửa, không theo dõi sâu)
const tienDoTatCa = ref<{ xong: number; tong: number; loi: number } | null>(null)
// thửa chờ mở khi tờ của nó về: phong — tô đỏ + phóng tới (Cần quy chủ); không — chỉ chọn (bấm thửa của tờ khác ở lớp tất cả tờ; thửa
// không số thì nhận theo tâm)
let choMo: { to: string; ma: string; phong: boolean; tam?: [number, number]; phu?: string } | null = null   // phu: chọn ở lớp so sánh của bộ đó
let giuKhung = ''                        // tờ vừa mở vì bấm thửa của nó ở lớp tất cả tờ: bản đồ giữ khung nhìn
let daChonPhu = false
let daChonCach = false
let daChonPhamVi = false
// thôn của khung Địa bàn làm việc lúc ô Phạm vi của trang được đặt — ghi kèm lựa chọn nhớ (pham_vi_tdp). KHÔNG lấy thẳng
// thôn hiện tại lúc ghi: vừa đổi thôn thì trang ghi nhớ một lần (tờ về rỗng) TRƯỚC khi đặt lại hai ô, lựa chọn của thôn cũ sẽ thành của thôn mới
let tdpNho = trangThai.nguCanh?.tdp ?? ''
// tờ / thửa trên địa chỉ lúc mở trang — dùng một lần ở lần đọc tổng quan đầu tiên thành công (router: không có trong test gắn trang lẻ)
const router = inject(routerKey, null)
const duongTrang = router?.currentRoute.value.path
const motChu = (v: unknown) => { const x = Array.isArray(v) ? v[0] : v; return typeof x === 'string' ? x : '' }
let toDiaChi = motChu(router?.currentRoute.value.query.to)
let thuaDiaChi = motChu(router?.currentRoute.value.query.thua)
// thửa của địa chỉ chờ mở: đặt vào choMo SAU khi đọc tổng quan xong (watch cách xem — đổi lúc đọc tổng quan — xóa choMo)
let moDiaChi: { to: string; ma: string; phong: boolean } | null = null

const dsBo = computed(() => tq.value?.bo?.ds ?? [])
const chinh = computed(() => tq.value?.bo?.chinh ?? null)
const haiCap = computed(() => tq.value?.hai_cap ?? null)
const laHaiCap = computed(() => cach.value === HAI_CAP && !!haiCap.value)
const cachGui = computed(() => (laHaiCap.value ? HAI_CAP : ''))
const dsTo = computed<{ to: string; nhan: string }[]>(() => (laHaiCap.value ? haiCap.value!.to : tq.value?.to) ?? [])
const toHaiCap = computed(() => (laHaiCap.value ? haiCap.value!.to.find(t => t.to === to.value) ?? null : null))
const tenBo = (ma: string | null) => dsBo.value.find(b => b.ma === ma)?.ten ?? (ma ?? '')
// bộ so sánh được: theo bộ — mọi bộ khác bộ chính; 2 cấp — các bộ nguồn sau nguồn đầu của tờ đang mở (cùng xã cũ, cùng tờ)
const phuList = computed<{ ma: string; ten: string }[]>(() => (laHaiCap.value ? (toHaiCap.value?.nguon.slice(1) ?? []).map(n => ({ ma: n.bo, ten: n.ten }))
  : dsBo.value.filter(b => b.ma !== chinh.value)))
// bộ phụ gửi máy chủ: lựa chọn còn hợp với danh sách hiện tại; không hợp (2 cấp: tờ khác có bộ so sánh khác; vừa đổi cách xem) → bộ so
// sánh đầu của danh sách ("Không so sánh" thì giữ tắt)
const phuGui = computed(() => {
  if (boPhu.value === KHONG) return ''
  const ds = phuList.value.map(b => b.ma)
  return ds.includes(boPhu.value) ? boPhu.value : (ds[0] ?? '')
})
const chonPhu = computed({ get: () => phuGui.value || KHONG, set: v => { boPhu.value = v } })
const lcTo = computed(() => dsTo.value.map(t => ({ value: t.to, label: t.nhan })))
const lcPhu = computed(() => [{ value: KHONG, label: 'Không so sánh' }, ...phuList.value.map(b => ({ value: b.ma, label: b.ten }))])
const coTab = computed(() => !!tq.value && !tq.value.phang && dsBo.value.length > 0 && dsTo.value.length > 0)
// tờ của lớp tất cả tờ: 2 cấp — mọi tờ 2 cấp; theo bộ — các tờ của bộ chính (bộ khác đánh số riêng: cùng số tờ là chỗ khác)
const toThon = computed(() => tq.value?.to_thon ?? [])
const dsTdpTt = computed(() => tq.value?.tdp_ds ?? [])
const quyChuDuoc = computed(() => nguon.quyChu(tq.value))
/** Tờ (của cách xem đang chọn) có bản vẽ của bộ `ma`: 2 cấp — tờ 2 cấp có bộ đó trong nguồn; theo bộ — các tờ của bộ. */
function toCuaBo(ma: string): string[] {
  return laHaiCap.value ? haiCap.value!.to.filter(t => t.nguon.some(n => n.bo === ma)).map(t => t.to)
    : (tq.value?.to ?? []).filter(t => t.co_o_bo.includes(ma)).map(t => t.to)
}
// mục theo bộ: chỉ khi từ hai bộ có tờ ở cách xem đang chọn (một bộ thì trùng Cả xã); bộ chưa có tờ nào không có trong ô (bộ đang chọn
// vẫn giữ — dòng dưới ô báo không có tờ). Tên bộ đã mở đầu bằng "Bộ" thì không thêm chữ "Bộ". Ở chế độ 2 cấp, n là số tờ 2 cấp có bộ đó
// trong nguồn nên nhãn thêm "2 cấp (theo nguồn)" cho khỏi nhầm với số tờ của chính bộ đó (người dùng chốt 12/12/2026: giữ mục bộ, đổi nhãn).
const lcBoPv = computed(() => {
  const ds = dsBo.value.map(b => ({ b, n: toCuaBo(b.ma).length }))
  return ds.filter(x => x.n).length < 2 && !boPv.value ? [] : ds.filter(x => x.n || boPv.value === x.b.ma)
    .map(({ b, n }) => ({ value: BO_PV + b.ma, label: `${/^bộ /i.test(b.ten) ? '' : 'Bộ '}${b.ten} · ${n} tờ${laHaiCap.value ? ' 2 cấp (theo nguồn)' : ''}` }))
})
const lcPhamVi = computed(() => [{ value: KHONG_PV, label: 'Không (xem lẻ từng tờ)' }, { value: CA_XA, label: 'Cả xã' },
  ...toThon.value.map(t => ({ value: t.ten, label: `${t.ten} · ${t.to.length} tờ` })), ...lcBoPv.value])
/** Bộ lớp chính của tờ `t` (theo bộ: bộ chính; 2 cấp: nguồn đầu) — bộ khác ở lớp tất cả tờ chỉ là bản vẽ. */
const boChinhCuaTo = (t: string) => (laHaiCap.value ? haiCap.value!.to.find(h => h.to === t)?.nguon[0]?.bo ?? null : chinh.value)
const dsToTatCa = computed(() => {
  if (boPv.value) return toCuaBo(boPv.value)
  const goc = laHaiCap.value ? haiCap.value!.to.map(t => t.to)
    : (tq.value?.to ?? []).filter(t => !!chinh.value && t.co_o_bo.includes(chinh.value)).map(t => t.to)
  const thon = toThon.value.find(t => t.ten === phamVi.value)
  if (!thon) return goc
  const cua = new Set(thon.to)                                   // tờ 2 cấp của thôn
  // theo bộ: tờ 2 cấp → tờ cũ của bộ chính (nguồn của tờ 2 cấp); địa bàn không có cách xem 2 cấp thì số tờ là một
  const hop = laHaiCap.value || !haiCap.value ? cua : new Set(haiCap.value.to.filter(h => cua.has(h.to))
    .flatMap(h => h.nguon.filter(n => n.bo === chinh.value).map(n => n.to_cu)))
  return goc.filter(t => hop.has(t))
})
const moTaTatCa = computed(() => {
  const t = tienDoTatCa.value
  if (!tatCa.value || !t) return undefined
  if (t.xong < t.tong) return `Đang nạp ${t.xong}/${t.tong} tờ…`
  if (!t.tong) return `${boPv.value ? 'Bộ' : 'Thôn'} này không có tờ nào ở cách xem đang chọn`
  return `${t.tong - t.loi} tờ trên bản đồ — bấm thửa của tờ khác để mở tờ đó` + (t.loi ? ` · ${t.loi} tờ không đọc được` : '')
})

// lựa chọn nhớ theo địa bàn (id địa bàn trên máy chủ trung tâm)
const khoaNho = () => `trung_tam:${db.tt.diaBanId}`
function docNho(): { to?: string; bo_phu?: string; cach?: string; pham_vi?: string; pham_vi_tdp?: string } {
  try {
    const d = JSON.parse(sessionStorage.getItem(NHO) || 'null')
    return d && d.dia_ban === khoaNho() ? d : {}
  } catch { return {} }
}
function ghiNho() {
  if (props.tv) return                   // trình chiếu không ghi đè lựa chọn nhớ của trang Bản đồ thường
  try {
    sessionStorage.setItem(NHO, JSON.stringify({ dia_ban: khoaNho(), to: to.value, bo_phu: boPhu.value, cach: cach.value,
      pham_vi: phamVi.value, pham_vi_tdp: tdpNho }))
  } catch { /* bỏ qua */ }
}

async function napTongQuan() {
  try {
    await db.napDiaBan()
    tq.value = await nguon.tongQuan()
    loiTt.value = ''
  } catch (e) {
    loiTt.value = e instanceof LoiApi ? e.loi : 'Không đọc được bản đồ trên máy chủ trung tâm — thử lại.'
    tq.value = null
    return
  }
  nghe()
  const nho = docNho()
  // ô Phạm vi: lựa chọn đã nhớ chỉ dùng khi nó được đặt lúc đang ở CHÍNH thôn này của khung Địa bàn làm việc; không có → đang "Không" (vào
  // trang lần đầu) thì giữ, đang xem nhiều tờ (Cả xã / một thôn) thì theo thôn đang làm (thôn đó không có trong danh sách của ô → cả xã). TDP lọc
  // (máy chủ trung tâm) luôn theo thôn đang làm (không có phiên Bước 1 riêng trên máy chủ → cả xã)
  const dang = trangThai.nguCanh?.tdp ?? ''
  const nhoThon = nho.pham_vi_tdp === dang
  const theoThon = (ds: string[]) => ds.find(t => t.toLowerCase() === dang.toLowerCase()) ?? CA_XA
  tdpTt.value = dsTdpTt.value.find(t => t.toLowerCase() === dang.toLowerCase()) ?? ''
  const cacThon = toThon.value.map(t => t.ten)
  const hopLe = (v: string | undefined) => !!v && (v === KHONG_PV || v === CA_XA || cacThon.includes(v)
    || dsBo.value.some(b => BO_PV + b.ma === v))
  if (props.tv) { phamVi.value = KHONG_PV; daChonPhamVi = true }
  else if (!daChonPhamVi || !hopLe(phamVi.value)) {
    // đang "Không" hay theo một bộ (còn trong danh sách) thì giữ khi đổi thôn
    const giu = phamVi.value === KHONG_PV || (phamVi.value.startsWith(BO_PV) && hopLe(phamVi.value))
    phamVi.value = nhoThon && hopLe(nho.pham_vi) ? nho.pham_vi! : giu ? phamVi.value : theoThon(cacThon)
    daChonPhamVi = true
  }
  tdpNho = dang
  if (!haiCap.value) { cach.value = THEO_BO; daChonCach = false }          // địa bàn không có cách xem 2 cấp
  else if (!daChonCach) { cach.value = nho.cach === THEO_BO ? THEO_BO : HAI_CAP; daChonCach = true }   // mặc định Tờ 2 cấp; lựa chọn nhớ trong phiên
  const cacTo = dsTo.value.map(t => t.to)
  if (toDiaChi && cacTo.includes(toDiaChi)) {                  // ?to=&thua= của địa chỉ (F5, địa chỉ chép được): mở tờ, chờ tờ về rồi chọn thửa
    to.value = toDiaChi
    if (thuaDiaChi) moDiaChi = { to: toDiaChi, ma: thuaDiaChi, phong: true }
  }
  toDiaChi = thuaDiaChi = ''
  if (!cacTo.includes(to.value)) to.value = nho.to && cacTo.includes(nho.to) ? nho.to : (cacTo[0] ?? '')
  if (laHaiCap.value) {                                       // 2 cấp: bộ so sánh tính theo từng tờ (phuGui); mặc định tắt, nhớ bộ đã chọn
    if (!daChonPhu) { boPhu.value = nho.bo_phu || KHONG; daChonPhu = true }
    return
  }
  const cacPhu = [KHONG, ...phuList.value.map(b => b.ma)]
  if (!daChonPhu || !cacPhu.includes(boPhu.value)) {          // mặc định Không so sánh; lựa chọn nhớ khi rời trang rồi quay lại (D.58)
    boPhu.value = !daChonPhu && nho.bo_phu && cacPhu.includes(nho.bo_phu) ? nho.bo_phu : KHONG
    daChonPhu = true
  }
}

let lanTo = 0
const dangTo = ref(false)                // đang chờ máy chủ trả tờ: bản đồ hiện "Đang đọc tờ N…" thay vì khung trắng
async function napTo() {
  if (!coTab.value || !to.value) { duLieu.value = null; return }
  const lan = ++lanTo
  dangTo.value = true
  try {
    const d: MotTo = await nguon.to({ so_to: to.value, bo_phu: phuGui.value, ...(cachGui.value ? { cach: cachGui.value } : {}) })
    if (lan !== lanTo) return
    const giu = !!giuKhung && giuKhung === String(d.to)
    giuKhung = ''
    duLieu.value = { ...d, ds_to: dsTo.value.map(t => t.to), ...(giu ? { giu_khung: true } : {}) }
    loiTo.value = d.loi ?? []
    canhBaoTo.value = d.canh_bao ?? []
    loiDung.value = ''
    apDungChoMo()
  } catch (e) {
    if (lan !== lanTo) return
    loiDung.value = e instanceof LoiApi && e.ma !== 'ngu_canh_doi' ? e.loi : loiDung.value
  } finally {
    if (lan === lanTo) dangTo.value = false
  }
}

let lanQc = 0
async function napQc() {
  const lan = ++lanQc
  if (!tq.value?.co_buoc_1 || !coTab.value) { qc.value = null; return }
  try {
    const d = await nguon.canQuyChu(cachGui.value ? { cach: cachGui.value } : undefined)
    if (lan === lanQc) qc.value = d
  } catch { if (lan === lanQc) qc.value = null }
}

// ---- lớp tất cả tờ: nạp lại từ đầu mỗi lần bật, đổi cách xem, đổi địa bàn / thôn (màu "TDP khác"), đọc bản đồ xong. Tờ đọc lỗi (JSON
// hỏng: thửa rỗng kèm câu lỗi — mở tờ đó ở ô Tờ để xem câu) hay yêu cầu lỗi chỉ đếm vào số tờ không đọc được.
let lanTatCa = 0
async function napTatCa(xemHet = false) {
  const lan = ++lanTatCa
  toTatCa.value = []
  if (!tatCa.value || !coTab.value) { tienDoTatCa.value = null; return }
  const cachTc = cachGui.value, boTc = boPv.value, da: ToTatCa[] = []
  // Phạm vi theo bộ, bộ không phải lớp chính của tờ: chỉ bản vẽ (máy chủ không ghép Bước 1). Mã tờ-thửa cất sang ma_ban_ve để quy chủ
  // của thửa cùng mã ở bộ chính không vá nhầm bản này (vaThua); khóa riêng (cach: bo_<mã> / hai_cap_bo_<mã>) để lớp không bỏ bản này khi
  // tờ cùng số đang mở — tờ đó vẽ lớp chính của bộ khác (theo bộ: số tờ của bộ phụ còn là chỗ khác hẳn)
  const banVe = (d: ToTatCaVe): ToTatCa => (!boTc || boTc === boChinhCuaTo(String(d.to)) ? d : {
    ...d, cach: `${cachTc ? `${cachTc}_` : ''}bo_${boTc}`,
    chinh: { ...d.chinh, features: d.chinh.features.map(f => {
      const { ma_to_thua: ma, ...p } = f.properties
      return { ...f, properties: { ...p, ma_ban_ve: ma } }
    }) },
  })
  // tờ gần tờ đang mở (theo thứ tự danh sách — số tờ liền nhau thường nằm cạnh nhau) nạp trước: quanh chỗ đang nhìn hiện lên sớm
  const goc = dsToTatCa.value, vt = Math.max(0, goc.indexOf(to.value))
  const ds = goc.map((t, i) => [Math.abs(i - vt), t] as [number, string]).sort((a, b) => a[0] - b[0]).map(x => x[1])
  const td = { xong: 0, tong: ds.length, loi: 0 }
  tienDoTatCa.value = { ...td }
  let i = 0
  async function chay() {
    while (i < ds.length) {
      const lo = ds.slice(i, i + LO_TAT_CA)
      i += LO_TAT_CA
      let kq: ToTatCaVe[] | null = null
      try {
        kq = (await nguon.nhieuTo({ so_to: lo.join(','), ...(cachTc ? { cach: cachTc } : {}), ...(boTc ? { bo: boTc } : {}) })).to
      } catch { /* cả lô đếm vào tờ không đọc được */ }
      if (lan !== lanTatCa) return
      for (const d of kq ?? []) if (d.chinh.features.length || !d.loi?.length) da.push(markRaw(banVe(d))); else td.loi++
      if (!kq) td.loi += lo.length
      td.xong += lo.length
      toTatCa.value = [...da]
      tienDoTatCa.value = { ...td }
    }
  }
  await Promise.all(Array.from({ length: LUONG_TAT_CA }, chay))
  if (lan === lanTatCa && xemHet) ban.value?.xemTatCa()
}
function doiPhamVi(v: string) {
  phamVi.value = v
  ghiNho()
  void napTatCa(true)                    // phóng vừa các tờ của phạm vi mới (Không: bỏ lớp tất cả tờ)
}
let dangNapLai = false                   // napLai tự gọi napQc: cách xem đổi trong lúc nạp tổng quan không gọi thêm lần nữa
async function napLai() {
  dangNapLai = true
  try { await napTongQuan() } finally { dangNapLai = false }
  if (moDiaChi) { choMo = moDiaChi; moDiaChi = null }
  await Promise.all([napTo(), napQc(), napTatCa()])
}

// tờ / thửa đang chọn → địa chỉ (router.replace, không thêm lịch sử; lúc rời trang địa chỉ đã là của trang khác — không ghi)
watch(() => [to.value, chon.value?.ma_to_thua ?? ''] as const, ([t, m]) => {
  const r = router?.currentRoute.value
  if (!router || !r || r.path !== duongTrang) return
  const q: Record<string, unknown> = { ...r.query }
  delete q.to
  delete q.thua
  if (t) q.to = t
  if (t && m) q.thua = m
  if (!cungQuery(q, r.query)) void router.replace({ query: q as Record<string, string> })
})

// đổi địa bàn / thôn: bỏ tờ, thửa đang mở, thửa tô đỏ, lựa chọn Cần quy chủ của địa bàn cũ (cùng mã tờ-thửa ở địa bàn mới là
// thửa khác)
function boDuLieuCu(doiDiaBan = false) {
  to.value = ''; chon.value = null; phuRieng.value = null; choMo = null; duLieu.value = null; qc.value = null; daChonPhu = false; daChonCach = false
  daChonPhamVi = false                   // đổi địa bàn / thôn: phạm vi theo thôn mới
  ++lanTatCa; toTatCa.value = []
  if (doiDiaBan) { tq.value = null; loiTt.value = '' }      // đổi địa bàn: bỏ cả tổng quan của địa bàn cũ
  void napLai()
}
watch(() => trangThai.lanDoiNguCanh, () => boDuLieuCu(), { immediate: true })
function thuLai() {
  void db.hoiLaiApp().then(() => napLai())
}

// ---- máy chủ trung tâm: quản trị viên đẩy bản đồ / Bước 1 mới (sự kiện 'ban_do') → đọc lại; đổi địa bàn thì nghe lại
let dungNghe: (() => void) | null = null
let ngheId: number | null = null
function nghe() {
  const id = db.tt.diaBanId
  if (id === ngheId && dungNghe) return
  dungNghe?.()
  dungNghe = null
  ngheId = id
  if (id !== null && tq.value?.su_kien_id !== undefined) {
    dungNghe = nguon.nghe(tq.value.su_kien_id, { banDo: () => { void napLai() }, quyChu: nhanQuyChu })
  }
}
// ---- TV trình chiếu: mở trang là tự chạy luân phiên tờ; remote cán bộ chuyển tờ/dừng/tiếp (tv-kiosk.ts)
const dangChayTv = ref(true)
let henTv: ReturnType<typeof setInterval> | null = null
function phimTv(e: KeyboardEvent) {
  if (!props.tv || e.ctrlKey || e.altKey || e.metaKey) return
  const lenh = lenhTuPhimTv(e.key)
  if (!lenh) return
  e.preventDefault()
  const kq = apLenhTv(lenh, dangChayTv.value, dsTo.value.map(t => t.to), to.value)
  dangChayTv.value = kq.dangChay
  if (kq.to && kq.to !== to.value) to.value = kq.to
}
useBatPhim(phimTv)
onMounted(() => {
  if (!props.tv) return
  henTv = setInterval(() => {
    if (!dangChayTv.value || dsTo.value.length < 2) return
    const ke = toKeTiepTv(dsTo.value.map(t => t.to), to.value, 1)
    if (ke && ke !== to.value) to.value = ke
  }, MOI_TO_TV_MS)
})
onBeforeUnmount(() => { dungNghe?.(); if (henQc) clearTimeout(henQc); if (henTv) clearInterval(henTv) })

// ---- máy chủ trung tâm: thửa vừa được quy chủ (người khác, tab khác, hay chính trang này) → đọc lại thuộc tính của thửa đó (tờ đang mở:
// GET /to; tờ khác ở lớp tất cả tờ: GET /nhieu-to) rồi vá như sau khi lưu; gom các sự kiện trong 0,5 giây vào một lượt
let choQc = new Set<string>()
let henQc: ReturnType<typeof setTimeout> | null = null
function nhanQuyChu(ma: string) {
  choQc.add(ma)
  if (henQc) return
  henQc = setTimeout(() => {
    henQc = null
    const ds = [...choQc]
    choQc = new Set()
    void vaQuyChu(ds)
  }, 500)
}
async function vaQuyChu(ds: string[]) {
  const d = duLieu.value
  const coMa = (fs: { properties: { ma_to_thua?: string } }[], ma: string) => fs.some(f => f.properties.ma_to_thua === ma)
  const tren = d ? ds.filter(ma => coMa(d.chinh.features, ma)) : []
  const khac = ds.filter(ma => !tren.includes(ma))
  try {
    if (d && tren.length) {
      const moi = await nguon.to({ so_to: String(d.to), bo_phu: phuGui.value, ...(cachGui.value ? { cach: cachGui.value } : {}) })
      if (duLieu.value === d) for (const f of moi.chinh.features) if (tren.includes(f.properties.ma_to_thua)) onDaLuu(f.properties.ma_to_thua, f.properties)
    }
    const cacTo = [...new Set(khac.flatMap(ma => toTatCa.value.filter(t => coMa(t.chinh.features, ma)).map(t => String(t.to))))]
    if (cacTo.length) {
      const kq = await nguon.nhieuTo({ so_to: cacTo.join(','), ...(cachGui.value ? { cach: cachGui.value } : {}),
        ...(boPv.value ? { bo: boPv.value } : {}) })
      for (const t of kq.to) for (const f of t.chinh.features) if (khac.includes(f.properties.ma_to_thua)) ban.value?.vaThua(f.properties.ma_to_thua, f.properties as ThuocTinh)
    }
  } catch { /* mất mạng: lần đọc lại sau (sự kiện kế / F5) */ }
  void napQc()
}
// đổi cách xem: tờ đang mở còn trong danh sách mới thì giữ số tờ, không thì về tờ đầu; Cần quy chủ, tất cả tờ theo danh sách tờ của
// cách xem mới
watch(cach, () => {
  const cacTo = dsTo.value.map(t => t.to)
  if (!cacTo.includes(to.value)) to.value = cacTo[0] ?? ''
  choMo = null
  if (!dangNapLai) { void napQc(); void napTatCa() }
})
watch([to, phuGui, cach], () => {
  chon.value = null; phuRieng.value = null
  if (to.value !== giuKhung) giuKhung = ''
  ghiNho(); void napTo()
})
watch(boPhu, ghiNho)
watch(chinh, () => { chon.value = null; phuRieng.value = null })

// ---- chọn thửa trên bản đồ: thửa bộ phụ đã ghép → thẻ của thửa bộ chính tương ứng; chưa ghép → thẻ "chỉ có ở bộ phụ" (D.75)
function chuan(v: unknown) { return v === null || v === undefined || v === '' ? null : String(v) }
function onChonThua(p: ThuocTinh, bo: 'chinh' | 'phu' | 'tat_ca') {
  if (bo === 'tat_ca') { moThuaTatCa(p); return }
  if (bo === 'chinh') { chon.value = p; phuRieng.value = null; return }
  const du = p.doi_ung
  const f = du ? duLieu.value?.chinh.features.find(x => x.properties.doi_ung && chuan(x.properties.doi_ung.so_thua) === chuan(p.so_thua)
    && chuan(x.properties.so_thua) === chuan(du.so_thua)) : null
  if (f) { chon.value = f.properties; phuRieng.value = null } else { chon.value = null; phuRieng.value = p }
}
function onDoiTo(t: string) { if (dsTo.value.some(x => x.to === t)) to.value = t }
function onFull(f: boolean, c: boolean) { full.value = f; cotHien.value = c }

// ---- ô tìm trên bản đồ gõ tên chủ (14/11/2026): thửa Bước 1 cả xã có tên khớp; bấm một dòng → moThua như Cần quy chủ
function timChu(q: string) { return nguon.timChu(q) }

// ---- Cần quy chủ / danh sách tìm theo tên → mở thửa: đổi tờ nếu cần, mở thẻ, tô đỏ + phóng tới (kể cả khi vừa bấm thửa khác — D.50)
function moThua(t: string, ma: string) {
  choMo = { to: t, ma, phong: true }
  if (to.value !== t) to.value = t
  else apDungChoMo()
}
// ---- bấm thửa của tờ khác ở lớp tất cả tờ: mở tờ đó (bản đồ giữ khung nhìn), chọn thửa — thẻ, bộ, so sánh theo tờ đó như bấm thường
// Phạm vi theo bộ, bộ không phải lớp chính của tờ đó: mở tờ với So với bộ = bộ đó, chọn thửa ở lớp so sánh
function moThuaTatCa(p: ThuocTinh) {
  const t = String(p.to)
  if (!dsTo.value.some(x => x.to === t)) return
  const phu = boPv.value && boPv.value !== boChinhCuaTo(t) ? boPv.value : undefined
  choMo = { to: t, ma: (phu ? p.ma_ban_ve : p.ma_to_thua) || '', phong: false, tam: [p.tam_lat, p.tam_lon], ...(phu ? { phu } : {}) }
  giuKhung = t
  if (phu) boPhu.value = phu
  if (to.value !== t) to.value = t
  else void nextTick(apDungChoMo)       // So với bộ vừa đổi thì watch đọc lại tờ (dangTo) — apDungChoMo chờ tờ đó về
}
function apDungChoMo() {
  const c = choMo
  if (!c || !duLieu.value || String(duLieu.value.to) !== c.to) return
  if (c.phu && duLieu.value.bo.phu?.ma !== c.phu) { if (!dangTo.value) choMo = null; return }   // chờ tờ về kèm bộ so sánh đó
  choMo = null
  const fs = c.phu ? duLieu.value.phu.features : duLieu.value.chinh.features
  const f = fs.find(x => (c.ma ? x.properties.ma_to_thua === c.ma
    : !!c.tam && x.properties.tam_lat === c.tam[0] && x.properties.tam_lon === c.tam[1]))
  if (!f) { if (c.phong) { theQc.value?.baoKhongCo(c.ma, c.to); ban.value?.timKhiMo(c.to, c.ma.split('_')[1] ?? '') } return }   // bản đồ báo "không thấy"
  void nextTick(() => {
    if (c.phu) { onChonThua(f.properties, 'phu'); return }      // thửa bộ so sánh: thửa bộ chính tương ứng hay thẻ "chỉ có ở bộ phụ"
    chon.value = f.properties
    phuRieng.value = null
    if (c.phong) ban.value?.timKhiMo(c.to, c.ma.split('_')[1] ?? '')
  })
}

// ---- quy chủ vừa lưu: vá thửa trên bản đồ (nét đứt "đã cập nhật", tên chủ) + thẻ, làm mới Cần quy chủ (còn / tổng, "đã quy chủ")
// lịch sử quy chủ của một thửa (máy chủ trung tâm, chỉ xem) — khung Lịch sử dùng chung
const lichSuThua = ref<{ ma: string; phamVi: PhamVi[] } | null>(null)
const moLichSu = ref(false)
function xemLichSu(ma: string) {
  if (db.tt.diaBanId === null) return
  lichSuThua.value = { ma, phamVi: phamViDiaBan(db.tt.diaBanId, { loai: 'quy_chu', ma }) }
  moLichSu.value = true
}
function onDaLuu(ma: string, p: ThuocTinh) {
  ban.value?.vaThua(ma, p)
  if (chon.value?.ma_to_thua === ma) chon.value = { ...chon.value, ...p, doi_ung: chon.value.doi_ung, khac: chon.value.khac }
  void napQc()
}

// ---- chưa xem được bản đồ (bố cục phẳng cũ, chưa có bộ, chưa có tờ): việc của quản trị viên ở trang Quản trị, mục Bộ bản đồ (18/11/2026:
// mục đó đưa .dgn lên máy chủ và xếp đọc ở máy thợ)
const MUC_QUAN_TRI = '/quan_tri/bo_ban_do'
const coQuanTri = computed(() => !!trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri'))
const cauNho = computed(() => (coQuanTri.value ? 'Làm ở trang Quản trị, mục Bộ bản đồ.'
  : 'Nhờ quản trị viên đọc bản đồ của địa bàn — đọc xong trang tự hiện tờ.'))
const chuaCo = computed(() => {
  const t = tq.value
  if (!t || coTab.value) return null
  if (t.phang) return { tieu_de: 'Dữ liệu bản đồ chưa chia bộ', mo_ta: `Còn ${t.phang.so_to} tờ chưa chia bộ — cần chuyển vào bộ "${t.phang.ten_bo}" trước khi xem. ${cauNho.value}` }
  if (!dsBo.value.length) return { tieu_de: 'Chưa có bộ bản đồ nào', mo_ta: `Địa bàn chưa có bộ bản đồ và file .dgn. ${cauNho.value}` }
  return { tieu_de: t.che_do === 'trung_tam' ? 'Chưa có tờ nào trên máy chủ trung tâm' : 'Chưa có tờ nào được đọc', mo_ta: `Các bộ bản đồ chưa có tờ đã đọc từ file .dgn. ${cauNho.value}` }
})
</script>

<template>
  <div class="flex flex-col gap-4" :class="{ 'bdk-tv': tv }">
    <HangDiaBanTt v-if="!tv" :co-loi="!!loiTt" @doi="boDuLieuCu(true)" @thu-lai="thuLai" />
    <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
    <template v-else-if="tq">
      <!-- bố cục phẳng cũ / chưa có bộ / chưa có tờ: khung trống + lối sang mục Bộ bản đồ của trang Quản trị (không có trang đó: chỉ câu nhờ) -->
      <template v-if="chuaCo">
        <HopThongBao v-if="tq.dang_doc" muc="info" cau="Đang đọc bản đồ — đọc xong trang tự hiện tờ." />
        <UEmpty :icon="bieuTuong('map')" :title="chuaCo.tieu_de" :description="chuaCo.mo_ta" variant="naked">
          <template v-if="coQuanTri" #actions>
            <UButton label="Mở Quản trị › Bộ bản đồ" color="neutral" variant="outline" size="sm" :to="MUC_QUAN_TRI" />
          </template>
        </UEmpty>
      </template>
      <template v-else>
        <div class="flex flex-col gap-3">
          <HopThongBao v-if="tq.dang_doc" muc="info" :cau="`Đang đọc bản đồ${coQuanTri ? ' — tiến độ và nút dừng ở trang Quản trị, mục **Bộ bản đồ**' : ''}.`" />
          <div class="grid grid-cols-1 gap-3 lg:grid-cols-10">
            <div class="relative flex min-w-0 flex-col gap-3" :class="tv ? 'lg:col-span-10' : 'lg:col-span-7'">
              <HopThongBao v-for="(l, i) in loiTo" :key="i" muc="error" :cau="l" />
              <HopThongBao v-for="(l, i) in canhBaoTo" :key="`cb${i}`" muc="warning" :cau="l" />
              <HopThongBao v-if="loiDung" muc="error" :cau="loiDung" />
              <MapView v-else ref="ban" :du-lieu="duLieu" :cao="tv ? 860 : 560" :tv="tv" :dang-nap="dangTo ? `Đang đọc tờ ${to}…` : ''" :tat-ca-to="toTatCa"
                       :tim-chu="timChu" :ten-dia-ban="tenDiaBan" @chon-thua="onChonThua" @doi-to="onDoiTo" @full="onFull" @mo-thua="moThua" />
              <div v-if="tv && to" class="bdk-tv-to">TỜ {{ to }}<span v-if="!dangChayTv" class="bdk-tv-dung">⏸ tạm dừng</span></div>
              <div v-if="tv" class="bdk-tv-goi-y">Remote: ← → tờ trước/sau · OK tạm dừng/tiếp tục</div>
            </div>
            <div v-if="!tv" class="bdk-cot-phai flex min-w-0 flex-col gap-3 lg:col-span-3 lg:max-h-[780px] lg:overflow-y-auto lg:pr-1">
              <UButton v-if="full && cotHien" class="bdk-dong" :icon="bieuTuong('dong')" color="neutral" variant="ghost" size="sm"
                       title="Ẩn bảng thửa (P) — bấm thửa hoặc nút bảng trên bản đồ để hiện lại" aria-label="Ẩn bảng thửa (P)" @click="ban?.datCot(false)" />
              <div v-if="!tv" class="grid items-end gap-3" :class="phuList.length ? 'grid-cols-5' : 'grid-cols-1'">
                <UFormField v-if="haiCap" label="Cách xem" :class="phuList.length ? 'col-span-5' : ''">
                  <USelect v-model="cach" :items="LC_CACH" class="w-full" />
                </UFormField>
                <UFormField label="Tờ bản đồ" :class="phuList.length ? 'col-span-3' : ''">
                  <USelect v-model="to" :items="lcTo" class="w-full" />
                </UFormField>
                <UFormField v-if="phuList.length" label="So với bộ" class="col-span-2">
                  <USelect v-model="chonPhu" :items="lcPhu" class="w-full" />
                </UFormField>
                <p v-else-if="!laHaiCap" class="text-sm text-[var(--gtdd-chu-phu)]">Bộ chính: <b>{{ tenBo(chinh) }}</b> · chưa có bộ thứ hai</p>
                <UFormField label="Phạm vi" :help="moTaTatCa" :class="phuList.length ? 'col-span-5' : ''">
                  <USelect :model-value="phamVi" :items="lcPhamVi" class="w-full" @update:model-value="doiPhamVi" />
                </UFormField>
              </div>
              <TheCanQuyChu v-if="!tv && qc && qc.co_buoc_1" ref="theQc" :dl="qc" :to-dang-xem="to" @mo-thua="moThua" />
              <div class="rounded-xl border border-[var(--gtdd-vien)] p-4">
                <TheThua :p="chon" :phu-rieng="phuRieng" :bo="duLieu?.bo ?? null" :co-bo-phu="!!duLieu?.bo.phu" :cach="cachGui"
                         :xu-dong="chon ? xuDongCuaThua(chon, duLieu?.xu_dong ?? []) : ''" :chi-xem="tv || !quyChuDuoc" :dich="nguon.dichQuyChu" :co-lich-su="!tv" @da-luu="onDaLuu"
                         @lich-su="xemLichSu" />
                <LichSu v-if="lichSuThua" v-model:open="moLichSu" :tieu-de="`Lịch sử quy chủ — thửa ${lichSuThua.ma}`" :pham-vi="lichSuThua.phamVi" />
              </div>
            </div>
          </div>
        </div>
      </template>
    </template>
    <KhungCho v-else kieu="chia" cau="Đang đọc bản đồ trên máy chủ trung tâm…" />
  </div>
</template>

<style scoped>
.bdk-dong { position: absolute; top: 6px; right: 10px; z-index: 1; }
.bdk-tv { font-size: 20px; }
.bdk-tv-to { position: absolute; top: 18px; left: 18px; z-index: 800; pointer-events: none;
  background: rgb(0 0 0 / 72%); color: #fff; font-size: 64px; font-weight: 800; line-height: 1.1;
  padding: 10px 28px; border-radius: 20px; }
.bdk-tv-dung { font-size: 28px; font-weight: 600; margin-left: 18px; vertical-align: middle; }
.bdk-tv-goi-y { position: absolute; right: 18px; bottom: 14px; z-index: 800; pointer-events: none;
  background: rgb(0 0 0 / 55%); color: #fff; font-size: 18px; padding: 6px 14px; border-radius: 12px; }
</style>
