//! Dữ liệu thô của một tờ, đúng dạng raw/<tờ>.raw.json mà scripts/xuat_ban_do.py đọc.

use serde::{Deserialize, Serialize};

pub type Diem = [f64; 2];

#[derive(Serialize, Deserialize, Default, Clone, Debug)]
pub struct Tho {
    pub doan: Vec<Doan>,
    pub texts: Vec<Chu>,
}

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct Doan {
    pub level: String,
    pub kind: String,
    pub pts: Vec<Diem>,
}

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct Chu {
    pub level: String,
    pub lines: Vec<String>,
    pub x: f64,
    pub y: f64,
}
