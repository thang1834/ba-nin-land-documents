//! Tham số của `python -m trung_tam.day_len` (argparse có một tham số vị trí `ma`). Bản Rust chỉ nhận dạng viết đủ: tên tham số đúng
//! như khai (hoặc `--ten=giá trị`), giá trị không bắt đầu bằng "-". Dạng khác (viết tắt, `--`, -h, thiếu / thừa tham số, giá trị như
//! số âm, hai cờ loại trừ nhau…) → None: nhường bản Python (in đúng câu lỗi / trợ giúp của argparse).

/// Số giá trị của một tham số.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Kieu {
    /// store_true
    Co,
    /// một giá trị
    Mot,
    /// nargs='+' (action store: lặp thì lấy lần cuối)
    Nhieu,
}

const THAM_SO: [(&str, Kieu); 21] = [
    ("--may-chu", Kieu::Mot),
    ("--phien", Kieu::Nhieu),
    ("--moi-phien", Kieu::Co),
    ("--ghi-de", Kieu::Co),
    ("--bo-qua-tep", Kieu::Co),
    ("--ho-so-quet", Kieu::Nhieu),
    ("--moi-ho-so-quet", Kieu::Co),
    ("--don-ddk", Kieu::Nhieu),
    ("--tep", Kieu::Nhieu),
    ("--go-file-khac", Kieu::Co),
    ("--bo-qua-ban-do", Kieu::Co),
    ("--keo-khai-bao", Kieu::Co),
    ("--ghi-de-khai-bao", Kieu::Co),
    ("--ghi-de-da-lam", Kieu::Co),
    ("--ghi-de-so-don", Kieu::Co),
    ("--ghi-de-bo-ban-do", Kieu::Co),
    ("--ghi-de-bao-cao-ngay", Kieu::Co),
    ("--keo-ra-soat", Kieu::Co),
    ("--kiem-nham-so-thua", Kieu::Co),
    ("--luu-tru", Kieu::Co),
    ("--goc", Kieu::Mot),
];

/// Tham số đã đọc.
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct ThamSo {
    pub ma: String,
    pub may_chu: String,
    pub phien: Vec<String>,
    pub moi_phien: bool,
    pub ghi_de: bool,
    pub bo_qua_tep: bool,
    pub ho_so_quet: Vec<String>,
    pub moi_ho_so_quet: bool,
    pub don_ddk: Vec<String>,
    pub tep: Vec<String>,
    pub go_file_khac: bool,
    pub bo_qua_ban_do: bool,
    pub keo_khai_bao: bool,
    pub ghi_de_khai_bao: bool,
    pub ghi_de_da_lam: bool,
    pub ghi_de_so_don: bool,
    pub ghi_de_bo_ban_do: bool,
    pub ghi_de_bao_cao_ngay: bool,
    pub keo_ra_soat: bool,
    pub kiem_nham_so_thua: bool,
    pub luu_tru: bool,
    pub goc: Option<String>,
}

fn la_ten(s: &str) -> bool {
    s.starts_with('-')
}

/// argv (sau tên lệnh) → tham số; dạng chưa chắc → None.
pub fn doc(argv: &[String]) -> Option<ThamSo> {
    let mut ts = ThamSo::default();
    let (mut ma, mut may_chu) = (None, None);
    let mut i = 0;
    while let Some(a) = argv.get(i) {
        i += 1;
        if !la_ten(a) {
            if ma.is_some() {
                return None;
            }
            ma = Some(a.clone());
            continue;
        }
        let (ten, sau_bang) = match a.split_once('=') {
            Some((t, v)) => (t, Some(v.to_string())),
            None => (a.as_str(), None),
        };
        let (ten, kieu) = THAM_SO.iter().find(|(t, _)| *t == ten).copied()?;
        let mut cac = Vec::new();
        match (kieu, sau_bang) {
            (Kieu::Co, Some(_)) => return None,
            (Kieu::Co, None) => {}
            (_, Some(v)) => cac.push(v),
            (Kieu::Mot, None) => {
                let v = argv.get(i).filter(|v| !la_ten(v))?;
                cac.push(v.clone());
                i += 1;
            }
            (Kieu::Nhieu, None) => {
                while let Some(v) = argv.get(i).filter(|v| !la_ten(v)) {
                    cac.push(v.clone());
                    i += 1;
                }
                if cac.is_empty() {
                    return None;
                }
            }
        }
        let mot = |c: &[String]| c.first().cloned();
        match ten {
            "--may-chu" => may_chu = mot(&cac),
            "--goc" => ts.goc = mot(&cac),
            "--phien" => ts.phien = cac,
            "--ho-so-quet" => ts.ho_so_quet = cac,
            "--don-ddk" => ts.don_ddk = cac,
            "--tep" => ts.tep = cac,
            "--moi-phien" => ts.moi_phien = true,
            "--ghi-de" => ts.ghi_de = true,
            "--bo-qua-tep" => ts.bo_qua_tep = true,
            "--moi-ho-so-quet" => ts.moi_ho_so_quet = true,
            "--go-file-khac" => ts.go_file_khac = true,
            "--bo-qua-ban-do" => ts.bo_qua_ban_do = true,
            "--keo-khai-bao" => ts.keo_khai_bao = true,
            "--ghi-de-khai-bao" => ts.ghi_de_khai_bao = true,
            "--ghi-de-da-lam" => ts.ghi_de_da_lam = true,
            "--ghi-de-so-don" => ts.ghi_de_so_don = true,
            "--ghi-de-bo-ban-do" => ts.ghi_de_bo_ban_do = true,
            "--ghi-de-bao-cao-ngay" => ts.ghi_de_bao_cao_ngay = true,
            "--keo-ra-soat" => ts.keo_ra_soat = true,
            "--kiem-nham-so-thua" => ts.kiem_nham_so_thua = true,
            "--luu-tru" => ts.luu_tru = true,
            _ => return None,
        }
    }
    if ts.keo_khai_bao && ts.ghi_de_khai_bao {
        return None;
    }
    ts.ma = ma?;
    ts.may_chu = may_chu?;
    Some(ts)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v(s: &str) -> Vec<String> {
        s.split(' ').map(str::to_string).collect()
    }

    #[test]
    fn nhu_argparse() {
        let ts = doc(&v("bac_ninh/cam_ly --may-chu http://x --phien A B --phien C --ghi-de --goc=D:/g")).unwrap_or_default();
        assert_eq!(ts.ma, "bac_ninh/cam_ly");
        assert_eq!(ts.phien, ["C"]);
        assert!(ts.ghi_de && ts.goc.as_deref() == Some("D:/g") && ts.may_chu == "http://x");
        // tham số vị trí sau tham số một giá trị
        assert_eq!(doc(&v("--may-chu http://x a/b")).map(|t| t.ma), Some("a/b".to_string()));
    }

    #[test]
    fn dang_la_thi_nhuong() {
        for s in [
            "--phien A a/b --may-chu x", // --phien nuốt cả a/b: thiếu tham số vị trí
            "a/b --may x",               // viết tắt
            "a/b --may-chu x -h",
            "a/b c/d --may-chu x",
            "a/b --may-chu x --keo-khai-bao --ghi-de-khai-bao",
            "a/b --may-chu x --ghi-de=1",
            "a/b --may-chu -1",
            "a/b",
        ] {
            assert_eq!(doc(&v(s)), None, "{s}");
        }
    }
}
