// Tab Bản đồ TV (16/12/2026, Walter chốt lại): màn hình trưng bày thuần cho người dân CHỈ XEM — tivi không cảm ứng,
// người dân không tra cứu. Mở trang là tự trình chiếu luân phiên từng tờ bản đồ (phóng vừa tờ, nhãn số thửa lớn,
// số tờ hiện rõ), không ô tìm, không chọn tờ, không thẻ thửa/thông tin chủ.
// Remote chỉ cho cán bộ, tối thiểu: ←/→ (hoặc ↑/↓, PageUp/PageDown) tờ trước/sau và tạm dừng ở tờ đó,
// OK/Enter/Space tạm dừng–tiếp tục, Back/Escape tiếp tục trình chiếu.

/** Mỗi tờ hiện bao lâu khi trình chiếu (ms) — đủ để đứng nhìn tìm thửa của mình trên tờ. */
export const MOI_TO_TV_MS = 12_000

export type LenhTv = 'truoc' | 'sau' | 'dung_tiep' | 'tiep_tuc'

/** Phím remote/bàn phím → lệnh trình chiếu; phím khác → null (trang bỏ qua). */
export function lenhTuPhimTv(key: string): LenhTv | null {
  if (key === 'ArrowRight' || key === 'ArrowDown' || key === 'PageDown' || key === 'MediaTrackNext') return 'sau'
  if (key === 'ArrowLeft' || key === 'ArrowUp' || key === 'PageUp' || key === 'MediaTrackPrevious') return 'truoc'
  if (key === 'Enter' || key === ' ' || key === 'MediaPlayPause') return 'dung_tiep'
  if (key === 'Escape' || key === 'Backspace' || key === 'BrowserBack' || key === 'GoBack') return 'tiep_tuc'
  return null
}

/** Tờ kế tiếp khi trình chiếu/chuyển tay: bước ±1 vòng quanh danh sách; tờ hiện tại không còn trong danh sách → tờ đầu. */
export function toKeTiepTv(dsTo: string[], toHienTai: string, buoc: 1 | -1): string {
  if (!dsTo.length) return ''
  const i = dsTo.indexOf(toHienTai)
  if (i < 0) return dsTo[0]!
  return dsTo[(i + buoc + dsTo.length) % dsTo.length]!
}

/** Trạng thái trình chiếu sau một lệnh remote: đang chạy hay tạm dừng, và tờ sẽ hiện ('' = giữ tờ hiện tại). */
export function apLenhTv(lenh: LenhTv, dangChay: boolean, dsTo: string[], toHienTai: string):
  { dangChay: boolean; to: string } {
  if (lenh === 'sau') return { dangChay: false, to: toKeTiepTv(dsTo, toHienTai, 1) }
  if (lenh === 'truoc') return { dangChay: false, to: toKeTiepTv(dsTo, toHienTai, -1) }
  if (lenh === 'dung_tiep') return { dangChay: !dangChay, to: '' }
  return { dangChay: true, to: '' }
}
