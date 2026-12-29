"""
PageAutoFlow 比較ベンチマーク 統合 CLI エントリポイント

使用例:
  uv run python -m benchmarks.run_all --track a
  uv run python -m benchmarks.run_all --track all --report-md docs/benchmarks.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional

from benchmarks.report_generator import (
    collect_env_metadata,
    generate_markdown_report,
    write_markdown_report,
)
from benchmarks.run_e2e_bench import run_e2e_benchmark
from benchmarks.run_public_doc_bench import run_public_doc_benchmark
from benchmarks.run_reading_order_bench import run_reading_order_benchmark
from benchmarks.run_table_bench import run_table_benchmark


def main(argv: Optional[list[str]] = None) -> int:
    # 英語 Windows 環境 (cp1252) での日本語ログ出力による UnicodeEncodeError を防止
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="PageAutoFlow 段組み・表復元 比較ベンチマーク")
    parser.add_argument(
        "--track",
        choices=["a", "a1", "a2", "b", "c", "all", "all_with_c"],
        default="a",
        help="実行するトラック (a=A1+A2, a1=読み順, a2=表, b=実画像E2E, c=公開実文書, all=A+B, all_with_c=A+B+C)",
    )
    parser.add_argument(
        "--custom-manifest",
        type=str,
        default=None,
        help="Track C 用のカスタムレジストリ JSON パス（省略時は benchmarks/track_c/registry.json）",
    )
    parser.add_argument("--seed", type=int, default=42, help="合成データ生成の乱数シード")
    parser.add_argument(
        "--out-json",
        type=str,
        default="benchmarks/results/latest_results.json",
        help="詳細 JSON 結果の出力先パス",
    )
    parser.add_argument(
        "--report-md",
        type=str,
        default="benchmarks/results/latest_report.md",
        help="Markdown レポートの出力先パス",
    )
    parser.add_argument(
        "--work-dir",
        type=str,
        default=None,
        help="Track B の生成画像・OCR中間結果を残す作業ディレクトリ（省略時は一時領域）",
    )
    args = parser.parse_args(argv)

    env = collect_env_metadata()
    track_a1: Optional[Dict[str, Any]] = None
    track_a2: Optional[Dict[str, Any]] = None
    track_b: Optional[Dict[str, Any]] = None
    track_c: Optional[Dict[str, Any]] = None

    if args.track in ("a", "a1", "all", "all_with_c"):
        print("[Benchmark] Track A1 (段組み・読み順復元) を実行中...")
        track_a1 = run_reading_order_benchmark(seed=args.seed)
        for _, mdata in track_a1["methods"].items():
            ov = mdata["overall"]
            print(
                f"  - {mdata['label']}: tau={ov['kendall_tau']:.3f}, "
                f"exact={ov['exact_match']*100:.1f}%, med={ov['median_ms']:.2f}ms"
            )

    if args.track in ("a", "a2", "all", "all_with_c"):
        print("[Benchmark] Track A2 (表復元・非表抑止) を実行中...")
        track_a2 = run_table_benchmark(seed=args.seed)
        for _, mdata in track_a2["methods"].items():
            ov = mdata["overall"]
            print(
                f"  - {mdata['label']}: TEDS={ov['teds']:.3f}, "
                f"Struct={ov['teds_struct']:.3f}, NegRej={ov['non_table_rejection']*100:.1f}%, "
                f"med={ov['median_ms']:.2f}ms"
            )

    if args.track in ("b", "all", "all_with_c"):
        print("[Benchmark] Track B (実画像 End-to-End OCR) を実行中...")
        track_b = run_e2e_benchmark(seed=args.seed, work_root=args.work_dir)
        for vname, vdata in track_b["variants"].items():
            print(f"  [{vname}] OCR={vdata['ocr_sec_per_page']:.2f}s/p, Post={vdata['post_sec_per_page']:.3f}s/p")
            for _, mdata in vdata["methods"].items():
                ov = mdata["overall"]
                print(
                    f"    - {mdata['label']}: CER={ov['cer']:.3f}, "
                    f"anchor_tau={ov['anchor_tau']:.3f}, TEDS={ov['table_teds']:.3f}"
                )

    if args.track in ("c", "all_with_c"):
        print("[Benchmark] Track C (公開実文書アサーション評価) を実行中...")
        if args.custom_manifest:
            track_c = run_public_doc_benchmark(registry_path=args.custom_manifest)
        else:
            track_c = run_public_doc_benchmark()
        for _, mdata in track_c.get("methods", {}).items():
            print(
                f"  - {mdata['label']}: pass={mdata['passed']}/{mdata['total']} "
                f"({mdata['pass_rate']*100:.1f}%)"
            )

    payload = {
        "env": env,
        "track_a1": track_a1,
        "track_a2": track_a2,
        "track_b": track_b,
        "track_c": track_c,
    }
    json_path = Path(args.out_json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md = generate_markdown_report(
        env, track_a1=track_a1, track_a2=track_a2, track_b=track_b, track_c=track_c
    )
    report_path = write_markdown_report(args.report_md, md)
    print(f"[Benchmark] JSON 出力: {json_path}")
    print(f"[Benchmark] レポート出力: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
