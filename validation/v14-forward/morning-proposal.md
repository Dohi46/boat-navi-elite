# 朝予想の公開改善案（未適用）

12月20〜26日の定刻から実行作成までの遅れは中央値4時間12分31秒。
作成後の開始待ちは中央値7秒、ジョブは11秒。目標は8時30分までの公開。
以下は承認後の案。外部の定刻実行から既存 workflow_dispatch を main 指定で
7:00 JST に呼び出す。7:15、7:30に公開JSONの日付・件数・時刻を確認。
main に当日分がある場合は再生成せず Pages の状態を確認する。
未作成時のみ、実行中・待機中の同一処理がなく、入力日付・出走表が正しい場合に限り
再依頼する。8:00に未公開なら通知する。外部起動を先に試験し、安定を確認してから
既存定刻起動を外す。失敗時は下記差分を戻し外部起動を停止する。

対象 .github/workflows/daily-predictions.yml （最終切替案）

```diff
 on:
-  schedule:
-    - cron: '15 22 * * *' # 07:15 JST (UTC previous day)
   workflow_dispatch:
```

外部起動側の処理案（擬似コード）

```diff
+ if public_snapshot_valid(today): return
+ if main_snapshot_exists(today): monitor_pages(); return
+ if active_or_queued() or not inputs_ready(today): alert(); return
+ dispatch("daily-predictions.yml", ref="main")
```

切替前に7日間、書き込みなしで起動時刻・入力準備・重複抑止を測る。
実公開の改善は未検証。公開処理と締切ルールの変更は含まない。
