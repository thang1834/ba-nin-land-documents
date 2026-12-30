//! Ghép JSON hồ sơ (giá trị máy đọc) với bảng rà soát (giá trị người kiểm): `merge_review`, `ghep_bang`, `_ghep_don_vi`,
//! `bang_tao_sau`, tách đạt chuẩn.

use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

use loi::gia::{Tu, V};
use loi::py;
use loi::quy_doi::{Bang, chon_xa_cu};
use loi::quy_tac::{ap_dung_dia_chi_bddc, ap_dung_nguon_goc, classify, la_dong_ddk};

use crate::gia_tri::{co, dat_neu_chua, fmt, lay, restore_dates, sach_sau, same, so_nguyen_nho_hon, str_hoac, str_py, ten_tep, tu};
use crate::nhat_ky::NhatKy;
use crate::sai::{Kq, khong_chac};

/// `REPORT_KEYS` = chữ cột của `review.DATA_COLUMNS`
pub const REPORT_KEYS: [&str; 31] = [
    "C",
    "D",
    "E",
    "H",
    "I",
    "J",
    "K",
    "L",
    "M",
    "N",
    "O",
    "P",
    "Q",
    "R",
    "T",
    "U",
    "V",
    "W",
    "X",
    "Z",
    "AA",
    "AB",
    "AE",
    "AF",
    "AG",
    "AJ",
    "AK",
    "AL",
    "AY",
    "AZ",
    "_thoi_han",
];
pub const STATUS_CHUA: &str = "Chưa kiểm";
pub const STATUS_DA: &str = "Đã kiểm";
pub const STATUS_LOAI: &str = "Loại bỏ";
/// `review.STATUSES`
pub const STATUSES: [&str; 3] = [STATUS_CHUA, STATUS_DA, STATUS_LOAI];
/// `don_dkdd.THAT_CLASSIFICATION`
pub const PHAN_LOAI_AY: &str = "Loại 5";

/// Cấu hình địa bàn mà phần ghép cần (config đang ở địa bàn của phiên).
pub struct DiaBan<'a> {
    /// `dia_chi.commune_code`
    pub ma_xa: &'a dyn Fn(&str) -> loi::Kq<String>,
    /// `config.quy_doi_to()`; None = địa bàn chưa có bảng
    pub bang: Option<&'a Bang>,
}

/// Chỗ lệch `merge_review` gom cho `ghep_bang` báo.
#[derive(Debug, Default, Clone)]
pub struct Lech {
    pub trung_id: Vec<String>,
    pub mat_json: Vec<String>,
    /// (ID hay mã hồ sơ, giá trị ô trạng thái)
    pub trang_thai_la: Vec<(String, String)>,
}

/// `rec[k]` của dòng bảng rà soát (bốn cột nhận dạng luôn là chuỗi)
fn chu_o(rec: &Tu, k: &str) -> Kq<String> {
    match rec.lay(k) {
        Some(V::Chu(s)) => Ok(s.clone()),
        Some(_) => khong_chac("ô nhận dạng không phải chuỗi"),
        None => khong_chac("dòng rà soát thiếu cột nhận dạng"),
    }
}

/// `re.fullmatch(r'(.+)#(\d+)', s)` → (phần trước, chữ số)
pub(crate) fn tach_id_may(s: &str) -> Option<(&str, &str)> {
    if s.contains('\n') {
        return None;
    }
    let i = s.rfind('#')?;
    let (a, b) = (s.get(..i)?, s.get(i + 1..)?);
    (!a.is_empty() && !b.is_empty() && b.chars().all(py::la_d)).then_some((a, b))
}

/// `base['_issues']` để nối thêm
fn van_de(base: &mut Tu) -> Kq<&mut Vec<V>> {
    match base.0.iter_mut().find(|(k, _)| k == "_issues") {
        Some((_, V::Ds(d))) => Ok(d),
        _ => khong_chac("_issues không phải danh sách"),
    }
}

/// `merge_review` → (dòng xuất, dòng loại bỏ, số dòng chưa kiểm). `don_vi`: thôn của phiên (quy đổi tờ).
pub fn merge_review(json_rows: &[Tu], reviewed: &[Tu], db: &DiaBan, don_vi: Option<&str>, lech: &mut Lech) -> Kq<(Vec<Tu>, Vec<Tu>, i64)> {
    let mut by_id: HashMap<&str, usize> = HashMap::new();
    for (i, r) in json_rows.iter().enumerate() {
        if let Some(V::Chu(s)) = lay(r, "_id").map(V::that)
            && !s.is_empty()
        {
            by_id.insert(s, i);
        }
    }
    let (mut rows, mut removed, mut unreviewed) = (Vec::new(), Vec::new(), 0);
    *lech = Lech::default();
    let mut da_gap: HashSet<String> = HashSet::new();
    for rec in reviewed {
        let id = chu_o(rec, "_id")?;
        let ma = chu_o(rec, "_ma_ho_so")?;
        let tt = chu_o(rec, "_trang_thai")?;
        let gc = chu_o(rec, "_ghi_chu_kiem")?;
        let trung = !id.is_empty() && da_gap.contains(&id);
        da_gap.insert(id.clone());
        if trung && !lech.trung_id.contains(&id) {
            lech.trung_id.push(id.clone());
        }
        let goc = if trung {
            None
        } else {
            by_id.get(id.as_str()).and_then(|&i| json_rows.get(i))
        };
        let manual = goc.is_none();
        let mat_json = manual && !trung && tach_id_may(&id).is_some();
        let mut base = match goc {
            None => {
                if ma.is_empty() {
                    continue;
                }
                let mut b = Tu(REPORT_KEYS.iter().map(|k| ((*k).into(), V::from(""))).collect());
                let ay = match rec.lay("AY") {
                    Some(v) if v.co() => v.clone(),
                    _ => V::from(if la_dong_ddk(rec)? { PHAN_LOAI_AY } else { "Loại 4" }),
                };
                b.dat("AY", ay);
                b.dat("_ma_ho_so", ma.as_str());
                b.dat("_file_gcn", "");
                b.dat("_file_gt", "");
                b.dat("_rel", "Dòng người kiểm thêm tay");
                b.dat("_so_trang", "");
                b.dat("_issues", vec![V::from("Dòng thêm tay khi rà soát, không có giá trị máy đọc")]);
                b.dat("_fields_src", V::Tu(Tu::default()));
                b.dat("_id", if id.is_empty() { format!("{ma}#tay") } else { id.clone() });
                if mat_json {
                    b.dat("_rel", "Có ID máy nhưng không thấy JSON hồ sơ");
                    b.dat(
                        "_issues",
                        vec![V::from(format!(
                            "ID {id} của máy đọc nhưng không thấy JSON hồ sơ trong ho_so/ (bị xóa / dời, hoặc hồ sơ lỗi khi OCR): không đối \
                             chiếu được giá trị máy đọc, tên file GCN/GT trống"
                        ))],
                    );
                }
                b
            }
            Some(g) => {
                let mut b = g.clone();
                let ds = match b.lay("_issues").map(V::that) {
                    None => Vec::new(),
                    Some(V::Ds(d) | V::Bo(d)) => d.clone(),
                    Some(_) => return khong_chac("_issues không phải danh sách"),
                };
                b.dat("_issues", V::Ds(ds));
                let x = lay(&b, "X").filter(|v| v.co()).cloned().unwrap_or_else(|| V::from(""));
                dat_neu_chua(&mut b, "_dia_chi_goc", || x);
                b
            }
        };
        if tt == STATUS_LOAI {
            let ly_do = format!(
                "Loại bỏ khi rà soát{} (ID {}, {})",
                if gc.is_empty() { String::new() } else { format!(": {gc}") },
                if id.is_empty() { "thêm tay" } else { &id },
                fmt(base.lay("H"))?
            );
            removed.push(tu(vec![
                ("ma_ho_so", V::from(ma.as_str())),
                ("ten_file", base.lay("_file_gcn").cloned().unwrap_or_else(|| V::from(""))),
                ("loai", V::from("GCN")),
                ("ly_do", V::from(ly_do)),
            ]));
            continue;
        }
        if mat_json {
            lech.mat_json.push(id.clone());
        }
        let mut diffs = Vec::new();
        for c in REPORT_KEYS {
            let Some(moi) = rec.lay(c) else { continue };
            if manual && moi.trong() {
                continue;
            }
            let cu = base.lay(c).cloned().unwrap_or_else(|| V::from(""));
            if !same(&cu, moi)? {
                diffs.push(format!("{c}: {} → {}", fmt(Some(&cu))?, fmt(Some(moi))?));
                base.dat(c, moi.clone());
            }
        }
        if mat_json {
            diffs.clear();
        }
        let mut notes = Vec::new();
        if !diffs.is_empty() {
            notes.push(V::from(format!("Người kiểm sửa: {}", diffs.join("; "))));
        }
        if !gc.is_empty() {
            notes.push(V::from(format!("Ghi chú người kiểm: {gc}")));
        }
        let ds = van_de(&mut base)?;
        notes.append(ds);
        *ds = notes;
        let phan_loai = classify(&base)?;
        base.dat("_phan_loai", phan_loai.as_str());
        ap_dung_dia_chi_bddc(&mut base, db.ma_xa, db.bang, don_vi)?;
        let doi = ap_dung_nguon_goc(&base, true)?;
        for (c, _, moi) in &doi {
            base.dat(c, *moi);
        }
        for (c, cu, moi) in doi {
            let cau = format!(
                "{c} tính theo sổ đỏ/sổ hồng (ngày cấp) và loại đất: {} → {moi}",
                fmt(Some(&V::from(cu)))?
            );
            van_de(&mut base)?.push(V::from(cau));
        }
        let mut ly_do = Vec::new();
        if tt != STATUS_DA {
            unreviewed += 1;
            if STATUSES.contains(&tt.as_str()) {
                ly_do.push(STATUS_CHUA.to_string());
            } else {
                lech.trang_thai_la
                    .push((if id.is_empty() { ma } else { id.clone() }, tt.clone()));
                ly_do.push(format!("Trạng thái \"{tt}\" không hợp lệ (chỉ nhận {})", STATUSES.join(" / ")));
            }
        }
        if !phan_loai.starts_with("Đủ") {
            ly_do.push(phan_loai);
        }
        base.dat("_ly_do_chua_dat", ly_do.join("; "));
        rows.push(base);
    }
    Ok((rows, removed, unreviewed))
}

/// Kết quả ghép một phiên (dict của `ghep_bang`, thêm khóa các bước lọc ghi vào).
#[derive(Debug, Clone, Default)]
pub struct Ghep {
    /// Dòng xuất (chưa tách đạt / chưa đạt)
    pub rows: Vec<Tu>,
    pub removed: Vec<Tu>,
    pub unreviewed: i64,
    pub ra_soat: PathBuf,
    pub json_rows: Vec<Tu>,
    pub reviewed: Vec<Tu>,
    /// Trạng thái lạ, một chuỗi
    pub la: String,
    /// `g['da_lam']` (`_loc_da_lam`)
    pub da_lam: Vec<Tu>,
    /// `g['ban_giao']` (`_loc_ban_giao`)
    pub ban_giao: Vec<Tu>,
}

/// `config.la_bang_chinh` / 'ra_soat' / `ra_soat_moi_<giờ>`: mốc thời gian của tên bảng; None = tên khác
fn moc(ten: &str) -> Option<String> {
    let ten = ten_tep(Path::new(ten));
    if ten == "ra_soat" || cau_hinh::phien::la_bang_chinh(&ten) {
        return Some(String::new());
    }
    let than = ten.strip_prefix("ra_soat_moi_")?;
    let than = than.strip_suffix(".xlsx").unwrap_or(than);
    let c: Vec<char> = than.chars().collect();
    (c.len() == 15 && c.iter().enumerate().all(|(i, &x)| if i == 8 { x == '_' } else { py::la_d(x) })).then_some(than.to_string())
}

/// `bang_tao_sau`: bảng rà soát của phiên tạo SAU bảng đang dùng → tên, mới nhất trước
pub fn bang_tao_sau(dang_dung: &str, cac_ten: &[String]) -> Vec<String> {
    let Some(m0) = moc(dang_dung) else { return Vec::new() };
    let mut ra: Vec<String> = cac_ten
        .iter()
        .filter(|t| moc(t).unwrap_or_default() > m0)
        .map(|t| ten_tep(Path::new(t)))
        .collect::<HashSet<_>>()
        .into_iter()
        .collect();
    ra.sort_unstable_by(|a, b| b.cmp(a));
    ra
}

/// `ghep_bang`: JSON hồ sơ + dòng bảng rà soát `ra_soat` → merge_review, in cảnh báo (nhan: '[thôn] ' khi gom). cac_bang /
/// thu_muc_bang: các bảng khác của phiên (`bang_tao_sau`).
#[allow(clippy::too_many_arguments)]
pub fn ghep_bang(
    cac_hs: &[V],
    ra_soat: &Path,
    reviewed: Vec<Tu>,
    cac_bang: &[String],
    thu_muc_bang: Option<&Path>,
    nhan: &str,
    db: &DiaBan,
    don_vi: Option<&str>,
    nk: &mut NhatKy,
) -> Kq<Ghep> {
    let (mut json_rows, mut id_dau) = (Vec::new(), HashMap::new());
    for hs in cac_hs {
        let V::Tu(h) = hs.that() else {
            return khong_chac("JSON hồ sơ không phải dict");
        };
        let ma = || h.lay("ma_ho_so").map_or_else(|| khong_chac("JSON hồ sơ thiếu ma_ho_so"), Ok);
        if co(h, "id_dau")
            && let V::Chu(m) = ma()?.that()
        {
            id_dau.insert(m.clone(), lay(h, "id_dau").cloned().unwrap_or_default());
        }
        let Some(V::Ds(ds)) = h.lay("rows").map(V::that) else {
            return khong_chac("JSON hồ sơ thiếu rows");
        };
        for (n, r) in ds.iter().enumerate() {
            let V::Tu(r) = r.that() else {
                return khong_chac("dòng JSON không phải dict");
            };
            let mut r = r.clone();
            if r.lay("_id").is_none() {
                let id = format!("{}#{}", str_py(ma()?)?, n + 1);
                r.dat("_id", id);
            }
            let V::Tu(mut r) = sach_sau(&V::Tu(r)) else {
                return khong_chac("dòng JSON");
            };
            restore_dates(&mut r);
            json_rows.push(r);
        }
    }
    let mut lech = Lech::default();
    let (rows, removed, unreviewed) = merge_review(&json_rows, &reviewed, db, don_vi, &mut lech)?;
    let ten = ten_tep(ra_soat);
    let moi_hon = bang_tao_sau(&ten, cac_bang);
    if let Some(dau) = moi_hon.first() {
        let ba: Vec<&str> = moi_hon.iter().take(3).map(String::as_str).collect();
        let dung = match thu_muc_bang {
            None => dau.clone(),
            Some(d) => format!("\"{}\"", crate::gia_tri::duong(&d.join(dau))),
        };
        nk.in_ra(format!(
            "   ⚠ {nhan}Phiên có bảng rà soát tạo sau bảng đang dùng ({}{}): sau --phan-tich-lai bảng {ten} giữ giá trị máy đọc cũ — ô \
             máy đọc mới khác bảng bị ghi \"Người kiểm sửa\" trong DoiChieu. Dùng bảng mới: ô Bảng rà soát của Bước 5 trên giao diện, dòng \
             lệnh --ra-soat {dung}{}",
            ba.join(", "),
            if moi_hon.len() > 3 { " …" } else { "" },
            if ten == "ra_soat" || cau_hinh::phien::la_bang_chinh(&ten) {
                format!(
                    " — {ten} vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua dòng này"
                )
            } else {
                String::new()
            }
        ));
    }
    if !lech.trung_id.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {nhan}Bảng rà soát có {} ID dòng trùng: dòng sau coi là dòng thêm tay — dòng chép để thêm người thì xóa ô ID dòng của nó, \
             dán trùng thì xóa dòng thừa (ID — số dòng — họ tên):",
            lech.trung_id.len()
        ));
        let mut dong = Vec::new();
        for i in &lech.trung_id {
            let cung: Vec<&Tu> = reviewed
                .iter()
                .filter(|r| r.lay("_id").and_then(V::chu) == Some(i.as_str()))
                .collect();
            let mut ten: Vec<String> = Vec::new();
            for x in &cung {
                let t = fmt(lay(x, "H"))?;
                if !ten.contains(&t) {
                    ten.push(t);
                }
            }
            dong.push(format!("{i} — {} dòng — {}", cung.len(), ten.join(", ")));
        }
        nk.chi_tiet(dong);
    }
    let mut cu_lai = Vec::new();
    for i in &lech.mat_json {
        if let Some((a, b)) = tach_id_may(i)
            && !so_nguyen_nho_hon(b, &V::So(1))?
            && so_nguyen_nho_hon(b, id_dau.get(a).unwrap_or(&V::So(0)))?
        {
            cu_lai.push(i.clone());
        }
    }
    let mat: Vec<&String> = lech.mat_json.iter().filter(|i| !cu_lai.contains(i)).collect();
    if !cu_lai.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {nhan}{} dòng của lần OCR trước của hồ sơ đã OCR lại vẫn được xuất — dòng máy đọc mới của các hồ sơ đó cũng có trong bảng: \
             đặt Loại bỏ cho dòng không dùng để không xuất trùng; dòng cũ không có tên file GCN/GT trong báo cáo:",
            cu_lai.len()
        ));
        nk.chi_tiet(&cu_lai);
    }
    if !mat.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {nhan}{} dòng có ID máy nhưng không thấy JSON hồ sơ — ho_so/ của phiên bị xóa / dời, hoặc hồ sơ lỗi khi OCR: báo cáo \
             không có tên file GCN/GT và không ghi được cũ → mới cho các dòng này:",
            mat.len()
        ));
        nk.chi_tiet(&mat);
    }
    let mut la: Vec<String> = lech.trang_thai_la.iter().take(5).map(|(i, v)| format!("\"{v}\" ở {i}")).collect();
    la = vec![la.join("; ")];
    if lech.trang_thai_la.len() > 5 {
        la.push("…".to_string());
    }
    Ok(Ghep {
        rows,
        removed,
        unreviewed,
        ra_soat: ra_soat.to_path_buf(),
        json_rows,
        reviewed,
        la: la.concat(),
        da_lam: Vec::new(),
        ban_giao: Vec::new(),
    })
}

/// `validate.set_unit(manifest.get('don_vi'))`: thôn của phiên cho quy đổi tờ
pub fn don_vi_cua(manifest: &V) -> Kq<Option<String>> {
    match manifest.lay("don_vi") {
        Some(v) if v.co() => {
            let s = py::cat(&str_py(v)?).to_string();
            Ok((!s.is_empty()).then_some(s))
        }
        _ => Ok(None),
    }
}

/// `_ghep_don_vi`: ghep(thôn của phiên) với '_phien' và '_xa_cu' của từng dòng
pub fn ghep_don_vi(ma: &str, manifest: &V, db: &DiaBan, ghep: impl FnOnce(Option<&str>) -> Kq<Ghep>) -> Kq<Ghep> {
    let don_vi = don_vi_cua(manifest)?;
    let mut g = ghep(don_vi.as_deref())?;
    for r in &mut g.rows {
        r.dat("_phien", ma);
        let dc = match lay(r, "_dia_chi_goc").filter(|v| v.co()) {
            Some(v) => Some(v),
            None => lay(r, "X"),
        };
        let dc = str_hoac(dc)?;
        let ten = match db.bang {
            Some(b) => chon_xa_cu(&dc, b, don_vi.as_deref())?.0.map(|m| m.ten.clone()).unwrap_or_default(),
            None => String::new(),
        };
        r.dat("_xa_cu", ten);
    }
    Ok(g)
}

/// `tach_dat_chuan` → (dòng đạt chuẩn, dòng chưa đạt) theo '_ly_do_chua_dat'
pub fn tach_dat_chuan(rows: &[Tu]) -> (Vec<Tu>, Vec<Tu>) {
    rows.iter().cloned().partition(|r| !co(r, "_ly_do_chua_dat"))
}

/// `_thieu_cot`
pub fn thieu_cot(chua_dat: &[Tu]) -> Kq<usize> {
    let mut n = 0;
    for r in chua_dat {
        if !str_hoac(lay(r, "_phan_loai"))?.starts_with("Đủ") {
            n += 1;
        }
    }
    Ok(n)
}

/// `_tach_va_dem`: tach_dat_chuan + dòng đếm của bước [2]
pub fn tach_va_dem(
    all_rows: &[Tu],
    n_json: usize,
    n_rev: usize,
    n_loai: usize,
    unreviewed: i64,
    nk: &mut NhatKy,
) -> Kq<(Vec<Tu>, Vec<Tu>)> {
    let (rows, chua_dat) = tach_dat_chuan(all_rows);
    nk.in_ra(format!(
        "   Máy đọc {n_json} dòng; bảng rà soát {n_rev} dòng → loại bỏ {n_loai}; đạt chuẩn {}; chưa đạt {} (chưa kiểm {unreviewed}, thiếu C/D/I/J {})",
        rows.len(),
        chua_dat.len(),
        thieu_cot(&chua_dat)?
    ));
    Ok((rows, chua_dat))
}

/// `_bao_trang_thai_la`
pub fn bao_trang_thai_la(la: &str, nk: &mut NhatKy) {
    if !la.is_empty() {
        nk.in_ra(format!(
            "   ⚠ Trạng thái rà soát không hợp lệ: {la} — tính là chưa kiểm (chỉ nhận {})",
            STATUSES.join(" / ")
        ));
    }
}

/// `ho_so_chua_kiem_het`: mã hồ sơ còn dòng chưa kiểm (Chưa kiểm / trạng thái ngoài danh mục)
pub fn ho_so_chua_kiem_het(all_rows: &[Tu]) -> Kq<Vec<String>> {
    let mut ra: Vec<String> = Vec::new();
    for r in all_rows {
        let ly_do = str_hoac(lay(r, "_ly_do_chua_dat"))?;
        if ly_do
            .split("; ")
            .any(|p| p.starts_with("Chưa kiểm") || p.starts_with("Trạng thái \""))
        {
            let ma = ma_ho_so(r)?;
            if !ra.contains(&ma) {
                ra.push(ma);
            }
        }
    }
    Ok(ra)
}

/// `r['_ma_ho_so']`
pub(crate) fn ma_ho_so(r: &Tu) -> Kq<String> {
    match r.lay("_ma_ho_so").map(V::that) {
        Some(V::Chu(s)) => Ok(s.clone()),
        _ => khong_chac("_ma_ho_so không phải chuỗi"),
    }
}
