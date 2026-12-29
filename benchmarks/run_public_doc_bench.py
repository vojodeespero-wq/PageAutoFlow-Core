"""
Track C: 公開実文書アサーション評価ベンチマーク実行器
"""
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from benchmarks.baselines import run_e2e_pageautoflow_markdown, run_e2e_raw_ndlocr_txt
from benchmarks.track_c.assertions import evaluate_page_assertions
from benchmarks.track_c.fetch_corpus import (
    DEFAULT_CACHE_DIR,
    DEFAULT_REGISTRY_PATH,
    prepare_track_c_images,
)
from kkocr.ocr_engine import OCREngine


def _aggregate_method(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = sum(r["total"] for r in records)
    passed = sum(r["passed"] for r in records)
    by_type: Dict[str, Dict[str, int]] = {}
    for r in records:
        for atype, counts in r["by_type"].items():
            b = by_type.setdefault(atype, {"passed": 0, "total": 0})
            b["passed"] += counts["passed"]
            b["total"] += counts["total"]
    return {
        "passed": passed,
        "total": total,
        "pass_rate": (float(passed) / float(total)) if total > 0 else 1.0,
        "by_type": by_type,
        "pages": records,
    }


def run_public_doc_benchmark(
    registry_path: str | Path = DEFAULT_REGISTRY_PATH,
    cache_dir: str | Path = DEFAULT_CACHE_DIR,
) -> Dict[str, Any]:
    """Track C 公開実文書ベンチマークを実行し、集計結果を返す。"""
    entries = prepare_track_c_images(registry_path=registry_path, cache_dir=cache_dir)
    if not entries:
        return {
            "track": "C_public_docs",
            "num_pages": 0,
            "methods": {},
            "skipped_docs": [],
        }

    with tempfile.TemporaryDirectory(prefix="paf_bench_c_") as tmp_str:
        base_dir = Path(tmp_str)
        img_in_dir = base_dir / "images"
        ocr_out_dir = base_dir / "ocr"
        post_work_dir = base_dir / "post"
        img_in_dir.mkdir(parents=True, exist_ok=True)
        ocr_out_dir.mkdir(parents=True, exist_ok=True)
        post_work_dir.mkdir(parents=True, exist_ok=True)

        for e in entries:
            src_img = Path(e["image_path"])
            shutil.copy2(src_img, img_in_dir / src_img.name)

        engine = OCREngine()
        preload_t0 = time.perf_counter()
        engine.ensure_preloaded()
        preload_sec = time.perf_counter() - preload_t0

        t0 = time.perf_counter()
        engine.run_ocr_on_directory(str(img_in_dir), str(ocr_out_dir))
        ocr_sec = time.perf_counter() - t0

        raw_recs: List[Dict[str, Any]] = []
        paf_recs: List[Dict[str, Any]] = []
        post_t0 = time.perf_counter()

        for e in entries:
            img_path = img_in_dir / Path(e["image_path"]).name
            stem = img_path.stem
            txt_path = ocr_out_dir / f"{stem}.txt"
            xml_path = ocr_out_dir / f"{stem}.xml"

            raw_txt = run_e2e_raw_ndlocr_txt(txt_path)
            r_eval = evaluate_page_assertions(raw_txt, e["assertions"])
            r_eval.update({
                "doc_id": e["doc_id"],
                "title": e["title"],
                "license": e["license"],
                "source_url": e["source_url"],
                "category": e["category"],
                "page": e["page"],
            })
            raw_recs.append(r_eval)

            paf_md = run_e2e_pageautoflow_markdown(xml_path, img_path, post_work_dir) if xml_path.exists() else ""
            p_eval = evaluate_page_assertions(paf_md, e["assertions"])
            p_eval.update({
                "doc_id": e["doc_id"],
                "title": e["title"],
                "license": e["license"],
                "source_url": e["source_url"],
                "category": e["category"],
                "page": e["page"],
            })
            paf_recs.append(p_eval)

        post_sec = time.perf_counter() - post_t0

    n_pages = max(1, len(entries))
    return {
        "track": "C_public_docs",
        "registry_path": str(registry_path),
        "num_pages": len(entries),
        "preload_sec": preload_sec,
        "ocr_sec_per_page": ocr_sec / n_pages,
        "post_sec_per_page": post_sec / n_pages,
        "methods": {
            "raw_ndlocr": {
                "label": "素の ndlocr-lite 出力 (.txt)",
                **_aggregate_method(raw_recs),
            },
            "pageautoflow_e2e": {
                "label": "PageAutoFlow 構造化出力 (Markdown)",
                **_aggregate_method(paf_recs),
            },
        },
    }
