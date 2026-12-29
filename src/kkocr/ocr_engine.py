"""
PageAutoFlow - ndlocr-lite 連携およびテキスト・Markdown整形エンジン
"""
import glob
import io
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from kkocr.constants import DIR_TEMP_CAPTURES, get_bundle_dir
from kkocr.i18n import t
from kkocr.logger import get_logger
from kkocr.markdown_builder import build_structured_markdown, is_cjk_char

logger = get_logger("kkocr.ocr_engine")


def get_ndlocr_paths() -> Tuple[Path, Path]:
    """
    ndlocr-lite のディレクトリと ocr.py のパスを取得する。
    PyInstaller による exe 化後（sys._MEIPASS）でも通常実行時でも正しく解決する。
    """
    ndl_dir = get_bundle_dir() / "ndlocr-lite"
    ocr_script = ndl_dir / "src" / "ocr.py"
    return ndl_dir, ocr_script


def clean_and_format_page_text(raw_text: str, merge_paragraphs: bool = True) -> str:
    """
    1ページ分のプレーンテキストをクリーンアップ・整形する。
    """
    import re
    from kkocr.md_layout_utils import _is_repetitive_token_hallucination

    re_repeat_garbage = re.compile(r"^([^\s…‥ー―─\-・\.0-9０-９]{1,4})\1{3,}$")
    lines = [line.strip() for line in raw_text.splitlines()]
    lines = [
        line
        for line in lines
        if line
        and "Google Chrome" not in line
        and "Microsoft Edge" not in line
        and "Mozilla Firefox" not in line
        and not re_repeat_garbage.match(line)
        and not _is_repetitive_token_hallucination(line)
    ]
    if not lines:
        return ""

    if not merge_paragraphs:
        return "\n".join(lines)

    paragraphs: List[str] = []
    current_para = lines[0]
    opening_punct = set("([{（［｛〈《「『【")
    closing_punct = set(",.;:!?%)]}、。，．！？：；）］｝〉》」』】％")

    for nxt in lines[1:]:
        prev_ch = current_para[-1] if current_para else ""
        first_ch = nxt[0] if nxt else ""

        is_sentence_end = prev_ch in "。！？!?」』】）)"

        if nxt.startswith("　") or nxt.startswith("    "):
            paragraphs.append(current_para)
            current_para = nxt.lstrip()
            continue

        if is_sentence_end:
            paragraphs.append(current_para)
            current_para = nxt
            continue

        need_space = (
            bool(prev_ch and first_ch)
            and not is_cjk_char(prev_ch)
            and not is_cjk_char(first_ch)
            and prev_ch not in opening_punct
            and first_ch not in closing_punct
            and (prev_ch.isalnum() or prev_ch in "'\"")
        )

        if need_space:
            current_para += " " + nxt
        else:
            current_para += nxt

    if current_para:
        paragraphs.append(current_para)

    return "\n\n".join(paragraphs)


class OCREngine:
    """ndlocr-lite を呼び出して OCR を実行するクラス（プリロード・インプロセス常駐キャッシュ対応）"""

    def __init__(self):
        self.is_running = False
        self.current_proc: Optional[subprocess.Popen] = None
        self.stopped_by_user = False
        self._preload_lock = threading.Lock()
        self.is_preloaded = False
        self.is_preloading = False

    def stop(self) -> None:
        """OCR処理を緊急中断する"""
        self.stopped_by_user = True
        self.is_running = False
        if self.current_proc and self.current_proc.poll() is None:
            try:
                self.current_proc.terminate()
            except Exception as e:
                logger.debug("OCRサブプロセス terminate 例外: %s", e)
            try:
                self.current_proc.kill()
            except Exception as e:
                logger.debug("OCRサブプロセス kill 例外: %s", e)

    @staticmethod
    def _build_ocr_args(ndl_src: Path, image_dir: Optional[str] = None, output_dir: Optional[str] = None):
        """ndlocr-lite 用の設定オブジェクトを構築する（絶対パス解決により安全なインプロセス実行を保証）"""
        ndl_src_abs = ndl_src.resolve()

        class Args:
            sourcedir = str(Path(image_dir).resolve()) if image_dir else None
            sourceimg = None
            sourcepdf = None
            output = str(Path(output_dir).resolve()) if output_dir else None
            viz = False
            pdf_output = None
            pdf_render_dpi = 150.0
            pdf_page_output = True
            pdf_visible_text = False
            det_weights = str(ndl_src_abs / "model" / "deim-s-1024x1024-261124.onnx")
            det_classes = str(ndl_src_abs / "config" / "ndl.yaml")
            det_score_threshold = 0.2
            det_conf_threshold = 0.25
            det_iou_threshold = 0.2
            det_overlap_threshold = 0.9
            simple_mode = False
            rec_weights30 = str(ndl_src_abs / "model" / "parseq-ndl-24x256-30-tiny-499epoch-261124.onnx")
            rec_weights50 = str(ndl_src_abs / "model" / "parseq-ndl-24x384-50-tiny-278epoch-261124.onnx")
            rec_weights = str(ndl_src_abs / "model" / "parseq-ndl-24x768-100-tiny-153epoch-261124.onnx")
            rec_classes = str(ndl_src_abs / "config" / "NDLmoji.yaml")
            table_weights = str(ndl_src_abs / "model" / "tablecenternet_s_800_v3.onnx")
            enable_table_recognition = True
            device = "cpu"
            enable_tcy = True
            json_only = False
            skip_json = True

        return Args()

    def ensure_preloaded(
        self,
        on_status: Optional[Callable[[str, bool], None]] = None,
    ) -> bool:
        """
        OCRモデル（DEIM + PARSEQ×3）をメモリ上に事前ロード＆ウォームアップ推論する。
        すでにプリロード済みの場合は 0.0秒で即座に True を返す。
        """
        if self.is_preloaded:
            return True

        with self._preload_lock:
            if self.is_preloaded:
                return True
            self.is_preloading = True
            try:
                if on_status:
                    on_status(t("ocr.bg_preparing"), False)

                ndl_dir, ocr_script = get_ndlocr_paths()
                if not ocr_script.exists():
                    return False

                ndl_src = (ndl_dir / "src").resolve()
                if str(ndl_src) not in sys.path:
                    sys.path.insert(0, str(ndl_src))

                from ocr import preload_models

                args = self._build_ocr_args(ndl_src)
                preload_models(args, warmup=True)
                self.is_preloaded = True
                if on_status:
                    on_status(t("ocr.ready"), True)
                return True
            except Exception as e:
                logger.warning("OCR preload error: %s", e, exc_info=True)
                return False
            finally:
                self.is_preloading = False

    def preload_async(
        self,
        on_status: Optional[Callable[[str, bool], None]] = None,
    ) -> None:
        """バックグラウンドスレッドで非同期にOCRモデルをプリロード＆ウォームアップする"""
        if self.is_preloaded or self.is_preloading:
            return

        threading.Thread(
            target=self.ensure_preloaded,
            kwargs={"on_status": on_status},
            daemon=True,
            name="ocr-preloader",
        ).start()

    def run_ocr_on_directory(
        self,
        image_dir: str,
        output_dir: str,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
        in_memory_images: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        指定ディレクトリ内の画像を一括で ndlocr-lite に処理させる。
        プリロード済みのインプロセスモデルを使用してロード待ち時間 0.0秒で即時開始する。
        on_progress コールバック: (メッセージ, 現在ページ, 総ページ数)
        """
        ndl_dir, ocr_script = get_ndlocr_paths()
        if not ocr_script.exists():
            raise FileNotFoundError(f"ndlocr-lite が見つかりません: {ocr_script}")

        os.makedirs(output_dir, exist_ok=True)
        self.is_running = True
        self.stopped_by_user = False

        return self._run_in_process_ocr(
            image_dir=image_dir,
            output_dir=output_dir,
            ndl_dir=ndl_dir,
            on_progress=on_progress,
            in_memory_images=in_memory_images,
        )

    def _run_in_process_ocr(
        self,
        image_dir: str,
        output_dir: str,
        ndl_dir: Path,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
        in_memory_images: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        ndlocr-lite をインプロセスで高速実行する（事前ロード済みモデル・インメモリ画像対応）
        """
        ndl_src = (ndl_dir / "src").resolve()
        if str(ndl_src) not in sys.path:
            sys.path.insert(0, str(ndl_src))

        try:
            if not self.is_preloaded:
                if on_progress:
                    on_progress(t("ocr.waiting_init"), 0, 0)
                self.ensure_preloaded()

            from ocr import process
            try:
                from ocr import set_stop_callback
                set_stop_callback(lambda: self.stopped_by_user)
            except ImportError:
                set_stop_callback = None

            args = self._build_ocr_args(ndl_src, image_dir=image_dir, output_dir=output_dir)

            if on_progress:
                on_progress(t("ocr.starting"), 0, 0)

            orig_stdout = sys.stdout
            total_pages = 0

            class StdoutInterceptor(io.TextIOBase):
                def write(self, s):
                    nonlocal total_pages
                    if "[OCR_PROGRESS]" in s and on_progress:
                        parts = s.replace("[OCR_PROGRESS]", "").strip().split()
                        if len(parts) >= 2 and "/" in parts[0]:
                            cur_s, tot_s = parts[0].split("/")
                            try:
                                cur_pg = int(cur_s)
                                total_pages = int(tot_s)
                                pct_s = parts[1]
                                on_progress(t("ocr.processing", cur=cur_pg, tot=total_pages, pct=pct_s), cur_pg, total_pages)
                            except ValueError:
                                pass
                    return len(s)

            try:
                sys.stdout = StdoutInterceptor()
                process(args, in_memory_images=in_memory_images)
            finally:
                sys.stdout = orig_stdout
                if set_stop_callback:
                    try:
                        set_stop_callback(None)
                    except Exception as e:
                        logger.debug("OCR停止コールバック解除例外: %s", e)

            return not self.stopped_by_user
        except (KeyboardInterrupt, Exception) as e:
            # 停止例外またはフラグセット時は正常中断として処理
            if self.stopped_by_user or "OcrInterrupted" in type(e).__name__ or isinstance(e, KeyboardInterrupt):
                self.stopped_by_user = True
                return False
            if on_progress:
                on_progress(f"OCR実行時エラー: {e}", 0, 0)
            return False
        finally:
            self.is_running = False

    def build_combined_text(
        self,
        output_dir: str,
        image_dir: Optional[str] = DIR_TEMP_CAPTURES,
        output_markdown: bool = True,
        insert_page_delimiter: bool = False,
        merge_paragraphs: bool = True,
    ) -> str:
        """
        出力ディレクトリ内の OCR 結果から、構造化 Markdown またはプレーンテキストを生成する。
        """
        xml_files = sorted(glob.glob(os.path.join(output_dir, "*.xml")))
        if output_markdown and xml_files:
            return build_structured_markdown(
                output_dir=output_dir,
                image_dir=image_dir,
                insert_page_delimiter=insert_page_delimiter,
                merge_paragraphs=merge_paragraphs,
            )

        txt_files = sorted(glob.glob(os.path.join(output_dir, "*.txt")))
        all_pages: List[str] = []

        if txt_files:
            for idx, txt_path in enumerate(txt_files, 1):
                try:
                    with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()

                    formatted = clean_and_format_page_text(content, merge_paragraphs=merge_paragraphs)
                    if not formatted.strip():
                        continue

                    if insert_page_delimiter:
                        all_pages.append(f"--- ページ {idx} ---\n{formatted}")
                    else:
                        all_pages.append(formatted)
                except Exception as e:
                    logger.warning("テキスト読み込みエラー (%s): %s", txt_path, e, exc_info=True)
            return "\n\n".join(all_pages)

        # .txt が無い場合でも .xml があれば LINE/@STRING から単純テキストを組み立てる
        if xml_files:
            import xml.etree.ElementTree as ET

            for idx, xml_path in enumerate(xml_files, 1):
                try:
                    tree = ET.parse(xml_path)
                    lines = [
                        (el.get("STRING") or "").strip()
                        for el in tree.getroot().findall(".//LINE")
                        if (el.get("STRING") or "").strip()
                    ]
                    formatted = clean_and_format_page_text(
                        "\n".join(lines), merge_paragraphs=merge_paragraphs
                    )
                    if not formatted.strip():
                        continue
                    if insert_page_delimiter:
                        all_pages.append(f"--- ページ {idx} ---\n{formatted}")
                    else:
                        all_pages.append(formatted)
                except Exception as e:
                    logger.warning("XMLテキスト抽出エラー (%s): %s", xml_path, e, exc_info=True)

        return "\n\n".join(all_pages)


def _format_xml_element_lines(elem: Any, indent_level: int = 0) -> List[str]:
    """XML要素とその属性・テキストを再帰的に属性テキスト行へ整形する。"""
    indent = "  " * indent_level
    attrs = " ".join(f'{k}="{v}"' for k, v in elem.attrib.items())
    header = f"{indent}[{elem.tag}]" + (f" {attrs}" if attrs else "")
    out = [header]
    elem_text = (elem.text or "").strip()
    if elem_text:
        out.append(f"{indent}  TEXT={elem_text}")
    for child in list(elem):
        out.extend(_format_xml_element_lines(child, indent_level + 1))
    return out


def build_ocr_attributes_text(output_dir: str) -> str:
    """
    OCR出力ディレクトリ内の XML（未存在時は TXT）から、
    OCRが検出した全要素の属性情報をそのままテキスト形式で出力する。
    """
    import xml.etree.ElementTree as ET

    if not output_dir or not os.path.isdir(output_dir):
        return ""

    xml_files = sorted(glob.glob(os.path.join(output_dir, "*.xml")))
    sections: List[str] = []

    if xml_files:
        for idx, xml_path in enumerate(xml_files, 1):
            fname = os.path.basename(xml_path)
            try:
                tree = ET.parse(xml_path)
                root = tree.getroot()
                pages = root.findall("PAGE")
                if not pages:
                    pages = [root]
                for p_elem in pages:
                    p_attrs = " ".join(f'{k}="{v}"' for k, v in p_elem.attrib.items())
                    page_head = f"=== [Page {idx}] {fname}" + (f" | {p_attrs}" if p_attrs else "") + " ==="
                    lines = [page_head]
                    for child in list(p_elem):
                        lines.extend(_format_xml_element_lines(child, indent_level=0))
                    sections.append("\n".join(lines))
            except Exception as e:
                logger.warning("OCR属性XML読み込みエラー (%s): %s", xml_path, e, exc_info=True)
                sections.append(f"=== [Page {idx}] {fname} (読み込みエラー: {e}) ===")
        return "\n\n".join(sections)

    txt_files = sorted(glob.glob(os.path.join(output_dir, "*.txt")))
    for idx, txt_path in enumerate(txt_files, 1):
        fname = os.path.basename(txt_path)
        try:
            with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read().strip()
            sections.append(f"=== [Page {idx}] {fname} ===\n{raw}")
        except Exception as e:
            logger.warning("OCR属性TXT読み込みエラー (%s): %s", txt_path, e, exc_info=True)
    return "\n\n".join(sections)


def strip_markdown_to_plain_text(markdown_text: str) -> str:
    """Markdown記法および HTML <table> を除去・展開し、単純テキスト形式へ変換する（OCR元ファイル不在時のフォールバック）。"""
    import html as _html
    import re

    from kkocr.builders.table_renderer_utils import (
        is_html_table_end,
        is_html_table_start,
        parse_any_table_block,
        render_table_to_plain_text,
    )

    lines = str(markdown_text or "").splitlines()
    out_lines: List[str] = []
    idx = 0
    total = len(lines)

    while idx < total:
        line = lines[idx]

        # HTML <table> ブロックをセル内容の読みやすいプレーンテキストへ展開
        if is_html_table_start(line):
            parsed_table, next_idx = parse_any_table_block(lines, idx)
            if parsed_table is not None:
                plain_table = render_table_to_plain_text(parsed_table)
                if plain_table:
                    out_lines.extend(plain_table.splitlines())
                idx = next_idx
                continue

            # 不正な HTML テーブル断片でも生タグが残らないようフォールバック展開
            buf = [line]
            end_idx = idx + 1
            if not is_html_table_end(line):
                while end_idx < total:
                    buf.append(lines[end_idx])
                    if is_html_table_end(lines[end_idx]):
                        end_idx += 1
                        break
                    end_idx += 1
            raw_block = "\n".join(buf)
            raw_block = re.sub(r"<br\s*/?>", " ", raw_block, flags=re.IGNORECASE)
            raw_block = re.sub(r"</tr\s*>", "\n", raw_block, flags=re.IGNORECASE)
            raw_block = re.sub(r"</t[hd]\s*>", " | ", raw_block, flags=re.IGNORECASE)
            stripped_block = _html.unescape(re.sub(r"<[^>]+>", "", raw_block))
            for bl in stripped_block.splitlines():
                cleaned = re.sub(r"\s*\|\s*$", "", bl.strip())
                cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
                if cleaned:
                    out_lines.append(cleaned)
            idx = end_idx
            continue

        idx += 1
        s = line.rstrip()
        # 画像リンク行 (![alt](path)) は除外
        if re.match(r"^\s*!\[[^\]]*\]\([^)]+\)\s*$", s):
            continue
        # 見出し記号 (# ) と引用記号 (> ) を除去
        s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s)
        s = re.sub(r"^\s*>\s?", "", s)
        # 太字・斜体・インラインコード記号を除去
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"`([^`]+)`", r"\1", s)
        out_lines.append(s)

    text = "\n".join(out_lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
