//! `main()` của script: cùng thứ tự bước, cùng câu in, cùng mã thoát. Mọi việc đọc ghi (file phiên, bảng rà soát, mẫu, sổ, chép hồ
//! sơ, thông báo) đi qua trait [`Nguon`] mà người gọi viết; phần còn lại tính ở đây.

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use cau_hinh::ban_giao;
use cau_hinh::da_lam::{DaLam, Dong};
use cau_hinh::json::{J, Tu as JTu};
use cau_hinh::tep::TuDien;
use chrono::NaiveDateTime;
use loi::chu::{chuan_hoa_ten, loi_ma_phien};
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::quy_doi::Bang;

use crate::ghep::{DiaBan, STATUSES, bao_trang_thai_la, ghep_bang, ghep_don_vi, tach_va_dem, thieu_cot};
use crate::gia_tri::{co, dat, duong, lay, str_hoac, str_py, ten_tep, tu};
use crate::ho_so::{Dia, KeHoachChep, NguonHoSo, TIEU_DE_6, bao_xuat_ho_so, ke_hoach_ho_so, ma_va_c_don};
use crate::loc::{PhamVi, ToThuaTrung, bao_da_lam, dau_ho_so, loc_ban_giao, loc_da_lam, ngay_vn_cua};
use crate::nhat_ky::NhatKy;
use crate::sai::{Kq, Loi, khong_chac};
use crate::so::{DanhDauVao, KqSo, LoiSo, TOM_TAT_SO, TomTatSo, buoc_cap_nhat_so, ghi_so_ho_so_xong};
use crate::tham_so::ThamSo;

/// `excel_report.SHEET_DATA`
pub const SHEET_DATA: &str = "BIEU 01";
/// Loại hồ sơ đơn ĐKĐĐ trong manifest (`don_dkdd.DOSSIER_TYPE`)
pub const LOAI_DDK: &str = "DDK";

/// `dia_chi.commune_code` của địa bàn
pub type MaXa = Box<dyn Fn(&str) -> loi::Kq<String>>;

/// Thư mục của một phiên (`config.batch_folder`)
#[derive(Debug, Clone, Default)]
pub struct ThuMuc {
    pub dot: PathBuf,
    pub ho_so: PathBuf,
    pub log: PathBuf,
    pub bao_cao: PathBuf,
}

/// `_doc_phien` đã đọc
#[derive(Debug, Clone, Default)]
pub struct PhienDoc {
    pub thu_muc: ThuMuc,
    /// tong_ket.json
    pub stats: Tu,
    /// manifest.json
    pub manifest: V,
}

/// `check_template`: (công thức mẫu theo cột, số dòng dữ liệu cũ, [vấn đề])
#[derive(Debug, Clone, Default)]
pub struct KiemMau {
    pub cong_thuc: Vec<String>,
    pub dong_cu: V,
    pub van_de: Vec<String>,
}

/// Thống kê bổ sung của `write_report`
#[derive(Debug, Clone, Copy, Default)]
pub struct Extra {
    pub dong: i64,
    pub du_cdij: i64,
    pub can_bo_sung: i64,
    pub chua_dat: i64,
}

/// Phần đọc ghi của Bước 5, gọi đúng thứ tự như script.
pub trait Nguon {
    /// `config.ap_dung_dia_ban(args)`
    fn ap_dung_dia_ban(&mut self, dia_ban: Option<&str>) -> Kq<()>;
    /// `config.read_villages()`
    fn thon(&mut self) -> Kq<Vec<String>>;
    /// `config.cau_khai_dia_ban(muc)`
    fn cau_khai_dia_ban(&mut self, muc: &str) -> String;
    /// `config.batch_folder(ma)['SUMMARY'].exists()`
    fn co_tong_ket(&mut self, ma_phien: &str) -> Kq<bool>;
    /// `_doc_phien`: lỗi dùng [`cau_chua_co_ket_qua`], [`cau_tong_ket_hong`], [`cau_manifest_hong`]
    fn doc_phien(&mut self, ma_phien: &str) -> Kq<PhienDoc>;
    /// `Path(p).exists()` (mẫu, bảng rà soát)
    fn co_tep(&mut self, p: &Path) -> bool;
    /// `excel_report.check_template`
    fn kiem_mau(&mut self, mau: &Path) -> Kq<KiemMau>;
    /// `da_lam.hay_none()` → (danh sách | None, câu cảnh báo)
    fn da_lam(&mut self) -> Kq<(Option<DaLam>, String)>;
    /// `ban_giao.doc(ban_giao.duong_dan())`; Err = câu ValueError
    fn so_ban_giao(&mut self) -> Kq<Result<Vec<JTu>, String>>;
    /// `dia_chi.commune_code`, `config.quy_doi_to()` của địa bàn đang đặt
    fn dia_ban_ghep(&mut self) -> Kq<(MaXa, Option<Bang>)>;
    /// `config.bang_ra_soat(thư mục phiên)`
    fn bang_ra_soat(&mut self, thu_muc_phien: &Path) -> PathBuf;
    /// `review.read_review(bảng)`
    fn doc_bang(&mut self, bang: &Path) -> Kq<Vec<Tu>>;
    /// JSON hồ sơ theo `ingest.find_dossier_json`
    fn json_ho_so(&mut self, thu_muc_phien: &Path) -> Kq<Vec<V>>;
    /// tên các file `ra_soat_moi_*.xlsx` của phiên
    fn bang_moi(&mut self, thu_muc_phien: &Path) -> Vec<String>;
    /// `config.LOCALITY`
    fn dia_ban(&mut self) -> String;
    /// `config.BAO_CAO_OCR_DIR`
    fn thu_muc_bao_cao_ocr(&mut self) -> PathBuf;
    /// `datetime.now()` (mỗi lần script gọi)
    fn bay_gio(&mut self) -> NaiveDateTime;
    /// `excel_report.write_report` → (đường dẫn đã ghi, thống kê bổ sung)
    fn ghi_bao_cao(&mut self, mau: &Path, rows: &[Tu], out: &Path, nhan_phien: &str, stats: &Tu, chua_dat: &[Tu]) -> Kq<(PathBuf, Extra)>;
    /// `excel_report.recalc_check` → dict có 'kiem', 'loi', 'dat'
    fn kiem_tinh_lai(&mut self, bao_cao: &Path, so_dong: usize, log_dir: &Path) -> Kq<Tu>;
    /// Tên file sổ theo dõi khi đã có (`config.THEO_DOI_PATH` tồn tại); None = chưa có sổ
    fn so_theo_doi(&mut self) -> Option<String>;
    /// `2_gcn_tracker.danh_dau_da_thu`
    fn danh_dau(&mut self, vao: &DanhDauVao) -> Result<KqSo, LoiSo>;
    /// `p.is_file()`
    fn la_tep(&self, p: &Path) -> bool;
    /// `p.exists()`
    fn da_co(&self, p: &Path) -> bool;
    /// Chép theo kế hoạch; Err = (loại OSError, câu)
    fn chep(&mut self, kh: &KeHoachChep) -> Result<(), (String, String)>;
    /// `thong_bao_kq.xuat` (tự in phần [7]) → (file | None, tóm tắt)
    fn thong_bao(
        &mut self,
        rows: &[Tu],
        bao_cao: &Path,
        ngay: Option<Ngay>,
        so_dau: Option<i64>,
        nk: &mut NhatKy,
    ) -> Kq<(Option<PathBuf>, V)>;
    /// `json.dump(result, ensure_ascii=False, indent=1, default=str)` vào file kiểm (tạo thư mục log)
    fn ghi_kiem(&mut self, p: &Path, ket_qua: &Tu) -> Kq<()>;
    /// `config.ghi_json` tóm tắt --chi-cap-nhat-so
    fn ghi_tom_tat(&mut self, p: &Path, tom_tat: &Tu) -> Kq<()>;
}

/// SystemExit của `_doc_phien`: chưa có tong_ket.json
pub fn cau_chua_co_ket_qua(ma_phien: &str, thu_muc: &Path) -> String {
    format!("✗ Chưa có kết quả Bước 4 cho batch {ma_phien} ({})", duong(thu_muc))
}

/// SystemExit của `_doc_phien`: tong_ket.json hỏng (loại lỗi, câu lỗi như Python)
pub fn cau_tong_ket_hong(ma_phien: &str, loai: &str, cau: &str) -> String {
    format!(
        "✗ Không đọc được tong_ket.json của phiên {ma_phien} ({loai}: {cau}) — file hỏng / ghi dở: đổi tên file đó rồi chạy Bước 4 chế độ \
         \"Chỉ tạo lại bảng rà soát\" (--chi-tao-ra-soat) để dựng lại tổng kết từ JSON hồ sơ"
    )
}

/// SystemExit của `_doc_phien`: manifest.json hỏng / mất
pub fn cau_manifest_hong(ma_phien: &str, loai: &str, cau: &str) -> String {
    format!(
        "✗ Không đọc được manifest.json của phiên {ma_phien} ({loai}: {cau}) — file bị xóa / dời / hỏng: chép lại từ bản sao (thư mục _cu_… \
         của phiên, máy khác) hoặc chạy lại Bước 4 \"Ép chạy lại\""
    )
}

/// `phien_ca_xa`: (mã phiên đã OCR xong, [thôn chưa xong]); kem_ddk thêm phiên ddk_<thôn> đã xong
pub fn phien_ca_xa(ng: &mut dyn Nguon, kem_ddk: bool) -> Kq<(Vec<String>, Vec<String>)> {
    let (mut xong, mut chua) = (Vec::new(), Vec::new());
    let thon = ng.thon()?;
    for t in &thon {
        let ma = cau_hinh::phien::phien_ocr_cua(t)?;
        if ng.co_tong_ket(&ma)? {
            xong.push(ma);
        } else {
            chua.push(t.clone());
        }
    }
    if kem_ddk {
        for t in ng.thon()? {
            let ma = cau_hinh::phien::phien_ddk_cua(&t)?;
            if ng.co_tong_ket(&ma)? {
                xong.push(ma);
            }
        }
    }
    Ok((xong, chua))
}

/// `_cong_stats`: khóa số cộng dồn, khóa khác lấy của phiên đầu
pub fn cong_stats(cac: &[Tu]) -> Kq<Tu> {
    let mut out = Tu::default();
    for s in cac {
        for (k, v) in &s.0 {
            let so = matches!(v.that(), V::So(_) | V::Thuc(_));
            match (out.lay(k).map(V::that), so) {
                (None, true) => dat(&mut out, k, v.clone()),
                (None, false) => dat(&mut out, k, v.clone()),
                (Some(_), false) => {}
                (Some(cu), true) => {
                    let moi = match (cu, v.that()) {
                        (V::So(a), V::So(b)) => match a.checked_add(*b) {
                            Some(n) => V::So(n),
                            None => return khong_chac("tổng quá lớn"),
                        },
                        #[allow(clippy::cast_precision_loss)]
                        (V::So(a), V::Thuc(b)) => V::Thuc(*a as f64 + b),
                        #[allow(clippy::cast_precision_loss)]
                        (V::Thuc(a), V::So(b)) => V::Thuc(a + *b as f64),
                        (V::Thuc(a), V::Thuc(b)) => V::Thuc(a + b),
                        (V::Dung(a), V::So(b)) => V::So(i64::from(*a) + b),
                        #[allow(clippy::cast_precision_loss)]
                        (V::Dung(a), V::Thuc(b)) => V::Thuc(f64::from(u8::from(*a)) + b),
                        _ => return khong_chac("cộng số với kiểu khác"),
                    };
                    dat(&mut out, k, moi);
                }
            }
        }
    }
    Ok(out)
}

/// `{m: [dòng]}` + `[{'id', 'to_thua', 'ma', 'dong'}]` của danh sách đã làm cho _kiem.json
fn tom_tat_da_lam(dl: &DaLam, bo: &TuDien<Vec<Dong>>, tt: &[ToThuaTrung]) -> Tu {
    let khong_xuat = Tu(bo
        .cac()
        .iter()
        .map(|(m, ds)| (m.clone().into(), V::Ds(ds.iter().map(|d| V::So(i64::from(d.dong))).collect())))
        .collect());
    let trung = tt
        .iter()
        .map(|(i, k, m, dong)| {
            V::Tu(tu(vec![
                ("id", i.clone()),
                ("to_thua", V::from(k.as_str())),
                ("ma", V::from(m.as_str())),
                ("dong", V::So(i64::from(*dong))),
            ]))
        })
        .collect();
    tu(vec![
        ("file", V::from(dl.ten())),
        ("khong_xuat", V::Tu(khong_xuat)),
        ("to_thua_trung", V::Ds(trung)),
    ])
}

fn so_v(n: usize) -> V {
    V::So(i64::try_from(n).unwrap_or(i64::MAX))
}

/// `dict.fromkeys(ds)` giữ thứ tự
fn duy_nhat(ds: impl IntoIterator<Item = String>) -> Vec<String> {
    let mut da = HashSet::new();
    ds.into_iter().filter(|x| da.insert(x.clone())).collect()
}

/// Dòng sổ bàn giao: `str(d.get(k) or '')`
fn chu_bg(d: &JTu, k: &str) -> String {
    J::str_hoac(d.lay(k))
}

/// `main()` sau khi đọc tham số (`kiem_tham_so` đã qua; `ngay_tb` là ngày nó trả). Ok = mã thoát 0; `Loi::Dung` = SystemExit (mã 1).
#[allow(clippy::too_many_lines)]
pub fn chay(ts: &ThamSo, ngay_tb: Option<Ngay>, ng: &mut dyn Nguon, nk: &mut NhatKy) -> Kq<()> {
    let vach = "=".repeat(80);
    nk.in_ra(&vach);
    nk.in_ra("BƯỚC 5: XUẤT BÁO CÁO THU THẬP OCR THEO MẪU");
    nk.in_ra(&vach);
    let cac_dot = ts.cac_dot.clone().unwrap_or_default();
    for ma in &cac_dot {
        let loi = loi_ma_phien(ma);
        if !loi.is_empty() {
            return Err(Loi::Dung(format!("✗ --dot: {loi}")));
        }
    }
    ng.ap_dung_dia_ban(ts.dia_ban.as_deref())?;
    let mut cac_phien = duy_nhat(cac_dot);
    let mut thon_chua = Vec::new();
    if ts.ca_xa {
        if ng.thon()?.is_empty() {
            let cau = ng.cau_khai_dia_ban("thon");
            return Err(Loi::Dung(format!("✗ --ca-xa: địa bàn chưa có danh sách thôn (thon.json) — {cau}")));
        }
        let (xong, chua) = phien_ca_xa(ng, ts.kem_ddk)?;
        thon_chua = chua;
        cac_phien = duy_nhat(cac_phien.into_iter().chain(xong));
        if !thon_chua.is_empty() {
            nk.in_ra(format!(
                "   ⚠ Thôn chưa có phiên OCR xong, không có trong báo cáo: {}",
                thon_chua.join(", ")
            ));
        }
        if cac_phien.is_empty() {
            return Err(Loi::Dung(
                "✗ --ca-xa: chưa thôn nào OCR xong — chọn một thôn ở ô Địa bàn làm việc đầu trang và chạy Bước 4 trước".to_string(),
            ));
        }
    }
    let gom = cac_phien.len() > 1 || ts.ca_xa;
    let ra_soat_arg = ts.ra_soat.as_deref().filter(|s| !s.is_empty());
    if gom && ra_soat_arg.is_some() {
        return Err(Loi::Dung(
            "✗ --ra-soat chỉ dùng với một phiên; báo cáo gom lấy bảng chính của từng phiên".to_string(),
        ));
    }
    let mut doc = Vec::new();
    for ma in &cac_phien {
        doc.push((ma.clone(), ng.doc_phien(ma)?));
    }
    let template = PathBuf::from(&ts.template);
    if ts.chi_cap_nhat_so {
        nk.in_ra("\n[1] Chỉ cập nhật sổ theo dõi (--chi-cap-nhat-so): không kiểm mẫu, không xuất báo cáo");
    } else {
        if !ng.co_tep(&template) {
            return Err(Loi::Dung(format!("✗ Không thấy mẫu {}", duong(&template))));
        }
        nk.in_ra(format!("\n[1] Cổng kiểm mẫu: {}", ten_tep(&template)));
        let km = ng.kiem_mau(&template)?;
        if !km.van_de.is_empty() {
            return Err(Loi::Dung(format!("✗ Mẫu không đạt:\n  - {}", km.van_de.join("\n  - "))));
        }
        nk.in_ra(format!(
            "   ✓ Sheet {SHEET_DATA}, tiêu đề cột đúng vị trí; công thức mẫu ở {} cột ({}); dòng dữ liệu cũ trong mẫu sẽ bị bỏ: {}",
            km.cong_thuc.len(),
            km.cong_thuc.join(", "),
            str_py(&km.dong_cu)?
        ));
    }

    nk.in_ra("\n[2] Gom dòng người–thửa (máy đọc) và ghép bảng rà soát...");
    let (dl, canh_dl) = ng.da_lam()?;
    if !canh_dl.is_empty() {
        nk.in_ra(format!("   ⚠ {canh_dl}"));
    }
    let (mut da_lam_bo, mut da_lam_tt): (TuDien<Vec<Dong>>, Vec<ToThuaTrung>) = (TuDien::default(), Vec::new());
    let pham_vi = if ts.ke_ca_da_ban_giao {
        PhamVi::TatCa
    } else if ts.chi_sua_sau_ban_giao {
        PhamVi::SuaSauBanGiao
    } else {
        PhamVi::ChuaBanGiao
    };
    let (mut so_bg, mut so_bg_dong): (TuDien<JTu>, Vec<JTu>) = (TuDien::default(), Vec::new());
    if !ts.chi_cap_nhat_so {
        match ng.so_ban_giao()? {
            Ok(dong) => {
                so_bg = ban_giao::theo_ma(&dong);
                so_bg_dong = dong;
            }
            Err(e) => {
                if pham_vi != PhamVi::TatCa {
                    return Err(Loi::Dung(format!(
                        "✗ {e} — hoặc chạy với --ke-ca-da-ban-giao (xuất cả hồ sơ đã bàn giao)"
                    )));
                }
                nk.in_ra(format!(
                    "   ⚠ {e} — xuất cả hồ sơ đã bàn giao (--ke-ca-da-ban-giao), không xét hồ sơ sửa sau bàn giao"
                ));
            }
        }
    }
    let (mut bg_bo, mut bg_sua, mut dau_hs): (TuDien<JTu>, TuDien<JTu>, TuDien<String>) = Default::default();
    let (mut all_rows, mut removed, mut bo_qua, mut unreviewed, mut la) =
        (Vec::<Tu>::new(), Vec::<Tu>::new(), Vec::<V>::new(), 0i64, Vec::<String>::new());
    let (mut ra_soat_ds, mut n_json, mut n_rev, mut cac_stats) = (Vec::<PathBuf>::new(), 0usize, 0usize, Vec::<Tu>::new());
    let mut nguon_ho_so: Vec<NguonHoSo> = Vec::new();
    let mut dia_ban_ghep: Option<(MaXa, Option<Bang>)> = None;
    for (ma, p) in &doc {
        let thon_v = match p.manifest.lay("don_vi") {
            Some(v) if v.co() => v.clone(),
            _ => V::from(ma.as_str()),
        };
        let thon = str_py(&thon_v)?;
        let nhan = if gom { format!("[{thon}] ") } else { String::new() };
        // _ghep_phien: bảng rà soát, dòng bảng, JSON hồ sơ, bảng khác của phiên
        let ra_soat = match ra_soat_arg {
            Some(r) => PathBuf::from(r),
            None => ng.bang_ra_soat(&p.thu_muc.dot),
        };
        // _ghep_don_vi(_ghep_phien): đọc bảng, JSON hồ sơ rồi ghép; lọc danh sách đã làm
        let mut g = {
            if !ng.co_tep(&ra_soat) {
                return Err(Loi::Dung(format!(
                    "✗ {nhan}Không thấy bảng rà soát {}; chạy 4_ocr_processor.py --chi-tao-ra-soat nếu cần",
                    duong(&ra_soat)
                )));
            }
            let reviewed = ng.doc_bang(&ra_soat)?;
            let cac_hs = ng.json_ho_so(&p.thu_muc.dot)?;
            let cac_bang = ng.bang_moi(&p.thu_muc.dot);
            if dia_ban_ghep.is_none() {
                dia_ban_ghep = Some(ng.dia_ban_ghep()?);
            }
            let Some((ma_xa, bang)) = &dia_ban_ghep else {
                return khong_chac("địa bàn");
            };
            let db = DiaBan {
                ma_xa: ma_xa.as_ref(),
                bang: bang.as_ref(),
            };
            let mut g = ghep_don_vi(ma, &p.manifest, &db, |don_vi| {
                ghep_bang(&cac_hs, &ra_soat, reviewed, &cac_bang, Some(&p.thu_muc.dot), &nhan, &db, don_vi, nk)
            })?;
            if let Some(dl) = &dl {
                g.rows = loc_da_lam(&mut g, dl, &mut da_lam_bo, &mut da_lam_tt)?;
            }
            g
        };
        let dau = dau_ho_so(&g.reviewed)?;
        for (k, v) in dau.cac() {
            dau_hs.dat(k, v.clone());
        }
        if !so_bg.rong() || pham_vi == PhamVi::SuaSauBanGiao {
            g.rows = loc_ban_giao(&mut g, &so_bg, &dau, pham_vi, &mut bg_bo, &mut bg_sua)?;
        }
        if gom {
            nk.in_ra(format!(
                "   {thon} ({ma}): máy đọc {} dòng; bảng rà soát {} dòng → loại bỏ {}",
                g.json_rows.len(),
                g.reviewed.len(),
                g.removed.len()
            ));
            for r in &mut g.rows {
                r.dat("_thon", thon_v.clone());
            }
        }
        let files = match p.manifest.lay("files").map(V::that) {
            Some(V::Ds(d) | V::Bo(d)) => d.clone(),
            _ => return khong_chac("manifest thiếu files"),
        };
        for e in files {
            let ok = match e.that() {
                V::Tu(t) => match t.lay("trang_thai") {
                    Some(v) => v.chu() == Some("ok"),
                    None => return khong_chac("mục manifest thiếu trang_thai"),
                },
                _ => return khong_chac("mục manifest không phải dict"),
            };
            if !ok {
                bo_qua.push(e);
            }
        }
        bo_qua.extend(g.removed.iter().chain(&g.da_lam).chain(&g.ban_giao).cloned().map(V::Tu));
        all_rows.extend(g.rows.iter().cloned());
        removed.extend(g.removed.iter().cloned());
        unreviewed += g.unreviewed;
        if !g.la.is_empty() {
            la.push(format!("{nhan}{}", g.la));
        }
        ra_soat_ds.push(g.ra_soat.clone());
        n_json += g.json_rows.len();
        n_rev += g.reviewed.len();
        cac_stats.push(p.stats.clone());
        let dat: Vec<Tu> = g.rows.iter().filter(|r| !co(r, "_ly_do_chua_dat")).cloned().collect();
        let (cac_ma, c_don) = ma_va_c_don(&dat)?;
        nguon_ho_so.push(NguonHoSo {
            ho_so_dir: p.thu_muc.ho_so.clone(),
            manifest: p.manifest.clone(),
            ma: cac_ma,
            c_don,
        });
    }
    bao_da_lam(dl.as_ref(), &da_lam_bo, &da_lam_tt, nk)?;
    if !bg_bo.rong() {
        let mut theo_bc: TuDien<(String, String, usize)> = TuDien::default();
        for (_, d) in bg_bo.cac() {
            let ngay = match d.lay("ngay") {
                Some(J::Chu(s)) => s.clone(),
                Some(v) if v.co() => return khong_chac("ngày bàn giao không phải chuỗi"),
                _ => String::new(),
            };
            let bc = ten_tep(Path::new(&chu_bg(d, "bao_cao")));
            let k = format!("{ngay}\u{0}{bc}");
            match theo_bc.sua(&k) {
                Some(x) => x.2 += 1,
                None => theo_bc.dat(&k, (ngay, bc, 1)),
            }
        }
        nk.in_ra(format!(
            "   • {} hồ sơ đã bàn giao — không xuất lại (liệt kê ở DoiChieu; xuất cả: --ke-ca-da-ban-giao):",
            bg_bo.dai()
        ));
        let mut cac: Vec<&(String, String, usize)> = theo_bc.cac().iter().map(|(_, x)| x).collect();
        cac.sort_by(|a, b| (&a.0, &a.1).cmp(&(&b.0, &b.1)));
        nk.chi_tiet(
            cac.iter()
                .map(|(ngay, bc, n)| format!("{n} hồ sơ bàn giao ngày {} — {bc}", ngay_vn_cua(Some(&J::Chu(ngay.clone()))))),
        );
    }
    if !bg_sua.rong() {
        nk.in_ra(format!(
            "   ⚠ {} hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát{}:",
            bg_sua.dai(),
            if pham_vi == PhamVi::SuaSauBanGiao {
                ""
            } else {
                " — xuất bản bổ sung: --chi-sua-sau-ban-giao (giao diện: Phạm vi \"Chỉ hồ sơ sửa sau bàn giao\")"
            }
        ));
        let mut cac: Vec<&(String, JTu)> = bg_sua.cac().iter().collect();
        cac.sort_by(|a, b| a.0.cmp(&b.0));
        nk.chi_tiet(cac.iter().map(|(m, d)| format!("{m} (bàn giao {})", ngay_vn_cua(d.lay("ngay")))));
    }
    if all_rows.is_empty() && !ts.chi_cap_nhat_so {
        if pham_vi == PhamVi::SuaSauBanGiao {
            return Err(Loi::Dung(
                "✗ Không có hồ sơ đã bàn giao nào bị sửa sau lần bàn giao — không có gì cho bản bổ sung".to_string(),
            ));
        }
        if !bg_bo.rong() {
            return Err(Loi::Dung(format!(
                "✗ Không còn hồ sơ nào chưa bàn giao để xuất ({} hồ sơ đã bàn giao). Rà soát / OCR thêm rồi xuất lại; xuất lại cả hồ sơ đã bàn \
                 giao: --ke-ca-da-ban-giao (giao diện: Phạm vi \"Tất cả\")",
                bg_bo.dai()
            )));
        }
    }
    let (mut rows, mut chua_dat) = tach_va_dem(&all_rows, n_json, n_rev, removed.len(), unreviewed, nk)?;
    let thieu = thieu_cot(&chua_dat)?;
    let la = la.join(" · ");
    let bao_cao_ocr = if gom { Some(ng.thu_muc_bao_cao_ocr()) } else { None };
    if ts.chi_cap_nhat_so {
        bao_trang_thai_la(&la, nk);
        let log_dir = match &bao_cao_ocr {
            Some(d) => d.join("log"),
            None => doc.first().map(|(_, p)| p.thu_muc.log.clone()).unwrap_or_default(),
        };
        let so = ng.so_theo_doi();
        let mut ghi_so = |ghi: &[Tu], nk: &mut NhatKy| -> Kq<TomTatSo> {
            buoc_cap_nhat_so(ghi, false, so.as_deref(), &mut |v: &DanhDauVao| ng.danh_dau(v), nk)
        };
        let mut tom_tat = ghi_so_ho_so_xong(&rows, &all_rows, &cac_phien.join(", "), &String::new, &mut ghi_so, nk)?;
        // như bản Python: datetime.now() của tóm tắt lấy SAU khi ghi sổ (ghi_so giữ ng nên không gọi được bên trong)
        tom_tat.thoi_gian = ng_bay_gio_iso(ng);
        let p = log_dir.join(TOM_TAT_SO);
        ng.ghi_tom_tat(&p, &tom_tat.tu())?;
        nk.in_ra(format!("\n✓ Tóm tắt: {}", duong(&p)));
        return Ok(());
    }
    if !chua_dat.is_empty() && !ts.tach_chua_dat {
        let noi = if gom {
            let thon: Vec<String> = chua_dat.iter().map(|r| str_hoac(lay(r, "_thon"))).collect::<Kq<_>>()?;
            format!("bảng rà soát của {}", duy_nhat(thon).join(", "))
        } else {
            ra_soat_ds.first().map(|p| ten_tep(p)).unwrap_or_default()
        };
        return Err(Loi::Dung(format!(
            "✗ Còn {} dòng chưa đạt chuẩn trong {noi} (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}). {}Đối chiếu ảnh, điền đủ C/D/I/J và đặt \
             Đã kiểm / Loại bỏ; hoặc chạy với --tach-chua-dat để xuất dòng đạt chuẩn, dòng chưa đạt sang sheet \"Chưa đạt chuẩn\".",
            chua_dat.len(),
            if la.is_empty() {
                String::new()
            } else {
                format!(
                    "Trạng thái rà soát không hợp lệ: {la} — chỉ nhận {}, chọn lại trong ô. ",
                    STATUSES.join(" / ")
                )
            }
        )));
    }
    bao_trang_thai_la(&la, nk);
    let mut stats = if gom {
        cong_stats(&cac_stats)?
    } else {
        cac_stats.first().cloned().unwrap_or_default()
    };
    dat(&mut stats, "bo_qua", V::Ds(bo_qua));
    if gom {
        for r in rows.iter_mut().chain(chua_dat.iter_mut()) {
            let mut ds = vec![V::from(format!(
                "Thôn: {}",
                lay(r, "_thon").map_or(Ok("None".to_string()), str_py)?
            ))];
            match r.lay("_issues").map(V::that) {
                None => {}
                Some(V::Ds(d) | V::Bo(d)) => ds.extend(d.iter().cloned()),
                Some(_) => return khong_chac("_issues không phải danh sách"),
            }
            r.dat("_issues", V::Ds(ds));
        }
    }
    let co_van_de = rows.iter().filter(|r| co(r, "_issues")).count();
    dat(&mut stats, "dong_co_van_de", so_v(co_van_de));

    let (nhan_phien, out_dir, log_dir, mut ten) = match (&bao_cao_ocr, doc.first()) {
        (Some(goc), _) => {
            let out_dir = match ts.out_dir.as_deref().filter(|s| !s.is_empty()) {
                Some(d) => PathBuf::from(d),
                None => goc.join(ng.bay_gio().format("%Y-%m-%d").to_string()),
            };
            let dia_ban = ng.dia_ban();
            let xa = dia_ban.rsplit('/').next().unwrap_or_default().to_string();
            (cac_phien.join(", "), out_dir, goc.join("log"), chuan_hoa_ten(&xa))
        }
        (None, Some((ma, p))) => {
            let out_dir = match ts.out_dir.as_deref().filter(|s| !s.is_empty()) {
                Some(d) => PathBuf::from(d),
                None => p.thu_muc.bao_cao.clone(),
            };
            let don_vi = str_hoac(p.manifest.lay("don_vi"))?;
            (ma.clone(), out_dir, p.thu_muc.log.clone(), chuan_hoa_ten(&don_vi))
        }
        (None, None) => return khong_chac("không có phiên"),
    };
    let mut ddk = true;
    for (_, p) in &doc {
        if str_hoac(p.manifest.lay("loai"))?.to_uppercase() != LOAI_DDK {
            ddk = false;
        }
    }
    let noi_ten = |ten: &str, them: &str| {
        if ten.is_empty() {
            them.to_string()
        } else {
            format!("{ten}_{them}")
        }
    };
    if ddk {
        ten = noi_ten(&ten, "ddk");
    }
    if pham_vi == PhamVi::SuaSauBanGiao {
        ten = noi_ten(&ten, "bo_sung");
    } else if pham_vi == PhamVi::ChuaBanGiao {
        let mut bc = HashSet::new();
        for d in &so_bg_dong {
            if d.lay("phien").and_then(J::chu).is_some_and(|p| cac_phien.iter().any(|x| x == p)) {
                match d.lay("bao_cao") {
                    Some(v) => bc.insert(v.repr()),
                    None => return khong_chac("dòng sổ bàn giao thiếu bao_cao"),
                };
            }
        }
        if !bc.is_empty() {
            ten = noi_ten(&ten, &format!("dot{}", bc.len() + 1));
        }
    }
    let gio = ng.bay_gio().format("%Y-%m-%d_%H%M").to_string();
    let out_path = out_dir.join(format!(
        "BaoCao_ThuThap_OCR_{}{gio}.xlsx",
        if ten.is_empty() { String::new() } else { format!("{ten}_") }
    ));
    nk.in_ra(format!("\n[3] Ghi báo cáo: {}", duong(&out_path)));
    let (out_path, extra) = ng.ghi_bao_cao(&template, &rows, &out_path, &nhan_phien, &stats, &chua_dat)?;
    nk.in_ra(format!(
        "   ✓ {SHEET_DATA} {} dòng ({} hoàn chỉnh; {} cần bổ sung, tô vàng){}",
        extra.dong,
        extra.du_cdij,
        extra.can_bo_sung,
        if chua_dat.is_empty() {
            String::new()
        } else {
            format!("; Chưa đạt chuẩn {} (sheet riêng)", extra.chua_dat)
        }
    ));

    nk.in_ra("\n[4] Tính lại công thức trên bản sao (LibreOffice) và kiểm...");
    let check = ng.kiem_tinh_lai(&out_path, rows.len(), &log_dir)?;
    for (k, dau) in [("kiem", "-"), ("loi", "✗")] {
        let ds = match lay(&check, k).map(V::that) {
            Some(V::Ds(d) | V::Bo(d)) => d.clone(),
            _ => return khong_chac("kết quả kiểm thiếu danh sách"),
        };
        for x in ds {
            nk.in_ra(format!("   {dau} {}", str_py(&x)?));
        }
    }

    let so_ten = ng.so_theo_doi();
    let so = buoc_cap_nhat_so(
        &rows,
        ts.khong_cap_nhat_so,
        so_ten.as_deref(),
        &mut |v: &DanhDauVao| ng.danh_dau(v),
        nk,
    )?;
    let (thu_muc_ho_so, xuat_hs) = match ts.xuat_ho_so.as_deref() {
        Some(cach) => {
            nk.in_ra(TIEU_DE_6);
            let k = {
                let (la_tep, da_co) = (|p: &Path| ng.la_tep(p), |p: &Path| ng.da_co(p));
                let mut dia = Dia::moi(&la_tep, &da_co);
                ke_hoach_ho_so(cach, &nguon_ho_so, &out_path, &mut dia)?
            };
            let kq = ng.chep(&k.kh);
            let (d, t) = bao_xuat_ho_so(k, kq, nk);
            (d, Some(t))
        }
        None => (None, None),
    };
    let (tep_tb, thong_bao) = if ts.thong_bao {
        let (t, v) = ng.thong_bao(&rows, &out_path, ngay_tb, ts.tb_so_dau, nk)?;
        (t, Some(v))
    } else {
        (None, None)
    };

    let thoi_gian = ng.bay_gio().format("%Y-%m-%dT%H:%M:%S").to_string();
    let thong_ke = Tu(stats.0.iter().filter(|(k, _)| k != "bo_qua").cloned().collect());
    let mut result = tu(vec![
        ("batch_id", V::from(nhan_phien.as_str())),
        ("bao_cao", V::from(duong(&out_path))),
        ("mau", V::from(duong(&template))),
        (
            "ra_soat",
            if gom {
                V::Ds(ra_soat_ds.iter().map(|p| V::from(duong(p))).collect())
            } else {
                V::from(ra_soat_ds.first().map(|p| duong(p)).unwrap_or_default())
            },
        ),
        ("thoi_gian", V::from(thoi_gian)),
        ("thong_ke", V::Tu(thong_ke)),
        ("dong", V::So(extra.dong)),
        ("du_CDIJ", V::So(extra.du_cdij)),
        ("can_bo_sung", V::So(extra.can_bo_sung)),
        ("loai_bo_khi_ra_soat", so_v(removed.len())),
        ("chua_kiem", V::So(unreviewed)),
        ("chua_dat_chuan", so_v(chua_dat.len())),
        ("kiem_cong_thuc", V::Tu(check.clone())),
        ("cap_nhat_so", V::Tu(tu(so))),
    ]);
    if let Some(x) = &xuat_hs {
        dat(&mut result, "xuat_ho_so", V::Tu(x.clone()));
    }
    if let Some(t) = &thong_bao
        && t.co()
    {
        dat(&mut result, "thong_bao", t.clone());
    }
    let mut thon_cua: Vec<(String, V)> = Vec::new();
    for (ma, p) in &doc {
        let t = p.manifest.lay("don_vi").filter(|v| v.co()).cloned().unwrap_or_else(|| V::from(""));
        match thon_cua.iter_mut().find(|(m, _)| m == ma) {
            Some(x) => x.1 = t,
            None => thon_cua.push((ma.clone(), t)),
        }
    }
    let mut ho_so_bc: TuDien<Tu> = TuDien::default();
    for r in &rows {
        let ma = crate::ghep::ma_ho_so(r)?;
        if ho_so_bc.lay(&ma).is_none() {
            let thon = match lay(r, "_thon").filter(|v| v.co()) {
                Some(v) => v.clone(),
                None => {
                    let ph = lay(r, "_phien").and_then(V::chu);
                    thon_cua
                        .iter()
                        .find(|(m, _)| Some(m.as_str()) == ph)
                        .map_or_else(|| V::from(""), |(_, t)| t.clone())
                }
            };
            ho_so_bc.dat(
                &ma,
                tu(vec![
                    ("phien", r.lay("_phien").cloned().unwrap_or_else(|| V::from(""))),
                    ("thon", thon),
                    ("dong", V::So(0)),
                    ("dau", V::from(dau_hs.lay(&ma).cloned().unwrap_or_default())),
                ]),
            );
        }
        if let Some(h) = ho_so_bc.sua(&ma)
            && let Some(V::So(n)) = h.0.iter_mut().find(|(k, _)| k == "dong").map(|(_, v)| v)
        {
            *n += 1;
        }
    }
    let n_ho_so = ho_so_bc.dai();
    let mut sua: Vec<String> = bg_sua.khoa();
    sua.sort();
    dat(
        &mut result,
        "ho_so",
        V::Tu(Tu(ho_so_bc
            .cac()
            .iter()
            .map(|(k, v)| (k.clone().into(), V::Tu(v.clone())))
            .collect())),
    );
    dat(&mut result, "pham_vi", pham_vi.ma());
    dat(&mut result, "da_ban_giao_bo", so_v(bg_bo.dai()));
    dat(&mut result, "sua_sau_ban_giao", V::from(sua));
    if let Some(dl) = &dl {
        dat(&mut result, "da_lam", V::Tu(tom_tat_da_lam(dl, &da_lam_bo, &da_lam_tt)));
    }
    if gom {
        dat(&mut result, "phien", V::from(cac_phien.clone()));
        dat(&mut result, "thon_chua_xong", V::from(thon_chua.clone()));
    }
    let ten_bc = ten_tep(&out_path);
    let kiem_path = log_dir.join(format!("{}_kiem.json", crate::gia_tri::than(&ten_bc)));
    ng.ghi_kiem(&kiem_path, &result)?;

    nk.in_ra(format!("\n{vach}"));
    if lay(&check, "dat").is_some_and(V::co) {
        nk.in_ra("✅ BÁO CÁO ĐẠT KIỂM CÔNG THỨC (vẫn cần mở Excel kiểm font/màu/dropdown và truy vết DoiChieu)");
    } else {
        nk.in_ra(format!(
            "⚠ BÁO CÁO CHƯA ĐẠT NGHIỆM THU: xem lỗi ở trên và {}/log/{}",
            if gom {
                "bao_cao_ocr".to_string()
            } else {
                format!("dot/{nhan_phien}")
            },
            ten_tep(&kiem_path)
        ));
    }
    nk.in_ra(format!("📁 {}", duong(&out_path)));
    if let (Some(d), Some(x)) = (&thu_muc_ho_so, &xuat_hs) {
        nk.in_ra(format!(
            "📁 Hồ sơ GCN/GT: {} ({} file, {} hồ sơ)",
            duong(d),
            str_hoac(lay(x, "file"))?,
            str_hoac(lay(x, "ho_so"))?
        ));
    }
    if let Some(t) = &tep_tb {
        let n = thong_bao
            .as_ref()
            .and_then(|v| v.lay("ho_so"))
            .map_or(Ok("None".to_string()), str_py)?;
        nk.in_ra(format!("📁 Thông báo kết quả: {} ({n} thông báo)", duong(t)));
    }
    if gom {
        nk.in_ra(format!(
            "   Gom {} phiên: {nhan_phien}{}",
            cac_phien.len(),
            if thon_chua.is_empty() {
                String::new()
            } else {
                format!("; thôn chưa OCR xong (không có trong báo cáo): {}", thon_chua.join(", "))
            }
        ));
    }
    let st = |k: &str| stats.lay(k).map_or(Ok("None".to_string()), str_py);
    nk.in_ra(format!(
        "   PDF hợp lệ {} / bỏ qua {} / lỗi {}; hồ sơ {}; dòng đạt chuẩn {} (loại bỏ khi rà soát {}); có ghi chú phải kiểm {co_van_de}",
        st("pdf_hop_le")?,
        st("pdf_bo_qua")?,
        st("pdf_loi")?,
        st("ho_so")?,
        extra.dong,
        removed.len()
    ));
    if !chua_dat.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} dòng chưa đạt chuẩn (chưa kiểm {unreviewed}, thiếu C/D/I/J {thieu}) nằm ở sheet \"Chưa đạt chuẩn\", KHÔNG có trong \
             {SHEET_DATA}: rà soát xong thì chạy lại Bước 5 để đưa vào báo cáo",
            chua_dat.len()
        ));
    }
    nk.in_ra(format!(
        "   {n_ho_so} hồ sơ trong báo cáo{} — mang đi bàn giao thì bấm \"Đánh dấu đã bàn giao\" ở Bước 5 trang Chạy bước OCR: lần xuất sau \
         không có lại các hồ sơ này",
        if bg_bo.rong() {
            String::new()
        } else {
            format!(" (đã bỏ {} hồ sơ đã bàn giao)", bg_bo.dai())
        }
    ));
    nk.in_ra(&vach);
    Ok(())
}

fn ng_bay_gio_iso(ng: &mut dyn Nguon) -> String {
    ng.bay_gio().format("%Y-%m-%dT%H:%M:%S").to_string()
}
