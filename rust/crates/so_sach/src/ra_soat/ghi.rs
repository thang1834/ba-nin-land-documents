//! Ghi bảng rà soát: `write_review` (tạo), `_ghi_review` (sửa ô + thêm dòng tay), `xoa_dong_review`, `noi_review` (nối dòng Bước 4).
//!
//! `ra` (không None): đọc `path`, ghi kết quả ra `ra`, không sao lưu, không kiểm giờ sửa — để so với bản Python trên bản chép.

use std::collections::{BTreeSet, HashMap};
use std::fs;
use std::path::Path;

use loi::gia::{Tu, V};
use xlsx::{CacVung, Doi, GiaTri, Kieu, Phan, Phong, Sheet, So, Vung, chu_cot, sach};

use super::doc::{cot_cua, tieu_de_cot};
use super::{
    CHUA, COT, COT_BO_QUA, DA, HUONG_DAN, KHOA_BO_QUA, LOAI, META, META_DOC, SHEET, TAB_BO_QUA, TAB_HO_SO, TAB_HUONG_DAN, TRANG_THAI, VANG,
    da_ra_soat, dang_so, gia_tri_doc, gia_tri_ghi, id_cho_loi, mau_hang, o_tro, o_vang, tieu_de, van_de,
};
use crate::gia::{bang, chu_o, gia_tri_o};
use crate::tep;
use crate::{Kq, Loi, gia_tri_loi, khoa_loi, khong_chac, loi_tep, ten};

const NEN_META: &str = "D6E4F0";
const NEN_DU_LIEU: &str = "FFF2CC";

/// Giá trị gán vào ô sau `sach` (chữ bỏ ký tự điều khiển, rồi `dat_chu`: chữ "=…" giữ là ô chữ, không thành công thức).
fn gan(g: GiaTri) -> Kq<GiaTri> {
    Ok(match g {
        GiaTri::Chu(s) => GiaTri::chu_thuan(&sach(&s))?,
        g => g,
    })
}

/// `_sach(v)` rồi gán.
fn gan_v(v: &V) -> Kq<GiaTri> {
    match v.that() {
        V::Chu(s) => Ok(GiaTri::chu_thuan(&sach(s))?),
        v => gia_tri_o(v),
    }
}

fn khong_co_sheet<T>() -> Kq<T> {
    khoa_loi(format!("Worksheet {SHEET} does not exist."))
}

/// Byte của sổ đã sửa (như openpyxl lưu: bật tính lại khi mở, ngày sửa).
fn xong(mut so: So<'_>) -> Kq<Vec<u8>> {
    so.tinh_lai_mac_dinh();
    let giay = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| i64::try_from(d.as_secs()).unwrap_or(0));
    so.dat_ngay_sua(giay)?;
    Ok(so.xong()?)
}

/// Ghi `b` ra `ra` (so), hay qua file tạm rồi thay `path`.
fn luu(path: &Path, ra: Option<&Path>, b: &[u8], truoc_khi_thay: impl FnOnce() -> Kq<()>) -> Kq<()> {
    match ra {
        Some(ra) => fs::write(ra, b).map_err(loi_tep(ra)),
        None => tep::ghi_qua_tam(path, b, truoc_khi_thay),
    }
}

/// `_mo_ghi`: sổ để sửa; ô công thức của tab Rà soát (từ dòng 2) đổi thành giá trị đang hiện, công thức chưa tính chỉ trỏ một ô thì lấy
/// giá trị ô đó.
pub fn mo_ghi(path: &Path) -> Kq<So<'static>> {
    tep::kiem_duoi(path)?;
    let mut so = tep::mo(tep::doc(path)?)?;
    let Some(i) = so.vi_tri(SHEET) else { return Ok(so) };
    let (ws, k) = so.sua(i)?;
    let mut doi = Vec::new();
    let dong: Vec<u32> = ws.cac_dong().filter(|r| *r >= 2).collect();
    for r in dong {
        for (c, v) in ws.o_cua_dong(r, false)? {
            if !matches!(v, GiaTri::CongThuc(_) | GiaTri::DoiTuong) {
                continue;
            }
            let mut nho = ws.gia_tri_nho(r, c)?;
            if nho == GiaTri::Rong
                && let GiaTri::CongThuc(f) = &v
                && let Some((h, c2)) = o_tro(f)?
            {
                nho = ws.gia_tri_nho(h, c2)?;
            }
            doi.push((r, c, nho));
        }
    }
    for (r, c, nho) in doi {
        let g = match nho {
            GiaTri::Chu(s) | GiaTri::Loi(s) => GiaTri::chu_thuan(&s)?,
            g => g,
        };
        ws.dat(k, r, c, g)?;
    }
    Ok(so)
}

fn mo_tab(so: &mut So<'_>) -> Kq<usize> {
    match so.vi_tri(SHEET) {
        Some(i) => Ok(i),
        None => khong_co_sheet(),
    }
}

/// `hm[ten]`
fn cot_bat_buoc(hm: &[(String, u32)], t: &str) -> Kq<u32> {
    match cot_cua(hm, t) {
        Some(c) => Ok(c),
        None => khoa_loi(t.to_string()),
    }
}

/// {ID: dòng} của các dòng 2..max_row (ID trùng: dòng sau).
fn dong_theo_id(ws: &Sheet, id_col: u32) -> Kq<HashMap<String, u32>> {
    let mut ra = HashMap::new();
    for r in 2..=ws.dong_cuoi() {
        let v = ws.gia_tri(r, id_col)?;
        if !v.trong() {
            ra.insert(chu_o(&v)?, r);
        }
    }
    Ok(ra)
}

/// Cột Trạng thái có danh sách chọn: kéo vùng kiểm dữ liệu chứa chữ cột đó tới dòng `r` (như `dv.add`).
fn keo_chon(ws: &mut Sheet, chu: &str, r: u32) -> Kq<()> {
    let o = Vung::doc(&format!("{chu}{r}"))?;
    for t in ws.kiem_du_lieu_mut() {
        let mut v = CacVung::doc(t.lay("sqref").unwrap_or(""))?;
        if v.to_string().contains(chu) && !v.co(&o) {
            v.them(o);
            t.dat("sqref", &v.to_string());
        }
    }
    Ok(())
}

fn dat_dang(ws: &mut Sheet, k: &mut Kieu, r: u32, j: u32, c: &str) -> Kq<()> {
    if let Some(f) = dang_so(c) {
        ws.doi_kieu(k, r, j, &Doi::default().dang_so(f))?;
    }
    Ok(())
}

// ---------------------------------------------------------------- tạo
/// `write_review(path, rows, skipped, ho_so_counts)`
pub fn tao(path: &Path, ra: Option<&Path>, rows: &[Tu], bo_qua: &[Tu], ho_so: &[(V, V, V)]) -> Kq<()> {
    let mut so = So::moi(SHEET)?;
    let tieu: Vec<String> = META
        .iter()
        .map(|m| (*m).to_string())
        .chain(COT.iter().map(|(c, n)| tieu_de(c, n)))
        .collect();
    let n_cot = u32::try_from(tieu.len()).unwrap_or(0);
    {
        let (ws, k) = so.sua(0)?;
        ws.them_dong(k, tieu.iter().map(|t| GiaTri::Chu(t.clone())))?;
        for j in 1..=n_cot {
            let nen = if j as usize <= META.len() { NEN_META } else { NEN_DU_LIEU };
            let d = Doi::default()
                .phong(Phong {
                    dam: true,
                    ..Phong::default()
                })
                .nen(nen)
                .canh(Some("center"), Some("center"), true);
            ws.doi_kieu(k, 1, j, &d)?;
            ws.rong_cot(j, 18.0);
        }
        ws.cao_dong(1, 45.0);
        for r in rows {
            let vang = o_vang(r)?;
            let khoa = |k: &str| r.lay(k).cloned().unwrap_or_else(|| V::from(""));
            let mut gt = vec![
                gan_v(&khoa("_id"))?,
                gan_v(&khoa("_ma_ho_so"))?,
                GiaTri::Chu(CHUA.to_string()),
                GiaTri::Chu(String::new()),
                gan_v(&khoa("_phan_loai"))?,
                gan_v(&khoa("_rel"))?,
                gan_v(&V::from(noi_van_de(r)?))?,
                gan_v(&khoa("_file_gcn"))?,
                gan_v(&khoa("_file_gt"))?,
                gan_v(&khoa("_so_trang"))?,
            ];
            for (c, _) in COT {
                gt.push(gan(gia_tri_ghi(c, r.lay(c).unwrap_or(&V::Rong))?)?);
            }
            let h = ws.them_dong(k, gt)?;
            let nen = mau_hang(r)?;
            for j in 1..=n_cot {
                let c = (j as usize).checked_sub(META.len() + 1).and_then(|i| COT.get(i)).map(|x| x.0);
                let mut d = Doi::default();
                let n = if c.is_some_and(|c| vang.contains(&c)) { Some(VANG) } else { nen };
                if let Some(n) = n {
                    d = d.nen(n);
                }
                if let Some(f) = c.and_then(dang_so) {
                    d = d.dang_so(f);
                }
                ws.doi_kieu(k, h, j, &d)?;
            }
        }
        let cuoi = 2.max(ws.dong_cuoi() + 200);
        let ds = format!("\"{}\"", TRANG_THAI.join(","));
        let tt = [("error", "Chọn Chưa kiểm / Đã kiểm / Loại bỏ"), ("showErrorMessage", "1")];
        ws.them_kiem(&CacVung::doc(&format!("C2:C{cuoi}"))?, "list", &ds, &tt);
        ws.rong_cot(4, 30.0);
        ws.rong_cot(7, 60.0);
        ws.khoa_khung("E2")?;
        ws.loc(&format!("A1:{}{}", chu_cot(n_cot), 2.max(ws.dong_cuoi())));
    }
    let j = so.them_sheet(TAB_BO_QUA, None)?;
    let (ws, k) = so.sua(j)?;
    ws.them_dong(k, COT_BO_QUA.iter().map(|t| GiaTri::Chu((*t).to_string())))?;
    for s in bo_qua {
        let v = KHOA_BO_QUA
            .iter()
            .map(|x| gan_v(s.lay(x).unwrap_or(&V::from(""))))
            .collect::<Kq<Vec<_>>>()?;
        ws.them_dong(k, v)?;
    }
    let j = so.them_sheet(TAB_HO_SO, None)?;
    let (ws, k) = so.sua(j)?;
    ws.them_dong(k, ["Mã hồ sơ", "GCN", "GT"].map(|t| GiaTri::Chu(t.to_string())))?;
    for (ma, g, t) in ho_so {
        ws.them_dong(k, [gia_tri_o(ma)?, gia_tri_o(g)?, gia_tri_o(t)?])?;
    }
    let j = so.them_sheet(TAB_HUONG_DAN, None)?;
    let (ws, k) = so.sua(j)?;
    for d in HUONG_DAN {
        ws.them_dong(k, [GiaTri::Chu(d.to_string())])?;
    }
    ws.rong_cot(1, 130.0);
    let b = so.xong()?;
    luu(path, ra, &b, || Ok(()))
}

/// `' | '.join(dict.fromkeys(r.get('_issues', [])))`
fn noi_van_de(r: &Tu) -> Kq<String> {
    let mut ds: Vec<&str> = Vec::new();
    for i in van_de(r)? {
        if !ds.contains(&i) {
            ds.push(i);
        }
    }
    Ok(ds.join(" | "))
}

// ---------------------------------------------------------------- sửa
/// Đặt giá trị ô theo khóa dòng (`put` của `_ghi_review`).
fn dat_khoa(ws: &mut Sheet, k: &mut Kieu, cot: &[(String, u32)], r: u32, khoa: &str, v: &V) -> Kq<()> {
    let Some(j) = cot_cua(cot, khoa) else { return Ok(()) };
    let g = if khoa.starts_with('_') {
        if v.trong() { GiaTri::Rong } else { GiaTri::Chu(v.str()?) }
    } else {
        gia_tri_ghi(khoa, v)?
    };
    ws.dat(k, r, j, gan(g)?)?;
    dat_dang(ws, k, r, j, khoa)
}

/// `_ghi_review(path, changes, new_rows, backup_dir)` → (số dòng sửa, số dòng thêm). Gọi trong khóa ghi của nơi gọi, sau khi đã kiểm giờ sửa.
pub fn sua(path: &Path, ra: Option<&Path>, doi: &[(String, Tu)], moi: &[Tu], sao_luu: Option<&Path>) -> Kq<(usize, usize)> {
    let mut so = mo_ghi(path)?;
    let i = mo_tab(&mut so)?;
    let (ws, k) = so.sua(i)?;
    let hm = tieu_de_cot(ws, false)?;
    let mut cot = vec![
        ("_trang_thai".to_string(), cot_bat_buoc(&hm, "Trạng thái rà soát")?),
        ("_ghi_chu".to_string(), cot_bat_buoc(&hm, "Ghi chú người kiểm")?),
    ];
    for (c, n) in COT {
        if let Some(j) = cot_cua(&hm, &tieu_de(c, n)) {
            cot.push((c.to_string(), j));
        }
    }
    // bảng đời cũ thiếu cột mới: có giá trị cần ghi thì thêm cột vào cuối, kiểu tiêu đề như cột C
    let can: BTreeSet<&str> = doi
        .iter()
        .map(|x| &x.1)
        .chain(moi)
        .flat_map(|t| &t.0)
        .filter(|x| !x.1.trong())
        .map(|x| x.0.as_ref())
        .collect();
    let mau = cot_cua(&cot, "C").map(|j| ws.kieu(1, j));
    for (c, n) in COT {
        if can.contains(c) && cot_cua(&cot, c).is_none() && !c.starts_with('_') {
            let j = ws.cot_cuoi() + 1;
            cot.push((c.to_string(), j));
            ws.dat(k, 1, j, GiaTri::tu_chu(&tieu_de(c, n))?)?;
            if let Some(m) = mau {
                ws.chep_kieu(k, 1, j, m, &[Phan::Phong, Phan::Nen, Phan::Canh, Phan::Vien])?;
            }
        }
    }
    let id_col = cot_bat_buoc(&hm, "ID dòng")?;
    let mut theo_id = dong_theo_id(ws, id_col)?;
    for (id, _) in doi {
        if !theo_id.contains_key(id) {
            return khoa_loi(format!("Không có dòng ID \"{id}\" trong {}", ten(path)));
        }
    }
    for (id, gt) in doi {
        let r = theo_id.get(id).copied().unwrap_or(0);
        for (khoa, v) in &gt.0 {
            dat_khoa(ws, k, &cot, r, khoa, v)?;
        }
    }
    let tt_cot = cot_bat_buoc(&cot, "_trang_thai")?;
    let mut them = 0;
    for nr in moi {
        let ma = loi::py::cat(&nr.lay("_ma_ho_so").map(V::str_hoac).transpose()?.unwrap_or_default()).to_string();
        if ma.is_empty() {
            return gia_tri_loi("Dòng thêm tay phải có Mã hồ sơ".to_string());
        }
        let mut lon = 0;
        for id in theo_id.keys() {
            let Some(so) = id.strip_prefix(&ma).and_then(|x| x.strip_prefix("#tay")) else {
                continue;
            };
            if !so.is_empty() && so.chars().all(loi::py::la_d) {
                match loi::py::so_nguyen(so) {
                    Some(n) => lon = lon.max(n),
                    None => return khong_chac("số dòng tay quá lớn"),
                }
            }
        }
        let id = format!("{ma}#tay{}", lon + 1);
        let r = ws.dong_cuoi() + 1;
        ws.dat(k, r, id_col, GiaTri::chu_thuan(&id)?)?;
        ws.dat(k, r, cot_bat_buoc(&hm, "Mã hồ sơ")?, GiaTri::chu_thuan(&ma)?)?;
        if let Some(j) = cot_cua(&hm, "Quan hệ theo tài liệu") {
            ws.dat(k, r, j, GiaTri::Chu("Dòng người kiểm thêm tay".to_string()))?;
        }
        for (khoa, t) in [("_file_gcn", "File GCN"), ("_file_gt", "File GT")] {
            if let (Some(v), Some(j)) = (nr.lay(khoa).filter(|v| v.co()), cot_cua(&hm, t)) {
                ws.dat(k, r, j, GiaTri::chu_thuan(&sach(&v.str()?))?)?;
            }
        }
        let tt = nr.lay("_trang_thai").filter(|v| v.co()).cloned().unwrap_or_else(|| V::from(DA));
        dat_khoa(ws, k, &cot, r, "_trang_thai", &tt)?;
        let gc = nr.lay("_ghi_chu").filter(|v| v.co()).cloned().unwrap_or_else(|| V::from(""));
        dat_khoa(ws, k, &cot, r, "_ghi_chu", &gc)?;
        for (c, _) in COT {
            if let Some(v) = nr.lay(c) {
                dat_khoa(ws, k, &cot, r, c, v)?;
            }
        }
        for (c, _) in COT {
            if let Some(j) = cot_cua(&cot, c) {
                dat_dang(ws, k, r, j, c)?;
            }
        }
        theo_id.insert(id, r);
        them += 1;
        keo_chon(ws, &chu_cot(tt_cot), r)?;
    }
    if ra.is_none()
        && let Some(d) = sao_luu
    {
        tep::sao_luu(path, d)?;
    }
    luu(path, ra, &xong(so)?, || Ok(()))?;
    Ok((doi.len(), them))
}

/// Giờ sửa lúc trang nạp khác giờ sửa hiện tại → BangDaDoi (`update_review(mtime=…)`).
fn kiem_gio(path: &Path, gio: Option<f64>) -> Kq<()> {
    match gio {
        Some(g) if tep::gio_sua(path)? != g => Err(Loi::Py(cau_hinh::Loi::Khac(
            "BangDaDoi",
            format!("{} đã đổi sau khi nạp", ten(path)),
        ))),
        _ => Ok(()),
    }
}

/// `update_review(path, changes, new_rows, backup_dir, mtime)`; khóa ghi trong tiến trình ở nơi gọi.
pub fn cap_nhat(path: &Path, doi: &[(String, Tu)], moi: &[Tu], sao_luu: Option<&Path>, gio: Option<f64>) -> Kq<(usize, usize)> {
    kiem_gio(path, gio)?;
    sua(path, None, doi, moi, sao_luu)
}

/// `xoa_dong_review(path, row_id, backup_dir, mtime)`; khóa ghi trong tiến trình ở nơi gọi.
pub fn xoa(path: &Path, id: &str, sao_luu: Option<&Path>, gio: Option<f64>) -> Kq<Vec<(String, GiaTri)>> {
    kiem_gio(path, gio)?;
    xoa_dong(path, None, id, sao_luu)
}

// ---------------------------------------------------------------- xóa
/// Thân `xoa_dong_review` (sau khi đã kiểm giờ sửa): xóa dòng ID `id` → [(tiêu đề, giá trị cũ)].
pub fn xoa_dong(path: &Path, ra: Option<&Path>, id: &str, sao_luu: Option<&Path>) -> Kq<Vec<(String, GiaTri)>> {
    let mut so = mo_ghi(path)?;
    let i = mo_tab(&mut so)?;
    let (ws, _) = so.sua(i)?;
    let hm = tieu_de_cot(ws, false)?;
    let id_col = cot_bat_buoc(&hm, "ID dòng")?;
    let mut hang = Vec::new();
    for r in 2..=ws.dong_cuoi() {
        if chu_o(&ws.gia_tri(r, id_col)?)? == id {
            hang.push(r);
        }
    }
    let ten = ten(path);
    let r = match hang.as_slice() {
        [] => return khoa_loi(format!("Không có dòng ID \"{id}\" trong {ten}")),
        [r] => *r,
        ds => {
            let so: Vec<String> = ds.iter().map(u32::to_string).collect();
            return gia_tri_loi(format!(
                "ID \"{id}\" có ở {} dòng (dòng {} của {ten}) — xóa dòng thừa bằng Excel",
                ds.len(),
                so.join(", ")
            ));
        }
    };
    let cu = hm
        .iter()
        .map(|(t, c)| Ok((t.clone(), ws.gia_tri(r, *c)?)))
        .collect::<Kq<Vec<_>>>()?;
    ws.xoa_dong(r, 1)?;
    if ra.is_none()
        && let Some(d) = sao_luu
    {
        tep::sao_luu(path, d)?;
    }
    luu(path, ra, &xong(so)?, || Ok(()))?;
    Ok(cu)
}

// ---------------------------------------------------------------- nối
/// Dòng máy đọc lần OCR trước của hồ sơ OCR lại: (ID, dòng | None).
pub type DongCu = (String, Option<Tu>);

/// Tham số của `noi_review`.
pub struct Noi<'a> {
    pub rows: &'a [Tu],
    pub bo_qua: &'a [Tu],
    /// (mã hồ sơ, số GCN, số GT)
    pub ho_so: &'a [(V, V, V)],
    pub cho_loai_bo: &'a [String],
    pub ghi_chu_loai_bo: &'a str,
    pub sao_luu: Option<&'a Path>,
    pub lan_thu: usize,
    pub dong_cu: &'a [DongCu],
}

/// Kết quả một lượt nối trên sổ đã mở: (có gì đổi, số dòng thêm, số dòng Loại bỏ, ID dòng cũ giữ).
fn noi_mot(so: &mut So<'_>, n: &Noi<'_>) -> Kq<(bool, usize, usize, Vec<String>)> {
    let i = mo_tab(so)?;
    let (ws, k) = so.sua(i)?;
    let hm = tieu_de_cot(ws, false)?;
    let (id_col, st_col, gc_col) = (
        cot_bat_buoc(&hm, "ID dòng")?,
        cot_bat_buoc(&hm, "Trạng thái rà soát")?,
        cot_bat_buoc(&hm, "Ghi chú người kiểm")?,
    );
    let mut co = dong_theo_id(ws, id_col)?;
    let ghi_chu = GiaTri::chu_thuan(&sach(n.ghi_chu_loai_bo))?;
    let loai = GiaTri::Chu(LOAI.to_string());
    let mut n_loai = 0;
    for ma in n.cho_loai_bo {
        let Some(&r) = co.get(&id_cho_loi(ma)) else { continue };
        let tt = chu_o(&ws.gia_tri(r, st_col)?)?;
        if tt.is_empty() || tt == CHUA {
            ws.dat(k, r, st_col, loai.clone())?;
            if chu_o(&ws.gia_tri(r, gc_col)?)?.is_empty() {
                ws.dat(k, r, gc_col, ghi_chu.clone())?;
            }
            n_loai += 1;
        }
    }
    let mut giu = Vec::new();
    for (id, may) in n.dong_cu {
        let Some(&r) = co.get(id) else { continue };
        let tt = chu_o(&ws.gia_tri(r, st_col)?)?;
        let tt = if tt.is_empty() { CHUA.to_string() } else { tt };
        let mut gt = Tu::default();
        for (c, ten) in COT {
            if let Some(j) = cot_cua(&hm, &tieu_de(c, ten)) {
                gt.dat(c, gia_tri_doc(c, &ws.gia_tri(r, j)?)?);
            }
        }
        if !da_ra_soat(&tt, &chu_o(&ws.gia_tri(r, gc_col)?)?, &gt, may.as_ref())? {
            ws.dat(k, r, st_col, loai.clone())?;
            ws.dat(k, r, gc_col, ghi_chu.clone())?;
            n_loai += 1;
        } else if tt != LOAI {
            giu.push(id.clone());
        }
    }
    let mut n_them = 0;
    let chu_tt = chu_cot(st_col);
    for d in n.rows {
        let id = match d.lay("_id").map(V::that) {
            None => continue,
            Some(v) if !v.co() => continue,
            Some(V::Chu(s)) => s.clone(),
            Some(_) => return khong_chac("ID dòng không phải chữ"),
        };
        if co.contains_key(&id) {
            continue;
        }
        let r = dong_moi(ws, k, d, &hm)?;
        co.insert(id, r);
        n_them += 1;
        keo_chon(ws, &chu_tt, r)?;
    }
    if n_them > 0 {
        ws.loc(&format!("A1:{}{}", chu_cot(ws.cot_cuoi()), 2.max(ws.dong_cuoi())));
    }
    let bo_qua: Vec<Vec<V>> = n
        .bo_qua
        .iter()
        .map(|s| {
            KHOA_BO_QUA
                .iter()
                .map(|x| s.lay(x).cloned().unwrap_or_else(|| V::from("")))
                .collect()
        })
        .collect();
    let mut doi_tab = thay_tab(so, TAB_BO_QUA, &COT_BO_QUA, &bo_qua)?;
    let ho_so: Vec<Vec<V>> = n.ho_so.iter().map(|(a, b, c)| vec![a.clone(), b.clone(), c.clone()]).collect();
    doi_tab = thay_tab(so, TAB_HO_SO, &["Mã hồ sơ", "GCN", "GT"], &ho_so)? || doi_tab;
    Ok((n_them > 0 || n_loai > 0 || doi_tab, n_them, n_loai, giu))
}

/// `_dong_xlsx`: ghi một dòng Bước 4 vào cuối sheet theo tiêu đề → số dòng.
fn dong_moi(ws: &mut Sheet, k: &mut Kieu, r: &Tu, hm: &[(String, u32)]) -> Kq<u32> {
    let h = ws.dong_cuoi() + 1;
    let khoa = |x: &str| r.lay(x).cloned().unwrap_or_else(|| V::from(""));
    let mut meta = vec![
        ("ID dòng", khoa("_id")),
        ("Mã hồ sơ", khoa("_ma_ho_so")),
        ("Trạng thái rà soát", V::from(CHUA)),
    ];
    for (x, t) in META_DOC {
        meta.push((t, if x == "_issues" { V::from(noi_van_de(r)?) } else { khoa(x) }));
    }
    for (t, v) in &meta {
        if let Some(j) = cot_cua(hm, t) {
            ws.dat(k, h, j, gan_v(v)?)?;
        }
    }
    let vang = o_vang(r)?;
    let mut cot_vang = Vec::new();
    for (c, n) in COT {
        let Some(j) = cot_cua(hm, &tieu_de(c, n)) else { continue };
        ws.dat(k, h, j, gan(gia_tri_ghi(c, r.lay(c).unwrap_or(&V::Rong))?)?)?;
        dat_dang(ws, k, h, j, c)?;
        if vang.contains(&c) {
            ws.doi_kieu(k, h, j, &Doi::default().nen(VANG))?;
            cot_vang.push(j);
        }
    }
    if let Some(nen) = mau_hang(r)? {
        for j in 1..=ws.cot_cuoi() {
            if !cot_vang.contains(&j) {
                ws.doi_kieu(k, h, j, &Doi::default().nen(nen))?;
            }
        }
    }
    Ok(h)
}

/// `_thay_tab_xlsx`: thay nội dung tab phụ; chưa có thì tạo. → có đổi.
fn thay_tab(so: &mut So<'_>, ten: &str, tieu: &[&str], dong: &[Vec<V>]) -> Kq<bool> {
    let mut moi: Vec<Vec<GiaTri>> = vec![tieu.iter().map(|t| GiaTri::Chu((*t).to_string())).collect()];
    for d in dong {
        moi.push(d.iter().map(gan_v).collect::<Kq<_>>()?);
    }
    let j = match so.vi_tri(ten) {
        Some(j) => {
            let ws = so.sheet(j)?;
            let (dc, cc) = (ws.dong_cuoi(), ws.cot_cuoi());
            let mut cu = Vec::new();
            if ws.cac_dong().next().is_some() {
                for r in 1..=dc {
                    cu.push(ws.dong(r, cc, false)?);
                }
            }
            if giong(&cu, dong, tieu)? {
                return Ok(false);
            }
            let (ws, _) = so.sua(j)?;
            if ws.cac_dong().next().is_some() {
                ws.xoa_dong(1, dc)?;
            }
            j
        }
        None => so.them_sheet(ten, None)?,
    };
    let (ws, k) = so.sua(j)?;
    for d in moi {
        ws.them_dong(k, d)?;
    }
    Ok(true)
}

/// Nội dung tab cũ bằng nội dung mới (None coi như '', so như `==` của Python).
fn giong(cu: &[Vec<GiaTri>], dong: &[Vec<V>], tieu: &[&str]) -> Kq<bool> {
    if cu.len() != dong.len() + 1 {
        return Ok(false);
    }
    let rong = |g: &GiaTri| {
        if *g == GiaTri::Rong {
            GiaTri::Chu(String::new())
        } else {
            g.clone()
        }
    };
    let tieu: Vec<V> = tieu.iter().map(|t| V::from(*t)).collect();
    for (a, b) in cu.iter().zip(std::iter::once(&tieu).chain(dong)) {
        if a.len() != b.len() {
            return Ok(false);
        }
        for (x, y) in a.iter().zip(b) {
            let y = match y.that() {
                V::Rong => V::from(""),
                V::Chu(s) => V::Chu(sach(s)),
                v => v.clone(),
            };
            if !bang(&rong(x), &y)? {
                return Ok(false);
            }
        }
    }
    Ok(true)
}

/// `noi_review` (thân, trong khóa ghi của nơi gọi) → (số dòng thêm, số dòng đặt Loại bỏ, ID dòng cũ đã rà soát nên giữ). Bảng đổi trên
/// đĩa giữa lúc nối thì đọc lại và nối lại, quá `lan_thu` lần → BangDaDoi.
pub fn noi(path: &Path, ra: Option<&Path>, n: &Noi<'_>) -> Kq<(usize, usize, Vec<String>)> {
    if ra.is_some() {
        let mut so = mo_ghi(path)?;
        let (doi, them, loai, giu) = noi_mot(&mut so, n)?;
        if !doi {
            return Ok((0, 0, giu));
        }
        luu(path, ra, &xong(so)?, || Ok(()))?;
        return Ok((them, loai, giu));
    }
    for _ in 0..n.lan_thu {
        let gio = tep::gio_sua(path)?;
        let mut so = mo_ghi(path)?;
        let (doi, them, loai, giu) = noi_mot(&mut so, n)?;
        if !doi {
            return Ok((0, 0, giu));
        }
        if let Some(d) = n.sao_luu {
            tep::sao_luu(path, d)?;
        }
        let kq = tep::ghi_qua_tam(path, &xong(so)?, || {
            if tep::gio_sua(path)? == gio {
                Ok(())
            } else {
                Err(Loi::KhongChac(DOI_GIUA_CHUNG.to_string()))
            }
        });
        match kq {
            Err(Loi::KhongChac(s)) if s == DOI_GIUA_CHUNG => {}
            kq => return kq.map(|()| (them, loai, giu)),
        }
    }
    Err(Loi::Py(cau_hinh::Loi::Khac(
        "BangDaDoi",
        format!(
            "{} đổi liên tục trong lúc nối dòng — đóng Excel / dừng lưu ở trang Rà soát rồi chạy lại",
            ten(path)
        ),
    )))
}

const DOI_GIUA_CHUNG: &str = "bảng vừa đổi trong lúc nối";
