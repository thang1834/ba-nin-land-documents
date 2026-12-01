//! Bước 4 của một đơn vị trên máy chủ (`GET /dia-ban/{id}/ocr/tinh-trang` — may_tho.tinh_trang_ocr): hồ sơ quét chờ OCR (bảng
//! ho_so_quet) + hồ sơ đã OCR (bảng ho_so) → ô số và câu như trang Chạy bước OCR trên máy, bằng cùng quy tắc của
//! config.tinh_trang_don_vi_tu_tep / tinh_trang_ddk_tu_tep và core.commands.tom_tat_don_vi / tom_tat_ddk (tách nguồn, ghép ảnh, khóa mã
//! hồ sơ: crates/cau_hinh + loi).
//!
//! Nhường Python: tham số truy vấn thiếu / lặp / bool viết lạ, tên đơn vị lõi không chắc (`phien_ocr_cua`), `tong_ket.ho_so_chua_xong`
//! không phải dict.

use std::collections::{HashMap, HashSet};

use cau_hinh::nguon::{ke_hoach_ghep_anh, la_anh, phan_tich_nguon, ten_dich};
use cau_hinh::tep::TuDien;
use hyper::StatusCode;
use loi::chu::{loi_don_vi, ten_don_vi};
use loi::ma::{MA_TAM_TIEN_TO, khoa_ma_ho_so, la_ma_ddk, ten_thu_muc_ho_so};
use loi::py::casefold;
use serde::Serialize;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api, khong_co};
use crate::xac_thuc::kiem_quyen;

fn sai(cau: &str, truong: &str) -> Loi {
    api(
        StatusCode::UNPROCESSABLE_ENTITY,
        "du_lieu_sai",
        cau,
        Some(("truong", truong.into())),
    )
}

/// Một hồ sơ đã OCR của địa bàn (may_tho._da_ocr_cua): phiên + tên các PDF.
struct DaOcr {
    phien: String,
    pdf: Vec<String>,
}

/// may_tho._da_ocr_cua(cac_ma) → {khoa_ma_ho_so: [hồ sơ theo (phiên, mã)]}.
async fn da_ocr_cua(kn: &mut PgConnection, db: i64, cac_ma: &[String]) -> Kq<HashMap<String, Vec<DaOcr>>> {
    let can: HashSet<String> = cac_ma.iter().map(|m| khoa_ma_ho_so(m)).collect();
    let mut hs: Vec<(i64, String, String)> = sqlx::query_as::<_, (i64, String, String)>(
        "SELECT h.id, h.ma, p.ma FROM ho_so h JOIN phien_ocr p ON p.id = h.phien_ocr_id WHERE p.dia_ban_id = $1",
    )
    .bind(db)
    .fetch_all(&mut *kn)
    .await?
    .into_iter()
    .filter(|(_, ma, _)| can.contains(&khoa_ma_ho_so(ma)))
    .collect();
    let mut pdf: HashMap<i64, Vec<String>> = HashMap::new();
    if !hs.is_empty() {
        let ids: Vec<i64> = hs.iter().map(|x| x.0).collect();
        for (i, ten) in sqlx::query_as::<_, (i64, String)>(
            "SELECT ht.ho_so_id, ht.ten FROM ho_so_tep ht JOIN tep t ON t.id = ht.tep_id WHERE ht.ho_so_id = ANY($1)",
        )
        .bind(&ids)
        .fetch_all(&mut *kn)
        .await?
        {
            if ten.to_lowercase().ends_with(".pdf") {
                pdf.entry(i).or_default().push(ten);
            }
        }
    }
    hs.sort_by(|a, b| (&a.2, &a.1).cmp(&(&b.2, &b.1)));
    let mut ra: HashMap<String, Vec<DaOcr>> = HashMap::new();
    for (i, ma, phien) in hs {
        ra.entry(khoa_ma_ho_so(&ma)).or_default().push(DaOcr {
            phien,
            pdf: pdf.remove(&i).unwrap_or_default(),
        });
    }
    Ok(ra)
}

#[derive(Serialize)]
struct OSo {
    nhan: &'static str,
    gia_tri: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    goi_y: Option<String>,
}

fn o(nhan: &'static str, gia_tri: usize, goi_y: Option<String>) -> OSo {
    OSo { nhan, gia_tri, goi_y }
}

#[derive(Serialize)]
struct DaLamRa {
    co: bool,
    ten: String,
    canh_bao: &'static str,
}

#[derive(Serialize)]
struct Gcn {
    loai: &'static str,
    don_vi: String,
    phien: String,
    co_ho_so: bool,
    co_the_ep: bool,
    da_lam: DaLamRa,
    #[serde(skip_serializing_if = "Option::is_none")]
    ma_ocr_lai: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    ma_pdf_moi: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    o_so: Option<Vec<OSo>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    cau: Option<String>,
}

#[derive(Serialize)]
struct Ddk {
    loai: &'static str,
    don_vi: String,
    phien: String,
    co_ho_so: bool,
    co_the_ep: bool,
    ma_xa: String,
    so_roi: usize,
    roi: Vec<String>,
    thu_muc: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    o_so: Option<Vec<OSo>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    cau: Option<String>,
}

/// `sorted(xs, key=str.casefold)` (ổn định)
fn xep_casefold(mut xs: Vec<String>) -> Vec<String> {
    xs.sort_by_cached_key(|x| casefold(x));
    xs
}

/// GET /api/v1/dia-ban/{id}/ocr/tinh-trang?don_vi=&loai=&ghi_de=&ke_ca_da_lam=&ocr_lai= — tho.tinh_trang_ocr (quyền xem).
pub async fn tinh_trang(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let don_vi = tv.chu("don_vi")?.ok_or(Loi::Nhuong("thiếu don_vi (FastAPI 422)"))?.to_string();
    let loai = tv.chu("loai")?.unwrap_or("gcn").to_string();
    let ghi_de = tv.co_khong("ghi_de")?;
    let ke_ca_da_lam = tv.co_khong("ke_ca_da_lam")?;
    let ocr_lai: Vec<String> = tv
        .chu("ocr_lai")?
        .unwrap_or_default()
        .split(',')
        .filter(|s| !loi::py::cat(s).is_empty())
        .take(500)
        .map(String::from)
        .collect();
    let (mut kn, ai) = yc.vao().await?;
    let Some(db) = sqlx::query("SELECT ma_xa FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có địa bàn này."));
    };
    kiem_quyen(&mut kn, &ai, id, false).await?;
    let loai: &'static str = match loai.as_str() {
        "gcn" => "gcn",
        "ddk" => "ddk",
        _ => return Err(sai("Loại phải là gcn hoặc ddk.", "loai")),
    };
    // may_tho.tinh_trang_ocr
    let don_vi: String = don_vi.chars().take(200).collect();
    let l = loi_don_vi(&don_vi);
    if !l.is_empty() {
        return Err(sai(&l, "don_vi"));
    }
    let don_vi = ten_don_vi(&don_vi);
    let files: Vec<String> =
        sqlx::query_scalar("SELECT duong FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3 ORDER BY duong")
            .bind(id)
            .bind(loai)
            .bind(&don_vi)
            .fetch_all(&mut *kn)
            .await?;
    let tinh_phien = if loai == "ddk" {
        cau_hinh::phien::phien_ddk_cua
    } else {
        cau_hinh::phien::phien_ocr_cua
    };
    let ma_phien = tinh_phien(&don_vi).map_err(|_| Loi::Nhuong("mã phiên của đơn vị (lõi không chắc)"))?;
    let po = sqlx::query(
        "SELECT p.id, p.tong_ket, (p.tong_ket IS NOT NULL AND p.tong_ket <> 'null'::jsonb
                OR EXISTS (SELECT 1 FROM ho_so h WHERE h.phien_ocr_id = p.id)) AS co_kq
           FROM phien_ocr p WHERE p.dia_ban_id = $1 AND p.ma = $2 ORDER BY p.id LIMIT 1",
    )
    .bind(id)
    .bind(&ma_phien)
    .fetch_optional(&mut *kn)
    .await?;
    let co_ket_qua = po.as_ref().map(|r| r.try_get::<bool, _>("co_kq")).transpose()?.unwrap_or(false);
    if loai == "ddk" {
        let ma_xa = db.try_get::<Option<String>, _>("ma_xa")?.unwrap_or_default();
        let ra = ddk(&mut kn, id, don_vi, ma_phien, ma_xa, &files, co_ket_qua, ghi_de).await?;
        return kn.tra(&ra).await;
    }
    // config.tinh_trang_don_vi_tu_tep
    let mut n = phan_tich_nguon(&files);
    for g in ke_hoach_ghep_anh(&files).0 {
        let pdf = format!("{}/{} - {}.pdf", g.thu_muc, ten_thu_muc_ho_so(&g.ma), g.loai);
        let pdf = pdf.trim_start_matches('/').to_string();
        if n.ho_so.lay(&g.ma).is_none_or(|ds| !ds.contains(&pdf)) {
            n.ho_so.them(&g.ma, pdf);
        }
    }
    let ho_so = n.ho_so;
    let ma_hs = ho_so.khoa();
    let da = if ma_hs.is_empty() {
        HashMap::new()
    } else {
        da_ocr_cua(&mut kn, id, &ma_hs).await?
    };
    let da_ocr: Vec<(String, Vec<String>)> = ma_hs
        .iter()
        .filter_map(|ma| {
            da.get(&khoa_ma_ho_so(ma))
                .map(|x| (ma.clone(), x.iter().map(|d| d.phien.clone()).collect()))
        })
        .collect();
    let o_phien = |ps: &Vec<String>| ps.contains(&ma_phien);
    let cx: HashSet<String> = if da_ocr.iter().any(|(_, ps)| o_phien(ps)) {
        // (tk if isinstance(tk, dict) else {}).get('ho_so_chua_xong') or {}
        let tk = match &po {
            Some(r) => J::cot(json(r, "tong_ket")?)?,
            None => J::Trong,
        };
        match tk.lay("ho_so_chua_xong") {
            v if !v.dung() => HashSet::new(),
            J::Dict(d) => d.iter().map(|(m, _)| khoa_ma_ho_so(m)).collect(),
            _ => return Err(Loi::Nhuong("tong_ket.ho_so_chua_xong không phải dict")),
        }
    } else {
        HashSet::new()
    };
    let chua_xong: Vec<&String> = da_ocr
        .iter()
        .filter(|(m, ps)| o_phien(ps) && cx.contains(&khoa_ma_ho_so(m)))
        .map(|(m, _)| m)
        .collect();
    let mut thay: Vec<String> = Vec::new();
    for (ma, _) in &da_ocr {
        let ban: HashSet<String> = da[&khoa_ma_ho_so(ma)].iter().flat_map(|x| &x.pdf).map(|t| casefold(t)).collect();
        if ban.is_empty() || chua_xong.contains(&ma) {
            continue;
        }
        if ho_so
            .lay(ma)
            .into_iter()
            .flatten()
            .any(|rel| !ban.contains(&casefold(&ten_dich(rel))))
        {
            thay.push(ma.clone());
        }
    }
    let chua_ocr: Vec<&String> = ma_hs.iter().filter(|m| !da_ocr.iter().any(|(x, _)| x == *m)).collect();
    let co_ep = !da_ocr.is_empty() || co_ket_qua;
    let ng: Option<String> = sqlx::query_scalar("SELECT ten FROM da_lam_nguon WHERE dia_ban_id = $1")
        .bind(id)
        .fetch_optional(&mut *kn)
        .await?;
    let mut ra = Gcn {
        loai,
        don_vi,
        phien: ma_phien.clone(),
        co_ho_so: !ho_so.rong(),
        co_the_ep: co_ep,
        da_lam: DaLamRa {
            co: ng.is_some(),
            ten: ng.clone().unwrap_or_default(),
            canh_bao: "",
        },
        ma_ocr_lai: None,
        ma_pdf_moi: None,
        o_so: None,
        cau: None,
    };
    if !ho_so.rong() {
        // commands.tom_tat_don_vi(tt, ma_phien, ghi_de and co_ep, None if ke_ca_da_lam else dl, ocr_lai)
        let ep = ghi_de && co_ep;
        let lai_duoc: Vec<String> = da_ocr
            .iter()
            .filter(|(m, ps)| o_phien(ps) && !chua_xong.contains(&m))
            .map(|(m, _)| m.clone())
            .collect();
        let mut lam: Vec<String> = if ep {
            ma_hs.clone()
        } else {
            chua_ocr
                .iter()
                .map(|m| (*m).clone())
                .chain(chua_xong.iter().map(|m| (*m).clone()))
                .collect()
        };
        let khoa_dl: Option<HashSet<String>> = match (&ng, ke_ca_da_lam) {
            (Some(_), false) => Some(
                sqlx::query_scalar::<_, String>("SELECT DISTINCT khoa_ma FROM da_lam_dong WHERE dia_ban_id = $1 AND khoa_ma <> ''")
                    .bind(id)
                    .fetch_all(&mut *kn)
                    .await?
                    .into_iter()
                    .collect(),
            ),
            _ => None,
        };
        // da_lam.chia_theo_ma(dl, lam): mã (giữ thứ tự, gặp lại thì một) có trong danh sách đã làm
        let mut da_lam4: Vec<String> = Vec::new();
        if let Some(k) = &khoa_dl {
            for m in &lam {
                if k.contains(&cau_hinh::da_lam::khoa_ma(m)) && !da_lam4.contains(m) {
                    da_lam4.push(m.clone());
                }
            }
        }
        lam.retain(|m| !da_lam4.contains(m));
        let muon: HashSet<String> = ocr_lai
            .iter()
            .map(|s| loi::py::cat(s))
            .filter(|s| !s.is_empty())
            .map(khoa_ma_ho_so)
            .collect();
        let chon: Vec<String> = if ep {
            Vec::new()
        } else {
            lai_duoc.iter().filter(|m| muon.contains(&khoa_ma_ho_so(m))).cloned().collect()
        };
        lam.extend(chon.iter().cloned());
        let mut o_so = vec![o("Hồ sơ", ho_so.cac().len(), None), o("Đã OCR", da_ocr.len(), None)];
        if !chua_xong.is_empty() {
            o_so.push(o(
                "Chưa OCR xong",
                chua_xong.len(),
                Some("Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ".into()),
            ));
        }
        if !da_lam4.is_empty() {
            let goi_y = format!(
                "Hồ sơ có mã trong {} — không OCR (Tùy chọn → Kể cả hồ sơ đã làm để OCR)",
                ng.as_deref().unwrap_or_default()
            );
            o_so.push(o("Đã làm (Biểu 1)", da_lam4.len(), Some(goi_y)));
        }
        if !thay.is_empty() {
            let goi_y = "Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; muốn đọc lại: Tùy chọn \
                         → OCR lại hồ sơ chọn";
            o_so.push(o("Có PDF mới", thay.len(), Some(goi_y.into())));
        }
        o_so.push(o("Chờ OCR", lam.len(), None));
        // commands.cau_don_vi(tt, ep, da_lam4, chon)
        let (nn, m, lai) = (ho_so.cac().len(), da_ocr.len(), chon.len());
        let k = chua_ocr.iter().filter(|x| !da_lam4.contains(x)).count();
        let c = chua_xong.iter().filter(|x| !da_lam4.contains(x)).count();
        let duoi = if da_lam4.is_empty() {
            String::new()
        } else {
            format!(" (bỏ {} hồ sơ đã làm — Biểu 1)", da_lam4.len())
        };
        let chon_cau = if lai > 0 {
            format!(" + {lai} hồ sơ chọn OCR lại")
        } else {
            String::new()
        };
        let cau = if ep {
            let tat_ca = if da_lam4.is_empty() { "tất cả " } else { "" };
            format!(
                "Đơn vị có {nn} hồ sơ — Ép chạy lại: OCR lại {tat_ca}{} hồ sơ (cả {m} đã OCR){duoi}; kết quả cũ của phiên {ma_phien} dời vào \
                 dot/{ma_phien}/_cu_<giờ>/ (không xóa)",
                nn - da_lam4.len()
            )
        } else if k == 0 && c == 0 && lai == 0 {
            format!(
                "Đơn vị có {nn} hồ sơ, {m} đã OCR — không có hồ sơ nào cần OCR{duoi}; ▶ Chạy chỉ bù bảng rà soát / tổng kết còn thiếu, không \
                 OCR, không tốn hạn mức"
            )
        } else if c > 0 {
            format!(
                "Đơn vị có {nn} hồ sơ, {m} đã OCR ({c} chưa OCR xong) — lần này OCR {k} hồ sơ chưa OCR + {c} hồ sơ OCR lại{chon_cau}{duoi}"
            )
        } else {
            format!("Đơn vị có {nn} hồ sơ, {m} đã OCR — lần này OCR {k} hồ sơ chưa OCR{chon_cau}{duoi}")
        };
        ra.ma_ocr_lai = Some(xep_casefold(lai_duoc));
        ra.ma_pdf_moi = Some(xep_casefold(thay));
        ra.o_so = Some(o_so);
        ra.cau = Some(cau + ".");
    }
    kn.tra(&ra).await
}

/// Nhánh đơn ĐKĐĐ: config.tinh_trang_ddk_tu_tep + commands.tom_tat_ddk.
#[allow(clippy::too_many_arguments)]
async fn ddk(
    kn: &mut PgConnection,
    id: i64,
    don_vi: String,
    ma_phien: String,
    ma_xa: String,
    files: &[String],
    co_ket_qua: bool,
    ghi_de: bool,
) -> Kq<Ddk> {
    use cau_hinh::nguon::{THU_MUC_ANH_DA_GHEP, THU_MUC_BO_QUA};
    let thu_muc = format!("dau_vao/bieu_mau_da_ky/{don_vi}");
    let mut roi: Vec<String> = Vec::new();
    let mut dem: TuDien<usize> = TuDien::default();
    for rel in files {
        let rel = rel.replace('\\', "/");
        let mut phan = rel.split('/');
        let dau = phan.next().unwrap_or_default();
        let con: Vec<&str> = phan.collect();
        let Some(cuoi) = con.last() else {
            if !dau.starts_with('.') && !dau.starts_with("~$") {
                roi.push(dau.to_string());
            }
            continue;
        };
        if dau.starts_with(['_', '.']) {
            continue;
        }
        let tinh = !cuoi.starts_with('.')
            && !cuoi.starts_with("~$")
            && !con.iter().any(|c| matches!(*c, "_goc" | THU_MUC_ANH_DA_GHEP | THU_MUC_BO_QUA))
            && (cuoi.to_lowercase().ends_with(".pdf") || la_anh(cuoi));
        match dem.sua(dau) {
            Some(x) => *x += usize::from(tinh),
            None => dem.dat(dau, usize::from(tinh)),
        }
    }
    let ho_so: Vec<&String> = dem.cac().iter().filter(|(_, n)| *n > 0).map(|(t, _)| t).collect();
    let co_ma: Vec<String> = ho_so
        .iter()
        .filter(|t| la_ma_ddk(t) || t.starts_with(MA_TAM_TIEN_TO))
        .map(|t| (*t).clone())
        .collect();
    let da = if co_ma.is_empty() {
        HashMap::new()
    } else {
        da_ocr_cua(kn, id, &co_ma).await?
    };
    let so_da_ocr = co_ma.iter().filter(|t| da.contains_key(&khoa_ma_ho_so(t))).count();
    let chua_ocr = ho_so.len() - so_da_ocr;
    let co_ep = so_da_ocr > 0 || co_ket_qua;
    let mut ra = Ddk {
        loai: "ddk",
        don_vi,
        phien: ma_phien,
        co_ho_so: !ho_so.is_empty(),
        co_the_ep: co_ep,
        ma_xa,
        so_roi: roi.len(),
        roi: roi.into_iter().take(5).collect(),
        thu_muc,
        o_so: None,
        cau: None,
    };
    if !ho_so.is_empty() {
        let ep = ghi_de && co_ep;
        let n_lam = if ep { ho_so.len() } else { chua_ocr };
        ra.o_so = Some(vec![
            o("Hồ sơ", ho_so.len(), None),
            o("Đã OCR", so_da_ocr, None),
            o("Chờ OCR", n_lam, None),
        ]);
        ra.cau = Some(format!(
            "Thôn có {} hồ sơ đơn, {so_da_ocr} đã OCR — lần này OCR {n_lam} hồ sơ{}.",
            ho_so.len(),
            if ep { " (ép chạy lại)" } else { "" }
        ));
    }
    Ok(ra)
}
