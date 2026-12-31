# PageAutoFlow-Core

[English README](README.en.md)

[![Get it from Microsoft Store](https://img.shields.io/badge/Microsoft%20Store-Get%20PageAutoFlow-0078D4?style=for-the-badge&logo=microsoft&logoColor=white)](https://apps.microsoft.com/detail/9NK70R1P0PSX?hl=ja-JP&gl=JP&cid=github_readme)
[![Website](https://img.shields.io/badge/Website-pageautoflow.espevo.com-06B6D4?style=for-the-badge)](https://pageautoflow.espevo.com/ja/)

**PageAutoFlow-Core** は、スキャン文書や画像から検索・引用・再読できるデジタル文書を生成するためのオープンソース解析エンジンです。

**PageAutoFlow** の中核となるレイアウト解析・読み順復元・表構造復元・文書出力・署名照合モジュール、および再現可能な比較ベンチマークを Apache License 2.0 で公開しています。

すべての解析・変換・照合はローカル環境で完結し、本文データを外部サーバーへ送信しません。

---

## このコアライブラリで解決できる3つのこと

### 1. 多段組や複雑表のレイアウトを崩さず読み取る（構造解析エンジン）

- **課題**: 一般的な OCR（画像から文字を読み取る仕組み）は、多段組の読み順崩れや表の構造崩壊が起きやすい問題があります。
- **製品の動作**: 独自の段組み復元（H-XYCut++）と視覚的格子解析・セル再読込により、見出し・段組み・図表・数式領域を整理します。
- **得られる効果**: 論文・広報誌・技術資料の読み順と表構造を保ったまま、再利用しやすいテキストへ変換できます。

### 2. 用途に合わせた複数形式へ出力する（マルチフォーマット文書生成）

- **課題**: 画像のまま保存した資料は文字検索ができず、閲覧端末に合わせた読み直しも困難です。
- **製品の動作**: 構造解析結果から、Markdown（図表同梱）、サーチャブル PDF（透明文字層入りPDF）、A4 組版 PDF、EPUB 3.0（リフロー型・固定レイアウト型）を生成します。
- **得られる効果**: 図解資料は元の配置を保ったまま検索でき、活字文書は好みの EPUB リーダーで快適に再読できます。

### 3. プライバシーを守りながら作成元を照合する（透明性・照合エンジン）

- **課題**: 個人用にデジタル化した資料でも、無断配布の抑止や作成元の確認への配慮が欠かせません。
- **製品の動作**: ローカル秘密鍵と文書ごとの乱数（`nonce`）から HMAC-SHA256 照合タグ（`[PAF-v2]`）を生成し、出力ファイルの改変有無と作成元をローカルで照合します。
- **得られる効果**: PC 名・OS ユーザー名・ハードウェア端末 ID を一切記録しない設計を、公開ソースコードで第三者が直接検証できます。

---

## クイックスタート（体験 → 詳細確認 → 導入）

### 1. 体験：テストと再現ベンチマークを動かす

Python 3.12 以上と `uv` があれば、OCR モデルなしですぐに単体テストとベンチマーク（Track A）を試せます。

```bash
uv sync --dev

# 単体テストを実行
uv run python -m pytest

# 段組み・表復元の定量ベンチマーク（Track A）を再現
uv run python -m benchmarks.run_all --track a

# CLI で環境情報・PDF解析・署名照合を試す
uv run pageautoflow-core info
uv run pageautoflow-core inspect-pdf sample.pdf
uv run pageautoflow-core verify output.pdf
```

### 2. 詳細確認：精度ベンチマークと仕様を確認する

- **定量ベンチマーク結果**: [docs/benchmarks.md](docs/benchmarks.md) に段組み復元・表復元の評価指標と結果を掲載しています。
- **平易な技術解説**: [docs/PageAutoFlowの読み取り精度と特長ガイド.md](docs/PageAutoFlowの読み取り精度と特長ガイド.md) に仕組みの概要をまとめています。
- **ベンチマーク再現手順**: [benchmarks/README.md](benchmarks/README.md) に各トラックの実行手順を記載しています。
- **サードパーティライセンス**: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) に依存ライブラリと `ndlocr-lite`（CC BY 4.0）の表記を記載しています。

### 3. 導入：デスクトップアプリ版（PageAutoFlow）を利用する

本リポジトリはオープンソースの **解析・変換・照合コア** を提供します。

5ステップの案内 GUI、ブラウザ／画面の自動ページめくり、見開き左右分割、Windows 向け単体実行ファイル（EXE / MSIX）を利用したい場合は、デスクトップアプリ版 **PageAutoFlow**（30ページまで無料試用・Pro版買い切り）をご利用ください。

- **Microsoft Store（Windows 10 / 11 64-bit）**: https://apps.microsoft.com/detail/9NK70R1P0PSX?hl=ja-JP&gl=JP&cid=github_readme
- **公式サイト・ドキュメント**: https://pageautoflow.espevo.com/ja/

---

## 対応環境と制約事項

- **対応環境**: Python 3.12 以上（ベンチマーク Track A および純粋 Python 解析は Windows / Linux で動作、DPAPI 鍵保護は Windows 専用）。
- **動作保証の範囲**: すべての環境・文書レイアウト・スキャン品質での精度や動作を保証するものではありません。
- **外部 OCR エンジン**: 実画像 OCR 推論（`ocr_engine.py` およびベンチマーク Track B/C）を実行するには、別途 [ndlocr-lite](https://github.com/ndl-lab/ndlocr-lite)（CC BY 4.0）の配置が必要です。
- **記録項目と非記録情報**: 出力ファイルに文書 ID・生成日時・照合タグ（`[PAF-v2]`）・任意ラベル（設定時のみ）を記録し、PC 名・OS ユーザー名・ハードウェア端末 ID は含めません。
- **照合・透かし・保護の限界**: 照合タグは同じ鍵を持つ端末での作成元照合と改変検知であり、鍵を持たない第三者からの単独特定はできません。透かしやメタデータは再変換や専用ツールで除去され得ます。PDF 編集ロックは対応ビューワでの抑止であり、専用ツールによる解除を防ぐものではありません。Windows DPAPI 保護はオフライン盗難対策であり、同一ユーザー権限のマルウェアからは保護されません。
- **利用範囲**: 著作権法第30条に基づく私的使用や権利処理済み資料の範囲内で利用し、対象サービスの利用規約を順守してください。

---

## ライセンス

本リポジトリは **Apache License 2.0** の下で公開されています。詳細は [LICENSE](LICENSE) および [NOTICE](NOTICE) を参照してください。
