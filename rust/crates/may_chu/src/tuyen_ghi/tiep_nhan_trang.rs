//! POST /api/v1/tiep-nhan/{id}/trang (routers/tiep_nhan.gui_trang → tiep_nhan.nhan_trang) bản Rust — GĐ C1b của *Đẩy xử lý ảnh / PDF / OCR
//! sang máy thợ* (docs/ke-hoach-rust.md GĐ5). **Cố ý khác bản Python**: không chuẩn hóa ảnh (xoay điểm ảnh theo EXIF, thu cạnh dài 2.500
//! px, JPEG q90) mà giữ dữ liệu nén gốc, chỉ bóc siêu dữ liệu ([`super::anh_goc`] — EXIF GPS không vào kho tệp); hướng EXIF thành cột
//! `xoay` của trang (như người kiểm bấm Xoay), rộng / cao là cỡ ảnh gốc; trang GCN chưa tự dò góc (như trang chưa nắn — người kiểm chỉnh
//! tay được). Mọi trang mới xếp việc `anh_trang` (tham_so.tep = [sha256 ảnh trong kho]) cho máy thợ: thu cạnh, góc GCN, thẻ GT, ảnh hiện
//! (GĐ C2). Hồ sơ dùng được ngay bằng byte gốc, không việc nào chờ máy thợ Rust: trang GT vẫn xếp `do_gt` cho máy làm việc của máy chủ
//! (TN.hen_gt), bìa đổi xếp `doc_bia` (TN.hen_doc_bia), kể cả việc so của TRUNG_TAM_ANH_SO (TN.hen_so).
//!
//! Lời nhắc (`canh_bao`): ít điểm ảnh / mờ / tối tính bằng Rust trên byte gốc — `anh::pil::do_anh` với ngưỡng của `may_chu.anh` (như
//! `banin_loi.anh_do_anh_tep` mà phần so nhãn của bản Python dùng, `python -m trung_tam.anh_so`). Câu / mã lỗi như bản Python: HEIC và quá
//! 60 triệu điểm ảnh (xét trên phần đầu tệp, trước khi giải nén) → 422 `anh_sai`.
//!
//! Chỉ chạy khi file công tắc có dòng `rust POST /api/v1/tiep-nhan/{id}/trang`; không dùng chế độ `so` (trả lời không trùng được bản
//! Python) — điều kiện bật ở docs/ke-hoach-rust.md GĐ5. Nhường Python (trước khi ghi tệp hay dòng nào) khi: chưa đặt kho tệp; form dạng lạ /
//! trường sai (FastAPI báo 400 / 422); ảnh quá 25 MB (413); không phải JPEG / PNG (câu lỗi nêu định dạng Pillow nhận ra); dạng ảnh bản Rust
//! không chắc (đoạn hỏng, hướng lật gương 2 / 4 / 5 / 7, hướng chỉ trong XMP, bộ giải của crate `image` không giải được hay ra cỡ khác
//! phần đầu tệp); trang GT mà chưa bật TRUNG_TAM_NEN_HANG_VIEC (bản Python dò thẻ bằng BackgroundTasks của nó); hồ sơ đã chuyển
//! (điện thoại gửi thêm trang → bản Python tự Thu hồi). Không Idempotency-Key (như bản Python — `op` chống trùng).

use axum::body::Bytes;
use hyper::StatusCode;
use serde::Serialize;
use serde_json::json;
use serde_json::value::RawValue;
use sqlx::Row;

use super::anh_goc::{self, DAU_JPEG, DAU_PNG};
use super::tiep_nhan::{Hs, danh_so, doc, hinh_bia, ho_so_sua, loi_409, loi_422, nhat_ky, phai_sua_duoc_viec, sau_doi_bia, sua_va_phat};
use super::viec::phat_viec;
use super::{Ghi, Rong, TraLoi, kho, nhieu_phan, tra, vi_pham_rang_buoc};
use crate::ban_web::bam_hex;
use crate::loi_api::{Kq, Loi};
use crate::tuyen::tiep_nhan::{json_mot, json_trang};

/// routers/tiep_nhan.ANH_TOI_DA
const ANH_TOI_DA: usize = 25 * 1024 * 1024;
/// scripts/config.py MAY_CHU_DIEM_ANH_TOI_DA
const DIEM_ANH_TOI_DA: u64 = 60_000_000;
/// may_chu.anh.DIEM_ANH_IT: dưới ngần này triệu điểm ảnh thì nhắc "ít điểm ảnh".
const DIEM_ANH_IT: [(&str, f64); 2] = [("GCN", 2.0), ("GT", 0.5)];
/// may_chu.anh.NGUONG_NET / NGUONG_TOI
const NGUONG_NET: f64 = 40.0;
const NGUONG_TOI: f64 = 110.0;
/// tiep_nhan.LOAI_VIEC_ANH / LOAI_VIEC_GT / LOAI_VIEC_BIA
const LOAI_ANH: &str = "anh_trang";
const LOAI_GT: &str = "do_gt";
const LOAI_BIA: &str = "doc_bia";
/// tiep_nhan.MUC_SO_MAC_DINH: `TRUNG_TAM_ANH_SO=1` bật các mục này.
const MUC_SO_MAC_DINH: [&str; 1] = ["gt"];

const CAU_HEIC: &str = "Ảnh HEIC của iPhone chưa đọc được — vào Cài đặt → Camera → Định dạng, chọn \"Tương thích nhất\" rồi chụp lại, \
                        hoặc chụp bằng nút Chụp trong trang";
const CAU_QUA_LON: &str =
    "Ảnh quá nhiều điểm ảnh (tối đa 60 triệu điểm) — chụp lại ở độ phân giải thấp hơn, hoặc chụp bằng nút Chụp trong trang";

/// Ảnh đã soi: byte cất vào kho (đã bóc siêu dữ liệu), cỡ gốc, độ xoay theo EXIF, lời nhắc.
struct Soi {
    du_lieu: Vec<u8>,
    rong: i32,
    cao: i32,
    xoay: i32,
    canh_bao: Vec<&'static str>,
}

fn loi_anh(cau: &str) -> Loi {
    loi_422("anh_sai", cau, Some("anh"))
}

/// may_chu.anh.nhan_anh: lời nhắc từ số đo (nét, sáng) và cỡ ảnh.
fn nhan_anh(net: f64, sang: f64, loai: &str, rong: u32, cao: u32) -> Vec<&'static str> {
    let it = DIEM_ANH_IT.iter().find(|(l, _)| *l == loai).map_or(0.0, |(_, x)| *x);
    let mut ra = vec![];
    if f64::from(rong) * f64::from(cao) < it * 1e6 {
        ra.push("ít điểm ảnh, đưa máy lại gần");
    }
    if net < NGUONG_NET {
        ra.push("ảnh mờ");
    }
    if sang < NGUONG_TOI {
        ra.push("ảnh tối");
    }
    ra
}

/// Soi byte gửi lên (chạy ở luồng chặn): Err(Api) là lỗi trả người chụp — tuyến trả SAU các kiểm của hồ sơ, như thứ tự bản Python;
/// Err(Nhuong) là nhường ngay.
fn soi_anh(b: &[u8], loai: &str) -> Kq<Soi> {
    if anh_goc::la_heic(b) {
        return Err(loi_anh(CAU_HEIC));
    }
    if !(b.starts_with(DAU_JPEG) || b.starts_with(DAU_PNG)) {
        return Err(Loi::Nhuong("không phải JPEG / PNG: câu lỗi nêu định dạng Pillow nhận ra"));
    }
    let boc = anh_goc::boc(b).ok_or(Loi::Nhuong("dạng ảnh bản Rust không chắc đọc như Pillow"))?;
    if u64::from(boc.rong) * u64::from(boc.cao) > DIEM_ANH_TOI_DA {
        return Err(loi_anh(CAU_QUA_LON));
    }
    let xoay = match boc.huong {
        3 => 180,
        6 => 90,
        8 => 270,
        2 | 4 | 5 | 7 => return Err(Loi::Nhuong("hướng EXIF lật gương: bản Python lật điểm ảnh")),
        _ => 0,
    };
    let m = anh::pil::mo_toi_da(b, DIEM_ANH_TOI_DA).map_err(|_| Loi::Nhuong("bộ giải ảnh của bản Rust không giải được"))?;
    let (w, h) = (boc.rong as usize, boc.cao as usize);
    if (m.w, m.h) != if xoay % 180 == 0 { (w, h) } else { (h, w) } {
        return Err(Loi::Nhuong("cỡ ảnh giải được khác phần đầu tệp"));
    }
    let (net, sang) = anh::pil::do_anh(&m);
    let co = |x: u32| i32::try_from(x).map_err(|_| Loi::Nhuong("cỡ ảnh"));
    Ok(Soi {
        canh_bao: nhan_anh(net, sang, loai, boc.rong, boc.cao),
        rong: co(boc.rong)?,
        cao: co(boc.cao)?,
        xoay,
        du_lieu: boc.du_lieu,
    })
}

/// Trường form của _TrangVao.
struct Vao {
    anh: Bytes,
    loai: &'static str,
    op: Option<String>,
    thay: Option<i64>,
    may_tinh: bool,
}

/// tai_len._kiem với _TrangVao: chữ rỗng coi như không gửi; dạng pydantic báo lỗi (hay đọc lỏng — "yes", " 1") → nhường.
fn doc_form(g: &Ghi<'_>) -> Kq<Vao> {
    const SAI: Loi = Loi::Nhuong("trường form sai: FastAPI báo 422");
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    let anh = nhieu_phan::mot(&cac, "anh")?.filter(|p| p.la_tep).ok_or(SAI)?;
    let chu = |ten: &str| -> Kq<Option<&str>> {
        match nhieu_phan::mot(&cac, ten)? {
            None => Ok(None),
            Some(p) if p.la_tep => Err(SAI),
            Some(p) => match std::str::from_utf8(p.du_lieu).map_err(|_| SAI)? {
                "" => Ok(None),
                s => Ok(Some(s)),
            },
        }
    };
    let loai = match chu("loai")? {
        Some("GCN") => "GCN",
        Some("GT") => "GT",
        _ => return Err(SAI),
    };
    let op = match chu("op")? {
        Some(s) if (8..=80).contains(&s.chars().count()) => Some(s.to_string()),
        Some(_) => return Err(SAI),
        None => None,
    };
    let thay = match chu("thay")? {
        Some(s) if s.len() <= 18 && s.strip_prefix('-').unwrap_or(s).bytes().all(|b| b.is_ascii_digit()) && s != "-" => {
            Some(s.parse().map_err(|_| SAI)?)
        }
        Some(_) => return Err(SAI),
        None => None,
    };
    let may_tinh = match chu("may_tinh")? {
        None | Some("false" | "0") => false,
        Some("true" | "1") => true,
        Some(_) => return Err(SAI),
    };
    if anh.du_lieu.len() > ANH_TOI_DA {
        return Err(Loi::Nhuong("ảnh quá 25 MB: bản Python trả 413"));
    }
    Ok(Vao {
        anh: Bytes::copy_from_slice(anh.du_lieu),
        loai,
        op,
        thay,
        may_tinh,
    })
}

/// TRUNG_TAM_NEN_HANG_VIEC=1 (viec.nen_qua_hang — đọc môi trường như bản Python).
fn nen_qua_hang() -> bool {
    std::env::var("TRUNG_TAM_NEN_HANG_VIEC").is_ok_and(|v| v.trim() == "1")
}

/// tiep_nhan.anh_so_bat(muc): TRUNG_TAM_ANH_SO là `1` (các mục mặc định) hay danh sách mục.
fn anh_so_bat(muc: &str) -> bool {
    let bien = std::env::var("TRUNG_TAM_ANH_SO").unwrap_or_default();
    let bat: Vec<&str> = bien.split(',').map(str::trim).collect();
    bat.contains(&muc) || (bat.contains(&"1") && MUC_SO_MAC_DINH.contains(&muc))
}

/// viec.tao(phien, None, …) của việc nền (người tạo trống) — đã có việc cùng `khoa_trung` đang mở ở địa bàn thì thôi (LoiApi da_co bị bỏ
/// qua như bản Python); thêm được thì phát sự kiện `them`.
async fn xep_viec(g: &mut Ghi<'_>, dia_ban_id: i64, loai: &str, tham_so: &str, khoa_trung: &str) -> Kq<()> {
    sqlx::query("SAVEPOINT viec_nen").execute(&mut *g.kn).await?;
    let ket = sqlx::query_scalar::<_, i64>(
        "INSERT INTO viec (dia_ban_id, loai, tham_so, khoa_trung, nguoi_tao_id) VALUES ($1, $2, $3::jsonb, $4, NULL) RETURNING id",
    )
    .bind(dia_ban_id)
    .bind(loai)
    .bind(tham_so)
    .bind(khoa_trung)
    .fetch_one(&mut *g.kn)
    .await;
    match ket {
        Ok(id) => {
            sqlx::query("RELEASE SAVEPOINT viec_nen").execute(&mut *g.kn).await?;
            phat_viec(g, id, "them").await?;
        }
        Err(e) if vi_pham_rang_buoc(&e) => {
            sqlx::query("ROLLBACK TO SAVEPOINT viec_nen").execute(&mut *g.kn).await?;
        }
        Err(e) => return Err(e.into()),
    }
    Ok(())
}

/// tiep_nhan.hen_so: việc `anh_trang` chế độ so cho máy thợ (`muc` gt / bia) với ảnh của trang `trang_id`.
async fn hen_so(g: &mut Ghi<'_>, h: &Hs, muc: &str, trang_id: i64) -> Kq<()> {
    let r = sqlx::query(
        "SELECT h.bia_rev, jsonb_build_object('so', true, 'muc', $2::text, 'ho_so_id', h.id, 'trang_id', t.id, 'tep', jsonb_build_array(f.sha256))
                || CASE WHEN $2 = 'bia' THEN jsonb_build_object('bia_rev', h.bia_rev, 'loai_trang', t.loai, 'goc', t.goc, 'xoay', t.xoay)
                        ELSE '{}'::jsonb END AS tham_so
           FROM tn_trang t JOIN tn_ho_so h ON h.id = t.ho_so_id JOIN tep f ON f.id = t.tep_id WHERE t.id = $1",
    )
    .bind(trang_id)
    .bind(muc)
    .fetch_one(&mut *g.kn)
    .await?;
    let tham_so: serde_json::Value = r.try_get::<sqlx::types::Json<serde_json::Value>, _>("tham_so")?.0;
    let bia_rev: i32 = r.try_get("bia_rev")?;
    let khoa = if muc == "bia" {
        format!("anh_so:{muc}:{trang_id}:{bia_rev}")
    } else {
        format!("anh_so:{muc}:{trang_id}")
    };
    xep_viec(g, h.dia_ban_id, LOAI_ANH, &tham_so.to_string(), &khoa).await
}

/// Các cột của tn_trang mà `json_trang` đọc.
macro_rules! cot_trang {
    () => {
        "id, loai, stt, rong, cao, xoay, goc, canh_bao"
    };
}

#[derive(Serialize)]
struct Ra {
    trang: Box<RawValue>,
    rev: i32,
    da_co: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    ho_so: Option<Box<RawValue>>,
}

async fn tra_ra(g: &mut Ghi<'_>, id: i64, trang: Box<RawValue>, da_co: bool, may_tinh: bool) -> Kq<TraLoi> {
    let rev: i32 = sqlx::query_scalar("SELECT phien_ban FROM tn_ho_so WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *g.kn)
        .await?;
    let ho_so = if may_tinh {
        Some(json_mot(g.kn, &g.ai, id, true).await?)
    } else {
        None
    };
    tra(StatusCode::OK, &Ra { trang, rev, da_co, ho_so })
}

/// Trang mang khóa `op` của hồ sơ: còn đó, hay đã bị bỏ (tiep_nhan_hoan_tac.trang_da_bo — dựng lại từ dòng xóa mới nhất của tn_lich_su).
async fn trang_theo_op(g: &mut Ghi<'_>, id: i64, op: &str) -> Kq<Option<Box<RawValue>>> {
    let con = sqlx::query(concat!("SELECT ", cot_trang!(), " FROM tn_trang WHERE ho_so_id = $1 AND op = $2"))
        .bind(id)
        .bind(op)
        .fetch_optional(&mut *g.kn)
        .await?;
    if let Some(r) = con {
        return json_trang(&r).map(Some);
    }
    let bo = sqlx::query(
        "SELECT (truoc->>'id')::bigint AS id, truoc->>'loai' AS loai, (truoc->>'stt')::int AS stt, (truoc->>'rong')::int AS rong,
                (truoc->>'cao')::int AS cao, (truoc->>'xoay')::int AS xoay, NULLIF(truoc->'goc', 'null'::jsonb) AS goc,
                NULLIF(truoc->'canh_bao', 'null'::jsonb) AS canh_bao
           FROM tn_lich_su WHERE ho_so_id = $1 AND bang = 'tn_trang' AND viec = 'xoa' AND truoc->>'op' = $2 ORDER BY id DESC LIMIT 1",
    )
    .bind(id)
    .bind(op)
    .fetch_optional(&mut *g.kn)
    .await?;
    bo.map(|r| json_trang(&r)).transpose()
}

/// tiep_nhan._mo_cho_dien_thoai: hồ sơ chưa chuyển nào cũng nhận và về Đang chụp; đã hủy → 409; đã chuyển → bản Python tự Thu hồi.
async fn mo_cho_dien_thoai(g: &mut Ghi<'_>, h: &Hs) -> Kq<()> {
    match h.trang_thai.as_str() {
        "huy" => Err(loi_409("khong_dang_chup", "Hồ sơ đã hủy — chụp hồ sơ mới.")),
        "da_chuyen" => Err(Loi::Nhuong("gửi trang cho hồ sơ đã chuyển: bản Python tự thu hồi")),
        "dang_chup" => Ok(()),
        _ => {
            sqlx::query("UPDATE tn_ho_so SET trang_thai = 'dang_chup' WHERE id = $1")
                .bind(h.id)
                .execute(&mut *g.kn)
                .await?;
            Ok(())
        }
    }
}

pub async fn gui_trang(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let goc_kho = g
        .app
        .cau_hinh
        .kho_tep
        .clone()
        .ok_or(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503"))?;
    // hồ sơ (404) + quyền sửa (403) TRƯỚC khi nhận ảnh (BM-11)
    ho_so_sua(g, id, false).await?;
    let vao = doc_form(g)?;
    if vao.loai == "GT" && !nen_qua_hang() {
        return Err(Loi::Nhuong(
            "trang GT, chưa bật TRUNG_TAM_NEN_HANG_VIEC: bản Python dò thẻ bằng BackgroundTasks",
        ));
    }
    // giải nén + đo trước khi khóa hồ sơ; lỗi của ảnh trả sau các kiểm của hồ sơ (như thứ tự bản Python)
    let (anh, loai) = (vao.anh.clone(), vao.loai);
    let soi = tokio::task::spawn_blocking(move || soi_anh(&anh, loai))
        .await
        .map_err(|_| Loi::Nhuong("luồng soi ảnh hỏng"))?;
    if let Err(Loi::Nhuong(vi)) = soi {
        return Err(Loi::Nhuong(vi));
    }
    let h = doc(g, id, true).await?;
    if let Some(op) = &vao.op
        && let Some(trang) = trang_theo_op(g, id, op).await?
    {
        return tra_ra(g, id, trang, true, vao.may_tinh).await; // gửi lại cùng op (mất phản hồi): không thêm
    }
    if vao.may_tinh {
        phai_sua_duoc_viec(&h, "thêm / thay trang")?;
    } else {
        mo_cho_dien_thoai(g, &h).await?;
    }
    let soi = soi?;
    let bia_truoc = hinh_bia(g, id).await?;
    let sha = bam_hex(&soi.du_lieu);
    let co = i64::try_from(soi.du_lieu.len()).map_err(|_| Loi::Nhuong("cỡ tệp"))?;
    // tiep_nhan.khoa_tep: giữ tới commit — việc Dọn ảnh cũ xóa cùng nội dung chờ
    sqlx::query("SELECT pg_advisory_xact_lock($1)")
        .bind(crate::viec_nen::khoa_chung::so(&["tep", &sha]))
        .execute(&mut *g.kn)
        .await?;
    kho::nhan(&goc_kho, &sha, Bytes::from(soi.du_lieu)).await?;
    sqlx::query("INSERT INTO tep (sha256, co) VALUES ($1, $2) ON CONFLICT (sha256) DO NOTHING")
        .bind(&sha)
        .bind(co)
        .execute(&mut *g.kn)
        .await?;
    let tep_id: i64 = sqlx::query_scalar("SELECT id FROM tep WHERE sha256 = $1")
        .bind(&sha)
        .fetch_one(&mut *g.kn)
        .await?;
    // `thay` (chụp lại): trang cũ của hồ sơ này bị bỏ, trang mới vào đúng chỗ nếu cùng loại
    let cu = match vao.thay {
        Some(t) if t != 0 => sqlx::query_as::<_, (String, i32)>("SELECT loai, stt FROM tn_trang WHERE id = $1 AND ho_so_id = $2")
            .bind(t)
            .bind(id)
            .fetch_optional(&mut *g.kn)
            .await?
            .map(|(l, s)| (t, l, s)),
        _ => None,
    };
    let stt = match &cu {
        Some((_, l, s)) if l == loai => *s,
        _ => {
            let lon: Option<i32> = sqlx::query_scalar("SELECT max(stt) FROM tn_trang WHERE ho_so_id = $1 AND loai = $2")
                .bind(id)
                .bind(loai)
                .fetch_one(&mut *g.kn)
                .await?;
            lon.unwrap_or(0) + 1
        }
    };
    if let Some((t, loai_cu, _)) = &cu {
        sqlx::query("DELETE FROM tn_trang WHERE id = $1")
            .bind(t)
            .execute(&mut *g.kn)
            .await?;
        if loai_cu != loai {
            danh_so(g, id, loai_cu).await?;
        }
    }
    let trang_id: i64 = sqlx::query_scalar(
        // goc JSON null như TnTrang(goc=None) của bản Python (cột JSONB của SQLAlchemy: None → 'null')
        "INSERT INTO tn_trang (ho_so_id, loai, stt, tep_id, rong, cao, xoay, canh_bao, op, goc)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'null'::jsonb) RETURNING id",
    )
    .bind(id)
    .bind(loai)
    .bind(stt)
    .bind(tep_id)
    .bind(soi.rong)
    .bind(soi.cao)
    .bind(soi.xoay)
    .bind(sqlx::types::Json(&soi.canh_bao))
    .bind(&vao.op)
    .fetch_one(&mut *g.kn)
    .await?;
    let doi_bia = sau_doi_bia(g, id, &bia_truoc).await?;
    let mut sau = json!({ "trang": trang_id, "loai": loai, "stt": stt, "thay": vao.thay });
    if vao.may_tinh {
        sau["may_tinh"] = json!(true);
    }
    nhat_ky(g, &h, "them_trang", None::<Rong>, Some(sau)).await?;
    sua_va_phat(g, id, "sua").await?;
    // routers/tiep_nhan._gui_trang sau nhan_trang: dò thẻ GT, đọc lại mã bìa — rồi việc ảnh của máy thợ
    if loai == "GT" {
        let ts = json!({ "ho_so_id": id, "trang_id": trang_id }).to_string();
        xep_viec(g, h.dia_ban_id, LOAI_GT, &ts, &format!("do_gt:{trang_id}")).await?;
        if anh_so_bat("gt") {
            hen_so(g, &h, "gt", trang_id).await?;
        }
    }
    if doi_bia {
        hen_doc_bia(g, &h).await?;
    }
    let ts = json!({ "ho_so_id": id, "trang_id": trang_id, "tep": [sha] }).to_string();
    xep_viec(g, h.dia_ban_id, LOAI_ANH, &ts, &format!("anh_trang:{trang_id}")).await?;
    let r = sqlx::query(concat!("SELECT ", cot_trang!(), " FROM tn_trang WHERE id = $1"))
        .bind(trang_id)
        .fetch_one(&mut *g.kn)
        .await?;
    tra_ra(g, id, json_trang(&r)?, false, vao.may_tinh).await
}

/// routers/tiep_nhan._hen_doc_bia → tiep_nhan.can_doc_bia + hen_doc_bia: có bìa, hồ sơ chưa chuyển, mã chưa do người / điện thoại đặt →
/// việc `doc_bia` (mỗi hồ sơ một việc mở), kèm việc so mục bìa khi bật.
async fn hen_doc_bia(g: &mut Ghi<'_>, h: &Hs) -> Kq<()> {
    let bia: Option<i64> = sqlx::query_scalar(
        "SELECT (SELECT id FROM tn_trang WHERE ho_so_id = h.id AND loai = 'GCN' ORDER BY stt, id LIMIT 1) FROM tn_ho_so h
          WHERE h.id = $1 AND h.trang_thai IN ('dang_chup', 'cho_chuyen') AND h.ma_nguon NOT IN ('dien_thoai', 'tay')",
    )
    .bind(h.id)
    .fetch_optional(&mut *g.kn)
    .await?
    .flatten();
    let Some(bia) = bia else { return Ok(()) };
    let ts = json!({ "ho_so_id": h.id }).to_string();
    xep_viec(g, h.dia_ban_id, LOAI_BIA, &ts, &format!("doc_bia:{}", h.id)).await?;
    if anh_so_bat("bia") {
        hen_so(g, h, "bia", bia).await?;
    }
    Ok(())
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn nhan_nhu_ban_python() {
        assert_eq!(nhan_anh(300.0, 200.0, "GCN", 4000, 3000), Vec::<&str>::new());
        assert_eq!(
            nhan_anh(39.9, 109.9, "GCN", 1999, 1000),
            ["ít điểm ảnh, đưa máy lại gần", "ảnh mờ", "ảnh tối"]
        );
        assert_eq!(nhan_anh(40.0, 110.0, "GT", 1000, 500), Vec::<&str>::new());
        assert_eq!(nhan_anh(40.0, 110.0, "GT", 999, 500), ["ít điểm ảnh, đưa máy lại gần"]);
    }

    #[test]
    fn soi_heic_qua_lon_va_nhuong() {
        let heic = b"\0\0\0\x18ftypheic\0\0\0\0rac";
        assert!(matches!(soi_anh(heic, "GCN"), Err(Loi::Api { status, .. }) if status == StatusCode::UNPROCESSABLE_ENTITY));
        // JPEG khai 10.000 × 7.000 điểm (dữ liệu nén giả): từ chối trước khi giải nén
        let mut v = vec![0xff, 0xd8, 0xff, 0xc0, 0, 17, 8];
        v.extend_from_slice(&7000u16.to_be_bytes());
        v.extend_from_slice(&10000u16.to_be_bytes());
        v.extend_from_slice(&[3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0]);
        v.extend_from_slice(&[0xff, 0xda, 0, 8, 1, 1, 0, 0, 0x3f, 0, 1, 2, 0xff, 0xd9]);
        match soi_anh(&v, "GT") {
            Err(Loi::Api { than, .. }) => assert_eq!(than["loi"], CAU_QUA_LON),
            _ => panic!("phải từ chối"),
        }
        assert!(matches!(soi_anh(b"GIF89a....", "GCN"), Err(Loi::Nhuong(_))));
        assert!(matches!(soi_anh(b"\xff\xd8\xff\xe0rac", "GCN"), Err(Loi::Nhuong(_))));
    }
}
