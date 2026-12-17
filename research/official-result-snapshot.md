# 保存済みの公式結果から進入コースを抽出（v14研究用）

公式結果取得時の ZIP を解凍し、`manifest.json` と `会場-レース.html` があるディレクトリを入力にする。既存ファイルや本番データは変更しない。Python 3.10 以上、追加ライブラリ不要。

```sh
python3 research/parse_official_results.py /path/to/unzipped-probe --output /tmp/v14-results.json
python3 -m unittest discover -s research/tests -p 'test_parse_official_results.py'
```

- レースごとに、着順表の艇番・選手登録番号とスタート情報の上からの並び（実進入1コースから順）を艇番で結合する。勝者艇番と決まり手はレース単位。欠場艇の登録番号は残し、進入コースは `null` にする。
- 公式結果の専用見出しが「レース中止」等で、結果表が存在しない場合だけ `cancelled`。HTMLなし、項目なし、重複や表間の不一致は `unresolved`。本文やお知らせにある文言だけでは中止判定しない。
- 未判定があってもJSONを出力し、終了コード1で通知する。出力は上書きしない。再取得は行わない。
- 実データ確認：[2026-12-02 保存分](https://github.com/Dohi46/boat-navi-elite/actions/runs/47600787466) 142Rのうち結果あり130R、中止12R、未判定0R。これは1日分の検証で、他のHTML形式への対応やシーズン全体の抽出率は未検証。

## 日別の保存と取得率

リポジトリ直下で次を実行する。入力は同じ研究用取得処理の manifest.json と保存済みHTML。別の日を同じ出力先に渡すと日付ごとに蓄積する。

```sh
python -m research.v14_daily /path/to/unzipped-probe /tmp/v14-daily
```

- 中止とレース不成立を分母から除き、欠場艇は実進入の分母からだけ除く。未解決は分母に残し、理由を表示してその日の保存を止める。
- 同じ日付の同一結果は再保存しない。内容が異なる場合は競合エラーとし、元のファイルを保持する。
- 研究用の push 検証では 2026-12-02 のスナップショットを再生成し、v14-daily 成果物として30日間保持する。定期実行・本番連携は行わない。
