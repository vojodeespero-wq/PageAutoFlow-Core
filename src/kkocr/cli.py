"""
PageAutoFlow-Core CLI エントリポイント

オープンソースコア単体で以下の操作を実行できる軽量コマンドラインツール:
- info        : バージョン・実行環境・連携モジュール状態を表示
- inspect-pdf : PDF のページ数・テキスト層（サーチャブル判定）を解析
- verify      : 出力ファイル（PDF / EPUB / Markdown / TXT）の [PAF-v2] 照合タグをローカル検証
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import sys
from typing import Any, Dict, List, Optional

from kkocr.constants import APP_NAME, get_bundle_dir
from kkocr.pdf_inspector import inspect_pdf
from kkocr.verifier import VerificationStatus, verify_file

CORE_VERSION = "0.1.0"


def _cmd_info(as_json: bool) -> int:
    bundle_dir = get_bundle_dir()
    ndlocr_dir = bundle_dir / "ndlocr-lite"
    info: Dict[str, Any] = {
        "name": f"{APP_NAME}-Core",
        "version": CORE_VERSION,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "ndlocr_lite_detected": ndlocr_dir.is_dir(),
    }
    if as_json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"{info['name']} v{info['version']}")
        print(f"Python: {info['python']} ({info['platform']})")
        print(f"ndlocr-lite detected: {'yes' if info['ndlocr_lite_detected'] else 'no'}")
    return 0


def _cmd_inspect_pdf(pdf_path: Path, as_json: bool) -> int:
    if not pdf_path.is_file():
        print(f"エラー: PDFファイルが見つかりません: {pdf_path}", file=sys.stderr)
        return 1
    result = inspect_pdf(str(pdf_path))
    data: Dict[str, Any] = {
        "pdf_path": result.pdf_path,
        "total_pages": result.total_pages,
        "pages_with_text": result.pages_with_text,
        "total_char_count": result.total_char_count,
        "has_images": result.has_images,
        "pdf_type": result.pdf_type,
        "is_searchable": result.is_searchable,
    }
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"File: {result.pdf_path}")
        print(f"Pages: {result.total_pages} (with text: {result.pages_with_text})")
        print(f"Type: {result.pdf_type} (searchable={result.is_searchable})")
        print(f"Total chars: {result.total_char_count}")
    return 0


def _cmd_verify(target_path: Path, as_json: bool) -> int:
    res = verify_file(str(target_path))
    status = res.get("status")
    status_str = status.value if isinstance(status, VerificationStatus) else str(status)
    output: Dict[str, Any] = {
        "file_path": res.get("file_path"),
        "format": res.get("format"),
        "status": status_str,
        "valid": bool(res.get("valid", False)),
        "doc_id": res.get("doc_id"),
        "date": res.get("date"),
        "label": res.get("label"),
        "detected_via": res.get("detected_via") or [],
        "error": res.get("error"),
    }
    if as_json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"File: {output['file_path']}")
        print(f"Status: {output['status']} (valid={output['valid']})")
        if output["doc_id"]:
            print(f"Doc ID: {output['doc_id']} (date={output['date']})")
        if output["detected_via"]:
            print(f"Detected via: {', '.join(output['detected_via'])}")
        if output["error"]:
            print(f"Note: {output['error']}")

    if status == VerificationStatus.FILE_ERROR:
        return 2
    return 0 if output["valid"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pageautoflow-core",
        description="PageAutoFlow-Core CLI（PDF解析・署名照合・環境確認）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="環境情報とバージョンを表示する")
    p_info.add_argument("--json", action="store_true", help="JSON形式で出力する")

    p_inspect = sub.add_parser("inspect-pdf", help="PDFのページ数とテキスト層を解析する")
    p_inspect.add_argument("path", type=Path, help="解析対象のPDFファイルパス")
    p_inspect.add_argument("--json", action="store_true", help="JSON形式で出力する")

    p_verify = sub.add_parser("verify", help="出力ファイルの [PAF-v2] 照合タグを検証する")
    p_verify.add_argument("path", type=Path, help="検証対象のファイルパス（PDF / EPUB / MD / TXT）")
    p_verify.add_argument("--json", action="store_true", help="JSON形式で出力する")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "info":
        return _cmd_info(as_json=args.json)
    if args.command == "inspect-pdf":
        return _cmd_inspect_pdf(args.path, as_json=args.json)
    if args.command == "verify":
        return _cmd_verify(args.path, as_json=args.json)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
