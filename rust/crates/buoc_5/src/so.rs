//! Cập nhật sổ theo dõi từ dòng đạt chuẩn: `khoa_to_thua`, `khoa_dong`, `cap_nhat_so` (phần dựng cập nhật; hàm đánh dấu sổ là tham số),
//! bước [5] `_cap_nhat_so` / `_bao_cap_nhat_so`, `--chi-cap-nhat-so` (`chi_cap_nhat_so`, `_ghi_so_ho_so_xong`) và `cap_nhat_so_thang`
//! của máy chủ trung tâm.

use cau_hinh::da_lam::DaLam;
use cau_hinh::tep::TuDien;
use loi::chu::khong_dau;
use loi::gia::{Tu, V};
use loi::py;
use loi::quy_tac::la_dong_ddk;

use crate::ghep::{DiaBan, Ghep, bao_trang_thai_la, ghep_don_vi, ho_so_chua_kiem_het, ma_ho_so, tach_va_dem};
use crate::gia_tri::{fmt, lay, str_hoac, str_py, tu};
use crate::loc::{ToThuaTrung, bao_da_lam, loc_da_lam};
use crate::nhat_ky::NhatKy;
use crate::sai::{Kq, Loi, khong_chac};

/// `TOM_TAT_SO`: tóm tắt của --chi-cap-nhat-so ở dot/<mã phiên>/log/
pub const TOM_TAT_SO: &str = "cap_nhat_so.json";
/// `2_gcn_tracker.SHEET_OCR`
pub const SHEET_OCR: &str = "Hồ sơ OCR";

/// `khoa_to_thua`: mã tờ-thửa của sổ ('047' → '47', '47.0' → '47'; thiếu một → '')
pub fn khoa_to_thua(to: Option<&V>, thua: Option<&V>) -> Kq<String> {
    let s = |v: Option<&V>| v.filter(|v| !v.rong()).map_or(Ok(String::new()), str_py);
    Ok(loi::to::khoa_to_thua(&s(to)?, &s(thua)?))
}

/// `khoa_dong`: V/W; dòng đơn ĐKĐĐ → T/U
pub fn khoa_dong(r: &Tu) -> Kq<String> {
    if la_dong_ddk(r)? {
        khoa_to_thua(lay(r, "T"), lay(r, "U"))
    } else {
        khoa_to_thua(lay(r, "V"), lay(r, "W"))
    }
}

/// Thông tin thửa gửi kèm khi đánh dấu (thửa chưa có trong sổ thì thêm vào sheet Hồ sơ OCR)
#[derive(Debug, Clone, Default)]
pub struct Thua {
    pub v: V,
    pub w: V,
    pub t: V,
    pub u: V,
    pub xa_cu: V,
    /// mọi người đứng tên GCN
    pub chu: Vec<String>,
    pub dien_tich: V,
    pub ma_loai: V,
    pub dia_chi: V,
}

impl Thua {
    /// dict như bản Python
    pub fn tu(&self) -> Tu {
        tu(vec![
            ("V", self.v.clone()),
            ("W", self.w.clone()),
            ("T", self.t.clone()),
            ("U", self.u.clone()),
            ("xa_cu", self.xa_cu.clone()),
            ("chu", V::from(self.chu.clone())),
            ("dien_tich", self.dien_tich.clone()),
            ("ma_loai", self.ma_loai.clone()),
            ("dia_chi", self.dia_chi.clone()),
        ])
    }
}

/// Tham số một lần gọi hàm đánh dấu sổ: `danh_dau(cap_nhat, thua=…, tep=…)` hoặc `danh_dau(cap_nhat, loai='ddk', tep=…)`
pub struct DanhDauVao<'a> {
    /// {mã tờ-thửa: (mã hồ sơ / C, phiên)}
    pub cap_nhat: &'a TuDien<(String, String)>,
    /// None = không truyền (mặc định 'gcn'); Some("ddk")
    pub loai: Option<&'static str>,
    /// None = không truyền
    pub thua: Option<&'a TuDien<Thua>>,
    /// {mã tờ-thửa: [tên file GCN, tên file GT]}
    pub tep: &'a TuDien<[String; 2]>,
}

/// Kết quả đánh dấu: mã tờ-thửa theo việc
#[derive(Debug, Clone, Default)]
pub struct KqSo {
    pub danh_dau: Vec<String>,
    pub da_co: Vec<String>,
    pub khong_co: Vec<String>,
    /// (mã tờ-thửa, mã trong sổ, mã OCR)
    pub xung_dot: Vec<(String, String, String)>,
    pub khong_ap_dung: Vec<String>,
    pub them: Vec<String>,
    pub ghi_chu: Vec<String>,
}

impl KqSo {
    fn noi(&mut self, b: KqSo) {
        self.danh_dau.extend(b.danh_dau);
        self.da_co.extend(b.da_co);
        self.khong_co.extend(b.khong_co);
        self.xung_dot.extend(b.xung_dot);
        self.khong_ap_dung.extend(b.khong_ap_dung);
        self.them.extend(b.them);
        self.ghi_chu.extend(b.ghi_chu);
    }

    /// `{k: len(v) for k, v in kq.items()}` theo thứ tự khóa của 2_gcn_tracker
    pub fn dem(&self) -> Vec<(&'static str, usize)> {
        vec![
            ("danh_dau", self.danh_dau.len()),
            ("da_co", self.da_co.len()),
            ("khong_co", self.khong_co.len()),
            ("xung_dot", self.xung_dot.len()),
            ("khong_ap_dung", self.khong_ap_dung.len()),
            ("them", self.them.len()),
            ("ghi_chu", self.ghi_chu.len()),
        ]
    }
}

/// `gop_tep` của cap_nhat_so
fn gop_tep(d: &mut TuDien<[String; 2]>, k: &str, r: &Tu) -> Kq<()> {
    if d.lay(k).is_none() {
        d.dat(k, [String::new(), String::new()]);
    }
    let Some(t) = d.sua(k) else { return Ok(()) };
    for (i, c) in ["_file_gcn", "_file_gt"].into_iter().enumerate() {
        if let Some(o) = t.get_mut(i)
            && o.is_empty()
            && let Some(v) = lay(r, c).filter(|v| v.co())
        {
            *o = str_py(v)?;
        }
    }
    Ok(())
}

/// `cap_nhat_so` với hàm đánh dấu `danh_dau` → (kết quả, [mã hồ sơ của dòng thiếu tờ/thửa]). Lỗi của danh_dau trả nguyên.
pub fn cap_nhat_so<E: From<Loi>>(rows: &[Tu], danh_dau: &mut dyn FnMut(&DanhDauVao) -> Result<KqSo, E>) -> Result<(KqSo, Vec<String>), E> {
    let mut cap_nhat: TuDien<(String, String)> = TuDien::default();
    let mut cap_nhat_don: TuDien<(String, String)> = TuDien::default();
    let mut thua: TuDien<Thua> = TuDien::default();
    let (mut tep, mut tep_don) = (TuDien::default(), TuDien::default());
    let mut thieu = Vec::new();
    for r in rows {
        let k = khoa_dong(r)?;
        if k.is_empty() {
            thieu.push(str_hoac(lay(r, "_ma_ho_so"))?);
            continue;
        }
        let phien = str_hoac(lay(r, "_phien"))?;
        if la_dong_ddk(r).map_err(Loi::from)? {
            let c = lay(r, "C").filter(|v| v.co()).or_else(|| lay(r, "_ma_ho_so"));
            let c_ma = str_hoac(c)?;
            if cap_nhat_don.lay(&k).is_none() {
                cap_nhat_don.dat(&k, (c_ma.clone(), phien));
            }
            if cap_nhat_don.lay(&k).is_some_and(|x| x.0 == c_ma) {
                gop_tep(&mut tep_don, &k, r)?;
            }
            continue;
        }
        let ma = str_hoac(lay(r, "_ma_ho_so"))?;
        if cap_nhat.lay(&k).is_none() {
            cap_nhat.dat(&k, (ma.clone(), phien));
        }
        if cap_nhat.lay(&k).is_some_and(|x| x.0 != ma) {
            continue;
        }
        gop_tep(&mut tep, &k, r)?;
        if thua.lay(&k).is_none() {
            let g = |c: &str| lay(r, c).cloned().unwrap_or_default();
            let dia_chi = lay(r, "_dia_chi_goc")
                .filter(|v| v.co())
                .or_else(|| lay(r, "X"))
                .cloned()
                .unwrap_or_default();
            thua.dat(
                &k,
                Thua {
                    v: g("V"),
                    w: g("W"),
                    t: g("T"),
                    u: g("U"),
                    xa_cu: lay(r, "_xa_cu").filter(|v| v.co()).cloned().unwrap_or_else(|| V::from("")),
                    chu: Vec::new(),
                    dien_tich: g("AA"),
                    ma_loai: g("Z"),
                    dia_chi,
                },
            );
        }
        let ten = py::noi_tu(&str_hoac(lay(r, "H"))?);
        if let Some(t) = thua.sua(&k)
            && !ten.is_empty()
            && !t.chu.iter().any(|x| khong_dau(x) == khong_dau(&ten))
        {
            t.chu.push(ten);
        }
    }
    let mut kq = if cap_nhat.rong() {
        KqSo::default()
    } else {
        danh_dau(&DanhDauVao {
            cap_nhat: &cap_nhat,
            loai: None,
            thua: Some(&thua),
            tep: &tep,
        })?
    };
    if !cap_nhat_don.rong() {
        let kq2 = danh_dau(&DanhDauVao {
            cap_nhat: &cap_nhat_don,
            loai: Some("ddk"),
            thua: None,
            tep: &tep_don,
        })?;
        kq.noi(kq2);
    }
    Ok((kq, thieu))
}

/// `_thu_tu_to_thua`: sắp mã tờ-thửa theo số tờ rồi số thửa; phần không phải số so như chữ
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct ThuTu(Vec<(u8, (usize, String), String)>);

/// `_thu_tu_to_thua`
pub fn thu_tu_to_thua(k: &str) -> Kq<ThuTu> {
    let mut ra = Vec::new();
    for x in k.split('_') {
        if py::isdigit(x) {
            let mut so = String::new();
            for c in x.chars() {
                match py::gia_tri_so(c) {
                    Some(d) => so.push(char::from_digit(d, 10).unwrap_or('0')),
                    None => return khong_chac("int() của chữ số không thập phân"),
                }
            }
            let so = so.trim_start_matches('0').to_string();
            ra.push((0, (so.len(), so), String::new()));
        } else {
            ra.push((1, (0, String::new()), x.to_string()));
        }
    }
    Ok(ThuTu(ra))
}

fn sap_to_thua(ds: &[String]) -> Kq<Vec<String>> {
    let mut cap = ds.iter().map(|k| Ok((thu_tu_to_thua(k)?, k.clone()))).collect::<Kq<Vec<_>>>()?;
    cap.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(cap.into_iter().map(|(_, k)| k).collect())
}

/// Lỗi khi ghi sổ ở bước [5] (bản Python bắt bốn loại đầu, chỉ cảnh báo)
#[derive(Debug)]
pub enum LoiSo {
    /// PermissionError: sổ đang mở trong Excel
    Quyen,
    /// 2_gcn_tracker.RegisterChanged
    DaDoi,
    /// 2_gcn_tracker.OldRegisterStructure(câu)
    CauTrucCu(String),
    /// OSError / KeyError / ValueError: (tên loại, `str(e)`)
    Khac(String, String),
    /// Lỗi khác: dừng bước như bản Python
    Loi(Loi),
}

impl From<Loi> for LoiSo {
    fn from(e: Loi) -> LoiSo {
        LoiSo::Loi(e)
    }
}

/// Tóm tắt ghi sổ cho _kiem.json / cap_nhat_so.json: {'bo_qua': …} | {'loi': …} | {việc: số thửa…, 'thieu_vw': n}
pub type TomTatSo = Vec<(&'static str, V)>;

/// `_cap_nhat_so` (bước [5]). `so`: tên file sổ theo dõi khi đã có sổ (None = chưa có); `danh_dau` ghi sổ. Lỗi `LoiSo::Loi` → dừng.
pub fn buoc_cap_nhat_so(
    rows: &[Tu],
    khong_cap_nhat: bool,
    so: Option<&str>,
    danh_dau: &mut dyn FnMut(&DanhDauVao) -> Result<KqSo, LoiSo>,
    nk: &mut NhatKy,
) -> Kq<TomTatSo> {
    nk.in_ra(
        "\n[5] Cập nhật sổ theo dõi (Đã thu GCN + Hồ sơ GCN/GT + phiên theo Mã tờ-thửa = Số tờ/Số thửa BĐĐC V/W; đơn ĐKĐĐ theo T/U)...",
    );
    if khong_cap_nhat {
        nk.in_ra("   - bỏ qua cập nhật sổ (--khong-cap-nhat-so)");
        return Ok(vec![("bo_qua", V::from("--khong-cap-nhat-so"))]);
    }
    let Some(ten) = so else {
        nk.in_ra("   - bỏ qua cập nhật sổ: chưa có sổ theo dõi (Bước 2 tạo sổ)");
        return Ok(vec![("bo_qua", V::from("chua_co_so"))]);
    };
    match cap_nhat_so(rows, danh_dau) {
        Ok((kq, thieu)) => bao_cap_nhat_so(rows, &kq, &thieu, nk),
        Err(LoiSo::Quyen) => {
            nk.in_ra(format!(
                "   ⚠ Không ghi được sổ {ten} (đang mở trong Excel?) — đóng Excel rồi chạy lại Bước 5; báo cáo vẫn đã ghi"
            ));
            Ok(vec![("loi", V::from("PermissionError"))])
        }
        Err(LoiSo::DaDoi) => {
            nk.in_ra(format!(
                "   ⚠ Sổ {ten} liên tục bị ghi ở nơi khác — chạy lại Bước 5 sau; báo cáo vẫn đã ghi"
            ));
            Ok(vec![("loi", V::from("RegisterChanged"))])
        }
        Err(LoiSo::CauTrucCu(cau)) => {
            nk.in_ra(format!("   ⚠ {cau}; báo cáo vẫn đã ghi"));
            Ok(vec![("loi", V::from("OldRegisterStructure"))])
        }
        Err(LoiSo::Khac(loai, cau)) => {
            nk.in_ra(format!("   ⚠ Không cập nhật được sổ ({loai}: {cau}); báo cáo vẫn đã ghi"));
            Ok(vec![("loi", V::from(format!("{loai}: {cau}")))])
        }
        Err(LoiSo::Loi(e)) => Err(e),
    }
}

/// `_bao_cap_nhat_so`: in kết quả cap_nhat_so → tóm tắt {việc: số thửa}
pub fn bao_cap_nhat_so(rows: &[Tu], kq: &KqSo, thieu: &[String], nk: &mut NhatKy) -> Kq<TomTatSo> {
    let mut ho_so_cua: TuDien<Vec<String>> = TuDien::default();
    for r in rows {
        let k = khoa_dong(r)?;
        if !k.is_empty() {
            if ho_so_cua.lay(&k).is_none() {
                ho_so_cua.dat(&k, Vec::new());
            }
            let ma = str_hoac(lay(r, "_ma_ho_so"))?;
            if let Some(ds) = ho_so_cua.sua(&k)
                && !ds.contains(&ma)
            {
                ds.push(ma);
            }
        }
    }
    let hs = |k: &str| ho_so_cua.lay(k).map(|d| d.join(", ")).unwrap_or_default();
    let ds_hs = |ds: &[String]| -> Kq<Vec<String>> { Ok(sap_to_thua(ds)?.iter().map(|k| format!("{k} — {}", hs(k))).collect()) };
    nk.in_ra(format!(
        "   ✓ Đánh dấu {} thửa \"Đã thu GCN\" (hồ sơ đơn ĐKĐĐ: \"Đã thu CCCD\"); {} thửa đã đánh dấu từ trước{}",
        kq.danh_dau.len(),
        kq.da_co.len(),
        if !kq.danh_dau.is_empty() || !kq.them.is_empty() || !kq.ghi_chu.is_empty() {
            " (bản trước khi ghi ở theo_doi/sao_luu/)"
        } else {
            ""
        }
    ));
    if !kq.them.is_empty() {
        nk.in_ra(format!(
            "   ✓ Thêm {} thửa có hồ sơ GCN/GT nhưng không có trong bảng phân loại Bước 1 vào sổ (Sheet nguồn \"{SHEET_OCR}\", Ghi chú ghi khác \
             biệt) (mã tờ-thửa — hồ sơ):",
            kq.them.len()
        ));
        nk.chi_tiet(ds_hs(&kq.them)?);
    }
    if !kq.ghi_chu.is_empty() {
        nk.in_ra(format!(
            "   - {} thửa có chủ / diện tích trên GCN khác sổ — đã ghi vào cột Ghi chú (mã tờ-thửa — hồ sơ):",
            kq.ghi_chu.len()
        ));
        nk.chi_tiet(ds_hs(&kq.ghi_chu)?);
    }
    if !kq.khong_co.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} mã tờ-thửa (V/W) không có trong sổ — kiểm V/W trong bảng rà soát (mã tờ-thửa — hồ sơ):",
            kq.khong_co.len()
        ));
        nk.chi_tiet(ds_hs(&kq.khong_co)?);
    }
    if !thieu.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} dòng không có Số tờ / Số thửa BĐĐC (V/W), không đánh dấu được:",
            thieu.len()
        ));
        let mut dong = Vec::new();
        for r in rows {
            if !khoa_dong(r)?.is_empty() {
                continue;
            }
            let id = match lay(r, "_id") {
                Some(v) if v.co() => str_py(v)?,
                _ => "thêm tay".to_string(),
            };
            let ly_do = match lay(r, "_ly_do_vw") {
                Some(v) if v.co() => format!(" — {}", str_py(v)?),
                _ => String::new(),
            };
            dong.push(format!(
                "{} ({id}) {} — tờ/thửa trên GCN (T/U): {} / {}{ly_do}",
                str_hoac(lay(r, "_ma_ho_so"))?,
                fmt(lay(r, "H"))?,
                fmt(lay(r, "T"))?,
                fmt(lay(r, "U"))?
            ));
        }
        nk.chi_tiet(dong);
    }
    if !kq.khong_ap_dung.is_empty() {
        nk.in_ra(format!(
            "   - {} thửa sổ ghi \"Không áp dụng\" — giữ nguyên (mã tờ-thửa — hồ sơ):",
            kq.khong_ap_dung.len()
        ));
        nk.chi_tiet(ds_hs(&kq.khong_ap_dung)?);
    }
    if !kq.xung_dot.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} thửa sổ đã có mã hồ sơ khác (cột Hồ sơ GCN/GT / Đơn ĐKĐĐ) — giữ mã trong sổ:",
            kq.xung_dot.len()
        ));
        let mut cap = kq.xung_dot.iter().map(|x| Ok((thu_tu_to_thua(&x.0)?, x))).collect::<Kq<Vec<_>>>()?;
        cap.sort_by(|a, b| a.0.cmp(&b.0));
        nk.chi_tiet(cap.iter().map(|(_, (k, a, b))| format!("{k}: sổ {a} ≠ OCR {b}")));
    }
    let mut ra: TomTatSo = kq
        .dem()
        .into_iter()
        .map(|(k, n)| (k, V::So(i64::try_from(n).unwrap_or(i64::MAX))))
        .collect();
    ra.push(("thieu_vw", V::So(i64::try_from(thieu.len()).unwrap_or(i64::MAX))));
    Ok(ra)
}

/// Tóm tắt --chi-cap-nhat-so / cap_nhat_so_thang (dict của `_ghi_so_ho_so_xong`)
#[derive(Debug, Clone)]
pub struct TomTatHoSoXong {
    pub batch_id: String,
    /// `datetime.now().isoformat(timespec='seconds')`
    pub thoi_gian: String,
    pub dong: usize,
    pub ho_so: Vec<String>,
    pub ho_so_cho: Vec<String>,
    pub cap_nhat_so: TomTatSo,
}

impl TomTatHoSoXong {
    /// dict như bản Python
    pub fn tu(&self) -> Tu {
        let so = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
        let ds = |d: &[String]| V::from(d.to_vec());
        tu(vec![
            ("batch_id", V::from(self.batch_id.as_str())),
            ("thoi_gian", V::from(self.thoi_gian.as_str())),
            ("dong", so(self.dong)),
            ("ho_so", ds(&self.ho_so)),
            ("ho_so_cho", ds(&self.ho_so_cho)),
            ("cap_nhat_so", V::Tu(tu(self.cap_nhat_so.clone()))),
        ])
    }
}

/// `_ghi_so_ho_so_xong`: chọn dòng của hồ sơ đã rà soát hết dòng, ghi_so(dòng) → tóm tắt. `bay_gio`: giờ ISO đến giây.
pub fn ghi_so_ho_so_xong(
    rows: &[Tu],
    all_rows: &[Tu],
    nhan_phien: &str,
    bay_gio: &dyn Fn() -> String,
    ghi_so: &mut dyn FnMut(&[Tu], &mut NhatKy) -> Kq<TomTatSo>,
    nk: &mut NhatKy,
) -> Kq<TomTatHoSoXong> {
    let mut cho = ho_so_chua_kiem_het(all_rows)?;
    cho.sort();
    let mut ghi = Vec::new();
    for r in rows {
        if !cho.contains(&ma_ho_so(r)?) {
            ghi.push(r.clone());
        }
    }
    let mut ho_so: Vec<String> = ghi.iter().map(ma_ho_so).collect::<Kq<_>>()?;
    ho_so.sort();
    ho_so.dedup();
    let dau: Vec<&str> = cho.iter().take(5).map(String::as_str).collect();
    nk.in_ra(format!(
        "   Ghi sổ cho {} dòng đạt chuẩn của {} hồ sơ đã rà soát hết dòng{}",
        ghi.len(),
        ho_so.len(),
        if cho.is_empty() {
            String::new()
        } else {
            format!(
                "; {} hồ sơ còn dòng chưa kiểm — chờ lần sau: {}{}",
                cho.len(),
                dau.join(", "),
                if cho.len() > 5 { " …" } else { "" }
            )
        }
    ));
    let so = if ghi.is_empty() {
        nk.in_ra("\n[5] Không có dòng để ghi sổ");
        vec![("bo_qua", V::from("khong_co_dong"))]
    } else {
        ghi_so(&ghi, nk)?
    };
    Ok(TomTatHoSoXong {
        batch_id: nhan_phien.to_string(),
        thoi_gian: bay_gio(),
        dong: ghi.len(),
        ho_so,
        ho_so_cho: cho,
        cap_nhat_so: so,
    })
}

/// `cap_nhat_so_thang`: --chi-cap-nhat-so của MỘT phiên trên dữ liệu trong bộ nhớ (máy chủ trung tâm). cac_hs: JSON hồ sơ;
/// ra_soat: tên bảng rà soát (chỉ để in); reviewed: dòng của bảng; dl: danh sách đã làm; danh_dau: hàm đánh dấu sổ. Lỗi của danh_dau
/// (`LoiSo`) trả nguyên cho người gọi. → (tóm tắt, chữ in ra).
#[allow(clippy::too_many_arguments)]
pub fn cap_nhat_so_thang(
    ma_phien: &str,
    manifest: &V,
    cac_hs: &[V],
    ra_soat: &std::path::Path,
    reviewed: Vec<Tu>,
    dl: Option<&DaLam>,
    db: &DiaBan,
    bay_gio: &dyn Fn() -> String,
    danh_dau: &mut dyn FnMut(&DanhDauVao) -> Result<KqSo, LoiSo>,
    nk: &mut NhatKy,
) -> Result<TomTatHoSoXong, LoiSo> {
    let n_rev = reviewed.len();
    let mut g: Ghep = ghep_don_vi(ma_phien, manifest, db, |don_vi| {
        crate::ghep::ghep_bang(cac_hs, ra_soat, reviewed, &[], None, "", db, don_vi, nk)
    })?;
    let (mut da_lam_bo, mut da_lam_tt): (TuDien<_>, Vec<ToThuaTrung>) = (TuDien::default(), Vec::new());
    if let Some(dl) = dl {
        g.rows = loc_da_lam(&mut g, dl, &mut da_lam_bo, &mut da_lam_tt)?;
    }
    bao_da_lam(dl, &da_lam_bo, &da_lam_tt, nk)?;
    let (rows, _) = tach_va_dem(&g.rows, g.json_rows.len(), n_rev, g.removed.len(), g.unreviewed, nk)?;
    bao_trang_thai_la(&g.la, nk);
    let mut loi_so: Option<LoiSo> = None;
    let mut ghi_so = |ghi: &[Tu], nk: &mut NhatKy| -> Kq<TomTatSo> {
        nk.in_ra("\n[5] Cập nhật sổ theo dõi…");
        match cap_nhat_so(ghi, danh_dau) {
            Ok((kq, thieu)) => bao_cap_nhat_so(ghi, &kq, &thieu, nk),
            Err(e) => {
                loi_so = Some(e);
                Err(Loi::KhongChac("lỗi ghi sổ"))
            }
        }
    };
    match ghi_so_ho_so_xong(&rows, &g.rows, ma_phien, bay_gio, &mut ghi_so, nk) {
        Ok(t) => Ok(t),
        Err(e) => Err(loi_so.unwrap_or_else(|| LoiSo::from(e))),
    }
}
