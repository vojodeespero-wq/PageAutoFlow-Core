"""EPUB 3.0 用の縦書き・横書き CSS 生成モジュール。"""

# 縦書き・横書きで共通のカバー画像・図版・数式・表および透かしコーナー用スタイル
_COMMON_TAIL_CSS = """.cover-img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}
.figure-box,
.equation-box {
  writing-mode: horizontal-tb;
  -webkit-writing-mode: horizontal-tb;
  -epub-writing-mode: horizontal-tb;
  text-align: center;
  margin: 0.8em auto;
  text-indent: 0;
  page-break-inside: avoid;
  break-inside: avoid;
}
.equation-box {
  margin: 0.6em auto;
  padding: 0.2em 0;
}
.figure-box img,
.equation-box img {
  max-width: 100%;
  height: auto;
  display: inline-block;
}
table {
  border-collapse: collapse;
  width: 100%;
  max-width: 100%;
  margin: 0.8em 0;
  writing-mode: horizontal-tb;
  -webkit-writing-mode: horizontal-tb;
  -epub-writing-mode: horizontal-tb;
  font-size: 0.9em;
  text-indent: 0;
}
thead, tbody, tr, th, td {
  writing-mode: horizontal-tb;
  -webkit-writing-mode: horizontal-tb;
  -epub-writing-mode: horizontal-tb;
}
th, td {
  border: 1px solid #888;
  padding: 0.35em 0.5em;
  text-align: left;
  vertical-align: top;
}
th {
  background-color: #f2f2f2;
  font-weight: bold;
}
.watermark-corner {
  position: fixed;
  right: 8px;
  bottom: 4px;
  font-family: sans-serif;
  font-size: 11px;
  font-weight: bold;
  line-height: 1.0;
  color: rgba(60, 60, 60, 0.60);
  background: rgba(255, 255, 255, 0.55);
  padding: 1px 4px;
  border-radius: 2px;
  writing-mode: horizontal-tb;
  -webkit-writing-mode: horizontal-tb;
  -epub-writing-mode: horizontal-tb;
  pointer-events: none;
  user-select: none;
  -webkit-user-select: none;
  z-index: 999;
}"""

# 縦書き用レイアウトスタイル
_VERTICAL_MAIN_CSS = """@charset "UTF-8";
html {
  font-family: "Hiragino Mincho ProN", "Yu Mincho", "游明朝", "Meiryo", serif;
  -webkit-text-size-adjust: 100%;
}
body {
  margin: 0;
  padding: 4% 3%;
  -webkit-writing-mode: vertical-rl;
  -epub-writing-mode: vertical-rl;
  writing-mode: vertical-rl;
  line-height: 1.85;
  font-size: 1.05em;
  text-align: justify;
}
h1, h2, h3 {
  font-family: "Hiragino Kaku Gothic ProN", "Yu Gothic", "游ゴシック", "Meiryo", sans-serif;
  font-weight: bold;
  line-height: 1.4;
  margin-left: 1.2em;
  margin-right: 0.8em;
}
h1 { font-size: 1.6em; }
h2 { font-size: 1.35em; }
h3 { font-size: 1.15em; }
p {
  margin: 0 0 0.4em 0;
  text-indent: 1em;
}
p.no-indent {
  text-indent: 0;
}
ul.toc-list {
  margin: 0.2em 0.6em;
  padding-top: 1.2em;
  list-style-type: disc;
}
ul.toc-list li {
  margin: 0 0.2em;
  text-indent: 0;
}
blockquote.ocr-note {
  margin: 0.4em 0.8em;
  padding-top: 1.0em;
  font-size: 0.9em;
  color: #555;
}
strong {
  font-family: "Hiragino Kaku Gothic ProN", "Yu Gothic", "游ゴシック", sans-serif;
  font-weight: bold;
}
hr.page-delimiter {
  border: none;
  border-right: 1px dashed #aaa;
  margin: 0 1.5em;
  height: 80%;
}"""

_VERTICAL_COLOPHON_CSS = """.colophon-notice {
  margin-left: 1.8em;
  padding-left: 0.6em;
  border-left: 1px solid rgba(150, 150, 150, 0.3);
  font-size: 0.72em;
  color: rgba(120, 120, 120, 0.65);
  text-indent: 0;
  line-height: 1.5;
}"""

# 横書き用レイアウトスタイル
_HORIZONTAL_MAIN_CSS = """@charset "UTF-8";
html {
  font-family: "Hiragino Kaku Gothic ProN", "Yu Gothic", "游ゴシック", "Meiryo", sans-serif;
  -webkit-text-size-adjust: 100%;
}
body {
  margin: 0;
  padding: 4% 5%;
  writing-mode: horizontal-tb;
  line-height: 1.75;
  font-size: 1.0em;
  text-align: justify;
}
h1, h2, h3 {
  font-weight: bold;
  line-height: 1.35;
  margin-top: 1.4em;
  margin-bottom: 0.6em;
}
h1 { font-size: 1.6em; }
h2 { font-size: 1.35em; }
h3 { font-size: 1.15em; }
p {
  margin: 0 0 0.8em 0;
  text-indent: 1em;
}
p.no-indent {
  text-indent: 0;
}
ul.toc-list {
  margin: 0.4em 0 0.8em 1.5em;
  padding: 0;
  list-style-type: disc;
}
ul.toc-list li {
  margin: 0.2em 0;
  text-indent: 0;
}
blockquote.ocr-note {
  margin: 0.6em 0 0.8em 1.2em;
  padding-left: 0.8em;
  border-left: 2px solid #ccc;
  font-size: 0.9em;
  color: #555;
}
strong {
  font-weight: bold;
}
hr.page-delimiter {
  border: none;
  border-top: 1px dashed #aaa;
  margin: 1.5em 0;
}"""

_HORIZONTAL_COLOPHON_CSS = """.colophon-notice {
  margin-top: 2em;
  padding-top: 0.6em;
  border-top: 1px solid rgba(150, 150, 150, 0.3);
  font-size: 0.72em;
  color: rgba(120, 120, 120, 0.65);
  text-indent: 0;
  line-height: 1.5;
}"""


def generate_epub_css(is_vertical: bool) -> str:
    """縦書き・横書きに応じた電子書籍用 CSS 文字列を生成する。"""
    if is_vertical:
        return f"{_VERTICAL_MAIN_CSS}\n{_COMMON_TAIL_CSS}\n{_VERTICAL_COLOPHON_CSS}\n"
    return f"{_HORIZONTAL_MAIN_CSS}\n{_COMMON_TAIL_CSS}\n{_HORIZONTAL_COLOPHON_CSS}\n"
