//! Tham số của `python trung_tam/trien_khai/phat_hanh_goi.py` (argparse: hai tham số vị trí `may`, `goi`; `--khoa` bắt buộc). Bản Rust
//! chỉ nhận dạng viết đủ: tên tham số đúng như khai (hoặc `--ten=giá trị`), giá trị không bắt đầu bằng "-", đúng hai tham số vị trí.
//! Dạng khác (viết tắt, `--`, -h, thiếu / thừa tham số…) → None: nhường bản Python (in đúng câu lỗi / trợ giúp của argparse).

/// Tham số đã đọc; chuỗi rỗng như `a.loai` / `a.khoa_ky` rỗng của Python (coi như không đặt).
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct ThamSo {
    pub may: String,
    pub goi: String,
    pub khoa: String,
    pub ghi_chu: String,
    pub khoa_ky: String,
    pub loai: String,
}

const TUY_CHON: [&str; 4] = ["--khoa", "--ghi-chu", "--khoa-ky", "--loai"];

pub fn doc(argv: &[String]) -> Option<ThamSo> {
    let mut ts = ThamSo::default();
    let mut vi_tri = Vec::new();
    let mut co_khoa = false;
    let mut i = 0;
    while let Some(a) = argv.get(i) {
        i += 1;
        if !a.starts_with('-') {
            vi_tri.push(a.clone());
            continue;
        }
        let (ten, gia) = match a.split_once('=') {
            Some((t, g)) if TUY_CHON.contains(&t) => (t, g.to_string()),
            _ if TUY_CHON.contains(&a.as_str()) => {
                let g = argv.get(i).filter(|g| !g.starts_with('-'))?;
                i += 1;
                (a.as_str(), g.clone())
            }
            _ => return None,
        };
        match ten {
            "--khoa" => {
                ts.khoa = gia;
                co_khoa = true;
            }
            "--ghi-chu" => ts.ghi_chu = gia,
            "--khoa-ky" => ts.khoa_ky = gia,
            _ => ts.loai = gia,
        }
    }
    let [may, goi] = <[String; 2]>::try_from(vi_tri).ok()?;
    if !co_khoa {
        return None;
    }
    ts.may = may;
    ts.goi = goi;
    Some(ts)
}

#[cfg(test)]
mod kiem {
    use super::*;

    fn s(v: &[&str]) -> Vec<String> {
        v.iter().map(|x| x.to_string()).collect()
    }

    #[test]
    fn dang_du() {
        let ts = doc(&s(&[
            "u@m",
            "--khoa",
            "k",
            "g.zip",
            "--ghi-chu=Sửa",
            "--loai",
            "BaNin_KhongOCR",
            "--khoa-ky",
            "c.key",
        ]));
        assert_eq!(
            ts,
            Some(ThamSo {
                may: "u@m".into(),
                goi: "g.zip".into(),
                khoa: "k".into(),
                ghi_chu: "Sửa".into(),
                khoa_ky: "c.key".into(),
                loai: "BaNin_KhongOCR".into(),
            })
        );
        // lặp: lấy lần cuối như argparse
        assert_eq!(doc(&s(&["u@m", "g", "--khoa", "a", "--khoa=b"])).map(|t| t.khoa), Some("b".into()));
        assert_eq!(
            doc(&s(&["u@m", "g", "--khoa", "k", "--ghi-chu="])).map(|t| t.ghi_chu),
            Some(String::new())
        );
    }

    #[test]
    fn dang_khac_thi_nhuong() {
        for sai in [
            &["u@m", "g"][..],                 // thiếu --khoa
            &["u@m", "--khoa", "k"],           // thiếu gói
            &["u@m", "g", "x", "--khoa", "k"], // thừa
            &["u@m", "g", "--kho", "k"],       // viết tắt
            &["u@m", "g", "--khoa"],           // thiếu giá trị
            &["u@m", "g", "--khoa", "-k"],     // giá trị như tham số
            &["-h"],
            &["u@m", "g", "--khoa", "k", "--"],
            &["u@m", "g", "--khoa", "k", "--la=x"],
        ] {
            assert_eq!(doc(&s(sai)), None, "{sai:?}");
        }
    }
}
