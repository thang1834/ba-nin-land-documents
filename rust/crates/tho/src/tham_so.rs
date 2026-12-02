//! Tham số dòng lệnh như argparse của `python -m trung_tam.tho`: lệnh vị trí, tên đầy đủ hay viết tắt không nhập nhằng, `--a=b`,
//! nargs='+', lặp thì lấy lần cuối; sai → trợ giúp ngắn + câu lỗi, mã thoát 2.

use crate::anh::LAM_ANH;
use crate::anh_don::LAM_ANH_DON;
use crate::phieu::LAM_PHIEU;
use crate::viec::{BO_LOAI_CU, LAM};

pub const PROG: &str = "banin-tho";
pub const LENH: &[&str] = &["dang-ky", "chay", "cai-tu-chay", "go-tu-chay", "giu-chay"];

#[derive(Debug, Clone, PartialEq)]
pub struct ThamSo {
    pub lenh: String,
    pub may_chu: String,
    pub ten: Option<String>,
    /// dang-ky: không lưu khóa vào Credential Manager mà in ra màn hình một lần
    pub in_khoa: bool,
    pub loai: Vec<String>,
    pub workers: i64,
    pub mot_lan: bool,
    pub nghi: f64,
    pub thu_muc_doi_ten: Vec<String>,
}

/// Dừng ở bước đọc tham số: in `chu` ra stdout (trợ giúp, mã 0) hay stderr (lỗi, mã 2).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Thoat {
    pub ma: i32,
    pub chu: String,
}

const TUY_CHON: &[&str] = &[
    "--help",
    "--may-chu",
    "--ten",
    "--in-khoa",
    "--loai",
    "--workers",
    "--mot-lan",
    "--nghi",
    "--thu-muc-doi-ten",
];

pub fn cach_dung() -> String {
    format!(
        "usage: {PROG} [-h] --may-chu MAY_CHU [--ten TEN] [--in-khoa] [--loai {{{}}} [{{{}}} ...]] [--workers WORKERS] [--mot-lan]\n                 [--nghi NGHI] [--thu-muc-doi-ten THƯ MỤC [THƯ MỤC ...]]\n                 {{{}}}\n",
        [LAM, LAM_PHIEU, LAM_ANH_DON, LAM_ANH, BO_LOAI_CU].concat().join(","),
        [LAM, LAM_PHIEU, LAM_ANH_DON, LAM_ANH, BO_LOAI_CU].concat().join(","),
        LENH.join(",")
    )
}

pub fn tro_giup() -> String {
    format!(
        "{}\nMáy thợ: nhận việc nặng từ máy chủ trung tâm và làm (bản Rust của python -m trung_tam.tho)\n\n\
positional arguments:\n  {{{}}}\n                        dang-ky: cấp khóa thợ cho máy này (một lần); chay: vòng nhận việc; cai-tu-chay / go-tu-chay: đăng ký /\n                        gỡ tác vụ Task Scheduler chạy máy thợ nền khi đăng nhập Windows; giu-chay: vỏ chạy nền mà tác vụ đó gọi\n\n\
options:\n  -h, --help            show this help message and exit\n  --may-chu MAY_CHU     địa chỉ máy chủ trung tâm, vd https://may-chu.example\n  --ten TEN             dang-ky: tên máy thợ hiện ở trang quản trị (mặc định \"Máy thợ <tên máy>\")\n  --in-khoa             dang-ky: không lưu khóa vào Windows Credential Manager mà in ra màn hình một lần (máy không ghi được Credential\n                        Manager) — tự đặt vào biến TRUNG_TAM_KHOA_THO\n  --loai L [L ...]     loại việc máy này nhận (mặc định: mọi loại làm được, kể cả doc_phieu; trừ việc ảnh anh_trang — chỉ
                        nhận khi khai)\n  --workers WORKERS     số hồ sơ Bước 4 OCR song song (mặc định 4)\n  --mot-lan             làm hết việc đang chờ rồi thoát\n  --nghi NGHI           số giây nghỉ khi hàng đợi trống (mặc định 10)\n  --thu-muc-doi-ten THƯ MỤC [THƯ MỤC ...]\n                        thư mục PDF quét trên máy này cho Đổi tên theo mã GCN từ app (app chọn thư mục này hoặc thư mục con một cấp)\n",
        cach_dung(),
        LENH.join(",")
    )
}

fn sai(cau: &str) -> Thoat {
    Thoat {
        ma: 2,
        chu: format!("{}{PROG}: error: {cau}\n", cach_dung()),
    }
}

fn la_tuy_chon(a: &str) -> bool {
    a.len() > 1 && a.starts_with('-') && a.parse::<f64>().is_err()
}

/// Tên tùy chọn đầy đủ từ chữ gõ (viết tắt không nhập nhằng như argparse allow_abbrev).
fn ten_day_du(a: &str) -> Result<&'static str, Thoat> {
    if a == "-h" {
        return Ok("--help");
    }
    if let Some(t) = TUY_CHON.iter().find(|t| **t == a) {
        return Ok(t);
    }
    let khop: Vec<&&str> = if a.starts_with("--") {
        TUY_CHON.iter().filter(|t| t.starts_with(a)).collect()
    } else {
        Vec::new()
    };
    match khop.as_slice() {
        [t] => Ok(t),
        [] => Err(sai(&format!("unrecognized arguments: {a}"))),
        ds => Err(sai(&format!(
            "ambiguous option: {a} could match {}",
            ds.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(", ")
        ))),
    }
}

fn so_nguyen(t: &str, s: &str) -> Result<i64, Thoat> {
    let x = s.trim();
    let x = x.strip_prefix('+').unwrap_or(x);
    x.replace('_', "")
        .parse::<i64>()
        .ok()
        .filter(|_| !x.is_empty())
        .ok_or_else(|| sai(&format!("argument {t}: invalid int value: '{s}'")))
}

pub fn doc(argv: &[String]) -> Result<ThamSo, Thoat> {
    let mut lenh: Option<String> = None;
    let mut may_chu = None;
    let mut ten = None;
    let mut in_khoa = false;
    let mut loai: Option<Vec<String>> = None;
    let mut workers = 4i64;
    let mut mot_lan = false;
    let mut nghi = 10.0f64;
    let mut thu_muc: Vec<String> = Vec::new();
    let mut thua: Vec<String> = Vec::new();
    let mut i = 0;
    while let Some(a) = argv.get(i) {
        i += 1;
        if !la_tuy_chon(a) {
            if lenh.is_none() {
                if !LENH.contains(&a.as_str()) {
                    return Err(sai(&format!(
                        "argument lenh: invalid choice: '{a}' (choose from {})",
                        LENH.iter().map(|x| format!("'{x}'")).collect::<Vec<_>>().join(", ")
                    )));
                }
                lenh = Some(a.clone());
            } else {
                thua.push(a.clone());
            }
            continue;
        }
        let (go, gan) = match a.split_once('=') {
            Some((x, y)) if a.starts_with("--") => (x, Some(y.to_string())),
            _ => (a.as_str(), None),
        };
        let t = ten_day_du(go)?;
        let mot = |i: &mut usize| -> Result<String, Thoat> {
            if let Some(g) = &gan {
                return Ok(g.clone());
            }
            match argv.get(*i) {
                Some(x) if !la_tuy_chon(x) => {
                    *i += 1;
                    Ok(x.clone())
                }
                _ => Err(sai(&format!("argument {t}: expected one argument"))),
            }
        };
        let nhieu = |i: &mut usize| -> Result<Vec<String>, Thoat> {
            let mut ds: Vec<String> = gan.iter().cloned().collect();
            if gan.is_none() {
                while let Some(x) = argv.get(*i).filter(|x| !la_tuy_chon(x)) {
                    ds.push(x.clone());
                    *i += 1;
                }
            }
            if ds.is_empty() {
                return Err(sai(&format!("argument {t}: expected at least one argument")));
            }
            Ok(ds)
        };
        match t {
            "--help" => return Err(Thoat { ma: 0, chu: tro_giup() }),
            "--may-chu" => may_chu = Some(mot(&mut i)?),
            "--ten" => ten = Some(mot(&mut i)?),
            "--workers" => workers = so_nguyen(t, &mot(&mut i)?)?,
            "--nghi" => {
                let s = mot(&mut i)?;
                nghi = s
                    .trim()
                    .parse::<f64>()
                    .map_err(|_| sai(&format!("argument --nghi: invalid float value: '{s}'")))?;
            }
            "--mot-lan" | "--in-khoa" => {
                if gan.is_some() {
                    return Err(sai(&format!("argument {t}: ignored explicit argument")));
                }
                if t == "--mot-lan" {
                    mot_lan = true;
                } else {
                    in_khoa = true;
                }
            }
            "--loai" => {
                let ds = nhieu(&mut i)?;
                if let Some(x) = ds
                    .iter()
                    .find(|x| ![LAM, LAM_PHIEU, LAM_ANH_DON, LAM_ANH, BO_LOAI_CU].concat().contains(&x.as_str()))
                {
                    return Err(sai(&format!(
                        "argument --loai: invalid choice: '{x}' (choose from {})",
                        [LAM, LAM_PHIEU, LAM_ANH_DON, LAM_ANH, BO_LOAI_CU]
                            .concat()
                            .iter()
                            .map(|x| format!("'{x}'"))
                            .collect::<Vec<_>>()
                            .join(", ")
                    )));
                }
                loai = Some(ds);
            }
            _ => thu_muc = nhieu(&mut i)?,
        }
    }
    let thieu: Vec<&str> = [lenh.is_none().then_some("lenh"), may_chu.is_none().then_some("--may-chu")]
        .into_iter()
        .flatten()
        .collect();
    if !thieu.is_empty() {
        return Err(sai(&format!("the following arguments are required: {}", thieu.join(", "))));
    }
    if !thua.is_empty() {
        return Err(sai(&format!("unrecognized arguments: {}", thua.join(" "))));
    }
    Ok(ThamSo {
        lenh: lenh.unwrap_or_default(),
        may_chu: may_chu.unwrap_or_default(),
        ten,
        in_khoa,
        loai: loai.unwrap_or_else(|| [LAM, LAM_PHIEU, LAM_ANH_DON].concat().iter().map(|x| x.to_string()).collect()),
        workers,
        mot_lan,
        nghi,
        thu_muc_doi_ten: thu_muc,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(s: &str) -> Result<ThamSo, Thoat> {
        doc(&s.split_whitespace().map(String::from).collect::<Vec<_>>())
    }

    #[test]
    fn doc_nhu_argparse() {
        let t = d("chay --may http://x --loai ocr buoc_1 --workers=2 --nghi 0.5 --mot-lan");
        assert!(t.is_ok());
        let Ok(t) = t else { return };
        assert_eq!(
            (t.lenh.as_str(), t.may_chu.as_str(), t.workers, t.nghi, t.mot_lan),
            ("chay", "http://x", 2, 0.5, true)
        );
        assert_eq!(t.loai, ["ocr", "buoc_1"]);
        let t = d("--may-chu x --thu-muc-doi-ten A B dang-ky").map(|t| (t.lenh, t.thu_muc_doi_ten));
        // nargs='+' ăn cả "dang-ky" như argparse → thiếu lệnh
        assert!(t.is_err_and(|e| e.ma == 2 && e.chu.contains("required: lenh")));
        assert!(d("chay").is_err_and(|e| e.chu.contains("required: --may-chu")));
        assert!(d("chay --m x").is_err_and(|e| e.chu.contains("ambiguous option: --m could match --may-chu, --mot-lan")));
        assert!(d("chay --may-chu x --loai ocr xyz").is_err_and(|e| e.chu.contains("invalid choice: 'xyz'")));
        assert!(d("chay --may-chu x --workers a").is_err_and(|e| e.chu.contains("invalid int value: 'a'")));
        assert!(d("x --may-chu y").is_err_and(|e| e.chu.contains("argument lenh: invalid choice: 'x'")));
        assert!(d("chay -h").is_err_and(|e| e.ma == 0));
        assert!(d("dang-ky --may-chu x --in-khoa").is_ok_and(|t| t.in_khoa) && d("dang-ky --may-chu x").is_ok_and(|t| !t.in_khoa));
        assert!(d("dang-ky --may-chu x --in-khoa=1").is_err_and(|e| e.chu.contains("argument --in-khoa: ignored explicit argument")));
        let t = d("chay --may-chu x").map(|t| t.loai);
        assert!(t.is_ok_and(|l| l == ["ocr", "doc_ban_do", "doi_ten_doc", "doi_ten_doi", "doc_phieu", "anh_don"]));
    }
}
