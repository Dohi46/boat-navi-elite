# 公式結果との突き合わせ（v14研究用・未接続）

予想スナップショットを読み取り、確認済みの公式根拠と照合して独立したレポートを出す。予想・既存結果・本番ファイルは変更しない。Node.js 22、追加ライブラリ不要。公式サイトへのネットワーク取得やRECORDとの連携は行わない。

```sh
node research/reconcile-official-results.cjs pr-5-nov20.json research/tests/fixtures/official-evidence-2026-11-20.json /tmp/v14-reconciliation.json
node --test research/tests/reconcile-official-results.test.cjs
```

- `result`: 既存結果はそのまま。公式の3連単が確認できた欠損だけを別レポートに補完し、確定分の集計対象にする。
- `cancelled`: 公式に明示された中止のみ。集計・再取得から除外する。
- `unresolved`: 根拠なし、対象日違い、同一レースへの重複のときは確定せず、再取得対象に残す。テストでは、翌パスで欠損分だけを問い合わせることと、3回試行後も未判定を保持することを確認。CLIは保存済み根拠で1回だけ照合し、未判定があればJSONを残して終了コード1を返す。
- 公式根拠のJSONは照合済みの事実を手動で記録した固定入力。プログラムはその出典を独立に照会したり、的中・回収率そのものを算出したりしない。

| 検証日 | 予想 | 保存済み | 補完 | 中止 | 残る未判定 |
|---|---:|---:|---:|---:|---:|
| 11/20 | 144 | 115 | 7 | 22 | 0 |
| 11/19 | 132 | 120 | 0 | 12 | 0 |

11/20は[当時のPR #5スナップショット](https://github.com/Dohi46/boat-navi-elite/blob/450c86da1feaf409053a7558877e13a33682e5bc/data/auto/2026-11-20.json)で確認。[公式払戻一覧](https://www.boatrace.jp/owpc/pc/race/pay?hd=20261120)と[11/19の津公式結果](https://www.boatrace.jp/owpc/pc/race/resultlist?hd=20261119&jcd=09)を根拠にした。CIはネットワークを使わず、リポジトリの保存データから後日補完された7件だけをテスト内で一時的に除いて当時の状態を再現する。元のスナップショットでテストするには環境変数 `PR5_NOV20_SNAPSHOT=/path/to/pr-5-nov20.json` を指定する。
