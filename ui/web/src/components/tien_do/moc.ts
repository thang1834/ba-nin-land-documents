// Cờ "đã chụp mốc hôm nay" của PHIÊN TRÌNH DUYỆT (sống tới khi tải lại trang — F5 là phiên mới, chụp lại: giữ hành vi Streamlit, 07 A.5,
// D.27). Biến của module, không phải của thành phần: rời trang rồi quay lại trong cùng phiên không chụp lại.
const daChup = new Set<string>()

export function homNay() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** true lần đầu trong phiên cho ngày `ngay` (và đánh dấu luôn). */
export function canChupMoc(ngay = homNay()) {
  if (daChup.has(ngay)) return false
  daChup.add(ngay)
  return true
}

/** Chụp lỗi (mạng / máy chủ): bỏ đánh dấu để lần mở sau thử lại. */
export function boDanhDau(ngay = homNay()) {
  daChup.delete(ngay)
}

/** Chỉ cho test. */
export function _datLai() {
  daChup.clear()
}
