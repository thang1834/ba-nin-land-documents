// Nhận biết bản web (trang mở dưới /lam-viec/ của máy chủ trung tâm — api/web.ts). Tách riêng, không import gì: client.ts dùng được mà
// không vòng import với web.ts.
export const GOC_WEB = '/lam-viec/'
// Từ app 0.7.0 app Bá Nin cũng là bản web → câu cũ "chỉ làm được trong app Bá Nin trên máy tính" chỉ sai chỗ (tên hằng giữ nguyên).
export const CHI_TRONG_APP = 'Việc này chưa làm được trên bản web — nhờ quản trị viên làm ở máy quản trị.'

/** Đang chạy bản web: <base href> của trang (máy chủ trung tâm thay thành /lam-viec/) nằm dưới GOC_WEB. */
export function laWeb(): boolean {
  try {
    return typeof document !== 'undefined' && new URL(document.baseURI).pathname.startsWith(GOC_WEB)
  } catch {
    return false
  }
}
