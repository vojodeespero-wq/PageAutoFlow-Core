"""
Track A1: 段組み・読み順復元ベンチマーク実行器
"""
from __future__ import annotations

import statistics
import time
from typing import Any, Callable, Dict, List, Tuple

from benchmarks.baselines import (
    is_ndl_xycut_available,
    run_reading_order_naive,
    run_reading_order_ndl_xycut,
    run_reading_order_pageautoflow,
)
from benchmarks.dataset_generator import ReadingOrderCase, generate_reading_order_dataset
from benchmarks.metrics import (
    column_purity,
    kendall_tau,
    normalized_edit_similarity,
    pairwise_order_accuracy,
)

MethodFn = Callable[..., Tuple[list, Dict[int, int]]]

METHODS: List[Tuple[str, str, MethodFn]] = [
    ("naive_sort", "Naive 座標ソート", run_reading_order_naive),
    ("ndl_xycut", "NDL 標準 XY-Cut", run_reading_order_ndl_xycut),
    ("pageautoflow_hxycut", "PageAutoFlow H-XYCut++", run_reading_order_pageautoflow),
]


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return s[idx]


def run_reading_order_benchmark(seed: int = 42) -> Dict[str, Any]:
    """Track A1 の全ケースを実行し、手法別・カテゴリ別集計を返す。"""
    cases: List[ReadingOrderCase] = generate_reading_order_dataset(seed=seed)
    summary: Dict[str, Any] = {
        "track": "A1_reading_order",
        "seed": seed,
        "num_cases": len(cases),
        "methods": {},
    }

    for key, label, fn in METHODS:
        if key == "ndl_xycut" and not is_ndl_xycut_available():
            print("[Benchmark] ndlocr-lite 未検出のため 'ndl_xycut' ベースラインをスキップします。")
            continue
        per_case: List[Dict[str, Any]] = []
        by_cat: Dict[str, List[Dict[str, Any]]] = {}

        for case in cases:
            t0 = time.perf_counter()
            ordered_lines, col_by_order = fn(
                case.lines,
                case.page_w,
                case.page_h,
                case.is_vertical,
                case.table_blocks,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            pred_ids = [case.id_by_order[ln.order] for ln in ordered_lines]
            pred_col_map = {case.id_by_order[ord_id]: cid for ord_id, cid in col_by_order.items()}

            tau = kendall_tau(pred_ids, case.gold_ids)
            pair_acc = pairwise_order_accuracy(pred_ids, case.gold_ids)
            nes = normalized_edit_similarity(pred_ids, case.gold_ids)
            exact = 1.0 if pred_ids == case.gold_ids else 0.0
            purity = column_purity(pred_col_map, case.gold_col_map)

            rec = {
                "case_id": case.case_id,
                "category": case.category,
                "description": case.description,
                "kendall_tau": tau,
                "pairwise_acc": pair_acc,
                "edit_sim": nes,
                "exact_match": exact,
                "column_purity": purity,
                "latency_ms": elapsed_ms,
            }
            per_case.append(rec)
            by_cat.setdefault(case.category, []).append(rec)

        taus = [r["kendall_tau"] for r in per_case]
        pairs = [r["pairwise_acc"] for r in per_case]
        ness = [r["edit_sim"] for r in per_case]
        exacts = [r["exact_match"] for r in per_case]
        purities = [r["column_purity"] for r in per_case]
        lats = [r["latency_ms"] for r in per_case]

        cat_agg: Dict[str, Dict[str, float]] = {}
        for cat, items in sorted(by_cat.items()):
            cat_agg[cat] = {
                "count": float(len(items)),
                "kendall_tau": statistics.mean(x["kendall_tau"] for x in items),
                "pairwise_acc": statistics.mean(x["pairwise_acc"] for x in items),
                "edit_sim": statistics.mean(x["edit_sim"] for x in items),
                "exact_match": statistics.mean(x["exact_match"] for x in items),
                "column_purity": statistics.mean(x["column_purity"] for x in items),
                "median_ms": statistics.median(x["latency_ms"] for x in items),
            }

        worst = sorted(per_case, key=lambda r: (r["kendall_tau"], r["edit_sim"]))[:5]
        summary["methods"][key] = {
            "label": label,
            "overall": {
                "kendall_tau": statistics.mean(taus),
                "pairwise_acc": statistics.mean(pairs),
                "edit_sim": statistics.mean(ness),
                "exact_match": statistics.mean(exacts),
                "column_purity": statistics.mean(purities),
                "median_ms": statistics.median(lats),
                "p95_ms": _percentile(lats, 0.95),
            },
            "by_category": cat_agg,
            "worst_cases": worst,
            "cases": per_case,
        }

    return summary
