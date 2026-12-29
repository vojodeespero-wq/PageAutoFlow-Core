"""
PageAutoFlow 比較ベンチマーク レポート生成器

実測 JSON 結果から、AGENTS.md の事実性・誇張禁止・一文60文字目安に準拠した
Markdown レポートを生成する。
"""
from __future__ import annotations

import datetime
import os
import platform
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _fmt_pct(val: float) -> str:
    return f"{val * 100.0:.1f}%"


def _fmt_f(val: float, digits: int = 3) -> str:
    return f"{val:.{digits}f}"


def collect_env_metadata() -> Dict[str, str]:
    """再現性確認のための実行環境メタデータを収集する。"""
    return {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": sys.version.split()[0],
        "cpu_count": str(os.cpu_count() or "unknown"),
    }


def generate_markdown_report(
    env: Dict[str, str],
    track_a1: Optional[Dict[str, Any]] = None,
    track_a2: Optional[Dict[str, Any]] = None,
    track_b: Optional[Dict[str, Any]] = None,
    track_c: Optional[Dict[str, Any]] = None,
) -> str:
    """全トラックの実測結果から比較ベンチマークレポート (Markdown) を生成する。"""
    lines: List[str] = []
    lines.append("# PageAutoFlow 段組み復元・表復元 比較ベンチマーク結果")
    lines.append("")
    lines.append("本レポートは独自処理の精度を定量確認する目的で作成した。")
    lines.append("NDL OCR単体とPageAutoFlow後処理を同一条件で比較した。")
    lines.append("")
    lines.append("## 1. 実行環境と再現手順")
    lines.append("")
    lines.append(f"- **実行日時**: {env.get('timestamp', '')}")
    lines.append(f"- **OS**: {env.get('os', '')}")
    lines.append(f"- **Python**: {env.get('python', '')}")
    lines.append(f"- **論理CPU数**: {env.get('cpu_count', '')}")
    lines.append("- **使用モデル**: `ndlocr-lite` 同梱 ONNX モデル（CPU 推論）")
    lines.append("- **テストデータ**: 著作権クリアな決定論的合成コーパス（`seed=42`）")
    lines.append("")
    lines.append("再現コマンドは次の通りである。")
    lines.append("")
    lines.append("```powershell")
    lines.append("uv run python -m benchmarks.run_all --track all --report-md docs/benchmarks.md")
    lines.append("```")
    lines.append("")

    # Track A1
    if track_a1:
        lines.append("## 2. Track A1: 段組み・読み順復元（単体比較）")
        lines.append("")
        lines.append(f"対象は横書き・縦書きの12カテゴリ計 {track_a1['num_cases']} ケースである。")
        lines.append("各行の入力順は横串に並べ替え、段組が崩れた状態から開始した。")
        lines.append("")
        lines.append("| 手法 | Kendall's tau | ペア一致率 | 編集類似度 | 完全一致率 | 列純度 | 中央値(ms) | P95(ms) |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for _, mdata in track_a1["methods"].items():
            ov = mdata["overall"]
            lines.append(
                f"| {mdata['label']} | {_fmt_f(ov['kendall_tau'])} | {_fmt_pct(ov['pairwise_acc'])} "
                f"| {_fmt_f(ov['edit_sim'])} | {_fmt_pct(ov['exact_match'])} "
                f"| {_fmt_pct(ov['column_purity'])} | {_fmt_f(ov['median_ms'], 2)} | {_fmt_f(ov['p95_ms'], 2)} |"
            )
        lines.append("")
        lines.append("### カテゴリ別 Kendall's tau")
        lines.append("")
        method_keys = list(track_a1["methods"].keys())
        header = "| カテゴリ | 件数 | " + " | ".join(track_a1["methods"][k]["label"] for k in method_keys) + " |"
        sep = "| --- | ---: | " + " | ".join("---:" for _ in method_keys) + " |"
        lines.append(header)
        lines.append(sep)
        cats = sorted(track_a1["methods"][method_keys[0]]["by_category"].keys())
        for cat in cats:
            cnt = int(track_a1["methods"][method_keys[0]]["by_category"][cat]["count"])
            vals = " | ".join(
                _fmt_f(track_a1["methods"][k]["by_category"][cat]["kendall_tau"])
                for k in method_keys
            )
            lines.append(f"| `{cat}` | {cnt} | {vals} |")
        lines.append("")

        paf_a1 = track_a1["methods"].get("pageautoflow_hxycut")
        if paf_a1:
            weak = [w for w in paf_a1["worst_cases"] if w["kendall_tau"] < 0.999]
            lines.append("### 苦手・低下ケース（PageAutoFlow H-XYCut++）")
            lines.append("")
            if weak:
                for w in weak:
                    lines.append(
                        f"- `{w['case_id']}` ({w['description']}): "
                        f"tau={_fmt_f(w['kendall_tau'])}, edit_sim={_fmt_f(w['edit_sim'])}"
                    )
            else:
                lines.append("- 本合成スイート全ケースで tau=1.000 を記録した。")
            lines.append("")

    # Track A2
    if track_a2:
        lines.append("## 3. Track A2: 表復元・非表誤検出抑止（単体比較）")
        lines.append("")
        lines.append(
            f"対象は表 {track_a2['num_positive']} ケースと非表 {track_a2['num_negative']} ケースである。"
        )
        lines.append("TEDS は構造と文字の一致度、TEDS-Struct は構造のみの一致度を示す。")
        lines.append("")
        lines.append("| 手法 | TEDS | TEDS-Struct | Cell F1 | Span一致率 | 非表抑止率 | 中央値(ms) | P95(ms) |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for _, mdata in track_a2["methods"].items():
            ov = mdata["overall"]
            lines.append(
                f"| {mdata['label']} | {_fmt_f(ov['teds'])} | {_fmt_f(ov['teds_struct'])} "
                f"| {_fmt_f(ov['cell_f1'])} | {_fmt_pct(ov['span_acc'])} "
                f"| {_fmt_pct(ov['non_table_rejection'])} | {_fmt_f(ov['median_ms'], 2)} | {_fmt_f(ov['p95_ms'], 2)} |"
            )
        lines.append("")
        lines.append("### カテゴリ別 TEDS")
        lines.append("")
        m_keys = list(track_a2["methods"].keys())
        header = "| カテゴリ | 件数 | " + " | ".join(track_a2["methods"][k]["label"] for k in m_keys) + " |"
        sep = "| --- | ---: | " + " | ".join("---:" for _ in m_keys) + " |"
        lines.append(header)
        lines.append(sep)
        cats = sorted(track_a2["methods"][m_keys[0]]["by_category"].keys())
        for cat in cats:
            cnt = int(track_a2["methods"][m_keys[0]]["by_category"][cat]["count"])
            vals = " | ".join(
                _fmt_f(track_a2["methods"][k]["by_category"][cat]["teds"])
                for k in m_keys
            )
            lines.append(f"| `{cat}` | {cnt} | {vals} |")
        lines.append("")

        paf_a2 = track_a2["methods"].get("pageautoflow_full")
        if paf_a2:
            weak = [w for w in paf_a2["worst_cases"] if w["teds"] < 0.99]
            lines.append("### 苦手・低下ケース（PageAutoFlow フル表復元）")
            lines.append("")
            if weak:
                for w in weak:
                    lines.append(
                        f"- `{w['case_id']}` ({w['description']}): "
                        f"TEDS={_fmt_f(w['teds'])}, TEDS-Struct={_fmt_f(w['teds_struct'])}"
                    )
            else:
                lines.append("- 本合成スイートの表全ケースで TEDS=0.99 以上を記録した。")
            lines.append("")

    # Track B
    if track_b:
        lines.append("## 4. Track B: 実画像 End-to-End OCR 比較")
        lines.append("")
        lines.append("同一の `ndlocr-lite` 推論結果（XML・画像）を入力にして比較した。")
        lines.append("CER はHTMLタグとMarkdown記号を除去した可読文字で算出した。")
        lines.append(f"モデル初期ロードおよびウォームアップ所要時間は {_fmt_f(track_b['preload_sec'], 2)} 秒であった。")
        lines.append("")
        for variant_name, vdata in track_b["variants"].items():
            v_label = "クリーン画像" if variant_name == "clean" else "スキャン劣化画像（回転・ノイズ・JPEG）"
            lines.append(f"### 4.{1 if variant_name == 'clean' else 2} {v_label}（{vdata['num_pages']} ページ）")
            lines.append("")
            lines.append(
                f"- OCR 推論速度: {_fmt_f(vdata['ocr_sec_per_page'], 2)} 秒/ページ "
                f"（計 {_fmt_f(vdata['ocr_sec_total'], 2)} 秒）"
            )
            lines.append(
                f"- 構造化後処理速度: {_fmt_f(vdata['post_sec_per_page'], 3)} 秒/ページ "
                f"（Python ピーク割当 {_fmt_f(vdata['peak_python_mb'], 1)} MB）"
            )
            lines.append("")
            lines.append("| 手法 | CER (低良) | アンカー順序 tau | アンカー検出率 | 見出し F1 | 表 TEDS | 表 TEDS-Struct |")
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for _, mdata in vdata["methods"].items():
                ov = mdata["overall"]
                lines.append(
                    f"| {mdata['label']} | {_fmt_f(ov['cer'])} | {_fmt_f(ov['anchor_tau'])} "
                    f"| {_fmt_pct(ov['anchor_recall'])} | {_fmt_f(ov['heading_text_f1'])} "
                    f"| {_fmt_f(ov['table_teds'])} | {_fmt_f(ov['table_teds_struct'])} |"
                )
            lines.append("")

            paf_b = vdata["methods"].get("pageautoflow_e2e")
            if paf_b:
                lines.append("#### ページ別詳細（PageAutoFlow 構造化出力）")
                lines.append("")
                lines.append("| ページ | 種別 | CER | 順序 tau | 見出し F1 | 表 TEDS | 検出表数 |")
                lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
                for pr in paf_b["pages"]:
                    t_str = _fmt_f(pr["table_teds"]) if pr["has_gold_table"] else "-"
                    lines.append(
                        f"| `{pr['page_id']}` | `{pr['category']}` | {_fmt_f(pr['cer'])} "
                        f"| {_fmt_f(pr['anchor_tau'])} | {_fmt_f(pr['heading_text_f1'])} "
                        f"| {t_str} | {pr['num_pred_tables']} |"
                    )
                lines.append("")

    # Track C
    if track_c:
        lines.append("## 5. Track C: 公開実文書アサーション評価")
        lines.append("")
        lines.append(f"対象は公開 PDF から抽出した {track_c.get('num_pages', 0)} ページである。")
        lines.append("同一の `ndlocr-lite` 推論結果上で機械判定アサーションを比較した。")
        lines.append("")
        lines.append("| 手法 | 合格数 | 総数 | 合格率 |")
        lines.append("| --- | ---: | ---: | ---: |")
        for _, mdata in track_c.get("methods", {}).items():
            lines.append(
                f"| {mdata['label']} | {mdata['passed']} | {mdata['total']} | {_fmt_pct(mdata['pass_rate'])} |"
            )
        lines.append("")

        paf_c = track_c.get("methods", {}).get("pageautoflow_e2e")
        raw_c = track_c.get("methods", {}).get("raw_ndlocr")
        if paf_c and paf_c.get("by_type"):
            lines.append("### アサーション種別ごとの合格率")
            lines.append("")
            lines.append("| 種別 | 素の ndlocr-lite (.txt) | PageAutoFlow (Markdown) |")
            lines.append("| --- | ---: | ---: |")
            for atype in sorted(paf_c["by_type"].keys()):
                pc = paf_c["by_type"][atype]
                rc = (raw_c or {}).get("by_type", {}).get(atype, {"passed": 0, "total": pc["total"]})
                r_rate = (rc["passed"] / rc["total"]) if rc["total"] > 0 else 0.0
                p_rate = (pc["passed"] / pc["total"]) if pc["total"] > 0 else 0.0
                lines.append(
                    f"| `{atype}` | {rc['passed']}/{rc['total']} ({_fmt_pct(r_rate)}) "
                    f"| {pc['passed']}/{pc['total']} ({_fmt_pct(p_rate)}) |"
                )
            lines.append("")

        if paf_c and paf_c.get("pages"):
            lines.append("### ページ別出典・ライセンスと結果")
            lines.append("")
            lines.append("| 文書ID | ページ | ライセンス | 種別 | 合格率 |")
            lines.append("| --- | ---: | --- | --- | ---: |")
            for pr in paf_c["pages"]:
                lines.append(
                    f"| `{pr['doc_id']}` | {pr['page']} | {pr['license']} "
                    f"| `{pr['category']}` | {pr['passed']}/{pr['total']} ({_fmt_pct(pr['pass_rate'])}) |"
                )
            lines.append("")

    # 制約と読み方
    sec_no = 6 if track_c else 5
    lines.append(f"## {sec_no}. 制約事項と結果の解釈")
    lines.append("")
    lines.append("- 本ベンチマークは再現性を優先した合成コーパスによる測定である。")
    lines.append("- 実在の商用書籍・雑誌・複雑な手書き表に対する精度を保証しない。")
    lines.append("- Track A1/A2 は理想的な行矩形を用いたアルゴリズム単体評価である。")
    lines.append("- Track B の CER には `ndlocr-lite` の文字認識誤りと表記号由来の差が含まれる。")
    lines.append("- 処理時間とメモリ使用量は実行端末の CPU 性能や負荷により変動する。")
    lines.append("")
    return "\n".join(lines)


def write_markdown_report(path: str | Path, content: str) -> Path:
    """レポートを UTF-8 で保存する。"""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    return out
