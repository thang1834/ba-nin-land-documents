//! routers/so_do.py — số đo và truy vấn chậm của PostgreSQL (chỉ quản trị viên).
//! Số đo do cửa đếm (mỗi `<phương thức> <mẫu tuyến>`) ghi xuống PostgreSQL (`so_do_tuyen` / `so_do_meta`, xem
//! `crate::so_do`), không theo tiến trình Python nữa (PC-1: người dùng chốt 07/12/2026 — bỏ tệp `TRUNG_TAM_SO_DO_TEP`).
//! Tuyến số đo đọc thẳng ảnh đếm trong bộ nhớ của tiến trình cửa (#1052: không ghi xuống CSDL rồi đọc lại trong
//! đường yêu cầu — ghi định kỳ 60 giây / lúc tắt êm vẫn giữ bảng cho `kiem-tra` đọc, xem `crate::so_do`).
//! Truy vấn chậm theo pg_stat_statements.

use serde::Serialize;
use sqlx::Row;

use super::YeuCau;
use crate::loi_api::{Kq, Loi};
use crate::so_do;

/// so_do.NOT_INSTALLED_MESSAGE
const CAU_CHUA_CAI: &str = "Chưa cài pg_stat_statements trong CSDL này — chạy CREATE EXTENSION pg_stat_statements bằng tài khoản postgres (docs/quan-tri-may-chu.md mục 4).";
/// so_do.NOT_LOADED_MESSAGE
const CAU_CHUA_NAP: &str = "pg_stat_statements chưa nạp — thêm vào shared_preload_libraries của PostgreSQL rồi khởi động lại PostgreSQL (docs/quan-tri-may-chu.md mục 4).";

#[derive(Serialize)]
struct Ra {
    bat: bool,
    ly_do: Option<String>,
    truy_van: Vec<TruyVan>,
}

#[derive(Serialize)]
struct TruyVan {
    cau: String,
    so_lan: i64,
    tong_ms: f64,
    tb_ms: f64,
    lon_nhat_ms: f64,
    so_dong: i64,
}

/// Câu theo tổng thời gian / theo trung bình mỗi lần; `limit` là tham số, cột sắp xếp là hằng (đã kiểm `xep`).
const CAU_TONG: &str = "SELECT query, calls, total_exec_time, mean_exec_time, max_exec_time, rows FROM pg_stat_statements \
    WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database()) \
    AND query ~* '^\\s*(select|insert|update|delete|with)\\M' ORDER BY total_exec_time DESC LIMIT $1";
const CAU_TB: &str = "SELECT query, calls, total_exec_time, mean_exec_time, max_exec_time, rows FROM pg_stat_statements \
    WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database()) \
    AND query ~* '^\\s*(select|insert|update|delete|with)\\M' ORDER BY mean_exec_time DESC LIMIT $1";

/// GET /api/v1/quan-tri/truy-van-cham?gioi_han=10&xep=tong|tb — chỉ quản trị viên.
/// Câu hỏng (chưa bật extension) chỉ hủy savepoint như `phien.begin_nested()` của bản Python, phiên của yêu cầu dùng tiếp được.
pub async fn truy_van_cham(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    let gioi_han = tv.so("gioi_han")?.unwrap_or(10);
    if !(1..=50).contains(&gioi_han) {
        return Err(Loi::Nhuong("gioi_han ngoài 1–50"));
    }
    let cau = match tv.chu("xep")?.unwrap_or("tong") {
        "tong" => CAU_TONG,
        "tb" => CAU_TB,
        _ => return Err(Loi::Nhuong("xep lạ")),
    };
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    // `kn` thường là kết nối thường (autocommit): SAVEPOINT ngoài khối giao dịch lỗi 25001 — chỉ dùng savepoint khi
    // `kn` là giao dịch thật (phiên cần ghi); kết nối thường thì câu hỏng không làm hỏng gì, không cần savepoint.
    let trong_gd = matches!(&kn, crate::csdl::KetNoi::GiaoDich(_));
    if trong_gd {
        sqlx::query("SAVEPOINT truy_van_cham").execute(&mut *kn).await?;
    }
    let dong = match sqlx::query(cau).bind(gioi_han).fetch_all(&mut *kn).await {
        Ok(dong) => {
            if trong_gd {
                sqlx::query("RELEASE SAVEPOINT truy_van_cham").execute(&mut *kn).await?;
            }
            dong
        }
        Err(e) => {
            if trong_gd {
                sqlx::query("ROLLBACK TO SAVEPOINT truy_van_cham").execute(&mut *kn).await?;
            }
            let ma = match &e {
                sqlx::Error::Database(d) => d.code().map(|c| c.to_string()),
                _ => None,
            };
            let ly_do = match ma.as_deref() {
                Some("42P01") => CAU_CHUA_CAI.to_string(),
                Some("55000") => CAU_CHUA_NAP.to_string(),
                _ => format!("Không đọc được pg_stat_statements: {}.", ma.as_deref().unwrap_or("lỗi lạ")),
            };
            let ra = Ra {
                bat: false,
                ly_do: Some(ly_do),
                truy_van: Vec::new(),
            };
            return kn.tra(&ra).await;
        }
    };
    let mut truy_van = Vec::with_capacity(dong.len());
    for r in &dong {
        let q: String = r.try_get("query")?;
        truy_van.push(TruyVan {
            cau: rut_gon(&q),
            so_lan: r.try_get("calls")?,
            tong_ms: lam_tron_1(r.try_get("total_exec_time")?)?,
            tb_ms: lam_tron_1(r.try_get("mean_exec_time")?)?,
            lon_nhat_ms: lam_tron_1(r.try_get("max_exec_time")?)?,
            so_dong: r.try_get("rows")?,
        });
    }
    kn.tra(&Ra {
        bat: true,
        ly_do: None,
        truy_van,
    })
    .await
}

/// `round(x, 1)` của Python (làm tròn số nhị phân đúng giá trị, nửa về chẵn): trường hợp đúng nửa (x·10 = n + ½) thì nhường.
fn lam_tron_1(x: f64) -> Kq<f64> {
    if !x.is_finite() {
        return Err(Loi::Nhuong("số thực vô hạn"));
    }
    let muoi = x * 10.0;
    if (muoi - muoi.trunc()).abs() == 0.5 {
        return Err(Loi::Nhuong("làm tròn đúng nửa (round của Python)"));
    }
    format!("{x:.1}").parse().map_err(|_| Loi::Nhuong("số thực lạ"))
}

/// quan_sat.rut_gon: chuỗi trong câu thành `'?'`, số trần từ 5 chữ số thành `?`, gộp khoảng trắng, tối đa 200 ký tự.
/// Quét tay theo đúng thứ tự thay thế của `_CHUOI_SQL` (chuỗi `$thẻ$…$thẻ$`, chuỗi `E'…'`, chuỗi `'…'`, rồi số):
/// regex của Rust không có tham chiếu ngược (`$thẻ$` đóng phải cùng thẻ mở) nên không dùng regex ở đây.
/// Chữ không phải ASCII trong thẻ `$…$` hay dãy số dài: bản Python coi là chữ / số, ở đây chỉ nhận ASCII rồi để nguyên —
/// câu SQL của ứng dụng chỉ có chữ ASCII ngoài chuỗi, nên dạng đó nhường Python là đủ (xem kiểm ở test_cua_rust_nhom_d).
fn rut_gon(cau: &str) -> String {
    let c: Vec<char> = cau.chars().collect();
    let mut ra = String::with_capacity(cau.len());
    let mut i = 0;
    let la_chu = |x: char| x.is_ascii_alphanumeric() || x == '_';
    while i < c.len() {
        let x = c[i];
        // chuỗi $thẻ$…$thẻ$
        if x == '$' {
            let mut j = i + 1;
            let mut the = String::new();
            if j < c.len() && (c[j].is_ascii_alphabetic() || c[j] == '_') {
                while j < c.len() && la_chu(c[j]) {
                    the.push(c[j]);
                    j += 1;
                }
            }
            if j < c.len() && c[j] == '$' {
                let dong = format!("${the}$");
                let dong_c: Vec<char> = dong.chars().collect();
                let mut k = j + 1;
                let mut tim = false;
                while k + dong_c.len() <= c.len() {
                    if c[k..].starts_with(&dong_c[..]) {
                        tim = true;
                        break;
                    }
                    k += 1;
                }
                if tim {
                    ra.push_str("'?'");
                    i = k + dong_c.len();
                    continue;
                }
            }
            ra.push(x);
            i += 1;
            continue;
        }
        // chuỗi E'…' hay '…'
        if x == '\'' || ((x == 'E' || x == 'e') && i + 1 < c.len() && c[i + 1] == '\'') {
            let thoat = x != '\'';
            let mut j = i + if thoat { 2 } else { 1 };
            let mut dong = false;
            while j < c.len() {
                if thoat && c[j] == '\\' {
                    j += 2;
                    continue;
                }
                if c[j] == '\'' {
                    if j + 1 < c.len() && c[j + 1] == '\'' {
                        j += 2;
                        continue;
                    }
                    dong = true;
                    break;
                }
                j += 1;
            }
            if dong {
                ra.push_str("'?'");
                i = j + 1;
                continue;
            }
            ra.push(x);
            i += 1;
            continue;
        }
        // số trần từ 5 chữ số: ranh giới từ (\b) hai đầu
        if x.is_ascii_digit() {
            let mut j = i;
            while j < c.len() && c[j].is_ascii_digit() {
                j += 1;
            }
            let truoc = i == 0 || !la_chu(c[i - 1]);
            let sau = j >= c.len() || !la_chu(c[j]);
            if j - i >= 5 && truoc && sau {
                ra.push('?');
            } else {
                ra.extend(c[i..j].iter().copied());
            }
            i = j;
            continue;
        }
        ra.push(x);
        i += 1;
    }
    let gon: Vec<&str> = ra.split_whitespace().collect();
    let gon = gon.join(" ");
    if gon.chars().count() <= 200 {
        gon
    } else {
        let mut c: String = gon.chars().take(200).collect();
        c.push('…');
        c
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn gon_nhu_python() {
        assert_eq!(
            rut_gon("select * from t where ma = $1 and ten = 'Nguyễn Văn A'"),
            "select * from t where ma = $1 and ten = '?'"
        );
        assert_eq!(
            rut_gon("  WITH a as (select 1) select * from a"),
            "WITH a as (select 1) select * from a"
        );
        assert_eq!(rut_gon("select 12345, 1234 from t"), "select ?, 1234 from t");
        assert_eq!(rut_gon("select $tag$chuỗi $tag$"), "select '?'");
        assert_eq!(rut_gon("select E'a\\'b'"), "select '?'");
        assert_eq!(rut_gon("select 'a''b'"), "select '?'");
        assert_eq!(rut_gon("select 'chưa đóng"), "select 'chưa đóng");
        assert_eq!(rut_gon("select 123456"), "select ?");
        assert_eq!(rut_gon("select x12345"), "select x12345");
        assert_eq!(rut_gon("select 12345x"), "select 12345x");
        let dai = format!("select {}", "a".repeat(300));
        assert_eq!(rut_gon(&dai).chars().count(), 201);
        assert!(rut_gon(&dai).ends_with('…'));
    }

    #[test]
    fn tron_mot_chu_so_thap_phan() {
        assert_eq!(lam_tron_1(1000.04).unwrap(), 1000.0);
        assert_eq!(lam_tron_1(1000.06).unwrap(), 1000.1);
        assert!(lam_tron_1(1000.05).is_err());
    }
}

const SQL_VIEC: &str = "SELECT
    COUNT(*) FILTER (WHERE trang_thai = 'cho' AND coalesce(khong_truoc, tao_luc) <= now()) AS cho,
    COALESCE(trunc(EXTRACT(epoch FROM now() - MIN(coalesce(khong_truoc, tao_luc)) FILTER (WHERE trang_thai = 'cho' AND coalesce(khong_truoc, tao_luc) <= now())) / 60)::bigint, 0) AS cho_lau_nhat_phut,
    COUNT(*) FILTER (WHERE trang_thai = 'dang_lam') AS dang_lam,
    COUNT(*) FILTER (WHERE trang_thai = 'dang_lam' AND han_thue < now()) AS qua_han_thue
    FROM viec WHERE trang_thai IN ('cho', 'dang_lam')";   // như SQL_VIEC của bản Python: dùng ix_viec_trang_thai_id, không quét cả bảng việc đã xong

#[derive(Serialize)]
struct TienTrinh {
    tu_luc: String,
    giay_chay: f64,
}

#[derive(Serialize)]
struct YeuCauSo {
    tong: i64,
    loi_5xx: i64,
    cham: i64,
    nguong_cham_ms: i64,
}

#[derive(Serialize)]
struct Tuyen {
    tuyen: String,
    so: i64,
    loi_5xx: i64,
    cham: i64,
    tb_ms: f64,
    lon_nhat_ms: f64,
}

#[derive(Serialize)]
struct BeKetNoi {
    so_ket_noi: i64,
    dang_muon: i64,
    ranh: i64,
    vuot: i64,
}

#[derive(Serialize)]
struct Cong {
    so_cho: i64,
    dang_giu: i64,
    dang_cho: i64,
    tu_choi: i64,
}

#[derive(Serialize)]
struct Viec {
    cho: i64,
    cho_lau_nhat_phut: i64,
    dang_lam: i64,
    qua_han_thue: i64,
}

#[derive(Serialize)]
struct RaSoDo {
    tien_trinh: TienTrinh,
    yeu_cau: YeuCauSo,
    tuyen: Vec<Tuyen>,
    be_ket_noi: BeKetNoi,
    cong: Cong,
    viec: Viec,
}

pub async fn so_do(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let app = yc.app;
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    // Ảnh đếm trong bộ nhớ của chính tiến trình này (#1052): không ghi xuống rồi đọc lại từ CSDL trong đường
    // yêu cầu — trước đây mỗi lần đọc phải chờ khoa_ghi, mượn thêm kết nối bể (hạn chờ 2 giây, csdl.rs) và
    // commit giao dịch DELETE + INSERT + meta, nên máy CI đang tải (4 worker xdist) đủ chậm để chạm timeout
    // 5000 ms của khách test. Bảng so_do_tuyen / so_do_meta vẫn được ghi mỗi 60 giây và khi tắt êm cho
    // kiem-tra; số trong trả lời này còn mới hơn bản trong bảng.
    let dong = app.so_do.anh();
    let tu_choi = i64::try_from(app.so_do.tu_choi()).unwrap_or(i64::MAX);
    let viec = sqlx::query(SQL_VIEC).fetch_one(&mut *kn).await?;
    let (cho, cho_lau_nhat_phut, dang_lam, qua_han_thue): (i64, i64, i64, i64) = (
        viec.try_get("cho")?,
        viec.try_get("cho_lau_nhat_phut")?,
        viec.try_get("dang_lam")?,
        viec.try_get("qua_han_thue")?,
    );
    let be = &app.be;
    let kep = |n: u64| i64::try_from(n).unwrap_or(i64::MAX);
    let (tong, loi_5xx, cham) = dong.iter().fold((0_i64, 0_i64, 0_i64), |(t, l, c), d| {
        (
            t.saturating_add(kep(d.1.so)),
            l.saturating_add(kep(d.1.loi_5xx)),
            c.saturating_add(kep(d.1.cham)),
        )
    });
    let ra = RaSoDo {
        tien_trinh: TienTrinh {
            tu_luc: so_do::iso(app.so_do.tu_luc),
            giay_chay: so_do::gio_epoch() - app.so_do.tu_luc,
        },
        yeu_cau: YeuCauSo {
            tong,
            loi_5xx,
            cham,
            nguong_cham_ms: app.cau_hinh.cham_ms as i64,
        },
        tuyen: dong
            .iter()
            .map(|d| Tuyen {
                tuyen: d.0.clone(),
                so: kep(d.1.so),
                loi_5xx: kep(d.1.loi_5xx),
                cham: kep(d.1.cham),
                tb_ms: so_do::lam_tron_1(if d.1.so > 0 { d.1.tong_ms / d.1.so as f64 } else { 0.0 }),
                lon_nhat_ms: so_do::lam_tron_1(d.1.lon_nhat_ms),
            })
            .collect(),
        // sqlx không có max_size/idle: size() là số kết nối hiện có trong bể (= pool.size() của bản Python),
        // num_idle() là số rảnh (= checkedin()), dang_muon = size - ranh. Cửa không có cổng giới hạn như bản Python
        // (Cong) nên so_cho lấy số kết nối tối đa đã cấu hình, dang_cho = 0, vuot = 0 (sqlx không có tràn bể).
        be_ket_noi: BeKetNoi {
            so_ket_noi: i64::from(be.size()),
            dang_muon: i64::from(be.size()) - be.num_idle() as i64,
            ranh: be.num_idle() as i64,
            vuot: 0,
        },
        cong: Cong {
            so_cho: i64::from(app.cau_hinh.so_ket_noi),
            dang_giu: i64::from(be.size()) - be.num_idle() as i64,
            dang_cho: 0,
            tu_choi,
        },
        viec: Viec {
            cho,
            cho_lau_nhat_phut,
            dang_lam,
            qua_han_thue,
        },
    };
    kn.tra(&ra).await
}
