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
