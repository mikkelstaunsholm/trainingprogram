"""Independent checks of the generated workbook and .zwo files (standard library only)."""
import datetime
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
EPOCH = datetime.date(1899, 12, 30)


def col_num(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def load(path):
    z = zipfile.ZipFile(path)
    assert z.testzip() is None
    for name in z.namelist():
        ET.fromstring(z.read(name))  # every part is well-formed XML
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    styles = ET.fromstring(z.read('xl/styles.xml'))
    n_xf = len(styles.find('m:cellXfs', NS))
    for tag in ('fonts', 'fills', 'borders', 'cellXfs'):
        el = styles.find(f'm:{tag}', NS)
        assert int(el.get('count')) == len(el), tag
    xfs = styles.find('m:cellXfs', NS)
    for xf in xfs:
        assert int(xf.get('fontId')) < len(styles.find('m:fonts', NS))
        assert int(xf.get('fillId')) < len(styles.find('m:fills', NS))
        assert int(xf.get('borderId')) < len(styles.find('m:borders', NS))
    sheets = {}
    for s in wb.find('m:sheets', NS):
        root = ET.fromstring(z.read('xl/' + rels[s.get(RID)]))
        order = [c.tag.split('}')[1] for c in root]
        legal = ['sheetViews', 'sheetFormatPr', 'cols', 'sheetData', 'autoFilter', 'mergeCells', 'conditionalFormatting', 'pageMargins', 'pageSetup']
        assert order == sorted(order, key=legal.index), (s.get('name'), order)
        cells = {}
        for row in root.find('m:sheetData', NS):
            if row.get('ht'):
                assert float(row.get('ht')) <= 409, (s.get('name'), row.get('r'), row.get('ht'))
            for c in row:
                m = re.fullmatch(r'([A-Z]+)(\d+)', c.get('r'))
                assert int(c.get('s')) < n_xf
                f, v, t = c.find('m:f', NS), c.find('m:v', NS), c.get('t')
                if t == 'inlineStr':
                    val = c.find('m:is/m:t', NS).text or ''
                elif v is None:
                    val = ''
                elif t == 'str':
                    val = v.text or ''
                else:
                    val = float(v.text)
                cells[(int(m.group(2)), col_num(m.group(1)))] = {'v': val, 'f': f.text if f is not None else None}
        merges = [m.get('ref') for m in root.findall('m:mergeCells/m:mergeCell', NS)]
        assert len(merges) == len(set(merges))
        sheets[s.get('name')] = cells
    return sheets


# ------------------------------------------------------------------ tiny formula evaluator
TOKEN = re.compile(r"""\s*(?:(?P<num>\d+\.?\d*)|(?P<str>"(?:[^"]|"")*")|(?P<ref>(?:(?:'[^']+'|[A-Za-z_]+)!)?\$?[A-Z]+\$?\d+(?::\$?[A-Z]+\$?\d+)?)|(?P<name>[A-Z]+(?=\())|(?P<op><>|<=|>=|[-+*/&=<>(),]))""")


class Evaluator:
    def __init__(self, sheets):
        self.sheets = sheets
        self.cache = {}

    def cell(self, sheet, r, c):
        key = (sheet, r, c)
        if key not in self.cache:
            cell = self.sheets[sheet].get((r, c))
            if cell is None:
                self.cache[key] = ''
            elif cell['f'] is None:
                self.cache[key] = cell['v']
            else:
                self.cache[key] = self.evaluate(sheet, cell['f'])
        return self.cache[key]

    def evaluate(self, sheet, formula):
        self.sheet = sheet
        self.toks = []
        pos = 0
        while pos < len(formula):
            m = TOKEN.match(formula, pos)
            assert m, (formula, pos)
            self.toks.append((m.lastgroup, m.group(m.lastgroup)))
            pos = m.end()
        self.i = 0
        saved = (self.sheet,)
        val = self.expr()
        assert self.i == len(self.toks), formula
        self.sheet = saved[0]
        return val

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self, value=None):
        kind, v = self.toks[self.i]
        assert value is None or v == value, (v, value)
        self.i += 1
        return kind, v

    def expr(self):
        left = self.concat()
        if self.peek()[1] in ('=', '<>', '<', '>', '<=', '>='):
            op = self.take()[1]
            right = self.concat()
            if op in ('=', '<>'):
                return (left == right) == (op == '=')
            return {'<': left < right, '>': left > right, '<=': left <= right, '>=': left >= right}[op]
        return left

    @staticmethod
    def text(v):
        if isinstance(v, float):
            return str(int(v)) if v == int(v) else repr(v)
        return str(v)

    def concat(self):
        left = self.add()
        while self.peek()[1] == '&':
            self.take()
            left = self.text(left) + self.text(self.add())
        return left

    def add(self):
        left = self.mul()
        while self.peek()[1] in ('+', '-'):
            op = self.take()[1]
            right = self.mul()
            left = left + right if op == '+' else left - right
        return left

    def mul(self):
        left = self.primary()
        while self.peek()[1] in ('*', '/'):
            op = self.take()[1]
            right = self.primary()
            left = left * right if op == '*' else left / right
        return left

    def parse_ref(self, text):
        sheet = self.sheet
        if '!' in text:
            sheet, text = text.rsplit('!', 1)
            sheet = sheet.strip("'")
        parts = [re.fullmatch(r'\$?([A-Z]+)\$?(\d+)', p).groups() for p in text.split(':')]
        return sheet, [(int(r), col_num(c)) for c, r in parts]

    def skip(self):
        """Skips one argument without evaluating it (for the untaken IF branch)."""
        depth = 0
        while True:
            v = self.peek()[1]
            if depth == 0 and v in (',', ')'):
                return
            depth += v == '('
            depth -= v == ')'
            self.i += 1

    def primary(self):
        kind, v = self.take()
        if kind == 'num':
            return float(v)
        if kind == 'str':
            return v[1:-1].replace('""', '"')
        if kind == 'ref':
            sheet, pts = self.parse_ref(v)
            if len(pts) == 2:
                (r0, c0), (r1, c1) = pts
                saved, toks, i = self.sheet, self.toks, self.i
                vals = [self.cell(sheet, r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]
                self.sheet, self.toks, self.i = saved, toks, i
                return vals
            saved, toks, i = self.sheet, self.toks, self.i
            val = self.cell(sheet, *pts[0])
            self.sheet, self.toks, self.i = saved, toks, i
            return val
        if v == '(':
            val = self.expr()
            self.take(')')
            return val
        if v == '-':
            return -self.primary()
        assert kind == 'name', v
        self.take('(')
        if v == 'IF':
            cond = self.expr()
            self.take(',')
            if cond:
                val = self.expr()
                self.take(',')
                self.skip()
            else:
                self.skip()
                self.take(',')
                val = self.expr()
            self.take(')')
            return val
        args = [self.expr()]
        while self.peek()[1] == ',':
            self.take()
            args.append(self.expr())
        self.take(')')
        if v == 'ROUND':
            assert args[1] == 0
            return float(math.floor(args[0] + 0.5))
        if v in ('SUMIFS', 'COUNTIFS'):
            total = args.pop(0) if v == 'SUMIFS' else None
            n = len(args[0])
            keep = [True] * n
            for rng, crit in zip(args[0::2], args[1::2]):
                for k in range(n):
                    if isinstance(crit, str) and crit.startswith('<>'):
                        keep[k] &= self.text(rng[k]) != crit[2:]
                    else:
                        keep[k] &= rng[k] == crit
            if v == 'COUNTIFS':
                return float(sum(keep))
            return float(sum(x for x, k in zip(total, keep) if k and isinstance(x, float)))
        raise AssertionError('unsupported function ' + v)


def same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < 1e-6
    return a == b


def main():
    sheets = load(os.path.join(HERE, 'cycling_training_plan.xlsx'))
    print('sheets:', ', '.join(f'{k} ({len(v)} cells)' for k, v in sheets.items()))

    # 1. every formula evaluates to its cached value
    ev = Evaluator(sheets)
    n = 0
    for name, cells in sheets.items():
        for (r, c), cell in cells.items():
            if cell['f'] is not None:
                got = ev.cell(name, r, c)
                assert same(got, cell['v']), (name, r, c, cell['f'], got, cell['v'])
                n += 1
    print(f'formulas: {n} evaluated, all equal to cached values')

    # 2. changing FTP changes the watts (weeks 5+ only when the block FTP changes)
    sheets['Start here'][(7, 2)]['v'] = 295.0
    ev2 = Evaluator(sheets)
    plan = sheets['Plan']
    wk = {r: plan[(r, 3)]['v'] for r in range(2, 113)}
    r1 = next(r for r in wk if wk[r] == 1 and plan[(r, 5)]['v'] == 'Zwift')
    r5 = next(r for r in wk if wk[r] == 5 and plan[(r, 5)]['v'] == 'Zwift')
    r13 = next(r for r in wk if wk[r] == 13 and plan[(r, 5)]['v'] == 'Zwift')
    print('FTP 280 -> 295 from week 5:')
    for r in (r1, r5, r13):
        print(f'   week {int(wk[r])}: {plan[(r, 9)]["v"]}  ->  {ev2.cell("Plan", r, 9)}')
    assert ev2.cell('Plan', r1, 9) == plan[(r1, 9)]['v'] and ev2.cell('Plan', r5, 9) != plan[(r5, 9)]['v']
    assert ev2.cell('Plan', r5, 9) == 'Threshold: 286–301 W', ev2.cell('Plan', r5, 9)
    sheets['Start here'][(7, 2)]['v'] = ''

    # 3. plan structure
    rows = [{k: plan.get((r, c), {'v': ''})['v'] for k, c in
             (('date', 1), ('day', 2), ('week', 3), ('type', 5), ('name', 6), ('min', 7), ('what', 8), ('file', 12))} for r in range(2, 113)]
    assert (113, 1) not in plan
    dates = [EPOCH + datetime.timedelta(days=int(x['date'])) for x in rows]
    assert dates[0] == datetime.date(2026, 12, 22) and dates[-1] == datetime.date(2027, 4, 11)
    assert all((b - a).days == 1 for a, b in zip(dates, dates[1:]))
    assert all(d.strftime('%a') == x['day'] for d, x in zip(dates, rows))
    assert rows[-1]['type'] == 'RACE'
    ride_types = ('Zwift', 'Outdoor', 'FTP test', 'Zwift or outdoor', 'RACE')
    for w in range(1, 16):
        t = [x['type'] for x in rows if x['week'] == w]
        assert len(t) == 7 and t[6] == 'Rest' and t.count('Rest') == 1
        assert all(t[i] in ride_types for i in (0, 2, 4)) and all(t[i] == 'Strength' for i in (1, 3, 5)), (w, t)
    for a, b in zip(rows[:105], rows[1:105]):  # strict alternation through week 15: never two rides or two strength days in a row
        assert not (a['type'] in ride_types and b['type'] in ride_types)
        assert not (a['type'] == b['type'] == 'Strength')
    for x in rows:
        if x['type'] in ('Zwift', 'FTP test', 'Zwift or outdoor'):
            assert 30 <= x['min'] <= 120, x
        if x['type'] != 'Rest':
            assert x['min'] and len(x['what']) > 80, x
    tests = [d.isoformat() for d, x in zip(dates, rows) if x['type'] == 'FTP test']
    outdoor = [d.isoformat() for d, x in zip(dates, rows) if x['type'] == 'Outdoor']
    print('plan: 111 consecutive days, weekday names correct, alternation and rest days OK')
    print('   FTP tests:', tests, '| outdoor rides:', outdoor)
    assert tests == ['2027-01-16', '2027-02-13', '2027-03-13'] and outdoor == ['2027-03-20', '2027-03-27', '2027-04-03']

    # 4. zwo files: valid XML, durations match the plan, every referenced file exists
    folder = os.path.join(HERE, 'zwo')
    files = {f for f in os.listdir(folder) if f.endswith('.zwo')}
    referenced = {}
    for x in rows:
        m = re.search(r'W\d\d-\w+-[\w-]+\.zwo', x['file'])
        if m:
            referenced[m.group(0)] = None if x['type'] == 'Outdoor' else x['min']
    assert set(referenced) == files, (set(referenced) ^ files)
    total_messages = 0
    for f in sorted(files):
        root = ET.parse(os.path.join(folder, f)).getroot()
        assert root.tag == 'workout_file' and root.find('sportType').text == 'bike' and root.find('name').text
        sec = messages = 0
        for el in root.find('workout'):
            assert el.tag in ('Warmup', 'Cooldown', 'SteadyState', 'IntervalsT', 'FreeRide'), el.tag
            if el.tag == 'IntervalsT':
                sec += int(el.get('Repeat')) * (int(el.get('OnDuration')) + int(el.get('OffDuration')))
                powers = [el.get('OnPower'), el.get('OffPower')]
            else:
                sec += int(el.get('Duration'))
                powers = [el.get(k) for k in ('Power', 'PowerLow', 'PowerHigh') if el.get(k)]
            assert all(0.3 <= float(p) <= 1.5 for p in powers), (f, powers)
            length = int(el.get('Repeat')) * (int(el.get('OnDuration')) + int(el.get('OffDuration'))) if el.tag == 'IntervalsT' else int(el.get('Duration'))
            offsets = [int(t.get('timeoffset')) for t in el]
            assert offsets and offsets[0] == 0 and all(0 <= t < length for t in offsets), (f, el.tag, offsets)
            assert all(y - x >= 12 for x, y in zip(offsets, offsets[1:])), (f, el.tag, offsets)
            assert all(t.tag == 'textevent' and 0 < len(t.get('message')) <= 115 for t in el), f
            messages += len(offsets)
        assert sec % 300 == 0 and 30 * 60 <= sec <= 120 * 60, (f, sec)
        assert messages >= sec / 150, (f, messages)  # at least one message per 2.5 min on average
        total_messages += messages
        if referenced[f]:
            assert sec == referenced[f] * 60, (f, sec, referenced[f])
    with zipfile.ZipFile(os.path.join(HERE, 'zwift_workouts.zip')) as z:
        assert {n for n in z.namelist() if n.endswith('.zwo')} == files and 'README.txt' in z.namelist()
    print(f'zwo: {len(files)} files, valid XML, 30-120 min each, durations equal to the plan, zip complete; {total_messages} on-screen messages, none overlapping')

    # 5. workout sheet step totals equal the plan duration
    zw = sheets['Zwift workouts']
    sums = {}
    for (r, c), cell in zw.items():
        if c == 13 and isinstance(cell['v'], float):
            key = (zw[(r, 2)]['v'], )
            sums.setdefault(zw[(r, 2)]['v'], 0)
            sums[zw[(r, 2)]['v']] += cell['v']
    for d, x in zip(dates, rows):
        if x['type'] in ('Zwift', 'Zwift or outdoor'):
            assert abs(sums[float((d - EPOCH).days)] - x['min']) < 1e-6, (d, sums[float((d - EPOCH).days)], x['min'])
    print('workout sheet: step minutes add up to the plan duration for every Zwift ride')
    print('ALL CHECKS PASSED')


if __name__ == '__main__':
    sys.setrecursionlimit(10000)
    main()
