// Ô mã theo hồ sơ ở trang Tiếp nhận (Q6). Giữ giá trị gieo từ máy chủ + rev lúc gieo:
// - người dùng CHƯA sửa (ô = giá trị gieo) → mỗi lần nạp chi tiết gieo lại theo máy chủ (máy đọc xong mã, điện thoại sửa mã);
// - đã sửa → giữ chữ đang gõ và rev lúc bắt đầu sửa; Lưu mã gửi rev đó — máy chủ báo 409 du_lieu_doi nếu hồ sơ đã đổi ở nơi khác.
export interface OMa {
  go: Record<string, string>                 // reactive: chữ trong ô
  gieo: Record<string, string>
  rev: Record<string, number | null>
}

export function taoOMa(go: Record<string, string>): OMa {
  return { go, gieo: {}, rev: {} }
}

export function gieoMa(o: OMa, id: string, gieo: string, rev: number | null): void {
  if (!(id in o.go) || o.go[id] === o.gieo[id] || o.go[id] === gieo) {   // chưa sửa, hoặc chữ đang gõ trùng giá trị mới
    o.go[id] = gieo
    o.gieo[id] = gieo
    o.rev[id] = rev
  }
}

export function boMa(o: OMa, id: string): void {
  delete o.go[id]
  delete o.gieo[id]
  delete o.rev[id]
}
