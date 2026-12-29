"""
pytest 共通設定
"""
import os
import sys
from pathlib import Path

# src を sys.path の先頭に追加
src_dir = Path(__file__).resolve().parent.parent / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

# Windows uv 仮想環境での Tkinter / Tcl 初期化パスの設定（Tclはフォワードスラッシュを要求）
if sys.platform == "win32":
    base_tcl = os.path.join(sys.base_prefix, "tcl", "tcl8.6").replace("\\", "/")
    base_tk = os.path.join(sys.base_prefix, "tcl", "tk8.6").replace("\\", "/")
    if os.path.exists(base_tcl):
        os.environ["TCL_LIBRARY"] = base_tcl
    if os.path.exists(base_tk):
        os.environ["TK_LIBRARY"] = base_tk

