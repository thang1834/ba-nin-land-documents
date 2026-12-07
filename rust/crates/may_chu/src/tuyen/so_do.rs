//! `GET /api/v1/quan-tri/so-do` — số đo của máy chủ cho quản trị viên (trung_tam/routers/so_do.py).
//! Số đo do cửa đếm (mỗi `<phương thức> <mẫu tuyến>`) ghi xuống PostgreSQL (`so_do_tuyen` / `so_do_meta`, xem
//! `crate::so_do`), không theo tiến trình Python nữa (PC-1: người dùng chốt 07/12/2026 — bỏ tệp `TRUNG_TAM_SO_DO_TEP`).
//! Tuyến này tự ghi số đo trước khi đọc (trừ chế độ `so`, để tránh làm lệch phép so) nên số vừa đếm đã có trong trả lời.

use serde::Serialize;

use crate::loi_api::Kq;
use crate::tuyen::YeuCau;

use super::{cau_hinh, so_do};

const SQL_VIEC: &str = "SELECT
    COUNT(*) FILTER (WHERE trang_thai = 'cho' AND (du_kien_luc IS NULL OR du_kien_luc <= now())) AS cho,
    EXTRACT(epoch FROM now() - MIN(tao_luc) FILTER (WHERE trang_thai = 'cho')) / 60 AS cho_lau_nhat_phut,
    COUNT(*) FILTER (WHERE trang_thai = 'dang_lam') AS dang_lam,
    COUNT(*) FILTER (WHERE trang_thai = 'dang_lam' AND han_thue < now()) AS qua_han_thue
    FROM viec";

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
    cho_lau_nhat_phut: Option<f64>,
    dang_lam: i64,
    qua_han_thue: i64,
}

#[derive(Serialize)]
struct Ra {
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
    // Tự ghi số đo trước khi đọc (trừ chế độ `so`, để phép so với Python không lệch).
    if !yc.chi_doc() {
        app.so_do.ghi_xuong(&app.be).await;
    }
    let (pid, tu_luc, tu_choi, dong) = so_do::doc(&app.be, &app.so_do).await?;
    let _ = pid;
    let viec = sqlx::query(SQL_VIEC).fetch_one(&mut *kn).await?;
    let (cho, cho_lau_nhat_phut, dang_lam, qua_han_thue): (i64, Option<f64>, i64, i64) = (
        viec.try_get("cho")?,
        viec.try_get("cho_lau_nhat_phut")?,
        viec.try_get("dang_lam")?,
        viec.try_get("qua_han_thue")?,
    );
    let be = app.be.status();
    let (tong, loi_5xx, cham) = dong.iter().fold((0_i64, 0_i64, 0_i64), |(t, l, c), d| (t + d.1, l + d.2, c + d.3));
    let ra = Ra {
        tien_trinh: TienTrinh {
            tu_luc: so_do::iso(if tu_luc == 0.0 { app.so_do.tu_luc } else { tu_luc }),
            giay_chay: so_do::gio_epoch() - app.so_do.tu_luc,
        },
        yeu_cau: YeuCauSo { tong, loi_5xx, cham, nguong_cham_ms: cau_hinh::cham_ms() },
        tuyen: dong
            .iter()
            .map(|d| Tuyen {
                tuyen: d.0.clone(),
                so: d.1,
                loi_5xx: d.2,
                cham: d.3,
                tb_ms: so_do::lam_tron_1(if d.1 > 0 { d.4 / d.1 as f64 } else { 0.0 }),
                lon_nhat_ms: so_do::lam_tron_1(d.5),
            })
            .collect(),
        be_ket_noi: BeKetNoi {
            so_ket_noi: i64::from(be.max_size()),
            dang_muon: i64::from(be.size() - be.idle()),
            ranh: i64::from(be.idle()),
            vuot: 0,
        },
        cong: Cong {
            so_cho: i64::from(be.max_size()),
            dang_giu: i64::from(be.size() - be.idle()),
            dang_cho: 0,
            tu_choi,
        },
        viec: Viec { cho, cho_lau_nhat_phut, dang_lam, qua_han_thue },
    };
    kn.tra(&ra).await
}
