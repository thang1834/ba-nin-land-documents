//! Gộp `manifest.json` / `tong_ket.json` của phiên OCR theo đơn vị sau một lần chạy (`4_ocr_processor.gop_manifest`, `gop_tong_ket`,
//! `tong_ket`) và sổ đếm lời gọi model (`llm_ocr.add_counters`). Chỉ tính trong bộ nhớ: người gọi đọc file cũ, ghi file mới.

use std::collections::HashSet;

use cau_hinh::Loi;
use cau_hinh::json::{J, Tu as JTu};
use chrono::{DateTime, Local};
use loi::gia::{Tu, V};
use loi::py::lam_tron;

use crate::{Docs, Hong, Muc, TRANG_KEYS, du};

/// `datetime.isoformat(timespec='seconds')`
pub fn gio(t: &DateTime<Local>) -> String {
    t.format("%Y-%m-%dT%H:%M:%S").to_string()
}

/// `int(v or 0)` của tong_ket cũ; dạng bản Python chết / chưa chắc → None
pub fn int_py(v: Option<&J>) -> Option<i64> {
    match v {
        None => Some(0),
        Some(x) if !x.co() => Some(0),
        Some(J::Nguyen(n)) => Some(*n),
        Some(J::Dung(b)) => Some(i64::from(*b)),
        Some(J::Thuc(x)) if x.is_finite() => Some(x.trunc() as i64),
        Some(J::Chu(s)) => {
            let t = s.trim();
            t.parse::<i64>()
                .ok()
                .filter(|_| t.bytes().all(|b| b.is_ascii_digit() || b == b'-' || b == b'+'))
        }
        _ => None,
    }
}

/// `cong_dem(a, b)`: a += b — số cộng số (float làm tròn 1 chữ số như `round(x, 1)`), dict cộng đệ quy (`theo_model`); b không phải
/// dict, giá trị không phải số / dict thì bỏ qua.
pub fn cong_dem(a: &mut JTu, b: Option<&J>) {
    let Some(J::Tu(b)) = b else { return };
    for (k, v) in &b.0 {
        match v {
            J::Tu(_) => {
                if a.lay(k).is_none() {
                    a.dat(k, J::Tu(JTu::default()));
                }
                if let Some((_, J::Tu(con))) = a.0.iter_mut().find(|(x, _)| x == k) {
                    cong_dem(con, Some(v));
                }
            }
            J::Nguyen(n) => match a.lay(k) {
                None => a.dat(k, J::Nguyen(*n)),
                Some(J::Nguyen(c)) => {
                    let t = c.saturating_add(*n);
                    a.dat(k, J::Nguyen(t));
                }
                Some(J::Thuc(c)) => {
                    let t = lam_tron(c + *n as f64, 1);
                    a.dat(k, J::Thuc(t));
                }
                Some(_) => {}
            },
            J::Thuc(x) => {
                let c = match a.lay(k) {
                    None => 0.0,
                    Some(J::Nguyen(c)) => *c as f64,
                    Some(J::Thuc(c)) => *c,
                    Some(_) => continue,
                };
                a.dat(k, J::Thuc(lam_tron(c + x, 1)));
            }
            _ => {}
        }
    }
}

/// `tong_ket(...)` (một chỗ cho chạy OCR và dựng lại)
#[allow(clippy::too_many_arguments)]
pub fn tong_ket(
    dot: &str,
    dia_ban: &str,
    trang_thai: &[&str],
    nhom: &[(bool, bool)],
    rows: &[Tu],
    stats: &[i64; 9],
    llm: &JTu,
    env: J,
    t: Option<(DateTime<Local>, DateTime<Local>)>,
    ghi_chu: &str,
    ho_so_loi: &[(String, String)],
) -> Result<JTu, Hong> {
    let dem_tt = |x: &str| J::Nguyen(i64::try_from(trang_thai.iter().filter(|s| **s == x).count()).unwrap_or(0));
    let so = |n: usize| J::Nguyen(i64::try_from(n).unwrap_or(0));
    let mut du_cdij = 0;
    for r in rows {
        du_cdij += usize::from(du(r)?);
    }
    let co_van_de = rows.iter().filter(|r| r.lay("_issues").is_some_and(V::co)).count();
    let mut d = JTu::default();
    d.dat("batch_id", dot);
    d.dat("dot", dot);
    d.dat("dia_ban", dia_ban);
    d.dat("thoi_gian", gio(&Local::now()));
    d.dat("moi_truong", env);
    d.dat("pdf_hop_le", dem_tt("ok"));
    d.dat("pdf_bo_qua", dem_tt("bo_qua"));
    d.dat("pdf_loi", dem_tt("loi"));
    d.dat("ho_so", so(nhom.len()));
    for (k, v) in TRANG_KEYS.iter().zip(stats) {
        d.dat(k, J::Nguyen(*v));
    }
    d.dat("ho_so_du_gcn_gt", so(nhom.iter().filter(|g| g.0 && g.1).count()));
    d.dat("ho_so_chi_gcn", so(nhom.iter().filter(|g| g.0 && !g.1).count()));
    d.dat("ho_so_chi_gt", so(nhom.iter().filter(|g| g.1 && !g.0).count()));
    d.dat("ocr_bat_dau", t.map(|x| gio(&x.0)).unwrap_or_default());
    d.dat("ocr_ket_thuc", t.map(|x| gio(&x.1)).unwrap_or_default());
    // round((t1 - t0).total_seconds()): làm tròn nửa chẵn
    let giay = t.map_or(0, |x| {
        let s = (x.1 - x.0).num_microseconds().unwrap_or(0) as f64 / 1e6;
        let r = s.round();
        let r = if (s - s.trunc()).abs() == 0.5 && r % 2.0 != 0.0 {
            r - s.signum()
        } else {
            r
        };
        r as i64
    });
    d.dat("ocr_tong_giay", J::Nguyen(giay));
    d.dat("dong_sau_tach", so(rows.len()));
    d.dat("du_CDIJ", so(du_cdij));
    d.dat("can_bo_sung", so(rows.len() - du_cdij));
    d.dat("dong_co_van_de", so(co_van_de));
    if !llm.0.is_empty() {
        d.dat("llm", J::Tu(llm.clone()));
    }
    if !ghi_chu.is_empty() {
        d.dat("ghi_chu", ghi_chu);
    }
    if !ho_so_loi.is_empty() {
        d.dat(
            "ho_so_loi",
            J::Tu(JTu(ho_so_loi.iter().map(|(k, v)| (k.clone(), J::Chu(v.clone()))).collect())),
        );
    }
    Ok(d)
}

/// `gop_manifest(cu, entries_moi, entries_nguon, dot, don_vi, nguon, env, lan)` (không `bo_ma`: bản Rust chưa OCR lại): mục cũ giữ
/// nguyên (mục cùng đường dẫn được thay), thêm mục vừa tiếp nhận (`moi`); mục 'bo_qua' không đường dẫn của nguồn (`nguon_bo`) chỉ giữ
/// của lần này. `thu_muc`: thư mục `ho_so/` của phiên; `lan`: bản ghi lần chạy (thêm vào 'lan_chay').
#[allow(clippy::too_many_arguments)]
pub fn gop_manifest(
    cu: Option<&J>,
    moi: &[Muc],
    nguon_bo: &[Muc],
    dot: &str,
    dia_ban: &str,
    don_vi: &str,
    nguon: &str,
    thu_muc: &str,
    env: J,
    lan: Option<&J>,
) -> JTu {
    let luc = gio(&Local::now());
    let khoa_e = |e: &J| -> (String, String) {
        (
            loi::py::casefold(&J::str_hoac(e.lay("duong_dan")).replace('\\', "/")),
            J::str_hoac(e.lay("ten_file")),
        )
    };
    let moi_j: Vec<J> = moi.iter().map(Muc::json).collect();
    let k_moi: HashSet<(String, String)> = moi_j.iter().filter(|e| e.lay("duong_dan").is_some_and(J::co)).map(khoa_e).collect();
    let rong = J::Tu(JTu::default());
    let cu_j = cu.unwrap_or(&rong);
    let mut files: Vec<J> = cu_j
        .lay("files")
        .and_then(J::ds)
        .unwrap_or_default()
        .iter()
        .filter(|e| e.lay("duong_dan").is_some_and(J::co) && !k_moi.contains(&khoa_e(e)))
        .cloned()
        .collect();
    files.extend(moi_j);
    files.extend(nguon_bo.iter().map(Muc::json));
    let mut lan_chay: Vec<J> = cu_j.lay("lan_chay").and_then(J::ds).map(<[J]>::to_vec).unwrap_or_default();
    let mut mf = JTu::default();
    mf.dat("batch_id", dot);
    mf.dat("dot", dot);
    mf.dat("dia_ban", dia_ban);
    mf.dat("don_vi", don_vi);
    mf.dat("nguon", nguon);
    mf.dat("thu_muc", thu_muc);
    mf.dat(
        "thoi_gian",
        cu_j.lay("thoi_gian").filter(|x| x.co()).cloned().unwrap_or(J::Chu(luc.clone())),
    );
    mf.dat("cap_nhat", luc);
    mf.dat("moi_truong", env);
    mf.dat("files", J::Ds(files));
    if let Some(l) = lan {
        lan_chay.push(l.clone());
    }
    mf.dat("lan_chay", J::Ds(lan_chay));
    mf
}

/// Kết quả lần chạy này cho [`gop_tong_ket`].
pub struct LanMoi<'a> {
    /// mã hồ sơ lần này đã thử OCR (`da_thu`)
    pub da_thu: &'a [&'a str],
    /// dòng mới (`rows_moi`)
    pub rows: &'a [Tu],
    /// số trang theo `TRANG_KEYS` (`stats_moi`)
    pub dem: &'a [i64; 9],
    /// sổ đếm lời gọi model của lần này
    pub llm: &'a JTu,
    pub t0: DateTime<Local>,
    pub t1: DateTime<Local>,
    /// {mã: lý do} hồ sơ lỗi lần này (`ho_so_loi_moi`)
    pub ho_so_loi: &'a [(String, String)],
    /// {mã: số trang chưa OCR được} (`chua_xong_moi`)
    pub chua_xong: &'a [(String, i64)],
}

/// `gop_tong_ket(cu, dot, entries, groups, rows_moi, stats_moi, env, t0, t1, ho_so_loi_moi, da_thu, lan, them, chua_xong_moi)` (không
/// `hs_lam_lai` / `ocr_lai_moi` / `xong_tu_json`: bản Rust chưa OCR lại, chưa bù từ JSON): phần theo file / hồ sơ tính lại từ manifest gộp
/// (`entries`, `groups`); số trang / dòng = cũ + lần này, trừ dòng chờ cũ của hồ sơ lần này thử lại; giờ OCR cộng dồn; `ho_so_loi` = cũ
/// chưa thử lại + lỗi lần này; `ho_so_chua_xong` = cũ chưa thử lại + lần này; `them` ghi đè cuối (trước `lan_chay`). Trả (tong_ket,
/// `ho_so_loi` đã gộp).
#[allow(clippy::too_many_arguments)]
pub fn gop_tong_ket(
    cu: Option<&J>,
    dot: &str,
    dia_ban: &str,
    entries: &[Muc],
    groups: &[(String, Docs)],
    env: J,
    l: &LanMoi,
    them: &JTu,
    lan: Option<&J>,
) -> Result<(JTu, Vec<(String, String)>), Hong> {
    let co_g = |m: &str| groups.iter().any(|g| g.0 == m);
    let rong = J::Tu(JTu::default());
    let cu_tk = cu.unwrap_or(&rong);
    let da_thu: HashSet<&str> = l.da_thu.iter().copied().collect();
    let loi_cu: Vec<(String, J)> = cu_tk.lay("ho_so_loi").and_then(J::tu).map(|t| t.0.clone()).unwrap_or_default();
    let mut loi: Vec<(String, String)> = Vec::new();
    for (m, v) in &loi_cu {
        if !da_thu.contains(m.as_str()) && co_g(m) {
            loi.push((
                m.clone(),
                v.chu()
                    .map(str::to_string)
                    .ok_or(Hong::Loi(Loi::Khac("TypeError", "ho_so_loi lạ".into())))?,
            ));
        }
    }
    for (m, v) in l.ho_so_loi {
        match loi.iter_mut().find(|x| &x.0 == m) {
            Some(x) => x.1 = v.clone(),
            None => loi.push((m.clone(), v.clone())),
        }
    }
    let tt: Vec<&str> = entries.iter().map(|e| e.trang_thai.as_str()).collect();
    let nh: Vec<(bool, bool)> = groups.iter().map(|g| (!g.1.gcn.is_empty(), !g.1.gt.is_empty())).collect();
    let mut tk = tong_ket(dot, dia_ban, &tt, &nh, l.rows, l.dem, l.llm, env, Some((l.t0, l.t1)), "", &loi)?;
    let mut tru = 0i64; // dòng chờ cũ của hồ sơ lần này thử lại
    for (m, _) in &loi_cu {
        if da_thu.contains(m.as_str()) && co_g(m) {
            tru += 1;
        }
    }
    for k in ["dong_sau_tach", "du_CDIJ", "can_bo_sung", "dong_co_van_de"]
        .iter()
        .chain(TRANG_KEYS.iter())
    {
        let a = match tk.lay(k) {
            Some(J::Nguyen(n)) => *n,
            _ => 0,
        };
        let b = int_py(cu_tk.lay(k)).ok_or(Hong::Loi(Loi::Khac("ValueError", "tong_ket cũ có số dạng lạ".into())))?;
        tk.dat(k, J::Nguyen(a + b));
    }
    // số đếm lời gọi model: cộng dồn mọi lần chạy của phiên (`cu.get('llm') or tk.get('llm')` của gop_tong_ket)
    if cu_tk.lay("llm").is_some_and(J::co) || tk.lay("llm").is_some_and(J::co) {
        let mut gop = JTu::default();
        cong_dem(&mut gop, cu_tk.lay("llm"));
        cong_dem(&mut gop, tk.lay("llm"));
        tk.dat("llm", J::Tu(gop));
    }
    for k in ["dong_sau_tach", "can_bo_sung", "dong_co_van_de"] {
        if let Some(J::Nguyen(n)) = tk.lay(k).cloned() {
            tk.dat(k, J::Nguyen(n - tru));
        }
    }
    if da_thu.is_empty() {
        tk.dat(
            "ocr_ket_thuc",
            cu_tk
                .lay("ocr_ket_thuc")
                .filter(|x| x.co())
                .cloned()
                .unwrap_or(J::Chu(String::new())),
        );
    }
    if let Some(x) = cu_tk.lay("ocr_bat_dau").filter(|x| x.co()) {
        tk.dat("ocr_bat_dau", x.clone());
    }
    let giay_moi = match tk.lay("ocr_tong_giay") {
        Some(J::Nguyen(n)) if !da_thu.is_empty() => *n,
        _ => 0,
    };
    let giay_cu = int_py(cu_tk.lay("ocr_tong_giay")).ok_or(Hong::Loi(Loi::Khac("ValueError", "ocr_tong_giay lạ".into())))?;
    tk.dat("ocr_tong_giay", J::Nguyen(giay_cu + giay_moi));
    let mut cx: Vec<(String, J)> = cu_tk
        .lay("ho_so_chua_xong")
        .and_then(J::tu)
        .map(|t| {
            t.0.iter()
                .filter(|(m, _)| !da_thu.contains(m.as_str()) && co_g(m))
                .cloned()
                .collect()
        })
        .unwrap_or_default();
    for (m, n) in l.chua_xong {
        match cx.iter_mut().find(|x| &x.0 == m) {
            Some(x) => x.1 = J::Nguyen(*n),
            None => cx.push((m.clone(), J::Nguyen(*n))),
        }
    }
    if !cx.is_empty() {
        tk.dat("ho_so_chua_xong", J::Tu(JTu(cx)));
    }
    for (k, v) in &them.0 {
        tk.dat(k, v.clone());
    }
    let mut lc: Vec<J> = cu_tk.lay("lan_chay").and_then(J::ds).map(<[J]>::to_vec).unwrap_or_default();
    if let Some(x) = lan {
        lc.push(x.clone());
    }
    tk.dat("lan_chay", J::Ds(lc));
    Ok((tk, loi))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn so(t: &JTu, k: &str) -> Option<i64> {
        match t.lay(k) {
            Some(J::Nguyen(n)) => Some(*n),
            _ => None,
        }
    }

    fn muc(ten: &str, ma: &str, loai: &str) -> Muc {
        Muc {
            ten_file: ten.into(),
            duong_dan: format!("{ma}/{ten}"),
            ma_ho_so: ma.into(),
            loai: loai.into(),
            trang_thai: "ok".into(),
            ..Muc::default()
        }
    }

    #[test]
    fn int_py_nhu_python() {
        assert_eq!(int_py(None), Some(0));
        assert_eq!(int_py(Some(&J::Chu(String::new()))), Some(0));
        assert_eq!(int_py(Some(&J::Nguyen(7))), Some(7));
        assert_eq!(int_py(Some(&J::Thuc(2.9))), Some(2));
        assert_eq!(int_py(Some(&J::Chu(" 12 ".into()))), Some(12));
        assert_eq!(int_py(Some(&J::Chu("1_2".into()))), None);
        assert_eq!(int_py(Some(&J::Ds(vec![J::Nguyen(1)]))), None);
    }

    #[test]
    fn cong_dem_cong_de_quy() {
        let mut a = JTu::default();
        let mut b = JTu::default();
        b.dat("goi", J::Nguyen(2));
        b.dat("giay", J::Thuc(1.25));
        let mut m = JTu::default();
        m.dat("goi", J::Nguyen(2));
        b.dat("theo_model", J::Tu(m));
        cong_dem(&mut a, Some(&J::Tu(b.clone())));
        cong_dem(&mut a, Some(&J::Tu(b)));
        cong_dem(&mut a, Some(&J::Chu("x".into())));
        assert_eq!(so(&a, "goi"), Some(4));
        assert!(matches!(a.lay("giay"), Some(J::Thuc(x)) if (*x - 2.5).abs() < 1e-9));
        assert_eq!(a.lay("theo_model").and_then(J::tu).and_then(|t| so(t, "goi")), Some(4));
    }

    #[test]
    fn gop_manifest_thay_muc_cung_duong_dan() {
        let cu_muc = |ten: &str, ma: &str| {
            let mut m = muc(ten, ma, "GCN");
            m.sha256 = "cu".into();
            m.json()
        };
        let mut cu = JTu::default();
        cu.dat("thoi_gian", "2026-11-01T08:00:00");
        cu.dat("files", J::Ds(vec![cu_muc("A_GCN.pdf", "A"), cu_muc("B_GCN.pdf", "B")]));
        cu.dat("lan_chay", J::Ds(vec![J::Nguyen(1)]));
        let moi = [muc("a_gcn.pdf", "A", "GCN")];
        let mut moi0 = moi[0].clone();
        moi0.duong_dan = "a/A_GCN.PDF".into(); // khóa casefold + '/' trùng mục cũ A
        moi0.ten_file = "A_GCN.pdf".into();
        let bo = [Muc {
            ten_file: "x.zip".into(),
            trang_thai: "bo_qua".into(),
            ..Muc::default()
        }];
        let mf = gop_manifest(
            Some(&J::Tu(cu)),
            &[moi0],
            &bo,
            "p",
            "db",
            "dv",
            "N",
            "H",
            J::Tu(JTu::default()),
            Some(&J::Nguyen(2)),
        );
        let files = mf.lay("files").and_then(J::ds).unwrap_or_default();
        let ten: Vec<String> = files.iter().map(|e| J::str_hoac(e.lay("ten_file"))).collect();
        assert_eq!(ten, ["B_GCN.pdf", "A_GCN.pdf", "x.zip"]);
        assert_eq!(J::str_hoac(mf.lay("thoi_gian")), "2026-11-01T08:00:00");
        assert_eq!(mf.lay("lan_chay").and_then(J::ds).map(<[J]>::len), Some(2));
        // không có manifest cũ, không lần chạy
        let mf = gop_manifest(None, &moi, &[], "p", "db", "dv", "N", "H", J::Tu(JTu::default()), None);
        assert_eq!(J::str_hoac(mf.lay("thoi_gian")), J::str_hoac(mf.lay("cap_nhat")));
        assert_eq!(mf.lay("lan_chay").and_then(J::ds).map(<[J]>::len), Some(0));
    }

    #[test]
    fn gop_tong_ket_cong_don() {
        let entries = [
            muc("A_GCN.pdf", "A", "GCN"),
            muc("B_GCN.pdf", "B", "GCN"),
            muc("B_GT.pdf", "B", "GT"),
        ];
        let groups = crate::nhom_ho_so(&entries);
        let mut cu = JTu::default();
        cu.dat("dong_sau_tach", J::Nguyen(3));
        cu.dat("can_bo_sung", J::Nguyen(3));
        cu.dat("trang_ok", J::Chu("4".into()));
        cu.dat("ocr_bat_dau", "2026-11-01T08:00:00");
        cu.dat("ocr_tong_giay", J::Nguyen(100));
        let mut hl = JTu::default();
        hl.dat("A", "lỗi cũ A");
        hl.dat("Z", "không còn trong manifest");
        cu.dat("ho_so_loi", J::Tu(hl));
        let mut cx = JTu::default();
        cx.dat("A", J::Nguyen(2));
        cu.dat("ho_so_chua_xong", J::Tu(cx));
        let rows = [Tu(vec![("_phan_loai".into(), V::Chu("Đủ".into()))])];
        let mut dem = [0i64; 9];
        dem[0] = 2;
        let t0 = Local::now();
        let l = LanMoi {
            da_thu: &["A"],
            rows: &rows,
            dem: &dem,
            llm: &JTu::default(),
            t0,
            t1: t0,
            ho_so_loi: &[],
            chua_xong: &[],
        };
        let mut them = JTu::default();
        them.dat("don_vi", "Thôn Thử");
        let (tk, loi) = gop_tong_ket(
            Some(&J::Tu(cu)),
            "p",
            "db",
            &entries,
            &groups,
            J::Tu(JTu::default()),
            &l,
            &them,
            Some(&J::Nguyen(1)),
        )
        .unwrap();
        assert!(loi.is_empty()); // A thử lại, Z không còn hồ sơ
        assert_eq!(so(&tk, "ho_so"), Some(2));
        assert_eq!(so(&tk, "dong_sau_tach"), Some(3)); // 1 mới + 3 cũ − 1 dòng chờ của A
        assert_eq!(so(&tk, "du_CDIJ"), Some(1));
        assert_eq!(so(&tk, "can_bo_sung"), Some(2));
        assert_eq!(so(&tk, "trang_ok"), Some(6));
        assert_eq!(so(&tk, "ocr_tong_giay"), Some(100));
        assert_eq!(J::str_hoac(tk.lay("ocr_bat_dau")), "2026-11-01T08:00:00");
        assert!(tk.lay("ho_so_chua_xong").is_none());
        assert_eq!(J::str_hoac(tk.lay("don_vi")), "Thôn Thử");
        let khoa: Vec<&str> = tk.0.iter().map(|x| x.0.as_str()).collect();
        assert_eq!(khoa.last(), Some(&"lan_chay"));
        // tong_ket cũ có số dạng lạ → ValueError như bản Python
        let mut hong = JTu::default();
        hong.dat("trang_ok", J::Chu("4a".into()));
        let r = gop_tong_ket(
            Some(&J::Tu(hong)),
            "p",
            "db",
            &entries,
            &groups,
            J::Tu(JTu::default()),
            &l,
            &them,
            None,
        );
        assert!(matches!(r, Err(Hong::Loi(Loi::Khac("ValueError", _)))));
    }
}
