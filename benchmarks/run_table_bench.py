"""
Track A2: 表復元・非表誤検出抑止ベンチマーク実行器
"""
from __future__ import annotations

import statistics
import time
from typing import Any, Callable, Dict, List, Tuple

from benchmarks.baselines import (
    run_table_coord_only,
    run_table_pageautoflow_full,
    run_table_plain_text,
)
from benchmarks.dataset_generator import TableBenchCase, generate_table_dataset
from benchmarks.metrics import compute_cell_f1, compute_teds

TableMethodFn = Callable[..., List[str]]

METHODS: List[Tuple[str, str, TableMethodFn]] = [
    ("plain_text", "表復元なし (テキストのみ)", run_table_plain_text),
    ("coord_only", "座標クラスタリングのみ (視覚OFF)", run_table_coord_only),
    ("pageautoflow_full", "PageAutoFlow フル表復元 (視覚+座標)", run_table_pageautoflow_full),
]


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return s[idx]


def run_table_benchmark(seed: int = 42) -> Dict[str, Any]:
    """Track A2 の全ケースを実行し、手法別・カテゴリ別集計を返す。"""
    cases: List[TableBenchCase] = generate_table_dataset(seed=seed)
    pos_cases = [c for c in cases if not c.is_negative]
    neg_cases = [c for c in cases if c.is_negative]

    summary: Dict[str, Any] = {
        "track": "A2_table_recovery",
        "seed": seed,
        "num_cases": len(cases),
        "num_positive": len(pos_cases),
        "num_negative": len(neg_cases),
        "methods": {},
    }

    for key, label, fn in METHODS:
        per_case: List[Dict[str, Any]] = []
        by_cat: Dict[str, List[Dict[str, Any]]] = {}

        for case in cases:
            t0 = time.perf_counter()
            pred_tables = fn(
                case.lines,
                case.page_w,
                case.page_h,
                case.baseline_thickness,
                case.gray_image,
                case.table_blocks,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            if case.is_negative:
                rejected = 1.0 if len(pred_tables) == 0 else 0.0
                rec = {
                    "case_id": case.case_id,
                    "category": case.category,
                    "description": case.description,
                    "is_negative": True,
                    "num_pred_tables": len(pred_tables),
                    "rejected": rejected,
                    "teds": rejected,
                    "teds_struct": rejected,
                    "cell_f1": rejected,
                    "span_acc": rejected,
                    "latency_ms": elapsed_ms,
                }
            else:
                best_teds = 0.0
                best_struct = 0.0
                best_f1 = 0.0
                best_span = 0.0
                for pt in pred_tables:
                    t_val = compute_teds(pt, case.gold_html, structure_only=False)
                    if t_val >= best_teds:
                        best_teds = t_val
                        best_struct = compute_teds(pt, case.gold_html, structure_only=True)
                        f1_d = compute_cell_f1(pt, case.gold_html)
                        best_f1 = f1_d["f1"]
                        best_span = f1_d["span_acc"]

                rec = {
                    "case_id": case.case_id,
                    "category": case.category,
                    "description": case.description,
                    "is_negative": False,
                    "num_pred_tables": len(pred_tables),
                    "rejected": 0.0,
                    "teds": best_teds,
                    "teds_struct": best_struct,
                    "cell_f1": best_f1,
                    "span_acc": best_span,
                    "latency_ms": elapsed_ms,
                }

            per_case.append(rec)
            by_cat.setdefault(case.category, []).append(rec)

        pos_recs = [r for r in per_case if not r["is_negative"]]
        neg_recs = [r for r in per_case if r["is_negative"]]
        lats = [r["latency_ms"] for r in per_case]

        cat_agg: Dict[str, Dict[str, float]] = {}
        for cat, items in sorted(by_cat.items()):
            cat_agg[cat] = {
                "count": float(len(items)),
                "teds": statistics.mean(x["teds"] for x in items),
                "teds_struct": statistics.mean(x["teds_struct"] for x in items),
                "cell_f1": statistics.mean(x["cell_f1"] for x in items),
                "span_acc": statistics.mean(x["span_acc"] for x in items),
                "detected_rate": statistics.mean(1.0 if x["num_pred_tables"] > 0 else 0.0 for x in items),
                "median_ms": statistics.median(x["latency_ms"] for x in items),
            }

        worst_pos = sorted(pos_recs, key=lambda r: (r["teds"], r["teds_struct"]))[:5]
        summary["methods"][key] = {
            "label": label,
            "overall": {
                "teds": statistics.mean(r["teds"] for r in pos_recs) if pos_recs else 0.0,
                "teds_struct": statistics.mean(r["teds_struct"] for r in pos_recs) if pos_recs else 0.0,
                "cell_f1": statistics.mean(r["cell_f1"] for r in pos_recs) if pos_recs else 0.0,
                "span_acc": statistics.mean(r["span_acc"] for r in pos_recs) if pos_recs else 0.0,
                "non_table_rejection": statistics.mean(r["rejected"] for r in neg_recs) if neg_recs else 1.0,
                "median_ms": statistics.median(lats),
                "p95_ms": _percentile(lats, 0.95),
            },
            "by_category": cat_agg,
            "worst_cases": worst_pos,
            "cases": per_case,
        }

    return summary
