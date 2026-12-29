// Bảng phím tắt của cả giao diện (29/11/2026 — UX-4 docs/ke-hoach-cai-thien.md: "chuyển hết về sổ đăng ký, kiểm trùng tự động"). Mỗi
// phạm vi (vỏ ứng dụng, một trang, một vùng của trang) một bảng tên lệnh → tổ hợp phím, viết như UKbd / defineShortcuts ('meta' = Ctrl trên
// Windows, ⌘ trên Mac; phím chữ như hiện trên UKbd). Trang lấy chữ phím ở đây để khai với sổ (api/phim-trang.ts usePhimTrang) — không viết
// thẳng trong trang — nên Vitest (tests/bang-phim.test.ts) soát được: trùng phím trong một phạm vi / các phạm vi chạy cùng lúc, đè phím
// quen của trình duyệt (trừ GIU_RIENG kèm lý do), và phím trong bảng đúng là phím trang bắt (hàm bắt phím thuần của từng trang).
// Nhảy trang `g` + chữ của vỏ cũng ở đây (PHIM_NHAY_TRANG, chuỗi hai phím — PHAM_VI_CHUOI) để soát trùng với phím một chữ.
// Phím bản đồ ở ban-do-leaflet.ts (PHIM — bản đồ tự bắt ở pha bắt), phím trong ô lưới / khung ảnh do chính thành phần bắt (@keydown) —
// bảng chỉ để hiện và soát.

export const PHIM_CHUNG_K = {
  tim: ['meta', 'k'],
  hoi: ['?'],
  hoi_go: ['meta', '/'],
  luu: ['meta', 's'],
} satisfies Record<string, string[]>

/** Rà soát OCR — cả Form lẫn Bảng (phím Alt bắt cả khi đang gõ trong ô, so theo vị trí phím e.code). */
export const PHIM_RA_SOAT = {
  luu: ['meta', 'enter'],
  luu_ke: ['meta', 'shift', 'enter'],          // Form
  tt1: ['alt', '1'],
  tt2: ['alt', '2'],
  tt3: ['alt', '3'],
  ho_so_ke: ['alt', 'PgDn'],
  ho_so_truoc: ['alt', 'PgUp'],
  doi_che_do: ['alt', 'b'],
  them_dong: ['alt', 'n'],                     // Bảng
  dong_bo: ['alt', 's'],                       // Bảng
  o_ke: ['tab'],                               // Form
} satisfies Record<string, string[]>

/** Rà soát OCR — lưới của chế độ Bảng (LuoiHoSo, con trỏ ở ô lưới / đã chọn dòng). */
export const PHIM_RA_SOAT_LUOI = {
  xuong: ['enter'],
  len: ['shift', 'enter'],
  ben: ['arrowleft', 'arrowright'],
  chep_ben: ['meta', 'd'],
  dan: ['meta', 'v'],
  hoan_tac: ['meta', 'z'],
  tra_o: ['escape'],
  sua_tiep: ['f2'],
  mo_ds: ['alt', 'arrowdown'],
  dau_cuoi: ['meta', 'home'],
  chon_dong: ['shift', 'space'],
  chep_dong: ['meta', 'c'],
  xoa_dong: ['delete'],
} satisfies Record<string, string[]>

/** Rà soát OCR — khung ảnh, bắt cả khi đang gõ trong ô. */
export const PHIM_RA_SOAT_ANH = {
  ke: ['alt', ']'],
  truoc: ['alt', '['],
  phong: ['alt', '=', '-'],
  vua: ['alt', '0'],
  xoay: ['alt', 'r'],
} satisfies Record<string, string[]>

/** Khung ảnh (ImageViewer) khi đã bấm vào ảnh — thành phần tự bắt. */
export const PHIM_KHUNG_ANH = {
  lat: ['arrowleft', 'arrowright'],
  lat_trang: ['PgUp', 'PgDn'],
  phong: ['+', '-'],
  vua: ['space'],
  that: ['1'],
  xoay: ['r'],
  van_ban: ['t'],
  mo_rong: ['m'],
  toan_man: ['f'],
} satisfies Record<string, string[]>

export const PHIM_SO_THEO_DOI = {
  luu: ['meta', 's'],                          // = Ctrl/⌘ S của vỏ (lệnh luu của trang)
  luu_enter: ['meta', 'enter'],
} satisfies Record<string, string[]>

/** Sổ theo dõi — lưới (EditableGrid). */
export const PHIM_SO_THEO_DOI_BANG = {
  xuong: ['enter'],
  len: ['shift', 'enter'],
  trai: ['arrowleft'],
  phai: ['arrowright'],
  chep_tren: ['meta', 'd'],
  dan: ['meta', 'v'],
} satisfies Record<string, string[]>

export const PHIM_TIEP_NHAN = {
  ho_so: ['arrowup', 'arrowdown'],
  trang: ['arrowleft', 'arrowright'],
  xoay_phai: ['r'],
  xoay_trai: ['shift', 'r'],
  luu_ma: ['enter'],
  chup_gcn: ['F8'],
  chup_gt: ['F9'],
  thoat_cham: ['escape'],                      // Khoanh vùng mã / Chỉnh 4 góc (ChamAnh)
} satisfies Record<string, string[]>

export const PHIM_NHAP_DON = {
  luu: ['meta', 'enter'],
  in: ['meta', 'P'],
  moi: ['alt', 'n'],
  chup_cccd: ['F8'],              // một nút Chụp CCCD: mặt kế tiếp còn thiếu (đủ hai mặt: chụp lại mặt trước)
  chup_sau: ['F9'],
} satisfies Record<string, string[]>

export const PHIM_NHAP_DON_FORM = {
  o_ke: ['enter'],
  o_truoc: ['shift', 'enter'],
} satisfies Record<string, string[]>

export const PHIM_NHAP_DON_LUOI = {
  xuong: ['enter'],
  len: ['shift', 'enter'],
  ben: ['arrowleft', 'arrowright'],
  chep_tren: ['meta', 'd'],
  dan: ['meta', 'v'],
  them_dong: ['enter'],                        // Enter ở dòng cuối (cùng phím `xuong`)
  boi_den: ['shift', 'arrowdown'],
  xoa_vung: ['delete'],
  chep_vung: ['meta', 'c'],
} satisfies Record<string, string[]>

/** Nhập đơn — bản xem trước (không đang gõ trong ô). */
export const PHIM_NHAP_DON_XEM = {
  lat: ['arrowleft', 'arrowright'],
  lat_trang: ['pageup', 'pagedown'],
} satisfies Record<string, string[]>

/** Nhập đơn — cột đơn đã lưu (phim-cot-don.ts). */
export const PHIM_NHAP_DON_DA_LUU = {
  tim: ['/'],
  len_xuong: ['arrowup', 'arrowdown'],
  mo: ['enter'],
} satisfies Record<string, string[]>

export const PHIM_HUONG_DAN = {
  tim: ['/'],
} satisfies Record<string, string[]>

export const PHIM_DOI_TEN = {
  doi: ['meta', 'enter'],
} satisfies Record<string, string[]>

export const PHIM_DOI_TEN_O_MA = {
  xuong: ['enter'],
  len: ['shift', 'enter'],
} satisfies Record<string, string[]>

/** Chữ thứ hai của phím nhảy trang `g` + chữ, theo mã trang (cố định để nhớ được; trang không có trong bảng thì không có phím). */
export const CHU_TRANG: Record<string, string> = {
  tien_do: 'i', luong_excel: 'e', so_theo_doi: 's', ban_do: 'b', nhap_don: 'n', tiep_nhan: 't', doi_ten_gcn: 'd', luong_ocr: 'o',
  ra_soat_ocr: 'r', huong_dan: 'h', quan_tri: 'q', cai_dat: 'c',
}

/** Vỏ ứng dụng — nhảy trang: `g` rồi chữ của trang (chuỗi hai phím bấm lần lượt, defineShortcuts 'g-r'), chạy ở mọi trang. */
export const PHIM_NHAY_TRANG: Record<string, string[]> = Object.fromEntries(Object.entries(CHU_TRANG).map(([ma, chu]) => [ma, ['g', chu]]))

/** Phạm vi mà mỗi lệnh là MỘT chuỗi phím bấm lần lượt (['g', 'r'] = g rồi r), không phải các phím thay nhau như ['PgUp', 'PgDn']. */
export const PHAM_VI_CHUOI = new Set(['nhay_trang'])

/** Mọi phạm vi theo tên — để soát. */
export const PHAM_VI: Record<string, Record<string, string[]>> = {
  chung: PHIM_CHUNG_K, nhay_trang: PHIM_NHAY_TRANG, ra_soat: PHIM_RA_SOAT, ra_soat_luoi: PHIM_RA_SOAT_LUOI, ra_soat_anh: PHIM_RA_SOAT_ANH, khung_anh: PHIM_KHUNG_ANH,
  so_theo_doi: PHIM_SO_THEO_DOI, so_theo_doi_bang: PHIM_SO_THEO_DOI_BANG, tiep_nhan: PHIM_TIEP_NHAN, nhap_don: PHIM_NHAP_DON,
  nhap_don_form: PHIM_NHAP_DON_FORM, nhap_don_luoi: PHIM_NHAP_DON_LUOI, nhap_don_xem: PHIM_NHAP_DON_XEM, nhap_don_da_luu: PHIM_NHAP_DON_DA_LUU,
  huong_dan: PHIM_HUONG_DAN, doi_ten: PHIM_DOI_TEN, doi_ten_o_ma: PHIM_DOI_TEN_O_MA,
}

/** Các phạm vi chạy cùng lúc (cùng chỗ con trỏ) — một tổ hợp phím chỉ được một lệnh trong mỗi nhóm. Phím chung và nhảy trang của vỏ chạy
 *  ở mọi trang. */
export const CUNG_LUC: string[][] = [
  ['chung', 'nhay_trang', 'ra_soat', 'ra_soat_anh'],
  ['chung', 'nhay_trang', 'ra_soat', 'ra_soat_anh', 'ra_soat_luoi'],
  ['chung', 'nhay_trang', 'khung_anh'],
  ['chung', 'nhay_trang', 'so_theo_doi', 'so_theo_doi_bang'],
  ['chung', 'nhay_trang', 'tiep_nhan'],
  ['chung', 'nhay_trang', 'nhap_don', 'nhap_don_form'],
  ['chung', 'nhay_trang', 'nhap_don', 'nhap_don_luoi'],
  ['chung', 'nhay_trang', 'nhap_don', 'nhap_don_xem'],
  ['chung', 'nhay_trang', 'nhap_don', 'nhap_don_da_luu'],
  ['chung', 'nhay_trang', 'huong_dan'],
  ['chung', 'nhay_trang', 'doi_ten', 'doi_ten_o_ma'],
]

/** Trùng có chủ ý: "tổ hợp → [phạm vi.lệnh]" kèm lý do. */
export const CHO_TRUNG: { to_hop: string; lenh: string[]; ly_do: string }[] = [
  { to_hop: 'meta+s', lenh: ['chung.luu', 'so_theo_doi.luu'], ly_do: 'Ctrl/⌘ S của vỏ chạy lệnh Lưu của trang — trang khai lại để ghi tên lệnh' },
  { to_hop: 'enter', lenh: ['nhap_don_luoi.xuong', 'nhap_don_luoi.them_dong'], ly_do: 'cùng một phím: ở dòng cuối thì Enter thêm dòng' },
  // chuỗi g + chữ với phím một chữ (phimTrung): phím thứ hai của chuỗi cũng tới hàm bắt phím của trang / vùng. `ban_do` = phím bản đồ
  // (ban-do-leaflet PHIM, tên lệnh = chữ phím) — không ở PHAM_VI, Vitest thêm nhóm Bản đồ khi soát
  { to_hop: 'g r', lenh: ['nhay_trang.ra_soat_ocr', 'tiep_nhan.xoay_phai', 'tiep_nhan.xoay_trai'],
    ly_do: 'không xoay: vỏ (gắn trước trang) nhận R của chuỗi, chặn phím (preventDefault) rồi sang trang; Tiếp nhận bỏ qua phím đã chặn (phimTiepNhan)' },
  { to_hop: 'g r', lenh: ['nhay_trang.ra_soat_ocr', 'khung_anh.xoay'],
    ly_do: 'khung ảnh đang bấm bắt R trước vỏ: xoay ảnh rồi sang trang — chỉ đổi cách xem của khung (kiểu xem), không ghi gì lên máy chủ' },
  { to_hop: 'g t', lenh: ['nhay_trang.tiep_nhan', 'khung_anh.van_ban'],
    ly_do: 'khung ảnh đang bấm bắt T trước vỏ: bật / tắt văn bản OCR rồi sang trang — chỉ đổi cách xem của khung' },
  ...['tiep_nhan.t', 'ban_do.b', 'nhap_don.n', 'huong_dan.h', 'so_theo_doi.s'].map(x => {
    const [ma, chu] = x.split('.') as [string, string]
    return { to_hop: `g ${chu}`, lenh: [`nhay_trang.${ma}`, `ban_do.${chu.toUpperCase()}`],
      ly_do: 'bản đồ bắt phím ở pha bắt và chặn lan (ban-do-leaflet ngheFim): trên trang Bản đồ, g rồi chữ này chạy lệnh bản đồ, không sang trang (giữ như trước 29/11/2026; sang trang bằng Ctrl K / thanh bên)' }
  }),
]

/** Phím quen của trình duyệt (Chrome / Edge trên Windows — app Bá Nin chạy WebView2 — và `/` Tìm nhanh của Firefox): trang không đè. */
export const PHIM_TRINH_DUYET: Record<string, string> = {
  'meta+d': 'thêm dấu trang', 'meta+p': 'in', 'meta+s': 'lưu trang', 'meta+f': 'tìm trong trang', 'meta+g': 'tìm tiếp',
  'meta+h': 'lịch sử', 'meta+j': 'tệp tải về', 'meta+l': 'thanh địa chỉ', 'meta+e': 'tìm trên thanh địa chỉ', 'meta+k': 'tìm trên thanh địa chỉ',
  'meta+n': 'cửa sổ mới', 'meta+t': 'thẻ mới', 'meta+w': 'đóng thẻ', 'meta+r': 'tải lại', 'meta+u': 'xem mã nguồn', 'meta+o': 'mở tệp',
  'meta+tab': 'sang thẻ kế', 'meta+pageup': 'sang thẻ trước', 'meta+pagedown': 'sang thẻ kế', 'meta+=': 'phóng to trang', 'meta+-': 'thu nhỏ trang',
  'meta+0': 'cỡ trang gốc', 'meta+1': 'sang thẻ 1', 'meta+2': 'sang thẻ 2', 'meta+3': 'sang thẻ 3', 'meta+4': 'sang thẻ 4', 'meta+5': 'sang thẻ 5',
  'meta+6': 'sang thẻ 6', 'meta+7': 'sang thẻ 7', 'meta+8': 'sang thẻ 8', 'meta+9': 'sang thẻ cuối', 'meta+shift+t': 'mở lại thẻ vừa đóng',
  'meta+shift+n': 'cửa sổ ẩn danh', 'meta+shift+b': 'thanh dấu trang', 'meta+shift+delete': 'xóa dữ liệu duyệt web', 'meta+shift+i': 'công cụ nhà phát triển',
  'meta+shift+j': 'bảng console', 'alt+arrowleft': 'lùi trang', 'alt+arrowright': 'tới trang', 'alt+d': 'thanh địa chỉ', 'alt+e': 'menu trình duyệt',
  'alt+f': 'menu trình duyệt', 'alt+home': 'trang chủ', f1: 'trợ giúp', f3: 'tìm tiếp', f5: 'tải lại', f6: 'thanh địa chỉ', f7: 'duyệt bằng con trỏ',
  f10: 'menu trình duyệt', f11: 'toàn màn hình', f12: 'công cụ nhà phát triển', '/': 'Tìm nhanh (Firefox)', "'": 'Tìm nhanh liên kết (Firefox)',
}

/** Phím trình duyệt cố ý dùng — "tổ hợp" → phạm vi được dùng + lý do. */
export const GIU_RIENG: Record<string, { pham_vi: string[]; ly_do: string }> = {
  'meta+s': { pham_vi: ['chung', 'so_theo_doi'], ly_do: 'Lưu của trang; trang không có Lưu thì chỉ chặn hộp Lưu trang (không ai cần lưu trang ứng dụng thành tệp HTML)' },
  'meta+k': { pham_vi: ['chung'], ly_do: 'Tìm trang / lệnh như các ứng dụng web; tìm trên thanh địa chỉ vẫn còn Ctrl E' },
  'meta+p': { pham_vi: ['nhap_don'], ly_do: 'In đơn — hộp in mở từ trang chính in cả trang ứng dụng, không ra tờ đơn; chưa có bản xem trước thì về trình duyệt' },
  'meta+d': { pham_vi: ['ra_soat_luoi', 'so_theo_doi_bang', 'nhap_don_luoi'], ly_do: 'chép ô bên cạnh như Excel, chỉ khi con trỏ ở ô lưới' },
  '/': { pham_vi: ['nhap_don_da_luu', 'huong_dan', 'ban_do'], ly_do: 'vào ô tìm như Gmail / GitHub, chỉ khi không gõ trong ô (Firefox còn Ctrl F)' },
}

/** Phím để hiện (UKbd / kbds của UTooltip hiện nguyên chuỗi): phím một chữ viết hoa (r → R), tên phím dài giữ nguyên (meta → Ctrl / ⌘ do UKbd đổi). */
export const hienPhim = (kbds: readonly string[]): string[] => kbds.map(k => (k.length === 1 ? k.toUpperCase() : k))

const CHU_PHU = ['meta', 'ctrl', 'alt', 'shift'] as const
const TEN_KHAC: Record<string, string> = { pgdn: 'pagedown', pgup: 'pageup', esc: 'escape', ' ': 'space', '−': '-', ctrl: 'meta', command: 'meta' }

/** Tổ hợp phím đã chuẩn hóa ('meta+shift+enter') của một mục kbds: phím bổ trợ đi với từng phím còn lại (['alt', '=', '-'] = hai tổ
 *  hợp Alt = và Alt −); 'ctrl' / 'command' như 'meta' (sổ coi Ctrl và ⌘ là một). */
export function toHop(kbds: readonly string[]): string[] {
  const ten = kbds.map(k => TEN_KHAC[k.toLowerCase()] ?? k.toLowerCase())
  const phu = CHU_PHU.filter(p => ten.includes(p)).filter((p, i, a) => a.indexOf(p) === i)
  return ten.filter(k => !(CHU_PHU as readonly string[]).includes(k)).map(k => [...phu, k].join('+'))
}

/** Tổ hợp của một lệnh theo phạm vi: phạm vi chuỗi (PHAM_VI_CHUOI) cho một chuỗi 'g r', phạm vi thường như toHop. */
export function toHopPv(pv: string, kbds: readonly string[]): string[] {
  return PHAM_VI_CHUOI.has(pv) ? [toHop(kbds).join(' ')] : toHop(kbds)
}

/** Tổ hợp trùng trong mỗi nhóm CUNG_LUC (bỏ CHO_TRUNG): ['alt+n: ra_soat.them_dong, …']. Chuỗi ('g r') trùng một chuỗi giống hệt, và trùng
 *  phím một chữ không Ctrl / ⌘ / Alt (Shift vẫn tính — vỏ so chuỗi theo chữ thường) bằng một bước của chuỗi: bấm chuỗi thì phím đó cũng tới
 *  hàm bắt phím kia. */
export function phimTrung(bang = PHAM_VI, nhom = CUNG_LUC, cho = CHO_TRUNG): string[] {
  const out = new Set<string>()
  for (const ds of nhom) {
    const theo = new Map<string, string[]>()
    for (const pv of ds) {
      for (const [lenh, kbds] of Object.entries(bang[pv] ?? {})) {
        for (const t of toHopPv(pv, kbds)) theo.set(t, [...(theo.get(t) ?? []), `${pv}.${lenh}`])
      }
    }
    const them = new Map<string, string[]>()
    for (const c of [...theo.keys()].filter(t => t.includes(' '))) {
      const buoc = c.split(' ')
      for (const [t, lenh] of theo) {
        const m = /^((?:(?:meta|alt|shift)\+)*)(.+)$/.exec(t)!
        if (!t.includes(' ') && !/meta|alt/.test(m[1]!) && buoc.includes(m[2]!)) them.set(c, [...(them.get(c) ?? []), ...lenh])
      }
    }
    for (const [c, lenh] of them) theo.set(c, [...theo.get(c)!, ...lenh])
    for (const [t, lenh] of theo) {
      if (lenh.length < 2) continue
      const duoc = cho.some(c => c.to_hop === t && lenh.every(l => c.lenh.includes(l)))
      if (!duoc) out.add(`${t}: ${[...new Set(lenh)].join(', ')}`)
    }
  }
  return [...out]
}

/** Lệnh đè phím quen của trình duyệt mà không có trong GIU_RIENG: ['meta+d: nhap_don.x (thêm dấu trang)']. */
export function deTrinhDuyet(bang: Record<string, Record<string, string[]>> = PHAM_VI): string[] {
  const out: string[] = []
  for (const [pv, lenhs] of Object.entries(bang)) {
    for (const [lenh, kbds] of Object.entries(lenhs)) {
      for (const t of toHopPv(pv, kbds)) {
        if (PHIM_TRINH_DUYET[t] && !GIU_RIENG[t]?.pham_vi.includes(pv)) out.push(`${t}: ${pv}.${lenh} (${PHIM_TRINH_DUYET[t]})`)
      }
    }
  }
  return out
}

/** Sự kiện phím khớp đúng một tổ hợp không có Alt (Alt so theo vị trí phím e.code — xem ra-soat.ts phimRaSoat): Ctrl hoặc ⌘ cho 'meta',
 *  Shift / Alt phải đúng như tổ hợp. */
export function khop(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'shiftKey'>, kbds: readonly string[]): boolean {
  const [t] = toHop(kbds)
  if (!t) return false
  const phan = t.split('+')
  const phim = phan[phan.length - 1]!
  return (TEN_KHAC[e.key.toLowerCase()] ?? e.key.toLowerCase()) === phim && (e.ctrlKey || e.metaKey) === phan.includes('meta')
    && e.shiftKey === phan.includes('shift') && e.altKey === phan.includes('alt')
}
