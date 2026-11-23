//! Chữ script in ra (`print`): gom lại, hoặc đưa thẳng từng lần in cho người gọi.

type InRa = Box<dyn FnMut(&str)>;

/// Mỗi `in_ra` là một lần `print` của bản Python (tự thêm xuống dòng).
pub struct NhatKy {
    gom: String,
    ra: Option<InRa>,
}

impl Default for NhatKy {
    fn default() -> NhatKy {
        NhatKy::moi()
    }
}

impl NhatKy {
    /// Gom chữ in ra, đọc bằng `chu`.
    pub fn moi() -> NhatKy {
        NhatKy {
            gom: String::new(),
            ra: None,
        }
    }

    /// Mỗi lần in gọi `f(chữ + "\n")` ngay, không gom.
    pub fn theo(f: impl FnMut(&str) + 'static) -> NhatKy {
        NhatKy {
            gom: String::new(),
            ra: Some(Box::new(f)),
        }
    }

    /// `print(s)`
    pub fn in_ra(&mut self, s: impl AsRef<str>) {
        let s = format!("{}\n", s.as_ref());
        match &mut self.ra {
            Some(f) => f(&s),
            None => self.gom.push_str(&s),
        }
    }

    /// Chữ đã gom
    pub fn chu(&self) -> &str {
        &self.gom
    }

    /// `chi_tiet`: danh sách đủ dưới một dòng ⚠, mỗi mục một dòng mở đầu '↳'
    pub fn chi_tiet<S: AsRef<str>>(&mut self, dong: impl IntoIterator<Item = S>) {
        for d in dong {
            self.in_ra(format!("      ↳ {}", d.as_ref()));
        }
    }
}
