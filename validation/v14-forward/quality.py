"""Descriptive monitoring only. Official K data never enters forecasts."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from html import escape
import json

from daily import OUT, JST, committed
from model import HERE, ARMS, START, old


def load(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def audit(row, lock, stamp, day):
    cutoff = datetime.fromisoformat(row['cutoff']).replace(tzinfo=JST)
    captured = datetime.fromisoformat(row['captured'])
    return (all(x.tzinfo and x.astimezone(JST).date()==day for x in (captured,lock,stamp,cutoff))
            and captured <= lock and lock+timedelta(minutes=10)<cutoff
            and lock.replace(microsecond=0)<=stamp<cutoff)


def winning_course(result):
    winners=[b.get('course') for b in result['boats'] if b['finish']=='01']
    return winners[0] if len(winners)==1 and winners[0] in range(1,7) else 0


def table(headers, rows):
    def line(values, tag):
        return '<tr>'+''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in values)+'</tr>'
    return ('<div class="scroll"><table><thead>'+line(headers,'th')+'</thead><tbody>'+
            ''.join(line(r,'td') for r in rows)+'</tbody></table></div>')


def breakdown(groups, title):
    rows=[]
    for group, items in sorted(groups.items()):
        values=[]
        for arm in ARMS:
            m=old.metrics(items,arm)
            values.append(f"{m['hit_pct']:.1f} / {m['return_pct']:.1f}")
        rows.append([group or '不明',len(items),*values])
    return table([title,'R',*ARMS],rows)


def generate(today):
    venues, courses = defaultdict(list), defaultdict(list)
    rows=[]
    weather=[]
    archive=load(HERE/'source_skips.json')
    for i in range((today-START).days+1):
        day=START+timedelta(days=i)
        name=f'{day}.json'
        path=OUT/'forecasts'/name
        forecast=load(path)
        official=old.DAILY/name
        results=old.load_day(day) if official.exists() else {}
        total=len(results)
        locked=old.keyed(forecast.get('races',[]))
        excluded=old.keyed(forecast.get('excluded',[]))
        received=set(locked)|set(excluded)
        reasons=Counter(r['reason'] for r in excluded.values())
        water=load(OUT/'water'/name)
        if water.get('coverage'):
            fields=('wind_direction_number','wind_speed','wave_height','complete')
            weather.append([day,water.get('received') or '取得失敗','不明',
                            *[str(water['coverage'][k]['pct'])+'%' for k in fields]])
        source=archive.get(str(day),water)
        skips={}
        if forecast and source.get('sha256_baseline',source.get('sha256'))==forecast['baseline_sha256']:
            for item in source.get('skipped',[]):
                try:
                    skips[int(item['venue']),int(item['race'])]=item['reason'] or '不明'
                except (ValueError,TypeError,KeyError):
                    continue
        missing=(set(results) if total else set(skips))-received
        for k in missing:
            reason=skips.get(k,'公開元未収録' if forecast else '固定記録なし')
            reasons['公開元締切済' if reason=='already_closed' else reason]+=1
        if total and received-set(results):
            reasons['公式外']=len(received-set(results))
        if str(day)=='2026-12-22' and not forecast:
            reasons['公開前404・再試行終了']=1
        for log in sorted((OUT/'collection').glob(f'{day}-*.json')):
            err=load(log)['error']
            reasons[log.stem[11:]+(' 404' if '404' in err else ' 取得エラー')]=1
        stamp=committed(path) if forecast else None
        passed=sum(audit(r,datetime.fromisoformat(forecast['locked_at']),stamp,day)
                   for r in locked.values())
        wet=sum(r['reason']=='ok' for r in water.get('races',[]))
        def rate(keys):
            return f'{len(set(keys)&set(results))/total:.1%}' if total else '—'
        rows.append([day,total or (f'暫定{len(received|set(skips))}' if skips else '未確定'),len(received),rate(received),len(locked),rate(locked),
                     f'{passed}/{len(locked)}' if locked else '—',
                     '通信失敗' if 'error' in water else f'{wet}/{len(locked)}' if water else '—',
                     ' · '.join(f'{k} {v}' for k,v in reasons.items()) or '—'])
        settled=load(OUT/'settled'/name)
        for key,r in old.keyed(settled.get('races',[])).items():
            venues[key[0]].append(r)
            course=winning_course(results[key]) if key in results else 0
            courses[course].append(r)
    return ('''<section><h2>日別の取得状況</h2>
<p>全Rは中止を含む公式件数。取得は保存済み予想と除外記録の合計。率は公式と一致した件数 ÷ 全R。暫定件数は公開元の取得・除外の和集合。
締切監査は合格数 / 固定数。気象は風向・風速・波高の完備数 / 固定数。横にスクロールできます。</p>'''
        +table(['日付','全R','取得','取得率','固定','固定率','締切監査','気象','未取得・除外・取得履歴'],rows[::-1])
        +'''<p>too_late は締切余裕不足、unverified_snapshot は時刻・結果混入等の確認不可。公開元未収録の詳細原因は不明。
取得履歴は試行単位で、除外レース数には加算しません。</p></section>
<section><h2>競艇場別・勝者の実進入コース別</h2>
<p>各セルは的中率 / 回収率（%）。精算済みレースを勝者の実進入で事後分類。枠番による補完なし。予想には使用しません。</p>'''
        +breakdown(venues,'場コード')+breakdown(courses,'勝者コース')+'</section>'
        +'<section><h2>直前気象の取得率（固定R基準）</h2>'
        + (table(['日付','応答取得時刻','観測時刻','風向','風速','波高','全項目'],weather[::-1])
           if weather else '<p>取得実績なし</p>')+'</section>')
