# PageAutoFlow-Core

[日本語 README](README.md)

[![Get it from Microsoft Store](https://img.shields.io/badge/Microsoft%20Store-Get%20PageAutoFlow-0078D4?style=for-the-badge&logo=microsoft&logoColor=white)](https://apps.microsoft.com/detail/9NK70R1P0PSX?hl=en-US&gl=US&cid=github_readme)
[![Website](https://img.shields.io/badge/Website-pageautoflow.espevo.com-06B6D4?style=for-the-badge)](https://pageautoflow.espevo.com/)

**PageAutoFlow-Core** is the open-source layout analysis, reading-order restoration, visual table reconstruction, multi-format document conversion, and privacy-preserving verification engine powering **PageAutoFlow**.

All parsing, document generation, and signature verification run locally without sending document content to external servers.

---

## Key Capabilities

### 1. Layout Analysis, Reading Order, and Table Reconstruction
- Restores complex multi-column reading order (H-XYCut++) across horizontal, vertical, and mixed layouts.
- Reconstructs bordered, borderless, and complex tables using visual grid analysis and cell-level rescue.
- Suppresses false table detections on equations, prose, and figure regions.

### 2. Multi-Format Document Builders
- **Markdown**: Structured Markdown with extracted figures (`image/`), headings, and tables.
- **Searchable PDF & A4 Typeset PDF**: Transparent OCR text layer PDFs and lightweight typeset PDFs with TOC outlines.
- **EPUB 3.0**: Both reflowable EPUB for e-readers and fixed-layout EPUB preserving original page geometry.

### 3. Auditable Privacy & Traceability Verification
- Generates local HMAC-SHA256 verification tags (`[PAF-v2]`) using a device-local key and per-document `nonce`.
- Never embeds PC hostnames, OS usernames, or hardware IDs into output files.
- Open source so third parties can directly audit the privacy and verification behavior.

---

## Quick Start

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --dev

# Run unit tests
uv run python -m pytest

# Reproduce Track A benchmarks (reading order & table reconstruction, no OCR weights required)
uv run python -m benchmarks.run_all --track a

# Try the CLI
uv run pageautoflow-core info
uv run pageautoflow-core inspect-pdf sample.pdf
uv run pageautoflow-core verify output.pdf
```

---

## Scope & Desktop App

This repository contains the open-source **core analysis, conversion, verification, and benchmark suite** under **Apache License 2.0**.

If you need the guided 5-step desktop GUI, automated browser/screen page capture, spread splitting, and packaged Windows binaries (EXE / MSIX), see the commercial desktop edition of **PageAutoFlow**.

- **Microsoft Store (Windows 10 / 11 64-bit)**: https://apps.microsoft.com/detail/9NK70R1P0PSX?hl=en-US&gl=US&cid=github_readme
- **Website & Docs**: https://pageautoflow.espevo.com/

---

## Limitations & Responsible Use

- **OCR Engine**: Live image OCR inference (`ocr_engine.py`, Benchmark Track B/C) requires separately installing [ndlocr-lite](https://github.com/ndl-lab/ndlocr-lite) (CC BY 4.0).
- **No Universal Guarantee**: Accuracy and behavior are not guaranteed across all document layouts or scan qualities.
- **Verification & Protection Limits**: `[PAF-v2]` tags verify authorship and detect tampering only on devices holding the same secret key and cannot identify an author without that key. Watermarks and metadata can be stripped by re-conversion tools. PDF edit locks act as a deterrent in compliant viewers only. Windows DPAPI protects keys against offline theft, not malware running under the same user account.
- **Compliance**: Use strictly within applicable copyright exceptions (such as private use) or on documents you have the right to process, and comply with all service terms.

---

## License

Licensed under the **Apache License 2.0**. See [LICENSE](LICENSE), [NOTICE](NOTICE), and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
