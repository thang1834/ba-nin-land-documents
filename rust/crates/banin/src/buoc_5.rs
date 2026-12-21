//! `banin buoc-5`: Bước 5 (scripts/5_export_ocr_report.py) — phần tính ở crate `buoc_5`, ở đây là phần đọc ghi thật (trait
//! `buoc_5::chay::Nguon`): file phiên, bảng rà soát (`so_sach`), mẫu và BIEU 01 (`bao_cao_5`), LibreOffice tính lại, sổ theo dõi
//! (`so_theo_doi`), chép hồ sơ, file kiểm.
//!
//! Nhường bản Python (mã [`nhuong::MA_NHUONG`], đã hoàn tác file vừa ghi): `--thong-bao` (Word: `thong_bao_kq.xuat`), mọi lỗi mà bản Python báo
//! bằng câu của thư viện (JSON / xlsx hỏng, lỗi đọc ghi lạ), địa bàn chưa khai mã xã (tra bảng địa chỉ 2 cấp), sổ phải thêm sheet HỒ SƠ
//! OCR, và mọi `KhongChac` của phần tính. Chữ in ra gom tới cuối lượt rồi in một lần.

use std::borrow::Cow;
use std::cell::RefCell;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use buoc_2::danh_dau::{GtThua, ThamSo as ThamSoSo};
use buoc_2::o::O;
use buoc_2::tu::Tu as TuB2;
use buoc_5::chay::{self, Extra, KiemMau, MaXa, Nguon, PhienDoc, ThuMuc};
use buoc_5::gia_tri::duong;
use buoc_5::ho_so::KeHoachChep;
use buoc_5::nhat_ky::NhatKy;
use buoc_5::so::{DanhDauVao, KqSo, LoiSo};
use buoc_5::tham_so::{self as ts5, KHAI_BAO, ThamSo};
use buoc_5::{Kq, Loi};
use cau_hinh::duong_dan::{CuaDiaBan, thu_muc_dot};
use cau_hinh::json::{self, J, Tu as JTu};
use cau_hinh::{CauHinh, bang_tinh, find_libreoffice, tep};
use chrono::{Local, NaiveDateTime};
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::quy_doi::Bang;

use crate::nhuong::{self, SoGhi};
use crate::so_theo_doi::{self, chep2, o_tu_v};
use crate::tham_so::{GiaTri, Kieu, Lenh, ThamSo as Ts};

/// Giây chờ LibreOffice tính lại báo cáo (`recalc_check`: timeout=600)
const HAN_TINH_LAI: u64 = 600;

pub fn lenh() -> Lenh {
    Lenh {
        ten: "buoc-5",
        mo_ta: ts5::MO_TA,
        tham_so: KHAI_BAO
            .iter()
            .map(|k| Ts {
                ten: k.ten,
                kieu: match k.kieu {
                    ts5::Kieu::Mot => Kieu::Mot,
                    ts5::Kieu::Co => Kieu::Co,
                    ts5::Kieu::Chon(c) => Kieu::Chon(c),
                    ts5::Kieu::SoNguyen => Kieu::SoNguyen,
                    ts5::Kieu::Nhieu => Kieu::Nhieu,
                },
                gia_tri: k.gia_tri,
                giup: k.giup,
                bat_buoc: false,
                nhom: k.nhom,
            })
            .collect(),
    }
}

/// Giá trị đã đọc → `args` của script (`--template` mặc định `config.EXCEL_OCR_TEMPLATE`)
fn tham_so(g: &GiaTri, mau: &str) -> ThamSo {
    let mot = |k: &str| g.lay(k).map(str::to_string);
    ThamSo {
        cac_dot: g.co("--dot").then(|| g.cac("--dot").to_vec()),
        ca_xa: g.co("--ca-xa"),
        kem_ddk: g.co("--kem-ddk"),
        dia_ban: mot("--dia-ban"),
        template: mot("--template").unwrap_or_else(|| mau.to_string()),
        out_dir: mot("--out-dir"),
        ra_soat: mot("--ra-soat"),
        tach_chua_dat: g.co("--tach-chua-dat"),
        khong_cap_nhat_so: g.co("--khong-cap-nhat-so"),
        chi_cap_nhat_so: g.co("--chi-cap-nhat-so"),
        xuat_ho_so: mot("--xuat-ho-so"),
        thong_bao: g.co("--thong-bao"),
        tb_so_dau: g.lay("--tb-so-dau").and_then(|s| loi::py::cat(s).parse().ok()),
        tb_ngay: mot("--tb-ngay"),
        ke_ca_da_ban_giao: g.co("--ke-ca-da-ban-giao"),
        chi_sua_sau_ban_giao: g.co("--chi-sua-sau-ban-giao"),
        excel_dia_chinh: mot("--excel-dia-chinh"),
        ban_giao_hai_bo: g.co("--ban-giao-hai-bo"),
    }
}

/// Các câu `parser.error` sau khi đọc tham số
pub fn kiem_tham_so(g: &GiaTri) -> String {
    ts5::kiem_tham_so(&tham_so(g, "")).err().unwrap_or_default()
}

pub fn chay(c: &mut CauHinh, g: &GiaTri) -> cau_hinh::Kq<u8> {
    let mau = tep::chu(&c.duong_chung().excel_ocr_template);
    let ts = tham_so(g, &mau);
    if ts.thong_bao {
        return nhuong::ket("buoc-5", nhuong::nhuong("--thong-bao: Word thong_bao_kq"));
    }
    if ts.excel_dia_chinh.is_some() || ts.ban_giao_hai_bo {
        return nhuong::ket("buoc-5", nhuong::nhuong("--excel-dia-chinh/--ban-giao-hai-bo: ocr.ban_giao_hai_bo"));
    }
    let Ok(ngay_tb) = ts5::kiem_tham_so(&ts) else {
        return nhuong::ket("buoc-5", nhuong::nhuong("tham số"));
    };
    let ra = Rc::new(RefCell::new(String::new()));
    let mut nk = NhatKy::theo({
        let ra = Rc::clone(&ra);
        move |s: &str| ra.borrow_mut().push_str(s)
    });
    let mut ng = May {
        c,
        dd: None,
        ra: Rc::clone(&ra),
        ghi: SoGhi::default(),
        nhuong: None,
    };
    let kq = chay::chay(&ts, ngay_tb, &mut ng, &mut nk);
    let ly_do = ng.nhuong.take();
    let nhuong = ly_do.is_some();
    let in_ra = |ra: &Rc<RefCell<String>>| {
        let mut o = std::io::stdout().lock();
        let _ = o.write_all(ra.borrow().as_bytes());
        let _ = o.flush();
    };
    match kq {
        Ok(()) if !nhuong => {
            in_ra(&ra);
            Ok(0)
        }
        Err(Loi::Dung(cau)) if !nhuong => {
            in_ra(&ra);
            Err(cau_hinh::Loi::Dung(cau))
        }
        kq => {
            ng.ghi.hoan_tac();
            let ly_do = match (ly_do, kq) {
                (Some(l), _) => l,
                (None, Err(Loi::KhongChac(l))) => l.to_string(),
                (None, Err(Loi::CauHinh(e))) => e.ten().to_string(),
                _ => String::new(),
            };
            nhuong::ket("buoc-5", nhuong::nhuong(ly_do))
        }
    }
}

/// Phần đọc ghi trên máy.
struct May<'a> {
    c: &'a mut CauHinh,
    dd: Option<CuaDiaBan>,
    /// chữ in ra (chung với NhatKy của `chay`)
    ra: Rc<RefCell<String>>,
    ghi: SoGhi,
    /// Gặp chỗ phải nhường bản Python ở nơi trait không trả được lỗi
    nhuong: Option<String>,
}

fn kc<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}

/// `json.load` → giá trị; số quá 64 bit → None
fn v_tu_j(j: J) -> Option<V> {
    Some(match j {
        J::Rong => V::Rong,
        J::Dung(b) => V::Dung(b),
        J::Nguyen(n) => V::So(n),
        J::Lon(_) => return None,
        J::Thuc(x) => V::Thuc(x),
        J::Chu(s) => V::Chu(s),
        J::Ds(d) => V::Ds(d.into_iter().map(v_tu_j).collect::<Option<_>>()?),
        J::Tu(t) => V::Tu(Tu(t
            .0
            .into_iter()
            .map(|(k, v)| Some((Cow::Owned(k), v_tu_j(v)?)))
            .collect::<Option<_>>()?)),
    })
}

/// `json.dump(…, default=str)`: ngày thành chuỗi, bộ thành danh sách
fn j_tu_v(v: &V) -> J {
    match v {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::Nguyen(*n),
        V::Thuc(x) => J::Thuc(*x),
        V::Chu(s) => J::Chu(s.clone()),
        V::Ngay(n) => J::Chu(n.iso()),
        V::Ds(d) | V::Bo(d) => J::Ds(d.iter().map(j_tu_v).collect()),
        V::Tu(t) => J::Tu(JTu(t.0.iter().map(|(k, v)| (k.to_string(), j_tu_v(v))).collect())),
        V::Chung(x) => j_tu_v(x),
    }
}

/// Đọc file JSON → giá trị; hỏng / không đọc được → None (bản Python báo câu của json / OSError: nhường)
fn doc_json(p: &Path) -> Option<V> {
    let b = fs::read(p).ok()?;
    v_tu_j(json::doc_byte(&b).ok()?)
}

impl May<'_> {
    fn dd(&self) -> Kq<&CuaDiaBan> {
        self.dd.as_ref().ok_or(Loi::KhongChac("chưa áp dụng địa bàn"))
    }

    fn tao_thu_muc(&mut self, d: &Path) -> Kq<()> {
        self.ghi.tao_thu_muc(d).or_else(|_| kc("không tạo được thư mục"))
    }
}

/// `danh_dau(cap_nhat, loai=, thua=, tep=)` → tham số của `buoc_2`
fn tham_so_so(vao: &DanhDauVao) -> Result<ThamSoSo, LoiSo> {
    let chu = |s: &str| O::Chu(s.to_string());
    let mut thua = Vec::new();
    for (k, t) in vao.thua.map(|t| t.cac()).unwrap_or_default() {
        let mut d: TuB2<GtThua> = TuB2::new();
        let o = |v: &V| o_tu_v(v).map_err(|_| LoiSo::Loi(Loi::KhongChac("giá trị thửa lạ")));
        for (ten, v) in [("V", &t.v), ("W", &t.w), ("T", &t.t), ("U", &t.u), ("xa_cu", &t.xa_cu)] {
            d.dat(ten.to_string(), GtThua::O(o(v)?));
        }
        d.dat("chu".to_string(), GtThua::Ds(t.chu.iter().map(|x| chu(x)).collect()));
        for (ten, v) in [("dien_tich", &t.dien_tich), ("ma_loai", &t.ma_loai), ("dia_chi", &t.dia_chi)] {
            d.dat(ten.to_string(), GtThua::O(o(v)?));
        }
        thua.push((chu(k), d));
    }
    Ok(ThamSoSo {
        cap_nhat: vao.cap_nhat.cac().iter().map(|(k, (a, b))| (chu(k), chu(a), chu(b))).collect(),
        loai_ddk: vao.loai == Some("ddk"),
        thua,
        tep: vao.tep.cac().iter().map(|(k, [a, b])| (chu(k), (chu(a), chu(b)))).collect(),
    })
}

impl Nguon for May<'_> {
    fn ap_dung_dia_ban(&mut self, dia_ban: Option<&str>) -> Kq<()> {
        self.dd = Some(self.c.ap_dung_dia_ban(dia_ban, None)?);
        Ok(())
    }

    fn thon(&mut self) -> Kq<Vec<String>> {
        Ok(cau_hinh::khai_bao::doc_thon(&self.dd()?.thon))
    }

    fn cau_khai_dia_ban(&mut self, muc: &str) -> String {
        self.c.cau_khai_dia_ban(muc)
    }

    fn co_tong_ket(&mut self, ma_phien: &str) -> Kq<bool> {
        Ok(thu_muc_dot(ma_phien, &self.dd()?.dot)?.tong_ket.exists())
    }

    fn doc_phien(&mut self, ma_phien: &str) -> Kq<PhienDoc> {
        let td = thu_muc_dot(ma_phien, &self.dd()?.dot)?;
        if !td.tong_ket.exists() {
            return Err(Loi::Dung(chay::cau_chua_co_ket_qua(ma_phien, &td.dot)));
        }
        let Some(V::Tu(stats)) = doc_json(&td.tong_ket) else {
            return kc("tong_ket.json hỏng / không phải dict");
        };
        let Some(manifest) = doc_json(&td.manifest) else {
            return kc("manifest.json hỏng / mất");
        };
        Ok(PhienDoc {
            thu_muc: ThuMuc {
                dot: td.dot,
                ho_so: td.ho_so,
                log: td.log,
                bao_cao: td.bao_cao,
            },
            stats,
            manifest,
        })
    }

    fn co_tep(&mut self, p: &Path) -> bool {
        p.exists()
    }

    fn kiem_mau(&mut self, mau: &Path) -> Kq<KiemMau> {
        let b = fs::read(mau).or_else(|_| kc("không đọc được mẫu"))?;
        let (m, van_de) = bao_cao_5::kiem_mau(&b).or_else(|_| kc("mẫu lạ"))?;
        Ok(match m {
            Some(m) => KiemMau {
                cong_thuc: m.cong_thuc.iter().map(|(cot, _, _)| cot.clone()).collect(),
                dong_cu: V::So(i64::from(m.dong_cu)),
                van_de,
            },
            None => KiemMau {
                van_de,
                ..KiemMau::default()
            },
        })
    }

    fn da_lam(&mut self) -> Kq<(Option<cau_hinh::da_lam::DaLam>, String)> {
        let dd = self.dd()?.clone();
        let ra = Rc::clone(&self.ra);
        let mut bao = |s: &str| {
            let mut ra = ra.borrow_mut();
            ra.push_str(s);
            ra.push('\n');
        };
        // đệm data/_he_thong/da_lam/ (dùng chung với bản Python): nhường thì bỏ cả đệm vừa ghi
        let he_thong = self.c.duong_chung().he_thong;
        let (c1, c2) = (self.ghi.chup_thu_muc(&he_thong), self.ghi.chup_thu_muc(&he_thong.join("da_lam")));
        let kq = cau_hinh::da_lam::hay_none(self.c, &dd.dia_ban, &dd.input_excel, &mut bao);
        self.ghi.sau_chup(c1);
        self.ghi.sau_chup(c2);
        Ok(kq?)
    }

    fn so_ban_giao(&mut self) -> Kq<Result<Vec<JTu>, String>> {
        let p = cau_hinh::ban_giao::duong_dan(&self.dd()?.dir);
        match cau_hinh::ban_giao::doc(&p) {
            Ok(d) => Ok(Ok(d)),
            Err(cau_hinh::Loi::GiaTri(cau)) => Ok(Err(cau)),
            Err(_) => kc("sổ bàn giao"),
        }
    }

    fn dia_ban_ghep(&mut self) -> Kq<(MaXa, Option<Bang>)> {
        let ma = self.c.doc_ma_xa(None, None);
        let ma_xa: MaXa = if ma.is_empty() {
            Box::new(|_| Err(loi::Loi::KhongChac("tra mã xã theo bảng địa chỉ 2 cấp")))
        } else {
            Box::new(move |_| Ok(ma.clone()))
        };
        let bang = cau_hinh::khai_bao::bang_quy_doi(self.c.quy_doi_to(None, None).as_ref()).or_else(|_| kc("bảng quy đổi tờ"))?;
        Ok((ma_xa, bang))
    }

    fn bang_ra_soat(&mut self, thu_muc_phien: &Path) -> PathBuf {
        cau_hinh::phien::bang_ra_soat(thu_muc_phien)
    }

    fn doc_bang(&mut self, bang: &Path) -> Kq<Vec<Tu>> {
        so_sach::ra_soat::doc(bang, false).map_err(|e| match e {
            so_sach::Loi::Py(cau_hinh::Loi::Dung(cau)) => Loi::Dung(cau),
            _ => Loi::KhongChac("bảng rà soát"),
        })
    }

    fn json_ho_so(&mut self, thu_muc_phien: &Path) -> Kq<Vec<V>> {
        cau_hinh::nguon::tim_json_ho_so(thu_muc_phien)
            .iter()
            .map(|p| doc_json(p).ok_or(Loi::KhongChac("JSON hồ sơ hỏng")))
            .collect()
    }

    fn bang_moi(&mut self, thu_muc_phien: &Path) -> Vec<String> {
        let mut ra: Vec<String> = tep::con(thu_muc_phien)
            .unwrap_or_default()
            .iter()
            .map(|p| tep::ten(p))
            .filter(|t| t.starts_with("ra_soat_moi_") && t.ends_with(".xlsx"))
            .collect();
        ra.sort();
        ra
    }

    fn dia_ban(&mut self) -> String {
        self.c.dia_ban.clone().unwrap_or_default()
    }

    fn thu_muc_bao_cao_ocr(&mut self) -> PathBuf {
        self.dd.as_ref().map(|d| d.bao_cao_ocr.clone()).unwrap_or_default()
    }

    fn bay_gio(&mut self) -> NaiveDateTime {
        Local::now().naive_local()
    }

    fn ghi_bao_cao(&mut self, mau: &Path, rows: &[Tu], out: &Path, nhan_phien: &str, stats: &Tu, chua_dat: &[Tu]) -> Kq<(PathBuf, Extra)> {
        if out.exists() {
            return Err(Loi::Dung(format!("✗ Đã có báo cáo {}; không ghi đè", duong(out))));
        }
        let so = |k: &str| stats.0.iter().find(|(x, _)| x == k).map_or(V::So(0), |(_, v)| v.clone());
        let mut bo_qua = Vec::new();
        if let Some(V::Ds(d)) = stats.0.iter().find(|(x, _)| x == "bo_qua").map(|(_, v)| v) {
            for e in d {
                let V::Tu(t) = e else {
                    return kc("mục bỏ qua không phải dict");
                };
                let mut r = Tu::default();
                for k in ["ma_ho_so", "ten_file", "loai", "ly_do"] {
                    if let Some((_, v)) = t.0.iter().find(|(x, _)| x == k) {
                        r.0.push((Cow::Borrowed(k), v.clone()));
                    }
                }
                bo_qua.push(r);
            }
        }
        let tk = bao_cao_5::ThongKe {
            pdf_hop_le: so("pdf_hop_le"),
            pdf_bo_qua: so("pdf_bo_qua"),
            pdf_loi: so("pdf_loi"),
            ho_so: so("ho_so"),
            bo_qua,
        };
        let b = fs::read(mau).or_else(|_| kc("không đọc được mẫu"))?;
        let bay_gio = Local::now();
        let (nd, kq) = bao_cao_5::ghi(
            &b,
            rows,
            chua_dat,
            &tk,
            nhan_phien,
            &bay_gio.format("%d-%m-%Y").to_string(),
            bay_gio.timestamp(),
        )
        .or_else(|_| kc("ghi BIEU 01"))?;
        if let Some(d) = out.parent() {
            self.tao_thu_muc(d)?;
        }
        self.ghi.truoc_khi_ghi(out);
        let ghi = fs::File::create_new(out).and_then(|mut f| f.write_all(&nd));
        if ghi.is_err() {
            return kc("không ghi được báo cáo");
        }
        let n = |x: usize| i64::try_from(x).unwrap_or(i64::MAX);
        Ok((
            out.to_path_buf(),
            Extra {
                dong: n(kq.dong),
                du_cdij: n(kq.dong) - n(kq.can_bo_sung),
                can_bo_sung: n(kq.can_bo_sung),
                chua_dat: n(kq.chua_dat),
            },
        ))
    }

    fn kiem_tinh_lai(&mut self, bao_cao: &Path, so_dong: usize, log_dir: &Path) -> Kq<Tu> {
        let mut loi_ds: Vec<String> = Vec::new();
        let mut kiem: Vec<String> = Vec::new();
        let mut ban = None;
        let engine = match find_libreoffice() {
            None => {
                loi_ds.push("Không tìm thấy LibreOffice để tính lại công thức".to_string());
                V::Rong
            }
            Some(soffice) => {
                self.tao_thu_muc(log_dir)?;
                match bang_tinh::tinh_lai_libreoffice(self.c, bao_cao, HAN_TINH_LAI) {
                    Err(_) => return kc("LibreOffice lỗi"),
                    Ok(Err(ly_do)) => loi_ds.push(format!(
                        "LibreOffice không tạo file — chạy lại Bước 5; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy trong Task \
                         Manager rồi chạy lại. Chi tiết: {ly_do}"
                    )),
                    Ok(Ok(nd)) => {
                        let ten = tep::ten(bao_cao);
                        let giu = log_dir.join(format!("{}_recalc_check.xlsx", tep::than(&ten)));
                        self.ghi.truoc_khi_ghi(&giu);
                        fs::write(&giu, &nd).or_else(|_| kc("không ghi được bản tính lại"))?;
                        ban = Some(duong(&giu));
                        let goc = fs::read(bao_cao).or_else(|_| kc("không đọc lại được báo cáo"))?;
                        let (l, k) = bao_cao_5::kiem_tinh_lai(&nd, &goc, so_dong).or_else(|_| kc("kiểm bản tính lại"))?;
                        loi_ds.extend(l);
                        kiem.extend(k);
                    }
                }
                V::from(tep::chu(&soffice))
            }
        };
        let dat = loi_ds.is_empty();
        let mut r = Tu(vec![
            (Cow::Borrowed("engine"), engine),
            (Cow::Borrowed("dat"), V::Dung(dat)),
            (Cow::Borrowed("loi"), V::from(loi_ds)),
            (Cow::Borrowed("kiem"), V::from(kiem)),
        ]);
        if let Some(b) = ban {
            r.0.push((Cow::Borrowed("ban_tinh_lai"), V::from(b)));
        }
        Ok(r)
    }

    fn so_theo_doi(&mut self) -> Option<String> {
        let p = &self.dd.as_ref()?.theo_doi;
        p.exists().then(|| tep::ten(p))
    }

    fn danh_dau(&mut self, vao: &DanhDauVao) -> Result<KqSo, LoiSo> {
        let ts = tham_so_so(vao)?;
        let dd = self.dd().map_err(LoiSo::Loi)?.clone();
        match so_theo_doi::danh_dau_da_thu(&dd.theo_doi, &dd.theo_doi_backup, &ts, &mut self.ghi) {
            Ok(k) => Ok(KqSo {
                danh_dau: k.danh_dau,
                da_co: k.da_co,
                khong_co: k.khong_co,
                xung_dot: k.xung_dot,
                khong_ap_dung: k.khong_ap_dung,
                them: k.them,
                ghi_chu: k.ghi_chu,
            }),
            Err(so_theo_doi::LoiSo::Quyen) => Err(LoiSo::Quyen),
            Err(so_theo_doi::LoiSo::DaDoi) => Err(LoiSo::DaDoi),
            Err(so_theo_doi::LoiSo::CauTrucCu(c)) => Err(LoiSo::CauTrucCu(c)),
            Err(so_theo_doi::LoiSo::KeyError(c)) => Err(LoiSo::Khac("KeyError".to_string(), c)),
            Err(so_theo_doi::LoiSo::KhongChac(_)) => Err(LoiSo::Loi(Loi::KhongChac("sổ theo dõi"))),
        }
    }

    fn la_tep(&self, p: &Path) -> bool {
        p.is_file()
    }

    fn da_co(&self, p: &Path) -> bool {
        p.exists()
    }

    fn chep(&mut self, kh: &KeHoachChep) -> Result<(), (String, String)> {
        for (a, b) in &kh.chep {
            if let Some(d) = b.parent()
                && self.ghi.tao_thu_muc(d).is_err()
            {
                self.nhuong = Some("không tạo được thư mục hồ sơ".to_string());
                return Ok(());
            }
            self.ghi.truoc_khi_ghi(b);
            if chep2(a, b).is_err() {
                self.nhuong = Some("không chép được hồ sơ".to_string());
                return Ok(());
            }
        }
        Ok(())
    }

    fn thong_bao(&mut self, _: &[Tu], _: &Path, _: Option<Ngay>, _: Option<i64>, _: &mut NhatKy) -> Kq<(Option<PathBuf>, V)> {
        // --thong-bao đã nhường bản Python trước khi chạy
        kc("thông báo kết quả (Word)")
    }

    fn ghi_kiem(&mut self, p: &Path, ket_qua: &Tu) -> Kq<()> {
        if let Some(d) = p.parent() {
            self.tao_thu_muc(d)?;
        }
        let chu = json::ghi(&j_tu_v(&V::Tu(ket_qua.clone())), Some(1), false);
        self.ghi.truoc_khi_ghi(p);
        fs::write(p, tep::chu_tep(&chu)).or_else(|_| kc("không ghi được file kiểm"))
    }

    fn ghi_tom_tat(&mut self, p: &Path, tom_tat: &Tu) -> Kq<()> {
        if let Some(d) = p.parent() {
            self.tao_thu_muc(d)?;
        }
        self.ghi.truoc_khi_ghi(p);
        tep::ghi_json(p, &j_tu_v(&V::Tu(tom_tat.clone())), 1).or_else(|_| kc("không ghi được tóm tắt"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn json_hai_chieu() {
        let j = json::doc(r#"{"b": [1, 2.5, "x", null, true], "a": {"c": -3}}"#).unwrap();
        let v = v_tu_j(j.clone()).unwrap();
        assert_eq!(j_tu_v(&v), j);
        assert!(v_tu_j(json::doc("[123456789012345678901234567890]").unwrap()).is_none());
    }
}
