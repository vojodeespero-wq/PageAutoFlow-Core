"""
Track B: 実画像 End-to-End OCR 比較ベンチマーク実行器

同一の ndlocr-lite 推論結果 (XML + 画像) を共有し、
「素の ndlocr-lite 出力 (.txt)」と「PageAutoFlow 構造化出力 (Markdown)」を公平比較する。
"""
from __future__ import annotations

import json
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List

from benchmarks.baselines import run_e2e_pageautoflow_markdown, run_e2e_raw_ndlocr_txt
from benchmarks.dataset_generator import generate_e2e_dataset
from benchmarks.metrics import (
    character_error_rate,
    compute_anchor_order_tau,
    compute_heading_f1,
    compute_teds,
    extract_headings_from_markdown,
    extract_tables_from_markdown,
)
from kkocr.ocr_engine import OCREngine


def _evaluate_page_output(page_meta: Dict[str, Any], pred_text: str) -> Dict[str, Any]:
    """1 ページ分の出力テキストを正解メタデータに対して採点する。"""
    cer = character_error_rate(pred_text, page_meta["gold_text"], strip_markup=True)
    anchor_tau, anchor_recall, anchor_hits = compute_anchor_order_tau(
        pred_text, page_meta.get("anchors", [])
    )

    gold_headings = [(int(lvl), str(txt)) for lvl, txt in page_meta.get("headings", [])]
    pred_headings = extract_headings_from_markdown(pred_text)
    h_scores = compute_heading_f1(pred_headings, gold_headings)

    gold_tables: List[str] = page_meta.get("gold_tables", [])
    pred_tables = extract_tables_from_markdown(pred_text)
    if gold_tables:
        t_scores: List[float] = []
        ts_scores: List[float] = []
        for gt in gold_tables:
            best_t = max((compute_teds(pt, gt, structure_only=False) for pt in pred_tables), default=0.0)
            best_ts = max((compute_teds(pt, gt, structure_only=True) for pt in pred_tables), default=0.0)
            t_scores.append(best_t)
            ts_scores.append(best_ts)
        table_teds = statistics.mean(t_scores)
        table_teds_struct = statistics.mean(ts_scores)
    else:
        table_teds = 1.0 if not pred_tables else 0.0
        table_teds_struct = table_teds

    return {
        "page_id": page_meta["page_id"],
        "category": page_meta["category"],
        "has_gold_table": bool(gold_tables),
        "cer": cer,
        "anchor_tau": anchor_tau,
        "anchor_recall": anchor_recall,
        "anchor_hits": anchor_hits,
        "heading_text_f1": h_scores["text_f1"],
        "heading_level_f1": h_scores["exact_level_f1"],
        "table_teds": table_teds,
        "table_teds_struct": table_teds_struct,
        "num_pred_tables": len(pred_tables),
    }


def _aggregate_variant(page_records: List[Dict[str, Any]]) -> Dict[str, float]:
    """バリアント単位で主要指標を集計する。"""
    tbl_pages = [r for r in page_records if r["has_gold_table"]]
    return {
        "num_pages": float(len(page_records)),
        "cer": statistics.mean(r["cer"] for r in page_records) if page_records else 0.0,
        "anchor_tau": statistics.mean(r["anchor_tau"] for r in page_records) if page_records else 0.0,
        "anchor_recall": statistics.mean(r["anchor_recall"] for r in page_records) if page_records else 0.0,
        "heading_text_f1": statistics.mean(r["heading_text_f1"] for r in page_records) if page_records else 0.0,
        "heading_level_f1": statistics.mean(r["heading_level_f1"] for r in page_records) if page_records else 0.0,
        "table_teds": statistics.mean(r["table_teds"] for r in tbl_pages) if tbl_pages else 0.0,
        "table_teds_struct": statistics.mean(r["table_teds_struct"] for r in tbl_pages) if tbl_pages else 0.0,
    }


def run_e2e_benchmark(
    seed: int = 42,
    work_root: str | Path | None = None,
) -> Dict[str, Any]:
    """Track B (クリーン版 + スキャン劣化版) の実画像 OCR 比較ベンチマークを実行する。"""
    tmp_obj = None
    if work_root is None:
        tmp_obj = tempfile.TemporaryDirectory(prefix="paf_bench_e2e_")
        base_dir = Path(tmp_obj.name)
    else:
        base_dir = Path(work_root)
        base_dir.mkdir(parents=True, exist_ok=True)

    try:
        dataset_dir = base_dir / "dataset"
        manifest_path = generate_e2e_dataset(dataset_dir, seed=seed)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        engine = OCREngine()
        preload_t0 = time.perf_counter()
        engine.ensure_preloaded()
        preload_sec = time.perf_counter() - preload_t0

        results: Dict[str, Any] = {
            "track": "B_e2e_real_ocr",
            "seed": seed,
            "preload_sec": preload_sec,
            "variants": {},
        }

        for variant_name, vdata in manifest["variants"].items():
            images_dir = Path(vdata["images_dir"])
            pages_meta: List[Dict[str, Any]] = vdata["pages"]
            ocr_out_dir = base_dir / f"ocr_{variant_name}"
            ocr_out_dir.mkdir(parents=True, exist_ok=True)
            post_work_dir = base_dir / f"post_{variant_name}"
            post_work_dir.mkdir(parents=True, exist_ok=True)

            tracemalloc.start()
            t0 = time.perf_counter()
            engine.run_ocr_on_directory(str(images_dir), str(ocr_out_dir))
            ocr_sec = time.perf_counter() - t0
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            raw_records: List[Dict[str, Any]] = []
            paf_records: List[Dict[str, Any]] = []
            post_t0 = time.perf_counter()

            for page_meta in pages_meta:
                stem = Path(page_meta["filename"]).stem
                img_path = images_dir / page_meta["filename"]
                txt_path = ocr_out_dir / f"{stem}.txt"
                xml_path = ocr_out_dir / f"{stem}.xml"

                raw_txt = run_e2e_raw_ndlocr_txt(txt_path)
                raw_records.append(_evaluate_page_output(page_meta, raw_txt))

                paf_md = run_e2e_pageautoflow_markdown(xml_path, img_path, post_work_dir) if xml_path.exists() else ""
                paf_records.append(_evaluate_page_output(page_meta, paf_md))

            post_sec = time.perf_counter() - post_t0
            n_pages = max(1, len(pages_meta))

            results["variants"][variant_name] = {
                "num_pages": len(pages_meta),
                "ocr_sec_total": ocr_sec,
                "ocr_sec_per_page": ocr_sec / n_pages,
                "post_sec_total": post_sec,
                "post_sec_per_page": post_sec / n_pages,
                "peak_python_mb": peak_bytes / (1024.0 * 1024.0),
                "methods": {
                    "raw_ndlocr": {
                        "label": "素の ndlocr-lite 出力 (.txt)",
                        "overall": _aggregate_variant(raw_records),
                        "pages": raw_records,
                    },
                    "pageautoflow_e2e": {
                        "label": "PageAutoFlow 構造化出力 (Markdown)",
                        "overall": _aggregate_variant(paf_records),
                        "pages": paf_records,
                    },
                },
            }

        return results
    finally:
        if tmp_obj is not None:
            tmp_obj.cleanup()
