# Contributing to PageAutoFlow-Core

PageAutoFlow-Core へのご関心・コントリビューションを歓迎します。

## 開発環境セットアップ

Python 3.12 以上と `uv` を推奨しています。

```bash
uv sync --dev
```

## テスト・静的解析の実行

Pull Request を作成する前に、以下のチェックがすべて通過することを確認してください。

```bash
# Lint チェック
uv run ruff check src tests

# 型チェック
uv run mypy src/kkocr

# 単体テスト
uv run python -m pytest

# 再現可能ベンチマーク（Track A：OCR 推論なし・高速）
uv run python -m benchmarks.run_all --track a
```

## コントリビューションのガイドライン

- **再現性**: 読み順復元や表構造復元のアルゴリズムを改善する場合は、対応する単体テストまたはベンチマークケースを追加してください。
- **プライバシー原則**: 出力ファイルやメタデータに PC 名・OS ユーザー名・ハードウェア端末 ID を含める変更は受け入れません。
- **ライセンス**: 本リポジトリへのコントリビューションは Apache License 2.0 の下で提供されるものとします。
