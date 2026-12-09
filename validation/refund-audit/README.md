# 返還を含む回収率の照合（研究用）

2026-12-06の[保存スナップショット](https://github.com/Dohi46/boat-navi-elite/blob/aea41e5289d3ff8464eac64d8f19b0a3dfd85869/data/auto/2026-12-06.json)を読み、[公式払戻一覧](https://www.boatrace.jp/owpc/pc/race/pay?hd=20261206)の156レースと突き合わせる。返還表示の6件（丸亀11R、宮島8・9R、徳山10R、福岡6・10R）は公式の各結果ページで返還艇を確認した。福岡12Rは公式中止。固定の根拠を使用し、ネットワークアクセス・予想変更・保存データの上書き・本番連携は行わない。

```sh
node --test validation/refund-audit/audit.test.cjs
node validation/refund-audit/audit.cjs /path/to/frozen-2026-12-06.json validation/refund-audit/official-2026-12-06.json
```

- 156Rの内訳は結果あり155R・中止1R・未判定0R。155Rの勝ち組番・払戻は保存結果と一致。返還は21点、仮想2,100円。
- 現行と同じく中止分の仮想購入額を除外した比較では、55,500 ÷ 77,500 = 71.6% から、57,600 ÷ 77,500 = 74.3% へ。的中は42Rのまま。全点返還は不的中の分母から外す。
- [公式方式](https://www.boatrace.jp/owpc/pc/extra/tb/kinou/kekka.html)に合わせ、中止分も購入・返還の両方に含める参考値は、58,100 ÷ 78,000 = 74.5%。この指標と中止分を除いた比較値は別々に出す。
- 根拠未提供は不的中にも中止にもせず未判定とする。CLIは未判定または保存済みの勝ち払戻との不一致が残れば終了コード1を返す。特殊払戻を推定しない。この固定日は他の日や公開画面の検証を代替しない。
