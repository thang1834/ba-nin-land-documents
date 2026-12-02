//! Thư mục tạm của việc máy thợ trong kho tệp: `<kho>/.viec_tam/<2>/<2>/<sha256>` (02/12/2026 — người dùng chốt, docs/bao-mat-luu-tru.md
//! mục 6). Ảnh Phiếu kê thửa tuyến xếp việc `doc_phieu` nhận (tuyen_ghi/nhap_don_doc_phieu.rs) nằm ở đây tới khi máy thợ đọc xong — KHÔNG
//! vào kho tệp thường: thư mục chấm thì lượt đưa lên Drive (`kho_drive dong-bo`) bỏ qua; sao lưu kho tệp (`banin-van-hanh sao-luu`, bản
//! sao thứ hai của máy quản trị) chỉ lấy `<2>/<2>/<sha>` ở gốc kho nên cũng không lấy. `GET /tho/tep/{sha256}` phát tệp ở đây cho việc
//! `doc_phieu` đang làm — máy thợ giữ sha chỉ qua việc đó thì CHỈ từ đây, không bao giờ từ kho tệp thường (tep/kho.rs).
//!
//! Dọn (bản Python: trung_tam/viec_tam.py — cùng quy tắc): tuyến báo xong xóa tệp của việc ngay; lượt quét của máy làm việc máy chủ
//! (mỗi phút, cạnh `viec.tra_qua_han`) đặt `loi` cho việc `doc_phieu` chờ / đang làm quá [`GIU_GIAY`] (không máy thợ nào nhận, hay
//! máy thợ treo) rồi xóa mọi tệp
//! không thuộc việc `doc_phieu` đang chờ / đang làm nào mà đã nằm quá [`MOI_GIAY`] giây (tuyến ghi tệp trước khi commit việc) — việc xong,
//! lỗi, bị hủy hay tệp sót đều rời đĩa trong khoảng một phút.

use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use crate::viec_chung::PhatViec;

/// Tên thư mục tạm trong kho tệp (thư mục chấm: Drive bỏ qua; sâu bốn tầng: sao lưu không lấy).
pub const THU_MUC: &str = ".viec_tam";
/// Loại việc dùng thư mục này.
pub const LOAI: &str = "doc_phieu";
/// Việc `doc_phieu` chờ quá chừng này giây (không máy thợ nào nhận) → `loi`.
pub const GIU_GIAY: i64 = 3600;
/// Tệp không thuộc việc nào đang mở nằm quá chừng này giây thì xóa.
pub const MOI_GIAY: u64 = 120;
/// Câu lỗi của việc chờ quá giờ (trang Nhập đơn hiện câu này).
pub const CAU_QUA_GIO: &str =
    "Quá 1 giờ chưa đọc xong phiếu (chưa có máy thợ nhận, hoặc máy thợ đọc quá lâu) — chọn ảnh đọc lại, hoặc gõ tay Tờ / Thửa.";

/// Các sha256 của việc `doc_phieu` đang chờ / đang làm.
pub const SQL_DANG_DUNG: &str = "SELECT DISTINCT jsonb_array_elements_text(tham_so->'tep') FROM viec
  WHERE loai = 'doc_phieu' AND trang_thai IN ('cho', 'dang_lam') AND jsonb_typeof(tham_so->'tep') = 'array'";
/// Máy thợ `$2` giữ tệp `$1` CHỈ qua việc `doc_phieu` (không qua việc loại khác) → tệp chỉ phát từ thư mục tạm, không bao giờ từ kho tệp
/// thường (kiểm chéo #975) — viec_tam.SQL_CHI_PHIEU.
pub const SQL_CHI_PHIEU: &str = "SELECT coalesce(bool_or(v.loai = 'doc_phieu') AND NOT bool_or(v.loai <> 'doc_phieu'), false)
  FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id
  WHERE vt.sha256 = $1 AND v.thiet_bi_nhan_id = $2 AND v.trang_thai = 'dang_lam' AND v.han_thue > now()";
/// Tệp `$1` thuộc một việc `doc_phieu` đang làm (đã phát viec_tep lúc giao) — điều kiện tìm ở thư mục tạm của GET /tho/tep.
pub const SQL_CUA_VIEC: &str = "SELECT EXISTS (SELECT 1 FROM viec_tep vt JOIN viec v ON v.id = vt.viec_id
  WHERE vt.sha256 = $1 AND v.loai = 'doc_phieu' AND v.trang_thai = 'dang_lam')";

fn la_sha(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// `<goc>/.viec_tam/<2>/<2>/<sha>`; sha sai dạng → None.
pub fn duong(goc: &Path, sha: &str) -> Option<PathBuf> {
    la_sha(sha).then(|| goc.join(THU_MUC).join(&sha[..2]).join(&sha[2..4]).join(sha))
}

/// Xóa các tệp `cac_sha` khỏi thư mục tạm, trừ tệp còn trong `giu` → số tệp đã xóa.
pub fn xoa(goc: &Path, cac_sha: &[String], giu: &HashSet<String>) -> usize {
    cac_sha
        .iter()
        .filter(|s| !giu.contains(*s))
        .filter_map(|s| duong(goc, s))
        .filter(|p| fs::remove_file(p).is_ok())
        .count()
}

/// Lượt dọn đĩa: mọi tệp `<2>/<2>/<sha>` của thư mục tạm không có trong `giu` mà giờ sửa trước `bay_gio - MOI_GIAY` → số tệp đã xóa.
/// Tên lạ / liên kết / thư mục bỏ qua; xóa không được thì bỏ qua (lượt sau).
pub fn don_tep(goc: &Path, giu: &HashSet<String>, bay_gio: SystemTime) -> usize {
    let han = bay_gio.checked_sub(Duration::from_secs(MOI_GIAY)).unwrap_or(SystemTime::UNIX_EPOCH);
    let con = |d: &Path| -> Vec<fs::DirEntry> { fs::read_dir(d).map(|r| r.flatten().collect()).unwrap_or_default() };
    let mut so = 0;
    for a in con(&goc.join(THU_MUC)) {
        for b in con(&a.path()) {
            for c in con(&b.path()) {
                let ten = c.file_name().to_string_lossy().into_owned();
                let Ok(m) = fs::symlink_metadata(c.path()) else { continue };
                if !la_sha(&ten) || !m.is_file() || giu.contains(&ten) || m.modified().is_ok_and(|t| t > han) {
                    continue;
                }
                if fs::remove_file(c.path()).is_ok() {
                    so += 1;
                }
            }
        }
    }
    so
}

/// Việc `doc_phieu` chờ / đang làm quá [`GIU_GIAY`] tính từ lúc tạo (không máy thợ nào nhận, hay máy thợ treo giữa lúc đọc) → `loi`
/// ([`CAU_QUA_GIO`]) kèm sự kiện `viec`; dòng đang bị khóa bỏ qua (lượt sau) → số việc.
pub(crate) async fn het_gio<P: PhatViec>(p: &mut P) -> Result<usize, P::Loi> {
    let ids: Vec<i64> = sqlx::query_scalar(
        "SELECT id FROM viec WHERE loai = 'doc_phieu' AND trang_thai IN ('cho', 'dang_lam') AND tao_luc < now() - make_interval(secs => $1::float8)
          ORDER BY id FOR UPDATE SKIP LOCKED",
    )
    .bind(GIU_GIAY as f64)
    .fetch_all(p.kn())
    .await?;
    for id in &ids {
        sqlx::query("UPDATE viec SET trang_thai = 'loi', xong_luc = now(), han_thue = NULL, loi = $2 WHERE id = $1")
            .bind(id)
            .bind(CAU_QUA_GIO)
            .execute(p.kn())
            .await?;
        p.phat(*id).await?;
    }
    Ok(ids.len())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn duong_va_don_tep() {
        let goc = std::env::temp_dir().join(format!("banin_viec_tam_{}", std::process::id()));
        let (a, b, c) = ("ab".repeat(32), "cd".repeat(32), "ef".repeat(32));
        assert!(duong(&goc, "AB").is_none() && duong(&goc, &"g".repeat(64)).is_none());
        for s in [&a, &b, &c] {
            let p = duong(&goc, s).unwrap();
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            fs::write(&p, b"x").unwrap();
        }
        fs::write(goc.join(THU_MUC).join("ab").join("ab").join("tmp1.tam"), b"x").unwrap();
        let giu: HashSet<String> = [b.clone()].into();
        // vừa ghi (< MOI_GIAY): chưa xóa gì
        assert_eq!(don_tep(&goc, &giu, SystemTime::now()), 0);
        // sau MOI_GIAY: xóa a, c (b còn việc giữ; tên tạm bỏ qua)
        assert_eq!(don_tep(&goc, &giu, SystemTime::now() + Duration::from_secs(MOI_GIAY + 5)), 2);
        assert!(duong(&goc, &b).unwrap().is_file() && !duong(&goc, &a).unwrap().exists());
        assert_eq!(xoa(&goc, std::slice::from_ref(&b), &giu), 0);
        assert_eq!(xoa(&goc, std::slice::from_ref(&b), &HashSet::new()), 1);
        let _ = fs::remove_dir_all(&goc);
    }
}
