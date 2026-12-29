# Third-Party Licenses

PageAutoFlow-Core は以下のオープンソースソフトウェア・ライブラリを利用または連携します。各コンポーネントのライセンス条件はそれぞれのプロジェクトに帰属します。

## 連携 OCR エンジン（任意導入・同梱外）

| コンポーネント | ライセンス | 備考 |
| :--- | :--- | :--- |
| [ndlocr-lite](https://github.com/ndl-lab/ndlocr-lite)（国立国会図書館 NDL Lab） | **CC BY 4.0** (Creative Commons Attribution 4.0 International) | 本リポジトリには同梱していません。実画像 OCR や Track B/C ベンチマーク実行時にユーザーが別途配置する場合、CC BY 4.0 の帰属表記条件を順守してください。 |

## 主要 Python 依存ライブラリ

| ライブラリ | ライセンス | 用途 |
| :--- | :--- | :--- |
| `cryptography` | Apache-2.0 OR BSD-3-Clause | HMAC-SHA256 照合・AES-256-GCM 鍵バックアップ |
| `lxml` | BSD-3-Clause | OCR XML 解析・EPUB XHTML 生成 |
| `networkx` | BSD-3-Clause | グラフ・レイアウト解析補助 |
| `numpy` | BSD-3-Clause | 数値・座標計算 |
| `onnxruntime` | MIT | OCR モデル推論ランタイム |
| `opencv-python-headless` | Apache-2.0 | 視覚的罫線・表格子解析、QR 検出 |
| `ordered-set` | MIT | 順序保持集合 |
| `pillow` | MIT-CMU | 画像処理・切り抜き |
| `pypdf` | BSD-3-Clause | PDF メタデータ・テキスト抽出・編集制限 |
| `pypdfium2` | Apache-2.0 / BSD-3-Clause | PDF ラスタライズ |
| `pyyaml` | MIT | 設定読み込み |
| `qrcode` | BSD-3-Clause | `[PAF-v2]` 照合用 QR コード生成 |
| `reportlab` | BSD-3-Clause | サーチャブルPDF・A4組版PDF生成 |
| `tqdm` | MPL-2.0 / MIT | 進捗表示 |
