// Khử HTML chụp bởi bộ ghi thao tác VBDLIS (recorder.js) trước khi lưu/xuất file.
//
// Ảnh chụp HTML chỉ để người hỗ trợ xem cấu trúc trang, không bao giờ render lại —
// nhưng file xuất có thể được mở/chia sẻ, nên bỏ hẳn script/style/svg/comment,
// thuộc tính sự kiện (on*), URL javascript:, giá trị ô mật khẩu/mã một lần và
// che số dài (CCCD, điện thoại). Lặp thay thế tới khi chuỗi ổn định để thẻ lồng
// kiểu "<scr<script>ipt>" không ghép lại thành thẻ thật sau một lượt xóa
// (CodeQL js/incomplete-multi-character-sanitization, js/bad-tag-filter);
// thẻ script/style/svg/comment chưa đóng cũng bị cắt tới cuối chuỗi.
//
// File thuần logic (không DOM, không chrome.*) để test bằng node:
//   node --test tools/vbdlis-dien-nhanh/tests/recorder-sanitize.test.js
// manifest/background nạp file này trước recorder.js; recorder đọc qua
// VBDLIS_REC_SANITIZE.
(function (goc) {
  'use strict';

  var PASS_RE = /current-password|new-password|one-time-code/i;

  // che số dài: liền nhau từ 9 chữ số, hoặc viết cách kiểu điện thoại / CCCD
  // ("0912 345 678", "024.054.005.425")
  function hideMid(d) {
    return d.slice(0, 3) + d.slice(3, -2).replace(/\d/g, '•') + d.slice(-2);
  }
  function mask(s) {
    return String(s ?? '')
      .replace(/\d{9,}/g, hideMid)
      .replace(/\b0\d{2,3}(?:[ .-]\d{3,4}){2,3}\b/g, function (d) {
        return d.replace(/\D/g, '').length >= 9 ? hideMid(d) : d;
      });
  }

  var BLOCK_RE =
    /<script\b[^>]*>[\s\S]*?<\/script\s*>|<style\b[^>]*>[\s\S]*?<\/style\s*>|<!--[\s\S]*?-->/gi;
  var UNCLOSED_RE = /<(?:script|style)\b[^>]*>[\s\S]*$|<!--[\s\S]*$/i;

  function stripOnce(h) {
    return h
      .replace(BLOCK_RE, '')
      .replace(/<svg\b[^>]*>[\s\S]*?<\/svg\s*>/gi, '<svg/>')
      .replace(UNCLOSED_RE, '')
      // thuộc tính sự kiện + URL javascript: không còn đường chạy khi mở file xuất
      .replace(/\son\w+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, '')
      .replace(/\s(?:href|src|action|formaction)\s*=\s*(["'])\s*javascript:[\s\S]*?\1/gi, '')
      // ô mật khẩu / mã một lần: bỏ thuộc tính value (nếu trang có ghi vào)
      .replace(/<input\b[^>]*>/gi, function (t) {
        return /type\s*=\s*["']?password/i.test(t) || PASS_RE.test(t)
          ? t.replace(/\svalue\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, '')
          : t;
      })
      .replace(/(src|href)="data:[^"]{60,}"/gi, '$1="data:…"')
      .replace(/="([^"]{200})[^"]+"/g, '="$1…"');
  }

  function sanitizeHtml(h) {
    var out = String(h ?? '');
    // Lặp tới ổn định (trần 10 lượt): mỗi lượt chỉ xóa, chuỗi ngắn dần nên hội tụ.
    for (var i = 0; i < 10; i++) {
      var next = stripOnce(out);
      if (next === out) break;
      out = next;
    }
    return mask(out.replace(/\s{2,}/g, ' '));
  }

  var api = { mask: mask, sanitizeHtml: sanitizeHtml };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  goc.VBDLIS_REC_SANITIZE = api;
})(typeof window !== 'undefined' ? window : globalThis);
