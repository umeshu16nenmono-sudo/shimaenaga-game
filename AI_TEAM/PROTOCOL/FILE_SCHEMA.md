# FILE_SCHEMA — ファイル形式とID採番

更新: 2027-01-01

## ID採番（二重登録防止）
- 指示ID: `REQ-YYYYMMDD-NNN`（NNNはその日の連番、001から）
- 相談ID: `CONSULT-YYYYMMDD-NNN`
- 採番前に、対象フォルダと `SYSTEM_LOG/` を検索し、同じ日付の最大番号+1を使う。
- 登録前に原文の完全一致と、要旨の重複を検索する。同じ指示が既にあれば新規作成せず、既存IDへ追記する。
- IDは一度使ったら再利用しない。取り消しの場合もファイルは残し、状態を取り消しにする。

## USER_REQUESTS の形式
```markdown
# REQ-YYYYMMDD-NNN
- 日時: YYYY-MM-DD HH:MM JST
- 対象: ROGUELIKE / SUGOROKU / SHIMAENAGA_PWA / SYSTEM
- 状態: 未着手 / 進行中 / 完了 / 取り消し

## 原文（変更・削除しない）
> ユーザーの言葉そのまま

## 解釈（Muse）
- 解釈と前提。原文と分ける。

## 対応
- 実装、確認、未確認を分けて追記する。
```

## REVIEWS の形式
```markdown
# CONSULT-YYYYMMDD-NNN
- 日時:
- 対象:
- 相談内容の要旨:
- 回答の要点:
- 採用 / 不採用と理由:
- 参照commit:
```

## 各プロジェクトのファイル
PROJECT.md（概要と本体の場所）、GAME_BIBLE.md（世界観）、SCENARIO.md、GAME_SYSTEM.md、GIMMICKS.md、CHARACTERS.md、CURRENT_STATE.md（現在地。実装済み・検証済み・未確認を分ける）、DECISIONS.md、TASKS.md、CHANGELOG.md、USER_REQUESTS/、REVIEWS/、TESTS/（検査結果）。
