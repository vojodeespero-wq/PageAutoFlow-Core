"""
PageAutoFlow 日本語UIメッセージ辞書
"""
from typing import Dict

JA_TEXTS: Dict[str, str] = {
    # --- 共通 ---
    "app.title": "PageAutoFlow - 電子書籍・PDFの文字起こし＆デジタル文書化ツール",
    "common.close": "閉じる",
    "common.cancel": "キャンセル",
    "common.save": "保存",
    "common.ok": "OK",
    "common.error": "エラー",
    "common.warning": "警告",
    "common.confirm": "確認",
    "common.yes": "はい",
    "common.no": "いいえ",

    # --- 詳細設定ダイアログ (settings_dialog) ---
    "settings.window_title": "詳細設定 — PageAutoFlow",
    "settings.header_title": "⚙ 詳細設定",
    "settings.header_desc": "普段使う設定はタブ1、細かな制御や署名照合はタブ2にまとめています。",
    "settings.tab.basic": "基本設定",
    "settings.tab.advanced": "詳細・セキュリティ",
    "settings.btn.reset_recommended": "🔄 推奨設定に戻す",
    "settings.btn.reset_recommended_tip": "画質・めくり・テキスト整形・セキュリティの各項目を標準の推奨値へ戻します（「保存して適用」を押すまで確定されません）。",
    "settings.btn.save": "✓ 保存して適用",
    "settings.btn.save_tip": "変更した設定を保存し、メイン画面へ反映します。",
    "settings.btn.cancel_tip": "変更を破棄して詳細設定ダイアログを閉じます（Esc）。",

    "settings.sec.quality_browser": "画質・ブラウザ設定（ブラウザモード時）",
    "settings.note.screen_mode_disabled": "※ 現在はデスクトップ画面モードのため、ブラウザ専用の解像度・使用ブラウザ・安全余白は無効です（「最高画質」選択時は最大解像度ディスプレイを使用します）。",
    "settings.lbl.quality_preset": "画質プリセット:",
    "settings.tip.quality_preset": (
        "撮影時の画質を選びます。\n"
        "・標準 (FHD・高速): 1920×1080 / 通常の書籍向け\n"
        "・高精細 (4K): 3840×2160 / 小さな文字や図表向け（ブラウザモード時）\n"
        "・最高画質 (自動最適化): ブラウザモード時は対象に応じて自動最適化、アプリモード時は最大解像度ディスプレイを使用します。\n"
        "・カスタム: 任意の解像度とDPRを個別に指定します（ブラウザモード時）。\n"
        "  ※ 8K相当では DPR 1.0 上限クランプとなり、1枚あたりメモリ約100MBと一時領域の空きが必要です。"
    ),
    "settings.lbl.browser_type": "使用ブラウザ:",
    "settings.tip.browser_type": "ブラウザモード時に起動する専用ブラウザを選びます（デスクトップ画面モード時は無効）。",
    "settings.lbl.auto_max_limit": "自動最適化の上限:",
    "settings.tip.auto_max_limit": "「最高画質 (自動最適化)」選択時に適用する最大解像度の上限です。",
    "settings.lbl.resolution": "解像度:",
    "settings.tip.resolution": (
        "ブラウザの仮想ウィンドウ解像度を指定します（デスクトップ画面モード時は無効）。\n"
        "※ 縦横比が変わる解像度へ変更すると、指定済みのブラウザ範囲は安全のためリセットされます。"
    ),
    "settings.lbl.dpr": "DPR (拡大倍率):",
    "settings.tip.dpr": "デバイスピクセル比（拡大倍率）を指定します。8K解像度選択時は安全上限により 1.0 に制限されます。",
    "settings.note.8k_resource": "※ 最高画質(8K相当)は DPR 1.0 上限・メモリ約100MB/枚・一時領域が必要です（PDF出力時はJPEG品質92で圧縮）。",

    "settings.sec.output": "保存先・テキスト整形",
    "settings.lbl.output_dir": "保存先フォルダ:",
    "settings.tip.output_dir": "PDF・EPUB・Markdown/テキストの標準保存先フォルダを指定します。",
    "settings.btn.browse": "参照...",
    "settings.tip.browse": "保存先フォルダをダイアログから選択します。",
    "settings.sw.merge_para": "段落結合（行末の不自然な改行を結合）",
    "settings.tip.merge_para": "文の途中で折り返された改行を自動でつなぎ、読みやすい段落に整えます。",
    "settings.sw.delimiter": "ページ区切り線 (---) を挿入する",
    "settings.tip.delimiter": "ページとページの境目に区切り線 (---) を挿入して元のページ区切りを分かりやすくします。",

    "settings.sec.appearance": "外観・言語",
    "settings.lbl.theme": "表示スタイル:",
    "settings.tip.theme": (
        "画面の外観テーマを切り替えます。\n"
        "・System: Windowsのダーク/ライト設定に自動連動\n"
        "・Dark: ダークモード / Light: ライトモード"
    ),
    "settings.lbl.language": "表示言語 / Language:",
    "settings.tip.language": "画面の表示言語を切り替えます。\n「保存して適用」を押すとメイン画面にも即時反映されます。",

    "settings.sec.flip": "ページめくり・取り込み制御",
    "settings.lbl.flip_key": "めくり操作:",
    "settings.tip.flip_key": (
        "標準は「自動判定 (推奨)」です。範囲指定時に最適なめくり操作を自動検出します。\n"
        "手動で特定の操作を指定した場合、範囲指定時の自動判定では上書きされません。"
    ),
    "settings.lbl.flip_interval": "めくり待機間隔:",
    "settings.note.flip_interval": "秒（0秒: 描画検知最速めくり / 標準: 0.8秒）",
    "settings.tip.flip_interval": (
        "ページをめくってから次の撮影まで待つ秒数です。\n"
        "0 秒に設定すると「描画検知最速めくり」となり、ページの描画完了と静止を自動検知して待機時間を短縮します。\n"
        "描画が不安定な場合や読み込みが遅い書籍では 0.8 秒以上を設定してください。"
    ),
    "settings.lbl.flip_jitter": "めくり待機振れ幅:",
    "settings.note.flip_jitter": "%（0〜50 / 標準: 0%・ランダムなゆらぎを追加）",
    "settings.tip.flip_jitter": "めくり待機間隔に加えるランダムな振れ幅（0〜50%）です。0%で固定、50%で基準値の±50%の範囲でゆらぎます。",
    "settings.lbl.max_pages": "最大頁数:",
    "settings.note.max_pages": "(0=制限なし)",
    "settings.tip.max_pages": "連続撮影する最大ページ数を指定します。0 のときは最終ページを検知するまで続けます。",
    "settings.lbl.padding": "安全余白:",
    "settings.note.padding": "（ブラウザモード時のみ有効 / 通常は +4 px 推奨）",
    "settings.tip.padding": "選択範囲の四方へ追加する見切れ防止用の余白です（通常は +4 px 推奨）。",
    "settings.note.auto_always_on": "※ 最終ページ自動検知（画面変化がなくなったら自動停止）および開始時の2ページ確認は常に有効です。",

    "settings.sec.security": "セキュリティ・作成元の照合",
    "settings.sw.pdf_protection": "PDF編集ロックを付与（対応ビューワでの編集抑止）",
    "settings.tip.pdf_protection": (
        "閲覧・テキストコピー・印刷を許可しつつ、対応PDFビューワでの編集を抑止します。\n"
        "※ 対応ビューワでの抑止であり、専用ツールによる解除を防ぐものではありません。"
    ),
    "settings.sw.qr_stamp": "可視QRスタンプをPDF右下に印字",
    "settings.tip.qr_stamp": (
        "ONにすると各PDFページ右下に照合用QRコードと文書IDを印字します。\n"
        "OFF時は「Personal Use Only」のみ表示します。"
    ),
    "settings.lbl.key_fingerprint": "現在の照合鍵ID:",
    "settings.tip.key_fingerprint": "このPCのローカル鍵ストアから導出された識別IDです。出力ファイル自体には埋め込まれません。",
    "settings.btn.backup_key": "鍵をバックアップ...",
    "settings.tip.backup_key": "パスフレーズで暗号化した照合鍵ファイル（.pafkey）を書き出します。",
    "settings.btn.restore_key": "鍵を復元...",
    "settings.tip.restore_key": "バックアップ済みの照合鍵ファイル（.pafkey）を取り込みます。",
    "settings.chk.enable_traceability": "出力文書に照合用トークン（[PAF-v2]）を付与する",
    "settings.tip.enable_traceability": "PDFメタデータやEPUB奥付等にランダム文書IDとHMAC照合タグを記録します。PC名や端末IDは含まれません。",
    "settings.lbl.custom_label": "任意ラベル:",
    "settings.placeholder.custom_label": "空欄時は記録しません（最大32文字）",
    "settings.tip.custom_label": "文書に任意の識別ラベルを記録します（最大32文字）。空欄の場合は出力へ記録されません。",
    "settings.note.custom_label_empty": "※ 空欄時は記録しません（最大32文字）",
    "settings.lbl.text_watermark_mode": "テキスト不可視透かし:",
    "settings.tip.text_watermark_mode": "Markdown/テキスト保存時やリフローEPUBでのゼロ幅文字埋め込み方式を選びます。",
    "settings.wm_mode.none": "なし（既定）",
    "settings.wm_mode.tail": "ファイル末尾1箇所のみ",
    "settings.chk.clipboard_watermark": "クリップボードコピー時にも末尾へ不可視透かしを付与する",
    "settings.tip.clipboard_watermark": "既定ではOFFです。ONにするとコピーしたテキスト末尾1箇所にゼロ幅文字を埋め込みます。",
    "settings.note.security": (
        "※ このPC固有の鍵（Windows DPAPI保護）で照合タグを作成します。PC名・端末IDは出力に含めません。\n"
        "※ 悪意ある偽造を防ぐものではなく、作成元の照合と無断配布の抑止を支援します。\n"
        "※ PDF編集ロックは対応ビューワでの抑止であり、専用ツールによる解除を防ぐものではありません。"
    ),
    "settings.btn.verify": "🔍 作成元・署名の照合を実行...",
    "settings.tip.verify": (
        "PDF/EPUB/MD/TXTファイルやクリップボード内の照合用トークン（[PAF-v2]）を読み取り、\n"
        "このPCの照合鍵と一致するかを専用ウィンドウで確認します。"
    ),
    "settings.key_dlg.backup_title": "照合鍵のバックアップ",
    "settings.key_dlg.backup_desc": "バックアップファイルを暗号化するパスフレーズ（8文字以上）を入力してください。",
    "settings.key_dlg.restore_title": "照合鍵の復元",
    "settings.key_dlg.restore_desc": "バックアップファイル（.pafkey）を復号するパスフレーズを入力してください。",
    "settings.key_dlg.passphrase": "パスフレーズ:",
    "settings.key_dlg.passphrase_confirm": "確認用再入力:",
    "settings.key_dlg.err_short": "パスフレーズは8文字以上で入力してください。",
    "settings.key_dlg.err_mismatch": "確認用のパスフレーズが一致しません。",
    "settings.key_dlg.save_title": "照合鍵バックアップの保存先を選択",
    "settings.key_dlg.open_title": "復元する照合鍵バックアップ (.pafkey) を選択",
    "settings.key_dlg.file_type": "PageAutoFlow 照合鍵 (*.pafkey)",
    "settings.key_dlg.backup_done": "照合鍵をバックアップしました:\n{path}",
    "settings.key_dlg.backup_err": "照合鍵のバックアップに失敗しました:\n{err}",
    "settings.key_dlg.overwrite_title": "照合鍵の上書き確認",
    "settings.key_dlg.overwrite_body": "このPCには既に照合鍵が存在します（{fp}）。\nバックアップの鍵で上書きしますか？（既存鍵は .bak として退避されます）",
    "settings.key_dlg.restore_done": "照合鍵を復元しました（新しい鍵ID: {fp}）。",
    "settings.key_dlg.restore_invalid_pass": "パスフレーズが正しくないか、ファイルが破損しています。",
    "settings.key_dlg.restore_err": "照合鍵の復元に失敗しました:\n{err}",

    # --- 変更差分要約 (list_custom_setting_diffs) ---
    "diff.max_res": "最高解像度({lim})",
    "diff.flip": "めくり:{label}",
    "diff.interval": "間隔{val}s",
    "diff.jitter": "振れ幅{val}%",
    "diff.max_pages": "最大{val}頁",
    "diff.ocr_off": "OCRオフ(画像のみ)",
    "diff.qr_stamp": "QRスタンプ",

    # --- gui_services (検証レポート・再整形) ---
    "verify.valid_badge": "【このPCの照合鍵と一致しました】",
    "verify.foreign_badge": "### ⚠️ 【別のPCで作成されたか、記録が書き換えられた可能性があります】",
    "verify.no_token_badge": "### ℹ️ 【照合用トークンが見つかりませんでした】",
    "verify.file_error_badge": "### ❌ 【ファイルを読み込めませんでした】",
    "verify.md.target": "対象",
    "verify.md.format": "形式",
    "verify.md.doc_id": "文書ID (DOC)",
    "verify.md.date": "生成日時 (UTC)",
    "verify.md.label": "任意ラベル (LABEL)",
    "verify.md.key_fp": "現在の照合鍵ID",
    "verify.md.tag": "照合タグ (TAG)",
    "verify.md.tag_match": "HMAC-SHA256 一致",
    "verify.md.tag_mismatch": "現在の鍵と不一致",
    "verify.md.detected_via": "検出元",
    "verify.md.protection": "PDF編集ロック",
    "verify.md.protection_val": "適用済（対応ビューワでの編集抑止）",
    "verify.md.note_label": "補足",
    "verify.md.note_val": "このPCのローカル秘密鍵（DPAPI保護）による照合結果です。悪意ある偽造を防ぐものではありません。",
    "verify.md.foreign_hint": "別のPCで作成したファイルの場合は、元のPCで書き出したバックアップ鍵（.pafkey）を「詳細設定」から復元すると照合できます。",
    "verify.popup.valid_title": "✅ このPCの照合鍵と一致しました",
    "verify.popup.target": "対象: {val}",
    "verify.popup.doc_id": "文書ID: {val}",
    "verify.popup.date": "生成日時: {val}",
    "verify.popup.key_fp": "照合鍵ID: {val}",
    "verify.popup.tag": "照合タグ: {val} (一致)",
    "verify.popup.via": "検出元: {val}",
    "verify.popup.note": "※ このPCのローカル秘密鍵（DPAPI保護）による照合結果です。",
    "verify.default_error": "照合用トークン（[PAF-v2]）を検証できませんでした。",
    "verify.md.result": "検証結果",
    "verify.md.recorded_doc_id": "記録されていた文書ID",
    "verify.popup.warning": "⚠️ 照合結果\n\n{err}",

    "reformat.no_data": "再整形できる撮影済みOCRデータがありません",
    "reformat.running": "ステータス: 文書構造を解析して再整形中...",
    "reformat.mode.ocr_attr": "OCR属性情報",
    "reformat.mode.markdown": "Markdown構造化",
    "reformat.mode.plain": "プレーンテキスト",
    "reformat.done_status": "ステータス: 整形完了 ({mode} 全{cnt}ページ)",
    "reformat.done_toast": "再整形が完了しました（{mode} / {cnt}ページ）",
    "reformat.error_status": "ステータス: 再整形エラー ({err})",

    # --- gui_dialogs ---
    "dialog.verify.choose_title": "検証対象の選択",
    "dialog.verify.choose_body": (
        "📋 クリップボード内に照合用トークン（[PAF-v2]）または不可視透かしの可能性のあるテキストが検出されました。\n\n"
        "【はい】: クリップボードのテキストを照合する\n"
        "【いいえ】: ファイル（PDF / EPUB / MD / TXT）を選択して照合する\n"
        "【キャンセル】: 照合を中止する"
    ),
    "dialog.verify.cb_source_label": "クリップボードのテキスト",
    "dialog.verify.file_title": "作成元・署名の照合を行うファイルを選択",
    "dialog.verify.file_all": "対応全形式 (*.pdf;*.epub;*.md;*.txt)",
    "dialog.verify.status_running": "ステータス: 作成元・署名を照合中...",
    "dialog.verify.status_valid": "ステータス: このPCの照合鍵と一致",
    "dialog.verify.result_title": "作成元・署名の照合結果",
    "dialog.verify.result_valid_head": "✅ このPCの照合鍵と一致しました",
    "dialog.verify.status_foreign": "ステータス: 別PC作成または内容改変の可能性",
    "dialog.verify.result_foreign_head": "⚠ 別のPCで作成されたか、記録が書き換えられた可能性があります",
    "dialog.verify.status_no_token": "ステータス: 照合用トークン未検出",
    "dialog.verify.result_no_token_head": "ℹ 照合用トークンが見つかりませんでした",
    "dialog.verify.status_file_error": "ステータス: ファイル読み込みエラー",
    "dialog.verify.result_file_error_head": "❌ ファイルを読み込めませんでした",
    "dialog.verify.error_msg": "検証処理中にエラーが発生しました:\n{err}",
    "dialog.verify.status_idle": "ステータス: 待機中",

    # --- easy_wizard & steps ---
    "wizard.step.1": "1. 取り込み元",
    "wizard.step.2": "2. めくり方向",
    "wizard.step.3": "3. 範囲・開始",
    "wizard.step.4": "4. 実行中",
    "wizard.step.5": "5. 完了・保存",
    "wizard.source.browser": "Webブラウザ",
    "wizard.source.screen": "PCアプリ・画面",
    "wizard.dir.right": "横書き (左開き / →キー)",
    "wizard.dir.left": "縦書き (右開き / ←キー)",
    "wizard.shortcut.region_px": "範囲 {w}×{h} px",
    "wizard.shortcut.browser_full": "ブラウザ全画面",
    "wizard.shortcut.region_unset": "範囲未指定",
    "wizard.shortcut.spread_suffix": " / 見開き左右分割",
    "wizard.shortcut.summary": "前回の設定: {source} / {direction} / {region}{spread}",

    # Step 1
    "wiz1.page_title": "ステップ 1 / 5：処理対象のウィンドウを指定してください",
    "wiz1.page_sub": "電子書籍や資料を開いたウィンドウをクリックすると、ブラウザかアプリかを自動判定して次に進みます。",
    "wiz1.pick_title": "🎯 処理対象のウィンドウをクリックして特定",
    "wiz1.pick_desc": (
        "取り込みたい電子書籍や資料を開いたウィンドウを、画面上から直接クリックして指定します。\n"
        "・ウィンドウがブラウザの場合：キャプチャ用ブラウザで開くか確認し、開いているタブのURLを引き継いで開きます。\n"
        "・ウィンドウがアプリの場合：そのままアプリモードで処理へ進みます。"
    ),
    "wiz1.btn_pick": "🎯 処理対象のウィンドウをクリックして選択 →",
    "wiz1.target_unselected": "現在の設定: 未選択（上のボタンから処理対象のウィンドウをクリックして選択してください）",
    "wiz1.btn_next": "このまま次へ →",
    "wiz1.shortcut_default": "前回の設定が保存されています",
    "wiz1.btn_shortcut_step3": "⚡ 前回の設定で範囲確認へ →",
    "wiz1.pdf_label": "手元のPDFファイルを直接読み込んで変換したい場合:",
    "wiz1.btn_load_pdf": "📄 既存PDF読込",
    "wiz1.tip_load_pdf": "手元のPDFファイルを読み込み、文字の読み取りや検索できるPDF・電子書籍(EPUB)への変換を行います。",
    "wiz1.summary.browser_tab": "（タブ: {tab}）",
    "wiz1.summary.browser_default": "（専用ブラウザを使用）",
    "wiz1.summary.browser": "現在の設定: 🌐 ブラウザモード {part}",
    "wiz1.summary.screen_target": "（対象: {target}）",
    "wiz1.summary.screen_default": "（上のボタンから対象ウィンドウを選択）",
    "wiz1.summary.screen": "現在の設定: 🖥 アプリモード {part}",

    # Step 2
    "wiz2.page_title": "ステップ 2 / 5：本のページめくり方向を選んでください",
    "wiz2.page_sub": "本の組み方向（開き方）に合わせて、自動で次ページへめくる方向を選びます。",
    "wiz2.custom_flip_banner": "※ 詳細設定で「{flip}」が選択されています（下のカードをクリックすると左右キーへ切り替わります）",
    "wiz2.card_left_title": "📖 縦書き (右開き / ←キー)",
    "wiz2.card_left_body": (
        "右開きで左方向（←キー）へページが進む本です。\n"
        "・小説・新書・文庫本・文芸書\n"
        "・マンガ・縦書きの書籍全般"
    ),
    "wiz2.card_left_diagram": "【めくり方向イメージ（右開き）】\n [ 次のページ ] ◀──( ← 左キーで進む )── [ 今のページ ]",
    "wiz2.card_left_tip": (
        "💡 見分け方：文字が縦書きで、画面の左端クリックまたは\n"
        "   キーボードの「←」キーで次へ進む本はこちらです。"
    ),
    "wiz2.card_right_title": "📘 横書き (左開き / →キー)",
    "wiz2.card_right_body": (
        "左開きで右方向（→キー）へページが進む本です。\n"
        "・横書きのビジネス書・実用書・技術書\n"
        "・学術論文・レポート・雑誌・洋書全般"
    ),
    "wiz2.card_right_diagram": "【めくり方向イメージ（左開き）】\n [ 今のページ ] ──( → 右キーで進む )──▶ [ 次のページ ]",
    "wiz2.card_right_tip": (
        "💡 見分け方：文字が横書きで、画面の右端クリックまたは\n"
        "   キーボードの「→」キーで次へ進む本はこちらです。"
    ),
    "wiz2.selected": "✓ 選択中",
    "wiz2.click_to_select": "クリックして選択",
    "wiz2.note_auto": "※ 最終ページまで自動でめくり、終わると自動停止します（文字認識・段落整形も推奨設定で自動実行）",
    "wiz2.btn_back": "← 戻る",
    "wiz2.btn_next": "次へ：範囲・開始ページを合わせる →",

    # Step 3
    "wiz3.page_title": "ステップ 3 / 5：事前設定の確認と範囲・開始ページの指定",
    "wiz3.page_sub": "設定を確認し、下のボタンから範囲指定 → 開始ページ指定へ進んで連続キャプチャを開始してください。",
    "wiz3.summary_init": "設定: Webブラウザ | 縦書き (右開き / ←キー) | 範囲: 全画面",
    "wiz3.summary_fmt": "設定: {source}  |  {direction}  |  {region}{spread}{custom}",
    "wiz3.summary_spread": "  |  見開き分割 ({order})",
    "wiz3.summary_custom": "  |  詳細: {custom}",
    "wiz3.order_rtl": "右→左",
    "wiz3.order_ltr": "左→右",
    "wiz3.left_title": "1. 読み取り範囲と1ページ目の設定",
    "wiz3.btn_region_browser": "▶ ブラウザで範囲・開始ページを指定して開始",
    "wiz3.btn_region_screen": "▶ 画面の範囲・開始ページを指定して開始",
    "wiz3.guide_browser": (
        "① 必要なら下の「詳細オプション」でOCRや見開き分割を設定します。\n"
        "② 上のボタンを押すと「範囲指定 → 開始ページ指定」の2ステップへ進み、最後にそのまま連続キャプチャを開始します。"
    ),
    "wiz3.guide_screen": (
        "① 必要なら下の「詳細オプション」でOCRや見開き分割を設定します。\n"
        "② 上のボタンを押すと「範囲指定 → 開始ページ指定」の2ステップへ進み、最後にそのまま連続キャプチャを開始します。"
    ),
    "wiz3.browser_tab_default": "対象タブ: 専用ブラウザを開いて本を表示してください",
    "wiz3.browser_tab_fmt": "対象タブ: {tab}",
    "wiz3.btn_refresh_tab": "🔄 同期",
    "wiz3.tip_refresh_tab": "専用ブラウザ上で現在開いているアクティブなタブを再検出して表示を更新します。",
    "wiz3.btn_login_browser": "🌐 専用ブラウザを表示 / 開き直す（ログイン・認証用）",
    "wiz3.tip_login_browser": (
        "本ツール専用のブラウザを前面に表示します（閉じていた場合は開き直します）。\n"
        "2段階認証やCAPTCHAの操作、読みたい本の1ページ目表示を行ったあと、上の「範囲と開始ページを指定」を押してください。"
    ),
    "wiz3.profile_notice": "※ 2段階認証やCAPTCHAは専用ブラウザ上で手動操作してください。認証情報を保存する browser_profile/ は第三者へ共有しないでください。",
    "wiz3.options_toggle": "{prefix} 詳細オプション（見開き分割・OCR設定）",
    "wiz3.sw_split_spread": "📖 見開き左右分割（2ページに分ける）",
    "wiz3.tip_split_spread": "見開き表示を1つの枠で囲み、左右2ページに自動分割して保存します。分割線の位置は範囲指定画面でドラッグ調整できます。",
    "wiz3.tip_spread_order": "左右ページの保存順を指定します。通常は「自動」で右開き＝右→左、左開き＝左→右になります。",
    "wiz3.spread_ratio_fmt": "位置: {pct}%",
    "wiz3.btn_reset_ratio": "50%に戻す",
    "wiz3.sw_enable_ocr": "📝 OCR文字認識を実行（OFFで画像撮影のみ）",
    "wiz3.tip_enable_ocr": "ONで画像から文字を読み取り検索可能なPDFやMarkdownを生成します。OFFにするとOCRを行わず画像のみ保存します。",
    "wiz3.btn_test_single_ocr": "🔍 1ページだけお試し文字読取",
    "wiz3.tip_test_single_ocr": "現在の1ページだけを撮影して文字の読み取り精度を試します。余白や切り出し位置の確認に便利です。",
    "wiz3.right_title": "2. 開始ページ プレビュー確認",
    "wiz3.btn_test_cap": "📷 プレビュー更新",
    "wiz3.preview_empty": "プレビュー未取得\n（左のボタンから範囲と開始ページを指定してください）",
    "wiz3.preview_status_init": "未確認（開始前に1ページ目が映っているか確認できます）",
    "wiz3.btn_start_ocr": "▶ 連続キャプチャ＆OCR開始",
    "wiz3.btn_start_img": "▶ 連続キャプチャ開始（画像のみ）",

    # Step 4
    "wiz4.page_title": "ステップ 4 / 5：自動で撮影と文字の読み取りを実行しています...",
    "wiz4.page_sub": "完了すると自動で次の画面へ進みます。途中で止めたい場合は Esc キーまたは下の停止ボタンを押してください。",
    "wiz4.status_prep": "ステータス: 準備中...",
    "wiz4.badge_idle": "待機中",
    "wiz4.live_note": (
        "撮影中は専用の確認ウィンドウでページ一覧と拡大プレビューを表示します。\n"
        "撮影の停止や不要ページの削除も、そのウィンドウから操作できます。"
    ),
    "wiz4.live_note_ocr": (
        "撮影済み画像から文字を順番に読み取っています。\n"
        "完了すると自動で結果画面へ進みます。しばらくお待ちください。"
    ),
    "wiz4.live_note_busy": (
        "処理を進めています。\n"
        "完了すると自動で次の画面へ進みます。"
    ),
    "wiz4.tip_stop": "💡 途中で止めたいときは Esc キー、または下の「⏹ 処理を停止する」を押してください。",
    "wiz4.btn_stop": "⏹ 処理を停止する (Esc)",

    # Step 5
    "wiz5.page_title": "ステップ 5 / 5：完了しました！お好みの形式で保存してください",
    "wiz5.page_sub": "抽出結果を確認してファイル保存やコピーができます（同じ結果で複数の形式を保存することも可能です）。",
    "wiz5.done_banner": "✅ 文字の読み取りが完了しました！",
    "wiz5.lbl_pdf_fmt": "PDF形式:",
    "wiz5.tip_pdf_fmt": "元のページ画像に検索用テキストを重ねて保存するPDF、抽出した文章をA4用紙に整えたPDF、または画像のみのPDFを選べます。",
    "wiz5.lbl_epub_fmt": "EPUB形式:",
    "wiz5.tip_epub_fmt": "端末に合わせて文字サイズや改行を変えられる形式、または元のページ画像をそのまま表示する固定形式（図版・漫画向け）を選べます。",
    "wiz5.lbl_text_fmt": "テキスト形式:",
    "wiz5.tip_text_fmt": "見出し・段落付きのMarkdown (.md)、装飾なしの単純テキスト (.txt)、またはOCRの属性情報テキスト (.txt) を選べます。",
    "wiz5.btn_save_pdf": "📄 PDFで保存",
    "wiz5.btn_save_epub": "📚 EPUBで保存",
    "wiz5.btn_save_text": "💾 テキストで保存",
    "wiz5.btn_copy": "📋 全文コピー",
    "wiz5.result_label": "読み取り結果のテキスト（確認・編集できます）",
    "wiz5.btn_reformat": "🔄 整形をやり直す",
    "wiz5.tip_reformat": "撮影済みデータから「⚙ 詳細設定」の段落結合・見出し整理ルールをもう一度適用します（再撮影は行いません）。",
    "wiz5.footer_note": "※ PDF・EPUB・テキストの形式は上のメニューから切り替えられます。保存先や段落整形は右上の「⚙ 詳細設定」から変更できます。",
    "wiz5.btn_back": "← 範囲確認に戻る",
    "wiz5.btn_another": "🔄 もう1冊スキャンする",

    # --- gui.py (MainWindow) ---
    "gui.preview_diag_init": "未確認（開始前に1ページ目が映っているか確認できます）",
    "gui.guide_state_init": "案内: 「範囲と開始ページを指定」を押してください",
    "gui.status.idle": "待機中",
    "gui.status.idle_ocr_ready": "待機中 (OCR準備完了)",
    "gui.status.idle_ocr_loading": "待機中 (OCRバックグラウンド準備中...)",
    "gui.status.fmt": "ステータス: {msg}",
    "gui.status.stopped": "待機中 (停止しました)",
    "gui.status.starting": "ステータス: 処理を開始しています...",
    "gui.status.preparing": "準備中...",
    "gui.status.running": "処理中...",
    "gui.status.protection": "画面保護属性が検知されたため取得できません",
    "gui.status.focus_lost": "フォーカス外れのため自動停止しました",
    "gui.status.copied": "ステータス: クリップボードへコピーしました",
    "gui.header.btn_help": "? 操作ガイド",
    "gui.header.tip_help": "操作説明書を開きます（ショートカット: F1）。\nHTML版があればブラウザで、なければ操作説明書.mdを開きます。",
    "gui.header.btn_settings": "⚙ 詳細設定",
    "gui.header.tip_settings": "画質・めくり操作・出力形式・外観テーマ・言語・署名照合などの詳細設定を開きます。",
    "gui.header.tip_settings_diffs_head": "\n\n【変更中の設定】\n・",
    "gui.toast.busy_settings": "処理実行中は詳細設定を変更できません",
    "gui.toast.settings_saved": "詳細設定を保存しました",
    "gui.toast.copied": "クリップボードにコピーしました（無断配布抑止用の不可視署名を付与）",
    "gui.guide.aspect_reset": "⚠ {res} への縦横比変更に伴い、範囲指定をリセットしました",
    "gui.region.px": "範囲: {w}×{h} px",
    "gui.region.unset": "範囲: 未指定",
    "gui.region.browser_full": "範囲: ブラウザ全画面",
    "gui.err.window_pick": "ウィンドウ選択を開始できませんでした:\n{err}",
    "gui.badge.ocr_waiting": "OCR待機中: 全{cnt}頁",
    "gui.badge.ocr_running": "OCR処理中: p.{cur}/{total}",
    "gui.badge.ocr_done": "OCR完了",
    "gui.badge.capturing": "撮影中: p.{page}",
    "gui.diag.page_captured": "[OK] ページ {page} キャプチャ完了 {res}",
    "gui.phase.ocr": "OCR文字認識中",
    "gui.phase.capture": "自動撮影中",
    "gui.phase.busy": "処理実行中",
    "gui.elapsed_fmt": "⏱ 経過 {elapsed}",
    "gui.info.title": "案内",
    "gui.info.no_copy_text": "コピーするOCRテキストがありません。（OCR文字認識をオンにして実行してください）",
    "gui.manual.title": "操作ガイド",
    "gui.manual.not_found": "操作説明書ファイルが見つかりませんでした。\nプロジェクトフォルダ内の「docs/manual.html」または「操作説明書.md」をご確認ください。",
    "gui.manual.open_err": "操作説明書を開けませんでした:\n{err}",

    # --- gui_save_controller ---
    "save.default_filename": "出力ファイル",
    "save.overlay_detail": "出力先: {fname}\nファイルに書き出しています。完了まで数秒お待ちください...",
    "save.btn_saving": "⏳ 保存中...",
    "save.banner_saving": "⏳ {title}（数秒かかる場合があります。そのままお待ちください）",
    "save.err_fmt": "{prefix}: {err}",
    "save.info_no_ocr_attr": "OCR属性情報が見つかりません。先にキャプチャ＆OCRを実行してください。",
    "save.info_no_text": "保存するテキストがありません。（OCR文字認識がオフで実行された場合は「PDFで保存」等をご利用ください）",
    "save.dlg_md": "Markdownを保存",
    "save.ovl_md": "Markdownをファイルに保存中...",
    "save.dlg_ocr_attr": "OCR属性情報テキストを保存",
    "save.ovl_ocr_attr": "OCR属性情報テキストをファイルに保存中...",
    "save.dlg_plain": "単純テキストを保存",
    "save.ovl_plain": "単純テキストをファイルに保存中...",
    "save.toast_ocr_attr": "OCR属性テキスト保存完了（{name}）",
    "save.md_img_note": "・図表画像{cnt}点",
    "save.toast_md": "Markdown保存完了（フォルダ作成: {parent}/{name}{img_note}）",
    "save.toast_plain_prefix": "単純テキスト保存完了",
    "save.toast_text_prefix": "テキスト保存完了",
    "save.done_text": "テキスト保存完了",
    "save.fail_text": "テキスト保存失敗",
    "save.err_text": "保存に失敗しました",
    "save.info_no_render_text": "レンダリングするテキストがありません。先にキャプチャ＆OCRを実行してください。",
    "save.info_no_cap_dir": "キャプチャ画像がありません。先に連続キャプチャを実行してください。",
    "save.info_no_cap_files": "キャプチャ画像が見つかりません。先に連続キャプチャを実行してください。",
    "save.dlg_pdf_rendered": "レンダリング組版PDFを保存",
    "save.ovl_pdf_rendered": "レンダリング組版PDFをファイルに保存中...",
    "save.dlg_pdf_image": "画像PDFを保存",
    "save.ovl_pdf_image": "画像PDFをファイルに保存中...",
    "save.dlg_pdf_search": "サーチャブルPDFを保存",
    "save.ovl_pdf_search": "サーチャブルPDFをファイルに保存中...",
    "save.toast_pdf_rendered": "レンダリング組版PDFを保存しました:\n{path}",
    "save.toast_pdf_image": "画像PDFを保存しました:\n{path}",
    "save.toast_pdf_search": "サーチャブルPDFを保存しました:\n{path}",
    "save.done_pdf": "PDF保存完了",
    "save.fail_pdf": "PDF保存失敗",
    "save.err_pdf": "PDF保存に失敗しました",
    "save.dlg_epub": "EPUB電子書籍を保存",
    "save.ovl_epub": "EPUB電子書籍をファイルに保存中...",
    "save.epub_reflow": "リフロー型",
    "save.epub_fixed": "固定レイアウト型 (画像)",
    "save.toast_epub": "EPUB電子書籍（{mode}）を保存しました:\n{path}",
    "save.done_epub": "EPUB保存完了",
    "save.fail_epub": "EPUB保存失敗",
    "save.err_epub": "EPUB保存に失敗しました",
    "save.warn_pdf_no_ocr": "OCR文字認識がオフのため文字データがありません。\n検索や再配置を行わず、画像のみのPDFとして保存します。",
    "save.warn_epub_no_ocr": "OCR文字認識がオフのため文字データがありません。\n固定レイアウト型（画像）のEPUBとして保存します。",

    # --- gui_pdf_controller ---
    "pdf.busy_toast": "他の処理が実行中です",
    "pdf.dlg_open": "OCR判定を行うPDFファイルを選択",
    "pdf.status_inspecting": "ステータス: PDF解析中...",
    "pdf.inspect_err": "PDFの解析中にエラーが発生しました:\n{err}",
    "pdf.status_analyzed": "ステータス: PDF解析完了 ({label})",
    "pdf.inspect.time_info": (
        "・推定所要時間: 約 {mins} 分（1ページ約6秒）\n"
        "※ 処理中はリアルタイムに進捗と残り時間が表示され、\n"
        "   途中で「⏹ 停止」を押しても、その時点まで完了したページでサーチャブルPDFを出力・保存できます。\n"
    ),
    "pdf.inspect.none_head": "📄 OCR判定結果: テキスト未検出（{name} / 全 {pages} ページ）",
    "pdf.inspect.none_body": (
        "選択されたPDFにはOCRテキストデータが含まれていません。\n\n"
        "・ファイル名: {name}\n"
        "・総ページ数: {pages} ページ\n"
        "・判定: {label}\n"
        "{time_info}\n"
        "--- 解析レポート ---\n"
        "{report}"
    ),
    "pdf.inspect.btn_ocr": "▶ OCRを実行して検索可能PDFを作成",
    "pdf.inspect.has_head": "📄 OCR判定結果: 既存テキスト検出（{name} / 全 {pages} ページ）",
    "pdf.inspect.has_body": (
        "選択されたPDFにはOCRデータが含まれています（{label}）。\n\n"
        "・ファイル名: {name}\n"
        "・総ページ数: {pages} ページ\n"
        "・検出文字数: 約 {chars:,} 文字\n"
        "{time_info}\n"
        "--- 既存テキスト・解析レポート ---\n"
        "{report}"
    ),
    "pdf.inspect.btn_reocr": "▶ 再OCRを実行して検索可能PDFを作成",
    "pdf.inspect.title": "既存PDFの検査結果",
    "pdf.abort_status": "中断",
    "pdf.abort_title": "処理中断 - 部分保存",
    "pdf.abort_body": (
        "OCR処理を中断しました。\n"
        "現在完了している {cnt} ページ分で\n"
        "サーチャブルPDFを出力して保存しますか？\n\n"
        "【出力先】\n{out}"
    ),
    "pdf.abort_done_msg": "完了済みの {cnt} ページでサーチャブルPDFを出力しました:\n{out}",
    "pdf.abort_ovl": "部分サーチャブルPDF ({cnt}頁) をファイルに保存中...",
    "pdf.abort_done_status": "部分PDF保存完了 ({cnt}ページ)",
    "pdf.abort_fail_status": "部分PDF保存失敗",
    "pdf.abort_err_prefix": "部分PDF保存に失敗しました",
    "pdf.done_status": "完了 (サーチャブルPDF生成済: 全 {cnt} ページ)",
    "pdf.done_toast": "サーチャブルPDFを正常に生成・保存しました",
    "pdf.done_title": "処理完了",
    "pdf.done_body": (
        "全 {cnt} ページのOCR処理およびサーチャブルPDF生成が完了しました！\n\n"
        "【出力先】\n{out}\n\n"
        "保存先フォルダを開きますか？"
    ),
    "pdf.extract_status": "ステータス: [PDF展開] {msg}",
    "pdf.stop_status": "待機中 (停止しました)",
    "pdf.render_err": "PDFからページ画像をレンダリングできませんでした。",
    "pdf.remain_min": " (残り約{m}分{s:02d}秒)",
    "pdf.remain_sec": " (残り約{s}秒)",
    "pdf.ocr_progress": "ステータス: [OCR] {cur}/{tot} ページ処理中{remain}",
    "pdf.ocr_start": "ステータス: OCR処理を開始します (全 {cnt} ページ)...",
    "pdf.ocr_runtime_err": "ndlocr-lite の実行中にエラーが発生しました。ログを確認してください。",
    "pdf.md_building": "ステータス: 文書構造を解析してMarkdownを構築中...",
    "pdf.saving_status": "ステータス: ⏳ サーチャブルPDFをファイルに保存中...",
    "pdf.loading_status": "ステータス: PDFを読み込んでいます...",
    "pdf.proc_err": "PDF処理中にエラーが発生しました:\n{err}",
    "pdf.err_stop": "エラー停止",

    # --- gui_pipeline_controller ---
    "pipe.warn_select_region": "先に読み取り範囲を指定してください。",
    "pipe.diag_browser_warn": "[!] 画面内容の取得に注意 ({reason}) | {w}×{h}px",
    "pipe.diag_browser_ok": "[OK] 撮影成功 | 解像度: {w} × {h} px | タブ: {title}",
    "pipe.prot_reason": "対象ウィンドウに画面保護属性（SetWindowDisplayAffinity等）が検知されたため、取得できません。",
    "pipe.prot_diag": "[!] 画面保護属性を検知: 取得できません",
    "pipe.diag_screen_fail": "[!] 画面内容の取得に失敗しました: {reason}",
    "pipe.diag_screen_ok": "[OK] デスクトップ撮影成功 (正常にキャプチャ可能) | 解像度: {w} × {h} px",
    "pipe.warn_capture_title": "画面キャプチャの警告（内容取得エラー）",
    "pipe.diag_cap_err": "[!] 撮影エラー: {err}",
    "pipe.mode_browser": "ブラウザ",
    "pipe.mode_screen": "デスクトップ",
    "pipe.test_cap_8k": "8Kブラウザで最高解像度を調査しテスト撮影中...",
    "pipe.test_cap_mode": "{mode}画面をテスト撮影中...",
    "pipe.single_ocr_done": "1ページOCR完了 ({w}×{h}px)",
    "pipe.single_ocr_err": "OCR実行中にエラーが発生しました: {err}",
    "pipe.single_ocr_running": "ステータス: 1ページお試しOCR実行中...",
    "pipe.single_ocr_pct": "撮影中...",
    "pipe.cap_status": "ステータス: [撮影] {msg}",
    "pipe.cap_pct": "{cur} ページ撮影済み",
    "pipe.ocr_status": "ステータス: [OCR] {msg}",
    "pipe.preview_flip_reverse": "ステータス: めくり方向を反転して再撮影中...",
    "pipe.preview_continue": "ステータス: [撮影] 3ページ目以降を継続撮影中...",
    "pipe.complete_suffix_img": "・画像のみ",
    "pipe.complete_status": "ステータス: 完了 (全 {cnt} ページ{suffix})",
    "pipe.complete_msg_img": "全 {cnt} ページの連続画像キャプチャが完了しました！",
    "pipe.complete_msg_ocr": "全 {cnt} ページのOCR・文書構造化が完了しました！",
    "pipe.partial_err_title": "一部生成エラー",
    "pipe.not_ready_title": "準備未完了",
    "pipe.not_ready_body": "先に「範囲と開始ページを指定」から読み取り範囲と開始ページを確定してください。",
    "pipe.starting_status": "ステータス: 処理を開始しています...",
    "pipe.starting_pct": "準備中",
    "pipe.auto_pdf_ok": "\n\nPDFを自動保存しました:\n{path}",
    "pipe.auto_pdf_err": "\n\n(PDF自動生成エラー: {err})",
    "pipe.auto_epub_ok": "\n\nEPUB電子書籍を自動保存しました:\n{path}",
    "pipe.auto_epub_err": "\n\n(EPUB自動生成エラー: {err})",
    "pipe.no_images": "キャプチャ画像がありませんでした。",
    "pipe.proc_err": "処理中にエラーが発生しました:\n{err}",
    "pipe.review_status": "ステータス: 撮影完了 ({cnt}頁) - ページのサムネイル確認・不要ページ削除中...",
    "pipe.review_pct": "確認中",
    "pipe.no_kept_pages": "待機中 (残すページがありませんでした)",
    "pipe.resuming_status": "ステータス: 整理後の {cnt} ページで処理を開始しています...",
    "pipe.abort_cap_title": "撮影の途中停止",
    "pipe.abort_cap_body": (
        "停止までに {cnt} ページを撮影しました。\n\n"
        "ここまでのページを確認して OCR・保存処理へ進みますか？\n"
        "（「いいえ」を選ぶと待機状態へ戻ります）"
    ),
    "pipe.preview_aborted": "待機中 (開始前プレビューで中止しました)",
    "pipe.review_aborted": "待機中 (ページ確認で中止しました)",

    # --- gui_region_controller ---
    "reg.guide_ready_diag": "[OK] 画面範囲 ({w}×{h}px) 準備完了 | プレビューが開始ページ(表紙)か確認して「開始」を押してください",
    "reg.guide_ready_status": "ステータス: 開始ページ準備完了 (プレビュー確認後「開始」を実行できます)",
    "reg.popup_title": "準備中...",
    "reg.popup_head_browser": "🌐 撮影用ブラウザとページめくりを準備しています",
    "reg.popup_head_screen": "🖥 対象画面とめくり方法を確認しています",
    "reg.popup_desc_browser": (
        "【このあと自動で行われる処理】\n"
        "  1. 撮影用ブラウザの現在ページとめくり方法を確認します\n"
        "  2. 確認が終わると範囲指定画面が開きます\n"
        "  3. 範囲決定後、開始ページを開いてすぐ開始できます\n\n"
        "※ 初回起動や重いページでは数秒〜十数秒かかる場合があります。"
    ),
    "reg.popup_desc_screen": (
        "【このあと自動で行われる処理】\n"
        "  1. 対象ウィンドウの描画状態とめくり方法を確認します\n"
        "  2. 確認が終わると範囲指定画面が開きます"
    ),
    "reg.loading_default": "⏳ 撮影用ブラウザを開いています...",
    "reg.loading_btn": "⏳ 準備中...",
    "reg.new_tab": "新しいタブ（本を開いてください）",
    "reg.tab_untitled": "無題",
    "reg.browser_ready_guide": "✅ 撮影用ブラウザの準備が完了しました（裏で待機中）。このまま次へ進めます。",
    "reg.browser_ready_status": "ステータス: 撮影用ブラウザ準備完了（裏で待機中）",
    "reg.browser_login_guide": "🔐 ログイン・認証が必要です。表示された専用ブラウザでログインし、本を開いた後「[+] ブラウザで範囲と開始ページを指定」を押してください。",
    "reg.browser_login_status": "ステータス: 専用ブラウザでログイン・認証を行ってください",
    "reg.browser_url_guide": "🌐 キャプチャ用ブラウザで対象ページのURLを開きました。ログインやページ表示を確認後「[+] ブラウザで範囲と開始ページを指定」を押してください。",
    "reg.browser_shown_status": "ステータス: キャプチャ用ブラウザ表示中（本を開いたら「範囲と開始ページを指定」を押してください）",
    "reg.browser_shown_guide": "🌐 キャプチャ用ブラウザを表示しました。ログインや読みたい本を開いた後「[+] ブラウザで範囲と開始ページを指定」を押してください。",
    "reg.browser_open_fail": "[!] キャプチャ用ブラウザを開けませんでした。再度お試しください。",
    "reg.browser_err_title": "ブラウザエラー",
    "reg.browser_open_err": "キャプチャ用ブラウザを開けませんでした:\n{err}",
    "reg.browser_bg_loading": "⏳ 撮影用ブラウザを裏側で準備しています...",
    "reg.browser_fg_loading": "⏳ キャプチャ用ブラウザを開いています...",
    "reg.browser_first_open_guide": "🌐 専用ブラウザを開きました。ログインして読みたい本を表示したら、もう一度「[+] ブラウザで範囲と開始ページを指定」を押してください。",
    "reg.select_region_status": "ステータス: 範囲を指定してください（検出方式: {method}）",
    "reg.probe_prepare_page": "⏳ ブラウザの解像度・ページ表示を整えています...",
    "reg.probe_capture_page": "⏳ 現在の画面を取得しています...",
    "reg.probe_flip_fail_title": "ページめくり確認失敗",
    "reg.probe_prepare_selector": "⏳ 範囲指定画面を準備しています...",
    "reg.cap_err_title": "画面取得エラー",
    "reg.browser_cap_err": "ブラウザ画面の取得に失敗しました:\n{err}",
    "reg.browser_connect_fail": "[!] ブラウザに接続できませんでした。再度お試しください。",
    "reg.browser_open_fail2": "[!] 専用ブラウザを開けませんでした。再度お試しください。",
    "reg.browser_fetch_err": "ブラウザから画面を取得できませんでした。\n\n詳細: {err}",
    "reg.prot_title": "画面保護属性を検知",
    "reg.prot_body": "対象ウィンドウに画面保護属性（SetWindowDisplayAffinity等）が検知されたため、デスクトップ画面キャプチャでは取得できません。",
    "reg.vdisp_place": "⏳ 対象ウィンドウを仮想ディスプレイへ配置中...",
    "reg.vdisp_cap": "⏳ 対象画面を取得中 (仮想ディスプレイ)...",
    "reg.vdisp_name": "仮想ディスプレイ",
    "reg.max_disp_placing": "⏳ 最大解像度ディスプレイへ対象ウィンドウを配置中...",
    "reg.max_disp_confirm_title": "最大解像度ディスプレイの使用確認",
    "reg.max_disp_confirm_body": (
        "「最高解像度でキャプチャ」がオンになっています。\n"
        "物理・仮想を問わず最も解像度の大きいディスプレイへ対象ウィンドウを移動・最大化してキャプチャしますか？\n\n"
        "移動先ディスプレイ: {label} ({w} × {h})\n\n"
        "※リフロー型（画面サイズに応じて文字配置が変わる形式）の書籍では、現在のページと異なるレイアウトでキャプチャされます。\n"
        "※「いいえ」を選ぶと、現在のディスプレイのままキャプチャします。"
    ),
    "reg.win_cap": "⏳ 対象画面を取得中 (ウィンドウ)...",
    "reg.pdisp_name": "物理ディスプレイ",
    "reg.pdisp_cap": "⏳ 対象画面を取得中 (物理ディスプレイ)...",
    "reg.target_app_default": "対象アプリ",
    "reg.screen_cap_err": "対象画面の取得に失敗しました:\n{err}",
    "reg.app_probe_loading": "⏳ 対象アプリとめくり方法を確認中...",
    "reg.monitor_cap_err": "対象モニター/ウィンドウの取得に失敗しました:\n{err}",
    "reg.desktop_default": "デスクトップ",
    "reg.target_cap_loading": "⏳ 対象画面を取得中...",
    "reg.win_restore_warn": "対象ウィンドウを元の位置へ戻せませんでした（手動で戻してください）。",
    "reg.diag_start_page_ok": "[OK] 開始予定ページ反映済 | 解像度: {w} × {h} px",
    "reg.status_ready": "ステータス: 準備完了（「開始」を押せます）",
    "reg.status_cancelled": "ステータス: 範囲指定がキャンセルされました",
    "reg.guide_cancelled": "案内: 「範囲を指定」で枠決定 → プレビューで開始ページ確認 → 「開始」",
    "reg.full_screen_paren": "（全画面）",
    "reg.guide_full_set": "[OK] 全画面と開始ページを設定済み",
    "reg.guide_screen_mem": "[OK] 画面範囲 ({w}×{h}px) を記憶 | 対象アプリで表紙（開始ページ）を開いて「準備完了」を押してください",

    # --- window_picker ---
    "picker.guide": "🎯 取り込みたい本（ブラウザやアプリ）のウィンドウの上で左クリックしてください（Esc / 右クリックで中止）",
    "picker.hover_wait": "カーソルを対象ウィンドウへ移動してください...",
    "picker.not_found": "対象ウィンドウが見つかりません（デスクトップ以外のウィンドウ上でクリックしてください）",
    "picker.tag_browser": "🌐 ブラウザ検知",
    "picker.tag_app": "🖥 アプリ検知",
    "picker.confirm_title": "取り込み方式の確認（ブラウザが選択されました）",
    "picker.confirm_head": "🌐 ブラウザウィンドウが選択されました",
    "picker.confirm_target": "対象: {app}（{title}）",
    "picker.confirm_desc": (
        "どちらの方式で取り込みますか？\n"
        "・キャプチャ用ブラウザで開く（推奨）: 対象ウィンドウで開いているタブのURLをコピーし、本ツール専用のキャプチャ用ブラウザでそのURLを開きます。\n"
        "・アプリモードで処理する: 今開いているこのウィンドウの見た目をそのまま連続撮影します。"
    ),
    "picker.btn_browser": "🌐 キャプチャ用ブラウザで開く（推奨）",
    "picker.btn_screen": "🖥 アプリモードで処理する（画面そのままを撮影）",
    "picker.btn_cancel": "✖ 選び直す",

    # --- initial_preview ---
    "iprev.title": "開始前プレビュー確認（最初の2ページ）",
    "iprev.header_title": "📷 開始前プレビュー確認：最初の2画面（めくり方向・範囲の確認）",
    "iprev.spread_info": " ｜ 見開き分割: ON ({order})",
    "iprev.flip_setting": "めくり設定: {desc}{spread}",
    "iprev.header_desc": "左の「1回目」から右の「めくり後（2回目）」へ意図どおり次のページに進んでいるか、文字切れがないかを確認してください。",
    "iprev.warn_prefix": "⚠ 警告: {msg}",
    "iprev.notice_prefix": "💡 注意: {msg}",
    "iprev.ok_msg": "✅ 1回目→2回目のページ変化を確認しました。めくり方向と範囲に問題がなければ「OK：このまま続行」を押してください。",
    "iprev.card1_title": "① 1回目の撮影（開始ページ）",
    "iprev.flip_arrow": "めくり\n➔",
    "iprev.card2_title": "② めくり後の2回目",
    "iprev.btn_cancel": "✖ 中止して設定に戻る",
    "iprev.btn_reverse": "⇄ めくり方向を反転して再撮影 ({key})",
    "iprev.btn_reverse_disabled": "⇄ めくり方向を反転 (単方向キー不可)",
    "iprev.tip_reverse": "めくり方向が逆だった場合、設定を左右反転し（ページが進んでいた場合は1回戻してから）最初の2画面を撮り直します。",
    "iprev.tip_reverse_disabled": "現在選択されているキー（space / pagedown 等）は自動反転に対応していません。「中止して設定に戻る」から変更してください。",
    "iprev.btn_continue": "▶ OK：このまま連続キャプチャを続行",
    "iprev.res_fmt": "解像度: {w} × {h} px",

    # --- capture_review / preview / zoom ---
    "rev.title_single": "テスト撮影プレビュー",
    "rev.title_live": "キャプチャ実行中・結果の確認",
    "rev.title_review": "キャプチャ結果の確認・不要ページの削除",
    "rev.head_review": "📷 キャプチャ完了：ページのサムネイル一覧・不要ページの削除",
    "rev.guide_review": "サムネイルをクリックすると右側で拡大確認できます。不要なページは左上のチェック（または右下のボタン）で選択し、「削除」で除外してください。（※ Shift+クリックで範囲選択、Ctrl+Zで1つ戻す）",
    "rev.btn_delete": "🗑 選択したページを削除 ({cnt}件)",
    "rev.btn_clear_sel": "選択をすべて解除",
    "rev.btn_undo": "↩ 直前の削除を戻す",
    "rev.btn_restore_all": "↩ 全復元",
    "rev.btn_select_suspect": "⚠ 重複・白紙候補を選択 ({cnt}件)",
    "rev.preview_panel_title": "選択中の拡大プレビュー",
    "rev.btn_zoom": "🔍 大きく表示",
    "rev.no_page_selected": "ページ未選択",
    "rev.click_thumb_hint": "サムネイルをクリックすると\n大きく表示されます",
    "rev.btn_prev_page": "◀ 前のページ",
    "rev.btn_next_page": "次のページ ▶",
    "rev.btn_mark_delete": "☑ このページを削除候補にする",
    "rev.btn_unmark_delete": "☐ 削除候補から外す",
    "rev.btn_cancel_back": "✖ 処理を中止して戻る",
    "rev.btn_stop_capture": "⏹ 撮影を停止 (Esc)",
    "rev.btn_stop_esc_only": "⏹ 停止するには [Esc] キーを押してください",
    "rev.btn_stopping": "⏹ 停止中...",
    "rev.badge_delete": "削除候補",
    "rev.badge_dup_blank": "重複・白紙",
    "rev.badge_dup": "重複候補",
    "rev.badge_blank": "白紙候補",
    "rev.empty_live": "撮影されたページがここに順次表示されます...",
    "rev.empty_all_deleted": "すべてのページが削除されました。\n「↩ 削除をやり直す（全復元）」で元に戻せます。",
    "rev.no_pages": "ページがありません",
    "rev.rem_zero": "残り 0 ページ",
    "rev.page_pos": "ページ {cur} / {tot} ({name})",
    "rev.preview_err": "プレビュー表示エラー:\n{err}",
    "rev.head_single": "📷 テスト撮影プレビュー",
    "rev.guide_single": "撮影された画像の内容・画質を確認できます。確認が終わったら「閉じる」を押してください。",
    "rev.unit_page": "1 頁",
    "rev.btn_close_x": "✖ 閉じる",
    "rev.head_init_prev": "🔍 開始前プレビュー確認（最初の2ページ）",
    "rev.checking_cnt": "確認中: {cnt} 頁",
    "rev.guide_live": "撮影されたページが順次追加されます。途中で止める場合は [Esc] キーまたは「⏹ 撮影を停止」を押してください（サムネイルクリックで拡大確認できます）。",
    "rev.guide_live_passthrough": "⚡ 撮影中（クリック透過・映り込み除外中）：連続キャプチャを停止するにはキーボードの [Esc] キーを押してください",
    "rev.summary_review": "撮影: {orig} 頁 ｜ 削除済み: {rem} 頁 ｜ 選択中: {sel} 件 ｜ 残り: {left} 頁",
    "rev.action_ocr": "OCR・文書化へ進む",
    "rev.action_finish": "確定して完了・生成へ進む",
    "rev.btn_proceed": "▶ この {cnt} ページで{action}",
    "rev.btn_no_left": "⚠ 残すページがありません（復元してください）",
    "rev.live_running": "{dot} 自動撮影を実行中{dots}（ライブプレビュー）",
    "rev.live_cnt_max": "撮影中: {cnt} / {max_p} 頁 ｜ ⏱ {elapsed}",
    "rev.live_cnt": "撮影中: {cnt} 頁 ｜ ⏱ {elapsed}",
    "rev.abort_confirm_title": "処理の中止確認",
    "rev.abort_confirm_body": "撮影したページ（残り {cnt} ページ）を破棄して処理を中止しますか？",
    "rev.all_selected_warn": "すべてのページが削除候補に選択されています。\n残すページのチェックを外すか、選択を解除してください。",
    "rev.confirm_del_title": "削除候補の確認",
    "rev.confirm_del_body": "選択中の {sel} ページを削除（除外）して、残り {rem} ページで{action}ますか？\n（「いいえ」を選ぶとレビュー画面に戻ります）",
    "rev.action_ocr_verb": "OCR・文書化へ進み",
    "rev.action_finish_verb": "確定して完了・生成へ進み",
    "rev.prev_ident_head": "⚠ 1回目と2回目で画面が変化していません",
    "rev.prev_ident_body": "めくり方向が逆か、対象画面が入力を受け付けていない可能性があります。下の「めくり方向を反転して再撮影」または「中止して設定に戻る」をお試しください。",
    "rev.prev_notice_head": "⚠ 撮影範囲・分割位置に確認事項があります",
    "rev.prev_notice_body": "{notices}（左右の2ページを確認し、下のボタンから操作してください）",
    "rev.prev_ok_head": "✓ 1回目→2回目のページ変化を確認しました",
    "rev.prev_ok_body": "左の「1回目」から右の「めくり後（2回目）」へ正しく進んでいるか、文字切れがないかを確認してください。",
    "rev.prev_no_change": "変化なし",
    "rev.prev_no_img": "画像を取得できませんでした",
    "rev.prev_res_empty": "解像度: -",
    "rev.zoom_title": "拡大プレビュー",
    "rev.zoom_close": "✖ 閉じる (Esc)",
    "rev.zoom_header": "拡大プレビュー: ページ {cur} / {tot} ({name})",
    "rev.zoom_load_err": "画像を読み込めませんでした",

    # --- region_selector_browser / screen / overlays ---
    "rsel.step1_guide": "ドラッグで読み取り範囲を調整し、「✔ 範囲決定」を押してください（別ページに変える場合は「← 別ページを開き直す」）",
    "rsel.step1_active": "▶ ステップ 1 / 2：読み取り範囲を指定（今ここ）",
    "rsel.step1_done": "✔ ステップ 1 / 2：読み取り範囲（確定済み）",
    "rsel.step2_idle": "ステップ 2 / 2：開始ページを指定",
    "rsel.step2_active": "▶ ステップ 2 / 2：開始ページを指定（今ここ）",
    "rsel.step2_guide": "開始ページを開き、「✔ ここを開始ページにして開始」を押してください",
    "rsel.spread_off": "📖 見開き左右分割: OFF",
    "rsel.spread_on": "📖 見開き左右分割: ON",
    "rsel.tip_spread": "見開き（左右2ページ同時表示）を1つの枠で囲み、中央の分割線で左右2枚の単ページに自動分割します。",
    "rsel.spread_on_status": "※ 枠内のオレンジ破線を左右にドラッグして分割位置を調整できます（現在 {pct}%）",
    "rsel.spread_off_status": "※ 雑誌などの見開き表示を左右2ページに分けて取り込む場合は ON にしてください",
    "rsel.btn_back_live_page": "← 別ページを開き直す",
    "rsel.tip_back_live_page": "実画面の案内バーへ戻り、ブラウザやアプリを直接操作して別のページを開き直します。",
    "rsel.btn_reload": "🔄 最初から開き直す (リロード)",
    "rsel.tip_reload": "スタートURLを再読み込みし、本の表紙・最初のページに戻ります。",
    "rsel.btn_prev": "◀ 前へ",
    "rsel.tip_prev": "前のページへ戻ります。",
    "rsel.btn_next": "次へ ▶",
    "rsel.tip_next": "次のページへ進みます。",
    "rsel.btn_refresh": "🔄 画面再取得 (F5)",
    "rsel.tip_refresh": "ブラウザの現在の画面をキャプチャし直してプレビューを最新状態に更新します（F5キー）。",
    "rsel.btn_login": "🔑 ログイン用ブラウザ",
    "rsel.tip_login": "プレビューにログイン画面等が出ている場合、通常の可視ブラウザを開いて手動ログインできます。",
    "rsel.btn_cancel": "✖ キャンセル (Esc)",
    "rsel.tip_cancel": "範囲変更をキャンセルしてメイン画面に戻ります（Escキー）。",
    "rsel.btn_confirm_region": "✔ 範囲決定 (Enter)",
    "rsel.tip_confirm_region": "現在選択されている範囲を確定し、開始ページ指定（ステップ 2）へ進みます（Enterキー）。",
    "rsel.btn_confirm_start": "✔ 開始ページ決定 (Enter)",
    "rsel.tip_confirm_start": "現在表示されているページをスキャン開始ページとして確定し、メイン画面に戻ります（Enterキー）。",
    "rsel.btn_reselect_region": "← 範囲を選び直す",
    "rsel.tip_reselect_region": "ステップ1に戻り、読み取り範囲のドラッグ選択や微調整をやり直します。",
    "rsel.btn_expand": "⛶ 広げる (+10px)",
    "rsel.tip_expand": "現在選択されている範囲枠を上下左右5pxずつ均等に拡大します。",
    "rsel.btn_shrink": "縮める (-10px)",
    "rsel.tip_shrink": "現在選択されている範囲枠を上下左右5pxずつ均等に縮小します。",
    "rsel.order_auto": "順: 自動",
    "rsel.order_rtl_fixed": "順: 右→左 (固定)",
    "rsel.order_ltr_fixed": "順: 左→右 (固定)",
    "rsel.order_auto_dir": "順: 自動 ({dir})",
    "rsel.tip_order": "左右ページの保存順を切り替えます（自動: めくり方向連動 / 右→左: 縦書き・右開き / 左→右: 横書き・左開き）。",
    "rsel.btn_center_50": "⚖ 中央 50% に戻す",
    "rsel.tip_center_50": "中央分割線の位置を左右ちょうど半分（50%）に戻します。",
    "rsel.err_op_fail": "⚠ 操作失敗",
    "rsel.status_updated_start": "✓ 画面更新完了 ({sec:.1f}秒) [{label} | このページを開始位置にする場合は「決定」]",
    "rsel.status_returned_start": "✓ 開始ページ位置に戻りました ({sec:.1f}秒) [{label}]",
    "rsel.status_updated": "✓ 画面更新完了 ({sec:.1f}秒) [{label}]",
    "rsel.status_no_change": "⚠ 画面変化なし [{label}]（先頭/末尾ページか、操作を受け付けていない可能性があります）",
    "rsel.busy_sending": "⏳ {label} 送信中...",
    "rsel.act_next": "次へ",
    "rsel.act_prev": "前へ",
    "rsel.act_home": "最初のページ(Home)",
    "rsel.reloaded_ok": "✓ 最初のページを開き直しました",
    "rsel.reloading": "⏳ 最初のページを再読み込み中...",
    "rsel.reload_fail": "⚠ 再読み込み失敗",
    "rsel.refreshed_ok": "✓ 画面を最新に更新しました",
    "rsel.refreshing": "⏳ 画面再取得中...",
    "rsel.refresh_fail": "⚠ 再取得失敗",
    "rsel.badge_left_2": "② 左",
    "rsel.badge_left_1": "① 左",
    "rsel.badge_right_1": "① 右",
    "rsel.badge_right_2": "② 右",
    "rsel.badge_confirmed_spread": "✔ 範囲確定済み: {w} × {h} px | 見開き分割 ({dir}, {pct}%)",
    "rsel.badge_sel_spread": "取得範囲: {w} × {h} px | 見開き分割 ({dir}, {pct}%) [Enterで決定]",
    "rsel.badge_confirmed": "✔ 範囲確定済み: {w} × {h} px (X={x}, Y={y})",
    "rsel.badge_sel": "取得範囲: {w} × {h} px (X={x}, Y={y}) [Enterで決定]",
    "rsel.status_confirmed_region": "✔ 範囲確定済み",
    "rsel.status_readjust": "範囲を再調整できます",
    "rsel.bar_step2_live_guide": "実画面を見ながら「◀ 前へ」「次へ ▶」（または ←/→ キー）で開始ページを合わせ、決定を押してください",
    "rsel.bar_btn_home": "⏮ 先頭へ",
    "rsel.bar_sent_fmt": "⚡ {label} を送信しました（合計 {count} 回）",
    "rsel.live_p1_title": "▶ ステップ 1 / 2：範囲指定するページを開く",
    "rsel.live_p1_guide": "ブラウザ／アプリを直接操作して範囲を囲みやすいページを開き、下のボタンを押してください",
    "rsel.live_p1_guide_direct": "対象アプリを直接操作して範囲を囲みやすいページを開き、下のボタンを押してください",
    "rsel.live_p1_next": "⛶ このページで範囲指定する",
    "rsel.live_p1_direct": "⛶ このページで範囲指定する",
    "rsel.live_p2_title": "▶ ステップ 2 / 2：開始ページを開いてキャプチャ開始",
    "rsel.live_p2_guide": "ブラウザ／アプリを直接操作して開始ページ（表紙等）を開き、「ここを開始ページにして開始」を押してください",
    "rsel.live_p2_guide_direct": "対象アプリを直接操作して開始ページ（表紙等）を開き、「ここを開始ページにして開始」を押してください",
    "rsel.live_p2_back": "← 範囲をやり直す",
    "rsel.live_p2_next": "✔ ここを開始ページにして開始",
    "rsel.bar_btn_cancel": "✖ キャンセル",

    "rsel.screen_guide_fmt": "({src}) ドラッグで読み取り範囲を調整し、「✔ 範囲決定」を押してください",
    "rsel.no_window": "指定しない（選択モニター全体をそのまま撮影）",
    "rsel.default_monitor": "モニター 1 (プライマリ) — 1920×1080 (X=0, Y=0)",
    "rsel.method_dlg_title": "画面キャプチャ範囲指定の方法を選択",
    "rsel.method_dlg_head": "画面キャプチャの範囲指定方法を選択",
    "rsel.method_dlg_desc": "通常は方法 1 で画面から直接ドラッグします。仮想ディスプレイや対象ウィンドウの縮小プレビューで囲みたい場合は方法 2 を選んでください。",
    "rsel.method_1_head": "方法 1：デスクトップ画面から直接ドラッグ（標準）",
    "rsel.method_1_btn": "⛶ デスクトップ画面から直接ドラッグ指定",
    "rsel.method_2_head": "方法 2：モニター / ウィンドウを指定して縮小プレビューで囲む（高解像度・仮想ディスプレイ向け）",
    "rsel.method_2_mon": "対象モニター:",
    "rsel.method_2_win": "対象ウィンドウ:",
    "rsel.method_2_refresh": "🔄 更新",
    "rsel.method_2_move_max": "選択したウィンドウを対象モニターへ移動して最大化してから撮影する（4K仮想ディスプレイ等におすすめ）",
    "rsel.method_2_tip": "物理モニター上で開いている電子書籍アプリを、ワンクリックで4K仮想モニター等へ移動・最大化して高解像度プレビュー撮影を行います。",
    "rsel.method_2_btn": "📷 縮小プレビューで範囲指定へ進む",
    "rsel.method_cancel": "キャンセル (Esc)",

    "rsel.ovl_spread_hint": "（見開き左右分割ON：確定後に分割線を微調整できます）",
    "rsel.ovl_normal_hint": "（設定後、表紙・開始ページへ移動できます）",
    "rsel.ovl_drag_hint": "⛶ ドラッグで読み取り範囲を指定{hint} | Esc: キャンセル",
    "rsel.ovl_spread_suffix": " | 見開き分割",
    "rsel.ovl_badge": " 取得範囲: {w} × {h} px{suffix} ",
    "rsel.bar_step2": "▶ ステップ 2 / 2：対象アプリで表紙（開始ページ）を開いて開始",
    "rsel.bar_region_fmt": "設定範囲: {w} × {h} px | ※緑枠の中に開始ページが収まっているか確認して開始してください",
    "rsel.bar_split_pos": "📖 見開き分割位置: {pct}%",
    "rsel.bar_left": "◀ 左へ",
    "rsel.bar_center": "中央 50%",
    "rsel.bar_right": "右へ ▶",
    "rsel.bar_test_cap": "📷 テスト撮影で確認",
    "rsel.bar_tip_test": "表紙へ移動した状態で現在の緑枠内を1枚撮影し、メイン画面のプレビューで確認します。",
    "rsel.bar_reselect": "← 範囲をやり直す",
    "rsel.bar_tip_reselect": "範囲のドラッグ指定をやり直します。",
    "rsel.bar_ready": "✔ ここを開始ページにして開始",
    "rsel.bar_tip_ready": "開始ページへの移動が完了したら押してください。プレビューを更新し、そのまま連続キャプチャを開始します。",

    # --- Settings Quality Presets & Misc UI ---
    "settings.preset.standard": "標準 (FHD・高速)",
    "settings.preset.4k": "高精細 (4K)",
    "settings.preset.max_auto": "最高画質 (自動最適化)",
    "settings.preset.custom": "カスタム",
    "wp.window": "ウィンドウ",
    "gui.status_prefix": "ステータス: {msg}",
    "gui.status.initial_preview": "ステータス: 開始前プレビュー確認中（最初の2画面を確認してください）",
    "gui.pct.checking": "確認中",

    # --- Region / Browser Controller ---
    "reg.err_open_browser_guide": "[!] 専用ブラウザを開けませんでした。再度お試しください。",
    "reg.err_browser_title": "ブラウザエラー",
    "reg.source_url_fail_title": "ページのURLを取得できません",
    "reg.source_url_fail_guide": "[!] 選択したブラウザのURLを取得できませんでした。再度お試しください。",
    "reg.source_url_fail_body": "選択したブラウザのタブからURLを取得できませんでした。\n前回のページを誤って開かないよう、処理を中断しました。\n\n対象のタブを表示したまま、もう一度「範囲を指定」を押してください。\n改善しない場合は、Step 1 で取り込み元を選び直してください。",
    "reg.vdisp_placing": "⏳ 対象ウィンドウを仮想ディスプレイへ配置中...",
    "reg.vdisp_capturing": "⏳ 対象画面を取得中 (仮想ディスプレイ)...",
    "reg.toast_region_set": "範囲 {size} と開始ページを設定し、連続キャプチャを開始します。",
    "reg.guide_region_set": "[OK] 範囲 {size} と開始ページを設定済み",
    "browser.untitled": "無題",
    "browser.disconnected": "未接続",
    "browser.status_connected": "ブラウザ接続完了",
    "browser.status_launched": "ブラウザ起動完了",
    "browser.status_verified": "ブラウザ接続確認",
    "browser.err_launch": "ブラウザ起動エラー: {err}",
    "browser.err_debug_timeout": "ブラウザのデバッグポート接続がタイムアウトしました。",
    "browser.err_firefox_not_found": "Mozilla Firefox が見つかりませんでした。",
    "browser.err_browser_not_found": "Google Chrome / Microsoft Edge / Mozilla Firefox が見つかりませんでした。",
    "browser.err_init": "ブラウザ初期設定エラー: {err}",
    "browser.err_no_tabs": "ブラウザの開いているタブが見つかりません。「[+] 範囲を指定 (ブラウザ画面)」を押してブラウザを起動してください。",
    "browser.err_no_ws_url": "タブの WebSocket デバッグURLが取得できませんでした。",
    "browser.err_empty_screenshot": "空のスクリーンショットデータが返されました。",

    # --- Capture Diagnostics ---
    "diag.flip.left": "← 左キー（縦書き・右開き）",
    "diag.flip.right": "→ 右キー（横書き・左開き）",
    "diag.flip.click_left": "画面左クリック（縦書き・右開き）",
    "diag.flip.click_right": "画面右クリック（横書き・左開き）",
    "diag.flip.swipe_right": "右へスワイプ（左→右 / 縦書き・右開き）",
    "diag.flip.swipe_left": "左へスワイプ（右→左 / 横書き・左開き）",
    "diag.flip.url_page": "URL番号 (+1)",
    "diag.flip.url_page_prev": "URL番号 (-1)",
    "diag.flip.space": "Spaceキー",
    "diag.flip.pagedown": "PageDownキー",
    "diag.edge.top": "上端",
    "diag.edge.bottom": "下端",
    "diag.edge.left": "左端",
    "diag.edge.right": "右端",
    "diag.edge.sep": "・",
    "diag.edge_clip_msg": "{edges}付近に文字や絵が接しています（枠が狭く切れていないかご確認ください）。",
    "diag.seam_overlap_msg": "見開き分割線（中央線）付近に文字や線が重なっている可能性があります。",
    "diag.identical_warn": "1回目と2回目の画像がほぼ同じです（ページがめくれていない可能性があります）。対象画面のフォーカスや、めくりキー（←/→/クリック）が正しいか確認してください。",
    "diag.pair_clip_notice": "{edges}付近に文字や絵が接しています（範囲の端に文字切れがないかご確認ください）。",
    "diag.pair_seam_notice": "見開き分割線の近くに文字や線が重なっている可能性があります（文字が左右に割れていないかご確認ください）。",

    # --- Flip Probe ---
    "probe.no_method": "  ・試行可能な方式なし",
    "probe.fail_msg": "範囲指定前の事前確認で、有効なページめくり方法が見つかりませんでした（{mode}）。\n\n試行結果:\n{detail}\n\n電子書籍の本文ページが開かれているか、操作を受け付ける状態かをご確認のうえ、再度お試しください。",
    "probe.res_ok": "{label}: 成功",
    "probe.res_no_change": "{label}: 画面変化なし",
    "probe.res_err": "{label}: エラー ({err})",
    "probe.checking_url": "⏳ めくり方法を確認中 (1/4: URLの番号)...",
    "probe.url_ok": "URLの番号: 成功",
    "probe.url_no_change": "URLの番号: 画面変化なし",
    "probe.url_no_pattern": "URLの番号: 対象パターンなし (url={url})",
    "probe.url_err": "URLの番号: エラー ({err})",
    "probe.url_skipped": "URLの番号: アプリモードのためスキップ",
    "probe.checking_fmt": "⏳ めくり方法を確認中 ({step}: {label})...",
    "probe.mode_browser": "ブラウザモード / ヘッドレス",
    "probe.mode_vdisp": "仮想ディスプレイ",
    "probe.mode_pdisp": "物理ディスプレイ",
    "probe.mode_app_fmt": "アプリモード / {disp}",
    "probe.step.arrow": "2/4: 矢印キー",
    "probe.step.swipe": "3/4: スワイプ",
    "probe.step.click": "4/4: クリック",
    "probe.step.retry_arrow": "再試行: 矢印キー",
    "probe.step.retry_pgdn": "再試行: PageDown",
    "probe.step.retry_space": "再試行: Space",
    "probe.step.retry_outer": "再試行: 外側クリック",
    "probe.lbl.arrow_left": "矢印キー(◀ 左)",
    "probe.lbl.arrow_right": "矢印キー(▶ 右)",
    "probe.lbl.swipe_right": "スワイプ(◀ 左→右)",
    "probe.lbl.swipe_left": "スワイプ(▶ 右→左)",
    "probe.lbl.click_left": "クリック(◀ 左端)",
    "probe.lbl.click_right": "クリック(▶ 右端)",
    "probe.lbl.click_left_in": "クリック(◀ 左寄り)",
    "probe.lbl.click_right_in": "クリック(▶ 右寄り)",
    "probe.lbl.focus_arrow_left": "フォーカス後 矢印キー(◀ 左)",
    "probe.lbl.focus_arrow_right": "フォーカス後 矢印キー(▶ 右)",
    "probe.lbl.pagedown": "PageDownキー",
    "probe.lbl.space": "Spaceキー",
    "probe.lbl.outer_left": "クリック(◀ ごく左端)",
    "probe.lbl.outer_right": "クリック(▶ ごく右端)",

    # --- Detector ---
    "det.zero_size": "画像サイズが0です。",
    "det.blackout": "画面がほぼ真っ黒です (平均輝度: {mean:.1f}, 標準偏差: {std:.1f})。ウィンドウの描画取得に失敗している可能性があります。",
    "det.uniform": "画面全体が完全に単一の色です (標準偏差: {std:.2f})。正常に内容を取得できていない可能性があります。",
    "det.whiteout": "画面全体がほぼ真っ白（未描画状態）です (平均輝度: {mean:.1f}, 標準偏差: {std:.2f})。ページの描画が完了していない可能性があります。",
    "det.ok": "正常",
    "det.loading_edge": "読み込み中プレースホルダ画面の可能性があります (edge={edge:.4f}, std={std:.1f}, blocks={blocks})",
    "det.loading_spread": "見開きの片側が読み込み中プレースホルダの可能性があります (L:edge={le:.4f}/mean={lm:.1f}, R:edge={re:.4f}/mean={rm:.1f})",
    "det.notice_footer": (
        "--------------------------------------------------\n"
        "【著作権および利用規約に関する重要なお知らせ】\n"
        "※ 本ツールは私的使用（著作権法第30条に基づく個人的な学習・研究等の範囲）を前提としています。\n"
        "※ 対象となるコンテンツ・電子書籍・ソフトウェアの利用規約および著作権法を必ず遵守してください。\n"
        "※ 各サービスの利用規約等で禁止されている行為や、取得したデータの第三者への無断共有・再配布・公開等は固く禁じられています。"
    ),
    "det.guide_protected": (
        "【画面保護属性の検知：取得できません】\n\n"
        "対象ウィンドウにOSの画面キャプチャ保護属性（SetWindowDisplayAffinity等）が検知されたため、この画面は取得できません。\n"
        "設定変更による撮影もできませんので、対象コンテンツの利用規約をご確認ください。\n\n"
        "{footer}"
    ),
    "det.guide_blackout": (
        "【画面が正常に取得できない場合の確認事項】\n\n"
        "画面保護属性は検知されていませんが、画面全体が真っ黒または単一の色になっており、内容が取得できていない可能性があります。\n\n"
        "■ 主な原因と確認・対処手順（画面保護が未検知の場合）:\n"
        "1. ウィンドウの表示状態の確認:\n"
        "   ・対象ウィンドウが最小化されていたり、他のウィンドウの背面に隠れていないかご確認ください。\n"
        "   ・画面キャプチャ範囲に対象コンテンツが正しく収まっているか、枠線ガイドで再調整してください。\n\n"
        "2. グラフィックアクセラレーション・描画競合の確認:\n"
        "   ・ブラウザやアプリのハードウェアグラフィックアクセラレーション（GPU描画）が有効な場合、黒画面となる場合があります。\n"
        "   ・必要に応じて、対象アプリやブラウザの「グラフィックアクセラレーション」設定を一時的に見直してください。\n\n"
        "{footer}"
    ),

    # --- Pipeline / Capture / OCR ---
    "pipe.probing_8k": "8Kヘッドレスブラウザで対象の最高解像度を事前調査中...",
    "pipe.probing_done": "最高解像度調査完了",
    "pipe.capturing": "撮影中...",
    "pipe.reversing": "めくり方向を反転して再撮影中...",
    "pipe.saving_img_pdf": "⏳ 画像PDFをファイルに保存中...",
    "pipe.saving_ren_pdf": "⏳ レンダリング組版PDFをファイルに保存中...",
    "pipe.saving_sch_pdf": "⏳ サーチャブルPDFをファイルに保存中...",
    "pipe.saving_fixed_epub": "⏳ 固定レイアウトEPUB電子書籍をファイルに保存中...",
    "pipe.saving_epub": "⏳ EPUB電子書籍をファイルに保存中...",
    "pipe.batch_complete": (
        "【連続画像キャプチャ完了】\n\n"
        "・取得ページ数: 全 {cnt} ページ\n"
        "・画像一時保存先: {dir}\n\n"
        "※ OCR文字認識はオフのため、テキスト抽出はスキップされました。\n"
        "※ キャプチャした原本画像は右上の「画像PDFで保存」「画像EPUBで保存」からいつでも出力可能です。"
    ),
    "pipe.ocr_start": "OCR処理を開始します (全 {cnt} ページ)...",
    "pipe.ocr_err": "ndlocr-lite の実行中にエラーが発生しました。ログを確認してください。",
    "pipe.structuring": "文書構造を解析してMarkdown/テキストを生成中...",
    "cap.protected": "画面保護属性（SetWindowDisplayAffinity等）が検知されたため取得できません。",
    "cap.refocus_retry": "画面の変化なしを検知。書籍フォーカス再取得＆再試行中...",
    "cap.retry_click_same": "画面の変化なし。クリックめくりを同方向で再試行中...",
    "cap.auto_click_try": "キー入力による変化なし。画面クリックめくりを自動試行中...",
    "cap.edge_click_retry": "画面の変化なし。ウィンドウ端クリックで再試行中...",
    "cap.tag_click": " [クリックめくり]",
    "cap.tag_spread": " [見開き分割]",
    "cap.split_lr": "左右分割・",
    "cap.split_tb": "上下分割・",
    "cap.captured_page": "ページ {page} をキャプチャしました{tags}",
    "cap.captured_page_wait": "ページ {page} をキャプチャしました ({split}描画検知 {sec:.2f}秒){click}",
    "cap.focus_lost_stop": "別のウィンドウへフォーカスが移ったため、誤入力防止のため自動停止しました。",
    "cap.stopped": "停止されました。",
    "cap.max_pages_reached": "指定ページ数 ({max_p}) に達しました。",
    "cap.esc_stopped": "Escキーにより停止されました。",
    "cap.end_reached": "最終ページ到達（これ以上進まない状態）を検知しました (MAE={mae:.2f})",
    "cap.loop_stopped": "最終ページ到達（同一ページの往復ループ防止）を検知しました (MAE={mae:.2f})",
    "bcap.spread_retry": "画面変化なしを検知。見開き次ページ (+2) へ移動を試行中...",
    "bcap.check_last": "最終ページか確認中...",
    "bcap.refocus_retry": "画面変化なしを検知。フォーカス再確認＆再試行中...",
    "bcap.try_click": "キーめくり変化なし。クリックめくりを試行中...",
    "bcap.final_check": "終端ページか最終確認中...",
    "bcap.end_no_change": "最終ページ到達（変化なし）を検知しました (全 {cnt} ページ)。",
    "bcap.end_loop": "最終ページ到達（同一ページの往復ループ防止）を検知しました (全 {cnt} ページ)。",
    "bcap.loop_check": "画面の往復変化を検知。最終ページか確認中...",
    "bcap.fetched_page": "ページ {page} を取得完了{tag}",
    "ocr.bg_preparing": "OCRエンジンをバックグラウンド準備中...",
    "ocr.ready": "OCRエンジン準備完了・即時実行可能",
    "ocr.waiting_init": "OCRモデルの初期準備完了を待機しています...",
    "ocr.starting": "OCR解析を即時開始しています...",
    "ocr.processing": "OCR処理中: {cur}/{tot} ページ {pct}",

    # --- PDF Inspector / Verifier / Win32 / Probe ---
    "pdfinsp.no_ocr": "OCRデータなし (画像のみ)",
    "pdfinsp.searchable": "サーチャブルPDF (スキャン画像＋透明/埋め込みテキスト)",
    "pdfinsp.electronic": "電子文書PDF (ベクターテキスト中心)",
    "pdfinsp.image_only": "OCRデータなし (スキャン画像のみ / テキスト未検出)",
    "pdfinsp.compat_ok": "適合（全文検索・範囲選択可能）",
    "pdfinsp.compat_ng": "未対応（OCRテキストなし）",
    "pdfinsp.not_found": "PDFファイルが見つかりません: {path}",
    "pdfinsp.report": (
        "# 📄 PDF解析結果: {name}\n"
        "- **判定結果**: {kind}\n"
        "- **総ページ数**: {total} ページ\n"
        "- **テキスト検出ページ数**: {text_pages} ページ\n"
        "- **総文字数**: 約 {chars} 文字\n"
        "- **サーチャブル適合性**: {compat}\n"
    ),
    "pdfinsp.detected_heading": "## 検出された既存テキスト内容:",
    "pdfinsp.page_heading": "\n### ページ {p}",
    "pdfinsp.no_text_page": "*(テキストなし)*",
    "pdfinsp.no_text_all": "\n*(テキストデータは検出されませんでした)*",
    "pdfinsp.rendering_page": "PDFページ画像化中 ({cur}/{tot})...",
    "ver.sig_mismatch": "署名が一致しません（改ざん検知）",
    "ver.not_found": "ファイルが見つかりません: {path}",
    "ver.pdf_meta": "PDF メタデータ",
    "ver.pdf_trans_layer": "透明テキスト層 (p.{p})",
    "ver.pdf_text_layer": "テキストレイヤー (p.{p})",
    "ver.pdf_qr": "ページ QRコード (p.{p})",
    "ver.no_trace_pdf": "トレーサビリティ情報（QRコード・署名）が検出されませんでした。",
    "ver.epub_zw": "XHTML ゼロ幅電子透かし ({name})",
    "ver.epub_text": "XHTML 本文・奥付 ({name})",
    "ver.epub_opf": "OPF メタデータ ({name})",
    "ver.epub_qr": "ページ画像 QRコード ({name})",
    "ver.epub_err": "EPUB解析エラー: {err}",
    "ver.no_trace_epub": "トレーサビリティ情報（ゼロ幅透かし・QRコード・署名）が検出されませんでした。",
    "ver.text_label": "テキスト",
    "ver.empty_text": "検証対象のテキストが空です。",
    "ver.zw_stego": "ゼロ幅不可視文字 (Steganography)",
    "ver.text_sig": "テキスト本文署名",
    "ver.no_trace_text": "トレーサビリティ署名（ゼロ幅文字またはトークン）が検出されませんでした。",
    "ver.read_err": "ファイル読み込みエラー: {err}",
    "ver.unsupported_fmt": "サポートされていないファイル形式です: {ext} (PDF, EPUB, MD, TXT に対応)",
    "win32.primary": " (プライマリ)",
    "win32.sub": " (サブ / 仮想)",
    "win32.monitor_fmt": "モニター {idx}{tag}",
    "win32.minimized": "最小化",
    "win32.win_not_found": "指定されたウィンドウが見つかりません（閉じられた可能性があります）。",
    "win32.access_denied": "アクセスが拒否されました",
    "win32.move_denied": "対象ウィンドウの移動または操作が拒否されました。管理者権限で起動されたアプリは操作できない場合があります。",
    "win32.move_failed": "対象ウィンドウの移動または操作に失敗しました。管理者権限で起動されたアプリは操作できない場合があります。",
    "win32.sel_not_found": "選択されたウィンドウが見つかりません（閉じられた可能性があります）。",
    "probe.res_fallback": "最高解像度を自動判定できなかったため手動設定 ({label}, DPR {dpr}) で続行します",
    "probe.res_vector": "{tag}調査: ベクター/テキスト主体のため上限設定 ({label}, DPR {dpr}) を適用",
    "probe.res_native": "{tag}調査: 対象原寸 {w}×{h}px → {label} (DPR {dpr}) を自動適用",
    "probe.res_conn_fallback": "ブラウザ接続失敗のため手動設定へフォールバック ({msg})",

    # --- License / Free Limit ---
}
