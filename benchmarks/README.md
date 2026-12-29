# PageAutoFlow-Core 比較ベンチマーク

PageAutoFlow-Core 独自の段組み復元（H-XYCut++）と表復元（視覚的格子解析・座標クラスタリング）の精度を、定量的に検証するパッケージです。

## 構成

- `metrics.py`: Kendall's tau、ペア一致率、編集類似度、CER、TEDS / TEDS-Struct（Zhang-Shasha 法）、Cell F1、見出し F1。
- `dataset_generator.py`: 著作権クリアな決定論的テストコーパス（`seed=42`）の生成器。
- `baselines.py`: Naive 座標ソート、`ndlocr-lite` 標準 XY-Cut、座標のみ表復元、PageAutoFlow フル構成のラッパー。
- `run_reading_order_bench.py`: Track A1（段組み・読み順 12 カテゴリ / 60 ケース）。
- `run_table_bench.py`: Track A2（表 9 カテゴリ + 非表 1 カテゴリ / 50 ケース）。
- `run_e2e_bench.py`: Track B（実画像 OCR 込み End-to-End、クリーン版 8p + スキャン劣化版 8p）。
- `run_public_doc_bench.py`: Track C（公開 PDF コーパスによるアサーション評価）。
- `report_generator.py`: Markdown レポート出力。
- `run_all.py`: 統合 CLI エントリポイント。

## 実行方法

```bash
# Track A（高速・OCR 推論なし。ndlocr-lite 不要で実行可能）
uv run python -m benchmarks.run_all --track a

# 全トラック（実画像 OCR 込み。リポジトリ直下に ndlocr-lite 配置が必要）
uv run python -m benchmarks.run_all --track all --report-md docs/benchmarks.md
```

## 注意事項

- 合成コーパスによる再現評価であり、あらゆる商用書籍・実スキャン文書での精度を保証するものではありません。
- `benchmarks/results/` は実行時に生成される出力ディレクトリです。
