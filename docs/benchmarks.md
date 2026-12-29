# PageAutoFlow 段組み復元・表復元 比較ベンチマーク結果

本レポートは独自処理の精度を定量確認する目的で作成した。
NDL OCR単体とPageAutoFlow後処理を同一条件で比較した。

## 1. 実行環境と再現手順

- **実行日時**: 2026-12-28 12:03:10
- **OS**: Windows 11 (AMD64)
- **Python**: 3.12.12
- **論理CPU数**: 8
- **使用モデル**: `ndlocr-lite` 同梱 ONNX モデル（CPU 推論）
- **テストデータ**: 著作権クリアな決定論的合成コーパス（`seed=42`）

再現コマンドは次の通りである。

```powershell
uv run python -m benchmarks.run_all --track all --report-md docs/benchmarks.md
```

## 2. Track A1: 段組み・読み順復元（単体比較）

対象は横書き・縦書きの12カテゴリ計 60 ケースである。
各行の入力順は横串に並べ替え、段組が崩れた状態から開始した。

| 手法 | Kendall's tau | ペア一致率 | 編集類似度 | 完全一致率 | 列純度 | 中央値(ms) | P95(ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Naive 座標ソート | 0.554 | 77.7% | 0.231 | 3.3% | 40.7% | 0.06 | 0.10 |
| NDL 標準 XY-Cut | 0.960 | 98.0% | 0.910 | 80.0% | 40.7% | 16.88 | 56.32 |
| PageAutoFlow H-XYCut++ | 0.988 | 99.4% | 0.961 | 91.7% | 100.0% | 3.67 | 5.86 |

### カテゴリ別 Kendall's tau

| カテゴリ | 件数 | Naive 座標ソート | NDL 標準 XY-Cut | PageAutoFlow H-XYCut++ |
| --- | ---: | ---: | ---: | ---: |
| `asymmetric_sidebar` | 5 | 0.381 | 1.000 | 1.000 |
| `coord_jitter_noise` | 5 | 0.410 | 1.000 | 1.000 |
| `horiz_2col` | 5 | 0.529 | 1.000 | 1.000 |
| `horiz_3col_tight` | 5 | 0.403 | 0.724 | 1.000 |
| `nested_2to3_banner` | 5 | 0.765 | 1.000 | 1.000 |
| `spanning_heading_3col` | 5 | 0.484 | 0.860 | 0.860 |
| `spread_dual_2col` | 5 | 0.353 | 1.000 | 1.000 |
| `two_col_full_callout` | 5 | 0.860 | 1.000 | 1.000 |
| `two_col_short_bullets` | 5 | 0.535 | 1.000 | 1.000 |
| `two_col_with_caption` | 5 | 0.843 | 1.000 | 1.000 |
| `two_col_with_table` | 5 | 0.360 | 0.940 | 1.000 |
| `vertical_2tier` | 5 | 0.728 | 1.000 | 1.000 |

### 苦手・低下ケース（PageAutoFlow H-XYCut++）

- `ro_span_05` (左2段抜き見出し+3段組(v5)): tau=0.840, edit_sim=0.481
- `ro_span_04` (左2段抜き見出し+3段組(v4)): tau=0.848, edit_sim=0.500
- `ro_span_03` (左2段抜き見出し+3段組(v3)): tau=0.857, edit_sim=0.524
- `ro_span_02` (左2段抜き見出し+3段組(v2)): tau=0.869, edit_sim=0.556
- `ro_span_01` (左2段抜き見出し+3段組(v1)): tau=0.886, edit_sim=0.600

## 3. Track A2: 表復元・非表誤検出抑止（単体比較）

対象は表 45 ケースと非表 5 ケースである。
TEDS は構造と文字の一致度、TEDS-Struct は構造のみの一致度を示す。

| 手法 | TEDS | TEDS-Struct | Cell F1 | Span一致率 | 非表抑止率 | 中央値(ms) | P95(ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 表復元なし (テキストのみ) | 0.000 | 0.000 | 0.000 | 0.0% | 100.0% | 0.00 | 0.00 |
| 座標クラスタリングのみ (視覚OFF) | 0.819 | 0.821 | 0.667 | 66.7% | 100.0% | 0.82 | 2.30 |
| PageAutoFlow フル表復元 (視覚+座標) | 1.000 | 1.000 | 1.000 | 100.0% | 100.0% | 9.32 | 15.58 |

### カテゴリ別 TEDS

| カテゴリ | 件数 | 表復元なし (テキストのみ) | 座標クラスタリングのみ (視覚OFF) | PageAutoFlow フル表復元 (視覚+座標) |
| --- | ---: | ---: | ---: | ---: |
| `borderless_whitespace` | 5 | 0.000 | 1.000 | 1.000 |
| `color_band_zebra` | 5 | 0.000 | 1.000 | 1.000 |
| `colspan_header` | 5 | 0.000 | 0.824 | 1.000 |
| `dark_mode_table` | 5 | 0.000 | 1.000 | 1.000 |
| `degraded_dashed_noise` | 5 | 0.000 | 1.000 | 1.000 |
| `multiline_bullets_cell` | 5 | 0.000 | 0.000 | 1.000 |
| `negative_non_table` | 5 | 1.000 | 1.000 | 1.000 |
| `rowspan_colspan_mixed` | 5 | 0.000 | 0.547 | 1.000 |
| `semi_ruled_three_line` | 5 | 0.000 | 1.000 | 1.000 |
| `simple_grid` | 5 | 0.000 | 1.000 | 1.000 |

### 苦手・低下ケース（PageAutoFlow フル表復元）

- 本合成スイートの表全ケースで TEDS=0.99 以上を記録した。

## 4. Track B: 実画像 End-to-End OCR 比較

同一の `ndlocr-lite` 推論結果（XML・画像）を入力にして比較した。
CER はHTMLタグとMarkdown記号を除去した可読文字で算出した。
モデル初期ロードおよびウォームアップ所要時間は 17.42 秒であった。

### 4.1 クリーン画像（8 ページ）

- OCR 推論速度: 1.98 秒/ページ （計 15.85 秒）
- 構造化後処理速度: 0.315 秒/ページ （Python ピーク割当 36.1 MB）

| 手法 | CER (低良) | アンカー順序 tau | アンカー検出率 | 見出し F1 | 表 TEDS | 表 TEDS-Struct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 素の ndlocr-lite 出力 (.txt) | 0.200 | 0.667 | 88.5% | 0.125 | 0.000 | 0.000 |
| PageAutoFlow 構造化出力 (Markdown) | 0.020 | 1.000 | 96.9% | 0.562 | 0.660 | 0.739 |

#### ページ別詳細（PageAutoFlow 構造化出力）

| ページ | 種別 | CER | 順序 tau | 見出し F1 | 表 TEDS | 検出表数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `p01_2col_academic` | `e2e_2col` | 0.000 | 1.000 | 1.000 | - | 0 |
| `p02_3col_span` | `e2e_3col_span` | 0.000 | 1.000 | 0.500 | - | 0 |
| `p03_simple_grid_table` | `e2e_simple_table` | 0.034 | 1.000 | 1.000 | 0.935 | 1 |
| `p04_merged_cell_table` | `e2e_merged_table` | 0.000 | 1.000 | 0.000 | 0.870 | 1 |
| `p05_three_line_table` | `e2e_three_line_table` | 0.075 | 1.000 | 0.000 | 0.516 | 1 |
| `p06_zebra_table` | `e2e_zebra_table` | 0.000 | 1.000 | 1.000 | 0.613 | 1 |
| `p07_2col_mixed_table` | `e2e_mixed_2col_table` | 0.053 | 1.000 | 0.000 | 0.367 | 1 |
| `p08_vertical_2tier` | `e2e_vertical_2tier` | 0.000 | 1.000 | 1.000 | - | 0 |

### 4.2 スキャン劣化画像（回転・ノイズ・JPEG）（8 ページ）

- OCR 推論速度: 2.08 秒/ページ （計 16.66 秒）
- 構造化後処理速度: 0.384 秒/ページ （Python ピーク割当 36.1 MB）

| 手法 | CER (低良) | アンカー順序 tau | アンカー検出率 | 見出し F1 | 表 TEDS | 表 TEDS-Struct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 素の ndlocr-lite 出力 (.txt) | 0.188 | 0.667 | 88.5% | 0.125 | 0.000 | 0.000 |
| PageAutoFlow 構造化出力 (Markdown) | 0.019 | 1.000 | 96.9% | 0.562 | 0.630 | 0.696 |

#### ページ別詳細（PageAutoFlow 構造化出力）

| ページ | 種別 | CER | 順序 tau | 見出し F1 | 表 TEDS | 検出表数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `p01_2col_academic` | `e2e_2col` | 0.000 | 1.000 | 1.000 | - | 0 |
| `p02_3col_span` | `e2e_3col_span` | 0.000 | 1.000 | 0.500 | - | 0 |
| `p03_simple_grid_table` | `e2e_simple_table` | 0.034 | 1.000 | 1.000 | 0.935 | 1 |
| `p04_merged_cell_table` | `e2e_merged_table` | 0.000 | 1.000 | 0.000 | 0.870 | 1 |
| `p05_three_line_table` | `e2e_three_line_table` | 0.037 | 1.000 | 0.000 | 0.000 | 0 |
| `p06_zebra_table` | `e2e_zebra_table` | 0.000 | 1.000 | 1.000 | 0.613 | 1 |
| `p07_2col_mixed_table` | `e2e_mixed_2col_table` | 0.061 | 1.000 | 0.000 | 0.733 | 1 |
| `p08_vertical_2tier` | `e2e_vertical_2tier` | 0.023 | 1.000 | 1.000 | - | 0 |

## 5. Track C: 公開実文書アサーション評価

対象は公開 PDF から抽出した 5 ページである。
同一の `ndlocr-lite` 推論結果上で機械判定アサーションを比較した。

| 手法 | 合格数 | 総数 | 合格率 |
| --- | ---: | ---: | ---: |
| 素の ndlocr-lite 出力 (.txt) | 12 | 20 | 60.0% |
| PageAutoFlow 構造化出力 (Markdown) | 11 | 20 | 55.0% |

### アサーション種別ごとの合格率

| 種別 | 素の ndlocr-lite (.txt) | PageAutoFlow (Markdown) |
| --- | ---: | ---: |
| `heading` | 0/3 (0.0%) | 0/3 (0.0%) |
| `no_table` | 4/4 (100.0%) | 4/4 (100.0%) |
| `order` | 2/4 (50.0%) | 2/4 (50.0%) |
| `present` | 6/7 (85.7%) | 5/7 (71.4%) |
| `table_cell` | 0/2 (0.0%) | 0/2 (0.0%) |

### ページ別出典・ライセンスと結果

| 文書ID | ページ | ライセンス | 種別 | 合格率 |
| --- | ---: | --- | --- | ---: |
| `omnidocbench_2412` | 1 | arXiv (非独占配布ライセンス・評価目的参照) | `public_academic_2col` | 3/4 (75.0%) |
| `omnidocbench_2412` | 6 | arXiv (非独占配布ライセンス・評価目的参照) | `public_academic_complex_table` | 2/5 (40.0%) |
| `stockmark_ocr_2612` | 1 | arXiv (非独占配布ライセンス・評価目的参照) | `public_jp_en_mixed` | 4/5 (80.0%) |
| `stockmark_ocr_2612` | 2 | arXiv (非独占配布ライセンス・評価目的参照) | `public_toc_page` | 1/3 (33.3%) |
| `stockmark_ocr_2612` | 3 | arXiv (非独占配布ライセンス・評価目的参照) | `public_academic_body` | 1/3 (33.3%) |

## 6. 制約事項と結果の解釈

- 本ベンチマークは再現性を優先した合成コーパスによる測定である。
- 実在の商用書籍・雑誌・複雑な手書き表に対する精度を保証しない。
- Track A1/A2 は理想的な行矩形を用いたアルゴリズム単体評価である。
- Track B の CER には `ndlocr-lite` の文字認識誤りと表記号由来の差が含まれる。
- 処理時間とメモリ使用量は実行端末の CPU 性能や負荷により変動する。
