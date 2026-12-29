# 朝予想の起動遅延対策（研究用、未有効化）

12月29日の main #52447098516 は予定07:15、作成13:14:01、ジョブ開始13:14:07、収集13:14:11〜12、終了13:14:18（JST）。初回コミット 5b45eca は128R保存、88R締切済み。実行作成前の遅延を対象とする。GitHub 内部の遅延理由と早朝の入力可否は未確定。

承認後の案は、GitHub cron に依存しない既存の朝処理から JST 07:15、07:30 に node validation/morning/probe.cjs を呼ぶ。読み取り権限の gh が必要。出力が起動案の場合のみ別途承認された呼び出し側が main の daily-predictions.yml に morning_day を渡す。現状は GET と提案出力だけで、タイマー登録・dispatch は行わない。
入力の判定は保守的で、全掲載レースの当日日付、未締切、各艇に全国勝率・当地勝率・モーター2連率・平均ST・当地3連率・展示タイムのうち1つ以上の正の有限値を要求する。掲載自体がないレースは検出できない。取得エラーは異常終了。取得不可の場合は既存 cron が残る。
本番候補では同一 concurrency 内で main 最新版を再読込し、既存予想を検査する。保存済みなら自動起動を抑止するため、部分保存の追加取得には従来の入力なし手動実行が必要。承認時は gate.cjs と daily-predictions.yml を一緒に反映する。研究ブランチでは本番ジョブを実行しない。

オフライン検証は node --test validation/morning/test.cjs と node tools/test_workflow_safety.cjs で行う。

## 実測の記録

GitHub Actions から独立したタイマーで python3 -B validation/morning/record.py を実行する。gh、Node、Python Playwright、/usr/bin/chromium が必要。07:10、07:25 JST の事前起動で対象分まで最大6分待つ。07:15、07:30 の各分内に取得・判定できたものだけ採用する。早朝の404は未公開の観測として記録し、公開成功には含めない。ステータス参照失敗や時刻超過は欠測。既存データと実行中の有無を照合するだけで dispatch しない。

以降は当日JSONを確認できたら一時ブラウザで当日の自動予想を開き、買い目の表示を確認する。初回確認時刻は実際に閲覧できた時刻の上限であり、配信開始の瞬間ではない。サイト確認と両方の枠が揃った日だけを python3 -B validation/morning/observe.py summary で集計する。欠測日は翌日以降に繰り越し、過去分を再構成しない。記録は研究ブランチ data/research/morning-observations/YYYY-MM-DD/HHMM.json に新規作成のみ。天候は締切10分超の対象で未確定結果を確認し、未配信・異常値を区別する。観測時刻は不明のまま保持する。

テストは python3 -B -m unittest discover -s validation/morning で実行する。
