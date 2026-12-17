# v14 日次成績（研究専用）

対象は research/result-v14-20261203。公式の全国成績 K ファイルを日単位で扱う。朝の予想対象に限定しない。予想、購入額、払戻、アプリから独立した検証用データ。

## 収集と確認

リポジトリ直下、Python 3.12 で実行する。

```sh
python3 -m pip install -r validation/v14-history/requirements.txt
python3 -B validation/v14-history/collect.py
python3 -B validation/v14-history/collect.py --check
python3 -B -m unittest discover -s validation/v14-history
```

- 引数なしでは日本時間の昨日まで30日と持ち越し分を確認する。日付固定の例は `--end 2026-12-17 --days 1`。保存済みJSON、任意の `--cache` にある YYMMDD.lzh、公式配信の順に優先。LZHは1日単位であるため、欠損日だけを最大3回試行する。データ欠損・日付不一致・重複を含む日を確定せず、pending.json に失敗理由を残す。確定済みファイルは上書きしない。既存ファイルの破損・競合は履歴から復元し、再確認する。
- data/research/v14-daily/ の日別JSON・coverage.csv・pending.jsonを同じコミットとして研究ブランチに保存する。JSONには公式URLと取得したLZHのSHA-256を含む。Actions成果物には依存しない。Git履歴は元の圧縮ファイルを含まない。
- 研究ブランチへの対象ファイルのpushで、読み取り専用Actionsが履歴と再実行を検証する。時刻起動は含まない。GitHubのscheduleは既定ブランチが対象。日次起動の検証は日付を進めた連続実行で行う。

## 判定と分母

Kファイルの「中　止」は cancelled、「レース不成立」は race_void として対象外。3連単だけの不成立を含む trifecta_void は競走自体が成立しているので決まり手・登録番号・進入の集計対象。K0/K1は欠場で登録番号を保持し、進入の分母から除外する。L0/L1で公式進入欄が空白なら late_start_no_course として分母に残す。進入はCP932の47バイト目だけを参照し、枠番や着順から補わない。その他の空欄や未知の形式は再取得対象。未取得日は0件の開催日とみなさず、日別取得率の外にある pending.json と日付の連続性を併せて確認する。

初回範囲は2026-11-18〜2026-12-17。12月2日は全144R。朝の予想にある142Rと同じキーの公式HTMLで決まり手と登録番号・進入を照合済み。差分は鳴門1Rと芦屋1R。11月18日常滑7Rの1号艇と11月20日平和島7Rの5・6号艇は公式スタート図にも登場せず、進入欄は空白。
