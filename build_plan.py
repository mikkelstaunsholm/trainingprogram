"""Builds cycling_training_plan.xlsx and the Zwift .zwo files from sessions.py. Standard library only."""
import bisect
import datetime
import math
import os
import re
import shutil
import zipfile
from xml.sax.saxutils import escape, quoteattr

import sessions as S
from xlsx_writer import F, Workbook, ref
from zwo_messages import POOLS

HERE = os.path.dirname(os.path.abspath(__file__))
FTP0, MAXHR0 = 280, 178
FTP_ROW0, HR_ROW, WEIGHT_ROW = 6, 10, 11
N_DAYS = (S.RACE - S.START).days + 1
DASH = '–'


def rnd(x):
    return int(math.floor(x + 0.5))


def ftp_ref(week):
    return f"'Start here'!$C${FTP_ROW0 + (week - 1) // 4}"


def pct(p):
    return f'{rnd(p * 100)}%'


def dur(sec):
    if sec % 60 == 0:
        return f'{sec // 60} min'
    if sec < 60:
        return f'{sec} s'
    return f'{sec // 60}:{sec % 60:02d} min'


# ------------------------------------------------------------------ course analysis
def analyse_course():
    txt = open(os.path.join(HERE, 'race_course_lap.gpx'), encoding='utf-8').read()
    pts = [(float(a), float(b), float(e)) for a, b, e in
           re.findall(r'<trkpt lat="([^"]+)" lon="([^"]+)">\s*<ele>([^<]+)</ele>', txt)]

    def hav(p, q):
        a = math.radians
        h = math.sin(a(q[0] - p[0]) / 2) ** 2 + math.cos(a(p[0])) * math.cos(a(q[0])) * math.sin(a(q[1] - p[1]) / 2) ** 2
        return 2 * 6371000 * math.asin(math.sqrt(h))

    d = [0.0]
    for i in range(1, len(pts)):
        d.append(d[-1] + hav(pts[i - 1], pts[i]))

    def ele(x):
        i = min(bisect.bisect_left(d, x), len(d) - 1)
        if i == 0:
            return pts[0][2]
        t = (x - d[i - 1]) / max(d[i] - d[i - 1], 1e-9)
        return pts[i - 1][2] + t * (pts[i][2] - pts[i - 1][2])

    xs = [i * 50 for i in range(int(d[-1] // 50) + 1)]
    es = [ele(x) for x in xs]
    sm = [sum(es[max(0, i - 2):i + 3]) / len(es[max(0, i - 2):i + 3]) for i in range(len(es))]
    gain = sum(max(0, sm[i] - sm[i - 1]) for i in range(1, len(sm)))
    raw_gain = sum(max(0, pts[i][2] - pts[i - 1][2]) for i in range(1, len(pts)))

    def sm_at(x):
        return sm[min(int(round(x / 50)), len(sm) - 1)]

    total = d[-1]
    kms = []
    for k in range(int(total // 1000) + 1):
        a, b = k * 1000, min((k + 1) * 1000, total)
        if b - a < 30:
            continue
        seg = [sm[i] for i in range(len(xs)) if a <= xs[i] <= b]
        steep = max([(seg[i + 2] - seg[i]) for i in range(len(seg) - 2)] or [0])
        kms.append((a / 1000, b / 1000, sm_at(a), sm_at(b), (sm_at(b) - sm_at(a)) / (b - a) * 100, steep))
    final = []
    x = 35500
    while x + 100 <= total + 1:
        final.append((x / 1000, (x + 100) / 1000, sm_at(x), sm_at(x + 100), (sm_at(x + 100) - sm_at(x))))
        x += 100
    return {'km': total / 1000, 'gain': gain, 'raw_gain': raw_gain, 'min': min(es), 'max': max(es), 'kms': kms, 'final': final}


# ------------------------------------------------------------------ ride maths and text
def power_series(steps):
    out = []
    for s in S.flatten(steps):
        if s['k'] in ('wu', 'cd'):
            lo, hi = (s['lo'], s['hi']) if s['k'] == 'wu' else (s['hi'], s['lo'])
            out += [lo + (hi - lo) * i / s['sec'] for i in range(s['sec'])]
        elif s['k'] == 'ss':
            out += [s['p']] * s['sec']
        else:
            out += ([s['onp']] * s['on'] + [s['offp']] * s['off']) * s['reps']
    return out


def load(steps):
    p = power_series(steps)
    roll, acc = [], 0.0
    for i, v in enumerate(p):
        acc += v
        if i >= 30:
            acc -= p[i - 30]
        roll.append(acc / min(i + 1, 30))
    intensity = (sum(v ** 4 for v in roll) / len(roll)) ** 0.25
    return intensity, rnd(len(p) / 3600 * intensity ** 2 * 100)


def step_text(s):
    if s['k'] == 'wu':
        return f"warm-up {dur(s['sec'])} ramp {pct(s['lo'])}→{pct(s['hi'])}"
    if s['k'] == 'cd':
        return f"cool-down {dur(s['sec'])} easy"
    if s['k'] == 'ss':
        return f"{dur(s['sec'])} all-out sprint" if s['p'] >= S.SPRINT else f"{dur(s['sec'])} @ {pct(s['p'])}"
    if s['k'] == 'iv':
        on = 'all-out sprint' if s['onp'] >= S.SPRINT else f"@ {pct(s['onp'])}"
        return f"{s['reps']} x ({dur(s['on'])} {on} / {dur(s['off'])} @ {pct(s['offp'])})"
    return f"{s['n']} x [" + ' + '.join(step_text(x) for x in s['steps']) + ']'


def ride_text(r):
    return '; '.join(step_text(s) for s in r['steps']).capitalize() + '. (% = percent of FTP)'


def hr_key(p, sec):
    if p >= S.SPRINT:
        return None
    if p <= 0.56:
        return 'rec'
    if p <= 0.76:
        return 'end'
    if p <= 0.87:
        return 'tempo'
    if p <= 0.94:
        return 'ss'
    if p <= 1.06:
        return 'thr'
    return 'vo2' if sec >= 120 else None


HR_ZONES = [  # key, name, low % of max HR, high %, description
    ('rec', 'Recovery / easy spin', None, 0.68, 'Between intervals. HR should drop quickly.'),
    ('end', 'Endurance (Z2)', 0.68, 0.77, 'Conversation possible. 56-75 % FTP.'),
    ('tempo', 'Tempo (Z3)', 0.78, 0.84, 'Short sentences only. 76-87 % FTP.'),
    ('ss', 'Sweet spot', 0.82, 0.88, 'Comfortably hard. 88-94 % FTP.'),
    ('thr', 'Threshold (Z4)', 0.85, 0.91, 'Hard, a few words only. 95-105 % FTP.'),
    ('vo2', 'VO2max (Z5)', 0.90, 0.97, 'Very hard. HR reaches this range only towards the end of each interval; pace by power.'),
]
HR_FIRST_ROW = 17
HR_ROWS = {z[0]: HR_FIRST_ROW + i for i, z in enumerate(HR_ZONES)}


def hr_value(key):
    z = next(z for z in HR_ZONES if z[0] == key)
    if z[2] is None:
        return f'under {rnd(z[3] * MAXHR0)} bpm'
    return f'{rnd(z[2] * MAXHR0)}{DASH}{rnd(z[3] * MAXHR0)} bpm'


def hr_cell(key, short=False):
    if key is None:
        return 'Use power (too short for HR)' if short else 'Use power'
    return F(f'Zones!$F${HR_ROWS[key]}', hr_value(key))


def watts(p, week):
    return F(f'ROUND({p}*{ftp_ref(week)},0)', rnd(p * FTP0))


def watts_range(lo, hi, week, sep=DASH, suffix=' W'):
    f = ftp_ref(week)
    return F(f'ROUND({lo}*{f},0)&"{sep}"&ROUND({hi}*{f},0)&"{suffix}"', f'{rnd(lo * FTP0)}{sep}{rnd(hi * FTP0)}{suffix}')


def key_targets(keys, week):
    f = ftp_ref(week)
    parts, vals = [], []
    for label, lo, hi, _ in keys:
        if lo >= S.SPRINT:
            parts.append(f'"{label}: all-out, at least "&ROUND({lo}*{f},0)&" W"')
            vals.append(f'{label}: all-out, at least {rnd(lo * FTP0)} W')
        else:
            parts.append(f'"{label}: "&ROUND({lo}*{f},0)&"{DASH}"&ROUND({hi}*{f},0)&" W"')
            vals.append(f'{label}: {rnd(lo * FTP0)}{DASH}{rnd(hi * FTP0)} W')
    return F('&"; "&'.join(parts), '; '.join(vals))


def lines(text, width):
    return sum(max(1, math.ceil(len(l) / width)) for l in str(text).split('\n'))


# ------------------------------------------------------------------ zwo
def zwo_xml(r):
    out = ['<workout_file>', '  <author>Hellsingor race plan</author>',
           f"  <name>{escape('W%02d %s %s' % (r['week'], r['day'], r['name']))}</name>",
           f"  <description>{escape(r['purpose'] or r['name'])} Total {r['total']} min.</description>",
           '  <sportType>bike</sportType>', '  <tags/>', '  <workout>']
    seed = r['week'] * 3 + S.DAYS.index(r['day'])
    used = {}

    def pick(name, **kw):
        pool = POOLS[name]
        n = used.get(name, 0)
        used[name] = n + 1
        return pool[(seed + n) % len(pool)].format(**kw)

    def cat(p):
        return next(c for lim, c in ((0.765, 'easy'), (0.865, 'tempo'), (0.945, 'ss'), (1.055, 'thr'), (9, 'vo2')) if p <= lim)

    def is_hard(s):
        return s['k'] == 'iv' or (s['k'] == 'ss' and cat(s['p']) != 'easy')

    def big(s):
        """True for efforts that deserve praise (not warm-up primers and openers)."""
        return s['k'] == 'ss' or s['on'] >= 120 or s['onp'] >= 1.25

    def name_of(s):
        if s.get('p', s.get('onp')) >= S.SPRINT:
            return 'sprints'
        return re.split(r'[:,/(]', s['label'])[0].strip()

    def emit(tag, attrs, seconds, events):
        """Writes one segment; messages closer than 12 s to the previous one are dropped."""
        out.append(f'    <{tag} {attrs}>')
        last = -99
        for t, text in sorted(events, key=lambda e: e[0]):
            t = int(t)
            if t == 0 or (t - last >= 12 and t <= seconds - 8):
                assert len(text) <= 115, text
                out.append(f'      <textevent timeoffset="{t}" message={quoteattr(text)}/>')
                last = t
        out.append(f'    </{tag}>')

    def effort(base, d, c):
        """Encouragement inside a work interval of d seconds starting at base."""
        if d >= 900:
            return [(base + d // 6, pick('form')), (base + d // 3, pick(tips)), (base + d // 2, pick('mid_' + c)),
                    (base + 2 * d // 3, pick('form')), (base + 5 * d // 6, pick('late')), (base + d - 60, pick('lastmin'))]
        if d >= 480:
            return [(base + d // 4, pick('form')), (base + d // 2, pick('mid_' + c)), (base + 3 * d // 4, pick('late')),
                    (base + d - 60, pick('lastmin'))]
        if d >= 120:
            return [(base + d // 2, pick('mid_' + c)), (base + d - 30, pick('last30'))]
        if d >= 45:
            return [(base + d - 20, pick('short_end'))]
        return []

    steps = S.flatten(r['steps'])
    final = max(i for i, s in enumerate(steps) if is_hard(s))
    tips = 'tip_long' if r['total'] > 60 else 'tip'
    if r['week'] == 16:
        tomorrow = {'Tue': 'Tomorrow: 20 min of core and mobility.', 'Thu': 'Tomorrow: full rest. Check the bike and pack your bag.',
                    'Sat': 'Tomorrow: RACE DAY. The work is done. You are ready.'}[r['day']]
    else:
        nxt_day = S.DAYS[S.DAYS.index(r['day']) + 1]
        tomorrow = 'Tomorrow: ' + S.SESSION_TITLE[S.strength_for(r['week'], nxt_day)[1]] + '.'

    for i, s in enumerate(steps):
        pre = s['set'] + ': ' if s.get('set') else ''
        cad = f" | cadence {s['cad']}" if s.get('cad') and s['cad'] != 'max' else ''
        prev = steps[i - 1] if i else None
        nxt = steps[i + 1] if i + 1 < len(steps) else None
        if s['k'] == 'wu':
            emit('Warmup', f'Duration="{s["sec"]}" PowerLow="{s["lo"]:.2f}" PowerHigh="{s["hi"]:.2f}"', s['sec'],
                 [(0, f"Welcome! Today: {r['name']}, {r['total']} min."), (120, pick('warm')), (330, pick('joke')),
                  (s['sec'] - 20, 'Warm-up ramp done. Here we go.')])
        elif s['k'] == 'cd':
            emit('Cooldown', f'Duration="{s["sec"]}" PowerLow="{s["hi"]:.2f}" PowerHigh="{s["lo"]:.2f}"', s['sec'],
                 [(0, pick('finish')), (90, 'Recovery starts now: carbohydrate + 20-30 g protein within the hour.'),
                  (180, tomorrow), (s['sec'] - 30, 'Mark it done in the Excel plan. See you next time.')])
        elif s['k'] == 'ss' and s['p'] >= S.SPRINT:
            emit('FreeRide', f'Duration="{s["sec"]}" FlatRoad="1"', s['sec'], [(0, 'SPRINT to the line! All-out. ERG is off - this is all you.')])
        elif s['k'] == 'ss':
            sec, c = s['sec'], cat(s['p'])
            ev = [(0, pre + s['label'] + cad)]
            if c != 'easy' and nxt and nxt['k'] == 'ss' and nxt['p'] >= S.SPRINT:
                ev += [e for e in effort(0, sec, c) if e[0] < sec - 40] + [(sec - 15, 'Sprint in 15 s. Pick your gear and get ready!')]
            elif c != 'easy':
                ev += effort(0, sec, c)
            else:
                if prev and is_hard(prev) and big(prev) and sec >= 45:
                    ev.append((12, pick('day_done' if i - 1 == final else 'praise')))
                if sec >= 300:
                    ev += [(t, pick('joke' if n % 2 else tips)) for n, t in enumerate(range(150, sec - 60, 180))]
                elif sec >= 150:
                    ev.append((sec // 2, pick('joke')))
                if nxt and is_hard(nxt) and sec >= 60:
                    ev.append((sec - 15, f'15 s to go. Next: {name_of(nxt)}. Deep breath.'))
            emit('SteadyState', f'Duration="{sec}" Power="{s["p"]:.2f}"', sec, ev)
        elif s['onp'] >= S.SPRINT:
            for n in range(s['reps']):
                emit('FreeRide', f'Duration="{s["on"]}" FlatRoad="1"', s['on'],
                     [(0, f"SPRINT {n + 1}/{s['reps']}! All-out. ERG is off - this is all you.")])
                ev = [(0, 'Easy spin, recover fully'), (12, pick('sprint_done'))]
                if n < s['reps'] - 1:
                    ev.append((s['off'] - 15, 'Next sprint in 15 s. Pick your gear and wind it up.'))
                emit('SteadyState', f'Duration="{s["off"]}" Power="{s["offp"]:.2f}"', s['off'], ev)
        else:
            reps, on, off = s['reps'], s['on'], s['off']
            a, _, b = s['label'].partition(' / ')
            ev = []
            for n in range(reps):
                base, last = n * (on + off), n == reps - 1
                count = f'{n + 1}/{reps}'
                if s['offp'] > s['onp']:  # over-unders
                    ev.append((base, f'{pre}UNDER {count}: just below threshold{cad}' if n == 0 else f'UNDER {count}. Settle just below threshold.'))
                    if on >= 120:
                        ev.append((base + on // 2, pick('under')))
                    ev.append((base + on, 'Last OVER of the set. All the way to the end!' if last else pick('over')))
                elif on < 45:  # surges and 30/15s
                    if n == 0:
                        ev.append((base, f'{pre}{a} {count}: GO!{cad}'))
                    elif last:
                        ev.append((base, f'GO! Last one, {count}. Make it count.'))
                    else:
                        ev.append((base, f'GO! {count}' + (' - over halfway.' if reps >= 6 and n == reps // 2 else '')))
                    if off >= 45:
                        ev.append((base + on + 2, pick('day_done' if i == final else 'set_done') if last else pick('settle')))
                        if off >= 90 and not last:
                            ev.append((base + on + off - 12, 'Next surge in 10 s. Move up, get ready.'))
                else:
                    praise = big(s)
                    if n == 0:
                        ev.append((base, f'{pre}{a} {count}{cad}'))
                    elif last:
                        ev.append((base, f"{pick('last')} ({count})" if praise else f'{count}. Last one.'))
                    else:
                        ev.append((base, f'{a} {count}. Same again.'))
                    ev += effort(base, on, cat(s['onp']))
                    if off >= 300:
                        ev += [(base + on + off // 3, pick(tips)), (base + on + 2 * off // 3, pick('joke'))]
                    elif off >= 180:
                        ev.append((base + on + off // 2, pick('joke')))
                    if off >= 45:
                        if last:
                            ev.append((base + on + 3, pick('day_done' if i == final else 'set_done') if praise else 'Good. Legs are awake.'))
                        else:
                            if praise:
                                ev.append((base + on + 3, pick('done', d=n + 1, r=reps - n - 1, n=reps)))
                            if off >= 60:
                                ev.append((base + on + off - 12, pick('countdown')))
            if nxt and is_hard(nxt) and off >= 60 and s['offp'] <= s['onp']:
                ev.append((reps * (on + off) - 15, f'15 s to go. Next: {name_of(nxt)}. Deep breath.'))
            emit('IntervalsT', f'Repeat="{reps}" OnDuration="{on}" OffDuration="{off}" OnPower="{s["onp"]:.2f}" OffPower="{s["offp"]:.2f}"',
                 reps * (on + off), ev)
    out += ['  </workout>', '</workout_file>', '']
    return '\n'.join(out)


ZWO_README = """ZWIFT WORKOUT FILES - Hellsingor race plan (22 Dec 2026 - 11 Apr 2027)

How to import
1. Find your Zwift workouts folder:
   Windows:  Documents\\Zwift\\Workouts\\<your Zwift ID>\\
   Mac:      Documents/Zwift/Workouts/<your Zwift ID>/
   (Apple TV, iPad, iPhone, Android: copy the files into the folder above on a PC or Mac, start Zwift there once
   while logged in, and the workouts sync to your account. Then they appear on all devices.)
2. Copy all .zwo files into that folder.
3. Start Zwift -> Workouts -> Custom Workouts. The names start with the week and day, for example "W01 Tue Sweet Spot 3x10".

How to use
- All targets are a percentage of the FTP set in Zwift. After each Ramp Test (16 Jan, 13 Feb, 13 Mar) accept the new FTP
  in Zwift and type it into the "Start here" sheet of the Excel plan. The watts in both places then match.
- Each workout shows on-screen messages: what to do, rep counts, countdowns, encouragement and the odd joke.
  To change them, edit zwo_messages.py and run build_plan.py.
- Use ERG mode for everything. Sprints are written as free-ride segments, so ERG switches off by itself: go all-out.
- Files named "...Fallback..." replace the outdoor rides on 20 March, 27 March and 3 April if the weather is unsafe.
- The three FTP tests are not included: use Zwift's own test under Workouts -> FTP Tests -> Ramp Test.
"""


def write_zwo(rides):
    folder = os.path.join(HERE, 'zwo')
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for r in rides:
        with open(os.path.join(folder, r['file']), 'w', encoding='utf-8') as fh:
            fh.write(zwo_xml(r))
    with open(os.path.join(folder, 'README.txt'), 'w', encoding='utf-8') as fh:
        fh.write(ZWO_README)
    with zipfile.ZipFile(os.path.join(HERE, 'zwift_workouts.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(folder)):
            z.write(os.path.join(folder, name), name)


# ------------------------------------------------------------------ workbook
def build():
    course = analyse_course()
    wb = Workbook()
    st = wb.style
    title = st(bold=True, size=16, border=False)
    h2 = st(bold=True, size=12, border=False, color='1F4E78')
    head = st(bold=True, color='FFFFFF', fill='1F4E78', wrap=True, v='center', h='center')
    txt = st(wrap=True)
    plain = st(wrap=True, border=False)
    bold = st(bold=True, wrap=True)
    inp = st(bold=True, fill='FFF2CC', h='center')
    num = st(h='center')
    datefmt = st(fmt='date', h='left')
    note = st(italic=True, wrap=True, border=False, color='595959')
    FILL = {'Zwift': 'DDEBF7', 'Zwift or outdoor': 'DDEBF7', 'Outdoor': 'E2EFDA', 'FTP test': 'FFF2CC',
            'Strength': 'FCE4D6', 'Rest': 'EDEDED', 'RACE': 'F8CBAD'}

    rides = {(r['week'], r['day']): r for r in S.RIDES}
    for r in S.RIDES:
        for x in (r, r['fallback']):
            if x:
                x['if'], x['tss'] = load(x['steps'])

    # ============================================================ Start here
    sh = wb.sheet('Start here')
    sh.widths = {1: 46, 2: 14, 3: 16, 4: 90}
    sh.set(1, 1, 'Race plan: En Forårsdag i Hell-singør, Sunday 11 April 2027', title)
    sh.set(2, 1, '52-year-old male cyclist · 16 weeks · Tuesday 22 December 2026 to Sunday 11 April 2027 · '
                 '3 Zwift rides + 3 home strength sessions + 1 rest day per week', note)
    sh.merges.append('A2:D2')
    sh.set(4, 1, '1. Your numbers (edit the yellow cells only)', h2)
    sh.row(5, ['Input', 'Your value', 'Used in plan', 'What to do'], head)
    ftp_rows = [('FTP for weeks 1-4 (W)', FTP0, 'Your current FTP. Every watt target in weeks 1-4 is calculated from this.'),
                ('FTP for weeks 5-8 (W)', '', 'Type the Ramp Test result of Saturday 16 January 2027. Empty = previous value is used.'),
                ('FTP for weeks 9-12 (W)', '', 'Type the Ramp Test result of Saturday 13 February 2027. Empty = previous value is used.'),
                ('FTP for weeks 13-16 (W)', '', 'Type the Ramp Test result of Saturday 13 March 2027. Empty = previous value is used. Sets race pacing.')]
    for i, (label, val, what) in enumerate(ftp_rows):
        r = FTP_ROW0 + i
        used = F(f'B{r}', FTP0) if i == 0 else F(f'IF(B{r}="",C{r - 1},B{r})', FTP0)
        sh.row(r, [label, val, used, what], [bold, inp, num, txt])
    sh.row(HR_ROW, ['Maximum heart rate (bpm)', MAXHR0, F(f'B{HR_ROW}', MAXHR0),
                    'All HR targets are calculated from this. Update it if you ever see a higher value.'], [bold, inp, num, txt])
    sh.row(WEIGHT_ROW, ['Body weight (kg), optional', '', '', 'Only used to show W/kg on the "Progress" sheet.'], [bold, inp, num, txt])

    r = 13
    sections = [
        ('2. How the week works', [
            'Tue: Zwift key session 1 (hardest intervals, done fresh after the rest day).',
            'Wed: Strength B, upper body + core (keeps legs fresh for Thursday).',
            'Thu: Zwift key session 2.',
            'Fri: Strength C, single-leg + core (moderate).',
            'Sat: Zwift long ride with structured work; FTP test in weeks 4, 8 and 12; outdoor rides on 20 March, 27 March and 3 April.',
            'Sun: Strength A, heavy legs (hardest strength day, followed by the rest day).',
            'Mon: full rest. This is where you get fitter: do not add training.',
            'Race week (6-11 April) is different on purpose: Fri rest, Sat openers, Sun race.']),
        ('3. The blocks', [
            'Weeks 1-3 Sweet spot base · week 4 recovery + Ramp Test (Sat 16 Jan).',
            'Weeks 5-7 Threshold, surges added to the Saturday ride · week 8 recovery + Ramp Test (Sat 13 Feb).',
            'Weeks 9-11 VO2max + threshold + sprints · week 12 recovery + Ramp Test (Sat 13 Mar).',
            'Weeks 13-14 Race-specific (race-finish sets, surge-and-settle, outdoor race rehearsals).',
            'Week 15 Taper · week 16 Race week · Sunday 11 April: RACE (2 laps, 76.1 km).']),
        ('4. How to use the sheets', [
            '"Plan": one row per day. Do what the row says. Mark "x" in Done and fill in RPE, average power and average HR. Today\'s row is highlighted.',
            '"Zwift workouts": every ride step by step with watts. Each Zwift ride has a matching .zwo file (see zwo/README.txt for import).',
            '"Strength sessions": exercises, sets, reps, starting loads, tempo, rest and the rule for adding load. "Exercise guide": how to do each exercise.',
            '"Zones": your power and HR zones. "Race": course, tactics, warm-up, fuelling, checklist. "Progress": FTP tests and weekly totals.',
            'After each Ramp Test: accept the new FTP in Zwift AND type it in the yellow cell above. All later watt targets update.']),
        ('5. Effort rules (no training without purpose)', [
            'Power is the target; HR is the check. HR lags 1-2 min, so short efforts are paced by power only.',
            'Every interval at the prescribed watts. Not harder in the first interval: the last interval should be as good as the first.',
            'If you miss the target by more than 5 % in two intervals in a row: stop the main set, ride 20 min at 60-65 % FTP and go home. Fatigue, not weakness.',
            'If morning resting HR is 7+ bpm above normal, or you slept under 6 h two nights running: swap the day for 45 min at 60-65 % FTP.',
            'Sick (fever, chest symptoms): no training. Symptoms only above the neck: easy 30 min at most.',
            'Missed a session: skip it and continue with the plan. Never do two hard rides on consecutive days to catch up.',
            'Fuel every ride over 60 min with 40-60 g carbohydrate per hour (60-80 g for the Saturday rides from week 9). 20-30 g protein within an hour after rides and strength sessions.',
            'Use a strong fan and drink 500-750 ml per hour on Zwift; overheating lowers power more than anything else indoors.']),
        ('6. Good to know', [
            'Strength at 52 matters for more than cycling: it preserves muscle mass and bone density. Expect sore legs in weeks 1-2; it passes.',
            'Chest pain, unusual breathlessness, dizziness or an irregular heartbeat during training: stop and see a doctor before continuing. A check-up before starting hard interval training is sensible if you have not had one recently.',
            'The HR ranges are estimated from your maximum HR of 178. If sweet spot intervals consistently put your HR above the threshold range, tell me or lower the FTP by 2-3 %.',
            'The race course is taken from the Strava route "En Forårsdag i Hell-singør 2026". Confirm the 2027 course and the position of the finish line with the organiser.']),
    ]
    for heading, items in sections:
        sh.set(r, 1, heading, h2)
        r += 1
        for item in items:
            sh.set(r, 1, item, plain)
            sh.merges.append(f'A{r}:D{r}')
            sh.heights[r] = 15 * lines(item, 150)
            r += 1
        r += 1

    # ============================================================ Zones
    zn = wb.sheet('Zones')
    zn.widths = {1: 24, 2: 22, 3: 12, 4: 12, 5: 16, 6: 18, 7: 16, 8: 16, 9: 60}
    zn.set(1, 1, 'Training zones (calculated from the "Start here" sheet)', title)
    zn.set(3, 1, 'Power zones', h2)
    zn.row(4, ['Zone', 'Name', 'From % FTP', 'To % FTP', 'Weeks 1-4', 'Weeks 5-8', 'Weeks 9-12', 'Weeks 13-16', 'How it feels (RPE 1-10)'], head)
    pz = [('Z1', 'Recovery', 0, 0.55, 'Very easy, RPE 1-2'), ('Z2', 'Endurance', 0.56, 0.75, 'Easy, can talk, RPE 3-4'),
          ('Z3', 'Tempo', 0.76, 0.87, 'Steady, short sentences, RPE 5-6'), ('SS', 'Sweet spot', 0.88, 0.94, 'Comfortably hard, RPE 6-7'),
          ('Z4', 'Threshold', 0.95, 1.05, 'Hard, sustainable 8-20 min at a time, RPE 8'),
          ('Z5', 'VO2max', 1.06, 1.20, 'Very hard, 3-5 min, RPE 9'), ('Z6', 'Anaerobic', 1.21, 1.50, 'Surges of 20-60 s, RPE 9-10'),
          ('Z7', 'Sprint', 1.80, None, 'All-out 10-15 s')]
    pct_s = st(fmt='pct', h='center')
    for i, (z, name, lo, hi, feel) in enumerate(pz):
        r = 5 + i
        zn.row(r, [z, name, lo, hi if hi else ''], [bold, txt, pct_s, pct_s])
        for b in range(4):
            wk = b * 4 + 1
            if hi is None:
                cell = F(f'"over "&ROUND({lo}*{ftp_ref(wk)},0)&" W"', f'over {rnd(lo * FTP0)} W')
            elif lo == 0:
                cell = F(f'"under "&ROUND({hi}*{ftp_ref(wk)},0)&" W"', f'under {rnd(hi * FTP0)} W')
            else:
                cell = watts_range(lo, hi, wk)
            zn.set(r, 5 + b, cell, num)
        zn.set(r, 9, feel, txt)
    zn.set(15, 1, 'Heart rate targets by type of effort', h2)
    zn.row(16, ['Effort', 'From % max HR', 'To % max HR', 'From (bpm)', 'To (bpm)', 'Target', None, None, 'Notes'], head)
    mh = f"'Start here'!$C${HR_ROW}"
    for key, name, lo, hi, desc in HR_ZONES:
        r = HR_ROWS[key]
        zn.row(r, [name, lo if lo else '', hi], [bold, pct_s, pct_s])
        zn.set(r, 4, F(f'ROUND({lo}*{mh},0)', rnd(lo * MAXHR0)) if lo else '', num)
        zn.set(r, 5, F(f'ROUND({hi}*{mh},0)', rnd(hi * MAXHR0)), num)
        zn.set(r, 6, F(f'"under "&E{r}&" bpm"' if lo is None else f'D{r}&"{DASH}"&E{r}&" bpm"', hr_value(key)), num)
        zn.set(r, 9, desc, txt)
    zn.set(HR_FIRST_ROW + len(HR_ZONES) + 1, 1,
           'HR is affected by heat, caffeine, sleep and fatigue. Indoors without a strong fan it drifts 5-10 bpm upwards during a session. '
           'If power and HR disagree, follow power for intervals shorter than 10 min and HR for long steady efforts.', note)
    zn.merges.append(f'A{HR_FIRST_ROW + len(HR_ZONES) + 1}:I{HR_FIRST_ROW + len(HR_ZONES) + 1}')
    zn.heights[HR_FIRST_ROW + len(HR_ZONES) + 1] = 32

    # ============================================================ Plan
    pl = wb.sheet('Plan')
    cols = ['Date', 'Day', 'Week', 'Block', 'Type', 'Session', 'Duration (min)', 'What to do', 'Target power (main efforts)',
            'Target HR (main effort)', 'Est. TSS', 'Zwift file', 'Done (x)', 'RPE (1-10)', 'Avg power (W)', 'Avg HR (bpm)', 'Your notes']
    pl.widths = {1: 16, 2: 6, 3: 6, 4: 20, 5: 11, 6: 34, 7: 9, 8: 100, 9: 38, 10: 18, 11: 7, 12: 38, 13: 7, 14: 7, 15: 9, 16: 9, 17: 40}
    pl.row(1, cols, head)
    pl.heights[1] = 32
    pl.freeze = (2, 7)
    last_plan_row = N_DAYS + 1
    pl.autofilter = f'A1:Q{last_plan_row}'
    pl.cond.append((f'A2:Q{last_plan_row}', '$A2=TODAY()'))
    test_text = ('FTP TEST. In Zwift choose Workouts → FTP Tests → Ramp Test. First ride 10 min easy at 50-60 % FTP in free ride. '
                 'The test starts at 100 W and adds 20 W every minute. Stay seated, cadence 90-100, and continue until you cannot hold the target '
                 '(expect 14-17 min of ramp). Then spin 10 min easy. Zwift sets FTP = 75 % of your best 1-minute power. '
                 'Accept the new FTP in Zwift and type it into "Start here" as {what}. Strong fan on, no food in the last 2 h except a gel.')
    plan_rows = []
    for i in range(N_DAYS):
        date = S.START + datetime.timedelta(days=i)
        week, day = i // 7 + 1, S.DAYS[i % 7]
        row = {'date': date, 'day': day, 'week': week, 'block': S.block_of(week), 'power': '', 'hr': '', 'tss': '', 'file': '', 'notes': ''}
        if date == S.RACE:
            row.update(type='RACE', name='RACE: En Forårsdag i Hell-singør (2 laps, 76.1 km)', min=125, tss=160,
                       what='RACE DAY. Breakfast 3 h before the start (100-150 g carbohydrate, familiar food). Warm-up 25 min, finishing 10-15 min before the start: '
                            '10 min easy, 3 x (1 min @ 105 % / 2 min easy), 2 x 10 s sprint, 5 min easy. In the race: stay in the first third of the group, '
                            'never in the wind before the last lap, be in the top 10 at km 36.5 of each lap, and ride the kicker (km 36.6-37.1) at the '
                            'target below; on lap 2 hold a wheel over the top and sprint the last 200 m. Fuel: 60-80 g carbohydrate per hour, first intake within 20 min. '
                            'Full tactics, pacing and checklist on the "Race" sheet.',
                       power=key_targets([('Kicker, about 1 min', 1.40, 1.60, None), ('Sitting in', 0.65, 0.85, None)], week),
                       hr='Race on position and feel, not HR')
        elif day == 'Mon' or (week == 16 and day == 'Fri'):
            what = 'FULL REST. No training. Optional: 10 min easy mobility (cat-cow, hip stretches). Aim for 7.5+ h of sleep.'
            if week == 16:
                what = ('FULL REST two days before the race. Check the bike (tyres, brakes, gears, bolts), charge computer and power meter, '
                        'eat normally with extra carbohydrate at dinner, drink enough, sleep early.')
            row.update(type='Rest', name='Rest day', min='', what=what)
        elif day == 'Sat' and week in S.TESTS:
            row.update(type='FTP test', name='Zwift Ramp Test', min=45, tss=35, what=test_text.format(what=S.TESTS[week]),
                       power=F(f'"Expect to reach about "&ROUND(1.33*{ftp_ref(week)},0)&" W in the last full minute"',
                               f'Expect to reach about {rnd(1.33 * FTP0)} W in the last full minute'),
                       hr='Reaches maximum', file="Zwift built-in: FTP Tests → Ramp Test")
        elif day in ('Tue', 'Thu', 'Sat'):
            r = rides[(week, day)]
            what = (r['purpose'] + '\n' if r['purpose'] else '') + ride_text(r)
            if r['fallback']:
                fb = r['fallback']
                what += f"\nUNSAFE WEATHER (ice, snow, storm): do the Zwift fallback instead, {fb['total']} min: {ride_text(fb)}"
            hk = next((k[3] for k in r['key'] if k[3]), None)
            row.update(type=r['kind'], name=r['name'], min=r['total'], tss=r['tss'], what=what, power=key_targets(r['key'], week),
                       hr=hr_cell(hk), file=r['file'] or ('Fallback: ' + r['fallback']['file']), notes=r['notes'])
        else:
            phase, letter, cap, snote = S.strength_for(week, day)
            ex = S.STRENGTH[phase][letter]
            items = []
            for n, (name, reps, loadtxt, tempo, rest, nsets, cue) in enumerate(ex, 1):
                k = min(nsets, cap) if cap else nsets
                items.append(f"{n}) {name}: {k} x {reps}, {loadtxt}" + (f", tempo {tempo}" if tempo not in ('hold', 'slow', 'steady', 'controlled') else '')
                             + (f", rest {rest} s" if rest else ''))
            mins = 20 if week == 16 else S.SESSION_MIN[letter] - (5 if cap else 0)
            row.update(type='Strength', name=S.SESSION_TITLE[letter] + (f' (phase {phase})' if letter != 'M' else ''), min=mins,
                       what=snote + ('\n' if letter == 'M' else '\nWarm-up 6 min (see "Strength sessions"). ') + ' · '.join(items), hr='',
                       power='' if letter == 'M' else 'Loads are starting loads; see "Strength sessions" for progression')
        plan_rows.append(row)
    for i, row in enumerate(plan_rows):
        r = i + 2
        fill = FILL[row['type']]
        c_txt = st(wrap=True, fill=fill)
        c_bold = st(bold=True, wrap=True, fill=fill)
        c_num = st(h='center', fill=fill)
        c_date = st(fmt='date', h='left', fill=fill)
        pl.row(r, [row['date'], row['day'], row['week'], row['block'], row['type'], row['name'], row['min'], row['what'],
                   row['power'], row['hr'], row['tss'], row['file'], '', '', '', '', row['notes']],
               [c_date, c_num, c_num, c_txt, c_bold, c_bold, c_num, c_txt, c_txt, c_txt, c_num, c_txt, inp, num, num, num, txt])
        pw = row['power'].v if isinstance(row['power'], F) else row['power']
        pl.heights[r] = 15 * max(lines(row['what'], 112), lines(pw, 40), lines(row['name'], 36), lines(row['file'], 40), 1) + 4

    # ============================================================ Zwift workouts
    zw = wb.sheet('Zwift workouts')
    zcols = ['Week', 'Date', 'Day', 'Step', 'Segment', 'Repeats', 'Work time', 'Work % FTP', 'Work watts', 'Recovery time',
             'Recovery % FTP', 'Recovery watts', 'Step total (min)', 'Cadence (rpm)', 'HR target (work)', 'Cue']
    zw.widths = {1: 6, 2: 16, 3: 6, 4: 6, 5: 44, 6: 9, 7: 11, 8: 11, 9: 12, 10: 12, 11: 12, 12: 11, 13: 10, 14: 10, 15: 28, 16: 60}
    zw.row(1, zcols, head)
    zw.heights[1] = 32
    zw.freeze = (2, 1)
    r = 2
    listing = []
    for main in S.RIDES:
        for x in (main, main['fallback']):
            if not x:
                continue
            listing.append(x)
            week = x['week']
            fill = 'E2EFDA' if x['kind'] == 'Outdoor' else 'BDD7EE'
            hs = st(bold=True, fill=fill)
            where = 'outdoor ride, no file' if x['kind'] == 'Outdoor' else x['file']
            head_txt = f"{x['name']}  ·  {x['total']} min  ·  intensity factor {x['if']:.2f}  ·  est. TSS {x['tss']}  ·  {where}"
            zw.row(r, [week, x['date'], x['day'], '', head_txt] + [''] * 11, [hs, st(bold=True, fill=fill, fmt='date', h='left')] + [hs] * 14)
            zw.merges.append(f'E{r}:P{r}')
            r += 1
            total_sec = 0
            for n, s in enumerate(S.flatten(x['steps']), 1):
                sec = S.step_seconds(s)
                total_sec += sec
                seg = (s.get('set', '') + ': ' if s.get('set') else '') + s['label']
                base = [week, x['date'], x['day'], n, seg]
                if s['k'] in ('wu', 'cd'):
                    lo, hi = (s['lo'], s['hi']) if s['k'] == 'wu' else (s['hi'], s['lo'])
                    vals = base + [1, dur(sec), f'{pct(lo)}→{pct(hi)}', watts_range(lo, hi, week, '→', ''), '', '', '', sec / 60, s['cad'],
                                   hr_cell('rec' if s['k'] == 'cd' else 'end'), 'Ramp up gradually' if s['k'] == 'wu' else 'Spin easy, let HR come down']
                elif s['k'] == 'ss':
                    sp = s['p'] >= S.SPRINT
                    vals = base + [1, dur(sec), 'max' if sp else s['p'],
                                   F(f'"over "&ROUND({s["p"]}*{ftp_ref(week)},0)', f'over {rnd(s["p"] * FTP0)}') if sp else watts(s['p'], week),
                                   '', '', '', sec / 60, s['cad'], hr_cell(hr_key(s['p'], sec), True),
                                   'ERG switches off: sprint all-out' if sp else '']
                else:
                    sp = s['onp'] >= S.SPRINT
                    vals = base + [s['reps'], dur(s['on']), 'max' if sp else s['onp'],
                                   F(f'"over "&ROUND({s["onp"]}*{ftp_ref(week)},0)', f'over {rnd(s["onp"] * FTP0)}') if sp else watts(s['onp'], week),
                                   dur(s['off']), s['offp'], watts(s['offp'], week), sec / 60, s['cad'], hr_cell(hr_key(s['onp'], s['on']), True),
                                   'ERG switches off for each sprint: go all-out' if sp else '']
                zw.row(r, vals, [num, datefmt, num, num, txt, num, num, pct_s, num, num, pct_s, num, st(fmt='dec1', h='center'), num, num, txt])
                r += 1
            assert total_sec == x['total'] * 60, x['name']
            r += 1
    last_zw_row = r

    # ============================================================ Strength sessions
    sg = wb.sheet('Strength sessions')
    sg.widths = {1: 8, 2: 4, 3: 46, 4: 12, 5: 12, 6: 18, 7: 14, 8: 9, 9: 9, 10: 58}
    sg.set(1, 1, 'Home strength sessions (mat, 2 x 1 kg, 2 x adjustable 2.5-12.5 kg, sturdy chair against a wall)', title)
    rules = [
        S.WARMUP_STRENGTH,
        'TEMPO is written lowering-pause-lifting in seconds: 3-1-1 = lower for 3 s, pause 1 s, lift in 1 s. X = lift as fast as possible with good form.',
        'LOADS are starting loads for a returning lifter. PROGRESSION: when you complete all sets at the listed reps and could have done 2 more, '
        'add 2.5 kg per dumbbell next time (one step on the adjustable set). Already at 12.5 kg: first add 2 reps per set, then make the lowering 1 s slower.',
        'EFFORT: in build weeks the last set of each exercise ends 1-2 reps before failure. Never to failure on leg exercises (it costs the next ride).',
        'WEEKS: week 1 uses 2 sets of everything. Recovery weeks (4, 8, 12) use 2 sets with unchanged loads. Otherwise use the "Sets" column.',
        'SCHEDULE weeks 1-12: Wed = B, Fri = C, Sun = A. Weeks 13-14: Wed = B, Fri = Core + mobility, Sun = A. Week 15: Wed = A (last leg session), '
        'Fri = B, Sun = Core + mobility. Week 16: Wed = Core + mobility (20 min), then no strength before the race.',
        'OPTIONAL EQUIPMENT (not required): a long resistance band and a doorway pull-up bar would add pulling variety; heavier dumbbells or a 16-20 kg kettlebell '
        'would make the leg exercises in phases 2-4 more effective if 12.5 kg becomes easy.']
    r = 3
    for t in rules:
        sg.set(r, 1, t, plain)
        sg.merges.append(f'A{r}:J{r}')
        sg.heights[r] = 15 * lines(t, 185)
        r += 1
    r += 1
    for phase in (1, 2, 3, 4):
        sg.set(r, 1, S.STRENGTH[phase]['name'], h2)
        r += 1
        for letter in [k for k in S.STRENGTH[phase] if k != 'name']:
            hs = st(bold=True, fill='FCE4D6')
            sg.row(r, [letter, '', f"{S.SESSION_TITLE[letter]}  ·  about {S.SESSION_MIN[letter]} min"] + [''] * 7, hs)
            sg.merges.append(f'C{r}:J{r}')
            r += 1
            sg.row(r, ['Session', '#', 'Exercise', 'Sets', 'Reps', 'Starting load', 'Tempo', 'Rest (s)', 'Sets rec. week', 'Technique cue'], head)
            r += 1
            for n, (name, reps, loadtxt, tempo, rest, nsets, cue) in enumerate(S.STRENGTH[phase][letter], 1):
                sg.row(r, [letter, n, name, nsets, reps, loadtxt, tempo, rest if rest else '', min(nsets, 2), cue],
                       [num, num, bold, num, num, num, num, num, num, txt])
                sg.heights[r] = 15 * max(lines(cue, 62), lines(name, 50))
                r += 1
            r += 1

    # ============================================================ Exercise guide
    eg = wb.sheet('Exercise guide')
    eg.widths = {1: 34, 2: 80, 3: 44, 4: 30, 5: 34}
    eg.row(1, ['Exercise', 'How to do it', 'Common mistakes', 'Easier', 'Harder'], head)
    eg.freeze = (2, 2)
    for i, g in enumerate(S.GUIDE):
        eg.row(i + 2, list(g), [bold, txt, txt, txt, txt])
        eg.heights[i + 2] = 15 * max(lines(g[1], 90), lines(g[2], 50), lines(g[0], 36), lines(g[3], 34), lines(g[4], 38))

    # ============================================================ Race
    rc = wb.sheet('Race')
    rc.widths = {1: 30, 2: 14, 3: 14, 4: 14, 5: 14, 6: 80}
    rc.set(1, 1, 'Race: En Forårsdag i Hell-singør · Sunday 11 April 2027 · 2 laps', title)
    f4 = ftp_ref(13)
    rc.set(3, 1, 'Course facts (from the Strava route GPX, one lap)', h2)
    facts = [('Lap distance', f"{course['km']:.1f} km"), ('Race distance (2 laps)', f"{2 * course['km']:.1f} km"),
             ('Climbing per lap', f"about {rnd(course['gain'] / 10) * 10}-{rnd(course['raw_gain'] / 10) * 10} m (smoothed / raw GPS elevation)"),
             ('Lowest / highest point', f"{course['min']:.0f} m / {course['max']:.0f} m"),
             ('Character', 'Flat to gently rolling. Only real climb: a short kicker at km 36.6-37.1 of each lap, about 500 m long and 22 m up (average 4.3 %, steepest 100 m 6.5 % in the smoothed GPS data; it may feel steeper). From the top it is about 950 m of nearly flat road to the end of the lap.'),
             ('Expected race time', 'About 1 h 55 to 2 h 10 in a group (35-40 km/h).'),
             ('Assumption', 'Start and finish are taken to be at the start of the GPX route. Confirm the finish line position and the 2027 course with the organiser.')]
    r = 4
    for k, v in facts:
        rc.row(r, [k, v], [bold, txt])
        rc.merges.append(f'B{r}:F{r}')
        rc.heights[r] = 15 * lines(v, 130)
        r += 1
    r += 1
    rc.set(r, 1, 'What to do where (each lap)', h2)
    r += 1
    rc.row(r, ['Section', 'From km', 'To km', 'Terrain', 'Power guide', 'Tactics'], head)
    r += 1
    f = f4
    sections_race = [
        ('Start to the high point', 0, 12, 'False flat up, 30→57 m, ramps of 2-3 % at km 2-3, 8-9 and 11-12',
         F(f'"Sitting in: "&ROUND(0.65*{f},0)&"{DASH}"&ROUND(0.85*{f},0)&" W; ramps up to "&ROUND(1.2*{f},0)&" W"',
           f'Sitting in: {rnd(.65 * FTP0)}{DASH}{rnd(.85 * FTP0)} W; ramps up to {rnd(1.2 * FTP0)} W'),
         'Lap 1 starts fast: be on the front two rows at the start line. Stay in the first third, always on a wheel, out of the wind. Move up on the ramps where it costs least. Do not take pulls.'),
        ('Descent', 12, 14, 'Fast descent, 57→37 m', 'Soft pedal on the wheel',
         'Be in the top 20 at km 11.5, before the descent: gaps open at the back when the group strings out.'),
        ('Flat middle part', 14, 25, 'Flat, 35-40 m', F(f'"Sitting in: "&ROUND(0.6*{f},0)&"{DASH}"&ROUND(0.8*{f},0)&" W"', f'Sitting in: {rnd(.6 * FTP0)}{DASH}{rnd(.8 * FTP0)} W'),
         'Eat and drink here on both laps. In a crosswind, ride on the sheltered side and close gaps immediately; never be last in the line.'),
        ('Drag', 25, 26.4, '1.25 km at 1.4 %, up to 3 %', F(f'"About "&ROUND(1.05*{f},0)&"{DASH}"&ROUND(1.2*{f},0)&" W for 2-3 min"', f'About {rnd(1.05 * FTP0)}{DASH}{rnd(1.2 * FTP0)} W for 2-3 min'),
         'Likely place for attacks, especially on lap 2. Start it near the front so you can drift back a few places without losing the group.'),
        ('Fast run-in', 26.4, 36.6, 'Mostly downhill, 41→5 m, flat from km 33', 'Soft pedal; short surges to hold position',
         'From km 33 fight for position: be in the top 10 at km 36.5, the foot of the kicker. On lap 2 this is the most important 3 km of the race. Last drink at km 30.'),
        ('Kicker', 36.6, 37.1, '500 m, 22 m up, average 4.3 %, steepest 100 m 6.5 %',
         F(f'"Lap 1: "&ROUND(1.3*{f},0)&"{DASH}"&ROUND(1.5*{f},0)&" W for about 1 min; lap 2: "&ROUND(1.4*{f},0)&"{DASH}"&ROUND(1.6*{f},0)&" W"',
           f'Lap 1: {rnd(1.3 * FTP0)}{DASH}{rnd(1.5 * FTP0)} W for about 1 min; lap 2: {rnd(1.4 * FTP0)}{DASH}{rnd(1.6 * FTP0)} W'),
         'About 1 minute. Lap 1: follow wheels, seated as long as possible, do not lead. Lap 2: this decides the race. Start it in the top 10, '
         'stay on a wheel and go over the top with the leaders: a gap at the top is very hard to close in the 950 m that remain.'),
        ('Top of the kicker to the line', 37.1, 38.1, 'About 950 m, nearly flat (29-31 m)',
         F(f'"Lap 1: "&ROUND(1.0*{f},0)&"{DASH}"&ROUND(1.1*{f},0)&" W, then recover; lap 2: "&ROUND(1.05*{f},0)&"{DASH}"&ROUND(1.2*{f},0)&" W, then sprint"',
           f'Lap 1: {rnd(1.0 * FTP0)}{DASH}{rnd(1.1 * FTP0)} W, then recover; lap 2: {rnd(1.05 * FTP0)}{DASH}{rnd(1.2 * FTP0)} W, then sprint'),
         'Lap 1: get back on a wheel straight away, then eat a gel. Lap 2: about 80-90 s to the line. Stay sheltered on a wheel and start your sprint about 200 m out '
         '(pick the landmark during the recon on 3 April).'),
    ]
    for srow in sections_race:
        rc.row(r, list(srow), [bold, num, num, txt, txt, txt])
        pw = srow[4].v if isinstance(srow[4], F) else srow[4]
        rc.heights[r] = 15 * max(lines(srow[5], 90), lines(srow[3], 16), lines(pw, 16), 2)
        r += 1
    r += 1
    blocks = [
        ('Race-day timeline', [
            ('3 h before start', 'Breakfast: 100-150 g carbohydrate, low fat and fibre (for example oats with banana and honey, white bread with jam). 500 ml water.'),
            ('90 min before', 'Arrive, collect number, check tyre pressure, ride the last 2 km of the course (kicker and finish straight) if possible.'),
            ('40 min before', 'Start warm-up (25 min): 10 min easy, 3 x (1 min at 105 % FTP / 2 min easy), 2 x 10 s sprint, 5 min easy.'),
            ('15 min before', 'One gel (25 g carbohydrate), a few sips. Go to the start line early and stand on the front two rows.'),
            ('During', '60-80 g carbohydrate per hour: 2 bottles of 500-750 ml with 40 g carbohydrate each, plus 2-3 gels (km 15, km 38, km 55). Nothing new on race day.'),
            ('After', 'Spin 10 min easy, eat a meal with carbohydrate and 20-30 g protein within an hour.')]),
        ('Race-week timeline', [
            ('Tue 6 April', '60 min Zwift: 3 x 5 min at FTP.'), ('Wed 7 April', '20 min core + mobility. Last strength work.'),
            ('Thu 8 April', '40 min Zwift: 4 x 1 min at 120 %.'), ('Fri 9 April', 'Rest. Bike check, pack, extra carbohydrate at dinner.'),
            ('Sat 10 April', '35 min openers, outdoors on the race bike if possible. Carbohydrate-rich meals, in bed early.'),
            ('Sun 11 April', 'Race.')]),
        ('Equipment checklist', [
            ('Bike', 'Chain cleaned and lubed, tyres checked for cuts, tyre pressure set on the morning, brakes and gears tested, bolts checked.'),
            ('Electronics', 'Head unit, power meter, HR strap and (electronic) gears charged. Course loaded on the head unit.'),
            ('Clothing', 'Race kit, gloves, shoe covers and gilet or rain jacket for a cold April morning; warm clothes for before and after.'),
            ('Food', '2 bottles mixed, 4 gels (1 spare), breakfast, recovery food.'),
            ('Other', 'Licence or entry confirmation, safety pins, pump, spare tube and tools in the car, helmet, shoes, glasses.')]),
    ]
    for heading, rows in blocks:
        rc.set(r, 1, heading, h2)
        r += 1
        for k, v in rows:
            rc.row(r, [k, v], [bold, txt])
            rc.merges.append(f'B{r}:F{r}')
            rc.heights[r] = 15 * lines(v, 130)
            r += 1
        r += 1
    rc.set(r, 1, 'Lap profile per km', h2)
    r += 1
    rc.row(r, ['Km', 'Start elevation (m)', 'End elevation (m)', 'Average gradient (%)', 'Steepest 100 m (%)', 'Profile'], head)
    r += 1
    d1 = st(fmt='dec1', h='center')
    for a, b, e0, e1, g, steep in course['kms']:
        bar = '█' * max(1, rnd(((e0 + e1) / 2) / 2))
        rc.row(r, [f'{a:.0f}{DASH}{b:.1f}' if b % 1 else f'{a:.0f}{DASH}{b:.0f}', round(e0, 1), round(e1, 1), round(g, 1), round(steep, 1), bar],
               [num, d1, d1, d1, d1, st(color='1F4E78', border=False)])
        r += 1
    r += 1
    rc.set(r, 1, 'Last 2.5 km of the lap in 100 m steps', h2)
    r += 1
    rc.row(r, ['Km', 'Start elevation (m)', 'End elevation (m)', 'Gradient (%)', None, 'Profile'], head)
    r += 1
    for a, b, e0, e1, g in course['final']:
        rc.row(r, [f'{a:.1f}{DASH}{b:.1f}', round(e0, 1), round(e1, 1), round(g, 1), None, '█' * max(1, rnd(e1 / 2))],
               [num, d1, d1, d1, None, st(color='C00000' if g >= 4 else '1F4E78', border=False)])
        r += 1

    # ============================================================ Progress
    pg = wb.sheet('Progress')
    pg.widths = {1: 30, 2: 16, 3: 16, 4: 22, 5: 14, 6: 12, 7: 12, 8: 12, 9: 12, 10: 12}
    pg.set(1, 1, 'Progress', title)
    pg.set(3, 1, 'FTP tests', h2)
    pg.row(4, ['Test', 'Date', 'FTP (W)', 'W/kg', 'Change vs start'], head)
    tests = [('Start (your own number)', S.START), ('Ramp Test 1', S.date_of(4, 'Sat')), ('Ramp Test 2', S.date_of(8, 'Sat')), ('Ramp Test 3', S.date_of(12, 'Sat'))]
    wref = f"'Start here'!$B${WEIGHT_ROW}"
    for i, (name, date) in enumerate(tests):
        r = 5 + i
        src = f"'Start here'!$B${FTP_ROW0 + i}"
        pg.row(r, [name, date, F(f'IF({src}="","",{src})', FTP0 if i == 0 else ''),
                   F(f'IF(C{r}="","",IF({wref}="","",C{r}/{wref}))', ''),
                   F(f'IF(C{r}="","",C{r}/$C$5-1)', 0 if i == 0 else '')],
               [bold, datefmt, num, st(fmt='dec2', h='center'), pct_s])
    pg.set(10, 1, 'Weekly totals (planned values come from the "Plan" sheet; "done" counts your x marks)', h2)
    pg.row(11, ['Week', 'From', 'To', 'Block', 'Ride time (min)', 'Ride time (h)', 'Est. TSS', 'Sessions planned', 'Sessions done', 'Done %'], head)
    pr = f'$2:${last_plan_row}'

    def rng(col):
        return f'Plan!${col}$2:${col}${last_plan_row}'

    for w in range(1, 17):
        r = 11 + w
        days = [x for x in plan_rows if x['week'] == w]
        mins = sum(x['min'] or 0 for x in days if x['type'] != 'Strength')
        tss = sum(x['tss'] or 0 for x in days)
        planned = sum(1 for x in days if x['type'] != 'Rest')
        pg.row(r, [w, days[0]['date'], days[-1]['date'], S.block_of(w),
                   F(f'SUMIFS({rng("G")},{rng("C")},A{r},{rng("E")},"<>Strength")', mins),
                   F(f'E{r}/60', mins / 60),
                   F(f'SUMIFS({rng("K")},{rng("C")},A{r})', tss),
                   F(f'COUNTIFS({rng("C")},A{r},{rng("E")},"<>Rest")', planned),
                   F(f'COUNTIFS({rng("C")},A{r},{rng("M")},"x")', 0),
                   F(f'IF(H{r}=0,"",I{r}/H{r})', 0)],
               [num, datefmt, datefmt, txt, num, st(fmt='dec1', h='center'), num, num, num, pct_s])

    out = os.path.join(HERE, 'cycling_training_plan.xlsx')
    wb.save(out)
    zwo_rides = [x for x in listing if x['file']]
    write_zwo(zwo_rides)
    return out, plan_rows, listing, course


if __name__ == '__main__':
    path, plan_rows, listing, course = build()
    print('workbook:', path)
    print('days:', len(plan_rows), 'rides listed:', len(listing), 'zwo files:', len([x for x in listing if x['file']]))
    print(f"course: {course['km']:.2f} km, gain {course['gain']:.0f}-{course['raw_gain']:.0f} m")
    for w in range(1, 17):
        d = [x for x in plan_rows if x['week'] == w]
        print(f"week {w:2d}: ride {sum(x['min'] or 0 for x in d if x['type'] != 'Strength'):4d} min, TSS {sum(x['tss'] or 0 for x in d):4d}, "
              + ', '.join(f"{x['day']}={x['type']}" for x in d))
