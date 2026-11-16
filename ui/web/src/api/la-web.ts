// Nhận biết bản web (trang mở dưới /lam-viec/ của máy chủ trung tâm — api/web.ts). Tách riêng, không import gì: client.ts dùng được mà
// không vòng import với web.ts.
export const GOC_WEB = '/lam-viec/'
export const CHI_TRONG_APP = 'Việc này chỉ làm được trong app Bá Nin trên máy tính.'

/** Đang chạy bản web: <base href> của trang (máy chủ trung tâm thay thành /lam-viec/) nằm dưới GOC_WEB. */
export function laWeb(): boolean {
  try {
    return typeof document !== 'undefined' && new URL(document.baseURI).pathname.startsWith(GOC_WEB)
  } catch {
    return false
  }
}
