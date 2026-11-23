//! Chế độ phân loại (main của script): đọc → gộp, loại trùng → lọc thu hồi → tách UBND → lọc đã xử lý → phân loại → các sheet.
//! Hai pha vì giữa chúng bên gọi ghi file: `phan_loai` (tới hết dòng "✓ Sheet …", trả sổ để ghi) rồi `ket_thuc` (quy chủ, nhật ký, dòng cuối).

use std::collections::{HashMap, HashSet};

use loi::Kq;
use loi::chu::{nfc, tdp_tu_ten_file};

use crate::bang::{Bang, Cot, Kieu};
use crate::doc::{TepVao, doc_tep, get, has_owner_info, is_thu_hoi, o_dong};
use crate::gia::{O, P};
use crate::j::J;
use crate::trang::Trang;
use crate::xuat::{add_sheet_dropdowns, export_land_sheet, format_sheet_header, to_excel};
use crate::{COL_CHU, COL_DIEN_TICH, COL_MA, COL_NGUON, COL_TDP, COL_TEN_CHU, COL_THU_HOI, DanhMuc, Ra, TU_KHOA_UBND, Thoat};

/// File đã xử lý (--da-xu-ly) đã đọc bằng da_lam.doc_file ở bên gọi.
#[derive(Debug, Clone)]
pub struct DaXuLyVao {
    /// `Path(tham số).name`
    pub ten: String,
    pub duong_dan: String,
    /// Dòng load_values in khi da_lam đọc file (không có khi lấy từ đệm)
    pub in_doc: Vec<String>,
    pub doc: DaXuLyDoc,
}

#[derive(Debug, Clone)]
pub enum DaXuLyDoc {
    /// {khóa tờ_thửa: [(dòng, địa chỉ)]} theo thứ tự của da_lam, số dòng có khóa, khóa doc_file ghi vào nhật ký
    Duoc {
        to_thua: Vec<(String, Vec<(O, O)>)>,
        so_dong_co_khoa: i64,
        nhat_ky: Vec<(String, J)>,
    },
    /// da_lam.KhongCoSheet
    KhongCoSheet(String),
    /// da_lam.DaLamLoi khác
    Loi(String),
}

#[derive(Debug, Clone)]
pub struct VaoPhanLoai {
    pub moi: TepVao,
    pub cu: Option<TepVao>,
    pub da_xu_ly: Option<DaXuLyVao>,
    /// --da-xu-ly-sheet nguyên văn (mặc định "BIEU 01")
    pub da_xu_ly_sheet: String,
    /// --tdp nguyên văn
    pub tdp: Option<String>,
    /// --dot
    pub dot: String,
    /// `datetime.now().isoformat(timespec='seconds')`
    pub thoi_gian: String,
    /// str(out_dir / 'PHAN_LOAI_DAT.xlsx'), str(log_dir / 'phan_loai.json')
    pub file_ra: String,
    pub file_nhat_ky: String,
}

/// Kết quả pha 1. `thoat` có giá trị: dừng (không ghi sổ nếu `so` rỗng).
#[derive(Debug, Clone, Default)]
pub struct KetQua {
    pub ra: Ra,
    pub thoat: Option<Thoat>,
    /// Các sheet của PHAN_LOAI_DAT.xlsx theo thứ tự (sheet cuối _DANH_MUC ẩn)
    pub so: Option<Vec<Trang>>,
    /// phan_loai.json (chưa có "ket_qua" — pha 2 thêm)
    pub nhat_ky: J,
    pub tong_hop: usize,
    pub ubnd: usize,
    pub can_ra_soat: usize,
}

/// Kết quả quy_chu.ap_dung (bên gọi chạy sau khi ghi sổ, khi có nhật ký quy chủ).
#[derive(Debug, Clone)]
pub struct QuyChu {
    /// Path(BAN_DO_NHAT_KY).name
    pub ten_nhat_ky: String,
    pub o: i64,
    pub thua: i64,
    pub thieu: Vec<String>,
}

const COMPARE: [&str; 5] = [COL_TEN_CHU, COL_CHU, COL_DIEN_TICH, COL_MA, COL_THU_HOI];

/// `owner_value`: Tên chủ (tổ ghi) trước, trống thì Thông tin chủ
fn owner_value(dong: &[(String, P)]) -> P {
    let ten = get(dong, COL_TEN_CHU);
    if has_owner_info(&ten) { ten } else { get(dong, COL_CHU) }
}

/// `is_ubnd`
pub fn is_ubnd(p: &P) -> bool {
    has_owner_info(p) && p.str().to_uppercase().contains(TU_KHOA_UBND)
}

fn khac_biet(lay_dau: impl Fn(&str) -> P, dong: &[(String, P)], co_cot: impl Fn(&str) -> bool) -> String {
    let diffs: Vec<String> = COMPARE
        .iter()
        .filter(|c| co_cot(c))
        .filter_map(|c| {
            let (a, b) = (lay_dau(c), get(dong, c));
            (loi::py::cat(&a.str_hoac_rong()) != loi::py::cat(&b.str_hoac_rong())).then(|| format!("{c}: {} ≠ {}", a.repr(), b.repr()))
        })
        .collect();
    if diffs.is_empty() {
        "Trùng hoàn toàn".into()
    } else {
        diffs.join("; ")
    }
}

fn dong_diff(k: &str, giu: &str, loai: &str, kb: String) -> Vec<(String, P)> {
    vec![
        ("Mã tờ-thửa".into(), P::chu(k)),
        ("Giữ (nguồn)".into(), P::chu(giu)),
        ("Loại (nguồn)".into(), P::chu(loai)),
        ("Khác biệt".into(), P::Chu(kb)),
    ]
}

fn khoa(df: &Bang, i: usize) -> String {
    match df.gia(i, "_key") {
        P::Chu(s) => s,
        _ => String::new(),
    }
}

/// `dedup_within`: trùng khóa trong một file → giữ dòng đầu, ghi khác biệt
fn dedup_within(df: &Bang, ten: &str, diff: &mut Vec<Vec<(String, P)>>) -> (Bang, usize) {
    let (mut giu, mut bo) = (Vec::new(), 0);
    let mut da: HashMap<String, usize> = HashMap::new();
    for i in 0..df.n {
        let k = khoa(df, i);
        if k.is_empty() {
            giu.push(i);
            continue;
        }
        if let Some(&dau) = da.get(&k) {
            bo += 1;
            let dong = df.dong(i);
            let kb = khac_biet(|c| df.loc(dau, c), &dong, |c| df.co(c));
            diff.push(dong_diff(&k, ten, ten, kb));
            continue;
        }
        da.insert(k, i);
        giu.push(i);
    }
    (df.chon(&giu), bo)
}

/// Pha 1. Lỗi `KhongChac`: đầu vào bản Rust không chắc làm trùng — chạy bản Python.
pub fn phan_loai(v: &VaoPhanLoai, dm: &DanhMuc) -> Kq<KetQua> {
    let mut kq = KetQua::default();
    if let Err(t) = chay(v, dm, &mut kq)? {
        kq.thoat = Some(t);
    }
    Ok(kq)
}

#[allow(clippy::too_many_lines)] // giữ đúng thứ tự các bước như main() để dễ so
fn chay(v: &VaoPhanLoai, dm: &DanhMuc, kq: &mut KetQua) -> Kq<Result<(), Thoat>> {
    let ra = &mut kq.ra;
    let tdp_cho = v.tdp.as_deref().map(|t| loi::py::noi_tu(&nfc(t))).unwrap_or_default();
    let tdp = if tdp_cho.is_empty() {
        tdp_tu_ten_file(&v.moi.ten)?
    } else {
        tdp_cho
    };
    if tdp.is_empty() {
        return Ok(Err(Thoat::Loi(format!(
            "✗ Không suy được tên tổ dân phố từ tên file \"{}\"; thêm --tdp \"<tên TDP>\"",
            v.moi.ten
        ))));
    }
    let mut log = J::dict();
    log.dat("run_id", v.dot.as_str());
    log.dat("tdp", tdp.as_str());
    log.dat("thoi_gian", v.thoi_gian.as_str());
    log.dat("doc_file", J::List(Vec::new()));
    log.dat("buoc", J::dict());
    let co_tdp = v.tdp.as_deref().is_some_and(|t| !t.is_empty());
    ra.in_(&format!(
        "   Tổ dân phố: {tdp}{}",
        if co_tdp { "" } else { " (suy từ tên file --moi)" }
    ));
    ra.in_(&"=".repeat(80));
    ra.in_("BƯỚC 1: XỬ LÝ DỮ LIỆU ĐẤT ĐAI - BÁ NIN LAND DOCUMENTS");
    ra.in_(&"=".repeat(80));

    ra.in_("\n[BƯỚC 1] Đọc file nguồn...");
    let mut doc_file: Vec<J> = Vec::new();
    let mut df_moi = match doc_tep(&v.moi, ra, &mut doc_file)? {
        Ok(b) => b,
        Err(t) => return Ok(Err(t)),
    };
    df_moi.dat(COL_TDP, Cot::hang(&P::chu(&tdp), df_moi.n));
    ra.in_(&format!("   ✓ {}: {} dòng (ưu tiên khi trùng khóa)", v.moi.ten, df_moi.n));
    let df_cu = match &v.cu {
        Some(t) => {
            let mut b = match doc_tep(t, ra, &mut doc_file)? {
                Ok(b) => b,
                Err(t) => return Ok(Err(t)),
            };
            b.dat(COL_TDP, Cot::hang(&P::chu(&tdp), b.n));
            ra.in_(&format!("   ✓ {}: {} dòng", t.ten, b.n));
            b
        }
        None => {
            let mut c = J::dict();
            c.dat("file", J::Null);
            c.dat("canh_bao", "Không truyền --cu: chỉ dùng một file, không gộp");
            doc_file.push(c);
            ra.in_("   - Không có --cu: chỉ dùng một file nguồn");
            df_moi.chon(&[])
        }
    };
    let mut processed: Vec<(String, Vec<(O, O)>)> = Vec::new();
    match &v.da_xu_ly {
        Some(d) => {
            for dong in &d.in_doc {
                ra.in_(dong);
            }
            let sheet = loi::chu::chuan_hoa_ten_cot(&v.da_xu_ly_sheet);
            let mut entry = J::dict();
            entry.dat("file", d.duong_dan.as_str());
            entry.dat("sheet", sheet.as_str());
            match &d.doc {
                DaXuLyDoc::KhongCoSheet(e) => return Ok(Err(Thoat::Loi(format!("✗ {e}; chỉ định bằng --da-xu-ly-sheet")))),
                DaXuLyDoc::Loi(e) => return Ok(Err(Thoat::Loi(format!("✗ {e}")))),
                DaXuLyDoc::Duoc {
                    to_thua,
                    so_dong_co_khoa,
                    nhat_ky,
                } => {
                    for (k, x) in nhat_ky {
                        entry.dat(k, x.clone());
                    }
                    processed = to_thua.clone();
                    entry.dat(
                        "cot_khoa",
                        vec![
                            "Số hiệu tờ trên bản đồ địa chính".to_string(),
                            "Số thứ tự thửa trên bản đồ địa chính".into(),
                        ],
                    );
                    entry.dat("so_dong_co_khoa", J::Int(*so_dong_co_khoa));
                    entry.dat("so_khoa", processed.len());
                }
            }
            log.dat("da_xu_ly", entry);
            ra.in_(&format!(
                "   ✓ {} [{}]: {} khóa đã xử lý (hệ bản đồ địa chính)",
                d.ten,
                v.da_xu_ly_sheet,
                processed.len()
            ));
        }
        None => {
            let mut c = J::dict();
            c.dat("file", J::Null);
            c.dat("canh_bao", "Không truyền --da-xu-ly: KHÔNG lọc thửa đã xử lý");
            log.dat("da_xu_ly", c);
            ra.in_("   ⚠ Không có --da-xu-ly: KHÔNG lọc thửa đã xử lý");
        }
    }
    log.dat("doc_file", J::List(doc_file));

    let mut review: Vec<(Vec<(String, P)>, String)> = Vec::new();

    // 2. Gộp
    ra.in_(&format!(
        "\n[BƯỚC 2] Gộp và loại trùng theo khóa tờ_thửa (ưu tiên {})...",
        v.moi.ten
    ));
    let mut diff: Vec<Vec<(String, P)>> = Vec::new();
    let ten_cu = v.cu.as_ref().map_or("", |t| t.ten.as_str());
    let (df_moi, d1) = dedup_within(&df_moi, &v.moi.ten, &mut diff);
    let (df_cu, d2) = dedup_within(&df_cu, ten_cu, &mut diff);
    // {khóa: dòng} (khóa lặp: dòng sau thắng, như dict comprehension)
    let mut moi_keys: HashMap<String, usize> = HashMap::new();
    for i in 0..df_moi.n {
        let k = khoa(&df_moi, i);
        if !k.is_empty() {
            moi_keys.insert(k, i);
        }
    }
    let mut cross: Vec<usize> = Vec::new();
    for i in 0..df_cu.n {
        let k = khoa(&df_cu, i);
        if k.is_empty() {
            continue;
        }
        if let Some(&j) = moi_keys.get(&k) {
            let dong = df_cu.dong(i);
            let kb = khac_biet(|c| df_moi.loc(j, c), &dong, |_| true);
            diff.push(dong_diff(&k, &v.moi.ten, ten_cu, kb));
            cross.push(i);
        }
    }
    let bo: HashSet<usize> = cross.iter().copied().collect();
    let con: Vec<usize> = (0..df_cu.n).filter(|i| !bo.contains(i)).collect();
    let df_cu = df_cu.chon(&con);
    let df = Bang::noi(&df_moi, &df_cu);
    let thieu: Vec<usize> = (0..df.n).filter(|&i| df.gia(i, "_key") == P::chu("")).collect();
    for &i in &thieu {
        review.push((df.dong(i), "Thiếu số tờ hoặc số thửa (không gom/xóa như trùng)".into()));
    }
    let khac_kb = diff
        .iter()
        .filter(|d| !matches!(d.last(), Some((_, P::Chu(s))) if s == "Trùng hoàn toàn"))
        .count();
    let mut gop = J::dict();
    gop.dat("trung_trong_file_moi", d1);
    gop.dat("trung_trong_file_cu", d2);
    gop.dat("trung_giua_hai_file", cross.len());
    gop.dat(
        "khac_biet",
        J::List(
            diff.iter()
                .map(|d| J::Dict(d.iter().map(|(k, p)| (k.clone(), J::Str(p.str()))).collect()))
                .collect(),
        ),
    );
    gop.dat("thieu_khoa", thieu.len());
    gop.dat("sau_gop", df.n);
    if let Some(b) = log.lay_mut("buoc") {
        b.dat("gop", gop);
    }
    ra.in_(&format!(
        "   - Trùng trong file: {}; trùng giữa hai file: {} (có khác biệt: {khac_kb})",
        d1 + d2,
        cross.len()
    ));
    ra.in_(&format!(
        "   - Thiếu khóa (giữ để rà soát): {}; sau gộp: {} dòng",
        thieu.len(),
        df.n
    ));

    // 3. Thu hồi
    ra.in_("\n[BƯỚC 3] Lọc đất thu hồi...");
    let mask_th: Vec<bool> = (0..df.n).map(|i| is_thu_hoi(&df.gia(i, COL_THU_HOI))).collect();
    let mut so_la = 0usize;
    for (i, &th) in mask_th.iter().enumerate() {
        if !th && has_owner_info(&df.gia(i, COL_THU_HOI)) {
            so_la += 1;
            let dong = df.dong(i);
            let gt = match o_dong(&dong, COL_THU_HOI) {
                Ok(p) => p.repr(),
                Err(t) => return Ok(Err(t)),
            };
            review.push((
                dong.clone(),
                format!("Giá trị lạ ở cột \"{COL_THU_HOI}\": {gt} (không coi là thu hồi)"),
            ));
        }
    }
    // Bảng rỗng: Series.apply trên cột rỗng giữ kiểu cột, mặt nạ không phải bool thì df[mặt nạ] chọn cột (mất hết cột) — xem `loi_tong_rong`
    if df.n == 0
        && let Some(l) = loi_tong_rong(df.cot_ten(COL_THU_HOI).map(|c| c.kieu))
    {
        return Ok(Err(Thoat::Hong(l)));
    }
    let so_th = mask_th.iter().filter(|x| **x).count();
    let df = df.loc_mat_na(&mask_th.iter().map(|x| !x).collect::<Vec<_>>());
    let mut th = J::dict();
    th.dat("loai", so_th);
    th.dat("gia_tri_la", so_la);
    th.dat("con_lai", df.n);
    if let Some(b) = log.lay_mut("buoc") {
        b.dat("thu_hoi", th);
    }
    ra.in_(&format!("   ✓ Loại {so_th} dòng thu hồi (giá trị lạ: {so_la}); còn {}", df.n));

    // 4. UBND
    ra.in_("\n[BƯỚC 4] Tách đất UBND theo từ khóa trong tên chủ (Tên chủ trước, trống thì Thông tin chủ)...");
    if df.n == 0 {
        // df.apply(axis=1) trên bảng rỗng → Series float64 → df[~mặt nạ] mất hết cột → df['_key'] ở bước 5 là KeyError
        let mut ub = J::dict();
        ub.dat("tach", 0usize);
        ub.dat("con_lai", 0usize);
        ra.in_("   ✓ Tách 0 dòng UBND (sheet riêng); còn 0");
        ra.in_("\n[BƯỚC 5] Lọc thửa phường đã xử lý...");
        return Ok(Err(Thoat::Hong("KeyError")));
    }
    let mut df = df;
    let chu: Vec<P> = (0..df.n).map(|i| owner_value(&df.dong_apply(i))).collect();
    df.dat("_chu", Cot::tu_ham(Kieu::F64, chu)); // apply(axis=1) trên bảng rỗng trả float64
    let mask_ubnd: Vec<bool> = (0..df.n).map(|i| is_ubnd(&df.gia(i, "_chu"))).collect();
    let df_ubnd = df.loc_mat_na(&mask_ubnd);
    let df = df.loc_mat_na(&mask_ubnd.iter().map(|x| !x).collect::<Vec<_>>());
    let mut ub = J::dict();
    ub.dat("tach", df_ubnd.n);
    ub.dat("con_lai", df.n);
    if let Some(b) = log.lay_mut("buoc") {
        b.dat("ubnd", ub);
    }
    ra.in_(&format!("   ✓ Tách {} dòng UBND (sheet riêng); còn {}", df_ubnd.n, df.n));

    // 5. Đã xử lý
    let vi_tri_xu_ly: HashMap<String, usize> = processed.iter().enumerate().map(|(j, (k, _))| (k.clone(), j)).collect();
    ra.in_("\n[BƯỚC 5] Lọc thửa phường đã xử lý...");
    let mask_done: Vec<bool> = (0..df.n)
        .map(|i| {
            let k = khoa(&df, i);
            !k.is_empty() && vi_tri_xu_ly.contains_key(&k)
        })
        .collect();
    let mut done: Vec<Vec<(String, P)>> = Vec::new();
    for i in (0..df.n).filter(|&i| mask_done[i]) {
        let dong = df.dong(i);
        let k = khoa(&df, i);
        let lay = |c: &str| o_dong(&dong, c).cloned();
        let (Ok(key), Ok(nguon), Ok(chu), Ok(dt), Ok(ma)) = (lay("_key"), lay(COL_NGUON), lay(COL_CHU), lay(COL_DIEN_TICH), lay(COL_MA))
        else {
            return Ok(Err(Thoat::Hong("KeyError")));
        };
        for (dong_so, dia_chi) in vi_tri_xu_ly
            .get(&k)
            .and_then(|&j| processed.get(j))
            .map(|(_, h)| h.as_slice())
            .unwrap_or_default()
        {
            done.push(vec![
                ("Mã tờ-thửa".into(), key.clone()),
                ("Nguồn TDP".into(), nguon.clone()),
                (COL_CHU.into(), chu.clone()),
                (COL_DIEN_TICH.into(), dt.clone()),
                (COL_MA.into(), ma.clone()),
                ("Dòng trong file đã xử lý".into(), P::tu_o(dong_so)),
                ("Địa chỉ thửa (đã xử lý)".into(), P::tu_o(dia_chi)),
            ]);
        }
    }
    if df.n == 0 {
        // mọi dòng là UBND: mặt nạ rỗng mang kiểu cột _key → df mất hết cột; int(mask.sum()) của cột str rỗng ('') là ValueError
        if let Some(l) = loi_tong_rong(df.cot_ten("_key").map(|c| c.kieu)) {
            return Ok(Err(Thoat::Hong(l)));
        }
        ra.in_("   ✓ Loại 0 dòng đã xử lý; còn 0");
        ra.in_("\n[BƯỚC 6] Phân loại đất và có/thiếu thông tin chủ...");
        return Ok(Err(Thoat::Hong("KeyError")));
    }
    let so_done = mask_done.iter().filter(|x| **x).count();
    let mut df = df.loc_mat_na(&mask_done.iter().map(|x| !x).collect::<Vec<_>>());
    let mut dx = J::dict();
    dx.dat("loai", so_done);
    dx.dat("con_lai", df.n);
    if let Some(b) = log.lay_mut("buoc") {
        b.dat("da_xu_ly", dx);
    }
    ra.in_(&format!("   ✓ Loại {so_done} dòng đã xử lý; còn {}", df.n));

    // 6. Phân loại
    ra.in_("\n[BƯỚC 6] Phân loại đất và có/thiếu thông tin chủ...");
    let loai: Vec<P> = (0..df.n).map(|i| P::chu(get_land_category(&df.gia(i, COL_MA)))).collect();
    let goc_ma = df.cot_ten(COL_MA).map_or(Kieu::Obj, |c| c.kieu);
    df.dat("Loại đất", Cot::tu_ham(goc_ma, loai));
    let co_chu: Vec<P> = (0..df.n).map(|i| P::Dung(has_owner_info(&df.gia(i, "_chu")))).collect();
    let goc_chu = df.cot_ten("_chu").map_or(Kieu::Obj, |c| c.kieu);
    df.dat("Có chủ", Cot::tu_ham(goc_chu, co_chu));
    for i in 0..df.n {
        let dong = df.dong(i);
        let ma = match o_dong(&dong, COL_MA) {
            Ok(p) => p.clone(),
            Err(t) => return Ok(Err(t)),
        };
        let code_raw = loi::py::cat(&ma.str_hoac_rong()).to_string();
        let code = loi::ma::primary_land_code(&code_raw);
        if !code_raw.is_empty() && code != code_raw.to_uppercase() {
            review.push((
                dong,
                format!("Mã loại đất ghép \"{code_raw}\": phân loại theo mã đầu \"{code}\", cần xác nhận"),
            ));
        } else if !code.is_empty() && dm.ten(&code).is_none() {
            review.push((dong, format!("Mã loại đất \"{code_raw}\" không có trong danh mục")));
        } else if code.is_empty() {
            review.push((dong, "Trống mã loại đất".into()));
        }
    }
    let lay_loai = |i: usize| match df.gia(i, "Loại đất") {
        P::Chu(s) => s,
        _ => String::new(),
    };
    let la_co = |i: usize| df.gia(i, "Có chủ") == P::Dung(true);
    let mut cac_loai: Vec<String> = (0..df.n).map(lay_loai).collect();
    cac_loai.sort();
    cac_loai.dedup();
    let mut stats = J::dict();
    for l in &cac_loai {
        let tap: Vec<usize> = (0..df.n).filter(|&i| lay_loai(i) == *l).collect();
        let co = tap.iter().filter(|&&i| la_co(i)).count();
        let mut s = J::dict();
        s.dat("tong", tap.len());
        s.dat("co_chu", co);
        s.dat("chua_co_chu", tap.len() - co);
        stats.dat(l, s);
        ra.in_(&format!("   - {l}: {} (có chủ {co}, thiếu chủ {})", tap.len(), tap.len() - co));
    }
    if let Some(b) = log.lay_mut("buoc") {
        b.dat("phan_loai", stats);
    }

    // 7. Xuất
    ra.in_("\n[BƯỚC 7] Xuất Excel...");
    if df.n == 0 && df.cot_ten("Có chủ").is_some_and(|c| c.kieu == Kieu::Dt) {
        // mọi dòng đã xử lý: cột Có chủ rỗng giữ kiểu datetime64 của _chu → (… == 'Đất ở') & df['Có chủ'] là TypeError
        return Ok(Err(Thoat::Hong("TypeError")));
    }
    let chon = |f: &dyn Fn(usize) -> bool| df.chon(&(0..df.n).filter(|&i| f(i)).collect::<Vec<_>>());
    let sheets: Vec<(&str, Bang)> = vec![
        ("TỔNG HỢP", df.clone()),
        ("Đất ở - Có chủ", chon(&|i| lay_loai(i) == "Đất ở" && la_co(i))),
        ("Đất ở - Chưa có chủ", chon(&|i| lay_loai(i) == "Đất ở" && !la_co(i))),
        ("NN - Có chủ", chon(&|i| lay_loai(i) == "Đất nông nghiệp" && la_co(i))),
        ("NN - Chưa có chủ", chon(&|i| lay_loai(i) == "Đất nông nghiệp" && !la_co(i))),
        ("Đất UBND", df_ubnd.clone()),
        ("Đất khác", chon(&|i| lay_loai(i) == "Đất khác")),
    ];
    let mut so: Vec<Trang> = Vec::new();
    for (ten, phan) in &sheets {
        match export_land_sheet(phan, ten, dm) {
            Ok(t) => so.push(t),
            Err(t) => return Ok(Err(t)),
        }
        ra.in_(&format!("   ✓ Sheet \"{ten}\": {} dòng", phan.n));
    }
    let rv = if review.is_empty() {
        let mut c = df.ten.clone();
        c.push("Lý do".into());
        Bang::rong(c)
    } else {
        let bg: Vec<Vec<(String, P)>> = review
            .iter()
            .map(|(d, why)| {
                let mut d = d.clone();
                d.push(("Lý do".into(), P::Chu(why.clone())));
                d
            })
            .collect();
        Bang::tu_ban_ghi(&bg, None)
    };
    match export_land_sheet(&rv, "Cần rà soát", dm) {
        Ok(t) => so.push(t),
        Err(t) => return Ok(Err(t)),
    }
    ra.in_(&format!("   ✓ Sheet \"Cần rà soát\": {} dòng", rv.n));
    let cot_diff: Vec<String> = ["Mã tờ-thửa", "Giữ (nguồn)", "Loại (nguồn)", "Khác biệt"]
        .map(String::from)
        .to_vec();
    let bang_diff = if diff.is_empty() {
        Bang::rong(cot_diff)
    } else {
        Bang::tu_ban_ghi(&diff, Some(&cot_diff))
    };
    let cot_done: Vec<String> = [
        "Mã tờ-thửa",
        "Nguồn TDP",
        COL_CHU,
        COL_DIEN_TICH,
        COL_MA,
        "Dòng trong file đã xử lý",
        "Địa chỉ thửa (đã xử lý)",
    ]
    .map(String::from)
    .to_vec();
    let bang_done = if done.is_empty() {
        Bang::rong(cot_done)
    } else {
        Bang::tu_ban_ghi(&done, Some(&cot_done))
    };
    for (b, ten) in [(&bang_diff, "Khác biệt trùng khóa"), (&bang_done, "Đã xử lý - loại")] {
        match to_excel(b, ten) {
            Ok(t) => so.push(t),
            Err(t) => return Ok(Err(t)),
        }
    }
    // sheet dữ liệu (có danh sách chọn): 7 sheet phân loại + Cần rà soát
    let mut du_lieu = Vec::new();
    for (i, ws) in so.iter_mut().enumerate() {
        if let Err(t) = format_sheet_header(ws) {
            return Ok(Err(t));
        }
        if i <= sheets.len() {
            du_lieu.push(i);
        }
    }
    if let Err(t) = add_sheet_dropdowns(&mut so, &du_lieu, dm) {
        return Ok(Err(t));
    }
    kq.so = Some(so);
    kq.tong_hop = df.n;
    kq.ubnd = df_ubnd.n;
    kq.can_ra_soat = review.len();
    kq.nhat_ky = log;
    Ok(Ok(()))
}

/// Pha 2, sau khi bên gọi đã ghi sổ (`file_ra`): dòng quy chủ, "ket_qua" của nhật ký (bên gọi ghi `file_nhat_ky` bằng ghi_json), dòng
/// cuối. `quy_chu`: None khi không có nhật ký quy chủ; Err(loại lỗi) khi quy_chu.ap_dung ném (RuntimeError) — dừng, không ghi nhật ký.
pub fn ket_thuc(v: &VaoPhanLoai, kq: &mut KetQua, quy_chu: Option<Result<QuyChu, &'static str>>) {
    match quy_chu {
        None => {}
        Some(Err(loai)) => {
            kq.thoat = Some(Thoat::Hong(loai));
            return;
        }
        Some(Ok(q)) => {
            kq.ra.in_(&format!(
                "   ✓ Áp lại quy chủ trên bản đồ ({}): {} ô của {} thửa",
                q.ten_nhat_ky, q.o, q.thua
            ));
            if !q.thieu.is_empty() {
                let dau: Vec<&str> = q.thieu.iter().take(20).map(String::as_str).collect();
                kq.ra.in_(&format!(
                    "   ⚠ {} thửa đã quy chủ trên bản đồ không có trong kết quả mới (không áp): {}{}",
                    q.thieu.len(),
                    dau.join(", "),
                    if q.thieu.len() > 20 { " …" } else { "" }
                ));
            }
        }
    }
    let mut kqj = J::dict();
    kqj.dat("file", v.file_ra.as_str());
    kqj.dat("tong_hop", kq.tong_hop);
    kqj.dat("ubnd", kq.ubnd);
    kqj.dat("can_ra_soat", kq.can_ra_soat);
    kq.nhat_ky.dat("ket_qua", kqj);
    let ra = &mut kq.ra;
    ra.in_(&format!("\n{}", "=".repeat(80)));
    ra.in_("✅ HOÀN THÀNH");
    ra.in_(&format!("📁 Kết quả: {}", v.file_ra));
    ra.in_(&format!("📄 Log:     {}", v.file_nhat_ky));
    ra.in_(&format!(
        "📊 TỔNG HỢP {} dòng (UBND riêng {}; cần rà soát {})",
        kq.tong_hop, kq.ubnd, kq.can_ra_soat
    ));
    ra.in_("   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.");
    ra.in_(&"=".repeat(80));
}

/// `--roi-buoc-2`: dòng trước khi chạy Bước 2, và câu dừng khi Bước 2 trả mã khác 0.
pub const DONG_BUOC_2: &str = "\n▶ Chạy tiếp Bước 2 — thêm thửa mới vào sổ theo dõi";

pub fn loi_buoc_2(ma: i32) -> Thoat {
    Thoat::Loi(format!(
        "✗ Bước 1 đã xong nhưng Bước 2 (sổ theo dõi) lỗi (mã {ma}) — xem log phía trên; chạy lại Bước 1 để cập nhật sổ"
    ))
}

/// `int(mask.sum())` với mặt nạ rỗng mang kiểu cột (apply trên cột rỗng giữ kiểu): str → '' → ValueError, datetime → TypeError
fn loi_tong_rong(kieu: Option<Kieu>) -> Option<&'static str> {
    match kieu {
        Some(Kieu::Str) => Some("ValueError"),
        Some(Kieu::Dt) => Some("TypeError"),
        _ => None,
    }
}

/// `get_land_category` của một giá trị ô
pub fn get_land_category(p: &P) -> &'static str {
    if p.rong_hay_nan() {
        return loi::ma::get_land_category("");
    }
    loi::ma::get_land_category(&p.str())
}
