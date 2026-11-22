//! Gọi COM muộn (IDispatch) đủ dùng cho MicroStation: lấy / đặt thuộc tính, gọi hàm, đọc BSTR, bool, số, đối tượng con, Point3d (VT_RECORD)
//! và mảng Point3d / mảng đối tượng (SAFEARRAY). Toàn bộ `unsafe` của phần COM nằm ở đây và ở `tien_trinh`.

use std::cell::{Cell, RefCell};
use std::collections::HashMap;
use std::mem::ManuallyDrop;
use std::time::Duration;

use windows::Win32::Foundation::{
    RPC_E_CALL_REJECTED, RPC_E_DISCONNECTED, RPC_E_SERVERCALL_RETRYLATER, VARIANT_BOOL,
};
use windows::Win32::System::Com::{
    CLSCTX_LOCAL_SERVER, CLSCTX_SERVER, CLSIDFromProgID, COINIT_APARTMENTTHREADED,
    CoCreateInstance, CoInitializeEx, CoUninitialize, DISPATCH_FLAGS, DISPATCH_METHOD,
    DISPATCH_PROPERTYGET, DISPATCH_PROPERTYPUT, DISPPARAMS, EXCEPINFO, IDispatch, SAFEARRAY,
};
use windows::Win32::System::Ole::{
    DISPID_PROPERTYPUT, SafeArrayAccessData, SafeArrayGetLBound, SafeArrayGetUBound,
    SafeArrayUnaccessData,
};
use windows::Win32::System::Variant::{
    VARENUM, VARIANT, VT_ARRAY, VT_BOOL, VT_BSTR, VT_DISPATCH, VT_EMPTY, VT_I2, VT_I4, VT_INT,
    VT_NULL, VT_RECORD, VT_UNKNOWN,
};
use windows::core::{BSTR, GUID, HSTRING, Interface, PCWSTR};

/// Máy chủ COM đã chết (bị tắt, sập): RPC_S_SERVER_UNAVAILABLE, RPC_S_CALL_FAILED, RPC_S_CALL_FAILED_DNE.
const HR_RPC_CHET: [u32; 3] = [0x8007_06BA, 0x8007_06BE, 0x8007_06BF];
const LAN_THU_LAI: u32 = 50; // máy chủ bận (hộp thoại, đang xuất): thử lại tới ~5 giây rồi báo
const NGHI_THU_LAI: Duration = Duration::from_millis(100);

#[derive(Debug, thiserror::Error)]
pub enum LoiCom {
    #[error("không tạo được đối tượng COM {0}: {1}")]
    KhongTao(String, windows::core::Error),
    #[error("đối tượng COM không có \"{0}\": {1}")]
    KhongCoTen(String, windows::core::Error),
    /// Lỗi do chính ứng dụng ném ra (DISP_E_EXCEPTION kèm EXCEPINFO).
    #[error("{ten}: {mo_ta} (0x{ma:08X})")]
    UngDung { ten: String, mo_ta: String, ma: u32 },
    #[error("mất kết nối với MicroStation khi gọi \"{0}\" (bị tắt hoặc sập)")]
    MatKetNoi(String),
    #[error("MicroStation bận, từ chối \"{0}\" sau khi thử lại")]
    Ban(String),
    #[error("gọi \"{0}\" lỗi: {1}")]
    Goi(String, windows::core::Error),
    #[error("\"{ten}\" trả về kiểu {kieu}, cần {can}")]
    SaiKieu {
        ten: String,
        kieu: u16,
        can: &'static str,
    },
}

/// Một vòng CoInitializeEx / CoUninitialize cho luồng hiện tại (STA như pywin32).
pub struct PhongCom(());

impl PhongCom {
    pub fn mo() -> Result<Self, LoiCom> {
        unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED) }
            .ok()
            .map_err(|e| LoiCom::KhongTao("CoInitializeEx".into(), e))?;
        Ok(Self(()))
    }
}

impl Drop for PhongCom {
    fn drop(&mut self) {
        unsafe { CoUninitialize() };
    }
}

thread_local! {
    // (loại đối tượng, tên) → DISPID. DISPID của thư viện kiểu MicroStation cố định theo giao diện; mỗi `loai` là một giao diện
    // nên chỉ hỏi GetIDsOfNames (một lượt đi-về sang tiến trình khác) một lần cho mỗi cặp.
    static DISPID: RefCell<HashMap<(&'static str, &'static str), i32>> = RefCell::new(HashMap::new());
    static SO_LUOT: Cell<u64> = const { Cell::new(0) };
}

/// Số lượt đi-về COM (GetIDsOfNames + Invoke) của luồng này, để so cách duyệt.
pub fn so_luot() -> u64 {
    SO_LUOT.with(Cell::get)
}

fn dem_luot() {
    SO_LUOT.with(|c| c.set(c.get() + 1));
}

/// Đối tượng COM + loại giao diện (chỉ dùng làm khóa nhớ DISPID).
#[derive(Clone)]
pub struct DoiTuong {
    d: IDispatch,
    loai: &'static str,
}

/// Giá trị trả về, chưa biết kiểu.
pub struct GiaTri {
    v: VARIANT,
    ten: &'static str,
}

impl DoiTuong {
    /// Như `win32com.client.DispatchEx(prog_id)`. `rieng`: chỉ nhận máy chủ ngoài tiến trình.
    pub fn tao(prog_id: &str, loai: &'static str, rieng: bool) -> Result<Self, LoiCom> {
        let loi = |e| LoiCom::KhongTao(prog_id.to_string(), e);
        let ctx = if rieng {
            CLSCTX_LOCAL_SERVER
        } else {
            CLSCTX_SERVER
        };
        let clsid = unsafe { CLSIDFromProgID(&HSTRING::from(prog_id)) }.map_err(loi)?;
        let d: IDispatch = unsafe { CoCreateInstance(&clsid, None, ctx) }.map_err(loi)?;
        Ok(Self { d, loai })
    }

    fn dispid(&self, ten: &'static str) -> Result<i32, LoiCom> {
        if let Some(id) = DISPID.with(|m| m.borrow().get(&(self.loai, ten)).copied()) {
            return Ok(id);
        }
        let h = HSTRING::from(ten);
        let p = PCWSTR(h.as_ptr());
        let mut id = 0i32;
        dem_luot();
        unsafe {
            self.d
                .GetIDsOfNames(&GUID::zeroed(), &p, 1, 0x0409, &mut id)
        }
        .map_err(|e| {
            if da_chet(&e) {
                LoiCom::MatKetNoi(ten.to_string())
            } else {
                LoiCom::KhongCoTen(ten.to_string(), e)
            }
        })?;
        DISPID.with(|m| m.borrow_mut().insert((self.loai, ten), id));
        Ok(id)
    }

    fn goi_tho(
        &self,
        ten: &'static str,
        co: DISPATCH_FLAGS,
        ts: &mut [VARIANT],
    ) -> Result<GiaTri, LoiCom> {
        let id = self.dispid(ten)?;
        ts.reverse(); // rgvarg xếp ngược
        let mut id_put = DISPID_PROPERTYPUT;
        let dat = co == DISPATCH_PROPERTYPUT;
        let dp = DISPPARAMS {
            rgvarg: ts.as_mut_ptr(),
            rgdispidNamedArgs: if dat {
                &mut id_put
            } else {
                std::ptr::null_mut()
            },
            cArgs: ts.len() as u32,
            cNamedArgs: u32::from(dat),
        };
        for _ in 0..LAN_THU_LAI {
            let mut kq = VARIANT::default();
            let mut ex = EXCEPINFO::default();
            dem_luot();
            let r = unsafe {
                self.d.Invoke(
                    id,
                    &GUID::zeroed(),
                    0x0409,
                    co,
                    &dp,
                    Some(&mut kq),
                    Some(&mut ex),
                    None,
                )
            };
            let Err(e) = r else {
                return Ok(GiaTri { v: kq, ten });
            };
            if e.code() == RPC_E_CALL_REJECTED || e.code() == RPC_E_SERVERCALL_RETRYLATER {
                std::thread::sleep(NGHI_THU_LAI);
                continue;
            }
            return Err(phan_loai(ten, e, ex));
        }
        Err(LoiCom::Ban(ten.to_string()))
    }

    pub fn lay(&self, ten: &'static str) -> Result<GiaTri, LoiCom> {
        self.goi_tho(ten, DISPATCH_PROPERTYGET, &mut [])
    }

    pub fn goi(&self, ten: &'static str, mut ts: Vec<VARIANT>) -> Result<GiaTri, LoiCom> {
        self.goi_tho(ten, DISPATCH_METHOD | DISPATCH_PROPERTYGET, &mut ts)
    }

    pub fn dat(&self, ten: &'static str, v: VARIANT) -> Result<(), LoiCom> {
        self.goi_tho(ten, DISPATCH_PROPERTYPUT, &mut [v])
            .map(|_| ())
    }

    pub fn con(&self, ten: &'static str, loai: &'static str) -> Result<DoiTuong, LoiCom> {
        self.lay(ten)?.doi_tuong(loai)
    }

    pub fn lam_tham_so(&self) -> VARIANT {
        VARIANT::from(self.d.clone())
    }
}

fn da_chet(e: &windows::core::Error) -> bool {
    e.code() == RPC_E_DISCONNECTED || HR_RPC_CHET.contains(&(e.code().0 as u32))
}

fn phan_loai(ten: &str, e: windows::core::Error, ex: EXCEPINFO) -> LoiCom {
    if da_chet(&e) {
        return LoiCom::MatKetNoi(ten.to_string());
    }
    // Invoke trao quyền ba BSTR này cho bên gọi
    let mo_ta = ManuallyDrop::into_inner(ex.bstrDescription).to_string();
    drop(ManuallyDrop::into_inner(ex.bstrSource));
    drop(ManuallyDrop::into_inner(ex.bstrHelpFile));
    if !mo_ta.is_empty() || ex.scode != 0 || ex.wCode != 0 {
        let ma = if ex.scode != 0 {
            ex.scode as u32
        } else {
            u32::from(ex.wCode)
        };
        return LoiCom::UngDung {
            ten: ten.to_string(),
            mo_ta,
            ma,
        };
    }
    LoiCom::Goi(ten.to_string(), e)
}

/// Con trỏ tới phần dữ liệu của VARIANT (sau `vt`), chỉ đọc khi đã kiểm `vt`.
macro_rules! phan {
    ($v:expr, $truong:ident) => {
        unsafe { &$v.Anonymous.Anonymous.Anonymous.$truong }
    };
}

impl GiaTri {
    fn kieu(&self) -> VARENUM {
        self.v.vt()
    }

    fn sai(&self, can: &'static str) -> LoiCom {
        LoiCom::SaiKieu {
            ten: self.ten.to_string(),
            kieu: self.kieu().0,
            can,
        }
    }

    pub fn doi_tuong(self, loai: &'static str) -> Result<DoiTuong, LoiCom> {
        if self.kieu() == VT_DISPATCH
            && let Some(d) = phan!(self.v, pdispVal).as_ref()
        {
            return Ok(DoiTuong { d: d.clone(), loai });
        }
        // CreateObjectInMicroStation trả IUnknown (pywin32 tự hỏi IDispatch)
        if self.kieu() == VT_UNKNOWN
            && let Some(u) = phan!(self.v, punkVal).as_ref()
        {
            let d = u.cast().map_err(|e| LoiCom::Goi(self.ten.to_string(), e))?;
            return Ok(DoiTuong { d, loai });
        }
        Err(self.sai("đối tượng"))
    }

    pub fn dung_sai(&self) -> Result<bool, LoiCom> {
        if self.kieu() == VT_BOOL {
            let b: VARIANT_BOOL = *phan!(self.v, boolVal);
            return Ok(b.as_bool());
        }
        Err(self.sai("đúng / sai"))
    }

    pub fn so_nguyen(&self) -> Result<i32, LoiCom> {
        match self.kieu() {
            VT_I4 | VT_INT => Ok(*phan!(self.v, lVal)),
            VT_I2 => Ok(i32::from(*phan!(self.v, iVal))),
            _ => Err(self.sai("số nguyên")),
        }
    }

    pub fn chu(&self) -> Result<String, LoiCom> {
        match self.kieu() {
            VT_BSTR => {
                let b: &BSTR = phan!(self.v, bstrVal);
                Ok(b.to_string())
            }
            VT_EMPTY | VT_NULL => Ok(String::new()),
            _ => Err(self.sai("chữ")),
        }
    }

    /// Point3d (VT_RECORD: ba f64 X, Y, Z) → (X, Y).
    pub fn diem(&self) -> Result<[f64; 2], LoiCom> {
        if self.kieu() == VT_RECORD {
            let r = unsafe { self.v.Anonymous.Anonymous.Anonymous.Anonymous.pvRecord };
            if !r.is_null() {
                let p = r.cast::<[f64; 3]>();
                let p = unsafe { p.read_unaligned() };
                return Ok([p[0], p[1]]);
            }
        }
        Err(self.sai("điểm"))
    }

    /// SAFEARRAY một chiều của Point3d → [(X, Y)].
    pub fn cac_diem(&self) -> Result<Vec<[f64; 2]>, LoiCom> {
        if self.kieu() != VARENUM(VT_ARRAY.0 | VT_RECORD.0) {
            return Err(self.sai("mảng điểm"));
        }
        let sa: *mut SAFEARRAY = *phan!(self.v, parray);
        doc_mang::<[f64; 3], _>(sa, self.ten, |p| [p[0], p[1]])
    }

    /// SAFEARRAY một chiều của IDispatch → các đối tượng (BuildArrayFromContents: cả lô trong một lượt gọi).
    pub fn cac_doi_tuong(&self, loai: &'static str) -> Result<Vec<DoiTuong>, LoiCom> {
        if self.kieu() != VARENUM(VT_ARRAY.0 | VT_DISPATCH.0) {
            return Err(self.sai("mảng đối tượng"));
        }
        let sa: *mut SAFEARRAY = *phan!(self.v, parray);
        let ds = doc_mang::<*mut core::ffi::c_void, _>(sa, self.ten, |p| unsafe {
            IDispatch::from_raw_borrowed(p).cloned()
        })?;
        Ok(ds
            .into_iter()
            .flatten()
            .map(|d| DoiTuong { d, loai })
            .collect())
    }
}

fn doc_mang<T, R>(
    sa: *mut SAFEARRAY,
    ten: &'static str,
    f: impl Fn(&T) -> R,
) -> Result<Vec<R>, LoiCom> {
    if sa.is_null() {
        return Ok(Vec::new());
    }
    let loi = |e| LoiCom::Goi(ten.to_string(), e);
    let (chieu, co) = unsafe { ((*sa).cDims, (*sa).cbElements as usize) };
    if chieu != 1 || co != size_of::<T>() {
        return Err(LoiCom::SaiKieu {
            ten: ten.to_string(),
            kieu: chieu,
            can: "mảng một chiều đúng cỡ phần tử",
        });
    }
    let n = unsafe {
        SafeArrayGetUBound(sa, 1).map_err(loi)? - SafeArrayGetLBound(sa, 1).map_err(loi)? + 1
    };
    let mut p = std::ptr::null_mut();
    unsafe { SafeArrayAccessData(sa, &mut p) }.map_err(loi)?;
    let ra = (0..n.max(0) as usize)
        .map(|i| f(unsafe { &*p.cast::<T>().add(i) }))
        .collect();
    unsafe { SafeArrayUnaccessData(sa) }.map_err(loi)?;
    Ok(ra)
}

#[cfg(test)]
mod tests {
    use super::*;

    // Đối tượng COM có sẵn trên mọi Windows, không cần MicroStation.
    #[test]
    fn goi_muon_voi_scripting_dictionary() -> Result<(), LoiCom> {
        let _phong = PhongCom::mo()?;
        let d = DoiTuong::tao("Scripting.Dictionary", "Dictionary", false)?;
        d.goi(
            "Add",
            vec![
                VARIANT::from(BSTR::from("khóa")),
                VARIANT::from(BSTR::from("Nguyễn Văn Đ")),
            ],
        )?;
        assert_eq!(d.lay("Count")?.so_nguyen()?, 1);
        assert!(
            d.goi("Exists", vec![VARIANT::from(BSTR::from("khóa"))])?
                .dung_sai()?
        );
        assert_eq!(
            d.goi("Item", vec![VARIANT::from(BSTR::from("khóa"))])?
                .chu()?,
            "Nguyễn Văn Đ"
        );
        d.goi("RemoveAll", vec![])?;
        d.dat("CompareMode", VARIANT::from(1))?;
        assert_eq!(d.lay("CompareMode")?.so_nguyen()?, 1);
        Ok(())
    }

    #[test]
    fn phan_biet_cac_loai_loi() -> Result<(), LoiCom> {
        let _phong = PhongCom::mo()?;
        assert!(matches!(
            DoiTuong::tao("Khong.Co.Lop", "x", false),
            Err(LoiCom::KhongTao(..))
        ));
        let d = DoiTuong::tao("Scripting.Dictionary", "Dictionary", false)?;
        assert!(matches!(d.lay("KhongCoTen"), Err(LoiCom::KhongCoTen(..))));
        assert!(matches!(d.lay("Count")?.chu(), Err(LoiCom::SaiKieu { .. })));
        let f = DoiTuong::tao("Scripting.FileSystemObject", "FSO", false)?;
        let loi = f
            .goi(
                "GetFile",
                vec![VARIANT::from(BSTR::from(r"C:\khong\co\file.dgn"))],
            )
            .err();
        assert!(matches!(loi, Some(LoiCom::UngDung { .. })), "{loi:?}");
        Ok(())
    }
}
