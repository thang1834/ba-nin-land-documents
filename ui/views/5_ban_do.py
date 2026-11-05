"""
Trang Bản đồ: vẽ TỜ ĐANG CHỌN (đầu trang; chỉ nhúng một tờ để mỗi lần trang chạy lại chỉ dựng vài trăm thửa, không phải cả địa bàn),
theo NHIỀU BỘ bản đồ (trước / sau quy hoạch…): BỘ CHÍNH tô màu theo KẾT QUẢ BƯỚC 1 (đợt chọn ở đầu trang) và cập nhật từ thực địa
(ban_do/CAP_NHAT_THUA.xlsx); BỘ PHỤ chỉ vẽ viền màu riêng để so sánh (bảng lớp có icon mắt bật/tắt từng bộ, lọc "chỉ thửa khác
nhau", gạt so sánh trái/phải). Bố cục: bản đồ bên trái, cột phải chỉ hiện khi bấm thửa (thông tin Bước 1, DGN hai bộ cạnh nhau,
ô cập nhật tự lưu). Dưới: thông tin tờ, KML, đối chiếu Bước 1, so sánh hai bộ; rồi khối file DGN theo bộ (bảng trạng thái, đọc lại,
bỏ file / bỏ bộ — .dgn dời sang dau_vao/ban_do/_cu_<giờ>/, không xóa —, thêm bộ, chọn bộ chính). Không cần Bước 2, 3. Logic ở
ui/core/ban_do.py.
Chế độ kho Drive (KHO): bộ, tờ, kết quả Bước 1 và bảng cập nhật đọc từ kho (core/kho_ui, tờ nhớ theo ID + phiên bản Drive); khối file DGN
tải .dgn lên kho rồi đọc qua bộ chạy (scripts/chay_tren_kho.py --buoc ban_do: kéo .dgn về vùng tạm, MicroStation trên máy này đọc, đẩy tờ
lên kho), bảng file dựng từ thuộc tính tờ trên kho; ⏹ Dừng tắt riêng script đọc — tờ đã xong vẫn được đẩy. Không xóa bộ / file trên kho.
"""

import io
import json
import subprocess
from collections import Counter
from html import escape as _esc       # chữ dữ liệu (chủ, địa chỉ, tên / màu bộ…) vào st.markdown(unsafe_allow_html=True) — rà soát T6-304
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from branca.element import MacroElement, Template
from streamlit_folium import st_folium

from core import ban_do as BD
from core import logview, paths, thong_bao
from core.runner import get_runner
from kho.loi import KhoLoi
from kho.to_ban_do import CAN_DOC
import quy_chu as QC                  # scripts/ trong sys.path qua core.paths

runner = get_runner()
cfg = paths.config
KHO = BD.tren_kho()      # chế độ kho Drive: bộ, tờ, kết quả Bước 1 và bảng cập nhật đọc từ kho; đọc .dgn qua bộ chạy kho

# Nền: Google qua địa chỉ tile không chính thức (lyrs=s vệ tinh, m đường phố) — không cần khóa, rõ tới mức 20, nhưng trái điều
# khoản Google, có thể bị chặn bất cứ lúc nào; người dùng chọn 23/10/2026 làm lựa chọn thêm, chỉ dùng nội bộ. Esri chỉ có ảnh tới
# mức 18 ở Việt Yên (sâu hơn phóng to ảnh 18). Góc bản đồ không ghi nguồn, không thước feet (người dùng chốt 23/10/2026).
NEN = [
    {'ten': 'Vệ tinh (Google)', 'url': 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}', 'native': 20, 've_tinh': True},
    {'ten': 'Vệ tinh (Esri)', 'url': 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
     'native': 18, 've_tinh': True},
    {'ten': 'Đường phố (Google)', 'url': 'https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}', 'native': 20, 've_tinh': False},
    {'ten': 'Đường phố (OpenStreetMap)', 'url': 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', 'native': 19, 've_tinh': False},
    {'ten': 'Không nền', 'url': '', 'native': 19, 've_tinh': False},
]


class BanDoTuongTac(MacroElement):
    """
    Toàn bộ phần tương tác chạy trong trình duyệt (JS), không tải lại trang. Hai lớp thửa: BỘ CHÍNH (tô màu trạng thái, nét đứt khi
    đã cập nhật) và BỘ PHỤ (chỉ viền màu của bộ, nét đứt dài) — mỗi lớp một pane + renderer SVG riêng để bật/tắt và gạt so sánh.
    Bảng điều khiển kính mờ góc trên-phải: tìm số thửa + nút cài đặt (màu trạng thái, chú giải bật-tắt từng trạng thái, nhãn số thửa,
    tên chủ, chỉ thửa chưa cập nhật). Nút dưới nút zoom: toàn màn hình, về tờ, về thửa, LỚP (mắt bật/tắt từng bộ, nhãn bộ phụ,
    chỉ thửa khác nhau, gạt so sánh), nền bản đồ kiểu Google Maps. Lựa chọn và khung nhìn lưu localStorage của iframe nên khi
    Streamlit vẽ lại bản đồ (mỗi lần bấm thửa / lưu) vẫn giữ nguyên. streamlit-folium gắn sự kiện bấm vào lớp có mặt lúc khởi tạo
    → bấm thửa ở cả hai lớp đều báo về trang (last_active_drawing, thuộc tính 'bo' cho biết bộ nào).
    """
    _template = Template("""
        {% macro header(this, kwargs) %}
        <style>
        .leaflet-bar {
            background: rgba(255,255,255,.55) !important; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
            border: 1px solid rgba(255,255,255,.65) !important; border-radius: 12px !important;
            box-shadow: 0 4px 16px rgba(0,0,0,.18) !important; overflow: hidden;
        }
        .leaflet-bar a { background: transparent !important; border-bottom: 1px solid rgba(0,0,0,.08) !important; color: #222 !important;
                         display: flex !important; align-items: center; justify-content: center; width: 30px; height: 30px;
                         text-decoration: none !important; }
        .leaflet-bar a:last-child { border-bottom: none !important; }
        .leaflet-bar a:hover { background: rgba(255,255,255,.6) !important; }
        .leaflet-bar a.bat { background: rgba(26,115,232,.22) !important; }
        .leaflet-bar a svg { width: 18px; height: 18px; fill: none; stroke: #222; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
        .bdk { background: none; font: 12px/1.35 "Segoe UI", sans-serif; color: #222; display: flex; flex-direction: column;
               align-items: flex-end; gap: 8px; }
        .kinh { background: rgba(255,255,255,.55); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
                border: 1px solid rgba(255,255,255,.65); border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,.18); }
        .bdk .thanh { display: flex; align-items: center; gap: 10px; }
        .bdk .tim { position: relative; width: 270px; height: 38px; border-radius: 19px; }   /* đủ chữ đệm (~7 px/ký tự + 52 px đệm, T6-205) */
        .bdk .tim input[type="text"] { width: 100%; height: 100%; box-sizing: border-box; padding: 0 38px 0 14px; border: none; border-radius: 19px;
                          background: transparent; font: 13px "Segoe UI", sans-serif; outline: none; color: #222; }   /* đè .bdk input[type=text] của bảng cài đặt */
        .bdk .tim input::placeholder { color: #666; }
        .bdk .tim svg { position: absolute; right: 12px; top: 10px; pointer-events: none; }
        .bdk .nut-tron { width: 38px; height: 38px; border: none; cursor: pointer; border-radius: 50%; display: flex;
                         align-items: center; justify-content: center; padding: 0; flex: none; }
        .bdk .nut-tron:hover { background: rgba(255,255,255,.75); }
        .bdk .nut-tron.bat { background: rgba(26,115,232,.18); }
        .bdk svg { width: 18px; height: 18px; fill: none; stroke: #222; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
        .bdk .bang { padding: 8px 12px 10px; width: 232px; display: none; }
        .bdk .bang.mo { display: block; }
        .bdk label { display: block; font-weight: 600; margin: 6px 0 2px; }
        .lbd, .lop { position: relative; }
        .lbd-hop, .lop-hop { display: none; position: absolute; left: 40px; top: 0; white-space: nowrap; padding: 8px; gap: 8px;
                   background: rgba(255,255,255,.6); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
                   border: 1px solid rgba(255,255,255,.65); border-radius: 12px; box-shadow: 0 4px 16px rgba(0,0,0,.18);
                   font: 12px/1.35 "Segoe UI", sans-serif; color: #222; }
        .lbd-hop.mo { display: flex; }
        .lop-hop.mo { display: block; }
        .lop-hop { padding: 8px 12px; min-width: 230px; }
        .lop-dong { display: flex; align-items: center; gap: 8px; padding: 4px 0; }
        .lop-dong .mat { width: 26px; height: 26px; border: none; background: transparent; cursor: pointer; border-radius: 6px; padding: 0;
                         display: flex; align-items: center; justify-content: center; }
        .lop-dong .mat:hover { background: rgba(0,0,0,.08); }
        .lop-dong .mat svg { width: 18px; height: 18px; fill: none; stroke: #222; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
        .lop-dong.tat .ten { color: #888; text-decoration: line-through; }
        .lop-dong .o-mau { width: 14px; height: 14px; border-radius: 3px; flex: none; }
        .lop-dong .ten { flex: 1; font-weight: 600; }
        .lop-dong .dem { color: #555; }
        .lop-hop .hang { display: flex; gap: 6px; align-items: center; padding: 3px 0; }
        .lop-hop hr { border: none; border-top: 1px solid rgba(0,0,0,.12); margin: 6px 0; }
        .lbd-muc { width: 76px; text-align: center; font: 11px/1.2 "Segoe UI", sans-serif; color: #222; cursor: pointer; white-space: normal; }
        .lbd-anh { width: 72px; height: 52px; margin: 0 auto 4px; border-radius: 8px; border: 2px solid transparent;
                   background: #e8e8e8 center/cover no-repeat; }
        .lbd-muc:hover .lbd-anh { border-color: rgba(0,0,0,.3); }
        .lbd-muc.chon .lbd-anh { border-color: #1a73e8; }
        .lbd-muc.chon { color: #1a73e8; font-weight: 600; }
        .hd { position: relative; }
        .hd-nut { width: 36px; height: 36px; border-radius: 50%; font: bold 16px "Segoe UI", sans-serif; color: #222; cursor: pointer;
                  display: flex; align-items: center; justify-content: center; }
        .hd-hop { display: none; position: absolute; right: 0; bottom: 44px; width: 660px; padding: 10px 12px; box-sizing: border-box;
                  grid-template-columns: 1fr 1fr; gap: 0 18px; align-items: start;
                  max-width: calc(100vw - 70px); max-height: calc(100vh - 70px); overflow-y: auto;   /* 100vh = chiều cao iframe bản đồ */
                  font: 12px/1.5 "Segoe UI", sans-serif; color: #222; }
        .hd-hop.mo { display: grid; }
        @media (max-width: 760px) { .hd-hop { grid-template-columns: 1fr; } }
        .hd-hop h4 { margin: 0 0 4px; font-size: 13px; }
        .hd-hop table { border-collapse: collapse; width: 100%; }
        .hd-hop td { padding: 2px 4px 2px 0; vertical-align: top; }
        .hd-hop td:first-child { white-space: nowrap; font-weight: 600; }
        .hd-hop svg { width: 18px; height: 18px; fill: none; stroke: #222; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; vertical-align: middle; }
        .hd-hop kbd { display: inline-block; min-width: 20px; padding: 1px 6px; border-radius: 5px; border: 1px solid #888; border-bottom-width: 2px;
                      background: #f4f4f4; color: #111; font: bold 11px Consolas, monospace; text-align: center; }
        .bdk select, .bdk input[type=text] {
            width: 100%; box-sizing: border-box; padding: 4px 6px; border-radius: 8px; border: 1px solid rgba(0,0,0,.2);
            background: rgba(255,255,255,.75); font: inherit;
        }
        .bdk .hang { display: flex; gap: 6px; align-items: center; }
        .bdk .chip { display: inline-block; margin: 2px 2px 0 0; padding: 1px 8px; border-radius: 10px; color: #fff; cursor: pointer;
                     font-size: 11px; user-select: none; }
        .bdk .chip.an { opacity: .3; text-decoration: line-through; }
        .bdk .tb { color: #b71c1c; min-height: 14px; margin-top: 3px; font-size: 12px; max-width: 232px; text-align: right; }
        .nhan-thua { font: bold 11px sans-serif; text-align: center; white-space: nowrap; }
        .swipe { position: absolute; top: 0; bottom: 0; width: 0; z-index: 650; pointer-events: none; }
        .swipe .thanh-keo { position: absolute; top: 0; bottom: 0; left: -2px; width: 4px; background: #fff; box-shadow: 0 0 6px rgba(0,0,0,.5);
                            pointer-events: auto; cursor: ew-resize; }
        .swipe .num { position: absolute; top: 50%; left: -18px; width: 36px; height: 36px; margin-top: -18px; border-radius: 50%; background: #fff;
                      box-shadow: 0 2px 8px rgba(0,0,0,.4); pointer-events: auto; cursor: ew-resize; display: flex; align-items: center;
                      justify-content: center; font: bold 14px "Segoe UI", sans-serif; color: #222; }
        .swipe .nhan { position: absolute; top: 12px; padding: 2px 8px; border-radius: 8px; color: #fff; font: 600 12px "Segoe UI", sans-serif;
                       white-space: nowrap; }
        .swipe .nhan.trai { right: 10px; } .swipe .nhan.phai { left: 10px; }
        </style>
        {% endmacro %}
        {% macro script(this, kwargs) %}
        (function () {
            var map = {{ this._parent.get_name() }};
            var DL = {{ this.fc|tojson }};
            var DLP = {{ this.fc_phu|tojson }};
            var BOI = {{ this.bo|tojson }};                 // {chinh: {ma, ten, mau}, phu: {ma, ten, mau} | null}
            var NEN = {{ this.nen|tojson }};
            var MAU = {{ this.mau|tojson }};
            var KHUNG = {{ this.khung|tojson }};
            var SO_TO = {{ this.so_to|tojson }};
            var TO_DS = {{ this.to_ds|tojson }};             // [[số tờ, nhãn], …] — để ô tìm "tờ_thửa" biết tờ có tồn tại
            var TIM = {{ this.tim|tojson }};                 // thửa cần tô đỏ ngay khi mở (bấm dòng ở tab "Cần quy chủ")
            var CAI = {nen: NEN[0].ten, mau: 'to', nhan: true, ten: false, an: [], view: null, bang: false, chuaCN: false,
                       lop: {chinh: true, phu: true}, nhanPhu: true, chiKhac: false, swipe: false, swipeX: 50, full: false, cot: true};
            var SVG = {
                full: '<svg viewBox="0 0 24 24"><path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/></svg>',
                to: '<svg viewBox="0 0 24 24"><path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15"/></svg>',
                thua: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="8"/></svg>',
                caiDat: '<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2" fill="#fff"/><circle cx="15" cy="12" r="2" fill="#fff"/><circle cx="8" cy="18" r="2" fill="#fff"/></svg>',
                kinhLup: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
                lop: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5z M3 13l9 5 9-5 M3 17l9 5 9-5"/></svg>',
                bang: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/></svg>',
                lopBo: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="11" height="11" rx="2"/><rect x="10" y="10" width="11" height="11" rx="2"/></svg>',
                mat: '<svg viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
                matTat: '<svg viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 10.6A3 3 0 0 0 13.4 13.4M9.9 5.2A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4.2-.9"/></svg>'
            };
            try { var luu = JSON.parse(localStorage.getItem('gtdd_ban_do') || 'null'); if (luu) { CAI = Object.assign(CAI, luu); CAI.lop = Object.assign({chinh: true, phu: true}, luu.lop || {}); } } catch (e) {}
            CAI.bang = CAI.bang === true;
            if (!BOI.phu) { CAI.swipe = false; CAI.chiKhac = false; }
            function ghi() { try { localStorage.setItem('gtdd_ban_do', JSON.stringify(CAI)); } catch (e) {} }

            // ---- nền
            var lopNen = null;
            function veTinh() { var n = NEN.find(function (x) { return x.ten === CAI.nen; }); return !!(n && n.ve_tinh); }
            function datNen() {
                if (lopNen) { map.removeLayer(lopNen); lopNen = null; }
                var n = NEN.find(function (x) { return x.ten === CAI.nen; }) || NEN[0];
                if (n.url) lopNen = L.tileLayer(n.url, {maxZoom: 22, maxNativeZoom: n.native}).addTo(map);
                veLai();
            }

            // ---- pane + renderer riêng cho từng bộ (để bật/tắt và gạt so sánh cắt được)
            map.createPane('pPhu').style.zIndex = 405;
            map.createPane('pChinh').style.zIndex = 410;
            var rPhu = L.svg({pane: 'pPhu'}), rChinh = L.svg({pane: 'pChinh'});
            var chon = null, diemBam = null, noiBat = null;
            var nhanLop = L.layerGroup().addTo(map), nhanLopPhu = L.layerGroup().addTo(map);
            function kieu(f) {
                var vt = veTinh(), p = f.properties, m = p.mau, d = p.da_cap_nhat ? '6 4' : null;   // nét đứt = đã cập nhật từ bản đồ
                if (p.trang_thai === 'TDP khác') return {color: vt ? '#e0e0e0' : '#b0bec5', weight: 1, fillColor: m, fillOpacity: CAI.mau === 'to' ? .12 : .04};
                if (CAI.mau === 'to') return {color: vt ? '#ffffff' : '#333333', weight: 1.5, fillColor: m, fillOpacity: .35, dashArray: d};
                if (CAI.mau === 'vien') return {color: m, weight: 2.5, fillColor: m, fillOpacity: .08, dashArray: d};
                return {color: vt ? '#ffffff' : '#333333', weight: 1.5, fillColor: '#ffffff', fillOpacity: .05, dashArray: d};
            }
            function kieuPhu(f) {
                var c = BOI.phu ? BOI.phu.mau : '#e53935';
                return {color: c, weight: 2.2, dashArray: '9 5', fillColor: c, fillOpacity: CAI.swipe ? .18 : 0, fill: true};
            }
            // Chữ dữ liệu (chủ thửa — cả ô "Chủ sử dụng xác minh" người dùng gõ —, TDP, tên / màu bộ trong bo_ban_do.json…) ghép vào chuỗi HTML
            // (tooltip, divIcon, innerHTML) phải qua esc(): không thì "<chua ro>" bị nuốt thành thẻ lạ, "<img onerror>" chạy được (rà soát T9-101)
            function esc(s) {
                return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) {
                    return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
                });
            }
            function moTa(p, tenBo) {
                return '<b>Thửa ' + esc(p.so_thua || '?') + '</b> · tờ ' + esc(p.to) + (tenBo ? ' · <span style="color:' + esc(BOI.phu ? BOI.phu.mau : '#999') + '">' + esc(tenBo) + '</span>' : '') +
                       '<br>' + esc(p.chu || '(chưa có chủ)') + '<br>' + esc(p.loai_dat || '') + ' ' + esc(p.dien_tich || p.dien_tich_tinh || '') + ' m²' +
                       (tenBo ? (p.doi_ung ? (p.khac ? '<br>Khác ' + esc(BOI.chinh.ten) + ': ' + esc(p.khac) : '<br>Giống ' + esc(BOI.chinh.ten)) : '<br>Không có ở ' + esc(BOI.chinh.ten))
                              : ' · ' + esc(p.trang_thai) + (p.tdp ? ' · TDP ' + esc(p.tdp) : '') + (p.da_cap_nhat ? ' · đã cập nhật ' + esc(p.cap_nhat_luc) : '') +
                                (BOI.phu ? (p.doi_ung ? (p.khac ? '<br>Khác ' + esc(BOI.phu.ten) + ': ' + esc(p.khac) : '') : '<br>Không có ở ' + esc(BOI.phu.ten)) : ''));
            }
            var lopPhu = L.geoJSON(DLP, {
                pane: 'pPhu', renderer: rPhu, style: kieuPhu,
                onEachFeature: function (f, l) {
                    l.bindTooltip(moTa(f.properties, BOI.phu ? BOI.phu.ten : ''), {sticky: true});
                    l.on('mouseover', function () { l.setStyle({weight: 4}); });
                    l.on('mouseout', function () { l.setStyle(kieuPhu(f)); });
                    l.on('click', function () { chon = l; hienCotKhiBam(); });
                }
            }).addTo(map);
            var lop = L.geoJSON(DL, {
                pane: 'pChinh', renderer: rChinh, style: kieu,
                onEachFeature: function (f, l) {
                    l.bindTooltip(moTa(f.properties, ''), {sticky: true});
                    l.on('mouseover', function () { if (l !== noiBat) l.setStyle({weight: 4, color: '#ffeb3b'}); });
                    l.on('mouseout', function () { if (l !== noiBat) l.setStyle(kieu(f)); });
                    l.on('click', function () { chon = l; hienCotKhiBam(); });
                }
            }).addTo(map);
            function hienCotKhiBam() { if (CAI.full && !CAI.cot) { CAI.cot = true; ghi(); datFull(true); } }
            function khac(p) { return p.doi_ung === null || p.doi_ung === undefined || !!p.khac; }   // không có ở bộ kia, hoặc có mà khác
            function hienThi(l) {
                var p = l.feature.properties;
                return CAI.lop.chinh && CAI.an.indexOf(p.trang_thai) < 0 && !(CAI.chuaCN && p.da_cap_nhat) && !(CAI.chiKhac && BOI.phu && !khac(p));
            }
            function hienThiPhu(l) { return !!BOI.phu && CAI.lop.phu && !(CAI.chiKhac && !khac(l.feature.properties)); }
            function nhan(p, mau, bong, lech, dong) {
                return L.marker([p.tam_lat, p.tam_lon], {interactive: false, keyboard: false, icon: L.divIcon({
                    className: 'nhan-thua', iconSize: [120, 28], iconAnchor: [60, 7 * dong.length - lech],
                    html: '<div style="color:' + esc(mau) + ';text-shadow:0 0 3px ' + esc(bong) + '">' + dong.join('<br>') + '</div>'   // dong đã esc
                })});
            }
            function veLai() {
                var vt = veTinh(), dem = {}, demKhac = 0;
                nhanLop.clearLayers(); nhanLopPhu.clearLayers();
                lop.eachLayer(function (l) {
                    var p = l.feature.properties;
                    dem[p.trang_thai] = (dem[p.trang_thai] || 0) + 1;
                    if (BOI.phu && khac(p)) demKhac++;
                    if (hienThi(l)) {
                        if (!map.hasLayer(l)) l.addTo(map);
                        l.setStyle(l === noiBat ? {color: '#ff1744', weight: 4, fillColor: '#ff1744', fillOpacity: .3} : kieu(l.feature));
                        var dong = [];
                        if (CAI.nhan && p.so_thua !== '' && p.so_thua !== null) dong.push(esc(p.so_thua));
                        if (CAI.ten && p.chu && p.trang_thai !== 'TDP khác') dong.push('<span style="font-weight:normal;font-size:10px">' + esc(p.chu) + '</span>');
                        if (dong.length) nhan(p, vt ? '#fff' : '#000', vt ? '#000' : '#fff', 0, dong).addTo(nhanLop);
                    } else if (map.hasLayer(l)) map.removeLayer(l);
                });
                lopPhu.eachLayer(function (l) {
                    var p = l.feature.properties;
                    if (!p.doi_ung) demKhac++;
                    if (hienThiPhu(l)) {
                        if (!map.hasLayer(l)) l.addTo(map);
                        l.setStyle(kieuPhu(l.feature));
                        if (CAI.nhanPhu && p.so_thua !== '' && p.so_thua !== null)
                            nhan(p, BOI.phu.mau, vt ? '#000' : '#fff', -12, [esc(p.so_thua)]).addTo(nhanLopPhu);
                    } else if (map.hasLayer(l)) map.removeLayer(l);
                });
                var cg = document.getElementById('bdk-chugiai'); cg.innerHTML = '';
                Object.keys(MAU).forEach(function (tt) {
                    var s = document.createElement('span');
                    s.className = 'chip' + (CAI.an.indexOf(tt) >= 0 ? ' an' : ''); s.style.background = MAU[tt];
                    s.textContent = tt + ': ' + (dem[tt] || 0); s.title = 'Bấm để ẩn / hiện';
                    s.onclick = function () {
                        var i = CAI.an.indexOf(tt); if (i >= 0) CAI.an.splice(i, 1); else CAI.an.push(tt); ghi(); veLai();
                    };
                    cg.appendChild(s);
                });
                var dk = document.getElementById('lop-demkhac'); if (dk) dk.textContent = demKhac;
                capNhatSwipe();
            }
            function veTo() { if (KHUNG) map.fitBounds(KHUNG, {padding: [20, 20]}); }
            function doiTo(to) {
                if (window.Streamlit) window.Streamlit.setComponentValue({last_active_drawing: {type: 'Feature', geometry: null, properties: {doi_to: String(to)}}});
            }
            function tachToThua(s) {
                // "145_74" | "145-74" | "145 74" | "tờ 145 thửa 74" | "t145 th74" → [tờ, thửa]; chỉ một số → [null, số]
                var so = (s || '').match(/\\d+/g) || [];
                return so.length >= 2 ? [so[0], so[1]] : [null, so[0] || ''];
            }
            function timThua(so) {
                var tb = document.getElementById('bdk-tb'); so = (so || '').trim();
                if (noiBat) { var cu = noiBat; noiBat = null; if (map.hasLayer(cu)) cu.setStyle(kieu(cu.feature)); }
                if (!so) { tb.textContent = ''; return; }
                var tt = tachToThua(so), to = tt[0]; so = tt[1];
                if (to && String(to) !== String(SO_TO)) {                       // tờ khác → đổi tờ, tìm tiếp khi tờ mới mở (CAI.timSau)
                    if (!TO_DS.some(function (t) { return String(t[0]) === String(to); })) { tb.textContent = 'Không có tờ ' + to; return; }
                    CAI.timSau = so; ghi(); tb.textContent = 'Đang mở tờ ' + to + '…'; doiTo(to); return;
                }
                if (!so) { tb.textContent = ''; return; }
                var tim = null;
                lop.eachLayer(function (l) { if (!tim && hienThi(l) && String(l.feature.properties.so_thua) === so) tim = l; });
                if (!tim) {
                    var timP = null;
                    lopPhu.eachLayer(function (l) { if (!timP && hienThiPhu(l) && String(l.feature.properties.so_thua) === so) timP = l; });
                    if (timP) { map.fitBounds(timP.getBounds(), {padding: [40, 40], maxZoom: 20}); tb.textContent = 'Thửa ' + so + ' chỉ có ở ' + BOI.phu.ten; return; }
                    tb.textContent = 'Không thấy thửa ' + so + ' trên tờ này'; return;
                }
                noiBat = tim; tim.setStyle({color: '#ff1744', weight: 4, fillColor: '#ff1744', fillOpacity: .3}); tim.bringToFront();
                map.fitBounds(tim.getBounds(), {padding: [40, 40], maxZoom: 20});
                var p = tim.feature.properties; tb.textContent = 'Thửa ' + so + ': ' + (p.chu || '(chưa có chủ)') + ' · ' + p.trang_thai;
            }

            // ---- gạt so sánh: trái = bộ phụ, phải = bộ chính; cắt SVG của từng renderer theo px, nhãn ẩn theo bên
            var swipeDiv = null;
            function capNhatSwipe() {
                var sc = rChinh._container, sp = rPhu._container;
                if (!CAI.swipe || !BOI.phu) {
                    if (sc) sc.style.clipPath = '';
                    if (sp) sp.style.clipPath = '';
                    if (swipeDiv) swipeDiv.style.display = 'none';
                    return;
                }
                var mc = map.getContainer().getBoundingClientRect(), xg = mc.width * CAI.swipeX / 100;
                if (swipeDiv) { swipeDiv.style.display = 'block'; swipeDiv.style.left = xg + 'px'; }
                [[sc, true], [sp, false]].forEach(function (a) {
                    var svg = a[0]; if (!svg) return;
                    var r = svg.getBoundingClientRect(), x = mc.left + xg - r.left;
                    svg.style.clipPath = a[1] ? 'inset(0 0 0 ' + Math.max(0, x) + 'px)' : 'inset(0 ' + Math.max(0, r.width - x) + 'px 0 0)';
                });
                [[nhanLop, true], [nhanLopPhu, false]].forEach(function (a) {
                    a[0].eachLayer(function (m) {
                        var el = m.getElement(); if (!el) return;
                        var px = map.latLngToContainerPoint(m.getLatLng()).x;
                        el.style.display = (a[1] ? px >= xg : px < xg) ? '' : 'none';
                    });
                });
            }
            function taoSwipe() {
                var c = map.getContainer();
                swipeDiv = document.createElement('div'); swipeDiv.className = 'swipe'; swipeDiv.style.display = 'none';
                swipeDiv.innerHTML = '<div class="thanh-keo"></div><div class="num">⇔</div>' +
                    '<div class="nhan trai" style="background:' + esc(BOI.phu ? BOI.phu.mau : '#999') + '">' + esc(BOI.phu ? BOI.phu.ten : '') + '</div>' +
                    '<div class="nhan phai" style="background:#333">' + esc(BOI.chinh.ten) + '</div>';
                c.appendChild(swipeDiv);
                var keo = false;
                function dat(ev) {
                    var mc = c.getBoundingClientRect(), x = (ev.touches ? ev.touches[0].clientX : ev.clientX) - mc.left;
                    CAI.swipeX = Math.min(98, Math.max(2, x / mc.width * 100)); capNhatSwipe();
                }
                ['.thanh-keo', '.num'].forEach(function (q) {
                    var el = swipeDiv.querySelector(q);
                    L.DomEvent.disableClickPropagation(el);
                    el.addEventListener('mousedown', function (ev) { keo = true; map.dragging.disable(); ev.preventDefault(); });
                    el.addEventListener('touchstart', function () { keo = true; map.dragging.disable(); }, {passive: true});
                });
                document.addEventListener('mousemove', function (ev) { if (keo) dat(ev); });
                document.addEventListener('touchmove', function (ev) { if (keo) dat(ev); }, {passive: true});
                document.addEventListener('mouseup', function () { if (keo) { keo = false; map.dragging.enable(); ghi(); } });
                document.addEventListener('touchend', function () { if (keo) { keo = false; map.dragging.enable(); ghi(); } });
            }
            map.on('move zoom zoomend moveend viewreset resize', capNhatSwipe);

            // ---- góc trên-phải: thanh tìm thửa gọn (kính mờ riêng) + nút cài đặt bật/tắt bảng nâng cao (mặc định ẩn)
            var bangDiv = null;
            function veBang() {
                bangDiv.querySelector('.bang').classList.toggle('mo', !!CAI.bang);
                bangDiv.querySelector('.nut-caidat').classList.toggle('bat', !!CAI.bang);
            }
            var Bang = L.Control.extend({
                options: {position: 'topright'},
                onAdd: function () {
                    var d = L.DomUtil.create('div', 'bdk');
                    d.innerHTML =
                        '<div class="thanh">' +
                        '<div class="tim kinh"><input type="text" id="bdk-tim" placeholder="Số thửa hoặc tờ_thửa (145_74)">' + SVG.kinhLup + '</div>' +
                        '<button class="nut-tron kinh nut-caidat" title="Cài đặt bản đồ (S)">' + SVG.caiDat + '</button></div>' +
                        '<div class="tb" id="bdk-tb"></div>' +
                        '<div class="bang kinh">' +
                        '<label style="margin-top:0">Màu trạng thái (' + esc(BOI.chinh.ten) + ')</label><select id="bdk-mau"><option value="to">Tô trong thửa</option><option value="vien">Viền thửa</option><option value="tat">Tắt</option></select>' +
                        '<div id="bdk-chugiai" style="margin-top:4px"></div>' +
                        '<label class="hang" style="margin-top:8px"><input type="checkbox" id="bdk-nhan"> Hiện số thửa</label>' +
                        '<label class="hang" style="margin-top:4px"><input type="checkbox" id="bdk-ten"> Hiện tên chủ</label>' +
                        '<label class="hang" style="margin-top:4px"><input type="checkbox" id="bdk-chuacn"> Chỉ thửa chưa cập nhật</label>' +
                        '<div style="margin-top:6px;color:#555">Viền nét đứt: thửa đã cập nhật từ bản đồ.</div>' +
                        '</div>';
                    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
                    d.querySelector('.nut-caidat').onclick = function () { CAI.bang = !CAI.bang; ghi(); veBang(); };
                    bangDiv = d;
                    return d;
                }
            });
            map.addControl(new Bang());
            veBang();

            // ---- bảng LỚP: mắt bật/tắt từng bộ, nhãn bộ phụ, chỉ thửa khác nhau, gạt so sánh
            var hopLop = null;
            function veLop() {
                if (!hopLop) return;
                hopLop.querySelectorAll('.lop-dong[data-bo]').forEach(function (d) {
                    var bat = !!CAI.lop[d.dataset.bo];
                    d.classList.toggle('tat', !bat);
                    d.querySelector('.mat').innerHTML = bat ? SVG.mat : SVG.matTat;
                });
                var a = document.getElementById('lop-nhanphu'); if (a) a.checked = !!CAI.nhanPhu;
                var b = document.getElementById('lop-chikhac'); if (b) b.checked = !!CAI.chiKhac;
                var c = document.getElementById('lop-swipe'); if (c) c.checked = !!CAI.swipe;
                var nut = document.querySelector('.lop-nut');
                if (nut) nut.classList.toggle('bat', !!(BOI.phu && (CAI.swipe || CAI.chiKhac || !CAI.lop.phu || !CAI.lop.chinh)));
            }
            var LopBo = L.Control.extend({
                options: {position: 'topleft'},
                onAdd: function () {
                    var d = L.DomUtil.create('div', 'lop');
                    var dong = function (ma, ten, mau, n, ghiChu) {
                        return '<div class="lop-dong" data-bo="' + ma + '"><button class="mat" title="Ẩn / hiện"></button>' +
                               '<span class="o-mau" style="background:' + esc(mau) + '"></span><span class="ten">' + esc(ten) + '</span><span class="dem">' + n + ' thửa' + (ghiChu || '') + '</span></div>';
                    };
                    d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lop-nut" title="Lớp bản đồ (L)">' + SVG.lopBo + '</a></div>' +
                        '<div class="lop-hop">' +
                        '<div style="font-weight:600;margin-bottom:2px">Bộ bản đồ</div>' +
                        dong('chinh', BOI.chinh.ten, '#333', DL.features.length, ' · bộ chính') +
                        (BOI.phu ? dong('phu', BOI.phu.ten, BOI.phu.mau, DLP.features.length, ' · chỉ viền') +
                            '<label class="hang"><input type="checkbox" id="lop-nhanphu"> Số thửa của ' + esc(BOI.phu.ten) + '</label><hr>' +
                            '<label class="hang"><input type="checkbox" id="lop-chikhac"> Chỉ thửa khác nhau (<span id="lop-demkhac">0</span>)</label>' +
                            '<label class="hang"><input type="checkbox" id="lop-swipe"> Gạt so sánh: trái ' + esc(BOI.phu.ten) + ', phải ' + esc(BOI.chinh.ten) + ' (W)</label>'
                            : '<div style="color:#555;margin-top:4px">Chưa có bộ bản đồ thứ hai của tờ này để so sánh.<br>Thêm bộ ở tab "Quản lý bản đồ".</div>') +
                        '</div>';
                    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
                    hopLop = d.querySelector('.lop-hop');
                    L.DomEvent.on(d.querySelector('.lop-nut'), 'click', function (ev) { L.DomEvent.stop(ev); hopLop.classList.toggle('mo'); });
                    d.querySelectorAll('.lop-dong[data-bo] .mat').forEach(function (b) {
                        b.onclick = function () { var ma = b.parentNode.dataset.bo; CAI.lop[ma] = !CAI.lop[ma]; ghi(); veLop(); veLai(); };
                    });
                    var a = d.querySelector('#lop-nhanphu'); if (a) a.onchange = function () { CAI.nhanPhu = a.checked; ghi(); veLai(); };
                    var k = d.querySelector('#lop-chikhac'); if (k) k.onchange = function () { CAI.chiKhac = k.checked; ghi(); veLop(); veLai(); };
                    var w = d.querySelector('#lop-swipe'); if (w) w.onchange = function () { CAI.swipe = w.checked; ghi(); veLop(); veLai(); };
                    map.on('click', function () { hopLop.classList.remove('mo'); });
                    return d;
                }
            });

            // ---- chọn loại bản đồ kiểu Google Maps: nút biểu tượng lớp ở góc trên-trái, bấm hiện các nền kèm ảnh mẫu
            var TAM_MAU = {{ this.tam|tojson }};
            function tileMau(n) {
                if (!n.url) return '';
                var z = 15, lat = TAM_MAU[0] * Math.PI / 180, nTile = Math.pow(2, z);
                var x = Math.floor((TAM_MAU[1] + 180) / 360 * nTile);
                var y = Math.floor((1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2 * nTile);
                return n.url.replace('{z}', z).replace('{x}', x).replace('{y}', y);
            }
            var hopNen = null;
            var LoaiBanDo = L.Control.extend({
                options: {position: 'topleft'},
                onAdd: function () {
                    var d = L.DomUtil.create('div', 'lbd');
                    d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lbd-nut" title="Loại bản đồ (B)">' + SVG.lop + '</a></div>' +
                        '<div class="lbd-hop">' + NEN.map(function (n) {
                            var anh = tileMau(n);
                            return '<div class="lbd-muc" data-ten="' + n.ten + '"><div class="lbd-anh"' +
                                (anh ? ' style="background-image:url(' + anh + ')"' : '') + '></div><div>' + n.ten + '</div></div>';
                        }).join('') + '</div>';
                    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
                    var hop = d.querySelector('.lbd-hop');
                    hopNen = hop;
                    L.DomEvent.on(d.querySelector('.lbd-nut'), 'click', function (ev) { L.DomEvent.stop(ev); hop.classList.toggle('mo'); });
                    d.querySelectorAll('.lbd-muc').forEach(function (m) {
                        m.onclick = function () { CAI.nen = m.dataset.ten; ghi(); datNen(); hop.classList.remove('mo'); danhDauNen(); };
                    });
                    map.on('click', function () { hop.classList.remove('mo'); });
                    return d;
                }
            });
            function danhDauNen() {
                document.querySelectorAll('.lbd-muc').forEach(function (m) { m.classList.toggle('chon', m.dataset.ten === CAI.nen); });
            }

            // ---- phím tắt (chỉ khi không gõ trong ô nhập) + nút "?" góc dưới-phải mở bảng hướng dẫn
            var PHIM = [
                ['Space', 'Về trọn tờ đang mở'], ['T', 'Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất)'], ['F', 'Toàn màn hình'], ['P', 'Ẩn / hiện bảng thửa bên phải (khi toàn màn hình)'],
                ['/', 'Nhập ô tìm thửa'], ['L', 'Bảng lớp: bật/tắt từng bộ bản đồ, chỉ thửa khác nhau'], ['W', 'Bật / tắt gạt so sánh hai bộ'],
                ['B', 'Chọn nền bản đồ'], ['M', 'Đổi cách tô màu trạng thái'],
                ['N', 'Bật / tắt số thửa'], ['H', 'Bật / tắt tên chủ'], ['U', 'Chỉ thửa chưa cập nhật'],
                ['S', 'Bật / tắt bảng cài đặt'], ['?', 'Bảng hướng dẫn này'], ['Esc', 'Đóng hộp đang mở, bỏ tô đỏ thửa tìm'],
                ['+ / −', 'Phóng to / thu nhỏ (Leaflet)'], ['← ↑ → ↓', 'Dịch bản đồ (Leaflet)'],
            ];
            var NUT = [
                [SVG.full, 'Toàn màn hình (phủ kín cửa sổ; Esc để thoát)'], [SVG.bang, 'Ẩn / hiện bảng thửa bên phải khi toàn màn hình (bấm thửa thì tự hiện)'], [SVG.to, 'Về trọn tờ'], [SVG.thua, 'Về thửa vừa bấm'],
                [SVG.lopBo, 'Lớp: mắt bật/tắt từng bộ bản đồ, số thửa bộ phụ, chỉ thửa khác nhau, gạt so sánh'],
                [SVG.lop, 'Chọn nền bản đồ'],
                [SVG.kinhLup, 'Tìm thửa: gõ số thửa (tờ đang mở) hoặc tờ_thửa như 145_74 (tự mở tờ 145), Enter'], [SVG.caiDat, 'Bảng cài đặt: màu trạng thái, chú giải, nhãn'],
            ];
            var hopHd = null;
            var HuongDan = L.Control.extend({
                options: {position: 'bottomright'},
                onAdd: function () {
                    var d = L.DomUtil.create('div', 'hd');
                    // hai cột: nút bên trái, phím tắt bên phải (một cột thì cao quá khung bản đồ, mất phần đầu)
                    d.innerHTML = '<div class="hd-hop kinh"><div><h4>Nút trên bản đồ</h4><table>' +
                        NUT.map(function (n) { return '<tr><td style="width:26px">' + n[0] + '</td><td>' + n[1] + '</td></tr>'; }).join('') +
                        '</table><div style="margin-top:6px;color:#555">Phím tắt dùng được cả khi chưa bấm vào bản đồ, trừ lúc đang gõ trong ô nhập. ' +
                        'Bộ phụ chỉ vẽ viền (nét đứt dài); bộ chính tô màu trạng thái.</div></div>' +
                        '<div><h4>Phím tắt</h4><table>' +
                        PHIM.map(function (p) { return '<tr><td style="white-space:nowrap"><kbd>' + p[0] + '</kbd></td><td>' + p[1] + '</td></tr>'; }).join('') +
                        '</table></div></div>' +
                        '<button class="hd-nut kinh" title="Hướng dẫn (?)">?</button>';
                    L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d);
                    hopHd = d.querySelector('.hd-hop');
                    d.querySelector('.hd-nut').onclick = function () { hopHd.classList.toggle('mo'); };
                    map.on('click', function () { hopHd.classList.remove('mo'); });
                    return d;
                }
            });
            function dongHop() {
                if (hopHd) hopHd.classList.remove('mo');
                if (hopNen) hopNen.classList.remove('mo');
                if (hopLop) hopLop.classList.remove('mo');
            }
            // Space là phím bật ô đánh dấu / chọn radio / bấm nút / mở tiêu đề khối (expander) / chọn tab: tiêu điểm ở các phần tử đó thì
            // để Space tới phần tử, không về trọn tờ (rà soát T9-105: trước 29/10/2026 bị chặn ở pha capture nên "Ẩn đã quy chủ" không bật
            // được bằng bàn phím). Chữ cái (F, H…) vẫn là phím tắt bản đồ.
            function spaceCuaPhanTu(el) {
                var tag = (el && el.tagName || '').toLowerCase();
                if (tag === 'button' || tag === 'summary') return true;
                if (tag === 'input' && /^(checkbox|radio|button|submit|reset|file|color)$/i.test(el.type)) return true;
                var vai = el && el.getAttribute ? el.getAttribute('role') : null;
                return /^(button|checkbox|radio|switch|tab|menuitem|option)$/.test(vai || '');
            }
            function phim(ev, trongO) {     // → true khi là phím tắt đã xử lý
                if (ev.key === 'Escape') { dongHop(); if (trongO) ev.target.blur(); else if (CAI.full) datFull(false); else timThua(''); return false; }
                if (trongO || ev.ctrlKey || ev.altKey || ev.metaKey) return false;
                var k = ev.key;
                if (k === ' ' && spaceCuaPhanTu(ev.target)) return false;
                if (k === ' ') veTo();
                else if (k === 't' || k === 'T') document.querySelector('.leaflet-bar a[title^="Về thửa"]').click();
                else if (k === 'f' || k === 'F') document.querySelector('.leaflet-bar a[title^="Toàn màn hình"]').click();
                else if (k === 'p' || k === 'P') document.querySelector('.leaflet-bar a[title^="Bảng thửa"]').click();
                else if (k === '/') { document.getElementById('bdk-tim').focus(); }
                else if (k === 'b' || k === 'B') { if (hopNen) hopNen.classList.toggle('mo'); }
                else if (k === 'l' || k === 'L') { if (hopLop) hopLop.classList.toggle('mo'); }
                else if (k === 'w' || k === 'W') { if (BOI.phu) { CAI.swipe = !CAI.swipe; ghi(); veLop(); veLai(); } }
                else if (k === 'm' || k === 'M') { CAI.mau = {to: 'vien', vien: 'tat', tat: 'to'}[CAI.mau] || 'to'; document.getElementById('bdk-mau').value = CAI.mau; ghi(); veLai(); }
                else if (k === 'n' || k === 'N') { CAI.nhan = !CAI.nhan; document.getElementById('bdk-nhan').checked = CAI.nhan; ghi(); veLai(); }
                else if (k === 'h' || k === 'H') { CAI.ten = !CAI.ten; document.getElementById('bdk-ten').checked = CAI.ten; ghi(); veLai(); }
                else if (k === 'u' || k === 'U') { CAI.chuaCN = !CAI.chuaCN; document.getElementById('bdk-chuacn').checked = CAI.chuaCN; ghi(); veLai(); }
                else if (k === 's' || k === 'S') { CAI.bang = !CAI.bang; ghi(); veBang(); }
                else if (k === '?') { if (hopHd) hopHd.classList.toggle('mo'); }
                else return false;
                ev.preventDefault();
                return true;
            }
            document.addEventListener('keydown', function (ev) {
                var tag = (ev.target && ev.target.tagName || '').toLowerCase();
                phim(ev, tag === 'input' || tag === 'select' || tag === 'textarea');
            });
            // Tiêu điểm ở trang ngoài (vừa chọn tờ ở ô chọn, bấm cột phải…) thì phím không vào iframe → nghe thêm keydown của trang cha,
            // pha capture để chặn trước ô chọn Streamlit (F không mở danh sách tờ). Bỏ qua khi đang gõ: ô nhập chữ, vùng soạn thảo, ô chọn
            // đang mở danh sách. Iframe vẽ lại thì thay bộ nghe cũ; rời trang Bản đồ (iframe bị gỡ) thì bộ nghe tự gỡ ở phím kế tiếp.
            function dangGo(el) {
                var tag = (el && el.tagName || '').toLowerCase();
                if (tag === 'textarea' || tag === 'select' || (el && el.isContentEditable)) return true;
                if (tag !== 'input') return false;
                if (el.getAttribute('role') === 'combobox') return el.getAttribute('aria-expanded') === 'true';
                return !/^(checkbox|radio|button|submit|reset|range|color|file)$/i.test(el.type);
            }
            try {
                var cha = window.parent;
                if (cha && cha !== window) {
                    if (cha.__gtddPhimBanDo) cha.document.removeEventListener('keydown', cha.__gtddPhimBanDo, true);
                    var ngheCha = function (ev) {
                        if (!window.frameElement) { cha.document.removeEventListener('keydown', ngheCha, true); return; }
                        if (!dangGo(ev.target) && phim(ev, false)) ev.stopPropagation();
                    };
                    cha.__gtddPhimBanDo = ngheCha;
                    cha.document.addEventListener('keydown', ngheCha, true);
                }
            } catch (e) {}
            var Nut = L.Control.extend({
                options: {position: 'topleft'},
                onAdd: function () {
                    var bar = L.DomUtil.create('div', 'leaflet-bar');
                    function nut(svg, tieuDe, hanh) {
                        var a = L.DomUtil.create('a', '', bar);
                        a.href = '#'; a.title = tieuDe; a.innerHTML = svg;
                        a.style.cssText = 'width:30px;height:30px';
                        L.DomEvent.on(a, 'click', function (ev) { L.DomEvent.stop(ev); hanh(); });
                    }
                    nut(SVG.full, 'Toàn màn hình (F, Esc để thoát)', function () { datFull(!CAI.full); });
                    nut(SVG.bang, 'Bảng thửa bên phải khi toàn màn hình (P): ẩn để xem trọn bản đồ, bấm thửa thì tự hiện', function () { CAI.cot = !CAI.cot; ghi(); if (CAI.full) datFull(true); });
                    nut(SVG.to, 'Về trọn tờ đang mở', veTo);
                    nut(SVG.thua, 'Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất)', function () {
                        var muc = null;
                        if (chon && map.hasLayer(chon)) muc = chon.getBounds();
                        else if (diemBam) {
                            var tot = null, dMin = Infinity;
                            lop.eachLayer(function (l) {
                                if (!map.hasLayer(l)) return;
                                var dd = diemBam.distanceTo(l.getBounds().getCenter());
                                if (dd < dMin) { dMin = dd; tot = l; }
                            });
                            if (tot) muc = tot.getBounds();
                        }
                        if (muc) map.fitBounds(muc, {padding: [40, 40], maxZoom: 20});
                    });
                    return bar;
                }
            });
            map.addControl(new Nut());
            map.addControl(new LopBo());
            map.addControl(new LoaiBanDo());
            map.addControl(new HuongDan());
            // Toàn màn hình = iframe của bản đồ phủ kín cửa sổ trình duyệt (cùng origin nên với được trang cha). Không dùng Fullscreen API
            // vì đổi tờ làm Streamlit vẽ lại iframe → mất toàn màn hình; cách này đọc CAI.full ở localStorage và bật lại.
            // Cột phải (Cần quy chủ + thẻ thửa, widget Streamlit ở trang cha) cũng ghim cố định bên phải để bấm thửa vẫn sửa được.
            // Ghim bằng LỚP trên <html> của trang cha + CSS chèn một lần vào <head> trang cha (04/11/2026, người dùng báo thanh bên trái
            // "hiện ra rồi ẩn đi"): đổi tờ / bộ thì key st_folium đổi, Streamlit thay iframe mới — trước đây style gắn thẳng lên
            // frameElement nên iframe mới nằm ở chỗ thường ~0,4 s (thanh bên trái, đầu trang lộ ra) tới khi script của nó chạy datFull;
            // lớp trên <html> còn nguyên qua lần thay đó nên iframe mới ghim ngay lúc chèn. Khung cuộn 560 px trong cột (st.container
            // height=560, key cot_phai) bỏ chiều cao cố định khi toàn màn hình — không thì nội dung cắt ở 560 px và cuộn riêng.
            var CAO_GOC = map.getContainer().style.height;
            var COT_PHAI = '30vw';
            var TRANG = window.parent.document, GOC = TRANG.documentElement;
            var SEL_FR = 'iframe[title="streamlit_folium.st_folium"]', SEL_COT = '[data-testid="stColumn"]:has(.st-key-cot_phai)';
            function datCssFull() {                              // chèn / làm mới CSS ở <head> trang cha, lần đầu bật toàn màn hình
                var cssFull = TRANG.getElementById('bdk-full-css');
                if (!cssFull) { cssFull = TRANG.createElement('style'); cssFull.id = 'bdk-full-css'; TRANG.head.appendChild(cssFull); }
                cssFull.textContent =     // dưới #portal (menu chọn) 1000110, trên header 999990
                'html.bdk-full ' + SEL_FR + '{position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;' +
                    'z-index:1000000!important;background:#fff!important}' +
                'html.bdk-full.bdk-full-cot ' + SEL_FR + '{width:calc(100vw - ' + COT_PHAI + ')!important}' +
                // Lúc trang chạy lại Streamlit làm mờ phần tử "cũ" ([data-stale] → opacity 0.33 sau 0,5 s): opacity dưới 1 tạo tầng xếp
                // riêng, iframe z 1000000 bị nhốt trong đó nên thanh bên trái (z 999989) nổi lên trên, bản đồ mờ — "nháy" mỗi lần bấm
                // thửa (04/11/2026, người dùng báo). Toàn màn hình: phần tử chứa bản đồ không mờ.
                'html.bdk-full [data-stale]:has(' + SEL_FR + '){opacity:1!important;transition:none!important}' +
                'html.bdk-full:not(.bdk-full-cot) ' + SEL_COT + '{display:none!important}' +
                'html.bdk-full.bdk-full-cot ' + SEL_COT + '{position:fixed!important;inset:0 0 0 auto!important;width:' + COT_PHAI + '!important;' +
                    'height:100vh!important;overflow:auto!important;padding:40px 16px 12px!important;z-index:1000001!important;' +
                    'box-shadow:-4px 0 16px rgba(0,0,0,.12)!important;background:#fff!important}' +
                'html.bdk-full.bdk-full-cot .st-key-cot_phai{height:auto!important;max-height:none!important;overflow:visible!important}';
            }
            function datFull(bat) {
                if (!window.frameElement) return;
                CAI.full = !!bat; ghi();
                if (bat) datCssFull();
                var cot = TRANG.querySelector(SEL_COT), hienCot = !!(cot && CAI.cot);
                GOC.classList.toggle('bdk-full', !!bat); GOC.classList.toggle('bdk-full-cot', !!(bat && hienCot));
                // nút × luôn tạo lại: cột phải còn nguyên khi iframe bị thay (đổi tờ) nên nút cũ mang hàm của iframe đã bỏ — bấm không ăn
                var nutDong = cot && cot.querySelector('.bdk-dong'); if (nutDong) nutDong.remove();
                if (bat && hienCot) {
                    nutDong = TRANG.createElement('button');
                    nutDong.className = 'bdk-dong'; nutDong.title = 'Ẩn bảng thửa (P) — bấm thửa hoặc nút bảng trên bản đồ để hiện lại'; nutDong.textContent = '×';
                    nutDong.style.cssText = 'position:absolute;top:6px;right:10px;width:30px;height:30px;border:none;border-radius:50%;background:rgba(128,128,128,.15);font:20px/30px sans-serif;cursor:pointer;z-index:1';
                    nutDong.onclick = function () { CAI.cot = false; ghi(); datFull(true); };
                    cot.appendChild(nutDong);
                }
                map.getContainer().style.height = bat ? '100vh' : CAO_GOC;   // st_folium đặt height cố định (560px) → phủ kín khi toàn màn hình
                document.querySelector('.leaflet-bar a[title^="Toàn màn hình"]').classList.toggle('bat', !!bat);
                document.querySelector('.leaflet-bar a[title^="Bảng thửa"]').classList.toggle('bat', !!(bat && hienCot));
                setTimeout(function () { map.invalidateSize(); capNhatSwipe(); }, 50);
            }
            if (CAI.full) datFull(true); else if (GOC) GOC.classList.remove('bdk-full', 'bdk-full-cot');   // lớp sót lại (tab khác tắt)
            // Bản đồ nằm trong tab "Bản đồ" của trang (04/11/2026): iframe vẽ lại lúc tab đang ẩn thì Leaflet đo cỡ 0 — hiện lại thì tính lại.
            if (window.ResizeObserver) new ResizeObserver(function () { map.invalidateSize(); }).observe(map.getContainer());
            L.control.scale({imperial: false, metric: true}).addTo(map);
            map.on('click', function (e) { diemBam = e.latlng; });
            map.on('moveend', function () { var c = map.getCenter(); CAI.view = {lat: c.lat, lng: c.lng, z: map.getZoom(), to: SO_TO}; ghi(); });

            // ---- khởi tạo theo lựa chọn đã lưu
            var selMau = document.getElementById('bdk-mau'), cbNhan = document.getElementById('bdk-nhan'), oTim = document.getElementById('bdk-tim'),
                cbTen = document.getElementById('bdk-ten'), cbChuaCN = document.getElementById('bdk-chuacn');
            selMau.value = CAI.mau; cbNhan.checked = !!CAI.nhan; cbTen.checked = !!CAI.ten; cbChuaCN.checked = !!CAI.chuaCN;
            danhDauNen(); veLop(); taoSwipe();
            selMau.onchange = function () { CAI.mau = selMau.value; ghi(); veLai(); };
            cbNhan.onchange = function () { CAI.nhan = cbNhan.checked; ghi(); veLai(); };
            cbTen.onchange = function () { CAI.ten = cbTen.checked; ghi(); veLai(); };
            cbChuaCN.onchange = function () { CAI.chuaCN = cbChuaCN.checked; ghi(); veLai(); };
            oTim.onkeydown = function (ev) { if (ev.key === 'Enter') timThua(oTim.value); };
            oTim.oninput = function () { if (!oTim.value) timThua(''); };
            datNen();
            if (CAI.timSau) {                                                   // vừa đổi tờ từ ô tìm "tờ_thửa" → tìm tiếp thửa đó
                var ts = CAI.timSau; delete CAI.timSau; ghi(); oTim.value = SO_TO + '_' + ts; timThua(ts);
            } else if (TIM && CAI.timDaXong !== SO_TO + '_' + TIM) {
                CAI.timDaXong = SO_TO + '_' + TIM; ghi(); oTim.value = SO_TO + '_' + TIM; timThua(TIM);
            } else if (CAI.view && String(CAI.view.to) === String(SO_TO)) map.setView([CAI.view.lat, CAI.view.lng], CAI.view.z);
            else veTo();
            setTimeout(capNhatSwipe, 300);
        })();
        {% endmacro %}
    """)

    def __init__(self, fc, fc_phu, bo, so_to, khung, tam, to_ds=(), tim=''):
        super().__init__()
        self._name = 'BanDoTuongTac'
        self.fc = fc
        self.to_ds = [[str(t), n] for t, n in to_ds]   # tờ có thể mở (ô tìm "tờ_thửa")
        self.tim = str(tim or '')                      # số thửa tô đỏ khi mở
        self.fc_phu = fc_phu or {'type': 'FeatureCollection', 'features': []}
        self.bo = bo                    # {'chinh': {'ma','ten','mau'}, 'phu': {...} | None}
        self.so_to = str(so_to)
        self.khung = khung              # [[lat_min, lon_min], [lat_max, lon_max]] hoặc None
        self.tam = list(tam)
        self.nen = NEN
        self.mau = BD.TRANG_THAI


# ---------------------------------------------------------------- 0. bố cục phẳng (trước 24/10/2026) → bộ bản đồ, một lần
CCT = paths.load_script('chuyen_cau_truc_du_lieu.py')
XB = paths.load_script('xuat_ban_do.py')
from ban_do import doc_dgn as _doc_dgn  # noqa: E402  (scripts/ trong sys.path qua core.paths)
# Đọc .dgn cần Windows có MicroStation V8i (03/11/2026: trên macOS mỗi file một lỗi "Thiếu pywin32"): máy không đọc được thì khóa các nút
# Đọc, tải lên chỉ lưu file — tờ đã đọc (JSON chép từ máy Windows / kho) vẫn xem và cập nhật được
DOC_DUOC, LY_DO_KHONG_DOC = _doc_dgn.co_the_doc()
XBN = paths.load_script('xuat_ban_do_ngam.py')
_dd = {'INPUT_BAN_DO': cfg.INPUT_BAN_DO, 'BAN_DO_DIR': cfg.BAN_DO_DIR, 'BAN_DO_BO': cfg.BAN_DO_BO}
_phang = None if KHO else CCT.bo_ban_do_phang(_dd)
if _phang:
    ten_md = cfg.BAN_DO_BO_TEN.get(cfg.BAN_DO_BO_MAC_DINH, cfg.BAN_DO_BO_MAC_DINH)
    st.warning(f'Dữ liệu bản đồ đang nằm phẳng ({len(_phang["dgn"])} file .dgn, {len(_phang["json"])} tờ). Từ nay bản đồ chia theo **bộ** '
               f'(trước / sau quy hoạch…) để chồng lớp so sánh. Bấm để chuyển toàn bộ vào bộ "{ten_md}" '
               f'({paths.rel(cfg.INPUT_BAN_DO)}\\{cfg.BAN_DO_BO_MAC_DINH}, {paths.rel(cfg.BAN_DO_DIR)}\\{cfg.BAN_DO_BO_MAC_DINH}) — đổi chỗ file, không chép, vài giây.')
    if st.button(f'Chuyển vào bộ "{ten_md}"', type='primary', key='btn_chuyen_bo'):
        n1, n2 = CCT.chuyen_bo_ban_do_phang(_dd)
        st.toast(f'Đã chuyển {n1} .dgn, {n2} tờ', icon=':material/check_circle:')
        st.rerun()
    st.stop()

# ---------------------------------------------------------------- 1. File DGN của địa bàn theo BỘ: tải lên, đọc thành tờ, trạng thái, xóa, thêm/xóa bộ
# "Đọc" = MicroStation ngầm mở .dgn trong dau_vao/ban_do/<bộ>/, dựng ranh thửa, ghi mỗi tờ một JSON vào ban_do/<bộ>/ (scripts/xuat_ban_do.py).
# Không gọi là "xuất" (người dùng chốt 24/10/2026): không có bản sao nào được ghi đi nơi khác.
NHAN_DOC = 'Đọc bản đồ'
status = runner.status()
doc_runner = status['running'] and status['label'] == NHAN_DOC
# Lần đọc ngầm (xuat_ban_do_ngam.bat, tách khỏi giao diện) đang chạy cũng khóa nút Đọc / Bỏ / tải .dgn như khi runner đang đọc:
# hai lượt chồng nhau bám chung một MicroStation, Bỏ thì dời thư mục bên kia đang ghi (rà soát T4-201, 29/10/2026)
ngam = None if doc_runner else XBN.dang_doc_ngam()
dang_doc = doc_runner or bool(ngam)
if KHO:
    from core import kho_ui
    kho_ui.xoa_loi()
    kho_ui.lam_moi_sau_viec(runner)         # lần đọc vừa xong (kể cả lúc đang ở trang khác): đọc lại bộ, tờ, .dgn trên kho (app.py làm trước)
BO = BD.cac_bo()
if KHO and kho_ui.loi_gan_nhat():
    st.error(f'Không đọc được bản đồ trên kho: {kho_ui.loi_gan_nhat()}')


@st.cache_data(ttl=120, show_spinner='Đang đọc tờ…')
def _nap_to(path_str, mtime):
    """Khóa theo đường dẫn + mtime (không chỉ số tờ) để đổi địa bàn / đọc lại / xóa đều lấy đúng file.
    (Tham số không bắt đầu bằng '_' — st.cache_data bỏ qua tham số như vậy khi băm khóa.)"""
    return json.loads(Path(path_str).read_text(encoding='utf-8'))


@st.cache_data(ttl=600, max_entries=40, show_spinner='Đang đọc tờ trên kho…')
def _nap_to_kho(file_id, phien_ban):
    """Tờ trên kho vào bộ nhớ, khóa theo ID + phiên bản Drive (tờ được đọc lại thì phiên bản đổi)."""
    return kho_ui.doc_json(file_id)


def _tj(so_to, ma_bo):
    """Tờ của một bộ; đọc lỗi (kho, JSON hỏng — chép dở, sửa tay) → tờ rỗng mang 'loi' để trang hiện st.error, không traceback."""
    doc_lai = 'đọc lại file .dgn của tờ ở tab "Quản lý bản đồ" (chọn file → Đọc lại)'
    if KHO:
        t = kho_ui.tep_to(so_to, ma_bo)
        try:
            return _nap_to_kho(t.id, t.phien_ban)
        except KhoLoi as e:
            return {'to': so_to, 'thua': [], 'loi': f'không đọc được trên kho ({thong_bao.cau_loi(e)})'}
        except ValueError as e:
            return {'to': so_to, 'thua': [], 'loi': f'không đọc được JSON tờ trên kho ({thong_bao.cau_loi(e)}) — {doc_lai}'}
    p = cfg.thu_muc_bo_ban_do(ma_bo)['JSON'] / f'{so_to}.json'
    try:
        return _nap_to(str(p), p.stat().st_mtime)
    except ValueError as e:
        return {'to': so_to, 'thua': [], 'loi': f'không đọc được {p.name} ({thong_bao.cau_loi(e)}) — file hỏng / chép dở: '
                                                f'{doc_lai}'}


def _dgn_doi_so(tm, ten):
    """Đối số --dgn của một file .dgn của bộ: đường dẫn trên máy, hoặc kho:<đường dẫn trong địa bàn> cho bộ chạy kho."""
    p = tm['DGN'] / ten
    return 'kho:' + p.relative_to(cfg.DIA_BAN_DIR).as_posix() if KHO else str(p)


def _chay_doc(ma_bo, args, cac_file):
    """Chạy xuat_ban_do.py --bo <bộ> qua JobRunner (chế độ kho: qua bộ chạy — kéo .dgn về vùng tạm, đọc, đẩy tờ lên kho); nhớ các tờ
    dự kiến để ⏹ Dừng dọn raw dở. → lỗi (chuỗi) hoặc ''."""
    script, truoc = ('chay_tren_kho.py', ['--buoc', 'ban_do', '--', 'xuat_ban_do.py']) if KHO else ('xuat_ban_do.py', [])
    try:
        runner.start(NHAN_DOC, script, [*truoc, '--bo', ma_bo, *args], extra_env={'GTDD_DIA_BAN': cfg.DIA_BAN})
        st.session_state['dot_doc'] = (ma_bo, [XB.so_to_tu_ten(n) for n in cac_file])
        return ''
    except RuntimeError as e:
        return thong_bao.cau_loi(e)


def _khoa_up():
    """Key hiện hành của ô tải .dgn (up_dgn_<n>): n tăng sau mỗi lần dùng file đã chọn để ô trống lại."""
    return f'up_dgn_{st.session_state.get("up_dgn_n", 0)}'


def _bat_dau_doc():
    """Chạy ngay dưới ô tải lên ở lượt vẽ sau khi chọn file (không trong callback, để thanh tiến độ tải lên kho hiện được): lưu vào
    dau_vao/ban_do/<bộ đang chọn>/ (tên trùng ghi đè; chế độ kho: tải lên kho từng file) rồi đọc ngay, không cần nút.
    → False khi bỏ vì tab khác vừa đổi địa bàn (giữ nguyên lượt vẽ để còn thấy cảnh báo), True khi trang cần vẽ lại."""
    from core import kho_ui
    files = st.session_state.get(_khoa_up()) or []
    if not files:
        return True
    st.session_state['up_dgn_n'] = st.session_state.get('up_dgn_n', 0) + 1     # lượt vẽ sau ô tải lên trống (dù lưu được hay không)
    if st.session_state.get('dia_ban_doi_luot_nay') or st.session_state.get('dia_ban_chon_cua') not in (None, cfg.DIA_BAN):
        # Tab khác vừa đổi địa bàn (biến cả tiến trình) giữa lượt chọn file và lượt chạy này — app.py đã nạp lại trang theo địa bàn mới
        # (dia_ban_doi_luot_nay) nhưng file vẫn còn trong ô tải lên: không ghi .dgn / đọc trên địa bàn mới (rà soát RV-1 của T5-101)
        st.session_state['loi_doc'] = ('Địa bàn vừa được đổi ở tab khác — file .dgn chưa được lưu, chưa đọc. Kiểm lại địa bàn và bộ '
                                       'rồi chọn lại file.')
        kho_ui.bo_file_tai_len(files)       # chọn lại thì chỉ file mới được đọc, không kèm bản vừa bỏ
        return False
    if runner.is_running():
        st.session_state['loi_doc'] = f'Đang chạy "{runner.label}", chờ xong hoặc bấm ⏹ Dừng rồi chọn file lại.'
        kho_ui.bo_file_tai_len(files)       # ô đã trống, phải chọn lại: không giữ bytes trong bộ nhớ
        return True
    ma_bo = st.session_state.get('bo_dgn') or BO['chinh']
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    if KHO:
        thanh = st.progress(0.0, text=f'Đang tải {len(files)} file .dgn lên kho…')
        try:
            kq = kho_ui.tai_len_dgn(ma_bo, [(f.name, f.getvalue()) for f in files],
                                    tien_do=lambda i, n, ten: thanh.progress(i / n, text=f'Đang tải lên kho {i + 1}/{n}: {ten}'))
        except (KhoLoi, ValueError) as e:
            st.session_state['loi_doc'] = f'Không tải lên kho được: {thong_bao.cau_loi(e)}'
            return True
        finally:
            kho_ui.bo_file_tai_len(files)   # đã dùng xong: bỏ khỏi bộ nhớ Streamlit (giữ tới khi đóng tab nếu không bỏ — T9-204)
        ten_file = [ten for ten, p, _ in kq if p]
        if len(ten_file) < len(kq):
            st.session_state['loi_doc'] = 'Không tải lên: ' + '; '.join(f'{ten} — {gc}' for ten, p, gc in kq if not p)
        if not ten_file:
            return True
    else:
        tm['DGN'].mkdir(parents=True, exist_ok=True)
        ten_file = [Path(f.name).name for f in files]   # chỉ tên trần: tên gửi lên có "..\" hay ổ đĩa không ghi ra ngoài thư mục bộ
        for f, ten in zip(files, ten_file):
            (tm['DGN'] / ten).write_bytes(f.getbuffer())
        kho_ui.bo_file_tai_len(files)
    if not DOC_DUOC:
        st.session_state['tin_doc'] = f'Đã lưu {len(ten_file)} file .dgn vào bộ "{_ten_bo(ma_bo)}" — chưa đọc: {LY_DO_KHONG_DOC}.'
        return True
    so_to = (st.session_state.get('so_to_nhap') or '').strip()
    args = ['--dgn', *[_dgn_doi_so(tm, t) for t in ten_file]] + (['--to', so_to] if so_to and len(ten_file) == 1 else [])
    loi = _chay_doc(ma_bo, args, ten_file)
    if loi:
        st.session_state['loi_doc'] = loi
    elif '--to' in args:
        st.session_state['so_to_xoa'] = True    # số tờ đã dùng: lượt sau xóa ô, không áp nhầm vào lần đọc khác (rà soát RV-2 của C4)
    return True


def _huy_doc_kho():
    """Chế độ kho: tắt riêng script đọc và MicroStation ngầm của nó (PID ghi trong vùng tạm) — bộ chạy vẫn đẩy các tờ đã đọc xong lên
    kho, trả khóa, xóa vùng tạm. Chưa tới lúc đọc (đang giành khóa, kéo .dgn về) thì dừng cả bộ chạy: chưa có gì để đẩy. Script đã
    xong (đang đẩy, kiểm) thì để bộ chạy làm nốt."""
    from ban_do import doc_dgn
    from kho import ke_hoach, vung_tam
    # chỉ vùng tạm của lần đọc đang chạy (tạo từ lúc runner bắt đầu): vùng tạm cũ treo lại từ lần trước (máy treo, mất điện) có
    # pid_script đã chết, PID có thể đã cấp cho chương trình khác — không taskkill nhầm (rà soát T4-203)
    bat_dau = runner.started_at.strftime('%Y%m%d_%H%M%S') if runner.started_at else ''
    vt = next((v for v in vung_tam.con_sot() if v.trang_thai().get('buoc') == ke_hoach.BAN_DO and v.job >= bat_dau), None)
    tt = vt.trang_thai() if vt else {}
    if tt.get('pha') == 'chay' and tt.get('pid_script'):
        subprocess.run(['taskkill', '/PID', str(tt['pid_script']), '/T', '/F'], capture_output=True)
        ma_bo = ke_hoach.gia_tri(tt.get('tham_so') or [], '--bo')
        doc_dgn.tat_microstation_da_ghi(vt.cuc_bo(kho_ui.logic(cfg.thu_muc_bo_ban_do(ma_bo)['JSON'])))
    elif tt.get('pha') not in ('chay', 'chay_xong', 'day', 'kiem', 'kiem_xong'):
        runner.stop()


def _huy_doc():
    """Dừng hẳn tiến trình (kể cả MicroStation ngầm); tờ đã xong giữ nguyên, tờ dở bỏ raw để lần sau không dùng nhầm."""
    if KHO:
        return _huy_doc_kho()
    runner.stop()
    from ban_do import doc_dgn
    ma_bo, dot = st.session_state.get('dot_doc') or (BO['chinh'], [])
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    doc_dgn.tat_microstation_da_ghi(tm['JSON'])      # MicroStation ngầm không phải tiến trình con → tắt theo PID đã ghi
    for ung_vien in dot:
        if ung_vien and not (tm['JSON'] / f'{ung_vien[0]}.json').exists():
            raw = tm['RAW'] / f'{ung_vien[0]}.raw.json'
            if raw.exists():
                raw.unlink()


def _kb(n):
    return f'{n / 1048576:.1f} MB' if n >= 1048576 else f'{n / 1024:.0f} KB'


@st.cache_data(ttl=120, show_spinner=False)
def _ds_dgn(dgn_dir, json_dir, khoa, nonce):
    """Liệt kê file DGN + tờ của một bộ; khóa cache gồm thư mục + tên/mtime mọi file liên quan (khoa) + số việc đã xong (nonce)
    nên tải lên, đọc xong, xóa, đổi địa bàn đều làm mới. (Tham số không bắt đầu bằng '_' để st.cache_data băm.)"""
    return BD.danh_sach_dgn(dgn_dir, json_dir)


def _khoa_ds(ma_bo):
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    a = tuple((p.name, p.stat().st_mtime) for p in sorted(tm['DGN'].glob('*.dgn'))) if tm['DGN'].exists() else ()
    b = tuple((p.name, p.stat().st_mtime) for p in sorted(tm['JSON'].glob('*.json'))) if tm['JSON'].exists() else ()
    return a, b


def _ten_bo(ma):
    return BO['bo'].get(ma, {}).get('ten', ma)


def _theo_goc(khoa, goc, gia_tri=None, lua_chon=None):
    """Ô có key giữ giá trị theo key — Streamlit bỏ qua index= / value= (radio từ 1.54; selectbox, text_input, color_picker từ 1.50) —
    nên gán giá trị cho ô TRƯỚC khi vẽ (gia_tri, mặc định = goc) khi: giá trị gốc (trên đĩa / tờ đang xem) khác lần vẽ trước, ô chưa có
    trong session_state (lần đầu, hay lượt trước không vẽ ô nên Streamlit đã dọn khóa), hoặc giá trị ô không còn trong lua_chon. Gốc không
    đổi thì giữ chỗ người dùng đang sửa. (Rà soát T6-302 / T6-303: trước 29/10/2026 bộ chính / tên bộ đổi ở tab khác thì ô giữ giá trị cũ
    và bật nút đổi ngược; quy ước ở docs/bao-tri.md mục 4.)"""
    moc = f'_goc_{khoa}'
    if (st.session_state.get(moc) != goc or khoa not in st.session_state
            or (lua_chon is not None and st.session_state[khoa] not in lua_chon)):
        st.session_state[moc] = goc
        st.session_state[khoa] = goc if gia_tri is None else gia_tri


def _khung_log(tieu_de, s):
    """Log lần đọc: mặc định chỉ dòng mốc và dòng lỗi (BD.log_gon), công tắc xem đầy đủ, nút tải cả log (để gửi người khác khi lỗi)."""
    with st.expander(tieu_de, expanded=False, key=f'khung_log_{tieu_de}'):   # có key: không tự đóng mỗi lần khung tiến độ làm mới 3 giây
        day_du = st.toggle('Log đầy đủ', key=f'log_day_du_{tieu_de}')
        log = runner.tail(5000)
        dong = (log if day_du else BD.log_gon(log)).splitlines()
        st.code('\n'.join(dong[-(400 if day_du else 80):]) or '(chưa có log)')
        st.download_button('⬇ Tải file log', data=lambda: logview.noi_dung_tai(s['log_file'], runner.tail(5000)),
                           file_name=logview.ten_tai(s['log_file'], 'doc_ban_do.txt'), mime='text/plain', on_click='ignore',
                           key=f'tai_log_{tieu_de}')


def _hang_kho(hang):
    """Chế độ kho: đọc lại danh sách trên kho, mở thư mục bản đồ trên Drive — nút chỉ biểu tượng trong hàng bộ (04/11/2026)."""
    if hang.button('', icon=':material/refresh:', key='btn_doc_lai_kho', help='↻ Đọc lại kho — đọc lại bộ, tờ và file .dgn trên kho (tự đọc lại sau 1 phút)'):
        kho_ui.doc_lai()
        st.rerun()
    try:
        url = kho_ui.link(kho_ui.logic(cfg.BAN_DO_DIR))
    except KhoLoi:
        url = None
    if url:
        hang.link_button('', url, icon=':material/folder_open:', help='Mở ban_do/ trên Drive')


def _khoi_dgn():
    tong_to = {ma: len(paths.list_ban_do(ma)) for ma in BO['bo']}
    # Không còn khối gập (04/11/2026): khối nằm trong tab "Quản lý bản đồ" của trang (hoặc đứng một mình khi chưa có bộ / tờ), dòng
    # đầu là câu tóm tắt trước là tiêu đề khối gập.
    with st.container(key='khoi_dgn'):
        st.caption(f'File bản đồ (.dgn) {"trên kho" if KHO else "của địa bàn"} — {len(BO["bo"])} bộ, {sum(tong_to.values())} tờ đã đọc'
                   + (' · ĐANG ĐỌC' if dang_doc else ''))
        # Bố cục gọn (04/11/2026, người dùng yêu cầu thiết kế lại khối): một hàng — ô chọn bộ (không nhãn, nhãn tự nói "tên · N tờ ·
        # bộ chính") + nút chỉ biểu tượng ＋ Thêm bộ, ⚙ Sửa bộ (tên/màu, bộ chính, bỏ bộ trong một hộp), chế độ kho thêm ↻ Đọc lại
        # kho + mở thư mục trên Drive (đoạn chú thích dài kèm đường dẫn đầu khối bỏ hẳn 04/11/2026). Trước: ba hàng ô / nút có
        # nhãn bị cắt ("Bộ chính: Đan H…", "Bỏ bộ Đan H…") và một câu chú thích lẻ.
        if BO['bo']:
            # 'bo_dgn' là khóa của ô chọn bộ: chỉ được gán TRƯỚC khi vẽ, nên tạo/xóa bộ ghi vào 'bo_dgn_moi' rồi áp dụng ở đây
            moi = st.session_state.pop('bo_dgn_moi', None)
            if moi in BO['bo']:
                st.session_state['bo_dgn'] = moi
            # Mục ô chọn ghi "tên · N tờ": trình duyệt gửi lại NHÃN chữ của mục đã chọn, đọc xong số tờ đổi thì nhãn cũ ("Vũ Xá · 0 tờ")
            # không khớp mục nào và ô về bộ chính (04/11/2026: tải 46 file vào Vũ Xá, đọc xong ô hiện Cẩm Lý) → lấy lại bộ vừa chọn
            # từ bo_dgn_nho (khóa thường, không phải khóa ô)
            if st.session_state.get('bo_dgn') not in BO['bo']:
                nho = st.session_state.get('bo_dgn_nho')
                st.session_state['bo_dgn'] = nho if nho in BO['bo'] else BO['chinh']
        # nút biểu tượng của hàng: CSS bỏ mũi tên ▾, cao bằng ô chọn ở app.py (.st-key-hang_bo_dgn — st.html ở đây sẽ đè toast lưu thửa)
        hang = st.container(horizontal=True, vertical_alignment='center', key='hang_bo_dgn')
        if BO['bo']:
            ma_bo = hang.selectbox('Bộ đang thao tác', list(BO['bo']), key='bo_dgn', label_visibility='collapsed', width='stretch',
                                   format_func=lambda m: f'{_ten_bo(m)} · {tong_to.get(m, 0)} tờ' + (' · bộ chính' if m == BO['chinh'] else ''))
            st.session_state['bo_dgn_nho'] = ma_bo
        else:
            ma_bo = None
            hang.info('Chưa có bộ bản đồ nào. Bấm ＋ để thêm bộ (ví dụ "Trước quy hoạch" / "Sau quy hoạch") rồi tải .dgn vào.', width='stretch')
        with hang.popover('', icon=':material/add:', help='Thêm bộ', disabled=dang_doc):
            # gợi ý theo bộ đã có: tạo xong bộ trước thì hai ô sang gợi ý bộ kế tiếp (tên + màu khác), không giữ chữ vừa dùng (T6-302)
            _theo_goc('bo_moi_ten', next((t for m, t in cfg.BAN_DO_BO_TEN.items() if m not in BO['bo']), ''))
            _theo_goc('bo_moi_mau', cfg.BAN_DO_BO_MAU[len(BO['bo']) % len(cfg.BAN_DO_BO_MAU)])
            ten_moi = st.text_input('Tên bộ (ví dụ Sau quy hoạch)', key='bo_moi_ten',
                                    help='Tên thư mục tự đặt theo tên, bỏ dấu: "Sau quy hoạch" → sau_quy_hoach')
            mau_moi = st.color_picker('Màu viền khi là bộ phụ', key='bo_moi_mau')
            if st.button('Tạo bộ', type='primary', key='btn_tao_bo'):
                try:
                    ma_moi, _ = BD.tao_bo(ten_moi, mau_moi)
                    st.session_state['bo_dgn_moi'] = ma_moi
                    for k in ('_goc_bo_moi_ten', '_goc_bo_moi_mau'):   # lượt sau hai ô nhận gợi ý mới, kể cả khi vừa gõ tên riêng
                        st.session_state.pop(k, None)
                    st.rerun()
                except (ValueError, KhoLoi) as e:
                    st.error(thong_bao.cau_loi(e))
        if ma_bo:
            with hang.popover('', icon=':material/settings:', help=f'Sửa bộ "{_ten_bo(ma_bo)}": tên, màu viền, bộ chính, bỏ bộ',
                              disabled=dang_doc):
                _theo_goc(f'ten_bo_{ma_bo}', _ten_bo(ma_bo))                     # tên / màu đổi ở tab / máy khác → ô theo, nút Lưu khóa
                _theo_goc(f'mau_bo_{ma_bo}', BO['bo'][ma_bo]['mau'])
                ct1, ct2 = st.columns([4, 1], vertical_alignment='bottom')
                ten_sua = ct1.text_input('Tên hiển thị của bộ', key=f'ten_bo_{ma_bo}')
                mau_sua = ct2.color_picker('Màu viền', key=f'mau_bo_{ma_bo}')
                if st.button('Lưu tên/màu', key=f'btn_doi_bo_{ma_bo}', disabled=(ten_sua == _ten_bo(ma_bo) and mau_sua == BO['bo'][ma_bo]['mau'])):
                    try:
                        BD.doi_bo(ma_bo, ten_sua, mau_sua)
                        st.rerun()
                    except KhoLoi as e:
                        st.error(thong_bao.cau_loi(e))
                st.divider()
                _theo_goc('chon_bo_chinh', BO['chinh'], lua_chon=list(BO['bo']))     # bộ chính đổi (tab / máy khác, tạo bộ) → radio theo
                bc = st.radio('Chọn bộ chính', list(BO['bo']), format_func=_ten_bo, key='chon_bo_chinh')
                if bc != BO['chinh'] and st.button('Đặt làm bộ chính', type="primary", key='btn_bo_chinh'):
                    try:
                        BD.dat_bo_chinh(bc)
                        st.session_state.pop('thua_truoc', None)
                        st.rerun()
                    except KhoLoi as e:
                        st.error(thong_bao.cau_loi(e))
                st.divider()
                if KHO:
                    st.caption('Xóa bộ trên kho: nhờ quản trị (Drive).')
                elif ma_bo == BO['chinh'] and len(BO['bo']) > 1:
                    st.caption('Bộ chính không bỏ được khi còn bộ khác: đổi bộ chính trước.')
                else:
                    st.caption(f'Bỏ bộ: dời **toàn bộ** file .dgn của bộ sang `dau_vao/ban_do/_cu_<giờ>/` (không xóa — chép về '
                               f'`dau_vao/ban_do/<bộ>/` là dùng lại) và bỏ {tong_to.get(ma_bo, 0)} tờ đã đọc (đọc lại được từ .dgn).'
                               + (' CAP_NHAT_THUA.xlsx (theo địa bàn) giữ nguyên.' if ma_bo == BO['chinh'] else ''))
                    if st.button('Bỏ bộ, dời .dgn sang _cu_', key=f'btn_xoa_bo_{ma_bo}'):
                        try:
                            cfg_moi = BD.xoa_bo(ma_bo)
                            _nap_to.clear()
                            st.session_state['bo_dgn_moi'] = cfg_moi['chinh']
                            st.session_state.pop('thua_truoc', None)
                            st.rerun()
                        except ValueError as e:
                            st.error(thong_bao.cau_loi(e))
        # Nút ? (giải thích bộ bản đồ, đường dẫn file) bỏ 04/11/2026 theo yêu cầu người dùng — giải thích ở Hướng dẫn / docs.
        if KHO:
            _hang_kho(hang)
        if not ma_bo:
            return

        tm = cfg.thu_muc_bo_ban_do(ma_bo)
        if KHO:                                  # nguồn / số thửa / lỗi / lúc đọc lấy từ thuộc tính tờ trên kho, không tải tờ
            ds, khong_ro = BD.danh_sach_dgn_kho(kho_ui.dgn_kho(ma_bo), kho_ui.to_cua_bo(ma_bo))
        else:
            ds, khong_ro = _ds_dgn(str(tm['DGN']), str(tm['JSON']), _khoa_ds(ma_bo), runner.finished_count())
        can_doc = [f['ten'] for f in ds if f['trang_thai'] in CAN_DOC]

        # --- tải lên: chọn file là đọc ngay vào bộ đang thao tác
        c1, c2 = st.columns([3, 1], vertical_alignment='bottom')
        if not DOC_DUOC:
            st.info(f'{LY_DO_KHONG_DOC}. Tờ đã đọc vẫn xem và cập nhật được; tải .dgn lên thì chỉ lưu file, đọc ở máy Windows.')
        # nhãn ngắn, phần giải thích ở dấu ? (04/11/2026, bố cục gọn). Key đổi sau mỗi lần dùng (_bat_dau_doc) để ô trống lại: trước
        # 04/11/2026 danh sách file vừa tải còn nằm trong ô, đổi bộ thì nhãn ghi bộ mới cạnh file của bộ cũ
        c1.file_uploader(f'Tải file .dgn {"lên kho " if KHO else ""}vào bộ "{_ten_bo(ma_bo)}"', type=['dgn'],
                         help=((f'Chọn là đọc ngay{" trên máy này" if KHO else ""}; cùng tên thì thay file cũ và đọc lại.') if DOC_DUOC
                               else 'Máy này chỉ lưu file, không đọc; cùng tên thì thay file cũ.'),
                         accept_multiple_files=True, key=_khoa_up(), on_change=lambda: st.session_state.update(doc_cho=True), disabled=dang_doc)
        if st.session_state.pop('so_to_xoa', False):    # lần đọc trước đã dùng số tờ: xóa ô TRƯỚC khi vẽ (docs/bao-tri.md mục 4)
            st.session_state['so_to_nhap'] = ''
        c2.text_input('Số tờ (tùy chọn)', key='so_to_nhap', disabled=dang_doc,
                      help='Bỏ trống = số đầu tiên trong tên file (dc85-4.dgn → 85). Chỉ dùng khi tải lên đúng 1 file, hoặc chọn đúng 1 dòng '
                           'ở bảng file rồi bấm "Đọc lại 1 file đã chọn thành tờ N" (tờ thật khác số trong tên file); file đã đọc ra '
                           'nhiều tờ (file tổng) không nhận số tờ. Ô tự xóa sau lần đọc đã dùng nó.')
        if st.session_state.pop('doc_cho', False) and _bat_dau_doc():
            st.rerun()
        loi_doc = st.session_state.pop('loi_doc', None)
        if loi_doc:
            st.error(loi_doc)
        if tin_doc := st.session_state.pop('tin_doc', None):     # máy không đọc được .dgn: đã lưu file, chưa đọc
            st.info(tin_doc)

        # --- đang đọc: lần này đọc gì, dải pha + câu đang làm gì, tự làm mới; hoặc kết quả lần đọc vừa xong
        viec_bo, viec_file = BD.viec_doc(status['argv']) if status['label'] == NHAN_DOC else (None, None)
        if doc_runner:            # lần đọc ngầm (dang_doc) không có log trong runner — đã báo ở trên
            st.markdown(f'**Đang đọc bộ "{_ten_bo(viec_bo or ma_bo)}"**: '
                        + (f'{len(viec_file)} file — {", ".join(viec_file[:8])}{" …" if len(viec_file) > 8 else ""}' if viec_file
                           else 'mọi file của bộ'))
            with st.popover('⏹ Dừng'):                  # nhãn và hộp xác nhận chung với trang Chạy bước (T6-102, rà soát RV-3 của C4)
                st.warning('Dừng đọc; các tờ đã đọc xong vẫn được đẩy lên kho, tờ đang đọc dở phải đọc lại.' if KHO
                           else 'Dừng hẳn lần đọc (kể cả MicroStation ngầm); các tờ đã đọc xong vẫn giữ, tờ đang đọc dở phải đọc lại.')
                if st.button('Xác nhận dừng', type='primary', key='btn_huy'):
                    _huy_doc()
                    st.rerun()

            @st.fragment(run_every='3s')
            def _theo_doi():
                s = runner.status()
                if not s['running']:
                    st.rerun()
                tt = BD.trang_thai_doc(runner.tail(400), kho=KHO)
                st.caption(tt['dai_pha'])
                if tt['ti_le'] is None:                  # pha không đếm được: chỉ câu, không để thanh đứng 0 % hay đầy 100 %
                    st.info(f'{tt["cau"]} ({s["elapsed"]})', icon='⏳')
                else:
                    st.progress(tt['ti_le'], text=f'{tt["cau"]} ({s["elapsed"]})')
                _khung_log('Log', s)

            _theo_doi()
        elif ngam:
            st.warning('Đang có lần đọc bản đồ ngầm (mở bằng xuat_ban_do_ngam.bat) — nút Đọc / Bỏ / tải .dgn khóa tới khi xong. Tiến '
                       'độ hiện ở cửa sổ đen của lần đọc đó; cần dừng thì báo quản trị.')
        elif status['label'] == NHAN_DOC:
            kq = BD.ket_qua_doc(runner.tail(5000))
            cau, muc = BD.tom_tat_ket_qua(kq, status['returncode'], kho=KHO)
            getattr(st, muc)(f'Bộ "{_ten_bo(viec_bo or ma_bo)}" — {cau} · {status["elapsed"]}')   # ô chọn có thể đang ở bộ khác
            st.session_state['doc_xong_da_xem'] = runner.finished_count()     # thanh bên thôi nhắc "Đọc bản đồ xong"
            for l in kq['loi'][:20]:
                st.markdown(f'- **{l["ten"]}**: {l["ly_do"]}' + (f' — *cách xử lý:* {l["goi_y"]}' if l['goi_y'] else ''))
            if len(kq['loi']) > 20:
                st.caption(f'… và {len(kq["loi"]) - 20} lỗi nữa (xem log).')
            if KHO and kq['xung_dot']:
                st.warning(f'Lưu lên kho: {kq["luu_kho"]} — xem log để biết file nào.')
            if len(kq['to']) > 1:
                # tăng dần theo số tờ (log ghi theo thứ tự đọc xong); cột Tờ là số để bấm tiêu đề cột cũng sắp 2 < 10 (04/11/2026)
                so = all(t['to'].isdigit() for t in kq['to'])
                with st.expander(f'Chi tiết {len(kq["to"])} tờ', expanded=False):
                    st.dataframe(pd.DataFrame([{'Tờ': int(t['to']) if so else t['to'], 'File': t['file'], 'Thửa': t['so_thua'],
                                                'Có số thửa': t['co_so'], 'Tờ ghi': t.get('tong_ghi'), 'Cảnh báo': t['canh_bao'],
                                                'Lỗi': t['loi']}
                                               for t in sorted(kq['to'], key=lambda t: (not t['to'].isdigit(),
                                                                                       int(t['to']) if t['to'].isdigit() else 0, t['to']))]),
                                 hide_index=True, width='stretch',
                                 column_config={'Tờ': st.column_config.NumberColumn(format='%d') if so else None,
                                                'Tờ ghi': st.column_config.NumberColumn(
                                                    format='%d', help='"Tổng số thửa" ghi dưới khung tờ — đối chiếu với cột Có số thửa')})
            _khung_log('Log lần đọc vừa rồi', status)

        # --- bảng file: chọn dòng rồi Đọc lại / Xóa
        if ds:
            dang_doc_bo = dang_doc and viec_bo == ma_bo
            bang = pd.DataFrame([{
                'File': f['ten'],
                'Trạng thái': 'Đang đọc…' if dang_doc_bo and (viec_file is None or f['ten'] in viec_file) else f['trang_thai'],
                'Tờ': ', '.join(f['to']) if len(f['to']) <= 8 else f'{len(f["to"])} tờ: ' + ', '.join(f['to'][:6]) + ' …',
                'Thửa': f['so_thua'] or None, 'Đọc lúc': f['doc_luc'].replace('T', ' ')[:16] if f['doc_luc'] else '',
                'Dung lượng': _kb(f['kich_thuoc']), 'File sửa lúc': f['sua_luc'].strftime('%Y-%m-%d %H:%M'),
                'Lỗi': '; '.join(f['loi'])[:200],
            } for f in ds])
            sel = st.dataframe(bang, width='stretch', hide_index=True, height=min(420, 38 + 35 * len(bang)),
                               on_select='rerun', selection_mode='multi-row', key=f'bang_dgn_{ma_bo}',
                               column_config={'Thửa': st.column_config.NumberColumn(format='%d')})
            chon_f = [ds[i]['ten'] for i in (sel.get('selection') or {}).get('rows', [])]
            # Hàng nút vừa chữ (04/11/2026, bố cục gọn; trước bốn cột chia đều): nút chính là Đọc … file cần đọc
            hang_nut = st.container(horizontal=True, vertical_alignment='center', key='hang_nut_dgn')
            b1 = b2 = b4 = hang_nut
            if b1.button(f'Đọc {len(can_doc)} file cần đọc', key='btn_doc_can', disabled=dang_doc or not can_doc or not DOC_DUOC,
                         type='primary', icon=':material/play_arrow:', help='Chưa đọc, cần đọc lại (file mới hơn lần đọc) hoặc lỗi'):
                loi = _chay_doc(ma_bo, ['--dgn', *[_dgn_doi_so(tm, n) for n in can_doc], '--ghi-de', '--doc-lai'], can_doc)
                if loi:
                    st.error(loi)
                else:
                    st.rerun()
            # chọn đúng 1 file thì ô "Số tờ (tùy chọn)" áp cho lần đọc lại này (người dùng chốt 29/10/2026, rà soát T10-109): sửa tờ nhận
            # sai số (tên file không chứa đúng số tờ) ngay trên bảng, không phải tải lại file. Nhãn nút ghi số tờ sẽ áp; file đã đọc ra
            # nhiều tờ (file tổng) không nhận — --to tắt tách khung tờ, cả file thành một tờ (rà soát RV-2 của C4)
            so_to_tay = (st.session_state.get('so_to_nhap') or '').strip() if len(chon_f) == 1 else ''
            if so_to_tay and len(next(f for f in ds if f['ten'] == chon_f[0])['to']) > 1:
                so_to_tay = ''
            if b2.button(f'Đọc lại 1 file đã chọn thành tờ {so_to_tay}' if so_to_tay else f'Đọc lại {len(chon_f)} file đã chọn',
                         key='btn_doc_chon', disabled=dang_doc or not chon_f or not DOC_DUOC,
                         help='Chọn đúng 1 file: dùng cả ô "Số tờ (tùy chọn)" ở trên nếu đã gõ (trừ file tổng nhiều tờ)'):
                loi = _chay_doc(ma_bo, ['--dgn', *[_dgn_doi_so(tm, n) for n in chon_f], '--ghi-de', '--doc-lai']
                                + (['--to', so_to_tay] if so_to_tay else []), chon_f)
                if loi:
                    st.error(loi)
                else:
                    st.session_state['so_to_xoa'] = bool(so_to_tay)
                    st.rerun()
            # Nút "Bỏ N file đã chọn" (dời .dgn sang _cu_, BD.xoa_dgn) bỏ 04/11/2026 theo yêu cầu người dùng; bỏ cả bộ vẫn ở nút ⚙.
            if b4.button('Đọc lại tất cả', key='btn_doc_tat_ca', disabled=dang_doc or not DOC_DUOC, help='Đọc lại mọi file của bộ qua MicroStation, ghi đè tờ đã có'):
                loi = _chay_doc(ma_bo, ['--ghi-de', '--doc-lai'], [f['ten'] for f in ds])
                if loi:
                    st.error(loi)
                else:
                    st.rerun()
        else:
            st.info(f'Bộ "{_ten_bo(ma_bo)}" chưa có file .dgn nào trên kho. Tải lên ở trên.' if KHO
                    else f'Bộ "{_ten_bo(ma_bo)}" chưa có file .dgn nào. Tải lên ở trên hoặc chép vào {paths.rel(tm["DGN"])}.')

        # --- tờ có JSON nhưng file nguồn không còn
        if khong_ro:
            ly_do = ('file .dgn đã đổi tên / không còn trên kho, hoặc tờ đưa lên kho khi chưa ghi nguồn — đọc lại file .dgn của tờ để cập nhật'
                     if KHO else 'file .dgn đã bị xóa/đổi tên')
            st.markdown(f'**{len(khong_ro)} tờ không rõ nguồn** ({ly_do}, tờ vẫn hiện trên bản đồ): '
                        + ', '.join(f'{t["to"]} ({t["nguon"] or "?"})' for t in khong_ro[:20]) + (' …' if len(khong_ro) > 20 else ''))
            if not KHO:
                with st.popover(f'Xóa {len(khong_ro)} tờ không rõ nguồn', disabled=dang_doc):
                    st.markdown('Xóa JSON + dữ liệu thô của các tờ này. Không hoàn tác được.')
                    if st.button('Xóa hẳn', type='primary', key='btn_xoa_kr'):
                        for t in khong_ro:
                            BD.xoa_to(t['to'], ma_bo=ma_bo)
                        _nap_to.clear()
                        st.rerun()


# ---------------------------------------------------------------- 2. Chọn tờ + nạp hai bộ + kết quả Bước 1 + cập nhật từ bản đồ (chỉ tờ đang mở)
# Đổi địa bàn (thanh bên, hay tab khác): bỏ tờ / thửa đang mở, thửa tô đỏ, chọn ở Cần quy chủ và cảnh báo lưu của địa bàn cũ — mỗi địa
# bàn đánh số tờ từ 1 nên cùng mã tờ-thửa ở địa bàn mới là thửa khác mà người dùng chưa chọn (rà soát T5-102). Các khóa ô (to_hien, qc_*)
# bỏ ở đây, trước khi vẽ ô.
if st.session_state.get('ban_do_cua') != cfg.DIA_BAN:
    if 'ban_do_cua' in st.session_state:
        for k in [k for k in st.session_state if k in ('thua_truoc', 'thua_doi', 'tim_thua', 'to_hien', 'to_truoc', 'to_doi', 'qc_to',
                                                        'qc_thua', 'qc_chon_truoc') or str(k).startswith('cn_xung_dot_')]:
            del st.session_state[k]
    st.session_state['ban_do_cua'] = cfg.DIA_BAN
chinh = BO['chinh']
phu_list = [m for m in BO['bo'] if m != chinh]
to_theo_bo = {m: paths.list_ban_do(m) for m in BO['bo']}
to_list = paths.sap_xep_to({t for ds_ in to_theo_bo.values() for t in ds_})
if not BO['bo'] or not to_list:
    _khoi_dgn()
if not BO['bo']:              # khối .dgn ở trên đã nói "Chưa có bộ bản đồ nào. Thêm bộ…" — không lặp câu thứ hai (rà soát T6-110)
    st.stop()
if not to_list:
    st.warning('Chưa có tờ nào trên kho. Tải file .dgn lên ở trên (đọc cần MicroStation trên máy này).' if KHO
               else f'Chưa có tờ nào được đọc. Tải file .dgn ở trên, hoặc chép vào {paths.rel(cfg.thu_muc_bo_ban_do(chinh)["DGN"])} '
                    'rồi bấm "Đọc … file cần đọc" ở khối trên.')
    st.stop()

# Hai tab của trang (04/11/2026, người dùng yêu cầu): Bản đồ (bản đồ + cột Cần quy chủ / thẻ thửa) và Quản lý bản đồ (bộ bản đồ, tải
# và đọc file .dgn — trước là khối gập cuối trang, lên đầu trang khi đang đọc). Khối quản lý vẽ trước bản đồ (thứ tự tab trên màn hình
# theo st.tabs, không theo thứ tự vẽ) nên lỗi đọc bảng cập nhật / Bước 1 dừng trang (st.stop) vẫn còn tab quản lý. Key giữ tab đang
# xem qua các lượt vẽ lại (tự lưu thửa, đổi bộ…).
tab_bd, tab_ql = st.tabs([':material/map: Bản đồ', ':material/folder_open: Quản lý bản đồ'], key='trang_ban_do_tab')
with tab_ql:
    _khoi_dgn()
if dang_doc:
    tab_bd.info('Đang đọc bản đồ — tiến độ và nút dừng ở tab **Quản lý bản đồ**.', icon=':material/hourglass_top:')

# Đọc từng PHAN_LOAI_DAT (nặng: sổ cả xã hàng chục nghìn thửa, trên kho là Google Sheet xuất xlsx) nhớ theo file + phiên bản, tách
# khỏi bước gộp theo TDP đang chọn (nhẹ, không đọc file): đổi TDP ở thanh bên không tải / đọc lại file nào (trước 29/10/2026 khóa gồm
# cả TDP chọn và đổi TDP còn xóa toàn bộ st.cache_data).
@st.cache_data(ttl=600, max_entries=40, show_spinner='Đang đọc kết quả Bước 1…')
def _gd1(path_str, mtime):
    return BD.nap_gd1(path_str)


@st.cache_data(ttl=600, max_entries=40, show_spinner='Đang đọc kết quả Bước 1 trên kho…')
def _gd1_kho(file_id, phien_ban, kieu):
    """PHAN_LOAI_DAT trên kho vào bộ nhớ, khóa ID + phiên bản Drive (phiên bản đổi thì đọc lại)."""
    return BD.nap_gd1(io.BytesIO(kho_ui.doc_bang(file_id, kieu)))


@st.cache_data(ttl=600, max_entries=4, show_spinner=False)
def _nap_gd1(cac, tdp_chon):
    """cac: tuple((tdp, đường dẫn, mtime), …) — mtime chỉ để đổi khóa cache khi file đổi."""
    return BD.gop_gd1_theo_tdp([(tdp, _gd1(p, m)) for tdp, p, m in cac], tdp_chon)


@st.cache_data(ttl=600, max_entries=4, show_spinner=False)
def _nap_gd1_kho(cac, tdp_chon):
    """cac: tuple((tdp, ID, phiên bản, kiểu), …) — gộp các PHAN_LOAI_DAT trên kho (_gd1_kho) theo TDP đang chọn."""
    return BD.gop_gd1_theo_tdp([(tdp, _gd1_kho(fid, pb, kieu)) for tdp, fid, pb, kieu in cac], tdp_chon)


@st.cache_data(ttl=600, show_spinner=False)
def _nap_nhat_ky(path_str, mtime):
    """Nhật ký quy chủ (chế độ máy) → giá trị mới nhất theo thửa (quy_chu.moi_nhat, mọi TDP); mtime chỉ để đổi khóa cache."""
    return QC.moi_nhat(QC.doc_nhat_ky(path_str))


if KHO:                                 # bảng cập nhật là Google Sheet dùng chung trên kho
    from kho.kho import Kho as _Kho

    @st.cache_resource(ttl=1800, show_spinner='Đang kết nối kho Drive…')
    def _ket_noi_kho_theo(lop_kho, moc):
        """lop_kho = id lớp Kho đang nạp: F5 sau khi sửa scripts/kho (core/nap_lai nạp lại) thì kết nối mới — đối tượng của lớp cũ
        không pickle được trong st.cache_data (_tep_cap_nhat). moc = mốc đăng nhập (kho_ui.moc_dang_nhap): đăng xuất / đổi Gmail /
        đăng nhập lại → kết nối mới."""
        return BD.ket_noi_kho()

    def _ket_noi_kho():
        return _ket_noi_kho_theo(id(_Kho), kho_ui.moc_dang_nhap())

    @st.cache_data(ttl=20, show_spinner=False)
    def _tep_cap_nhat(dia_ban):
        return _ket_noi_kho()[0].thong_tin(BD.cap_nhat_tren_kho(dia_ban))

    @st.cache_data(ttl=600, show_spinner='Đang đọc bảng cập nhật trên kho…')
    def _nap_cap_nhat_kho(file_id, phien_ban):
        return BD.nap_cap_nhat_kho(_ket_noi_kho()[1], file_id)


# Bước 1 theo tổ dân phố (profile ở thanh bên): mỗi TDP lấy đợt mới nhất có Bước 1; "(cả xã)" gộp mọi TDP. Đợt chưa gắn TDP (tdp '')
# gộp chung, luôn coi là trong phạm vi.
tdp_chon = paths.tdp_loc()        # thôn không có phiên Bước 1 riêng (Cẩm Lý: Bước 1 cả xã, thôn chỉ là đơn vị OCR) → cả xã
dot_theo_tdp = {tdp: ds[0] for tdp, ds in paths.list_tdp(ca_chua_gan=True).items()}   # đợt Bước 1 chạy gần nhất của mỗi TDP
dot_list = list(dot_theo_tdp.values())
# Hai bên (04/11/2026, người dùng yêu cầu): trái bản đồ, phải cột thông tin — ô Tờ + So với bộ ở đầu cột phải (trước là hàng riêng
# trên bản đồ), rồi Cần quy chủ, thẻ thửa. Cột phải rộng 3/10 nên ô Tờ cả cột: nhãn tờ không cắt ở 1366 px (T6-109). Lỗi đọc tờ / bảng
# hiện ở đầu cột bản đồ. Dòng "TDP … · phiên …" và câu số liệu tờ bỏ 03/11/2026 — TDP đang lọc ở thanh bên, số thửa ở chú giải bản đồ.
c_map, c_cot = tab_bd.columns([7, 3], gap='small')
# Cột phải cao bằng khung bản đồ (560 px, st_folium bên dưới) và tự cuộn bên trong: bản đồ và thông tin luôn cùng trong tầm mắt, không
# phải cuộn cả trang (04/11/2026). Key cot_phai: toàn màn hình (datFull trong JS bản đồ) bỏ chiều cao 560 px này để cột cao hết màn hình.
c_the = c_cot.container(height=560, border=False, key='cot_phai')
h2, h3 = c_the.columns([3, 2]) if phu_list else (c_the, c_the)    # Tờ + So với bộ một hàng (04/11/2026)
if st.session_state.get('to_doi') in to_list:                   # ô "Tờ" trên bản đồ gửi lên ở lượt trước (xem sau st_folium)
    st.session_state['to_hien'] = st.session_state.pop('to_doi')
if 'to_hien' not in st.session_state or st.session_state['to_hien'] not in to_list:
    # nhãn tờ đổi (đọc thêm bộ, đổi TDP) thì trình duyệt gửi nhãn cũ không khớp — giữ tờ đang xem (to_truoc), như ô chọn bộ
    st.session_state['to_hien'] = st.session_state['to_truoc'] if st.session_state.get('to_truoc') in to_list else to_list[0]


gd1 = {}
if dot_list and KHO:
    cac = tuple((tdp, t.id, t.phien_ban, t.kieu) for tdp, m in dot_theo_tdp.items() if (t := kho_ui.tep_phan_loai(m)))
    try:
        gd1 = _nap_gd1_kho(cac, tdp_chon)
    except KhoLoi as e:
        c_map.error(f'Không đọc được kết quả Bước 1 trên kho: {thong_bao.cau_loi(e)}')
elif dot_list:
    # khóa nhớ = mtime, trừ khi file vừa do luồng quy chủ ghi (quy_chu.moc_doc): trang đã phủ nhật ký, khỏi đọc lại cả file phân loại
    cac = tuple((tdp, str(BD.duong_dan_gd1(m)), QC.moc_doc(BD.duong_dan_gd1(m), BD.duong_dan_gd1(m).stat().st_mtime))
                for tdp, m in dot_theo_tdp.items())
    gd1 = _nap_gd1(cac, tdp_chon)
so_thua_to = Counter(str(r.get('Số tờ bản đồ', '')) for r in gd1.values() if not BD.ngoai_pham_vi(r, tdp_chon)) if tdp_chon else {}


def _nhan_to(t):
    """Nhãn tờ ghi tờ có ở bộ nào, gọn để ô Tờ không cắt chữ ở 1366 px: có ở mọi bộ → "107 (cả 2 bộ)", thiếu ở bộ nào → "25 (chỉ Sau
    quy hoạch)", địa bàn một bộ → "25" (rà soát T6-109; trước 29/10/2026 luôn liệt kê tên mọi bộ: "107 (Trước quy hoạch, Sau quy hoạch)"
    bị cắt). Đang lọc TDP thì thêm số thửa của TDP."""
    co = [m for m in BO['bo'] if t in to_theo_bo[m]]
    bo = '' if len(BO['bo']) < 2 else f' (cả {len(co)} bộ)' if len(co) == len(BO['bo']) else f' (chỉ {", ".join(_ten_bo(m) for m in co)})'
    return f'{t}{bo}' + (f' · {so_thua_to.get(str(t), 0)} thửa {tdp_chon}' if tdp_chon else '')


so_to = h2.selectbox('Tờ bản đồ', to_list, key='to_hien', format_func=_nhan_to)
if st.session_state.get('to_truoc') != so_to:            # đổi tờ → bỏ thửa đang chọn của tờ cũ
    st.session_state['to_truoc'] = so_to
    st.session_state.pop('thua_truoc', None)
if 'thua_doi' in st.session_state:                       # bấm dòng ở tab "Cần quy chủ" → mở thửa đó (sau bước bỏ thửa cũ ở trên)
    st.session_state['thua_truoc'] = st.session_state.pop('thua_doi')
if phu_list:
    # Có từ hai bộ: ô chọn bộ so sánh, mục đầu "Không so sánh" (04/11/2026, người dùng yêu cầu — chỉ bộ chính trên bản đồ và thẻ thửa;
    # trước chỉ có ô khi từ ba bộ, hai bộ thì luôn so). Mặc định bộ phụ đầu như trước; lựa chọn nhớ ở bo_phu_nho (khóa thường) để
    # sang trang khác rồi quay lại không về mặc định.
    lua_phu = ['', *phu_list]
    if st.session_state.get('bo_phu') not in lua_phu:
        nho = st.session_state.get('bo_phu_nho')
        st.session_state['bo_phu'] = nho if nho in lua_phu else phu_list[0]
    bo_phu = h3.selectbox('So với bộ', lua_phu, key='bo_phu', format_func=lambda m: _ten_bo(m) if m else 'Không so sánh')
    st.session_state['bo_phu_nho'] = bo_phu
    bo_phu = bo_phu or None
else:
    bo_phu = None
    h3.caption(f'Bộ chính: **{_ten_bo(chinh)}** · chưa có bộ thứ hai')

if KHO:
    try:
        t_cn = _tep_cap_nhat(cfg.DIA_BAN)
        cn_mtime = t_cn.phien_ban if t_cn else 0
        cap_nhat = _nap_cap_nhat_kho(t_cn.id, cn_mtime) if t_cn else {}
    except KhoLoi as e:
        c_map.error(f'Không đọc được bảng cập nhật trên kho: {thong_bao.cau_loi(e)}')
        st.stop()
    # Thửa tab này vừa tự lưu đè lên bảng đã nạp tới khi phiên bản bảng trên kho đổi (hết 20 s nhớ _tep_cap_nhat thì đọc lại cả bảng):
    # khỏi đọc lại cả bảng sau mỗi ô — rà soát T7-201, trước 29/10/2026 mỗi ô 3 đọc Sheets, nhập nhanh chạm hạn mức 60 đọc/phút/người
    vua_luu = st.session_state.get('cn_vua_luu')
    if t_cn and vua_luu and vua_luu[0] == (t_cn.id, cn_mtime):
        cap_nhat = {**cap_nhat, **vua_luu[1]}
else:
    # Chế độ máy (05/11/2026, người dùng chốt): quy chủ ghi thẳng file phân loại Bước 1, nhật ký ban_do/nhat_ky_quy_chu.xlsx
    # (scripts/quy_chu.py). Giá trị mới nhất trong nhật ký phủ lên Bước 1 — trang thấy ngay ô vừa sửa dù luồng nền chưa ghi xong file.
    p_nk = cfg.BAN_DO_NHAT_KY
    try:
        moi_nk = _nap_nhat_ky(str(p_nk), p_nk.stat().st_mtime_ns if p_nk.exists() else 0)
    except (OSError, ValueError) as e:       # file nhật ký hỏng / sửa tay mất sheet (quy_chu báo ValueError nêu tên file)
        c_map.error(f'Không đọc được nhật ký quy chủ {paths.rel(p_nk)}: {thong_bao.cau_loi(e)}')
        st.stop()
    gd1 = BD.phu_nhat_ky(gd1, moi_nk)
    cap_nhat = BD.cap_nhat_tu_nhat_ky(moi_nk)

tj = _tj(so_to, chinh) if so_to in to_theo_bo[chinh] else {'to': int(so_to) if str(so_to).isdigit() else so_to, 'thua': [], 'loi': ''}
if tj.get('loi'):
    c_map.error(f'Tờ {so_to} ({_ten_bo(chinh)}): {tj["loi"]}')
thua = BD.ghep(tj, gd1, cap_nhat, tdp_chon)
thua_phu = []
if bo_phu and so_to in to_theo_bo[bo_phu]:
    tj_phu = _tj(so_to, bo_phu)
    if tj_phu.get('loi'):
        c_map.error(f'Tờ {so_to} ({_ten_bo(bo_phu)}): {tj_phu["loi"]}')
    thua_phu = BD.ghep(tj_phu, {}, {})
    BD.ghep_hai_bo(thua, thua_phu)                 # gắn 'doi_ung' vào thửa bộ chính (ô thông tin thửa, viền "khác" trên bản đồ)
# ---------------------------------------------------------------- 3. Bản đồ (trái) + thông tin thửa và ô cập nhật (phải)
def _tim_cho_to(so_to):
    """Số thửa cần tô đỏ khi mở bản đồ (chọn ở Cần quy chủ): chỉ áp cho đúng tờ đã chọn, tờ khác không bị tìm nhầm."""
    t = st.session_state.get('tim_thua')
    return t.get('thua', '') if isinstance(t, dict) and str(t.get('to')) == str(so_to) else ''


p_truoc = st.session_state.get('thua_truoc') or {}
khung = BD.khung_bao_wgs84(thua) or BD.khung_bao_wgs84(thua_phu)
tam = [(khung[0][0] + khung[1][0]) / 2, (khung[0][1] + khung[1][1]) / 2] if khung else [21.27, 106.1]
bo_js = {'chinh': {'ma': chinh, 'ten': _ten_bo(chinh), 'mau': BO['bo'][chinh]['mau']},
         'phu': {'ma': bo_phu, 'ten': _ten_bo(bo_phu), 'mau': BO['bo'][bo_phu]['mau']} if thua_phu else None}
with c_map:
    m = folium.Map(location=tam, zoom_start=17, tiles=None, control_scale=False, max_zoom=22, attributionControl=False)
    m._id = 'bando'                                      # id cố định: HTML không đổi giữa các lượt → st_folium không vẽ lại iframe khi bấm thửa
    tt = BanDoTuongTac(BD.geojson(thua, chinh), BD.geojson(thua_phu, bo_phu or ''), bo_js, so_to, khung, tam,
                       to_ds=[(t, _nhan_to(t)) for t in to_list], tim=_tim_cho_to(so_to))
    tt._id = 'tt'
    m.add_child(tt)
    # Cao 560 px: ở 1366×768 khung bắt đầu khoảng y=202 nên 720 px (trước 29/10/2026) để đáy — thước tỉ lệ, nút ? — khuất dưới nếp gấp
    # (rà soát T6-109); xem lớn hơn: toàn màn hình (F). Key gồm địa bàn: đổi địa bàn là khung mới, không trả lại cú bấm của địa bàn cũ (T5-102)
    out = st_folium(m, height=560, use_container_width=True, returned_objects=['last_active_drawing'],
                    key=f'map_{cfg.DIA_BAN}_{chinh}_{bo_phu}_{so_to}')

# ô "Tờ" trên bản đồ (dùng khi toàn màn hình) gửi {doi_to} qua last_active_drawing → đổi selectbox tờ và vẽ lại
doi_to = str(((out or {}).get('last_active_drawing') or {}).get('properties', {}).get('doi_to') or '')
if doi_to and doi_to != str(so_to) and doi_to in to_list:       # không gán thẳng to_hien: selectbox đã vẽ trong lượt này
    st.session_state['to_doi'] = doi_to
    st.rerun()

# thửa đang chọn: bấm mới nhất, nếu không thì thửa lần trước (sau khi lưu, trang vẽ lại nhưng vẫn giữ); lấy giá trị mới từ danh sách đã ghép.
# Bấm thửa bộ phụ đã ghép được → chuyển sang thửa bộ chính tương ứng; chưa ghép được → thẻ "chỉ có ở bộ phụ".
chon = (out or {}).get('last_active_drawing') or {}
p = chon.get('properties') or p_truoc
if p and str(p.get('to')) != str(so_to):
    p = {}
p_phu_rieng = None
if p:
    st.session_state['thua_truoc'] = p
    if p.get('bo') and p['bo'] != chinh:
        du = p.get('doi_ung')
        moi = next((t for t in thua if t.get('doi_ung') and t['doi_ung']['so_thua'] == p.get('so_thua') and t['so_thua'] == du.get('so_thua')), None) if du else None
        if moi:
            p = BD.geojson([moi], chinh)['features'][0]['properties']
        else:
            p_phu_rieng = next((t for t in thua_phu if (t['so_thua'] is not None and t['so_thua'] == p.get('so_thua')) or
                                (t['so_thua'] is None and t['tam'][0] == p.get('tam_lon'))), None)
            p = {}
    else:
        moi = next((t for t in thua if (t['ma_to_thua'] and t['ma_to_thua'] == p.get('ma_to_thua')) or
                    (not t['ma_to_thua'] and t['tam'][0] == p.get('tam_lon'))), None)
        if moi and moi.get('wgs84'):
            p = BD.geojson([moi], chinh)['features'][0]['properties']
        elif 'so_thua' not in p:                 # chỉ có {'to','ma_to_thua'} mà không khớp thửa nào trên tờ → không có thẻ
            p = {}


def _dong(nhan, gia_tri):
    v = '' if gia_tri is None else _esc(str(gia_tri).strip())     # dữ liệu (chủ, địa chỉ…) không thành thẻ HTML — T6-304
    return f'<div class="tt-dong"><span>{nhan}</span><b>{v or "—"}</b></div>'


def _m2(v):
    return f'{v} m²' if v not in (None, '') else ''


def _dt_gop(*cap):
    """Diện tích nhãn (ghi trên bản vẽ) trùng diện tích tính ở mọi bộ → một dòng "Diện tích"; khác → hai dòng."""
    return all(a not in (None, '') and a == b for a, b in cap)


def _bang_dgn(p):
    """Khối bản đồ: hai cột (bộ phụ | bộ chính) khi tờ có bộ phụ, ô khác nhau nền vàng; một cột khi không."""
    m2 = _m2
    d = p.get('doi_ung') if thua_phu else None
    gop = _dt_gop((p.get('dien_tich'), p.get('dien_tich_tinh')), *([(d.get('dien_tich'), d.get('dien_tich_tinh'))] if d else []))
    dt_chinh = [('Diện tích', m2(p.get('dien_tich')))] if gop else [('Diện tích nhãn', m2(p.get('dien_tich'))), ('Diện tích tính', m2(p.get('dien_tich_tinh')))]
    dong_chinh = [('Số thửa', p.get('so_thua')), ('Chủ ghi trên bản đồ', p.get('chu_ban_do')), ('Loại đất', p.get('loai_dat')),
                  *dt_chinh, ('Số khác', p.get('so_khac')), ('Cảnh báo', p.get('canh_bao'))]
    if not thua_phu:
        return '<div class="tt-khoi">Bản đồ · ' + _esc(_ten_bo(chinh)) + '</div>' + ''.join(_dong(a, b) for a, b in dong_chinh if b not in (None, '') or a in ('Chủ ghi trên bản đồ', 'Loại đất'))
    if d:
        dt_phu = [m2(d.get('dien_tich'))] if gop else [m2(d.get('dien_tich')), m2(d.get('dien_tich_tinh'))]
        dong_phu = [d.get('so_thua'), d.get('chu'), d.get('ma_loai_dat'), *dt_phu, d.get('so_khac'), d.get('canh_bao')]
        ghep = ('cùng số thửa' if d['cach'] == 'so' else f'ghép theo vị trí (thửa {_esc(str(d.get("so_thua") or "không số"))} của {_esc(_ten_bo(bo_phu))})') + \
               (f' · <b style="color:#b26a00">{len(d["khac"])} khác</b>' if d['khac'] else ' · giống nhau')
    else:
        dong_phu = [''] * len(dong_chinh)
        ghep = f'<b style="color:#b71c1c">không có ở {_esc(_ten_bo(bo_phu))}</b>'
    html = ['<div class="tt-khoi">Bản đồ · ' + ghep + '</div>',
            f'<table class="tt-2c"><tr><th></th><th style="color:{_esc(BO["bo"][bo_phu]["mau"])}">{_esc(_ten_bo(bo_phu))}</th><th>{_esc(_ten_bo(chinh))}</th></tr>']
    for (nhan, gc), gp in zip(dong_chinh, dong_phu):
        a, b = ('' if gp in (None, '') else _esc(str(gp))), ('' if gc in (None, '') else _esc(str(gc)))
        if not a and not b and nhan not in ('Chủ ghi trên bản đồ', 'Loại đất'):
            continue
        k = ' class="khac"' if a != b else ''
        html.append(f'<tr><td>{nhan}</td><td{k}>{a or "—"}</td><td{k}>{b or "—"}</td></tr>')
    html.append('</table><div style="font-size:12px;color:#777;margin-top:2px">Chữ ghi trên bản vẽ của từng bộ, không phải kết quả Bước 1.</div>')
    return ''.join(html)


def _quy_chu_may(khoa):
    """Tab Quy chủ, chế độ máy (05/11/2026, người dùng chốt): ô Chủ sử dụng xác minh / Ghi chú ghi thẳng cột Tên chủ / Ghi chú của file
    phân loại Bước 1 — phiên Bước 1 mới nhất của TDP của thửa, dòng giữ nguyên sheet (cả sheet TỔNG HỢP). Mỗi ô đổi ghi NGAY một dòng
    nhật ký ban_do/nhat_ky_quy_chu.xlsx (quy_chu.ghi_nhat_ky: sửa gì, ở đâu, máy nào, lúc nào); file phân loại được ghi ở nền
    (quy_chu.xep_ghi — ~15 giây với file lớn, gom các ô sửa liền nhau). Thửa không có trong file phân loại thì không có dòng để ghi."""
    r = gd1.get(khoa)
    if r is None:
        st.info('Thửa không có trong file phân loại Bước 1 nên không có dòng để ghi tên chủ — thêm thửa vào Excel TDP rồi chạy lại Bước 1.')
        return
    tdp, sheet = r.get('TDP', ''), r.get('Sheet nguồn', '')
    phien = dot_theo_tdp.get(tdp, '')
    k = f'qc_{cfg.DIA_BAN}_{tdp_chon}_{khoa}_{st.session_state.get("cn_nap", 0)}_'
    # Ô giữ giá trị lúc vẽ thẻ tới khi key đổi (cn_nap tăng sau mỗi lần lưu): so với giá trị lúc đó, nên tab khác vừa sửa cùng thửa thì
    # ô không đổi ở tab này không ghi đè ngược (như rà soát RV-2 của chế độ kho)
    g = st.session_state.get('qc_goc')
    if g is None or g[0] != k or k + 'chu' not in st.session_state:
        g = st.session_state['qc_goc'] = (k, {c: BD.T.chuan_so(r.get(c)) for c in QC.COT_SUA})
    goc = g[1]
    noi = f'sheet "{sheet}" (và TỔNG HỢP) của file phân loại phiên {phien}'
    gia_tri = {'Tên chủ': st.text_input('Chủ sử dụng xác minh', value=goc['Tên chủ'], key=k + 'chu', placeholder='Gõ tên chủ sử dụng rồi Enter',
                                        help=f'Ghi vào cột Tên chủ — {noi}'),
               'Ghi chú': st.text_area('Ghi chú', value=goc['Ghi chú'], height=70, key=k + 'gc', help=f'Ghi vào cột Ghi chú — {noi}')}
    doi = [c for c in gia_tri if BD.T.chuan_so(gia_tri[c]) != goc[c]]       # so sau khi chuẩn hóa như lúc ghi
    if doi:
        try:
            QC.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'TDP': tdp, 'Phiên': phien, 'Sheet': sheet, 'Mã tờ-thửa': khoa, 'Cột': c,
                                                 'Cũ': goc[c], 'Mới': BD.T.chuan_so(gia_tri[c])} for c in doi])
        except PermissionError:
            st.error(f'Không ghi được: {cfg.BAN_DO_NHAT_KY.name} đang mở trong Excel. Đóng Excel rồi sửa lại ô.')
            return
        except (OSError, ValueError) as e:              # ValueError: file nhật ký hỏng / sửa tay mất sheet
            st.error(f'Không ghi được nhật ký quy chủ: {thong_bao.cau_loi(e)} — giá trị vẫn còn trong ô, sửa lại ô để lưu lại.')
            return
        if phien:
            QC.xep_ghi(BD.duong_dan_gd1(phien), cfg.BAN_DO_NHAT_KY, tdp)
        st.session_state['cn_nap'] = st.session_state.get('cn_nap', 0) + 1   # key đổi → ô nạp lại giá trị vừa lưu
        st.toast(f'Đã lưu thửa {khoa} — đang ghi vào file phân loại', icon=':material/check_circle:')
        st.rerun()
    tt, cn = QC.trang_thai(), cap_nhat.get(khoa)
    if tt['loi']:
        st.warning(tt['loi'])
    st.caption(('Đang ghi vào file phân loại… · ' if tt['cho'] or tt['dang'] else '') + 'Tự lưu khi đổi ô · '
               + (f'sửa lần cuối lúc {cn["Cập nhật lúc"]}' if cn else 'chưa sửa trên bản đồ'))


with c_the:
    # Cột phải kiểu ChatGPT (04/11/2026, người dùng yêu cầu làm lại cả cột): hai thẻ viền xám bo 12 px — Cần quy chủ (tiêu đề "còn/tổng" + công tắc,
    # ô Tờ / Thửa một hàng không nhãn) và thẻ thửa (tiêu đề + nhãn trạng thái + 📍, các mục Bước 1 / Bản đồ / Cập nhật);
    # chưa chọn thửa thì thẻ trống có biểu tượng. Dòng thông tin: nhãn xám 13 px, giá trị đen, vạch ngăn #f0f0f0; tên mục chữ hoa 11 px.
    st.markdown("""<style>
    .tt-chip{display:inline-block;padding:2px 10px;border-radius:999px;color:#fff;font-size:12px;font-weight:500;vertical-align:middle}
    .tt-dong{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid #f0f0f0;font-size:13px}
    .tt-dong:last-child{border-bottom:none}
    .tt-dong span{color:#8f8f8f;flex:none}.tt-dong b{font-weight:500;color:#0d0d0d;text-align:right;word-break:break-word}
    .tt-khoi{font-size:11px;font-weight:600;color:#8f8f8f;text-transform:uppercase;letter-spacing:.06em;margin:14px 0 4px}
    .tt-2c{width:100%;border-collapse:collapse;font-size:13px}.tt-2c th{text-align:right;font-weight:600;padding:5px 4px;border-bottom:1px solid #e5e5e5}
    .tt-2c td{padding:5px 4px;border-bottom:1px solid #f0f0f0;text-align:right;word-break:break-word}.tt-2c td:first-child{color:#8f8f8f;text-align:left}
    .tt-2c td.khac{background:#fff7d6;font-weight:600}
    .tt-trong{text-align:center;color:#8f8f8f;font-size:14px;padding:22px 8px}
    .tt-trong .bt{font-family:'Material Symbols Rounded';font-size:34px;line-height:1;display:block;margin-bottom:8px;color:#b4b4b4;
      font-variation-settings:'FILL' 0,'wght' 300}
    </style>""", unsafe_allow_html=True)
    # ---- Cần quy chủ: thửa Bước 1 chưa có chủ (Đất ở / NN - Chưa có chủ, Đất khác không tên); chọn tờ → thửa để mở trên bản đồ
    ds_qc = BD.danh_sach_quy_chu(gd1, cap_nhat, tdp_chon,
                                 tu_ban_do=None if KHO else {m for m, d in moi_nk.items() if 'Tên chủ' in d})
    con_qc = sum(1 for r in ds_qc if not r['Đã quy chủ'])
    if dot_list:
        with st.container(border=True, key='the_quy_chu'):
            q1, q2 = st.columns([3, 2], vertical_alignment='center')
            # còn cần quy chủ / tổng thửa cần quy chủ — bỏ thanh tiến độ "Đã quy chủ X/Y thửa" (04/11/2026, người dùng yêu cầu)
            q1.markdown(f'**Cần quy chủ** · {con_qc}/{len(ds_qc)}')
            an_xong = q2.toggle('Ẩn đã quy chủ', value=True, key='qc_an_xong')
            ds = [r for r in ds_qc if not an_xong or not r['Đã quy chủ']]
            if not ds:
                st.success('Không còn thửa nào cần quy chủ.')
            else:
                theo_to = {}
                for r in ds:
                    theo_to.setdefault(str(r['Tờ']), []).append(r)
                to_qc_ds = paths.sap_xep_to(theo_to)
                q1, q2 = st.columns([2, 3])            # ô Tờ / Thửa không nhãn: nhãn trong ô tự nói (Tờ 81 · 3 thửa / Chọn thửa…)
                # đổi "Tờ bản đồ" → ô Tờ ở đây theo tờ đang xem (T6-303); tự chọn tờ khác ở đây thì giữ tới khi tờ đang xem đổi
                _theo_goc('qc_to', str(so_to), str(so_to) if str(so_to) in to_qc_ds else to_qc_ds[0], lua_chon=to_qc_ds)
                to_qc = q1.selectbox('Tờ', to_qc_ds, key='qc_to', label_visibility='collapsed',
                                     format_func=lambda t: f'Tờ {t} · {len(theo_to[t])} thửa' + ('' if t in to_list else ' (chưa có bản đồ)'))
                nhan_qc = {r['Mã tờ-thửa']: f"{r['Thửa']} · {r['Loại đất']} · {_m2(r['Diện tích'])} · {r['Sheet']}"
                                            + (f" · đã quy chủ: {r['Chủ xác minh']}" if r['Đã quy chủ'] else '') for r in theo_to[to_qc]}
                # format_func trả chính khóa lạ (không phải nhãn 'Chọn thửa…') để Streamlit đặt lại ô khi giá trị cũ của trình duyệt
                # không còn trong danh sách (thửa vừa quy chủ bị ẩn, đổi tờ); vẫn kiểm `in nhan_qc` cho chắc.
                khoa_qc = q2.selectbox('Thửa', [''] + list(nhan_qc), key='qc_thua', label_visibility='collapsed', format_func=lambda k: nhan_qc.get(k, k or 'Chọn thửa…'))
                if khoa_qc not in nhan_qc:
                    khoa_qc = ''
                if not khoa_qc:
                    st.session_state.pop('qc_chon_truoc', None)          # về "Chọn thửa…" → chọn lại cùng thửa vẫn mở được
                elif st.session_state.get('qc_chon_truoc') != khoa_qc:   # chỉ xử lý khi chọn thửa khác
                    st.session_state['qc_chon_truoc'] = khoa_qc
                    tj_qc = _tj(to_qc, chinh) if to_qc in to_theo_bo[chinh] else None
                    if tj_qc is None:
                        st.warning(f'Tờ {to_qc} chưa được đọc từ file bản đồ ({_ten_bo(chinh)}) nên chưa mở được trên bản đồ.')
                    elif not any(BD.ma_to_thua(tj_qc['to'], t['so_thua']) == khoa_qc for t in tj_qc['thua']):
                        st.warning(f'Thửa {khoa_qc} có trong Bước 1 nhưng không có trên bản vẽ tờ {to_qc} '
                                   f'(xem đối chiếu "Trong Bước 1, không thấy trên bản đồ" ở cuối trang).')
                    else:
                        st.session_state['thua_doi'] = {'to': to_qc, 'ma_to_thua': khoa_qc}
                        st.session_state['tim_thua'] = {'to': to_qc, 'thua': khoa_qc.partition('_')[2]}
                        if to_qc != str(so_to):
                            st.session_state['to_doi'] = to_qc
                        st.rerun()

    # ---- thẻ thửa đang chọn
    with st.container(border=True, key='the_thua'):
        if p_phu_rieng:
            t = p_phu_rieng
            h1_, h2_ = st.columns([6, 1], vertical_alignment='center')
            h1_.markdown(f'#### Tờ {so_to} · thửa {t["so_thua"] if t["so_thua"] is not None else "(không số)"} '
                         f'<span class="tt-chip" style="background:{_esc(BO["bo"][bo_phu]["mau"])}">chỉ có ở {_esc(_ten_bo(bo_phu))}</span>', unsafe_allow_html=True)
            h2_.link_button('', f'https://www.google.com/maps?q={t["tam"][1]},{t["tam"][0]}&t=k', icon=':material/location_on:', help='Mở vị trí thửa trong Google Maps (ảnh vệ tinh)')
            st.caption(f'Không ghép được với thửa nào của {_ten_bo(chinh)} (theo số thửa hay vị trí). Không có thông tin Bước 1 và không cập nhật được ở đây.')
            dt = ([('Diện tích', _m2(t.get('dien_tich')))] if _dt_gop((t.get('dien_tich'), t.get('dien_tich_tinh')))
                  else [('Diện tích nhãn', _m2(t.get('dien_tich'))), ('Diện tích tính', _m2(t.get('dien_tich_tinh')))])
            st.markdown('<div class="tt-khoi">Bản đồ · ' + _esc(_ten_bo(bo_phu)) + '</div>' + _dong('Chủ ghi trên bản đồ', t.get('chu')) + _dong('Loại đất', t.get('ma_loai_dat')) +
                        ''.join(_dong(a, b) for a, b in dt) +
                        _dong('Địa chỉ', t.get('dia_chi')) + (_dong('Cảnh báo', t.get('canh_bao')) if t.get('canh_bao') else ''), unsafe_allow_html=True)
        elif not p:
            st.markdown('<div class="tt-trong"><span class="bt">touch_app</span>Bấm vào một thửa trên bản đồ để xem và cập nhật.</div>',
                        unsafe_allow_html=True)
            if thua_phu:
                st.caption(f'Viền {_ten_bo(bo_phu)} nét đứt dài; bảng lớp (nút ▣ bên trái) để bật/tắt từng bộ, gạt so sánh.')
        else:
            so_thua = p.get('so_thua')
            h1_, h2_ = st.columns([6, 1], vertical_alignment='center')
            h1_.markdown(f'#### Tờ {_esc(str(p.get("to")))} · thửa {_esc(str(so_thua)) if so_thua != "" else "(không số)"} '
                         f'<span class="tt-chip" style="background:{_esc(str(p.get("mau")))}">{_esc(str(p.get("trang_thai")))}</span>', unsafe_allow_html=True)
            h2_.link_button('', f'https://www.google.com/maps?q={p.get("tam_lat")},{p.get("tam_lon")}&t=k', icon=':material/location_on:', help='Mở vị trí thửa trong Google Maps (ảnh vệ tinh)')
            # Hai tab (04/11/2026, người dùng yêu cầu dễ điền tên khi quy chủ): Thông tin trước (mở sẵn) — các mục Bước 1, bảng bản vẽ;
            # Quy chủ sau — ô Chủ sử dụng xác minh ngay đầu tab, không phải cuộn qua Bước 1 / Bản đồ rồi mở khối gập (thứ tự Thông tin →
            # Quy chủ người dùng chốt cùng ngày). Key theo thửa: mở thửa khác thì về tab Thông tin, tự lưu (vẽ lại cùng thửa) giữ tab đang xem.
            t_tt, t_qc = st.tabs([':material/info: Thông tin', ':material/edit: Quy chủ'],
                                 key=f'the_tab_{p.get("to")}_{so_thua}')
            with t_qc:
                khoa = p.get('ma_to_thua') or ''
                if not khoa:
                    st.info('Thửa không có số trên bản vẽ nên không có khóa để cập nhật. Đọc lại tờ hoặc sửa file .dgn.')
                elif p.get('trang_thai') == 'TDP khác':
                    st.info(f'Thửa thuộc TDP **{p.get("tdp")}** — ngoài phạm vi đang làm. Đổi *Thôn / TDP* ở thanh bên để cập nhật.')
                else:
                    cn = cap_nhat.get(khoa, {})
                    chu_gd1 = p.get('chu_gd1') or ''
                    # Bước 1 đã có chủ → ô chủ điền sẵn tên Bước 1, chỉ sửa khi thực địa khác. Chưa có chủ (sheet "Chưa có chủ", "Đất khác"
                    # không tên, không có trong Bước 1) → nhắc cần điền từ thực địa.
                    if not chu_gd1:
                        st.warning('Bước 1 chưa có chủ — cần điền từ thực địa.')
                    else:
                        st.caption(f'Bước 1 đã có chủ **{chu_gd1}** (sheet {p.get("sheet_nguon")}) — chỉ sửa tên nếu thực địa khác.')
                    if not KHO:                  # chế độ máy: ghi thẳng file phân loại Bước 1 + nhật ký (05/11/2026)
                        _quy_chu_may(khoa)
                    else:                        # chế độ kho: bảng CAP_NHAT_THUA trên kho (nhật ký _NHAT_KY của Sheet)
                        # Tự lưu: đổi ô nào (rời ô nhập / chọn xong) là ghi ngay, không có nút Lưu (người dùng chốt 24/10/2026).
                        # Khóa widget gồm địa bàn + TDP + thửa + số lần lưu của chính phiên này (cn_nap): Streamlit giữ giá trị theo key, nên đổi
                        # địa bàn/TDP hay vừa lưu xong là ô được tạo lại từ giá trị gốc mới. Không đưa mtime file / phiên bản Drive vào key: tab
                        # hay máy khác lưu một thửa sẽ làm mất ô vừa đổi ở đây.
                        # Chưa có bản ghi cập nhật → giá trị gốc = tên Bước 1 điền sẵn; so với gốc này nên mở thẻ không tự lưu gì.
                        goc = cn if cn else {'Chủ sử dụng xác minh': chu_gd1}
                        k = f'cn_{cfg.DIA_BAN}_{tdp_chon}_{khoa}_{st.session_state.get("cn_nap", 0)}_'
                        # Giá trị khởi tạo ô = giá trị gốc chuẩn hóa như lúc ghi (NFC, bỏ khoảng trắng); ô so với chính giá trị khởi tạo này nên mở
                        # thẻ không tự lưu. Thẻ chỉ hiện Chủ sử dụng xác minh + Ghi chú — bỏ ô Xác minh chủ, Tình trạng cấp GCN, Số điện thoại
                        # (04/11/2026, người dùng yêu cầu); cột vẫn trong CAP_NHAT_THUA, lưu thì ghi lại giá trị đang có (dữ liệu cũ không mất).
                        # Giá trị dropdown ngoài danh mục (sửa tay trong Excel) → trống, không thì kiem_cap_nhat chặn lưu mà không có ô để sửa.
                        khoi_tao = {c: BD.T.chuan_so(goc.get(c, '')) for c in BD.CAP_NHAT_SUA}
                        for c, ds in BD.DROPDOWNS.items():
                            if khoi_tao[c] not in ds:
                                khoi_tao[c] = ''
                        # Ô giữ giá trị lúc vẽ thẻ tới khi key đổi: nhớ (key, giá trị khởi tạo, bản ghi) lúc đó để so ô đã đổi và làm kỳ vọng trên kho
                        g = st.session_state.get('cn_goc')
                        if g is None or g[0] != k or k + 'chu' not in st.session_state:
                            g = st.session_state['cn_goc'] = (k, khoi_tao, dict(cn))
                        khoi_tao_ve, cn_ve = g[1], g[2]
                        for x in st.session_state.get(f'cn_xung_dot_{khoa}', []):        # lần lưu trước trên kho có ô người khác vừa sửa
                            st.warning(f'Không lưu "{x["cot"]}": {x["ly_do"]}' + (f' — trên kho giờ là "{x.get("hien_tai")}"' if 'hien_tai' in x else '')
                                       + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.')
                        gia_tri = {
                            'Chủ sử dụng xác minh': st.text_input('Chủ sử dụng xác minh', value=khoi_tao_ve['Chủ sử dụng xác minh'], key=k + 'chu',
                                                                  placeholder='Gõ tên chủ sử dụng rồi Enter'),
                            'Ghi chú': st.text_area('Ghi chú', value=khoi_tao_ve['Ghi chú'], height=70, key=k + 'gc'),
                        }
                        doi = [c for c in gia_tri if BD.T.chuan_so(gia_tri[c]) != khoi_tao_ve[c]]   # so sau khi chuẩn hóa như lúc ghi
                        if doi:
                            ghi = {c: gia_tri[c] if c in doi else khoi_tao[c] for c in BD.CAP_NHAT_SUA}   # ô không đổi / không hiện: giá trị mới nhất
                            if not BD.T.chuan_so(ghi['Chủ sử dụng xác minh']) and ghi['Xác minh chủ'] == 'Đã xác minh':
                                ghi['Xác minh chủ'] = ''    # xóa tên chủ của thửa đã xác minh (dữ liệu cũ): bỏ luôn xác minh, không còn ô để chọn lại
                            loi = BD.kiem_cap_nhat(ghi)
                            if loi:
                                for e in loi:
                                    st.error(e + ' — chưa lưu.')
                            else:
                                try:
                                    k_kho, b_kho = _ket_noi_kho()
                                    ky_vong = {**cn, **{c: cn_ve.get(c, '') for c in doi}}       # ô đã đổi: kỳ vọng giá trị lúc vẽ thẻ
                                    rec, kq = BD.luu_cap_nhat_kho(k_kho, b_kho, cfg.DIA_BAN, khoa, p.get('to'), so_thua, ghi, ky_vong,
                                                                  t=t_cn)      # bảng đã biết (ID không đổi): khỏi hỏi lại kho
                                    if t_cn and not kq.xung_dot:          # ghi đủ: giữ bản vừa lưu, không đọc lại cả bảng
                                        moc = (t_cn.id, cn_mtime)
                                        cu = vua_luu[1] if vua_luu and vua_luu[0] == moc else {}
                                        st.session_state['cn_vua_luu'] = (moc, {**cu, khoa: rec})
                                    else:                                  # bảng vừa tạo / có ô không ghi được → đọc lại
                                        _tep_cap_nhat.clear()
                                        _nap_cap_nhat_kho.clear()
                                    st.session_state[f'cn_xung_dot_{khoa}'] = kq.xung_dot    # báo tới lần lưu sau của thửa này
                                    st.session_state['cn_nap'] = st.session_state.get('cn_nap', 0) + 1   # key đổi → ô nạp lại giá trị vừa lưu
                                    st.toast(f'Đã lưu thửa {khoa}' + (' (có ô không lưu — xem cảnh báo)' if kq.xung_dot else ''),
                                             icon=':material/error:' if kq.xung_dot else ':material/check_circle:')
                                    st.rerun()
                                except OSError as e:
                                    st.error(f'Không ghi được bảng cập nhật: {thong_bao.cau_loi(e)} — giá trị vẫn còn trong ô, sửa '
                                             'lại ô để lưu lại.')
                                except KhoLoi as e:
                                    st.error(f'Không lưu được lên kho: {thong_bao.cau_loi(e)} (giá trị vẫn còn trong ô)')
                        st.caption(f'Tự lưu khi đổi ô · cập nhật lúc {cn["Cập nhật lúc"]}' if cn else 'Tự lưu khi đổi ô · chưa cập nhật')

            with t_tt:
                if p.get('ly_do_ra_soat'):
                    st.warning(p['ly_do_ra_soat'])
                st.markdown('<div class="tt-khoi">Bước 1</div>' + (
                    _dong('Mã tờ-thửa', p.get('ma_to_thua')) + _dong('Chủ', p.get('chu_gd1')) +
                    _dong('Loại đất', ' | '.join(filter(None, [p.get('loai_dat_gd1'), p.get('ten_loai_dat_gd1')]))) +
                    _dong('Diện tích', f'{p["dien_tich_gd1"]} m²' if p.get('dien_tich_gd1') else '') +
                    _dong('Địa chỉ', p.get('dia_chi')) + _dong('Sheet', p.get('sheet_nguon')) +
                    (_dong('Tổ dân phố', p.get('tdp') + (f' (có cả ở {p["trung_tdp"]})' if p.get('trung_tdp') else '')) if p.get('tdp') else '')
                    if p.get('sheet_nguon') else '<div class="tt-dong"><span>Không có trong danh sách phân loại</span><b></b></div>'),
                    unsafe_allow_html=True)
                st.markdown(_bang_dgn(p), unsafe_allow_html=True)

# Khối gập "Tờ N: thông tin đọc từ bản vẽ, tải KML, đối chiếu Bước 1" (nguồn / thống kê đọc DGN, ⬇ Tải KML, bảng đối chiếu Bước 1 và so
# sánh hai bộ + ⬇ Excel) bỏ 03/11/2026 theo yêu cầu người dùng. scripts/ban_do/kml.py, BD.doi_chieu / so_sanh_bo / dem_trang_thai giữ
# (có test trong tests/test_ban_do.py) nhưng giao diện không gọi nữa.

# ---------------------------------------------------------------- 5. Khối DGN: tab "Quản lý bản đồ" (vẽ ở trên, ngay sau st.tabs)
