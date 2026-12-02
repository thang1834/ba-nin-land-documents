//! Đọc Phiếu kê thửa trên máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, GĐ F — người dùng chốt
//! 02/12/2026):
//!
//! - `POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc` (quyền sửa, multipart `tep`) — bản Rust của tuyến Python cùng đường
//!   (routers/nhap_don_phieu.doc_phieu đọc ngay trên máy chủ, trả {dong, nguon, canh_bao, so_trang}). Bản Rust KHÔNG đọc: kiểm tệp như
//!   bản Python kiểm trước khi giải mã (trống, quá 25 MB, quá 10 tệp, không phải ảnh / PDF), có máy thợ đang chạy nhận `doc_phieu` không
//!   (thiết bị `tho` còn hiệu lực, hỏi việc trong 10 phút, `thong_tin.loai` — máy thợ báo ở PUT /tho/thong-tin — có `doc_phieu`; không
//!   có → 409 `chua_co_may_tho`), ghi các tệp vào thư mục tạm `<kho>/.viec_tam/` (crate::viec_tam — không vào kho tệp thường, không lên
//!   Drive / sao lưu), xếp việc `doc_phieu` {tep: [sha256 …]} rồi trả 202 {viec}. Trang Nhập đơn chờ sự kiện `viec` / GET /viec/{id}.
//!   Trả lời khác dạng bản Python nên công tắc chỉ bật bằng dòng đích danh `rust POST …/phieu-ke-thua/doc` trong cua_tuyen.txt (không
//!   theo `rust ghi *` — cong_tac.rs) — sau khi đã cài máy thợ Rust. Ảnh WebP (máy thợ chưa đọc), thân multipart lạ, chưa đặt kho tệp →
//!   nhường bản Python (đọc ngay).
//! - `POST /api/v1/tho/viec/{id}/doc-phieu-xong` — tuyến CHỈ có bản Rust: máy thợ đang giữ việc `doc_phieu` gửi {lan_nhan, ket_qua:
//!   {dong, nguon, canh_bao, so_trang}} (việc `xong`, `ket_qua` như trả lời của bản Python) hay {lan_nhan, loi: {ma, cau, trang_thai}}
//!   (lỗi của tệp — việc `loi` với câu `cau`, `ket_qua` {ma, trang_thai}). Kiểm dạng chặt (khóa lạ / giá trị ngoài khoảng → 422), một
//!   giao dịch, Idempotency-Key, nhật ký `xong` / `loi` của việc, sự kiện `viec`; tệp của việc xóa khỏi thư mục tạm ngay.

use std::collections::HashSet;
use std::path::PathBuf;

use hyper::StatusCode;
use serde::Serialize;
use serde_json::json;

use super::nhap::{dict_tuy, jsonb};
use super::than::Than;
use super::viec::{Giu, dang_giu, ghi_nhat_ky, phat_viec, them};
use super::{Ghi, NhatKy, TraLoi, nhieu_phan};
use crate::ban_web::bam_hex;
use crate::loi_api::{Kq, Loi, api};
use crate::tuyen::ban_do::json::{self as bj, J};
use crate::viec_tam;

/// = phieu_ke_thua.TEP_TOI_DA
const TEP_TOI_DA: usize = 25 * 1024 * 1024;
/// = phieu_ke_thua.SO_ANH_TOI_DA
const SO_ANH_TOI_DA: usize = 10;
/// = may_tho.PHUT_HOAT_DONG
const PHUT_HOAT_DONG: i32 = 10;
const CAU_NHIEU_TRANG: &str = "Mỗi lần đọc tối đa 10 trang phiếu — chia thành nhiều lần.";
const CAU_KHONG_ANH: &str = "File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.";
pub(super) const CAU_CHUA_CO_MAY_THO: &str =
    "Chưa có máy thợ nào đang chạy để đọc phiếu — gõ tay Tờ / Thửa, hoặc nhờ quản trị viên bật máy thợ (bản Rust) rồi đọc lại.";
const LO: (i64, i64) = (i64::MIN, i64::MAX);
// Trần của `ket_qua` máy thợ gửi — máy thợ kẹp đúng các trần này trước khi gửi (tho/src/phieu.rs `KetQua::kep`, cùng tên hằng;
// test_doc_phieu_rust.py so hai bên).
const TRAN_O: usize = 40;
const TRAN_STT: i64 = 9999;
const TRAN_DONG: usize = 300;
const TRAN_CANH_BAO: usize = 5;
const TRAN_CAU: usize = 300;

/// Có máy thợ còn hiệu lực, hỏi việc trong PHUT_HOAT_DONG phút, báo nhận `doc_phieu`.
const SQL_CO_MAY_THO: &str = "SELECT EXISTS (SELECT 1 FROM thiet_bi WHERE loai = 'tho' AND thu_hoi_luc IS NULL
  AND dung_cuoi_luc >= clock_timestamp() - make_interval(mins => $1)
  AND jsonb_typeof(thong_tin->'loai') = 'array' AND thong_tin->'loai' ? 'doc_phieu')";

fn loi(status: StatusCode, ma: &str, cau: &str) -> Loi {
    api(status, ma, cau, None)
}

/// Dạng tệp theo vài byte đầu: Some(true) ảnh / PDF máy thợ đọc được, Some(false) WebP (bản Python đọc), None không phải ảnh / PDF.
fn dang(b: &[u8]) -> Option<bool> {
    if b.starts_with(b"%PDF-") || b.starts_with(&[0xFF, 0xD8, 0xFF]) || b.starts_with(b"\x89PNG\r\n\x1a\n") {
        Some(true)
    } else if b.len() >= 12 && b.starts_with(b"RIFF") && &b[8..12] == b"WEBP" {
        Some(false)
    } else {
        None
    }
}

/// POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc (multipart `tep`) → 202 {viec}.
pub async fn doc(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Sau {
        viec_id: i64,
        so_tep: usize,
    }
    #[derive(Serialize)]
    struct Ra<'a> {
        viec: &'a crate::tuyen::viec::Viec,
    }
    let id = g.id()?;
    let goc = match &g.app.cau_hinh.kho_tep {
        Some(p) if p.is_absolute() => p.clone(),
        _ => return Err(Loi::Nhuong("chưa đặt kho tệp: bản Python đọc ngay")),
    };
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    // quyền sửa địa bàn TRƯỚC khi xét tệp (BM-11 — bản Python kiểm quyền rồi mới đọc thân)
    g.dia_ban(id, true).await?;
    let tep: Vec<&[u8]> = cac.iter().filter(|p| p.ten == "tep").map(|p| p.du_lieu).collect();
    if tep.is_empty() || cac.iter().any(|p| p.ten == "tep" && !p.la_tep) {
        return Err(Loi::Nhuong("thiếu tệp / trường tep không phải tệp: FastAPI báo 422"));
    }
    // doc_tep: tối đa SO_ANH_TOI_DA + 1 tệp, tới TEP_TOI_DA + 1 byte cả lần
    let tep: Vec<&[u8]> = tep.into_iter().take(SO_ANH_TOI_DA + 1).collect();
    if tep.iter().map(|b| b.len()).sum::<usize>() > TEP_TOI_DA {
        return Err(loi(
            StatusCode::PAYLOAD_TOO_LARGE,
            "anh_qua_lon",
            "Ảnh quá lớn (tối đa 25 MB mỗi lần đọc).",
        ));
    }
    for b in &tep {
        match dang(b) {
            Some(true) => {}
            Some(false) => return Err(Loi::Nhuong("ảnh WebP: máy thợ chưa đọc, bản Python đọc ngay")),
            None => return Err(loi(StatusCode::UNSUPPORTED_MEDIA_TYPE, "anh_khong_hop_le", CAU_KHONG_ANH)),
        }
    }
    if tep.len() > SO_ANH_TOI_DA {
        return Err(loi(StatusCode::UNPROCESSABLE_ENTITY, "qua_nhieu_trang", CAU_NHIEU_TRANG));
    }
    let co: bool = sqlx::query_scalar(SQL_CO_MAY_THO)
        .bind(PHUT_HOAT_DONG)
        .fetch_one(&mut *g.kn)
        .await?;
    if !co {
        return Err(loi(StatusCode::CONFLICT, "chua_co_may_tho", CAU_CHUA_CO_MAY_THO));
    }
    let cac_sha: Vec<String> = tep.iter().map(|b| bam_hex(b)).collect();
    let ghi: Vec<(PathBuf, Vec<u8>)> = cac_sha
        .iter()
        .zip(&tep)
        .filter_map(|(s, b)| viec_tam::duong(&goc, s).map(|p| (p, b.to_vec())))
        .collect();
    let ghi = std::sync::Arc::new(ghi);
    let lan_dau = std::sync::Arc::clone(&ghi);
    tokio::task::spawn_blocking(move || ghi_tam(&lan_dau))
        .await
        .map_err(|_| Loi::Nhuong("không ghi được thư mục tạm"))??;
    let tham_so = jsonb(&J::Tu(vec![(
        "tep".into(),
        J::Ds(cac_sha.iter().map(|s| J::Chu(s.as_str().into())).collect()),
    )]))?;
    let v = match them(g, id, viec_tam::LOAI, &tham_so, None, None).await? {
        Ok(v) => v,
        Err(tl) => return Ok(tl),
    };
    // lượt dọn của máy làm việc có thể vừa xóa tệp cùng sha (đọc giờ sửa cũ trước lần ghi trên, việc chưa commit nên chưa ai giữ): ghi /
    // đặt lại giờ sửa lần nữa sau khi đã có việc — từ đây giờ sửa mới, lượt dọn kế tiếp bỏ qua tới khi việc commit (rồi việc giữ tệp)
    tokio::task::spawn_blocking(move || ghi_tam(&ghi))
        .await
        .map_err(|_| Loi::Nhuong("không ghi được thư mục tạm"))??;
    g.nhat_ky(NhatKy {
        hanh_dong: "doc",
        doi_tuong: "phieu_ke_thua",
        doi_tuong_id: None,
        truoc: None::<super::Rong>,
        sau: Some(Sau {
            viec_id: v.id,
            so_tep: cac_sha.len(),
        }),
        dia_ban_id: Some(id),
    })
    .await?;
    let than = serde_json::to_vec(&Ra { viec: &v }).map_err(|_| Loi::Nhuong("việc không ghi ra JSON được"))?;
    Ok(super::don_mo::tra_tho(StatusCode::ACCEPTED, than))
}

/// Ghi từng tệp vào thư mục tạm (tên tạm cùng thư mục rồi đổi tên, quyền 0600); đã có thì đặt lại giờ sửa (lượt dọn tính từ lần gửi này).
fn ghi_tam(cac: &[(PathBuf, Vec<u8>)]) -> Kq<()> {
    use std::io::Write;
    const LOI_GHI: Loi = Loi::Nhuong("không ghi được thư mục tạm của kho tệp");
    for (p, b) in cac {
        if p.is_file() {
            let _ = std::fs::File::options()
                .write(true)
                .open(p)
                .and_then(|f| f.set_modified(std::time::SystemTime::now()));
            continue;
        }
        let thu_muc = p.parent().ok_or(LOI_GHI)?;
        std::fs::create_dir_all(thu_muc).map_err(|_| LOI_GHI)?;
        let ten = super::ngau_nhien::<6>()?.iter().map(|b| format!("{b:02x}")).collect::<String>();
        let tam = thu_muc.join(format!("tmp{ten}.tam"));
        let mut mo = std::fs::OpenOptions::new();
        mo.write(true).create_new(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            mo.mode(0o600);
        }
        let kq = mo
            .open(&tam)
            .and_then(|mut f| f.write_all(b))
            .and_then(|()| std::fs::rename(&tam, p));
        if kq.is_err() {
            let _ = std::fs::remove_file(&tam);
            return Err(LOI_GHI);
        }
    }
    Ok(())
}

// ------------------------------------------------------------------------------------------------------------ máy thợ báo xong
fn chu_toi(x: &J, n: usize) -> bool {
    matches!(x, J::Chu(s) if s.chars().count() <= n)
}

fn so_trong(x: &J, a: i64, b: i64) -> bool {
    matches!(x, J::So(n) if (a..=b).contains(n))
}

/// Đủ đúng các khóa `khoa` (không thiếu, không thừa), mỗi giá trị qua `kiem`.
fn du_khoa(t: &[(Box<str>, J)], khoa: &[&str], kiem: impl Fn(&str, &J) -> bool) -> bool {
    t.len() == khoa.len() && khoa.iter().all(|k| t.iter().filter(|(x, _)| &**x == *k).count() == 1) && t.iter().all(|(k, v)| kiem(k, v))
}

/// `ket_qua` của máy thợ: {dong: [{trang 1–10, stt null | 0–9999, to ≤ 40, thua ≤ 40, nghi ⊂ {to, thua}}] ≤ 300, nguon, canh_bao: [≤ 300
/// ký tự] ≤ 5, so_trang 1–10}.
fn ket_qua_dung(kq: &J) -> bool {
    let J::Tu(t) = kq else { return false };
    let dong = |x: &J| {
        matches!(x, J::Tu(d) if du_khoa(d, &["trang", "stt", "to", "thua", "nghi"], |k, v| match k {
            "trang" => so_trong(v, 1, 10),
            "stt" => matches!(v, J::Rong) || so_trong(v, 0, TRAN_STT),
            "to" | "thua" => chu_toi(v, TRAN_O),
            _ => matches!(v, J::Ds(n) if n.len() <= 2 && n.iter().all(|c| matches!(c, J::Chu(s) if &**s == "to" || &**s == "thua"))),
        }))
    };
    du_khoa(t, &["dong", "nguon", "canh_bao", "so_trang"], |k, v| match k {
        "dong" => matches!(v, J::Ds(d) if d.len() <= TRAN_DONG && d.iter().all(dong)),
        "nguon" => matches!(v, J::Chu(s) if ["llm", "rapidocr", "ca_hai"].contains(&&**s)),
        "canh_bao" => matches!(v, J::Ds(d) if d.len() <= TRAN_CANH_BAO && d.iter().all(|c| chu_toi(c, TRAN_CAU))),
        _ => so_trong(v, 1, 10),
    })
}

/// Mã lỗi của tệp máy thợ báo (core/phieu_ke_thua.LoiPhieu).
const MA_LOI: [&str; 4] = ["anh_khong_hop_le", "anh_qua_lon", "qua_nhieu_trang", "khong_doc_duoc"];

/// `loi` của máy thợ: {ma, cau ≤ 300, trang_thai 413 | 415 | 422} → (mã, câu, mã HTTP).
fn loi_dung(l: &J) -> Option<(String, String, i64)> {
    let J::Tu(t) = l else { return None };
    let ok = du_khoa(t, &["ma", "cau", "trang_thai"], |k, v| match k {
        "ma" => matches!(v, J::Chu(s) if MA_LOI.contains(&&**s)),
        "cau" => matches!(v, J::Chu(s) if !s.trim().is_empty() && s.chars().count() <= TRAN_CAU),
        _ => matches!(v, J::So(413 | 415 | 422)),
    });
    let lay = |k: &str| t.iter().find(|(x, _)| &**x == k).map(|(_, v)| v);
    match (ok, lay("ma"), lay("cau"), lay("trang_thai")) {
        (true, Some(J::Chu(m)), Some(J::Chu(c)), Some(J::So(s))) => Some((m.to_string(), c.to_string(), *s)),
        _ => None,
    }
}

/// POST /api/v1/tho/viec/{id}/doc-phieu-xong {lan_nhan, ket_qua | loi} → việc (quyền quản trị; khóa thợ).
pub async fn xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t: Than = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let ket_qua = dict_tuy(&t, "ket_qua")?;
    let bao_loi = dict_tuy(&t, "loi")?;
    let bao_loi = match (&ket_qua, &bao_loi) {
        (Some(k), None) => {
            if !ket_qua_dung(k) {
                t.sai("ket_qua");
            }
            None
        }
        (None, Some(l)) => {
            let x = loi_dung(l);
            if x.is_none() {
                t.sai("loi");
            }
            x
        }
        _ => {
            t.sai("ket_qua");
            None
        }
    };
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    if v.loai != viec_tam::LOAI {
        return Err(super::nhap::sai("Việc này không phải việc đọc phiếu kê thửa.", "viec"));
    }
    let hanh_dong = if let Some((ma, cau, trang_thai)) = &bao_loi {
        sqlx::query("UPDATE viec SET trang_thai = 'loi', loi = $2, xong_luc = now(), han_thue = NULL, ket_qua = $3::jsonb WHERE id = $1")
            .bind(id)
            .bind(cau)
            .bind(json!({ "ma": ma, "trang_thai": trang_thai }).to_string())
            .execute(&mut *g.kn)
            .await?;
        "loi"
    } else {
        let kq = jsonb(ket_qua.as_ref().ok_or(Loi::Nhuong("thiếu ket_qua"))?)?;
        sqlx::query(concat!(
            "UPDATE viec SET trang_thai = 'xong', tien_do = 100, xong_luc = now(), han_thue = NULL, ket_qua = $2::jsonb, ",
            "nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END",
            " WHERE id = $1"
        ))
        .bind(id)
        .bind(kq)
        .execute(&mut *g.kn)
        .await?;
        "xong"
    };
    let v = phat_viec(g, id, "sua").await?;
    ghi_nhat_ky(g, hanh_dong, &v).await?;
    // tệp của việc rời thư mục tạm ngay (tệp còn việc đọc phiếu khác đang mở thì giữ; sót thì lượt quét của máy làm việc dọn)
    let tep: Vec<String> = match v.tham_so.as_deref().map(|r| bj::doc(r.get().as_bytes())).transpose()? {
        Some(J::Tu(ts)) => ts
            .into_iter()
            .find(|(k, _)| &**k == "tep")
            .and_then(|(_, x)| match x {
                J::Ds(d) => Some(
                    d.into_iter()
                        .filter_map(|s| if let J::Chu(s) = s { Some(s.to_string()) } else { None })
                        .collect(),
                ),
                _ => None,
            })
            .unwrap_or_default(),
        _ => Vec::new(),
    };
    if let Some(goc) = g.app.cau_hinh.kho_tep.clone().filter(|p| p.is_absolute())
        && !tep.is_empty()
    {
        let giu: HashSet<String> = sqlx::query_scalar(viec_tam::SQL_DANG_DUNG)
            .fetch_all(&mut *g.kn)
            .await?
            .into_iter()
            .collect();
        let _ = tokio::task::spawn_blocking(move || viec_tam::xoa(&goc, &tep, &giu)).await;
    }
    g.tra_lap(&lap, StatusCode::OK, &v).await
}

#[cfg(test)]
mod test {
    use super::*;

    fn j(s: &str) -> J {
        bj::doc(s.as_bytes()).unwrap()
    }

    #[test]
    fn dang_tep() {
        assert_eq!(dang(b"%PDF-1.4"), Some(true));
        assert_eq!(dang(&[0xFF, 0xD8, 0xFF, 0xE0]), Some(true));
        assert_eq!(dang(b"\x89PNG\r\n\x1a\nxx"), Some(true));
        assert_eq!(dang(b"RIFF\0\0\0\0WEBPVP8 "), Some(false));
        assert_eq!(dang(b"GIF89a"), None);
        assert_eq!(dang(b""), None);
    }

    #[test]
    fn kiem_ket_qua_va_loi() {
        let dung = r#"{"dong": [{"trang": 1, "stt": 2, "to": "12", "thua": "3a", "nghi": ["to"]}, {"trang": 2, "stt": null, "to": "", "thua": "4", "nghi": []}], "nguon": "ca_hai", "canh_bao": ["x"], "so_trang": 2}"#;
        assert!(ket_qua_dung(&j(dung)));
        // đúng trần (máy thợ kẹp tới đây): nhận
        let dong = format!(
            r#"{{"trang": 10, "stt": 9999, "to": "{}", "thua": "1", "nghi": []}}"#,
            "9".repeat(TRAN_O)
        );
        let bien = format!(
            r#"{{"dong": [{}], "nguon": "llm", "canh_bao": [{}], "so_trang": 10}}"#,
            vec![dong.as_str(); TRAN_DONG].join(", "),
            vec![format!("\"{}\"", "x".repeat(TRAN_CAU)); TRAN_CANH_BAO].join(", ")
        );
        assert!(ket_qua_dung(&j(&bien)));
        for sai in [
            r#"{"dong": [], "nguon": "khac", "canh_bao": [], "so_trang": 1}"#,
            r#"{"dong": [], "nguon": "llm", "canh_bao": [], "so_trang": 11}"#,
            r#"{"dong": [], "nguon": "llm", "canh_bao": [], "so_trang": 1, "them": 1}"#,
            r#"{"dong": [{"trang": 1, "stt": 2, "to": "12", "thua": "3", "nghi": ["x"]}], "nguon": "llm", "canh_bao": [], "so_trang": 1}"#,
            r#"{"dong": [{"trang": 1, "stt": 2, "to": "12", "thua": "3"}], "nguon": "llm", "canh_bao": [], "so_trang": 1}"#,
            r#"{"dong": [], "nguon": "llm", "so_trang": 1}"#,
        ] {
            assert!(!ket_qua_dung(&j(sai)), "{sai}");
        }
        assert_eq!(
            loi_dung(&j(r#"{"ma": "qua_nhieu_trang", "cau": "Mỗi lần…", "trang_thai": 422}"#)),
            Some(("qua_nhieu_trang".into(), "Mỗi lần…".into(), 422))
        );
        assert_eq!(loi_dung(&j(r#"{"ma": "khac", "cau": "x", "trang_thai": 422}"#)), None);
        assert_eq!(loi_dung(&j(r#"{"ma": "anh_qua_lon", "cau": "x", "trang_thai": 500}"#)), None);
        assert_eq!(loi_dung(&j(r#"{"ma": "anh_qua_lon", "cau": " ", "trang_thai": 413}"#)), None);
    }

    #[test]
    fn ghi_tam_dat_lai_gio() {
        let goc = std::env::temp_dir().join(format!("banin_doc_phieu_{}", std::process::id()));
        let sha = "ab".repeat(32);
        let p = viec_tam::duong(&goc, &sha).unwrap();
        ghi_tam(&[(p.clone(), b"x".to_vec())]).unwrap();
        assert_eq!(std::fs::read(&p).unwrap(), b"x");
        let cu = std::time::SystemTime::now() - std::time::Duration::from_secs(7200);
        std::fs::File::options().write(true).open(&p).unwrap().set_modified(cu).unwrap();
        ghi_tam(&[(p.clone(), b"x".to_vec())]).unwrap();
        assert!(std::fs::metadata(&p).unwrap().modified().unwrap() > cu + std::time::Duration::from_secs(3600));
        assert_eq!(std::fs::read_dir(p.parent().unwrap()).unwrap().count(), 1);
        let _ = std::fs::remove_dir_all(&goc);
    }
}
