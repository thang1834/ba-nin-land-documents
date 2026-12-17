// Bộ dựng Markdown an toàn (SafeMarkdown — 10-tong-hop mục 3, đã xoá 17/12/2026): GFM của markdown-it (bảng, khối mã, mã trong dòng, danh sách, gạch
// ngang), TẮT HTML thô (chữ giữ chỗ `<Mã hồ sơ>` hiện nguyên như Streamlit — 07 D.88), tự nhận URL trần (không nuốt `**` / `)` — 07
// B.30), không ảnh (không tải gì từ mạng). Liên kết: url cũ của trang (`ra_soat_ocr`, `/so_theo_doi`) → chuyển trang trong ứng dụng;
// http(s) → mở tab mới; còn lại (mailto:, //host, javascript:, data:, file:…) thành chữ thường (validateLink, linkify).
// Chỉ dùng cho NỘI DUNG CỦA ỨNG DỤNG (Hỏi đáp, hướng dẫn, câu do máy chủ dựng). Dữ liệu người dùng ghi hiện bằng
// {{ }} — không qua đây (07 B.4).
import MarkdownIt from 'markdown-it'
import { chiaDoan } from './chu'

const md = new MarkdownIt('default', { html: false, linkify: true, typographer: false, breaks: false })
md.disable(['image'])
md.linkify.set({ fuzzyLink: false, fuzzyEmail: false })
md.linkify.add('mailto:', null).add('//', null)            // tự nhận liên kết: chỉ http / https

const NOI_BO = /^\/?[a-z0-9_]+(\/[a-z0-9_]*)*$/
// Liên kết nào cũng chỉ nhận http(s)://… hoặc url cũ của trang; mailto:, //host, javascript:, data:, file: … thành chữ thường
md.validateLink = (url: string) => /^https?:\/\//i.test(url) || NOI_BO.test(url)

const goc = md.renderer.rules.link_open ?? ((t, i, o, _e, s) => s.renderToken(t, i, o))
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const t = tokens[idx]
  const href = String(t.attrGet('href') ?? '')
  if (NOI_BO.test(href)) {
    t.attrSet('href', '/' + href.replace(/^\/+/, ''))
    t.attrSet('data-noi-bo', '1')
  } else {
    t.attrSet('target', '_blank')
    t.attrSet('rel', 'noopener noreferrer')
  }
  return goc(tokens, idx, options, env, self)
}

const gocBang = md.renderer.rules.table_open ?? ((t, i, o, _e, s) => s.renderToken(t, i, o))
const gocDongBang = md.renderer.rules.table_close ?? ((t, i, o, _e, s) => s.renderToken(t, i, o))
md.renderer.rules.table_open = (tokens, idx, options, env, self) => '<div class="gtdd-md-bang">' + gocBang(tokens, idx, options, env, self)
md.renderer.rules.table_close = (tokens, idx, options, env, self) => gocDongBang(tokens, idx, options, env, self) + '</div>'

// Tô chữ khớp ô tìm (trang Hỏi đáp): chữ thường và mã trong dòng của nguồn, đoạn khớp `env.to` (các từ đã bỏ dấu) bọc <mark>; chữ vẫn
// thoát HTML như bộ dựng gốc. Không có `to` → y như trước.
const thoat = md.utils.escapeHtml
const toChu = (chu: string, to?: string[]) => (to?.length
  ? chiaDoan(chu, to).map(d => (d.khop ? `<mark>${thoat(d.chu)}</mark>` : thoat(d.chu))).join('') : thoat(chu))
md.renderer.rules.text = (tokens, idx, _o, env) => toChu(tokens[idx].content, env?.to as string[] | undefined)
md.renderer.rules.code_inline = (tokens, idx, _o, env, self) =>
  `<code${self.renderAttrs(tokens[idx])}>${toChu(tokens[idx].content, env?.to as string[] | undefined)}</code>`

/** Markdown → HTML đã an toàn (HTML thô trong nguồn đã bị thoát). `to`: các từ (đã bỏ dấu — chu.khongDau) cần tô <mark>. */
export function dungMarkdown(nguon: string, to?: string[]): string {
  return md.render(nguon ?? '', { to })
}
