"""
Track C: 公開 PDF 取得・SHA-256 検証・PNG レンダリングユーティリティ

実 PDF バイナリは Git 管理せず、`registry.json` の公式 URL から
ローカルキャッシュ（`benchmarks/track_c/cache/`）へ取得・検証する。
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

import pypdfium2 as pdfium


DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parent / "registry.json"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / "cache"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def load_registry(registry_path: Path | str = DEFAULT_REGISTRY_PATH) -> Dict[str, Any]:
    return json.loads(Path(registry_path).read_text(encoding="utf-8"))


def download_and_verify_pdf(
    doc: Dict[str, Any],
    pdf_cache_dir: Path,
    *,
    timeout_sec: int = 30,
) -> Path:
    """公開 PDF をダウンロード（またはキャッシュ再利用）し、SHA-256 が指定済みなら検証する。"""
    pdf_cache_dir.mkdir(parents=True, exist_ok=True)
    local_path = pdf_cache_dir / f"{doc['doc_id']}.pdf"
    expected_sha = str(doc.get("sha256", "")).strip().lower()

    if local_path.exists():
        if not expected_sha or _sha256_file(local_path) == expected_sha:
            return local_path

    url = str(doc.get("url", "")).strip()
    if not url:
        raise ValueError(f"PDF URL が未設定です: {doc['doc_id']}")

    req = urllib.request.Request(url, headers={"User-Agent": "PageAutoFlow-Benchmark/1.0"})
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        data = resp.read()
    local_path.write_bytes(data)

    actual_sha = _sha256_file(local_path)
    if expected_sha and actual_sha != expected_sha:
        raise ValueError(
            f"SHA-256 不一致 ({doc['doc_id']}): expected={expected_sha}, actual={actual_sha}"
        )
    return local_path


def render_pdf_pages(
    pdf_path: Path,
    page_numbers_1idx: List[int],
    out_img_dir: Path,
    doc_id: str,
    dpi: float = 180.0,
) -> Dict[int, Path]:
    """指定 1-indexed ページ群を PNG 画像へレンダリングして辞書で返す。"""
    out_img_dir.mkdir(parents=True, exist_ok=True)
    scale = dpi / 72.0
    rendered: Dict[int, Path] = {}

    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        total = len(pdf)
        for pno in page_numbers_1idx:
            if pno < 1 or pno > total:
                raise IndexError(f"{doc_id}: ページ番号 {pno} が範囲外 (1..{total})")
            out_path = out_img_dir / f"{doc_id}_p{pno:04d}.png"
            if not out_path.exists():
                page = pdf[pno - 1]
                bitmap = page.render(scale=scale)
                pil_img = bitmap.to_pil().convert("RGB")
                pil_img.save(out_path, format="PNG")
            rendered[pno] = out_path
    finally:
        pdf.close()

    return rendered


def prepare_track_c_images(
    registry_path: Path | str = DEFAULT_REGISTRY_PATH,
    cache_dir: Path | str = DEFAULT_CACHE_DIR,
) -> List[Dict[str, Any]]:
    """
    レジストリ内の全公開 PDF を取得・レンダリングし、
    ベンチマーク実行用のページエントリ配列を返す。
    """
    registry = load_registry(registry_path)
    cache_root = Path(cache_dir)
    pdf_dir = cache_root / "pdfs"
    img_dir = cache_root / "images"
    entries: List[Dict[str, Any]] = []

    for doc in registry.get("documents", []):
        doc_id = str(doc["doc_id"])
        local_pdf = doc.get("local_path")
        pdf_path = Path(local_pdf) if local_pdf else download_and_verify_pdf(doc, pdf_dir)
        dpi = float(doc.get("dpi", 180.0))
        page_defs = doc.get("pages", [])
        page_nums = [int(p["page"]) for p in page_defs]
        rendered_map = render_pdf_pages(pdf_path, page_nums, img_dir, doc_id, dpi=dpi)

        for pdef in page_defs:
            pno = int(pdef["page"])
            entries.append({
                "doc_id": doc_id,
                "title": str(doc.get("title", doc_id)),
                "license": str(doc.get("license", "")),
                "source_url": str(doc.get("url", "")),
                "category": str(pdef.get("category", "public_doc")),
                "page": pno,
                "image_path": str(rendered_map[pno]),
                "assertions": list(pdef.get("assertions", [])),
            })

    return entries
