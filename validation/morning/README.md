# 朝予想の起動遅延対策（研究用、未有効化）

12月29日の main #52447098516 は予定07:15、作成13:14:01、ジョブ開始13:14:07、収集13:14:11〜12、終了13:14:18（JST）。初回コミット 5b45eca は128R保存、88R締切済み。実行作成前の遅延を対象とする。GitHub 内部の遅延理由と早朝の入力可否は未確定。

承認後の案は、GitHub cron に依存しない既存の朝処理から JST 07:15、07:30 に node validation/morning/probe.cjs を呼ぶ。読み取り権限の gh が必要。出力が起動案の場合のみ別途承認された呼び出し側が main の daily-predictions.yml に morning_day を渡す。現状は GET と提案出力だけで、タイマー登録・dispatch は行わない。
入力の判定は保守的で、全掲載レースの当日日付、未締切、6人の全国勝率を要求する。掲載自体がないレースは検出できない。取得エラーは異常終了。取得不可の場合は既存 cron が残る。
本番候補では同一 concurrency 内で main 最新版を再読込し、既存予想を検査する。保存済みなら自動起動を抑止するため、部分保存の追加取得には従来の入力なし手動実行が必要。承認時は gate.cjs と daily-predictions.yml を一緒に反映する。研究ブランチでは本番ジョブを実行しない。

オフライン検証は node --test validation/morning/test.cjs と node tools/test_workflow_safety.cjs で行う。
