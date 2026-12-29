"""
PageAutoFlow 英語UIメッセージ辞書
"""
from typing import Dict

EN_TEXTS: Dict[str, str] = {
    # --- Common ---
    "app.title": "PageAutoFlow - E-book & PDF OCR and Digital Document Conversion Tool",
    "common.close": "Close",
    "common.cancel": "Cancel",
    "common.save": "Save",
    "common.ok": "OK",
    "common.error": "Error",
    "common.warning": "Warning",
    "common.confirm": "Confirm",
    "common.yes": "Yes",
    "common.no": "No",

    # --- Settings Dialog (settings_dialog) ---
    "settings.window_title": "Settings — PageAutoFlow",
    "settings.header_title": "⚙ Settings",
    "settings.header_desc": "Common settings are in Tab 1; fine-grained controls and signature verification are in Tab 2.",
    "settings.tab.basic": "Basic Settings",
    "settings.tab.advanced": "Advanced / Security",
    "settings.btn.reset_recommended": "🔄 Reset to Recommended",
    "settings.btn.reset_recommended_tip": "Reset quality, page flip, text formatting, and security options to recommended defaults (applied only after clicking 'Save & Apply').",
    "settings.btn.save": "✓ Save & Apply",
    "settings.btn.save_tip": "Save changes and apply them to the main window.",
    "settings.btn.cancel_tip": "Discard changes and close the settings dialog (Esc).",

    "settings.sec.quality_browser": "Quality & Browser Settings (Browser Mode)",
    "settings.note.screen_mode_disabled": "* Browser resolution, browser engine, and safe padding are disabled in Desktop Screen Mode ('Max Quality' uses the highest-resolution display).",
    "settings.lbl.quality_preset": "Quality Preset:",
    "settings.tip.quality_preset": (
        "Select capture quality.\n"
        "- Standard (FHD / Fast): 1920x1080 / Best for standard books\n"
        "- High-Res (4K): 3840x2160 / Best for small text and diagrams (Browser Mode)\n"
        "- Max Quality (Auto-Optimize): Auto-optimizes in Browser Mode, or uses the highest-resolution display in App Mode.\n"
        "- Custom: Manually set any resolution and DPR (Browser Mode).\n"
        "  * At 8K, DPR is clamped to 1.0 (~100 MB RAM per page and temp disk space required)."
    ),
    "settings.lbl.browser_type": "Browser Engine:",
    "settings.tip.browser_type": "Select the dedicated browser launched in Browser Mode (disabled in Desktop Screen Mode).",
    "settings.lbl.auto_max_limit": "Optimization Limit:",
    "settings.tip.auto_max_limit": "Maximum resolution cap when 'Max Quality (Auto-Optimize)' is selected.",
    "settings.lbl.resolution": "Resolution:",
    "settings.tip.resolution": (
        "Set the virtual browser viewport resolution (disabled in Desktop Screen Mode).\n"
        "* Changing to a different aspect ratio resets the current browser capture region."
    ),
    "settings.lbl.dpr": "DPR (Scale):",
    "settings.tip.dpr": "Device Pixel Ratio (scale factor). Clamped to 1.0 when 8K resolution is selected.",
    "settings.note.8k_resource": "* Max quality (8K) clamps DPR to 1.0 and requires ~100 MB RAM/page + temp space (JPEG quality 92 in PDF).",

    "settings.sec.output": "Destination & Text Formatting",
    "settings.lbl.output_dir": "Output Folder:",
    "settings.tip.output_dir": "Default destination folder for PDF, EPUB, and Markdown/text exports.",
    "settings.btn.browse": "Browse...",
    "settings.tip.browse": "Choose the destination folder from a dialog.",
    "settings.sw.merge_para": "Merge Paragraphs (Join broken lines)",
    "settings.tip.merge_para": "Automatically joins unnatural line breaks mid-sentence into readable paragraphs.",
    "settings.sw.delimiter": "Insert Page Delimiter (---)",
    "settings.tip.delimiter": "Inserts a horizontal rule (---) between pages to clearly mark page boundaries.",

    "settings.sec.appearance": "Appearance & Language",
    "settings.lbl.theme": "Theme:",
    "settings.tip.theme": (
        "Switch the application appearance theme.\n"
        "- System: Follows Windows light/dark mode\n"
        "- Dark: Dark mode / Light: Light mode"
    ),
    "settings.lbl.language": "Language:",
    "settings.tip.language": "Switch the UI display language.\nClick 'Save & Apply' to apply it immediately to the main window.",

    "settings.sec.flip": "Page Flip & Capture Control",
    "settings.lbl.flip_key": "Flip Action:",
    "settings.tip.flip_key": (
        "Default is 'Auto-detect (Recommended)', which detects the optimal flip action during region selection.\n"
        "A manually chosen action will not be overwritten by auto-detection."
    ),
    "settings.lbl.flip_interval": "Flip Wait:",
    "settings.note.flip_interval": "sec (0s: Render-detect fastest flip / Default: 0.8s)",
    "settings.tip.flip_interval": (
        "Seconds to wait after flipping a page before capturing.\n"
        "Setting 0s enables render-detection fastest flip, waiting only until the page finishes rendering.\n"
        "Use 0.8s or higher for slow-loading books or unstable rendering."
    ),
    "settings.lbl.flip_jitter": "Wait Jitter:",
    "settings.note.flip_jitter": "% (0-50 / Default: 0% random variation)",
    "settings.tip.flip_jitter": "Random variation (0-50%) added to the flip wait interval. 0% is fixed; 50% varies by +/-50%.",
    "settings.lbl.max_pages": "Max Pages:",
    "settings.note.max_pages": "(0 = Unlimited)",
    "settings.tip.max_pages": "Maximum pages to capture continuously. Set to 0 to continue until the last page is detected.",
    "settings.lbl.padding": "Safe Padding:",
    "settings.note.padding": "(Browser Mode only / +4 px recommended)",
    "settings.tip.padding": "Extra margin added around all four sides of the selection (+4 px recommended).",
    "settings.note.auto_always_on": "* Auto-detect last page and previewing the first 2 pages on start are always enabled.",

    "settings.sec.security": "Security & Origin Verification",
    "settings.sw.pdf_protection": "Apply PDF Edit Lock (Prevent editing in compatible viewers)",
    "settings.tip.pdf_protection": (
        "Allows viewing, text copying, and printing while discouraging edits in compatible PDF viewers.\n"
        "* This is a viewer-level restriction and does not prevent removal by specialized tools."
    ),
    "settings.sw.qr_stamp": "Print Visible QR Stamp on PDF Bottom-Right",
    "settings.tip.qr_stamp": (
        "Prints a verification QR code and Document ID at the bottom-right of each PDF page.\n"
        "When OFF, only 'Personal Use Only' is displayed."
    ),
    "settings.lbl.key_fingerprint": "Current Key ID:",
    "settings.tip.key_fingerprint": "Identifier derived from this PC's local keystore. It is not embedded in output files.",
    "settings.btn.backup_key": "Backup Key...",
    "settings.tip.backup_key": "Export an encrypted verification key backup file (.pafkey) protected by a passphrase.",
    "settings.btn.restore_key": "Restore Key...",
    "settings.tip.restore_key": "Import a backed-up verification key file (.pafkey).",
    "settings.chk.enable_traceability": "Embed verification token ([PAF-v2]) in output files",
    "settings.tip.enable_traceability": "Records a random Document ID and HMAC tag in PDF metadata and EPUB colophon. No PC name or device ID is included.",
    "settings.lbl.custom_label": "Custom Label:",
    "settings.placeholder.custom_label": "Not recorded when blank (max 32 chars)",
    "settings.tip.custom_label": "Optional label recorded in the document (max 32 chars). Omitted when left blank.",
    "settings.note.custom_label_empty": "* Not recorded when blank (max 32 chars)",
    "settings.lbl.text_watermark_mode": "Text Invisible Watermark:",
    "settings.tip.text_watermark_mode": "Choose whether zero-width characters are embedded in saved Markdown/Text or reflowable EPUB.",
    "settings.wm_mode.none": "None (Default)",
    "settings.wm_mode.tail": "Once at file end",
    "settings.chk.clipboard_watermark": "Also append invisible watermark when copying to clipboard",
    "settings.tip.clipboard_watermark": "OFF by default. When ON, embeds zero-width characters once at the end of copied text.",
    "settings.note.security": (
        "* Verification tags are signed using a key unique to this PC (Windows DPAPI). No PC name or device ID is included.\n"
        "* Helps verify origin and deter unauthorized sharing; does not prevent malicious forgery.\n"
        "* PDF edit lock only restricts compatible viewers and cannot prevent removal by specialized tools."
    ),
    "settings.btn.verify": "🔍 Verify Origin & Signature...",
    "settings.tip.verify": (
        "Inspects [PAF-v2] verification tokens in PDF/EPUB/MD/TXT files or clipboard text\n"
        "and checks whether they match this PC's verification key."
    ),
    "settings.key_dlg.backup_title": "Backup Verification Key",
    "settings.key_dlg.backup_desc": "Enter a passphrase (at least 8 characters) to encrypt the backup file.",
    "settings.key_dlg.restore_title": "Restore Verification Key",
    "settings.key_dlg.restore_desc": "Enter the passphrase to decrypt the backup file (.pafkey).",
    "settings.key_dlg.passphrase": "Passphrase:",
    "settings.key_dlg.passphrase_confirm": "Confirm Passphrase:",
    "settings.key_dlg.err_short": "Passphrase must be at least 8 characters.",
    "settings.key_dlg.err_mismatch": "Passphrases do not match.",
    "settings.key_dlg.save_title": "Save Verification Key Backup",
    "settings.key_dlg.open_title": "Select Verification Key Backup (.pafkey)",
    "settings.key_dlg.file_type": "PageAutoFlow Key Backup (*.pafkey)",
    "settings.key_dlg.backup_done": "Verification key backed up to:\n{path}",
    "settings.key_dlg.backup_err": "Failed to backup verification key:\n{err}",
    "settings.key_dlg.overwrite_title": "Confirm Key Overwrite",
    "settings.key_dlg.overwrite_body": "A verification key already exists on this PC ({fp}).\nOverwrite it with the backup key? (The existing key will be saved as .bak.)",
    "settings.key_dlg.restore_done": "Verification key restored (New Key ID: {fp}).",
    "settings.key_dlg.restore_invalid_pass": "Invalid passphrase or corrupted backup file.",
    "settings.key_dlg.restore_err": "Failed to restore verification key:\n{err}",

    # --- Custom setting diffs (list_custom_setting_diffs) ---
    "diff.max_res": "MaxRes({lim})",
    "diff.flip": "Flip:{label}",
    "diff.interval": "Wait {val}s",
    "diff.jitter": "Jitter {val}%",
    "diff.max_pages": "Max {val}p",
    "diff.ocr_off": "OCR Off (Images only)",
    "diff.qr_stamp": "QR Stamp",

    # --- gui_services (Verification Report & Reformat) ---
    "verify.valid_badge": "[Matched This PC's Verification Key]",
    "verify.foreign_badge": "### ⚠️ [Created on Another PC or Record Modified]",
    "verify.no_token_badge": "### ℹ️ [No Verification Token Found]",
    "verify.file_error_badge": "### ❌ [Failed to Read File]",
    "verify.md.target": "Target",
    "verify.md.format": "Format",
    "verify.md.doc_id": "Document ID (DOC)",
    "verify.md.date": "Created (UTC)",
    "verify.md.label": "Custom Label (LABEL)",
    "verify.md.key_fp": "Current Key ID",
    "verify.md.tag": "Verification Tag (TAG)",
    "verify.md.tag_match": "HMAC-SHA256 Matched",
    "verify.md.tag_mismatch": "Does not match current key",
    "verify.md.detected_via": "Detected Via",
    "verify.md.protection": "PDF Edit Lock",
    "verify.md.protection_val": "Applied (discourages editing in compatible viewers)",
    "verify.md.note_label": "Note",
    "verify.md.note_val": "Verified against this PC's local secret key (DPAPI-protected). Does not prevent malicious forgery.",
    "verify.md.foreign_hint": "If this file was created on another PC, restore its backup key (.pafkey) in Advanced Settings to verify.",
    "verify.popup.valid_title": "✅ Matched This PC's Verification Key",
    "verify.popup.target": "Target: {val}",
    "verify.popup.doc_id": "Document ID: {val}",
    "verify.popup.date": "Created: {val}",
    "verify.popup.key_fp": "Key ID: {val}",
    "verify.popup.tag": "Tag: {val} (Matched)",
    "verify.popup.via": "Detected via: {val}",
    "verify.popup.note": "* Verified against this PC's local secret key (DPAPI-protected).",
    "verify.default_error": "Could not verify the traceability token ([PAF-v2]).",
    "verify.md.result": "Result",
    "verify.md.recorded_doc_id": "Recorded Document ID",
    "verify.popup.warning": "⚠️ Verification Result\n\n{err}",

    "reformat.no_data": "No captured OCR data available to reformat.",
    "reformat.running": "Status: Analyzing document structure and reformatting...",
    "reformat.mode.ocr_attr": "OCR Attributes",
    "reformat.mode.markdown": "Markdown",
    "reformat.mode.plain": "Plain Text",
    "reformat.done_status": "Status: Reformat complete ({mode}, {cnt} pages)",
    "reformat.done_toast": "Reformat complete ({mode} / {cnt} pages)",
    "reformat.error_status": "Status: Reformat error ({err})",

    # --- gui_dialogs ---
    "dialog.verify.choose_title": "Select Verification Target",
    "dialog.verify.choose_body": (
        "📋 Text that may contain a verification token ([PAF-v2]) or invisible watermark was detected in the clipboard.\n\n"
        "[Yes]: Verify clipboard text\n"
        "[No]: Choose a file (PDF / EPUB / MD / TXT) to verify\n"
        "[Cancel]: Cancel verification"
    ),
    "dialog.verify.cb_source_label": "Clipboard text",
    "dialog.verify.file_title": "Select File to Verify Origin & Signature",
    "dialog.verify.file_all": "Supported Formats (*.pdf;*.epub;*.md;*.txt)",
    "dialog.verify.status_running": "Status: Verifying origin & signature...",
    "dialog.verify.status_valid": "Status: Matched this PC's verification key",
    "dialog.verify.result_title": "Origin & Signature Verification Result",
    "dialog.verify.result_valid_head": "✅ Matched This PC's Verification Key",
    "dialog.verify.status_foreign": "Status: Created on another PC or record modified",
    "dialog.verify.result_foreign_head": "⚠ Created on Another PC or Record Modified",
    "dialog.verify.status_no_token": "Status: No verification token found",
    "dialog.verify.result_no_token_head": "ℹ No Verification Token Found",
    "dialog.verify.status_file_error": "Status: File read error",
    "dialog.verify.result_file_error_head": "❌ Failed to Read File",
    "dialog.verify.error_msg": "An error occurred during verification:\n{err}",
    "dialog.verify.status_idle": "Status: Idle",

    # --- easy_wizard & steps ---
    "wizard.step.1": "1. Source",
    "wizard.step.2": "2. Direction",
    "wizard.step.3": "3. Region & Start",
    "wizard.step.4": "4. Running",
    "wizard.step.5": "5. Done & Save",
    "wizard.source.browser": "Web Browser",
    "wizard.source.screen": "PC App / Screen",
    "wizard.dir.right": "Horizontal (LTR / → Key)",
    "wizard.dir.left": "Vertical (RTL / ← Key)",
    "wizard.shortcut.region_px": "Region {w}×{h} px",
    "wizard.shortcut.browser_full": "Full Browser",
    "wizard.shortcut.region_unset": "Region Not Set",
    "wizard.shortcut.spread_suffix": " / Split Spread",
    "wizard.shortcut.summary": "Previous: {source} / {direction} / {region}{spread}",

    # Step 1
    "wiz1.page_title": "Step 1 / 5: Select the Target Window",
    "wiz1.page_sub": "Click the window displaying your e-book or document. The tool auto-detects Browser vs. App mode.",
    "wiz1.pick_title": "🎯 Click to Identify the Target Window",
    "wiz1.pick_desc": (
        "Click directly on the window showing the e-book or document you want to capture.\n"
        "- If it is a browser: Prompts to open in the dedicated capture browser with the active tab URL.\n"
        "- If it is a desktop app: Proceeds directly in App Mode."
    ),
    "wiz1.btn_pick": "🎯 Click Target Window to Select →",
    "wiz1.target_unselected": "Current: Not selected (click the button above to select a target window)",
    "wiz1.btn_next": "Next →",
    "wiz1.shortcut_default": "Previous settings saved",
    "wiz1.btn_shortcut_step3": "⚡ Jump to Region Check with Previous Settings →",
    "wiz1.pdf_label": "To load and convert a local PDF file directly:",
    "wiz1.btn_load_pdf": "📄 Load Existing PDF",
    "wiz1.tip_load_pdf": "Load a local PDF file to run OCR or convert it to a searchable PDF or EPUB.",
    "wiz1.summary.browser_tab": " (Tab: {tab})",
    "wiz1.summary.browser_default": " (Using dedicated browser)",
    "wiz1.summary.browser": "Current: 🌐 Browser Mode{part}",
    "wiz1.summary.screen_target": " (Target: {target})",
    "wiz1.summary.screen_default": " (Click button above to pick window)",
    "wiz1.summary.screen": "Current: 🖥 App Mode{part}",

    # Step 2
    "wiz2.page_title": "Step 2 / 5: Choose the Page Flip Direction",
    "wiz2.page_sub": "Select how pages advance based on the book's layout and binding direction.",
    "wiz2.custom_flip_banner": "* '{flip}' is set in Settings (clicking a card below switches to Left/Right arrow keys).",
    "wiz2.card_left_title": "📖 Vertical / RTL (← Key)",
    "wiz2.card_left_body": (
        "Right-bound books that advance to the left (← key).\n"
        "- Japanese novels, paperbacks, literature\n"
        "- Manga and vertical-layout books"
    ),
    "wiz2.card_left_diagram": "[Flip Direction (RTL)]\n [ Next Page ] ◀──( ← Left Key )── [ Current Page ]",
    "wiz2.card_left_tip": (
        "💡 Tip: Choose this if clicking the left edge or pressing '←'\n"
        "   moves to the next page."
    ),
    "wiz2.card_right_title": "📘 Horizontal / LTR (→ Key)",
    "wiz2.card_right_body": (
        "Left-bound books that advance to the right (→ key).\n"
        "- Business, technical, and reference books\n"
        "- Academic papers, magazines, Western books"
    ),
    "wiz2.card_right_diagram": "[Flip Direction (LTR)]\n [ Current Page ] ──( → Right Key )──▶ [ Next Page ]",
    "wiz2.card_right_tip": (
        "💡 Tip: Choose this if clicking the right edge or pressing '→'\n"
        "   moves to the next page."
    ),
    "wiz2.selected": "✓ Selected",
    "wiz2.click_to_select": "Click to Select",
    "wiz2.note_auto": "* Flips automatically until the last page and stops (OCR and paragraph formatting run with recommended defaults).",
    "wiz2.btn_back": "← Back",
    "wiz2.btn_next": "Next: Set Region & Start Page →",

    # Step 3
    "wiz3.page_title": "Step 3 / 5: Review Options & Start Region / Start Page Setup",
    "wiz3.page_sub": "Adjust options if needed, then click the button below to set the region and start page and begin capture.",
    "wiz3.summary_init": "Settings: Web Browser | Vertical (RTL / ← Key) | Region: Full Screen",
    "wiz3.summary_fmt": "Settings: {source}  |  {direction}  |  {region}{spread}{custom}",
    "wiz3.summary_spread": "  |  Split Spread ({order})",
    "wiz3.summary_custom": "  |  Custom: {custom}",
    "wiz3.order_rtl": "R→L",
    "wiz3.order_ltr": "L→R",
    "wiz3.left_title": "1. Capture Region & Page 1 Setup",
    "wiz3.btn_region_browser": "▶ Set Region & Start Page in Browser and Begin",
    "wiz3.btn_region_screen": "▶ Set Screen Region & Start Page and Begin",
    "wiz3.guide_browser": (
        "1. Adjust OCR or spread-split options under More Options if needed.\n"
        "2. Click the button above to go through Region -> Start Page in 2 steps and begin capture immediately."
    ),
    "wiz3.guide_screen": (
        "1. Adjust OCR or spread-split options under More Options if needed.\n"
        "2. Click the button above to go through Region -> Start Page in 2 steps and begin capture immediately."
    ),
    "wiz3.browser_tab_default": "Target Tab: Open the dedicated browser and display your book",
    "wiz3.browser_tab_fmt": "Target Tab: {tab}",
    "wiz3.btn_refresh_tab": "🔄 Sync",
    "wiz3.tip_refresh_tab": "Re-detect the active tab in the dedicated browser and refresh the label.",
    "wiz3.btn_login_browser": "🌐 Show / Reopen Dedicated Browser (Login & Auth)",
    "wiz3.tip_login_browser": (
        "Brings the dedicated browser to the front (reopens it if closed).\n"
        "Complete any 2FA/CAPTCHA and navigate to Page 1, then click the region button above."
    ),
    "wiz3.profile_notice": "* Complete 2FA or CAPTCHAs manually in the dedicated browser. Never share browser_profile/ as it stores credentials.",
    "wiz3.options_toggle": "{prefix} More Options (Split Spread / OCR)",
    "wiz3.sw_split_spread": "📖 Split Two-Page Spread (Left & Right)",
    "wiz3.tip_split_spread": "Enclose a two-page spread in one frame and split it into 2 pages automatically. Drag the divider in the region selector.",
    "wiz3.tip_spread_order": "Choose save order for split pages. 'Auto' uses R→L for RTL books and L→R for LTR books.",
    "wiz3.spread_ratio_fmt": "Split: {pct}%",
    "wiz3.btn_reset_ratio": "Reset 50%",
    "wiz3.sw_enable_ocr": "📝 Run OCR Text Recognition (OFF for images only)",
    "wiz3.tip_enable_ocr": "When ON, extracts text to build searchable PDFs and Markdown. When OFF, saves captured images only.",
    "wiz3.btn_test_single_ocr": "🔍 Test OCR on Current Page",
    "wiz3.tip_test_single_ocr": "Captures and runs OCR on the current single page to verify text accuracy and margins.",
    "wiz3.right_title": "2. Start Page Preview",
    "wiz3.btn_test_cap": "📷 Refresh Preview",
    "wiz3.preview_empty": "No preview yet\n(Click the button on the left to set region and start page)",
    "wiz3.preview_status_init": "Not verified (check that Page 1 is visible before starting)",
    "wiz3.btn_start_ocr": "▶ Start Auto Capture & OCR",
    "wiz3.btn_start_img": "▶ Start Auto Capture (Images Only)",

    # Step 4
    "wiz4.page_title": "Step 4 / 5: Capturing & Running OCR Automatically...",
    "wiz4.page_sub": "Automatically advances when done. Press Esc or click Stop below to interrupt.",
    "wiz4.status_prep": "Status: Preparing...",
    "wiz4.badge_idle": "Idle",
    "wiz4.live_note": (
        "A dedicated review window displays captured thumbnails and a zoomed preview.\n"
        "You can also pause/stop capture or delete unwanted pages from that window."
    ),
    "wiz4.live_note_ocr": (
        "Recognizing text from the captured images in order.\n"
        "The screen will advance automatically once complete. Please wait."
    ),
    "wiz4.live_note_busy": (
        "Processing...\n"
        "The screen will advance automatically once complete."
    ),
    "wiz4.tip_stop": "💡 Press Esc or click '⏹ Stop Processing' below to stop at any time.",
    "wiz4.btn_stop": "⏹ Stop Processing (Esc)",

    # Step 5
    "wiz5.page_title": "Step 5 / 5: Complete! Choose a Format to Save",
    "wiz5.page_sub": "Review the extracted text and save or copy it (you can export multiple formats from the same result).",
    "wiz5.done_banner": "✅ Text recognition completed!",
    "wiz5.lbl_pdf_fmt": "PDF Format:",
    "wiz5.tip_pdf_fmt": "Choose Searchable Original Image PDF, Reflowed A4 PDF, or Image-only PDF.",
    "wiz5.lbl_epub_fmt": "EPUB Format:",
    "wiz5.tip_epub_fmt": "Choose Reflowable Text or Fixed Layout (original page images for comics/diagrams).",
    "wiz5.lbl_text_fmt": "Text Format:",
    "wiz5.tip_text_fmt": "Choose Markdown (.md), Plain Text (.txt), or OCR Attributes (.txt).",
    "wiz5.btn_save_pdf": "📄 Save as PDF",
    "wiz5.btn_save_epub": "📚 Save as EPUB",
    "wiz5.btn_save_text": "💾 Save as Text",
    "wiz5.btn_copy": "📋 Copy All",
    "wiz5.result_label": "Extracted Text (Review & Edit)",
    "wiz5.btn_reformat": "🔄 Reformat Text",
    "wiz5.tip_reformat": "Re-apply paragraph merging and Markdown structuring rules from Settings without re-capturing.",
    "wiz5.footer_note": "* Switch PDF/EPUB/Text formats above, or adjust output folder and paragraph merging in ⚙ Settings.",
    "wiz5.btn_back": "← Back to Region",
    "wiz5.btn_another": "🔄 Scan Another Book",

    # --- gui.py (MainWindow) ---
    "gui.preview_diag_init": "Not verified (check that Page 1 is visible before starting)",
    "gui.guide_state_init": "Guide: Click 'Select Region & Start Page' to begin",
    "gui.status.idle": "Idle",
    "gui.status.idle_ocr_ready": "Idle (OCR Ready)",
    "gui.status.idle_ocr_loading": "Idle (Loading OCR in background...)",
    "gui.status.fmt": "Status: {msg}",
    "gui.status.stopped": "Idle (Stopped)",
    "gui.status.starting": "Status: Starting process...",
    "gui.status.preparing": "Preparing...",
    "gui.status.running": "Processing...",
    "gui.status.protection": "Cannot capture because screen protection is active",
    "gui.status.focus_lost": "Stopped automatically because target window lost focus",
    "gui.status.copied": "Status: Copied to clipboard",
    "gui.header.btn_help": "? User Guide",
    "gui.header.tip_help": "Open the User Manual (Shortcut: F1).\nOpens docs/manual_en.html in a browser if available, or README.md.",
    "gui.header.btn_settings": "⚙ Settings",
    "gui.header.tip_settings": "Open Settings for quality, page flip, output format, theme, language, and signature verification.",
    "gui.header.tip_settings_diffs_head": "\n\n[Customized Settings]\n- ",
    "gui.toast.busy_settings": "Cannot change settings while processing is running",
    "gui.toast.settings_saved": "Settings saved",
    "gui.toast.copied": "Copied to clipboard (with invisible traceability signature)",
    "gui.guide.aspect_reset": "⚠ Capture region reset due to aspect ratio change ({res})",
    "gui.region.px": "Region: {w}×{h} px",
    "gui.region.unset": "Region: Not set",
    "gui.region.browser_full": "Region: Full Browser",
    "gui.err.window_pick": "Failed to start window picker:\n{err}",
    "gui.badge.ocr_waiting": "OCR Queued: {cnt} pages",
    "gui.badge.ocr_running": "Running OCR: p.{cur}/{total}",
    "gui.badge.ocr_done": "OCR Complete",
    "gui.badge.capturing": "Capturing: p.{page}",
    "gui.diag.page_captured": "[OK] Page {page} captured {res}",
    "gui.phase.ocr": "Running OCR",
    "gui.phase.capture": "Capturing",
    "gui.phase.busy": "Processing",
    "gui.elapsed_fmt": "⏱ Elapsed {elapsed}",
    "gui.info.title": "Info",
    "gui.info.no_copy_text": "No OCR text to copy. (Enable OCR text recognition and run again.)",
    "gui.manual.title": "User Guide",
    "gui.manual.not_found": "User manual file not found.\nPlease check 'docs/manual_en.html' or 'README.md' in the project folder.",
    "gui.manual.open_err": "Could not open user manual:\n{err}",

    # --- gui_save_controller ---
    "save.default_filename": "output_file",
    "save.overlay_detail": "Destination: {fname}\nWriting file. Please wait a few seconds...",
    "save.btn_saving": "⏳ Saving...",
    "save.banner_saving": "⏳ {title} (May take a few seconds, please wait...)",
    "save.err_fmt": "{prefix}: {err}",
    "save.info_no_ocr_attr": "No OCR attribute data found. Please run Capture & OCR first.",
    "save.info_no_text": "No text to save. (If run with OCR off, use 'Save as PDF' instead.)",
    "save.dlg_md": "Save Markdown",
    "save.ovl_md": "Saving Markdown file...",
    "save.dlg_ocr_attr": "Save OCR Attributes Text",
    "save.ovl_ocr_attr": "Saving OCR attributes text...",
    "save.dlg_plain": "Save Plain Text",
    "save.ovl_plain": "Saving plain text...",
    "save.toast_ocr_attr": "OCR attributes saved ({name})",
    "save.md_img_note": ", {cnt} image(s)",
    "save.toast_md": "Markdown saved (Folder: {parent}/{name}{img_note})",
    "save.toast_plain_prefix": "Plain text saved",
    "save.toast_text_prefix": "Text saved",
    "save.done_text": "Text saved",
    "save.fail_text": "Text save failed",
    "save.err_text": "Failed to save",
    "save.info_no_render_text": "No text to render. Please run Capture & OCR first.",
    "save.info_no_cap_dir": "No captured images found. Please run auto-capture first.",
    "save.info_no_cap_files": "No captured image files found. Please run auto-capture first.",
    "save.dlg_pdf_rendered": "Save Reflowed PDF",
    "save.ovl_pdf_rendered": "Saving reflowed PDF...",
    "save.dlg_pdf_image": "Save Image-only PDF",
    "save.ovl_pdf_image": "Saving image-only PDF...",
    "save.dlg_pdf_search": "Save Searchable PDF",
    "save.ovl_pdf_search": "Saving searchable PDF...",
    "save.toast_pdf_rendered": "Saved reflowed PDF:\n{path}",
    "save.toast_pdf_image": "Saved image-only PDF:\n{path}",
    "save.toast_pdf_search": "Saved searchable PDF:\n{path}",
    "save.done_pdf": "PDF saved",
    "save.fail_pdf": "PDF save failed",
    "save.err_pdf": "Failed to save PDF",
    "save.dlg_epub": "Save EPUB E-book",
    "save.ovl_epub": "Saving EPUB e-book...",
    "save.epub_reflow": "Reflowable",
    "save.epub_fixed": "Fixed Layout (Images)",
    "save.toast_epub": "Saved EPUB e-book ({mode}):\n{path}",
    "save.done_epub": "EPUB saved",
    "save.fail_epub": "EPUB save failed",
    "save.err_epub": "Failed to save EPUB",
    "save.warn_pdf_no_ocr": "OCR text recognition is turned off, so no text data is available.\nThe file will be saved as an image-only PDF.",
    "save.warn_epub_no_ocr": "OCR text recognition is turned off, so no text data is available.\nThe file will be saved as a fixed-layout (image) EPUB.",

    # --- gui_pdf_controller ---
    "pdf.busy_toast": "Another process is currently running",
    "pdf.dlg_open": "Select PDF File to Inspect",
    "pdf.status_inspecting": "Status: Analyzing PDF...",
    "pdf.inspect_err": "An error occurred while analyzing the PDF:\n{err}",
    "pdf.status_analyzed": "Status: PDF analysis complete ({label})",
    "pdf.inspect.time_info": (
        "- Estimated time: ~{mins} min (~6 sec/page)\n"
        "* Progress and remaining time are shown in real time.\n"
        "  If you press Stop midway, you can still export a Searchable PDF for completed pages.\n"
    ),
    "pdf.inspect.none_head": "📄 OCR Check: No Text Detected ({name} / {pages} pages)",
    "pdf.inspect.none_body": (
        "The selected PDF does not contain OCR text data.\n\n"
        "- File: {name}\n"
        "- Total Pages: {pages}\n"
        "- Result: {label}\n"
        "{time_info}\n"
        "--- Analysis Report ---\n"
        "{report}"
    ),
    "pdf.inspect.btn_ocr": "▶ Run OCR to Create Searchable PDF",
    "pdf.inspect.has_head": "📄 OCR Check: Existing Text Detected ({name} / {pages} pages)",
    "pdf.inspect.has_body": (
        "The selected PDF already contains OCR data ({label}).\n\n"
        "- File: {name}\n"
        "- Total Pages: {pages}\n"
        "- Detected Characters: ~{chars:,}\n"
        "{time_info}\n"
        "--- Existing Text & Analysis Report ---\n"
        "{report}"
    ),
    "pdf.inspect.btn_reocr": "▶ Re-OCR to Create Searchable PDF",
    "pdf.inspect.title": "Existing PDF Inspection Result",
    "pdf.abort_status": "Aborted",
    "pdf.abort_title": "Process Aborted - Partial Save",
    "pdf.abort_body": (
        "OCR process was aborted.\n"
        "Export a Searchable PDF with the {cnt} completed page(s)?\n\n"
        "[Output]\n{out}"
    ),
    "pdf.abort_done_msg": "Exported Searchable PDF with {cnt} completed page(s):\n{out}",
    "pdf.abort_ovl": "Saving partial Searchable PDF ({cnt} pages)...",
    "pdf.abort_done_status": "Partial PDF saved ({cnt} pages)",
    "pdf.abort_fail_status": "Partial PDF save failed",
    "pdf.abort_err_prefix": "Failed to save partial PDF",
    "pdf.done_status": "Complete (Searchable PDF created: {cnt} pages)",
    "pdf.done_toast": "Searchable PDF created and saved successfully",
    "pdf.done_title": "Process Complete",
    "pdf.done_body": (
        "OCR and Searchable PDF generation completed for all {cnt} page(s)!\n\n"
        "[Output]\n{out}\n\n"
        "Open the output folder?"
    ),
    "pdf.extract_status": "Status: [PDF Extract] {msg}",
    "pdf.stop_status": "Idle (Stopped)",
    "pdf.render_err": "Could not render page images from PDF.",
    "pdf.remain_min": " (~{m}m {s:02d}s left)",
    "pdf.remain_sec": " (~{s}s left)",
    "pdf.ocr_progress": "Status: [OCR] Processing page {cur}/{tot}{remain}",
    "pdf.ocr_start": "Status: Starting OCR ({cnt} pages)...",
    "pdf.ocr_runtime_err": "An error occurred while running ndlocr-lite. Please check the logs.",
    "pdf.md_building": "Status: Analyzing document structure and building Markdown...",
    "pdf.saving_status": "Status: ⏳ Saving Searchable PDF...",
    "pdf.loading_status": "Status: Loading PDF...",
    "pdf.proc_err": "An error occurred during PDF processing:\n{err}",
    "pdf.err_stop": "Stopped on Error",

    # --- gui_pipeline_controller ---
    "pipe.warn_select_region": "Please specify a capture region first.",
    "pipe.diag_browser_warn": "[!] Screen content warning ({reason}) | {w}×{h}px",
    "pipe.diag_browser_ok": "[OK] Capture OK | Resolution: {w} × {h} px | Tab: {title}",
    "pipe.prot_reason": "Cannot capture because screen protection (e.g., SetWindowDisplayAffinity) was detected on the target window.",
    "pipe.prot_diag": "[!] Screen protection detected: Cannot capture",
    "pipe.diag_screen_fail": "[!] Failed to capture screen content: {reason}",
    "pipe.diag_screen_ok": "[OK] Desktop capture OK | Resolution: {w} × {h} px",
    "pipe.warn_capture_title": "Screen Capture Warning (Content Error)",
    "pipe.diag_cap_err": "[!] Capture Error: {err}",
    "pipe.mode_browser": "Browser",
    "pipe.mode_screen": "Desktop",
    "pipe.test_cap_8k": "Probing optimal resolution in 8K browser and capturing test frame...",
    "pipe.test_cap_mode": "Capturing test frame ({mode})...",
    "pipe.single_ocr_done": "Single-page OCR complete ({w}×{h}px)",
    "pipe.single_ocr_err": "An error occurred during OCR: {err}",
    "pipe.single_ocr_running": "Status: Running single-page test OCR...",
    "pipe.single_ocr_pct": "Capturing...",
    "pipe.cap_status": "Status: [Capture] {msg}",
    "pipe.cap_pct": "{cur} page(s) captured",
    "pipe.ocr_status": "Status: [OCR] {msg}",
    "pipe.preview_flip_reverse": "Status: Reversing flip direction and re-capturing...",
    "pipe.preview_continue": "Status: [Capture] Continuing from page 3...",
    "pipe.complete_suffix_img": " (Images only)",
    "pipe.complete_status": "Status: Complete ({cnt} pages{suffix})",
    "pipe.complete_msg_img": "Batch image capture completed for {cnt} page(s)!",
    "pipe.complete_msg_ocr": "OCR and document structuring completed for {cnt} page(s)!",
    "pipe.partial_err_title": "Partial Export Error",
    "pipe.not_ready_title": "Not Ready",
    "pipe.not_ready_body": "Please confirm the capture region and start page via 'Select Region & Start Page' first.",
    "pipe.starting_status": "Status: Starting process...",
    "pipe.starting_pct": "Preparing",
    "pipe.auto_pdf_ok": "\n\nPDF auto-saved:\n{path}",
    "pipe.auto_pdf_err": "\n\n(PDF auto-export error: {err})",
    "pipe.auto_epub_ok": "\n\nEPUB e-book auto-saved:\n{path}",
    "pipe.auto_epub_err": "\n\n(EPUB auto-export error: {err})",
    "pipe.no_images": "No images were captured.",
    "pipe.proc_err": "An error occurred during processing:\n{err}",
    "pipe.review_status": "Status: Capture complete ({cnt} pages) - Reviewing thumbnails...",
    "pipe.review_pct": "Reviewing",
    "pipe.no_kept_pages": "Idle (No pages kept)",
    "pipe.resuming_status": "Status: Processing {cnt} kept page(s)...",
    "pipe.abort_cap_title": "Capture Interrupted",
    "pipe.abort_cap_body": (
        "{cnt} page(s) were captured before stopping.\n\n"
        "Review these pages and proceed to OCR / saving?\n"
        "(Choose 'No' to return to idle.)"
    ),
    "pipe.preview_aborted": "Idle (Canceled at initial preview)",
    "pipe.review_aborted": "Idle (Canceled at page review)",

    # --- gui_region_controller ---
    "reg.guide_ready_diag": "[OK] Region ({w}×{h}px) ready | Verify Page 1 in preview and click Start",
    "reg.guide_ready_status": "Status: Start page ready (Verify preview and click Start)",
    "reg.popup_title": "Preparing...",
    "reg.popup_head_browser": "🌐 Preparing capture browser & page flip",
    "reg.popup_head_screen": "🖥 Checking target window & page flip",
    "reg.popup_desc_browser": (
        "[Automatic Steps]\n"
        "  1. Checking current browser page and page-flip method\n"
        "  2. Opening the region selection overlay\n"
        "  3. After setting the region, open Page 1 to begin capture\n\n"
        "* First launch or heavy pages may take several seconds."
    ),
    "reg.popup_desc_screen": (
        "[Automatic Steps]\n"
        "  1. Checking target window rendering and page-flip method\n"
        "  2. Opening the region selection overlay"
    ),
    "reg.loading_default": "⏳ Opening capture browser...",
    "reg.loading_btn": "⏳ Preparing...",
    "reg.new_tab": "New Tab (Please open your book)",
    "reg.tab_untitled": "Untitled",
    "reg.browser_ready_guide": "✅ Capture browser is ready (waiting in background). Ready to proceed.",
    "reg.browser_ready_status": "Status: Capture browser ready (background)",
    "reg.browser_login_guide": "🔐 Login/Auth required. Sign in on the dedicated browser, open your book, then click '[+] Select Region & Start Page in Browser'.",
    "reg.browser_login_status": "Status: Please sign in on the dedicated browser",
    "reg.browser_url_guide": "🌐 Opened target URL in capture browser. Check login/page display, then click '[+] Select Region & Start Page in Browser'.",
    "reg.browser_shown_status": "Status: Capture browser visible (Open book, then click 'Select Region & Start Page')",
    "reg.browser_shown_guide": "🌐 Dedicated browser is open. Sign in and open your book, then click '[+] Select Region & Start Page in Browser'.",
    "reg.browser_open_fail": "[!] Could not open capture browser. Please try again.",
    "reg.browser_err_title": "Browser Error",
    "reg.browser_open_err": "Could not open capture browser:\n{err}",
    "reg.browser_bg_loading": "⏳ Preparing capture browser in background...",
    "reg.browser_fg_loading": "⏳ Opening capture browser...",
    "reg.browser_first_open_guide": "🌐 Dedicated browser opened. Sign in and display your book, then click '[+] Select Region & Start Page in Browser' again.",
    "reg.select_region_status": "Status: Please select capture region (Flip method: {method})",
    "reg.probe_prepare_page": "⏳ Adjusting browser resolution and page layout...",
    "reg.probe_capture_page": "⏳ Capturing current page...",
    "reg.probe_flip_fail_title": "Page Flip Check Failed",
    "reg.probe_prepare_selector": "⏳ Preparing region selector...",
    "reg.cap_err_title": "Capture Error",
    "reg.browser_cap_err": "Failed to capture browser screen:\n{err}",
    "reg.browser_connect_fail": "[!] Could not connect to browser. Please try again.",
    "reg.browser_open_fail2": "[!] Could not open dedicated browser. Please try again.",
    "reg.browser_fetch_err": "Could not retrieve screen from browser.\n\nDetails: {err}",
    "reg.prot_title": "Screen Protection Detected",
    "reg.prot_body": "Screen protection (e.g., SetWindowDisplayAffinity) was detected on the target window, so Desktop Screen Capture cannot capture it.",
    "reg.vdisp_place": "⏳ Moving target window to virtual display...",
    "reg.vdisp_cap": "⏳ Capturing target screen (Virtual Display)...",
    "reg.vdisp_name": "Virtual Display",
    "reg.max_disp_placing": "⏳ Placing target window on highest-resolution display...",
    "reg.max_disp_confirm_title": "Confirm Highest-Resolution Display",
    "reg.max_disp_confirm_body": (
        "'Capture at Maximum Resolution' is enabled.\n"
        "Move and maximize the target window on the highest-resolution display (physical or virtual) for capture?\n\n"
        "Target Display: {label} ({w} × {h})\n\n"
        "* For reflowable books, the page layout may differ from the current display.\n"
        "* Choose 'No' to capture on the current display without moving the window."
    ),
    "reg.win_cap": "⏳ Capturing target screen (Window)...",
    "reg.pdisp_name": "Physical Display",
    "reg.pdisp_cap": "⏳ Capturing target screen (Physical Display)...",
    "reg.target_app_default": "Target App",
    "reg.screen_cap_err": "Failed to capture target screen:\n{err}",
    "reg.app_probe_loading": "⏳ Checking target app & page flip method...",
    "reg.monitor_cap_err": "Failed to capture target monitor/window:\n{err}",
    "reg.desktop_default": "Desktop",
    "reg.target_cap_loading": "⏳ Capturing target screen...",
    "reg.win_restore_warn": "Could not restore target window position (please restore manually).",
    "reg.diag_start_page_ok": "[OK] Start page preview updated | Resolution: {w} × {h} px",
    "reg.status_ready": "Status: Ready (Click Start to begin)",
    "reg.status_cancelled": "Status: Region selection canceled",
    "reg.guide_cancelled": "Guide: Select region -> Check Page 1 preview -> Click Start",
    "reg.full_screen_paren": "(Full Screen)",
    "reg.guide_full_set": "[OK] Full screen & start page set",
    "reg.guide_screen_mem": "[OK] Screen region ({w}×{h}px) saved | Open Page 1 in target app and click Ready",

    # --- window_picker ---
    "picker.guide": "🎯 Left-click on the book window (browser or app) you want to capture (Esc / Right-click to cancel)",
    "picker.hover_wait": "Move the cursor over the target window...",
    "picker.not_found": "No target window found (click on a window other than the desktop)",
    "picker.tag_browser": "🌐 Browser Detected",
    "picker.tag_app": "🖥 App Detected",
    "picker.confirm_title": "Confirm Capture Method (Browser Selected)",
    "picker.confirm_head": "🌐 A Browser Window Was Selected",
    "picker.confirm_target": "Target: {app} ({title})",
    "picker.confirm_desc": (
        "How would you like to capture?\n"
        "- Open in Capture Browser (Recommended): Copies the active tab URL and opens it in the dedicated capture browser.\n"
        "- Process in App Mode: Captures this existing window directly as displayed."
    ),
    "picker.btn_browser": "🌐 Open in Capture Browser (Recommended)",
    "picker.btn_screen": "🖥 Process in App Mode (Capture window directly)",
    "picker.btn_cancel": "✖ Pick Again",

    # --- initial_preview ---
    "iprev.title": "Initial Preview Check (First 2 Pages)",
    "iprev.header_title": "📷 Initial Preview: First 2 Captures (Verify Flip Direction & Region)",
    "iprev.spread_info": " | Split Spread: ON ({order})",
    "iprev.flip_setting": "Flip Setting: {desc}{spread}",
    "iprev.header_desc": "Check that Capture 1 (left) advances to the next page in Capture 2 (right) as intended, with no clipped text.",
    "iprev.warn_prefix": "⚠ Warning: {msg}",
    "iprev.notice_prefix": "💡 Note: {msg}",
    "iprev.ok_msg": "✅ Page transition verified (1st -> 2nd). Click 'OK: Continue Capture' if direction and region look good.",
    "iprev.card1_title": "1. First Capture (Start Page)",
    "iprev.flip_arrow": "Flip\n➔",
    "iprev.card2_title": "2. After Flip (2nd Capture)",
    "iprev.btn_cancel": "✖ Cancel & Return",
    "iprev.btn_reverse": "⇄ Reverse Flip & Re-capture ({key})",
    "iprev.btn_reverse_disabled": "⇄ Reverse Flip (Not supported for this key)",
    "iprev.tip_reverse": "If the flip direction is reversed, flips Left/Right (steps back 1 page if needed) and re-captures the first 2 pages.",
    "iprev.tip_reverse_disabled": "The current key (e.g., Space / PageDown) cannot be auto-reversed. Cancel and change it in Settings.",
    "iprev.btn_continue": "▶ OK: Continue Auto Capture",
    "iprev.res_fmt": "Resolution: {w} × {h} px",

    # --- capture_review / preview / zoom ---
    "rev.title_single": "Test Capture Preview",
    "rev.title_live": "Capturing & Live Preview",
    "rev.title_review": "Review Captured Pages & Remove Unwanted",
    "rev.head_review": "📷 Capture Complete: Page Thumbnails & Cleanup",
    "rev.guide_review": "Click a thumbnail to inspect on the right. Check unwanted pages (top-left or bottom-right button) and click Delete. (Shift+Click: range select, Ctrl+Z: undo)",
    "rev.btn_delete": "🗑 Delete Selected ({cnt})",
    "rev.btn_clear_sel": "Clear Selection",
    "rev.btn_undo": "↩ Undo Last Delete",
    "rev.btn_restore_all": "↩ Restore All",
    "rev.btn_select_suspect": "⚠ Select Duplicates/Blanks ({cnt})",
    "rev.preview_panel_title": "Selected Page Preview",
    "rev.btn_zoom": "🔍 Zoom In",
    "rev.no_page_selected": "No Page Selected",
    "rev.click_thumb_hint": "Click a thumbnail to\npreview it here",
    "rev.btn_prev_page": "◀ Prev Page",
    "rev.btn_next_page": "Next Page ▶",
    "rev.btn_mark_delete": "☑ Mark for Deletion",
    "rev.btn_unmark_delete": "☐ Unmark Deletion",
    "rev.btn_cancel_back": "✖ Cancel & Return",
    "rev.btn_stop_capture": "⏹ Stop Capture (Esc)",
    "rev.btn_stop_esc_only": "⏹ Press [Esc] Key to Stop Capture",
    "rev.btn_stopping": "⏹ Stopping...",
    "rev.badge_delete": "Delete",
    "rev.badge_dup_blank": "Dup/Blank",
    "rev.badge_dup": "Duplicate",
    "rev.badge_blank": "Blank",
    "rev.empty_live": "Captured pages will appear here...",
    "rev.empty_all_deleted": "All pages have been deleted.\nClick '↩ Restore All' to recover them.",
    "rev.no_pages": "No pages",
    "rev.rem_zero": "0 pages left",
    "rev.page_pos": "Page {cur} / {tot} ({name})",
    "rev.preview_err": "Preview error:\n{err}",
    "rev.head_single": "📷 Test Capture Preview",
    "rev.guide_single": "Inspect the captured image quality and framing. Click Close when done.",
    "rev.unit_page": "1 page",
    "rev.btn_close_x": "✖ Close",
    "rev.head_init_prev": "🔍 Initial Preview Check (First 2 Pages)",
    "rev.checking_cnt": "Checking: {cnt} page(s)",
    "rev.guide_live": "Captured pages appear here in real time. Press [Esc] or click '⏹ Stop Capture' to stop (click a thumbnail to zoom).",
    "rev.guide_live_passthrough": "⚡ Capturing (Click-Through & Excluded from Capture): Press the [Esc] key on your keyboard to stop",
    "rev.summary_review": "Captured: {orig} | Deleted: {rem} | Selected: {sel} | Remaining: {left}",
    "rev.action_ocr": "Proceed to OCR & Export",
    "rev.action_finish": "Confirm & Export",
    "rev.btn_proceed": "▶ {action} ({cnt} pages)",
    "rev.btn_no_left": "⚠ No pages remaining (please restore)",
    "rev.live_running": "{dot} Capturing automatically{dots} (Live Preview)",
    "rev.live_cnt_max": "Capturing: {cnt} / {max_p} pages | ⏱ {elapsed}",
    "rev.live_cnt": "Capturing: {cnt} pages | ⏱ {elapsed}",
    "rev.abort_confirm_title": "Confirm Cancel",
    "rev.abort_confirm_body": "Discard the {cnt} remaining captured page(s) and cancel?",
    "rev.all_selected_warn": "All pages are marked for deletion.\nUncheck at least one page to keep or clear selection.",
    "rev.confirm_del_title": "Confirm Deletion",
    "rev.confirm_del_body": "Delete the {sel} selected page(s) and {action} with the remaining {rem} page(s)?\n(Choose 'No' to return to review.)",
    "rev.action_ocr_verb": "proceed to OCR & Export",
    "rev.action_finish_verb": "confirm & export",
    "rev.prev_ident_head": "⚠ Screen did not change between Capture 1 and Capture 2",
    "rev.prev_ident_body": "The flip direction may be reversed or the target window is not receiving input. Try 'Reverse Flip & Re-capture' or 'Cancel & Return'.",
    "rev.prev_notice_head": "⚠ Please check capture region / split position",
    "rev.prev_notice_body": "{notices} (Inspect both pages and choose an action below.)",
    "rev.prev_ok_head": "✓ Page transition verified (1st -> 2nd)",
    "rev.prev_ok_body": "Confirm that Capture 1 (left) advances cleanly to Capture 2 (right) without clipped text.",
    "rev.prev_no_change": "No change",
    "rev.prev_no_img": "Could not retrieve image",
    "rev.prev_res_empty": "Resolution: -",
    "rev.zoom_title": "Zoomed Preview",
    "rev.zoom_close": "✖ Close (Esc)",
    "rev.zoom_header": "Zoomed Preview: Page {cur} / {tot} ({name})",
    "rev.zoom_load_err": "Could not load image",

    # --- region_selector_browser / screen / overlays ---
    "rsel.step1_guide": "Drag to adjust the capture region, then click '✔ Confirm Region' (or '← Change Page' to navigate to another page)",
    "rsel.step1_active": "▶ Step 1 / 2: Select Capture Region (Here)",
    "rsel.step1_done": "✔ Step 1 / 2: Capture Region (Confirmed)",
    "rsel.step2_idle": "Step 2 / 2: Select Start Page",
    "rsel.step2_active": "▶ Step 2 / 2: Select Start Page (Here)",
    "rsel.step2_guide": "Open Page 1, then click '✔ Set Start Page & Start'",
    "rsel.spread_off": "📖 Split Spread: OFF",
    "rsel.spread_on": "📖 Split Spread: ON",
    "rsel.tip_spread": "Enclose a two-page spread in one frame and split it into 2 single pages along the center divider.",
    "rsel.spread_on_status": "* Drag the orange dashed line horizontally to adjust split position (currently {pct}%)",
    "rsel.spread_off_status": "* Turn ON to split two-page magazine/book spreads into left and right pages",
    "rsel.btn_back_live_page": "← Change Page",
    "rsel.tip_back_live_page": "Return to the live floating bar to operate the browser/app directly and open a different page.",
    "rsel.btn_reload": "🔄 Reload Start URL",
    "rsel.tip_reload": "Reload the start URL to return to the cover / first page.",
    "rsel.btn_prev": "◀ Prev",
    "rsel.tip_prev": "Go to the previous page.",
    "rsel.btn_next": "Next ▶",
    "rsel.tip_next": "Go to the next page.",
    "rsel.btn_refresh": "🔄 Refresh (F5)",
    "rsel.tip_refresh": "Re-capture the current browser view to update the preview (F5).",
    "rsel.btn_login": "🔑 Login Browser",
    "rsel.tip_login": "Open the visible browser for manual sign-in if a login screen is shown.",
    "rsel.btn_cancel": "✖ Cancel (Esc)",
    "rsel.tip_cancel": "Cancel region selection and return to the main window (Esc).",
    "rsel.btn_confirm_region": "✔ Confirm Region (Enter)",
    "rsel.tip_confirm_region": "Confirm the selected region and proceed to Start Page selection (Step 2) (Enter).",
    "rsel.btn_confirm_start": "✔ Confirm Start Page (Enter)",
    "rsel.tip_confirm_start": "Confirm the currently displayed page as Page 1 and return to the main window (Enter).",
    "rsel.btn_reselect_region": "← Reselect Region",
    "rsel.tip_reselect_region": "Return to Step 1 to re-drag or fine-tune the capture region.",
    "rsel.btn_expand": "⛶ Expand (+10px)",
    "rsel.tip_expand": "Expand the selected region by 5px on all four sides.",
    "rsel.btn_shrink": "Shrink (-10px)",
    "rsel.tip_shrink": "Shrink the selected region by 5px on all four sides.",
    "rsel.order_auto": "Order: Auto",
    "rsel.order_rtl_fixed": "Order: R→L (Fixed)",
    "rsel.order_ltr_fixed": "Order: L→R (Fixed)",
    "rsel.order_auto_dir": "Order: Auto ({dir})",
    "rsel.tip_order": "Switch left/right page save order (Auto: follows flip / R→L: RTL / L→R: LTR).",
    "rsel.btn_center_50": "⚖ Center 50%",
    "rsel.tip_center_50": "Reset the center divider line back to 50%.",
    "rsel.err_op_fail": "⚠ Action Failed",
    "rsel.status_updated_start": "✓ Updated ({sec:.1f}s) [{label} | Click Confirm if this is Page 1]",
    "rsel.status_returned_start": "✓ Returned to start position ({sec:.1f}s) [{label}]",
    "rsel.status_updated": "✓ Updated ({sec:.1f}s) [{label}]",
    "rsel.status_no_change": "⚠ No screen change [{label}] (At first/last page, or input ignored)",
    "rsel.busy_sending": "⏳ Sending {label}...",
    "rsel.act_next": "Next",
    "rsel.act_prev": "Prev",
    "rsel.act_home": "First Page (Home)",
    "rsel.reloaded_ok": "✓ Reloaded start page",
    "rsel.reloading": "⏳ Reloading start page...",
    "rsel.reload_fail": "⚠ Reload Failed",
    "rsel.refreshed_ok": "✓ Screen refreshed",
    "rsel.refreshing": "⏳ Refreshing screen...",
    "rsel.refresh_fail": "⚠ Refresh Failed",
    "rsel.badge_left_2": "2. Left",
    "rsel.badge_left_1": "1. Left",
    "rsel.badge_right_1": "1. Right",
    "rsel.badge_right_2": "2. Right",
    "rsel.badge_confirmed_spread": "✔ Confirmed: {w} × {h} px | Split ({dir}, {pct}%)",
    "rsel.badge_sel_spread": "Region: {w} × {h} px | Split ({dir}, {pct}%) [Enter to Confirm]",
    "rsel.badge_confirmed": "✔ Confirmed: {w} × {h} px (X={x}, Y={y})",
    "rsel.badge_sel": "Region: {w} × {h} px (X={x}, Y={y}) [Enter to Confirm]",
    "rsel.status_confirmed_region": "✔ Region confirmed",
    "rsel.status_readjust": "You can adjust the region again",
    "rsel.bar_step2_live_guide": "Watch the live window and use '◀ Prev' / 'Next ▶' (or ←/→ keys) to navigate to Page 1, then click Confirm",
    "rsel.bar_btn_home": "⏮ First",
    "rsel.bar_sent_fmt": "⚡ Sent {label} ({count} total)",
    "rsel.live_p1_title": "▶ Step 1 / 2: Open a Page for Region Selection",
    "rsel.live_p1_guide": "Operate the browser/app directly to open a content page, then click below to select the region",
    "rsel.live_p1_guide_direct": "Operate the target app directly to open a content page, then click below to select the region",
    "rsel.live_p1_next": "⛶ Select Region on This Page",
    "rsel.live_p1_direct": "⛶ Select Region on This Page",
    "rsel.live_p2_title": "▶ Step 2 / 2: Open Start Page & Begin Capture",
    "rsel.live_p2_guide": "Operate the browser/app directly to open Page 1 (e.g., cover), then click 'Set Start Page & Start'",
    "rsel.live_p2_guide_direct": "Operate the target app directly to open Page 1 (e.g., cover), then click 'Set Start Page & Start'",
    "rsel.live_p2_back": "← Reselect Region",
    "rsel.live_p2_next": "✔ Set Start Page & Start",
    "rsel.bar_btn_cancel": "✖ Cancel",

    "rsel.screen_guide_fmt": "({src}) Drag to adjust capture region, then click '✔ Confirm Region'",
    "rsel.no_window": "None (Capture entire selected monitor)",
    "rsel.default_monitor": "Monitor 1 (Primary) — 1920×1080 (X=0, Y=0)",
    "rsel.method_dlg_title": "Select Screen Capture Region Method",
    "rsel.method_dlg_head": "Select Screen Capture Region Method",
    "rsel.method_dlg_desc": "Normally use Method 1 to drag directly on screen. Use Method 2 for virtual displays or scaled window previews.",
    "rsel.method_1_head": "Method 1: Drag Directly on Desktop Screen (Standard)",
    "rsel.method_1_btn": "⛶ Drag Directly on Desktop Screen",
    "rsel.method_2_head": "Method 2: Select Monitor / Window for Scaled Preview (High-Res / Virtual Display)",
    "rsel.method_2_mon": "Monitor:",
    "rsel.method_2_win": "Window:",
    "rsel.method_2_refresh": "🔄 Refresh",
    "rsel.method_2_move_max": "Move & maximize selected window on target monitor before capture (recommended for 4K virtual display)",
    "rsel.method_2_tip": "Moves and maximizes the selected e-book app window on a 4K virtual monitor for high-res preview capture.",
    "rsel.method_2_btn": "📷 Open Scaled Preview Selector",
    "rsel.method_cancel": "Cancel (Esc)",

    "rsel.ovl_spread_hint": " (Split Spread ON: adjust divider after confirming)",
    "rsel.ovl_normal_hint": " (Then navigate to Page 1 / cover)",
    "rsel.ovl_drag_hint": "⛶ Drag to select capture region{hint} | Esc: Cancel",
    "rsel.ovl_spread_suffix": " | Split Spread",
    "rsel.ovl_badge": " Region: {w} × {h} px{suffix} ",
    "rsel.bar_step2": "▶ Step 2 / 2: Open Page 1 (cover) in the target app to start",
    "rsel.bar_region_fmt": "Region: {w} × {h} px | * Ensure Page 1 is inside the green frame, then click Start",
    "rsel.bar_split_pos": "📖 Split Position: {pct}%",
    "rsel.bar_left": "◀ Left",
    "rsel.bar_center": "Center 50%",
    "rsel.bar_right": "Right ▶",
    "rsel.bar_test_cap": "📷 Test Capture",
    "rsel.bar_tip_test": "Capture one test frame inside the green frame and inspect it in the main preview.",
    "rsel.bar_reselect": "← Reselect Region",
    "rsel.bar_tip_reselect": "Restart dragging to reselect the capture region.",
    "rsel.bar_ready": "✔ Set Start Page & Start",
    "rsel.bar_tip_ready": "Click after opening Page 1. Updates preview and begins auto capture immediately.",

    # --- Settings Quality Presets & Misc UI ---
    "settings.preset.standard": "Standard (FHD / Fast)",
    "settings.preset.4k": "High-Res (4K)",
    "settings.preset.max_auto": "Max Quality (Auto-Optimize)",
    "settings.preset.custom": "Custom",
    "wp.window": "Window",
    "gui.status_prefix": "Status: {msg}",
    "gui.status.initial_preview": "Status: Checking Initial Preview (Verify first 2 pages)",
    "gui.pct.checking": "Checking",

    # --- Region / Browser Controller ---
    "reg.err_open_browser_guide": "[!] Failed to open the dedicated browser. Please try again.",
    "reg.err_browser_title": "Browser Error",
    "reg.source_url_fail_title": "Could Not Get Page URL",
    "reg.source_url_fail_guide": "[!] Failed to get the URL from the selected browser. Please try again.",
    "reg.source_url_fail_body": "Could not retrieve the URL from the selected browser tab.\nTo avoid accidentally opening the previous page, the operation was stopped.\n\nKeep the target tab visible and click 'Select Region' again.\nIf the issue persists, re-select the capture source in Step 1.",
    "reg.vdisp_placing": "⏳ Moving target window to virtual display...",
    "reg.vdisp_capturing": "⏳ Capturing target screen (Virtual Display)...",
    "reg.toast_region_set": "Region {size} and start page set. Starting auto capture.",
    "reg.guide_region_set": "[OK] Region {size} and start page set",
    "browser.untitled": "Untitled",
    "browser.disconnected": "Not connected",
    "browser.status_connected": "Browser connected",
    "browser.status_launched": "Browser launched",
    "browser.status_verified": "Browser connection verified",
    "browser.err_launch": "Browser launch error: {err}",
    "browser.err_debug_timeout": "Timed out connecting to browser debug port.",
    "browser.err_firefox_not_found": "Mozilla Firefox was not found.",
    "browser.err_browser_not_found": "Google Chrome / Microsoft Edge / Mozilla Firefox was not found.",
    "browser.err_init": "Browser initialization error: {err}",
    "browser.err_no_tabs": "No open browser tabs found. Click '[+] Select Region & Start Page in Browser' to launch the browser.",
    "browser.err_no_ws_url": "Could not retrieve tab WebSocket debug URL.",
    "browser.err_empty_screenshot": "Empty screenshot data was returned.",

    # --- Capture Diagnostics ---
    "diag.flip.left": "← Left Key (Vertical / RTL)",
    "diag.flip.right": "→ Right Key (Horizontal / LTR)",
    "diag.flip.click_left": "Left Screen Click (Vertical / RTL)",
    "diag.flip.click_right": "Right Screen Click (Horizontal / LTR)",
    "diag.flip.swipe_right": "Swipe Right (L→R / Vertical RTL)",
    "diag.flip.swipe_left": "Swipe Left (R→L / Horizontal LTR)",
    "diag.flip.url_page": "URL Page (+1)",
    "diag.flip.url_page_prev": "URL Page (-1)",
    "diag.flip.space": "Space Key",
    "diag.flip.pagedown": "PageDown Key",
    "diag.edge.top": "Top edge",
    "diag.edge.bottom": "Bottom edge",
    "diag.edge.left": "Left edge",
    "diag.edge.right": "Right edge",
    "diag.edge.sep": ", ",
    "diag.edge_clip_msg": "Text or graphics are touching near the {edges} (please check if the frame is too tight).",
    "diag.seam_overlap_msg": "Text or lines may be overlapping near the spread split divider (center line).",
    "diag.identical_warn": "The 1st and 2nd captures are nearly identical (the page may not have turned). Check target window focus and flip key (←/→/click).",
    "diag.pair_clip_notice": "Text or graphics are touching near the {edges} (check for clipped text at the edges).",
    "diag.pair_seam_notice": "Text or lines may be overlapping near the spread divider (check that characters are not split).",

    # --- Flip Probe ---
    "probe.no_method": "  - No testable methods available",
    "probe.fail_msg": "No working page-flip method was found during pre-check ({mode}).\n\nAttempts:\n{detail}\n\nPlease make sure a book content page is open and ready for input, then try again.",
    "probe.res_ok": "{label}: Success",
    "probe.res_no_change": "{label}: No screen change",
    "probe.res_err": "{label}: Error ({err})",
    "probe.checking_url": "⏳ Checking flip method (1/4: URL page number)...",
    "probe.url_ok": "URL Page Number: Success",
    "probe.url_no_change": "URL Page Number: No screen change",
    "probe.url_no_pattern": "URL Page Number: No matching pattern (url={url})",
    "probe.url_err": "URL Page Number: Error ({err})",
    "probe.url_skipped": "URL Page Number: Skipped in app mode",
    "probe.checking_fmt": "⏳ Checking flip method ({step}: {label})...",
    "probe.mode_browser": "Browser Mode / Headless",
    "probe.mode_vdisp": "Virtual Display",
    "probe.mode_pdisp": "Physical Display",
    "probe.mode_app_fmt": "App Mode / {disp}",
    "probe.step.arrow": "2/4: Arrow Keys",
    "probe.step.swipe": "3/4: Swipe",
    "probe.step.click": "4/4: Click",
    "probe.step.retry_arrow": "Retry: Arrow Keys",
    "probe.step.retry_pgdn": "Retry: PageDown",
    "probe.step.retry_space": "Retry: Space",
    "probe.step.retry_outer": "Retry: Outer Click",
    "probe.lbl.arrow_left": "Arrow Key (◀ Left)",
    "probe.lbl.arrow_right": "Arrow Key (▶ Right)",
    "probe.lbl.swipe_right": "Swipe (◀ L→R)",
    "probe.lbl.swipe_left": "Swipe (▶ R→L)",
    "probe.lbl.click_left": "Click (◀ Left Edge)",
    "probe.lbl.click_right": "Click (▶ Right Edge)",
    "probe.lbl.click_left_in": "Click (◀ Inner Left)",
    "probe.lbl.click_right_in": "Click (▶ Inner Right)",
    "probe.lbl.focus_arrow_left": "Focused Arrow Key (◀ Left)",
    "probe.lbl.focus_arrow_right": "Focused Arrow Key (▶ Right)",
    "probe.lbl.pagedown": "PageDown Key",
    "probe.lbl.space": "Space Key",
    "probe.lbl.outer_left": "Click (◀ Far Left Edge)",
    "probe.lbl.outer_right": "Click (▶ Far Right Edge)",

    # --- Detector ---
    "det.zero_size": "Image size is zero.",
    "det.blackout": "Screen is nearly black (mean: {mean:.1f}, std: {std:.1f}). Window rendering capture may have failed.",
    "det.uniform": "Entire screen is a uniform solid color (std: {std:.2f}). Content may not have been captured properly.",
    "det.whiteout": "Entire screen is nearly white / blank (mean: {mean:.1f}, std: {std:.2f}). Page rendering may not have finished.",
    "det.ok": "OK",
    "det.loading_edge": "Possible loading placeholder screen (edge={edge:.4f}, std={std:.1f}, blocks={blocks})",
    "det.loading_spread": "One side of the spread may be a loading placeholder (L:edge={le:.4f}/mean={lm:.1f}, R:edge={re:.4f}/mean={rm:.1f})",
    "det.notice_footer": (
        "--------------------------------------------------\n"
        "[Important Notice on Copyright & Terms of Service]\n"
        "* This tool is intended solely for private personal use (such as personal study/research).\n"
        "* Always comply with the terms of service and copyright laws of the target content, e-book, and software.\n"
        "* Actions prohibited by service terms, or unauthorized sharing, redistribution, or publication of captured data, are strictly prohibited."
    ),
    "det.guide_protected": (
        "[Screen Protection Detected: Cannot Capture]\n\n"
        "The target window has an OS screen-capture protection attribute (SetWindowDisplayAffinity, etc.), so this screen cannot be captured.\n"
        "Changing settings will not allow capture. Please check the target content's terms of service.\n\n"
        "{footer}"
    ),
    "det.guide_blackout": (
        "[Troubleshooting Blank / Solid-Color Screen]\n\n"
        "No screen protection attribute was detected, but the captured screen appears completely black or a single solid color.\n\n"
        "■ Common Causes & Checks (when protection is not detected):\n"
        "1. Check Window Visibility:\n"
        "   - Ensure the target window is not minimized or hidden behind other windows.\n"
        "   - Verify that the capture region covers the target content properly.\n\n"
        "2. Check Hardware Graphics Acceleration:\n"
        "   - Hardware acceleration (GPU rendering) in browsers or apps can cause black capture frames.\n"
        "   - If needed, temporarily review the 'Graphics Acceleration' setting in the target app or browser.\n\n"
        "{footer}"
    ),

    # --- Pipeline / Capture / OCR ---
    "pipe.probing_8k": "Probing target max resolution in 8K headless browser...",
    "pipe.probing_done": "Max resolution probe complete",
    "pipe.capturing": "Capturing...",
    "pipe.reversing": "Reversing flip direction and re-capturing...",
    "pipe.saving_img_pdf": "⏳ Saving Image-only PDF...",
    "pipe.saving_ren_pdf": "⏳ Saving Rendered Typeset PDF...",
    "pipe.saving_sch_pdf": "⏳ Saving Searchable PDF...",
    "pipe.saving_fixed_epub": "⏳ Saving Fixed-Layout EPUB...",
    "pipe.saving_epub": "⏳ Saving EPUB e-book...",
    "pipe.batch_complete": (
        "[Batch Image Capture Complete]\n\n"
        "- Captured Pages: {cnt} pages total\n"
        "- Temp Image Folder: {dir}\n\n"
        "* OCR is turned OFF, so text extraction was skipped.\n"
        "* You can export the captured images anytime via 'Save Image PDF' or 'Save Image EPUB' in Step 5."
    ),
    "pipe.ocr_start": "Starting OCR processing ({cnt} pages total)...",
    "pipe.ocr_err": "An error occurred while running ndlocr-lite. Please check the logs.",
    "pipe.structuring": "Analyzing document structure and generating Markdown/text...",
    "cap.protected": "Cannot capture: OS screen protection attribute (SetWindowDisplayAffinity, etc.) detected.",
    "cap.refocus_retry": "No screen change detected. Re-focusing target and retrying...",
    "cap.retry_click_same": "No screen change. Retrying click flip in the same direction...",
    "cap.auto_click_try": "No change from key input. Trying screen click flip...",
    "cap.edge_click_retry": "No screen change. Retrying with window edge click...",
    "cap.tag_click": " [Click Flip]",
    "cap.tag_spread": " [Spread Split]",
    "cap.split_lr": "L/R Split, ",
    "cap.split_tb": "T/B Split, ",
    "cap.captured_page": "Captured page {page}{tags}",
    "cap.captured_page_wait": "Captured page {page} ({split}render {sec:.2f}s){click}",
    "cap.focus_lost_stop": "Stopped automatically to prevent accidental input because focus moved to another window.",
    "cap.stopped": "Stopped.",
    "cap.max_pages_reached": "Reached target page limit ({max_p}).",
    "cap.esc_stopped": "Stopped by Esc key.",
    "cap.end_reached": "Reached last page (no further change detected, MAE={mae:.2f})",
    "cap.loop_stopped": "Reached last page (ping-pong loop prevented, MAE={mae:.2f})",
    "bcap.spread_retry": "No screen change detected. Trying next spread (+2)...",
    "bcap.check_last": "Checking if last page...",
    "bcap.refocus_retry": "No screen change detected. Re-checking focus and retrying...",
    "bcap.try_click": "No change from key flip. Trying click flip...",
    "bcap.final_check": "Verifying if final page...",
    "bcap.end_no_change": "Reached last page (no change, {cnt} pages total).",
    "bcap.end_loop": "Reached last page (ping-pong loop prevented, {cnt} pages total).",
    "bcap.loop_check": "Detected back-and-forth screen change. Checking if last page...",
    "bcap.fetched_page": "Fetched page {page}{tag}",
    "ocr.bg_preparing": "Preparing OCR engine in background...",
    "ocr.ready": "OCR engine ready",
    "ocr.waiting_init": "Waiting for OCR model initialization...",
    "ocr.starting": "Starting OCR analysis...",
    "ocr.processing": "Running OCR: {cur}/{tot} pages {pct}",

    # --- PDF Inspector / Verifier / Win32 / Probe ---
    "pdfinsp.no_ocr": "No OCR data (Image only)",
    "pdfinsp.searchable": "Searchable PDF (Scanned images + embedded text)",
    "pdfinsp.electronic": "Digital PDF (Vector text)",
    "pdfinsp.image_only": "No OCR data (Scanned images only / No text detected)",
    "pdfinsp.compat_ok": "Compatible (Full-text search & selection supported)",
    "pdfinsp.compat_ng": "Not supported (No OCR text)",
    "pdfinsp.not_found": "PDF file not found: {path}",
    "pdfinsp.report": (
        "# 📄 PDF Inspection Result: {name}\n"
        "- **Classification**: {kind}\n"
        "- **Total Pages**: {total} pages\n"
        "- **Pages with Text**: {text_pages} pages\n"
        "- **Total Characters**: approx. {chars} chars\n"
        "- **Searchability**: {compat}\n"
    ),
    "pdfinsp.detected_heading": "## Detected Existing Text Content:",
    "pdfinsp.page_heading": "\n### Page {p}",
    "pdfinsp.no_text_page": "*(No text)*",
    "pdfinsp.no_text_all": "\n*(No text data was detected)*",
    "pdfinsp.rendering_page": "Rendering PDF pages ({cur}/{tot})...",
    "ver.sig_mismatch": "Signature mismatch (tampering detected)",
    "ver.not_found": "File not found: {path}",
    "ver.pdf_meta": "PDF Metadata",
    "ver.pdf_trans_layer": "Transparent Text Layer (p.{p})",
    "ver.pdf_text_layer": "Text Layer (p.{p})",
    "ver.pdf_qr": "Page QR Code (p.{p})",
    "ver.no_trace_pdf": "No traceability info (QR code / signature) was detected.",
    "ver.epub_zw": "XHTML Zero-Width Watermark ({name})",
    "ver.epub_text": "XHTML Body / Colophon ({name})",
    "ver.epub_opf": "OPF Metadata ({name})",
    "ver.epub_qr": "Page Image QR Code ({name})",
    "ver.epub_err": "EPUB parse error: {err}",
    "ver.no_trace_epub": "No traceability info (zero-width watermark / QR / signature) was detected.",
    "ver.text_label": "Text",
    "ver.empty_text": "Target text for verification is empty.",
    "ver.zw_stego": "Zero-Width Invisible Chars (Steganography)",
    "ver.text_sig": "Text Body Signature",
    "ver.no_trace_text": "No traceability signature (zero-width chars or token) was detected.",
    "ver.read_err": "File read error: {err}",
    "ver.unsupported_fmt": "Unsupported file format: {ext} (Supports PDF, EPUB, MD, TXT)",
    "win32.primary": " (Primary)",
    "win32.sub": " (Sub / Virtual)",
    "win32.monitor_fmt": "Monitor {idx}{tag}",
    "win32.minimized": "Minimized",
    "win32.win_not_found": "Specified window not found (it may have been closed).",
    "win32.access_denied": "Access denied",
    "win32.move_denied": "Access denied when moving or controlling target window. Apps running as Administrator cannot be controlled.",
    "win32.move_failed": "Failed to move or control target window. Apps running as Administrator may not be controllable.",
    "win32.sel_not_found": "Selected window not found (it may have been closed).",
    "probe.res_fallback": "Could not auto-detect max resolution; continuing with manual setting ({label}, DPR {dpr})",
    "probe.res_vector": "{tag} Probe: Vector/text-dominant content, applying cap ({label}, DPR {dpr})",
    "probe.res_native": "{tag} Probe: Native {w}×{h}px -> auto-applying {label} (DPR {dpr})",
    "probe.res_conn_fallback": "Browser connection failed; falling back to manual setting ({msg})",

    # --- License / Free Limit ---
}
