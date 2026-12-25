<script setup lang="ts">
// Mục Tripod của trang Điện thoại (TrangChup.vue — 19/11/2026): điện thoại đặt trên giá, mở camera trực tiếp trong trình duyệt
// (getUserMedia, camera sau, khung lớn nhất camera cho); người ngồi máy tính bấm Chụp ở trang Tiếp nhận / Nhập đơn (cùng tài khoản) —
// điện thoại tự chụp một khung hình rồi gửi vào đúng hồ sơ / đơn máy tính đã chọn (đích nằm trong lệnh, trung_tam/routers/tripod.py):
// POST …/tripod/bat {rong, cao, kieu: khung} → vòng GET …/tripod/lenh (chờ ≤ 25 s) → có lệnh: chụp, POST /tripod/lenh/{id}/anh; không
// chụp được → POST /tripod/lenh/{id}/loi để máy tính biết ngay. Điện thoại khác của cùng tài khoản bật tripod → 409 bi_thay, mục này tắt.
// Giữ màn hình sáng bằng Wake Lock (trình duyệt hỗ trợ); chuyển sang ứng dụng khác thì trình duyệt dừng camera — quay lại trang thì bật
// lại. Rời mục / đóng trang → tắt tripod trên máy chủ.
import { onBeforeUnmount, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { phienWeb } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { coKhung } from './chup'

interface Lenh { id: string; kieu: 'ho_so' | 'don'; nhan: string }
const props = defineProps<{ diaBan: number }>()

const trangThai = ref<'tat' | 'mo' | 'cho' | 'chup'>('tat')
const loi = ref('')
const dangChup = ref('')
const daChup = ref<{ so: number; nhan: string }>({ so: 0, nhan: '' })
const video = ref<HTMLVideoElement | null>(null)
let luong: MediaStream | null = null
let khoaSang: { release: () => Promise<void> } | null = null
let luot = 0                                             // mỗi lần bật một lượt; vòng chờ của lượt cũ tự thôi
const nghi = (ms: number) => new Promise(r => setTimeout(r, ms))

async function giuSang() {
  try {
    const wl = (navigator as Navigator & { wakeLock?: { request: (k: 'screen') => Promise<{ release: () => Promise<void> }> } }).wakeLock
    khoaSang = wl ? await wl.request('screen') : null
  } catch { khoaSang = null }                            // máy không cho giữ sáng màn hình: vẫn chụp được
}

async function moCamera() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('Trình duyệt này không mở được camera trực tiếp — dùng Safari / Chrome bản mới.')
  luong = await navigator.mediaDevices.getUserMedia({ audio: false,
    video: { facingMode: { ideal: 'environment' }, width: { ideal: 4096 }, height: { ideal: 3072 } } })
  const v = video.value!
  v.srcObject = luong
  await v.play()
  for (let i = 0; i < 20 && !coKhung(v); i++) await nghi(100)
}

async function bat() {
  if (trangThai.value !== 'tat') return
  loi.value = ''
  trangThai.value = 'mo'
  try {
    await moCamera()
    const k = coKhung(video.value!)
    const r = await trungTam.post<{ thay: string }>(`/api/v1/dia-ban/${props.diaBan}/tripod/bat`, { ...k, kieu: 'khung' })
    if (r.thay) thongBao(`Đã thay điện thoại tripod ${r.thay}`, 'info')
    await giuSang()
    trangThai.value = 'cho'
    void vong(++luot)
  } catch (e) {
    dungCamera()
    trangThai.value = 'tat'
    if (e instanceof LoiApi) { if (phienWeb()) loi.value = e.loi } else {
      const ten = (e as { name?: string })?.name
      loi.value = ten === 'NotAllowedError' ? 'Chưa cho phép dùng camera — cho phép trong cài đặt trình duyệt rồi bật lại.'
        : e instanceof Error ? e.message : 'Không mở được camera.'
    }
  }
}

function dungCamera() {
  for (const t of luong?.getTracks() ?? []) t.stop()
  luong = null
  if (video.value) video.value.srcObject = null
  void khoaSang?.release().catch(() => {})               // nhả không được cũng không sao: trình duyệt tự nhả khi tab ẩn / đóng
  khoaSang = null
}

async function tat(baoMayChu = true) {
  luot++
  const dangBat = trangThai.value !== 'tat'
  trangThai.value = 'tat'
  dungCamera()
  if (dangBat && baoMayChu) {
    try { await trungTam.post(`/api/v1/dia-ban/${props.diaBan}/tripod/tat`, {}) } catch { /* máy chủ tự bỏ khi không còn chờ lệnh */ }
  }
}

async function vong(cua: number) {
  while (cua === luot) {
    try {
      // vòng này tự thử lại bên dưới → tắt thử lại của lớp gọi chung
      const r = await trungTam.get<{ lenh: Lenh | null }>(`/api/v1/dia-ban/${props.diaBan}/tripod/lenh`, undefined, { thuLai: false })
      if (r.lenh && trangThai.value !== 'tat') await chup(r.lenh)
    } catch (e) {
      if (cua !== luot) return
      if (e instanceof LoiApi && (e.status === 409 || e.status === 401 || e.status === 403)) {
        if (phienWeb()) loi.value = e.loi
        await tat(false)
        return
      }
      await nghi(2000)                                   // mất mạng: thử lại
    }
  }
}

async function chup(l: Lenh) {
  trangThai.value = 'chup'
  dangChup.value = l.nhan
  try {
    const v = video.value
    const k = v && coKhung(v)
    if (!v || !k) throw new Error('camera chưa sẵn sàng')
    const c = document.createElement('canvas')
    c.width = k.rong
    c.height = k.cao
    c.getContext('2d')!.drawImage(v, 0, 0, k.rong, k.cao)
    const anh = await new Promise<Blob | null>(r => c.toBlob(r, 'image/jpeg', 0.92))
    if (!anh) throw new Error('không dựng được ảnh')
    const f = new FormData()
    f.append('anh', anh, 'tripod.jpg')
    f.append('kieu', 'khung')
    const r = await trungTam.guiForm<{ nhan: string }>(`/api/v1/tripod/lenh/${encodeURIComponent(l.id)}/anh`, f)
    daChup.value = { so: daChup.value.so + 1, nhan: r.nhan || l.nhan }
  } catch (e) {
    if (!(e instanceof LoiApi)) {
      try {
        await trungTam.post(`/api/v1/tripod/lenh/${encodeURIComponent(l.id)}/loi`, { loi: e instanceof Error ? e.message : '' })
      } catch { /* máy tính tự báo hết giờ */ }
    } else if (phienWeb()) thongBao(e.loi, 'warning')
  } finally {
    dangChup.value = ''
    if (trangThai.value === 'chup') trangThai.value = 'cho'
  }
}

// trình duyệt dừng camera / bỏ khóa sáng khi trang ẩn: quay lại thì mở lại (vòng chờ lệnh vẫn chạy)
async function khiHien() {
  if (document.visibilityState !== 'visible' || trangThai.value === 'tat') return
  if (!luong?.getVideoTracks().some(t => t.readyState === 'live')) {
    try { await moCamera() } catch { /* bấm Tắt rồi Bật lại */ }
  } else void video.value?.play().catch(() => {})        // trình duyệt chưa cho phát lại: bấm Tắt rồi Bật lại
  if (!khoaSang) await giuSang()
}
document.addEventListener('visibilitychange', khiHien)
const khiDong = () => { void tat() }
window.addEventListener('pagehide', khiDong)
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', khiHien)
  window.removeEventListener('pagehide', khiDong)
  void tat()
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <p class="text-sm text-[var(--ui-text-muted)]">
      Đặt điện thoại lên giá, hướng camera xuống giấy; bấm chụp ở máy tính, ảnh tự gửi vào hồ sơ.
    </p>
    <div class="tripod__khung" :class="{ 'tripod__khung--tat': trangThai === 'tat' }">
      <video ref="video" muted playsinline autoplay />
      <UIcon v-if="trangThai === 'tat'" :name="bieuTuong('photo_camera')" class="size-10 text-[var(--ui-text-muted)]" />
    </div>
    <p v-if="loi" class="text-sm text-[var(--ui-error)]">{{ loi }}</p>
    <p v-else-if="trangThai !== 'tat'" class="text-sm" role="status">
      <template v-if="trangThai === 'mo'">Đang mở camera…</template>
      <template v-else-if="dangChup">Đang chụp: {{ dangChup }}</template>
      <template v-else>Đang chờ máy tính bấm chụp…</template>
    </p>
    <p v-if="daChup.so" class="text-sm text-[var(--ui-text-muted)]">Đã chụp {{ daChup.so }} ảnh — gần nhất: {{ daChup.nhan }}</p>
    <UButton v-if="trangThai === 'tat'" label="Bật tripod" :icon="bieuTuong('photo_camera')" size="xl" block @click="bat" />
    <UButton v-else label="Tắt tripod" :icon="bieuTuong('stop_circle')" color="neutral" variant="outline" size="lg" block
             :loading="trangThai === 'mo'" @click="tat()" />
    <p v-if="trangThai !== 'tat'" class="text-xs text-[var(--ui-text-muted)]">Giữ trang này mở, không khóa màn hình hay chuyển sang ứng dụng khác.</p>
  </div>
</template>

<style scoped>
.tripod__khung { position: relative; display: flex; align-items: center; justify-content: center; overflow: hidden; min-height: var(--gtdd-khung-tripod-cao-toi-thieu);
  border-radius: var(--gtdd-bo-goc); background: var(--gtdd-nen-khung-quay); }
.tripod__khung video { width: 100%; max-height: var(--gtdd-video-tripod-cao-toi-da); object-fit: contain; }
.tripod__khung--tat { background: var(--ui-bg-muted); }
.tripod__khung--tat video { display: none; }
</style>
