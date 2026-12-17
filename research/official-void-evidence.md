# 公式結果の成立判定（研究用）

- [2022年11月6日 三国8R](https://www.boatrace.jp/owpc/pc/race/raceresult?rno=8&jcd=10&hd=20221106) は[公式成績 K221106](https://www1.mbrace.or.jp/od2/K/202211/k221106.lzh)の10KBGN、8Rに「レース不成立」と明記。HTMLは着順がFまたは下線、決まり手空欄、7券種すべて組番「不成立」・払戻100円。これらが揃う場合に限り race_void とする。
- [2026年11月30日 丸亀5R](https://www.boatrace.jp/owpc/pc/race/raceresult?rno=5&jcd=15&hd=20261130) は3連単不成立、2連単6-5が140円。決まり手は恵まれ。trifecta_void として区別し、100円を的中払戻に含めない。
- [2026年12月2日 びわこ1R](https://www.boatrace.jp/owpc/pc/race/raceresult?rno=1&jcd=11&hd=20261202) は専用見出し「レース中止」。結果・払戻表と競合しない場合に cancelled とする。

出走表リンクの日付・場・Rを照合する。証拠の欠落・競合・非対応形式は unresolved とし、初回と再取得の合計2回までに限定する。manifest.json の attempts、missing_reason、exhausted で追跡する。未判定は集計対象外。結果は別ファイルで保存し、朝のデータには書き戻さない。
