//! `thong_bao_kq.xuat` (Bước 5 [7]) phần tính: thông báo của mọi hồ sơ đơn ĐKĐĐ trong báo cáo. Đọc sổ, ghi file, in dòng là việc của
//! người gọi; chữ in ra và tóm tắt giống bản Python.

use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::{Kq, Loi, ma, py, quy_tac};

use crate::chu::{SO_TB, ngay_chu};
use crate::so_tb::{self, Tra, bu_o_trong, cap_so, chu, du_lieu_don, du_lieu_dong, khoang};
use crate::thong_bao::{gop, tao_thong_bao};
use crate::{MacDinh, TaiLieu};

pub struct DauVao<'a> {
    /// dòng BIEU 01 theo thứ tự STT
    pub rows: &'a [Tu],
    /// tên file báo cáo
    pub bao_cao: &'a str,
    /// sổ số đã cấp (so_tb::doc_so)
    pub so_ds: &'a [Tu],
    /// đơn đã lưu (so_tb::don_da_luu)
    pub da_luu: &'a [(String, Tu)],
    pub ngay: Ngay,
    pub so_dau: Option<i64>,
    pub tra: Tra<'a>,
    /// giờ ghi vào sổ (`datetime.now().isoformat(timespec='seconds')`)
    pub luc: &'a str,
    pub md: &'a MacDinh,
}

/// Kết quả: file để ghi (None: không có gì để ghi), số mới cấp, dòng in (sau khi ghi xong file), tóm tắt cho _kiem.json.
pub struct Xuat {
    pub tep: Option<(String, TaiLieu)>,
    pub cap: Vec<Tu>,
    pub dong: Vec<String>,
    pub tom_tat: Tu,
}

fn tom(ds: Vec<(&'static str, V)>) -> Tu {
    Tu(ds.into_iter().map(|(k, v)| (k.into(), v)).collect())
}

fn dem(n: usize) -> V {
    V::So(i64::try_from(n).unwrap_or(i64::MAX))
}

/// Các dòng thửa của một thông báo: bảng thửa (nhiều thửa) hay chính ô đơn.
fn cac_thua_cua<'a>(mau: &str, d: &'a Tu) -> Kq<Vec<&'a Tu>> {
    if mau != "nnN" {
        return Ok(vec![d]);
    }
    let Some(v) = d.lay("cac_thua").filter(|v| v.co()) else {
        return Ok(Vec::new());
    };
    let dong = |t: &'a V| match t.that() {
        V::Tu(t) => Ok(t),
        _ => Err(Loi::KhongChac("dòng thửa không phải dict")),
    };
    v.ds()?.iter().map(dong).collect()
}

/// `bu_o_trong` cho từng thửa của đơn đã lưu.
fn bu_don(mau: &str, d: &mut Tu, tra: Tra) -> Kq<i64> {
    if mau != "nnN" {
        return Ok(i64::from(bu_o_trong(d, Some(tra), (None, None))?));
    }
    let mut n = 0;
    if let Some((_, V::Ds(ds))) = d.0.iter_mut().find(|(k, _)| k == "cac_thua") {
        for t in ds {
            let V::Tu(t) = t else {
                return Err(Loi::KhongChac("dòng thửa không phải dict"));
            };
            n += i64::from(bu_o_trong(t, Some(tra), (None, None))?);
        }
    }
    Ok(n)
}

fn co_chu(v: Option<&V>) -> Kq<bool> {
    Ok(!py::cat(&chu(v)?).is_empty())
}

pub fn xuat(v: &DauVao) -> Kq<Xuat> {
    // hồ sơ đơn theo thứ tự gặp
    let mut theo_ma: Vec<(String, Vec<&Tu>)> = Vec::new();
    for r in v.rows {
        if quy_tac::la_dong_ddk(r)? {
            let m = r
                .lay("_ma_ho_so")
                .and_then(V::chu)
                .ok_or(Loi::KhongChac("dòng không có mã hồ sơ"))?;
            match theo_ma.iter_mut().find(|x| x.0 == m) {
                Some(x) => x.1.push(r),
                None => theo_ma.push((m.to_string(), vec![r])),
            }
        }
    }
    if theo_ma.is_empty() {
        return Ok(Xuat {
            tep: None,
            cap: Vec::new(),
            dong: vec![
                "   - báo cáo không có hồ sơ đơn ĐKĐĐ — không có thông báo (hồ sơ đã có GCN không cần thông báo kết quả đăng ký)"
                    .to_string(),
            ],
            tom_tat: tom(vec![("ho_so", V::So(0))]),
        });
    }
    let cac_ma: Vec<String> = theo_ma.iter().map(|x| x.0.clone()).collect();
    let so = cap_so(v.so_ds, &cac_ma, v.ngay, v.so_dau)?;
    let (mut docs, mut ok) = (Vec::new(), Vec::new());
    let (mut tu_don, mut bu_loai) = (0usize, 0i64);
    let (mut loi, mut con_trong) = (Vec::new(), Vec::new());
    for ((m, dong), (_, s, moi)) in theo_ma.iter().zip(&so.muc) {
        let khoa = ma::khoa_ma_ho_so(m);
        let luu = match v.da_luu.iter().find(|x| x.0 == khoa) {
            Some((_, r)) => du_lieu_don(r)?,
            None => None,
        };
        let co_don = luu.is_some();
        let (mau, d, ngay_dk) = match luu {
            Some((mau, mut d, ngay_dk)) => {
                bu_loai += bu_don(&mau, &mut d, v.tra)?;
                (mau, d, ngay_dk)
            }
            None => {
                let (mau, d, bu) = du_lieu_dong(dong, Some(v.tra))?;
                bu_loai += bu;
                (mau.to_string(), d, String::new())
            }
        };
        let so_tb = match s.lay("so") {
            Some(V::So(n)) => *n,
            _ => return Err(Loi::KhongChac("mục sổ thiếu số")),
        };
        for t in cac_thua_cua(&mau, &d)? {
            if co_chu(t.lay("thua"))? && !co_chu(t.lay("loai_dat"))? {
                con_trong.push(format!("{m} (số {so_tb})"));
                break;
            }
        }
        let ngay_tb = match s.lay("ngay") {
            Some(V::Chu(x)) => so_tb::ngay_iso(x)?.unwrap_or(v.ngay),
            Some(_) => v.ngay,
            None => return Err(Loi::KhongChac("mục sổ thiếu ngày")),
        };
        let tb = tom(vec![
            ("so", V::Chu(so_tb.to_string())),
            ("ngay", V::Ngay(ngay_tb)),
            ("ngay_dk", V::Chu(ngay_dk)),
        ]);
        match tao_thong_bao(&mau, &d, &tb, v.md) {
            Ok(t) => {
                docs.push(t);
                ok.push((m, s, *moi, dong));
                tu_don += usize::from(co_don);
            }
            Err(Loi::GiaTri(e)) => loi.push(format!("{m}: ValueError: {e}")),
            Err(e) => return Err(e),
        }
    }
    let chi_tiet = |dong: &mut Vec<String>, ds: &[String]| dong.extend(ds.iter().map(|x| format!("      ↳ {x}")));
    if docs.is_empty() {
        let mut dong = vec!["   ⚠ Không dựng được thông báo nào:".to_string()];
        chi_tiet(&mut dong, &loi);
        return Ok(Xuat {
            tep: None,
            cap: Vec::new(),
            dong,
            tom_tat: tom(vec![("ho_so", dem(theo_ma.len())), ("loi", loi.into())]),
        });
    }
    let ten = so_tb::ten_file(v.bao_cao);
    let (mut cap, mut giu, mut cac_so) = (Vec::new(), Vec::new(), Vec::new());
    for (_, s, moi, dong) in &ok {
        if *moi {
            let mut c = (*s).clone();
            let phien = match dong.first().and_then(|r| r.lay("_phien")) {
                Some(p) => p.str_hoac()?,
                None => String::new(),
            };
            c.dat("phien", phien);
            c.dat("tep", ten.as_str());
            c.dat("luc", v.luc);
            if let Some(V::So(n)) = s.lay("so") {
                cac_so.push(*n);
            }
            cap.push(c);
        } else {
            let mut g = Tu::default();
            for k in ["nam", "so", "ma", "ngay", "phien"] {
                if let Some(x) = s.lay(k) {
                    g.dat(k, x.clone());
                }
            }
            giu.push(V::Tu(g));
        }
    }
    let dung_lai = giu.len();
    let mut dong = vec![format!("   ✓ {} thông báo → {ten}", docs.len())];
    if let Some(d) = dong.first_mut() {
        if !cap.is_empty() {
            *d += &format!("; cấp mới số {}/{SO_TB} ngày {}", khoang(&cac_so), ngay_chu(v.ngay)?);
        }
        if dung_lai > 0 {
            *d += &format!("; {dung_lai} hồ sơ đã có số từ lần xuất trước — giữ số và ngày cũ");
        }
    }
    dong.push(format!(
        "   - {tu_don} hồ sơ lấy thông tin từ đơn đã lưu ở trang Nhập đơn, {} hồ sơ theo bảng rà soát (đơn giấy)",
        docs.len() - tu_don
    ));
    if bu_loai > 0 {
        dong.push(format!(
            "   - {bu_loai} thửa trống loại đất (Z / ô Mục đích của đơn) → lấy mục đích theo danh sách phân loại Bước 1"
        ));
    }
    if !con_trong.is_empty() {
        let n = con_trong.len();
        dong.push(format!(
            "   ⚠ {n} thông báo còn thửa trống mục đích sử dụng (không có loại đất, không có trong danh sách Bước 1) — điền \
             Z trong bảng rà soát (đơn đã lưu: ô Mục đích ở trang Nhập đơn) rồi xuất lại:"
        ));
        chi_tiet(&mut dong, con_trong.get(..30).unwrap_or(&con_trong));
        if n > 30 {
            chi_tiet(&mut dong, &[format!("… và {} thông báo khác", n - 30)]);
        }
    }
    if !so.bo_qua.is_empty() {
        dong.push(format!("   - bỏ qua số đã cấp trước: {}", khoang(&so.bo_qua)));
    }
    if !loi.is_empty() {
        dong.push(format!("   ⚠ {} hồ sơ không dựng được thông báo (không cấp số):", loi.len()));
        chi_tiet(&mut dong, &loi);
    }
    let tom_tat = tom(vec![
        ("tep", V::from(ten.as_str())),
        ("ho_so", dem(docs.len())),
        ("ngay", V::Chu(v.ngay.iso())),
        ("cap", V::Ds(cap.iter().cloned().map(V::Tu).collect())),
        ("dung_lai", dem(dung_lai)),
        ("giu_so", V::Ds(giu)),
        ("tu_don_da_luu", dem(tu_don)),
        ("loai_dat_buoc_1", V::So(bu_loai)),
        ("con_trong_muc_dich", dem(con_trong.len())),
        ("loi", loi.into()),
    ]);
    let docs: Vec<&TaiLieu> = docs.iter().collect();
    Ok(Xuat {
        tep: Some((ten, gop(&docs)?)),
        cap,
        dong,
        tom_tat,
    })
}
