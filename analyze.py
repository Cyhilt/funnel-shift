"""Reproduce a two-period conversion mix shift without third-party packages."""
import argparse
import csv
import json
import random
import sqlite3
from pathlib import Path

ROOT = Path(__file__).parent
FIELDS = ['event_id', 'uid', 'period', 'device', 'action', 'ts']


def simulate():
    rng = random.Random(71)
    events = []
    # Keep exact cohort sizes to isolate the effect of reweighting.
    for period, device, n, cart, paid in [
        ('A', 'mobile', 200, 80, 40), ('A', 'desktop', 800, 560, 400),
        ('B', 'mobile', 800, 400, 200), ('B', 'desktop', 200, 150, 110)
    ]:
        for i in range(n):
            uid = f'{period}-{device}-{i}'
            t = rng.randrange(50000)
            def add(action, offset):
                events.append((len(events)+1, uid, period, device, action, t+offset))
            add('view', 0)
            if i < cart:
                add('cart', rng.randint(5, 90))
            if i < paid:
                add('pay', rng.randint(100, 1700))
            elif i < paid + 10:
                add('pay', 2)  # before cart
            elif i < paid + 20:
                add('pay', 1900)  # outside the default window
    events.extend(rng.sample(events, 100))
    rng.shuffle(events)
    return events


def aggregate(events, window=1800):
    if window <= 0:
        raise ValueError('窗口必须为正')
    db = sqlite3.connect(':memory:')
    try:
        db.execute("""CREATE TABLE events(
            event_id INTEGER NOT NULL, uid TEXT NOT NULL CHECK(uid!=''),
            period TEXT CHECK(period IN ('A','B')) NOT NULL,
            device TEXT CHECK(device IN ('mobile','desktop')) NOT NULL,
            action TEXT CHECK(action IN ('view','cart','pay')) NOT NULL,
            ts INTEGER NOT NULL CHECK(typeof(ts)='integer' AND ts>=0))""")
        db.executemany('INSERT INTO events VALUES (?,?,?,?,?,?)', events)
        raw, unique = db.execute('SELECT COUNT(*), COUNT(DISTINCT event_id) FROM events').fetchone()
        if db.execute('SELECT 1 FROM (SELECT DISTINCT * FROM events) GROUP BY event_id HAVING count(*)>1').fetchone():
            raise ValueError('同一事件 ID 对应多种内容')
        query = (ROOT/'funnel.sql').read_text(encoding='utf8')
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(query, {'window': window})], raw - unique
    finally:
        db.close()


def decompose(rows):
    data = {(r['period'],r['device']): r for r in rows}
    if len(data) != 4:
        raise ValueError('两期均需覆盖手机端和电脑端')
    def rate(p, d):
        row = data[p,d]
        return row['payers'] / row['viewers']
    def share(p):
        return data[p,'mobile']['viewers'] / sum(data[p,d]['viewers'] for d in ('mobile','desktop'))
    def combine(p, w):
        return w*rate(p,'mobile') + (1-w)*rate(p,'desktop')
    a, b = combine('A', share('A')), combine('B', share('B'))
    fixed = combine('B', share('A'))
    return {key: round(value*100, 6) for key, value in
            dict(a=a, b=b, fixed=fixed, within=fixed-a, mix=b-fixed, total=b-a).items()}


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path)
    parser.add_argument('--window', type=int, default=1800)
    parser.add_argument('--out', type=Path, default=Path('out'))
    args = parser.parse_args()
    if args.input:
        with args.input.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.reader(f)
            if next(reader, None) != FIELDS:
                parser.error('CSV 表头应为 ' + ','.join(FIELDS))
            events = list(reader)
    else:
        events = simulate()
    rows, duplicates = aggregate(events, args.window)
    summary = decompose(rows)
    args.out.mkdir(exist_ok=True, parents=True)
    if not args.input:
        with (args.out/'events.csv').open('w', newline='', encoding='utf8') as f:
            writer = csv.writer(f)
            writer.writerow(FIELDS)
            writer.writerows(events)
    report = dict(rows=rows, metrics=summary, seconds=args.window, duplicates=duplicates,
                  count=len(events), source='导入数据' if args.input else '模拟电商事件')
    text = json.dumps(report, ensure_ascii=False, indent=2)
    (args.out/'metrics.json').write_text(text+'\n', encoding='utf8')
    template = (ROOT/'dashboard.html').read_text(encoding='utf8')
    (args.out/'index.html').write_text(template.replace('/*REPORT*/', text), encoding='utf8')
    print(text)


if __name__ == '__main__':
    run()
