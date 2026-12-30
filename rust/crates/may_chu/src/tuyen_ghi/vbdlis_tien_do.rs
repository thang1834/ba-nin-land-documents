//! routers/dia_ban.py — tiến độ VBDLIS theo TB (Giai đoạn 4 phần server, 20/12/2026; CSV đối chiếu #1080):
//!
//! - `POST /api/v1/dia-ban/{id}/vbdlis/tien-do` (quyền sửa): `{dot, ban_ghi: [{tb, so_bien_nhan?, trang_thai, gio_*?,
//!   cap_nhat_luc}]}`, tối đa 500 TB/lần, chỉ ghi đè bản cũ khi `cap_nhat_luc` mới hơn (TB trùng trong cùng lượt: bản mới
//!   nhất thắng), lượt có TB được ghi thì ghi nhật ký kiểm toán `day_len`/`vbdlis_tien_do` cùng giao dịch — chỉ mã đợt +
//!   số TB ghi/bỏ qua. Không Idempotency-Key, không sự kiện — như bản Python.
//! - `GET …/vbdlis/tien-do?dot=…&trang_thai=…` (quyền xem): danh sách TB xếp theo số TB + đếm theo trạng thái của cả đợt.
//! - `GET …/vbdlis/tien-do/xuat?dot=…&trang_thai=…` (quyền xem): CSV đúng cột trắng của bản Python (UTF-8 BOM + CRLF, ô
//!   nguy hiểm công thức được trung hòa như `vbdlis_xuat_du_lieu.viet_csv`), tên file kèm ngày/giờ Việt Nam (#1041).
//!
//! Cả hai mô hình thân đều `extra='forbid'`: trường lạ (tên, CCCD, địa chỉ, `ly_do_tam_hoan`, `can_xem`…) → 422 đúng loc
//! lồng của pydantic (`ban_ghi.0.ho_ten`), không ghi gì; bảng `vbdlis_tien_do` không có cột dữ liệu cá nhân nào. Giờ phải
//! kèm múi giờ; dạng giờ bản Rust không chắc đọc trùng pydantic (epoch, lệch múi không dấu hai chấm, phần giây lẻ quá 6
//! chữ số…) thì nhường Python như mọi tuyến ghi. Ba tuyến chỉ bật bằng dòng đích danh trong file công tắc
//! (`CHI_DICH_DANH`): `rust ghi *` / `so *` của production không tự bật — Walter chốt bật riêng sau khi đo parity.

use hyper::StatusCode;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::than::{CHU_TU_DO, Chu, Than, mau};
use super::{Ghi, NhatKy, Rong, TraLoi, tra, tra_tep};
use crate::csdl::gio_hay_trong;
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;
use crate::sql_gio_vn;
use crate::tuyen::TruyVan;
use crate::xac_thuc::{dia_ban_duoc_sua, dia_ban_duoc_xem};

mau!(MAU_DOT, r"^[A-Za-z0-9._-]{1,64}$");
mau!(MAU_TB, r"^\d{1,12}$");
mau!(MAU_SO_BIEN_NHAN, r"^[A-Za-z0-9._-]{1,64}$");

const CHU_DOT: Chu = Chu {
    mau: Some(&MAU_DOT),
    ..CHU_TU_DO
};
const CHU_TB: Chu = Chu {
    mau: Some(&MAU_TB),
    ..CHU_TU_DO
};
const CHU_SO_BIEN_NHAN: Chu = Chu {
    mau: Some(&MAU_SO_BIEN_NHAN),
    ..CHU_TU_DO
};
/// mo_hinh.TRANG_THAI_VBDLIS_TIEN_DO — thứ tự khóa `dem` của GET.
const TRANG_THAI: [&str; 4] = ["chua", "tn", "xong", "hoan"];
const TRUONG_LO: [&str; 2] = ["dot", "ban_ghi"];
const TRUONG_BAN_GHI: [&str; 8] = [
    "tb",
    "so_bien_nhan",
    "trang_thai",
    "gio_tiep_nhan",
    "gio_nhap_don",
    "gio_chuyen_ld",
    "gio_tra",
    "cap_nhat_luc",
];
/// VbdlisTienDoLo.ban_ghi: Field(min_length=1, max_length=500).
const BAN_GHI_TOI_DA: usize = 500;

// ------------------------------------------------------------------------------------------------------------ đẩy tiến độ
struct BanGhiVao {
    tb: String,
    so_bien_nhan: Option<String>,
    trang_thai: &'static str,
    gio: [Option<String>; 4],
    cap_nhat_luc: String,
    /// `cap_nhat_luc` dạng micro giây epoch — so bản mới/cũ trong cùng lượt như datetime của Python.
    cap_micros: i64,
}

/// Giờ của một trường: đọc được, sai hẳn (422 của trường), hay dạng bản Rust không chắc trùng pydantic (nhường).
enum GioDoc {
    Gt(String, i64),
    Sai,
    Nhuong,
}

fn doc_gio(s: &str) -> GioDoc {
    // phần giây lẻ quá 6 chữ số: pydantic cắt xuống micro giây, PostgreSQL làm tròn — lệch ở biên so mới/cũ, nhường
    if let Some((_, le)) = s.split_once('.')
        && le.bytes().take_while(u8::is_ascii_digit).count() > 6
    {
        return GioDoc::Nhuong;
    }
    if let Ok(dt) = chrono::DateTime::parse_from_rfc3339(s) {
        // giây 60 (giây nhuận): chrono đọc được, datetime của Python thì không — 422 của trường
        if s.get(17..19).is_some_and(|giay| giay.parse::<u32>().is_ok_and(|g| g > 59)) {
            return GioDoc::Sai;
        }
        return GioDoc::Gt(s.to_string(), dt.timestamp_micros());
    }
    // dạng chuẩn mà pydantic chắc chắn báo lỗi của trường: giờ thiếu múi giờ (validator _phai_co_mui_gio), chỉ có ngày,
    // hay ngày/giờ không tồn tại kèm múi giờ viết chuẩn. Dạng còn lại (epoch, +0700…) nhường; khoảng trắng thay T chrono đọc được ở nhánh trên, cùng thời điểm với pydantic/PostgreSQL.
    let b = s.as_bytes();
    let so = |tu: usize, dai: usize| b.get(tu..tu + dai).is_some_and(|x| x.iter().all(u8::is_ascii_digit));
    let ngay = so(0, 4) && b.get(4) == Some(&b'-') && so(5, 2) && b.get(7) == Some(&b'-') && so(8, 2);
    if ngay && s.len() == 10 {
        return GioDoc::Sai;
    }
    let gio = ngay
        && matches!(b.get(10), Some(b'T' | b' '))
        && so(11, 2)
        && b.get(13) == Some(&b':')
        && so(14, 2)
        && (s.len() == 16 || (b.get(16) == Some(&b':') && so(17, 2)));
    if gio {
        let con = &s[if s.len() == 16 { 16 } else { 19 }..];
        let con = con
            .strip_prefix('.')
            .map_or(con, |le| le.trim_start_matches(|c: char| c.is_ascii_digit()));
        if con.is_empty() {
            return GioDoc::Sai; // thiếu múi giờ
        }
        let mui_chuan = con == "Z"
            || (con.len() == 6
                && matches!(con.as_bytes().first(), Some(b'+' | b'-'))
                && con.as_bytes().get(3) == Some(&b':')
                && con[1..3].bytes().all(|c| c.is_ascii_digit())
                && con[4..6].bytes().all(|c| c.is_ascii_digit()));
        if mui_chuan && b.get(10) == Some(&b'T') {
            return GioDoc::Sai; // dạng chuẩn mà chrono không đọc được: ngày/giờ/múi không tồn tại
        }
    }
    GioDoc::Nhuong
}

/// Một trường giờ của bản ghi con: thiếu/null → None (trường tùy chọn) hay lỗi (bắt buộc); không phải chữ → nhường
/// (pydantic còn đọc epoch dạng số); chữ sai hẳn → lỗi của trường.
fn truong_gio(con: &mut Than, ten: &'static str, bat_buoc: bool) -> Option<(String, i64)> {
    let Some(v) = con.tho_gt(ten) else {
        if bat_buoc {
            con.sai(ten);
        }
        return None;
    };
    let tho = v.get().trim();
    if tho == "null" {
        if bat_buoc {
            con.sai(ten);
        }
        return None;
    }
    if !tho.starts_with('"') {
        con.nhuong_vi("giờ không phải chữ: pydantic tự đổi kiểu");
        return None;
    }
    let Ok(s) = serde_json::from_str::<String>(tho) else {
        con.nhuong_vi("chữ giờ có surrogate lẻ");
        return None;
    };
    match doc_gio(&s) {
        GioDoc::Gt(chu, micros) => Some((chu, micros)),
        GioDoc::Sai => {
            con.sai(ten);
            None
        }
        GioDoc::Nhuong => {
            con.nhuong_vi("dạng giờ bản Rust không chắc đọc trùng pydantic");
            None
        }
    }
}

/// Thân POST như VbdlisTienDoLo (extra='forbid' cả hai tầng): lỗi ghi vào `t` đúng thứ tự pydantic — trường theo thứ tự
/// khai, trường lạ sau trường đã khai theo thứ tự gửi lên. Gọi `t.xong()` sau.
fn doc_lo(t: &mut Than) -> (String, Vec<BanGhiVao>) {
    let dot = t.chu("dot", &CHU_DOT);
    let dot = t.bat_buoc("dot", dot);
    let mut ds: Vec<BanGhiVao> = Vec::new();
    match t.tho_gt("ban_ghi") {
        Some(v) if v.get().trim_start().starts_with('[') => {
            let phan_tu: Vec<Box<RawValue>> = serde_json::from_str(v.get()).unwrap_or_default();
            for (i, raw) in phan_tu.iter().enumerate() {
                if !raw.get().trim_start().starts_with('{') {
                    t.sai_dong(format!("ban_ghi.{i}"));
                    continue;
                }
                let Some(mut con) = Than::tu_chu(raw.get()) else {
                    t.nhuong_vi("bản ghi đọc không được");
                    continue;
                };
                let tb = con.chu("tb", &CHU_TB);
                let tb = con.bat_buoc("tb", tb);
                let so_bien_nhan = con.chu("so_bien_nhan", &CHU_SO_BIEN_NHAN);
                let so_bien_nhan = Than::hay_rong(so_bien_nhan).flatten();
                let trang_thai = con.chon("trang_thai", &TRANG_THAI);
                let trang_thai = con.bat_buoc("trang_thai", trang_thai);
                let gio = [
                    truong_gio(&mut con, "gio_tiep_nhan", false).map(|(s, _)| s),
                    truong_gio(&mut con, "gio_nhap_don", false).map(|(s, _)| s),
                    truong_gio(&mut con, "gio_chuyen_ld", false).map(|(s, _)| s),
                    truong_gio(&mut con, "gio_tra", false).map(|(s, _)| s),
                ];
                let (cap_nhat_luc, cap_micros) = truong_gio(&mut con, "cap_nhat_luc", true).unwrap_or_default();
                let la: Vec<String> = con.khoa().filter(|k| !TRUONG_BAN_GHI.contains(k)).map(str::to_string).collect();
                for k in la {
                    con.sai_dong(k);
                }
                t.nhan_con_tien_to(con, &format!("ban_ghi.{i}"));
                ds.push(BanGhiVao {
                    tb,
                    so_bien_nhan,
                    trang_thai,
                    gio,
                    cap_nhat_luc,
                    cap_micros,
                });
            }
            if phan_tu.is_empty() || phan_tu.len() > BAN_GHI_TOI_DA {
                t.sai("ban_ghi");
            }
        }
        _ => t.sai("ban_ghi"),
    }
    let la: Vec<String> = t.khoa().filter(|k| !TRUONG_LO.contains(k)).map(str::to_string).collect();
    for k in la {
        t.sai_dong(k);
    }
    (dot, ds)
}

/// POST /api/v1/dia-ban/{id}/vbdlis/tien-do — quyền sửa; chỉ đè bản mới hơn; nhật ký khi có ghi.
pub async fn day_tien_do(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let mut t = g.than()?;
    let (dot, ds) = doc_lo(&mut t);
    t.xong()?;
    dia_ban_duoc_sua(&mut *g.kn, &g.ai, id).await?;
    // TB trùng trong cùng lượt: bản mới nhất thắng, chỗ của lần đầu (dict của Python); bằng nhau thì bản đầu giữ
    let mut moi_nhat: Vec<BanGhiVao> = Vec::with_capacity(ds.len());
    for b in ds {
        match moi_nhat.iter_mut().find(|x| x.tb == b.tb) {
            Some(x) if b.cap_micros > x.cap_micros => *x = b,
            Some(_) => {}
            None => moi_nhat.push(b),
        }
    }
    let (mut ghi, mut bo_qua) = (0i64, 0i64);
    for b in &moi_nhat {
        // ghi đè nguyên tử chỉ khi mới hơn bản đang giữ: đẩy lại cùng file / file cũ hơn không trùng, không kéo lùi.
        // `nguon` chỉ đặt lúc thêm ('extension'), sửa thì giữ nguyên như bản Python (setattr từng trường của mô hình).
        let da_ghi: Option<String> = sqlx::query_scalar(
            "INSERT INTO vbdlis_tien_do (dia_ban_id, dot, tb, so_bien_nhan, trang_thai,
                    gio_tiep_nhan, gio_nhap_don, gio_chuyen_ld, gio_tra, cap_nhat_luc, nguon)
             VALUES ($1, $2, $3, $4, $5, $6::timestamptz, $7::timestamptz, $8::timestamptz, $9::timestamptz,
                     $10::timestamptz, 'extension')
             ON CONFLICT (dia_ban_id, dot, tb) DO UPDATE SET
                    so_bien_nhan = EXCLUDED.so_bien_nhan, trang_thai = EXCLUDED.trang_thai,
                    gio_tiep_nhan = EXCLUDED.gio_tiep_nhan, gio_nhap_don = EXCLUDED.gio_nhap_don,
                    gio_chuyen_ld = EXCLUDED.gio_chuyen_ld, gio_tra = EXCLUDED.gio_tra,
                    cap_nhat_luc = EXCLUDED.cap_nhat_luc
              WHERE vbdlis_tien_do.cap_nhat_luc < EXCLUDED.cap_nhat_luc
             RETURNING tb",
        )
        .bind(id)
        .bind(&dot)
        .bind(&b.tb)
        .bind(&b.so_bien_nhan)
        .bind(b.trang_thai)
        .bind(&b.gio[0])
        .bind(&b.gio[1])
        .bind(&b.gio[2])
        .bind(&b.gio[3])
        .bind(&b.cap_nhat_luc)
        .fetch_optional(&mut *g.kn)
        .await?;
        if da_ghi.is_some() {
            ghi += 1;
        } else {
            bo_qua += 1;
        }
    }
    if ghi > 0 {
        #[derive(Serialize)]
        struct Sau<'a> {
            dot: &'a str,
            ghi: i64,
            bo_qua: i64,
        }
        g.nhat_ky(NhatKy {
            hanh_dong: "day_len",
            doi_tuong: "vbdlis_tien_do",
            doi_tuong_id: Some(dot.clone()),
            truoc: None::<Rong>,
            sau: Some(Sau { dot: &dot, ghi, bo_qua }),
            dia_ban_id: Some(id),
        })
        .await?;
    }
    #[derive(Serialize)]
    struct Ra {
        ok: bool,
        dia_ban_id: i64,
        dot: String,
        ghi: i64,
        bo_qua: i64,
    }
    tra(
        StatusCode::OK,
        &Ra {
            ok: true,
            dia_ban_id: id,
            dot,
            ghi,
            bo_qua,
        },
    )
}

// ------------------------------------------------------------------------------------------------------------ xem / xuất
/// dia_ban._progress_payload — đúng thứ tự khóa của bản Python.
#[derive(Serialize)]
struct BanGhiRa {
    tb: String,
    so_bien_nhan: Option<String>,
    trang_thai: String,
    gio_tiep_nhan: Option<String>,
    gio_nhap_don: Option<String>,
    gio_chuyen_ld: Option<String>,
    gio_tra: Option<String>,
    cap_nhat_luc: Option<String>,
    nguon: String,
}

fn ra_ban_ghi(r: &PgRow) -> Kq<BanGhiRa> {
    Ok(BanGhiRa {
        tb: r.try_get("tb")?,
        so_bien_nhan: r.try_get("so_bien_nhan")?,
        trang_thai: r.try_get("trang_thai")?,
        gio_tiep_nhan: gio_hay_trong(r, "gio_tiep_nhan")?,
        gio_nhap_don: gio_hay_trong(r, "gio_nhap_don")?,
        gio_chuyen_ld: gio_hay_trong(r, "gio_chuyen_ld")?,
        gio_tra: gio_hay_trong(r, "gio_tra")?,
        cap_nhat_luc: gio_hay_trong(r, "cap_nhat_luc")?,
        nguon: r.try_get("nguon")?,
    })
}

/// dia_ban._vbdlis_progress_rows: xếp theo số TB, không theo chữ ('10' sau '2') — JSON và CSV cùng thứ tự. TB bẩn trong
/// CSDL (không phải số) làm câu SQL lỗi → nhường Python (bản Python int(tb) cũng lỗi ở đó).
async fn hang_tien_do(g: &mut Ghi<'_>, id: i64, dot: &str, trang_thai: Option<&str>) -> Kq<Vec<BanGhiRa>> {
    let sql = concat!(
        "SELECT tb, so_bien_nhan, trang_thai, ",
        sql_gio!("gio_tiep_nhan"),
        " AS gio_tiep_nhan, ",
        sql_gio!("gio_nhap_don"),
        " AS gio_nhap_don, ",
        sql_gio!("gio_chuyen_ld"),
        " AS gio_chuyen_ld, ",
        sql_gio!("gio_tra"),
        " AS gio_tra, ",
        sql_gio!("cap_nhat_luc"),
        " AS cap_nhat_luc, nguon
           FROM vbdlis_tien_do
          WHERE dia_ban_id = $1 AND dot = $2 AND ($3::text IS NULL OR trang_thai = $3)
          ORDER BY tb::bigint, tb"
    );
    sqlx::query(sql)
        .bind(id)
        .bind(dot)
        .bind(trang_thai)
        .fetch_all(&mut *g.kn)
        .await?
        .iter()
        .map(ra_ban_ghi)
        .collect()
}

/// Tham số `dot` / `trang_thai` của hai tuyến GET: thiếu/sai → 422 đúng trường (kiểm trước 404/403 như FastAPI);
/// tham số lặp → nhường Python (TruyVan). `mau_dot`: tuyến xuất giữ khuôn mã đợt của POST, tuyến xem nhận mọi chữ.
fn tham_so(g: &Ghi<'_>, mau_dot: bool) -> Kq<(String, Option<&'static str>)> {
    let tv = TruyVan::cua(g.dau);
    let mut t = Than::rong();
    let dot = match tv.chu("dot")? {
        Some(d) if !mau_dot || hop_ma_dot(d) => d.to_string(),
        _ => {
            t.sai("dot");
            String::new()
        }
    };
    let trang_thai = match tv.chu("trang_thai")? {
        None => None,
        Some(tt) => match TRANG_THAI.iter().find(|x| **x == tt) {
            Some(tt) => Some(*tt),
            None => {
                t.sai("trang_thai");
                None
            }
        },
    };
    t.xong()?;
    Ok((dot, trang_thai))
}

/// Mẫu `^[A-Za-z0-9._-]{1,64}$` của mã đợt / số biên nhận (đếm ký tự như pydantic; ký tự ngoài ASCII đều trượt).
fn hop_ma_dot(s: &str) -> bool {
    (1..=64).contains(&s.chars().count()) && s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'-'))
}

/// GET /api/v1/dia-ban/{id}/vbdlis/tien-do — quyền xem; đếm của cả đợt, không theo bộ lọc trạng thái.
pub async fn xem_tien_do(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let (dot, trang_thai) = tham_so(g, false)?;
    dia_ban_duoc_xem(&mut *g.kn, &g.ai, id).await?;
    #[derive(Serialize, Default)]
    struct Dem {
        chua: i64,
        tn: i64,
        xong: i64,
        hoan: i64,
    }
    let mut dem = Dem::default();
    for r in sqlx::query("SELECT trang_thai, count(*) AS n FROM vbdlis_tien_do WHERE dia_ban_id = $1 AND dot = $2 GROUP BY trang_thai")
        .bind(id)
        .bind(&dot)
        .fetch_all(&mut *g.kn)
        .await?
    {
        let n: i64 = r.try_get("n")?;
        match r.try_get::<String, _>("trang_thai")?.as_str() {
            "chua" => dem.chua = n,
            "tn" => dem.tn = n,
            "xong" => dem.xong = n,
            "hoan" => dem.hoan = n,
            _ => return Err(Loi::Nhuong("trang_thai trong CSDL lạ")),
        }
    }
    #[derive(Serialize)]
    struct Ra {
        dia_ban_id: i64,
        dot: String,
        dem: Dem,
        ban_ghi: Vec<BanGhiRa>,
    }
    let ban_ghi = hang_tien_do(g, id, &dot, trang_thai).await?;
    tra(
        StatusCode::OK,
        &Ra {
            dia_ban_id: id,
            dot,
            dem,
            ban_ghi,
        },
    )
}

/// Cột trắng của CSV đối chiếu (dia_ban.VBDLIS_PROGRESS_CSV_COLUMNS): tuyệt đối không tên/CCCD/địa chỉ/ly_do_tam_hoan/can_xem.
const COT_CSV: [&str; 11] = [
    "dia_ban_id",
    "dot",
    "tb",
    "so_bien_nhan",
    "trang_thai",
    "gio_tiep_nhan",
    "gio_nhap_don",
    "gio_chuyen_ld",
    "gio_tra",
    "cap_nhat_luc",
    "nguon",
];

/// vbdlis_xuat_du_lieu.trung_hoa_o_csv: ô bắt đầu (sau khoảng trắng/tab/xuống dòng đầu) bằng `= + - @` → thêm tiền tố
/// `'` để Excel đọc là chữ; số âm hợp lệ (`-5`, `-1,5`) giữ nguyên.
fn trung_hoa_o(o: &str) -> String {
    let cat = o.trim_start_matches([' ', '\t', '\r', '\n']);
    let so_am = cat.strip_prefix('-').is_some_and(|con| {
        let (nguyen, le) = match con.split_once(['.', ',']) {
            Some((a, b)) => (a, Some(b)),
            None => (con, None),
        };
        !nguyen.is_empty()
            && nguyen.bytes().all(|b| b.is_ascii_digit())
            && le.is_none_or(|b| !b.is_empty() && b.bytes().all(|c| c.is_ascii_digit()))
    });
    if cat.starts_with(['=', '+', '-', '@']) && !so_am {
        format!("'{o}")
    } else {
        o.to_string()
    }
}

/// Một ô như csv.writer (QUOTE_MINIMAL, lineterminator CRLF): quote khi chứa dấu phẩy, nháy hay CR/LF; nháy nhân đôi.
fn o_csv(o: &str, ra: &mut String) {
    let o = trung_hoa_o(o);
    if o.contains([',', '"', '\r', '\n']) {
        ra.push('"');
        ra.push_str(&o.replace('"', "\"\""));
        ra.push('"');
    } else {
        ra.push_str(&o);
    }
}

/// vbdlis_xuat_du_lieu.viet_csv cho hàng tiến độ: UTF-8 BOM, CRLF, ô thiếu là ô trống (không 'None').
fn viet_csv(id: i64, dot: &str, hang: &[BanGhiRa]) -> Vec<u8> {
    let mut s = String::from("\u{feff}");
    let mut dong = |o: &[String]| {
        for (i, x) in o.iter().enumerate() {
            if i > 0 {
                s.push(',');
            }
            o_csv(x, &mut s);
        }
        s.push_str("\r\n");
    };
    dong(&COT_CSV.map(str::to_string));
    for r in hang {
        let trong = |v: &Option<String>| v.clone().unwrap_or_default();
        dong(&[
            id.to_string(),
            dot.to_string(),
            r.tb.clone(),
            trong(&r.so_bien_nhan),
            r.trang_thai.clone(),
            trong(&r.gio_tiep_nhan),
            trong(&r.gio_nhap_don),
            trong(&r.gio_chuyen_ld),
            trong(&r.gio_tra),
            trong(&r.cap_nhat_luc),
            r.nguon.clone(),
        ]);
    }
    s.into_bytes()
}

/// GET /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat — CSV đối chiếu, quyền xem như GET tien-do.
pub async fn xuat_csv(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let id = g.id()?;
    let (dot, trang_thai) = tham_so(g, true)?;
    dia_ban_duoc_xem(&mut *g.kn, &g.ai, id).await?;
    let hang = hang_tien_do(g, id, &dot, trang_thai).await?;
    // tên file theo giờ Việt Nam (đồng hồ CSDL, cùng máy với bản Python): vbdlis-tien-do-<đợt>[-<trạng thái>]_<ngày>_<HHmm>.csv
    let luc: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD_HH24MI")))
        .fetch_one(&mut *g.kn)
        .await?;
    let ten = format!(
        "vbdlis-tien-do-{dot}{}_{luc}.csv",
        trang_thai.map_or(String::new(), |tt| format!("-{tt}"))
    );
    Ok(tra_tep(
        vec![
            ("content-type", "text/csv; charset=utf-8".to_string()),
            ("content-disposition", crate::tep::dau_ten_file(&ten, "attachment")),  // RFC 5987 filename* (#1033), khớp bản Python
            ("cache-control", "private, no-store".to_string()),
        ],
        viet_csv(id, &dot, &hang),
    ))
}

#[cfg(test)]
mod test {
    use hyper::Request;

    use super::*;

    fn doc(than: &str) -> Kq<(String, Vec<BanGhiVao>)> {
        let dau = Request::post("/")
            .header("content-type", "application/json")
            .body(())
            .unwrap()
            .into_parts()
            .0;
        let mut t = Than::doc(&dau, than.as_bytes())?;
        let ra = doc_lo(&mut t);
        t.xong()?;
        Ok(ra)
    }

    fn truong(than: &str) -> Option<serde_json::Value> {
        match doc(than) {
            Err(Loi::Api { than, .. }) => Some(than["truong"].clone()),
            Err(Loi::Nhuong(_)) => Some("nhuong".into()),
            _ => None,
        }
    }

    const GIO: &str = "2026-12-20T08:00:00+07:00";

    #[test]
    fn lo_hop_le_va_gio_cac_dang_chuan() {
        let (dot, ds) = doc(&format!(
            r#"{{"dot": "dot-1", "ban_ghi": [
                {{"tb": "10", "so_bien_nhan": "KH2959.07519.1.2", "trang_thai": "xong",
                  "gio_tiep_nhan": "{GIO}", "gio_tra": "2026-12-20T02:00:00.000Z", "cap_nhat_luc": "{GIO}"}},
                {{"tb": "2", "trang_thai": "tn", "so_bien_nhan": null, "gio_nhap_don": null, "cap_nhat_luc": "{GIO}"}}
            ]}}"#
        ))
        .unwrap();
        assert_eq!(dot, "dot-1");
        assert_eq!(ds.len(), 2);
        assert_eq!(ds[0].gio[3].as_deref(), Some("2026-12-20T02:00:00.000Z"));
        assert_eq!(ds[0].cap_micros, ds[1].cap_micros);
        // cùng một lúc viết hai múi giờ: micro giây bằng nhau (chỉ đè khi mới hơn hẳn)
        let (_, ds) =
            doc(r#"{"dot": "d", "ban_ghi": [{"tb": "1", "trang_thai": "chua", "cap_nhat_luc": "2026-12-20T01:00:00+00:00"}]}"#).unwrap();
        let GioDoc::Gt(_, micros) = doc_gio(GIO) else { panic!() };
        assert_eq!(ds[0].cap_micros, micros);
    }

    #[test]
    fn truong_la_va_dau_vao_sai_422_dung_loc() {
        let ban =
            |them: &str| format!(r#"{{"dot": "dot-1", "ban_ghi": [{{"tb": "1", "trang_thai": "chua", "cap_nhat_luc": "{GIO}"{them}}}]}}"#);
        // tên / CCCD / lý do tự do / cần xem: trường lạ, không lọt lên máy chủ
        for la in ["ho_ten", "cccd", "dia_chi", "ly_do_tam_hoan", "can_xem"] {
            assert_eq!(
                truong(&ban(&format!(r#", "{la}": "x""#))),
                Some(serde_json::json!([format!("ban_ghi.0.{la}")])),
                "{la}"
            );
        }
        assert_eq!(
            truong(&format!(
                r#"{{"dot": "dot-1", "la": 1, "ban_ghi": [{{"tb": "1", "trang_thai": "chua", "cap_nhat_luc": "{GIO}"}}]}}"#
            )),
            Some(serde_json::json!(["la"]))
        );
        assert_eq!(
            truong(r#"{"dot": "Đợt của Người Thử", "ban_ghi": []}"#),
            Some(serde_json::json!(["dot", "ban_ghi"]))
        );
        assert_eq!(
            truong(&format!(
                r#"{{"dot": "dot-1", "ban_ghi": [{{"tb": "TB1", "trang_thai": "xongg", "cap_nhat_luc": "2026-12-20T08:00:00"}}]}}"#
            )),
            Some(serde_json::json!([
                "ban_ghi.0.tb",
                "ban_ghi.0.trang_thai",
                "ban_ghi.0.cap_nhat_luc"
            ]))
        );
        assert_eq!(truong(r#"{"ban_ghi": [1]}"#), Some(serde_json::json!(["dot", "ban_ghi.0"])));
        assert_eq!(truong(r#"{"dot": "dot-1"}"#), Some(serde_json::json!(["ban_ghi"])));
        assert_eq!(truong(r#"{"dot": "dot-1", "ban_ghi": null}"#), Some(serde_json::json!(["ban_ghi"])));
        let nhieu = (0..501)
            .map(|i| format!(r#"{{"tb": "{i}", "trang_thai": "chua", "cap_nhat_luc": "{GIO}"}}"#))
            .collect::<Vec<_>>()
            .join(",");
        assert_eq!(
            truong(&format!(r#"{{"dot": "dot-1", "ban_ghi": [{nhieu}]}}"#)),
            Some(serde_json::json!(["ban_ghi"]))
        );
        // khoảng trắng thay T: chrono/pydantic/PostgreSQL cùng đọc một thời điểm — hợp lệ, không nhường
        assert_eq!(
            truong(&format!(
                r#"{{"dot": "dot-1", "ban_ghi": [{{"tb": "1", "trang_thai": "chua", "cap_nhat_luc": "2026-12-20 08:00:00+07:00"}}]}}"#
            )),
            None
        );
        // dạng giờ pydantic tự đổi kiểu: nhường Python, không tự trả lời khác
        for gio in ["1234567890", r#""2026-12-20T08:00:00+0700""#] {
            assert_eq!(
                truong(&format!(
                    r#"{{"dot": "dot-1", "ban_ghi": [{{"tb": "1", "trang_thai": "chua", "cap_nhat_luc": {gio}}}]}}"#
                )),
                Some("nhuong".into()),
                "{gio}"
            );
        }
    }

    #[test]
    fn csv_bom_crlf_escape_va_trung_hoa() {
        let hang = vec![
            BanGhiRa {
                tb: "7".into(),
                so_bien_nhan: Some("=1+1,\"Người Thử\"\ndòng hai".into()),
                trang_thai: "hoan".into(),
                gio_tiep_nhan: None,
                gio_nhap_don: None,
                gio_chuyen_ld: None,
                gio_tra: None,
                cap_nhat_luc: Some("2026-12-20T08:00:00+07:00".into()),
                nguon: "extension".into(),
            },
            BanGhiRa {
                tb: "8".into(),
                so_bien_nhan: Some("-5".into()),
                trang_thai: "chua".into(),
                gio_tiep_nhan: None,
                gio_nhap_don: None,
                gio_chuyen_ld: None,
                gio_tra: None,
                cap_nhat_luc: Some("2026-12-20T08:00:00+07:00".into()),
                nguon: "extension".into(),
            },
        ];
        let csv = String::from_utf8(viet_csv(3, "dot-1", &hang)).unwrap();
        assert_eq!(
            csv,
            "\u{feff}dia_ban_id,dot,tb,so_bien_nhan,trang_thai,gio_tiep_nhan,gio_nhap_don,gio_chuyen_ld,gio_tra,cap_nhat_luc,nguon\r\n\
             3,dot-1,7,\"'=1+1,\"\"Người Thử\"\"\ndòng hai\",hoan,,,,,2026-12-20T08:00:00+07:00,extension\r\n\
             3,dot-1,8,-5,chua,,,,,2026-12-20T08:00:00+07:00,extension\r\n"
        );
        for cam in ["ho_ten", "cccd", "dia_chi", "ly_do_tam_hoan", "can_xem"] {
            assert!(!csv.contains(cam), "{cam}");
        }
        // đợt trống: chỉ dòng tiêu đề
        assert_eq!(
            String::from_utf8(viet_csv(3, "dot-trong", &[])).unwrap(),
            format!("\u{feff}{}\r\n", COT_CSV.join(","))
        );
        assert_eq!(trung_hoa_o("  @x"), "'  @x");
        assert_eq!(trung_hoa_o("-1,5"), "-1,5");
        assert_eq!(trung_hoa_o("-x"), "'-x");
    }

    #[test]
    fn ma_dot_va_gio_sai_han() {
        assert!(hop_ma_dot("dot-1.2_3") && !hop_ma_dot("") && !hop_ma_dot("../dot") && !hop_ma_dot(&"x".repeat(65)));
        assert!(matches!(doc_gio("2026-02-30T08:00:00+07:00"), GioDoc::Sai));
        assert!(matches!(doc_gio("2026-12-20"), GioDoc::Sai));
        assert!(matches!(doc_gio("2026-12-20T08:00:00.1234567+07:00"), GioDoc::Nhuong));
        assert!(matches!(doc_gio(GIO), GioDoc::Gt(_, _)));
    }
}
