"""All training content: rides (as % of FTP), strength sessions and exercise guide. Single source of truth."""
import datetime

START = datetime.date(2026, 12, 22)
RACE = datetime.date(2027, 4, 11)
DAYS = ['Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun', 'Mon']
SPRINT = 1.8


def date_of(week, day):
    return START + datetime.timedelta(days=(week - 1) * 7 + DAYS.index(day))


def block_of(week):
    if week == 16:
        return 'Race week'
    if week == 15:
        return '5 Taper'
    if week >= 13:
        return '4 Race-specific'
    name = ['1 Sweet spot base', '2 Threshold', '3 VO2max + threshold'][(week - 1) // 4]
    return name.split(' ', 1)[0] + ' Recovery + test' if week % 4 == 0 else name


# ---------------------------------------------------------------- ride steps
def ss(minutes, pct, label, cad=''):
    return {'k': 'ss', 'sec': round(minutes * 60), 'p': pct, 'label': label, 'cad': cad}


def iv(reps, on, onp, off, offp, label, cad=''):
    return {'k': 'iv', 'reps': reps, 'on': on, 'onp': onp, 'off': off, 'offp': offp, 'label': label, 'cad': cad}


def sets(n, steps):
    return {'k': 'set', 'n': n, 'steps': steps}


def sprint():
    return ss(0.25, SPRINT, 'SPRINT all-out, out of the saddle', 'max')


def finish(kick):
    """The end of a lap: 1 min kicker (km 36.6-37.1), 1:45 fast on the flat to the line, 15 s sprint. 3 min in total."""
    return [ss(1, kick, 'KICKER (like km 36.6-37.1): seated for 30 s, then out of the saddle', '85-100'),
            ss(1.75, 1.10, 'Over the top: hold the wheel on the flat run to the line', '90-100'),
            sprint()]


def finish_set(lead_min, lead_pct, kick, rec_min):
    return [ss(lead_min, lead_pct, 'Sweet spot: imagine sitting in the group before the kicker', '85-95'),
            *finish(kick), ss(rec_min, 0.50, 'Easy spin, recover fully', '85-95')]


WARMUPS = {
    'hard': [{'k': 'wu', 'sec': 600, 'lo': 0.45, 'hi': 0.75, 'label': 'Warm-up ramp', 'cad': '85-95'},
             iv(3, 60, 1.00, 60, 0.55, 'Primers: fast legs', '100-110'),
             ss(3, 0.55, 'Easy spin before main set', '85-95')],
    'easy': [{'k': 'wu', 'sec': 600, 'lo': 0.45, 'hi': 0.75, 'label': 'Warm-up ramp', 'cad': '85-95'},
             ss(2, 0.60, 'Easy spin before main set', '85-95')],
}

RIDES = []


def ride(week, day, name, slug, total, body, key, purpose, wu='hard', kind='Zwift', notes='', fallback=None):
    steps = (WARMUPS[wu] if isinstance(wu, str) else wu) + body
    used = sum(step_seconds(s) for s in steps)
    total = -(-(used + 300) // 300) * 5  # cool-down of 5-10 min, total rounded up to 5 min
    cd = total * 60 - used
    assert total <= 120 or kind == 'Outdoor', (name, week, total)
    steps = steps + [{'k': 'cd', 'sec': cd, 'lo': 0.40, 'hi': 0.60, 'label': 'Cool-down, easy spin', 'cad': '85-95'}]
    r = {'week': week, 'day': day, 'date': date_of(week, day), 'name': name, 'total': total, 'steps': steps, 'key': key,
         'purpose': purpose, 'kind': kind, 'notes': notes, 'fallback': fallback,
         'file': None if kind == 'Outdoor' else f'W{week:02d}-{day}-{slug}.zwo'}
    if kind != 'Fallback':
        RIDES.append(r)
    return r


def step_seconds(s):
    if s['k'] == 'iv':
        return s['reps'] * (s['on'] + s['off'])
    if s['k'] == 'set':
        return s['n'] * sum(step_seconds(x) for x in s['steps'])
    return s['sec']


def flatten(steps):
    out = []
    for s in steps:
        if s['k'] == 'set':
            for i in range(s['n']):
                for x in flatten(s['steps']):
                    out.append(dict(x, set=f"Set {i + 1}/{s['n']}"))
        else:
            out.append(s)
    return out


# key target helpers: (label, low % FTP, high % FTP, HR effort key)
K_SS = ('Sweet spot', 0.88, 0.94, 'ss')
K_TEMPO = ('Tempo', 0.80, 0.86, 'tempo')
K_THR = ('Threshold', 0.97, 1.02, 'thr')
K_VO2 = ('VO2max', 1.12, 1.18, 'vo2')
K_SURGE = ('Surges', 1.30, 1.40, None)
K_CLIMB = ('Finish kicker (1 min)', 1.40, 1.50, None)
K_END = ('Endurance', 0.65, 0.72, 'end')
K_OU = ('Over-unders', 0.95, 1.08, 'thr')

REC = 'Easy spin'
OUT_WU = [ss(20, 0.65, 'Easy riding to warm up; practise smooth cornering lines and braking', '85-95')]
SKILLS = ('SKILLS to practise: cornering without braking mid-corner, riding in the drops, drinking and eating while holding speed, '
          'standing up smoothly without the bike moving backwards.')

# ================================================================= BLOCK 1: sweet spot base (FTP weeks 1-4)
ride(1, 'Tue', 'Sweet Spot 3x10', 'SweetSpot-3x10', 60,
     [iv(3, 600, 0.90, 240, 0.55, 'Sweet spot / easy spin', '85-95')], [K_SS],
     'First sweet spot session: should feel "comfortably hard", RPE 6-7. Hold the same watts in all three.')
ride(1, 'Thu', 'Tempo 2x20', 'Tempo-2x20', 70,
     [iv(2, 1200, 0.83, 300, 0.55, 'Tempo / easy spin', '85-95')], [K_TEMPO],
     'Aerobic muscular endurance. RPE 5-6, steady breathing.', wu='easy',
     notes='Christmas Eve: ride in the morning.')
ride(1, 'Sat', 'Endurance + Sweet Spot 3x10', 'Endurance-SS-3x10', 90,
     [ss(23, 0.68, 'Endurance', '85-95'), iv(3, 600, 0.88, 300, 0.65, 'Sweet spot / endurance', '85-95')],
     [K_SS, K_END], 'Long ride with sweet spot on slightly tired legs. Eat 40-60 g carbohydrate per hour.', wu='easy')

ride(2, 'Tue', 'Sweet Spot 3x12', 'SweetSpot-3x12', 75,
     [iv(3, 720, 0.91, 240, 0.55, 'Sweet spot / easy spin', '85-95')], [K_SS],
     '6 more minutes of sweet spot than last week. RPE 7.')
ride(2, 'Thu', 'Over-Unders 3x9', 'OverUnders-3x9', 70,
     [sets(3, [iv(3, 120, 0.95, 60, 1.05, 'Under 2 min / over 1 min', '90-95'), ss(5, 0.55, REC, '85-95')])], [K_OU],
     'Teaches you to recover just below threshold after going over it. The "under" must feel harder than you expect.',
     notes='New Year\'s Eve: ride in the morning.')
ride(2, 'Sat', 'Endurance + Sweet Spot 3x12', 'Endurance-SS-3x12', 105,
     [ss(20, 0.68, 'Endurance', '85-95'), iv(3, 720, 0.88, 300, 0.65, 'Sweet spot / endurance', '85-95'),
      ss(12, 0.70, 'Endurance', '85-95')], [K_SS, K_END],
     'Long ride. Eat 40-60 g carbohydrate per hour.', wu='easy')

ride(3, 'Tue', 'Sweet Spot 3x15', 'SweetSpot-3x15', 85,
     [iv(3, 900, 0.92, 300, 0.55, 'Sweet spot / easy spin', '85-95')], [K_SS],
     'Peak sweet spot session of the block: 45 min of work. RPE 7-8 in the last interval.')
ride(3, 'Thu', 'Over-Unders 3x12', 'OverUnders-3x12', 80,
     [sets(3, [iv(4, 120, 0.95, 60, 1.05, 'Under 2 min / over 1 min', '90-95'), ss(5, 0.55, REC, '85-95')])], [K_OU],
     'One more over-under cycle per set than last week.')
ride(3, 'Sat', 'Endurance + Sweet Spot 2x20', 'Endurance-SS-2x20', 120,
     [ss(20, 0.68, 'Endurance', '85-95'), iv(2, 1200, 0.88, 480, 0.65, 'Sweet spot / endurance', '85-95'),
      ss(22, 0.70, 'Endurance', '85-95')], [K_SS, K_END],
     'First 2-hour ride. Eat 60 g carbohydrate per hour, drink 500 ml per hour.', wu='easy')

ride(4, 'Tue', 'Recovery week: Sweet Spot 2x10', 'Recovery-SS-2x10', 45,
     [iv(2, 600, 0.90, 240, 0.55, 'Sweet spot / easy spin', '85-95')], [K_SS],
     'Recovery week: less volume, same quality. Should feel easy compared with last week.', wu='easy')
ride(4, 'Thu', 'Openers 4x1', 'Openers-4x1', 40,
     [iv(4, 60, 1.10, 180, 0.55, 'Opener / easy spin', '95-105'), ss(5, 0.65, 'Endurance', '85-95')],
     [('Openers', 1.08, 1.12, None)], 'Wakes up the legs before Saturday\'s FTP test without creating fatigue.', wu='easy')

# ================================================================= BLOCK 2: threshold (FTP weeks 5-8)
ride(5, 'Tue', 'Threshold 4x8', 'Threshold-4x8', 75,
     [iv(4, 480, 1.00, 240, 0.55, 'Threshold / easy spin', '85-95')], [K_THR],
     'Exactly at your new FTP. RPE 8. If HR is above the threshold range in interval 1, your FTP may be set too high.')
ride(5, 'Thu', 'Sweet Spot 2x20', 'SweetSpot-2x20', 75,
     [iv(2, 1200, 0.90, 300, 0.55, 'Sweet spot / easy spin', '85-95')], [K_SS],
     'Long sustained sweet spot. Practise staying in the drops for 5 min at a time.')
ride(5, 'Sat', 'Endurance + Surges 2x6', 'Endurance-Surges-2x6', 105,
     [ss(15, 0.68, 'Endurance', '85-95'),
      sets(2, [iv(6, 30, 1.30, 90, 0.80, 'Surge (out of saddle) / settle at tempo', '90-100'), ss(5, 0.65, REC, '85-95'),
               ss(15, 0.88, 'Sweet spot', '85-95'), ss(5, 0.65, REC, '85-95')])],
     [K_SURGE, K_SS], 'Race repeatability starts here: surge, then settle at tempo without easing off.', wu='easy')

ride(6, 'Tue', 'Threshold 3x12', 'Threshold-3x12', 80,
     [iv(3, 720, 1.00, 300, 0.55, 'Threshold / easy spin', '85-95')], [K_THR],
     '36 min at FTP. Keep cadence 85-95, relax shoulders and hands.')
ride(6, 'Thu', 'Over-Unders 3x12 (108%)', 'OverUnders-3x12-108', 80,
     [sets(3, [iv(4, 120, 0.95, 60, 1.08, 'Under 2 min / over 1 min', '90-95'), ss(5, 0.55, REC, '85-95')])], [K_OU],
     'Harder "overs" than in week 3 and at your new FTP.')
ride(6, 'Sat', 'Endurance + Surges 2x8', 'Endurance-Surges-2x8', 120,
     [ss(15, 0.68, 'Endurance', '85-95'),
      iv(8, 30, 1.30, 90, 0.80, 'Surge / settle at tempo', '90-100'), ss(5, 0.65, REC, '85-95'),
      ss(20, 0.88, 'Sweet spot', '85-95'), ss(5, 0.65, REC, '85-95'),
      iv(8, 30, 1.30, 90, 0.80, 'Surge / settle at tempo', '90-100'), ss(5, 0.65, REC, '85-95'),
      ss(15, 0.90, 'Sweet spot', '85-95')],
     [K_SURGE, K_SS], 'Two surge blocks with sweet spot between and after. Eat 60 g carbohydrate per hour.', wu='easy')

ride(7, 'Tue', 'Threshold 2x20', 'Threshold-2x20', 80,
     [iv(2, 1200, 0.99, 360, 0.55, 'Threshold / easy spin', '85-95')], [K_THR],
     'The classic FTP builder: 40 min just under FTP. Start controlled, RPE 8 by the end.')
ride(7, 'Thu', 'Sweet Spot 3x12 + Sprints', 'SweetSpot-3x12-Sprints', 85,
     [iv(3, 720, 0.92, 240, 0.55, 'Sweet spot / easy spin', '85-95'),
      iv(4, 15, SPRINT, 165, 0.50, 'SPRINT all-out / easy spin', 'max')], [K_SS, ('Sprints', SPRINT, SPRINT, None)],
     'Sweet spot, then 4 maximal sprints on tired legs to build the finishing kick.')
ride(7, 'Sat', 'Endurance + Surges + Sweet Spot 2x20', 'Endurance-Surges-SS-2x20', 120,
     [ss(10, 0.68, 'Endurance', '85-95'),
      iv(10, 30, 1.35, 90, 0.80, 'Surge / settle at tempo', '90-100'), ss(5, 0.65, REC, '85-95'),
      iv(2, 1200, 0.88, 300, 0.65, 'Sweet spot / endurance', '85-95'),
      iv(6, 30, 1.35, 90, 0.80, 'Surge / settle at tempo', '90-100')],
     [K_SURGE, K_SS], 'Hardest long ride of the block. The last 6 surges simulate the end of a race.', wu='easy')

ride(8, 'Tue', 'Recovery week: Threshold 2x8', 'Recovery-Threshold-2x8', 50,
     [iv(2, 480, 1.00, 240, 0.55, 'Threshold / easy spin', '85-95')], [K_THR],
     'Recovery week: short and sharp.')
ride(8, 'Thu', 'Openers 4x1', 'Openers-4x1', 40,
     [iv(4, 60, 1.10, 180, 0.55, 'Opener / easy spin', '95-105'), ss(5, 0.65, 'Endurance', '85-95')],
     [('Openers', 1.08, 1.12, None)], 'Wakes up the legs before Saturday\'s FTP test.', wu='easy')

# ================================================================= BLOCK 3: VO2max + threshold (FTP weeks 9-12)
ride(9, 'Tue', 'VO2max 5x3', 'VO2max-5x3', 70,
     [iv(5, 180, 1.15, 180, 0.50, 'VO2max / easy spin', '95-105'), ss(10, 0.88, 'Sweet spot on tired legs', '85-95')],
     [K_VO2, K_SS], 'VO2max: breathing should be very heavy from minute 2 of each interval. RPE 9.')
ride(9, 'Thu', 'Threshold 3x12 + Sprints', 'Threshold-3x12-Sprints', 90,
     [iv(3, 720, 1.00, 300, 0.55, 'Threshold / easy spin', '85-95'),
      iv(4, 12, SPRINT, 168, 0.50, 'SPRINT all-out / easy spin', 'max')], [K_THR, ('Sprints', SPRINT, SPRINT, None)],
     'Keeps threshold while Tuesday targets VO2max. Sprints are short: full power from the first pedal stroke.')
ride(9, 'Sat', 'Race Endurance: 3 Surge Blocks', 'RaceEndurance-3-SurgeBlocks', 120,
     [ss(10, 0.68, 'Endurance', '85-95'),
      sets(3, [iv(8, 30, 1.35, 60, 0.85, 'Surge / settle at tempo', '90-100'), ss(6, 0.65, REC, '85-95')]),
      ss(20, 0.88, 'Sweet spot', '85-95'), ss(14, 0.70, 'Endurance', '85-95')],
     [K_SURGE, K_SS], 'Shorter recoveries between surges (60 s) than in block 2, like a nervous bunch.', wu='easy')

ride(10, 'Tue', 'VO2max 5x4', 'VO2max-5x4', 75,
     [iv(5, 240, 1.13, 240, 0.50, 'VO2max / easy spin', '95-105'), ss(10, 0.88, 'Sweet spot on tired legs', '85-95')],
     [K_VO2, K_SS], '20 min of VO2max work. Raises the ceiling above your threshold.')
ride(10, 'Thu', 'Over-Unders 3x12 (110%) + Sprints', 'OverUnders-3x12-110-Sprints', 90,
     [sets(3, [iv(4, 120, 0.95, 60, 1.10, 'Under 2 min / over 1 min', '90-95'), ss(5, 0.55, REC, '85-95')]),
      iv(5, 12, SPRINT, 168, 0.50, 'SPRINT all-out / easy spin', 'max')], [K_OU, ('Sprints', SPRINT, SPRINT, None)],
     'Hardest over-unders of the plan.')
ride(10, 'Sat', '30/15s + Sweet Spot 2x15', '30-15s-SS-2x15', 120,
     [ss(10, 0.68, 'Endurance', '85-95'),
      sets(3, [iv(10, 30, 1.25, 15, 0.55, '30 s hard / 15 s easy', '95-105'), ss(5.5, 0.60, REC, '85-95')]),
      iv(2, 900, 0.90, 300, 0.65, 'Sweet spot / endurance', '85-95'), ss(9, 0.70, 'Endurance', '85-95')],
     [('30/15s', 1.22, 1.28, 'vo2'), K_SS], '30/15s keep HR in the VO2max range while mimicking repeated attacks.', wu='easy')

ride(11, 'Tue', 'VO2max 6x4', 'VO2max-6x4', 75,
     [iv(6, 240, 1.14, 240, 0.50, 'VO2max / easy spin', '95-105')], [K_VO2],
     'Peak VO2max session: 24 min of work. If power drops more than 5 % below target, stop the set.')
ride(11, 'Thu', 'Threshold 2x20 + Sprints', 'Threshold-2x20-Sprints', 90,
     [iv(2, 1200, 1.00, 360, 0.55, 'Threshold / easy spin', '85-95'),
      iv(4, 12, SPRINT, 168, 0.50, 'SPRINT all-out / easy spin', 'max')], [K_THR, ('Sprints', SPRINT, SPRINT, None)],
     '40 min at FTP, then sprints.')
ride(11, 'Sat', 'Race Simulation 1', 'RaceSimulation-1', 120,
     [ss(10, 0.70, 'Endurance', '85-95'),
      sets(3, [ss(12, 0.88, 'Sweet spot: sitting in the group', '85-95'),
               *finish(1.40), ss(5, 0.55, REC, '85-95')]),
      iv(8, 30, 1.35, 90, 0.80, 'Surge / settle at tempo', '90-100'), ss(12, 0.70, 'Endurance', '85-95')],
     [K_SS, K_CLIMB, K_SURGE], 'First rehearsal of the race finish: sweet spot, 1 min kicker, fast run to the line, sprint.', wu='easy')

ride(12, 'Tue', 'Recovery week: VO2max 3x3', 'Recovery-VO2max-3x3', 45,
     [iv(3, 180, 1.15, 180, 0.50, 'VO2max / easy spin', '95-105')], [K_VO2], 'Recovery week: short and sharp.')
ride(12, 'Thu', 'Openers 4x1', 'Openers-4x1', 40,
     [iv(4, 60, 1.10, 180, 0.55, 'Opener / easy spin', '95-105'), ss(5, 0.65, 'Endurance', '85-95')],
     [('Openers', 1.08, 1.12, None)], 'Wakes up the legs before Saturday\'s FTP test.', wu='easy')

# ================================================================= BLOCK 4: race-specific (FTP weeks 13-16)
ride(13, 'Tue', 'Hellsingør Finish x3', 'HellsingorFinish-x3', 85,
     [sets(3, finish_set(10, 0.90, 1.45, 6))], [K_CLIMB, K_SS],
     'Copies the end of each lap: fast run-in, 1 min kicker at 145 %, 1:45 at 110 % to the line, 15 s sprint.')
ride(13, 'Thu', 'Surge and Settle 3x12', 'SurgeAndSettle-3x12', 85,
     [sets(3, [iv(6, 30, 1.40, 90, 0.85, 'Surge / settle at tempo', '90-100'), ss(5, 0.55, REC, '85-95')]),
      iv(3, 120, 0.95, 60, 1.08, 'Under 2 min / over 1 min', '90-95')], [K_SURGE, K_OU],
     'Follows accelerations out of corners and over small rises, then holds the wheel.')
fb = ride(13, 'Sat', 'Race Rhythm (Zwift fallback)', 'Fallback-RaceRhythm', 120,
          [ss(10, 0.70, 'Endurance', '85-95'),
           sets(3, [iv(5, 30, 1.35, 150, 0.88, 'Surge / sweet spot', '90-100'), ss(5, 0.60, REC, '85-95')]),
           sets(2, finish_set(8, 0.90, 1.45, 5))], [K_SURGE, K_SS, K_CLIMB], '', wu='easy', kind='Fallback')
ride(13, 'Sat', 'OUTDOOR: Race Rhythm', '', 120,
     [sets(3, [iv(5, 30, 1.35, 150, 0.88, 'Surge out of the saddle / sweet spot in the drops', '90-100'),
               ss(5, 0.60, 'Easy; eat and drink', '85-95')]),
      ss(10, 0.70, 'Endurance', '85-95'),
      sets(2, [*finish(1.45), ss(7, 0.55, REC + ' (do the kicker on a short rise if you have one)', '85-95')])],
     [K_SURGE, K_SS, K_CLIMB], 'First outdoor ride: same efforts as on Zwift, plus bike handling. ' + SKILLS,
     wu=OUT_WU, kind='Outdoor', fallback=fb,
     notes='Use the race bike and race tyres. Check brakes, gears and tyre pressure the day before.')

ride(14, 'Tue', 'Hellsingør Finish x4', 'HellsingorFinish-x4', 95,
     [sets(4, finish_set(8, 0.90, 1.50, 6))], [K_CLIMB, K_SS],
     'Four finishes with the kicker at 150 %. The last one should be the best one.')
ride(14, 'Thu', 'Surge and Settle 3x12 (short recoveries)', 'SurgeAndSettle-3x12-short', 85,
     [sets(3, [iv(8, 30, 1.40, 60, 0.85, 'Surge / settle at tempo', '90-100'), ss(5, 0.55, REC, '85-95')]),
      ss(10, 0.97, 'Threshold: bridging to a group', '85-95')], [K_SURGE, K_THR],
     'Only 60 s between surges, then 10 min at threshold as if closing a gap.')
fb = ride(14, 'Sat', 'Race Rehearsal (Zwift fallback)', 'Fallback-RaceRehearsal', 120,
          [ss(8, 0.70, 'Endurance', '85-95'), ss(20, 0.85, 'Lap 1: steady in the group', '85-95'),
           iv(10, 30, 1.35, 90, 0.82, 'Surge / settle', '90-100'), ss(10, 0.88, 'Sweet spot run-in', '85-95'),
           *finish(1.40), ss(5, 0.50, REC, '85-95'),
           ss(15, 0.85, 'Lap 2: steady in the group', '85-95'), iv(6, 30, 1.35, 90, 0.82, 'Surge / settle', '90-100'),
           ss(5, 0.90, 'Sweet spot run-in', '85-95'), *finish(1.50)],
          [K_TEMPO, K_SURGE, K_CLIMB], '', wu='easy', kind='Fallback')
ride(14, 'Sat', 'OUTDOOR: Race Rehearsal', '', 135,
     [ss(20, 0.85, 'Lap 1: steady race rhythm in the drops', '85-95'),
      iv(10, 30, 1.35, 90, 0.82, 'Surge out of the saddle / settle', '90-100'), ss(10, 0.65, 'Easy; eat a gel and drink', '85-95'),
      ss(15, 0.72, 'Endurance; hold an aerodynamic position', '85-95'),
      ss(15, 0.88, 'Sweet spot run-in', '85-95'), iv(6, 30, 1.40, 90, 0.80, 'Surge / settle', '90-100'),
      ss(8, 0.65, 'Easy; drink', '85-95'), ss(5, 0.90, 'Sweet spot run-in to the kicker', '85-95'),
      *finish(1.50)],
     [K_TEMPO, K_SURGE, K_CLIMB],
     'Dress rehearsal: race bike, race clothing, race breakfast 3 h before, race fuelling (60-80 g carbohydrate per hour). '
     'Best done on the race course (2 laps is 76 km; 1.5 laps fits the time) with the last effort on the real finish (kicker at km 36.6-37.1, then 950 m to the end of the lap). '
     'If you can join a fast group ride, do that instead and use it to practise holding wheels. ' + SKILLS,
     wu=OUT_WU, kind='Outdoor', fallback=fb,
     notes='Longest ride of the plan (2 h 15). Nothing new on race day: test everything today.')

ride(15, 'Tue', 'Taper: Hellsingør Finish x2', 'Taper-HellsingorFinish-x2', 60,
     [sets(2, finish_set(8, 0.90, 1.45, 6))], [K_CLIMB, K_SS],
     'Taper: half the volume, same intensity. You should finish feeling you could do two more.')
ride(15, 'Thu', 'Taper: Surge and Settle 2x12', 'Taper-SurgeAndSettle-2x12', 60,
     [sets(2, [iv(6, 30, 1.40, 90, 0.85, 'Surge / settle at tempo', '90-100'), ss(5, 0.55, REC, '85-95')])], [K_SURGE],
     'Taper: keeps the legs sharp.')
fb = ride(15, 'Sat', 'Course Recon (Zwift fallback)', 'Fallback-CourseRecon', 80,
          [ss(15, 0.70, 'Endurance', '85-95'), iv(6, 30, 1.35, 90, 0.80, 'Surge / settle', '90-100'), ss(5, 0.60, REC, '85-95'),
           sets(2, finish_set(6, 0.88, 1.45, 6))], [K_CLIMB, K_SURGE], '', wu='easy', kind='Fallback')
ride(15, 'Sat', 'OUTDOOR: Race Course Recon (1 lap)', '', 90,
     [ss(30, 0.72, 'Ride the lap: memorise corners, road surface, wind direction, narrow sections', '85-95'),
      iv(4, 30, 1.30, 150, 0.75, 'Surge out of corners / endurance', '90-100'), ss(15, 0.70, 'Endurance to km 36, just before the kicker', '85-95'),
      *finish(1.40), ss(6, 0.55, 'Ride back to km 36: note gearing, where it steepens, the road after the top', '85-95'),
      *finish(1.45)],
     [K_CLIMB, K_END],
     'One lap (38.1 km) of the race course. Goal: no surprises on race day. Pick the landmark for moving to the front '
     '(about km 33) and the landmark for starting your sprint.',
     wu=[ss(15, 0.62, 'Easy riding to warm up', '85-95')], kind='Outdoor', fallback=fb,
     notes='If you cannot get to the course, ride any rolling loop with a short, steep rise of about 500 m near the end.')

ride(16, 'Tue', 'Race Week: 3x5 at FTP', 'RaceWeek-3x5', 60,
     [iv(3, 300, 1.00, 300, 0.55, 'Threshold / easy spin', '90-100'), ss(3, 0.65, 'Endurance', '85-95')], [K_THR],
     'Last real workout. Controlled: you must finish fresh.')
ride(16, 'Thu', 'Race Week: 4x1 Sharpeners', 'RaceWeek-4x1', 45,
     [iv(4, 60, 1.20, 180, 0.55, 'Sharpener / easy spin', '95-105')], [('Sharpeners', 1.18, 1.22, None)],
     'Four hard minutes in total to keep the engine open. Everything else easy.')
ride(16, 'Sat', 'Pre-Race Openers', 'PreRace-Openers', 35,
     [ss(3, 0.70, 'Endurance', '85-95'), iv(3, 60, 1.10, 120, 0.55, 'Opener / easy spin', '95-105'),
      iv(2, 10, SPRINT, 170, 0.50, 'Short sprint / easy spin', 'max')], [('Openers', 1.08, 1.12, None)],
     'Day-before openers. Do them outdoors on the race bike if the weather allows (final equipment check), otherwise on Zwift.',
     wu='easy', kind='Zwift or outdoor', notes='Then: pin number, pack bag, charge computer and lights, lay out clothes.')

TESTS = {4: 'the FTP for weeks 5-8', 8: 'the FTP for weeks 9-12', 12: 'the FTP for weeks 13-16 (race pacing)'}

# ---------------------------------------------------------------- strength
# (exercise, reps, starting load, tempo, rest seconds, sets in build weeks, cue)
WARMUP_STRENGTH = ('WARM-UP (6 min, every session): cat-cow x10; world\'s greatest stretch x5 per side; glute bridge x15; '
                   'bodyweight squat x15; arm circles x10 each way; side-lying external rotation with 1 kg x15 per side.')
STRENGTH = {
    1: {'name': 'Phase 1 (weeks 1-4): technique and muscular endurance',
        'A': [('Goblet squat', '12', '1 x 10 kg', '3-1-1', 90, 3, 'Thighs to parallel, chest up, knees track over toes'),
              ('Romanian deadlift (2 dumbbells)', '12', '2 x 10 kg', '3-0-1', 90, 3, 'Hips back, soft knees, flat back, feel hamstrings'),
              ('Reverse lunge', '10 per leg', '2 x 5 kg', '2-0-1', 75, 3, 'Long step back, front knee over ankle, push through front heel'),
              ('Glute bridge, dumbbell on hips', '15', '1 x 12.5 kg', '2-2-1', 60, 3, 'Squeeze glutes 2 s at the top, ribs down'),
              ('Single-leg calf raise (hand on chair)', '12 per leg', 'bodyweight', '2-1-1', 45, 3, 'Full range, pause at the top'),
              ('Front plank', '40 s', 'bodyweight', 'hold', 45, 3, 'Straight line, squeeze glutes, do not sag'),
              ('Side plank', '30 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high and forward')],
        'B': [('Push-up (hands on chair seat if needed)', '8-12', 'bodyweight', '3-0-1', 75, 3, 'Body straight, chest to 5 cm from floor/chair'),
              ('One-arm dumbbell row (hand on chair)', '12 per arm', '1 x 10 kg', '2-1-1', 60, 3, 'Pull elbow to hip, pause, no rotation'),
              ('Standing overhead press', '10', '2 x 7.5 kg', '2-0-1', 75, 3, 'Glutes tight, do not lean back'),
              ('Floor press', '12', '2 x 10 kg', '3-0-1', 75, 3, 'Elbows 45 degrees from body, touch floor lightly'),
              ('Prone Y-T raise', '10 Y + 10 T', '2 x 1 kg', 'slow', 45, 2, 'Thumbs up, squeeze shoulder blades'),
              ('Dead bug', '10 per side', 'bodyweight', 'slow', 45, 3, 'Lower back pressed into the mat the whole time'),
              ('Bird dog', '10 per side', 'bodyweight', '3 s hold', 30, 2, 'Hips level, reach long'),
              ('Side-lying external rotation', '15 per side', '1 x 1 kg', 'slow', 30, 2, 'Elbow fixed at your side')],
        'C': [('Step-up on chair', '10 per leg', '2 x 5 kg', '2-0-1', 60, 3, 'Whole foot on chair, do not push off the floor leg; chair against a wall'),
              ('Single-leg Romanian deadlift (fingertips on wall)', '8 per leg', '1 x 7.5 kg', '3-0-1', 60, 3, 'Hips square, back leg and torso move as one'),
              ('Split squat', '10 per leg', 'bodyweight', '3-1-1', 60, 2, 'Drop straight down, back knee to 3 cm from floor'),
              ('Single-leg glute bridge', '10 per leg', 'bodyweight', '2-2-1', 45, 3, 'Hips level, push through heel'),
              ('Suitcase march on the spot', '40 s per side', '1 x 12.5 kg', 'steady', 45, 3, 'Dumbbell in one hand, stay perfectly upright'),
              ('Slow bicycle crunch', '12 per side', 'bodyweight', 'slow', 45, 3, 'Rotate ribs, not elbows'),
              ('Superman', '12', 'bodyweight', '2 s hold', 45, 3, 'Lift chest and thighs slightly, long neck')]},
    2: {'name': 'Phase 2 (weeks 5-8): strength',
        'A': [('Bulgarian split squat (rear foot on chair)', '8 per leg', '2 x 7.5 kg', '3-1-1', 90, 4, 'Most weight on front leg, torso slightly forward'),
              ('Romanian deadlift (2 dumbbells)', '10', '2 x 12.5 kg', '4-1-1', 90, 4, '4 s lowering makes 25 kg heavy enough'),
              ('Front squat (2 dumbbells on shoulders)', '10', '2 x 10 kg', '3-2-1', 90, 3, '2 s pause at the bottom, elbows up'),
              ('Single-leg glute bridge, dumbbell on hip', '10 per leg', '1 x 10 kg', '2-2-1', 60, 3, 'Hips level'),
              ('Single-leg calf raise holding dumbbell', '12 per leg', '1 x 10 kg', '2-1-1', 45, 3, 'Full range'),
              ('Plank with alternating leg lift', '45 s', 'bodyweight', 'hold', 45, 3, 'Hips do not rotate when a foot lifts'),
              ('Side plank with top leg raised', '30 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high')],
        'B': [('Push-up, feet on chair', '8-12', 'bodyweight', '3-1-1', 75, 4, 'If fewer than 8, do normal push-ups'),
              ('One-arm dumbbell row (hand on chair)', '10 per arm', '1 x 12.5 kg', '2-2-1', 60, 4, '2 s squeeze at the top'),
              ('Standing overhead press', '8', '2 x 10 kg', '2-0-1', 75, 3, 'Glutes tight'),
              ('Renegade row', '6 per side', '2 x 7.5 kg', '2-1-1', 75, 3, 'Feet wide, hips do not rotate'),
              ('Prone Y-T raise', '12 Y + 12 T', '2 x 1 kg', 'slow', 45, 2, 'Thumbs up'),
              ('Dead bug holding dumbbell above chest', '10 per side', '1 x 5 kg', 'slow', 45, 3, 'Lower back on the mat'),
              ('Side plank', '40 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high'),
              ('Side-lying external rotation', '15 per side', '1 x 2.5 kg', 'slow', 30, 2, 'Elbow fixed at your side')],
        'C': [('Step-up on chair, slow lowering', '8 per leg', '2 x 10 kg', '3-0-1', 60, 3, '3 s down, touch the floor lightly; chair against a wall'),
              ('Single-leg Romanian deadlift', '8 per leg', '1 x 12.5 kg', '3-0-1', 60, 3, 'No wall support if balance allows'),
              ('Lateral lunge (goblet hold)', '8 per side', '1 x 10 kg', '2-1-1', 60, 3, 'Sit back into the hip, other leg straight'),
              ('Single-leg glute bridge, foot on chair', '10 per leg', 'bodyweight', '2-2-1', 45, 3, 'Push through heel'),
              ('Suitcase march on the spot', '45 s per side', '1 x 12.5 kg', 'steady', 45, 3, 'Stay upright'),
              ('Russian twist', '20 (10 per side)', '1 x 7.5 kg', 'controlled', 45, 3, 'Heels on floor, rotate ribs'),
              ('Superman', '12', 'bodyweight', '3 s hold', 45, 3, 'Long neck')]},
    3: {'name': 'Phase 3 (weeks 9-12): power and maintenance',
        'A': [('Squat jump', '6', 'bodyweight', 'X', 90, 3, 'Maximal height, soft quiet landing, reset between jumps'),
              ('Bulgarian split squat (rear foot on chair)', '6 per leg', '2 x 12.5 kg', '2-0-X', 120, 3, 'Controlled down, as fast as possible up'),
              ('Romanian deadlift (2 dumbbells)', '8', '2 x 12.5 kg', '3-0-X', 90, 3, 'Drive hips forward fast'),
              ('Front squat (2 dumbbells on shoulders)', '8', '2 x 12.5 kg', '2-0-X', 90, 2, 'Fast up'),
              ('Single-leg calf raise holding dumbbell', '12 per leg', '1 x 12.5 kg', '2-1-1', 45, 2, 'Full range'),
              ('Plank shoulder tap', '20 taps', 'bodyweight', 'controlled', 45, 3, 'Feet wide, hips still'),
              ('Side plank', '45 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high')],
        'B': [('Explosive push-up', '6', 'bodyweight', '2-0-X', 90, 3, 'Push so hard the hands almost leave the floor'),
              ('One-arm dumbbell row (hand on chair)', '8 per arm', '1 x 12.5 kg', '2-2-1', 60, 3, '2 s squeeze at the top'),
              ('Push press', '6', '2 x 12.5 kg', 'X', 90, 3, 'Small knee dip, drive the weights up with the legs'),
              ('Renegade row', '8 per side', '2 x 10 kg', '2-1-1', 75, 3, 'Hips do not rotate'),
              ('Prone Y-T raise', '12 Y + 12 T', '2 x 1 kg', 'slow', 45, 2, 'Thumbs up'),
              ('Dead bug holding dumbbell above chest', '10 per side', '1 x 7.5 kg', 'slow', 45, 3, 'Lower back on the mat'),
              ('Side-lying external rotation', '15 per side', '1 x 2.5 kg', 'slow', 30, 2, 'Elbow fixed at your side')],
        'C': [('Explosive step-up on chair', '6 per leg', '2 x 7.5 kg', '2-0-X', 75, 3, 'Drive the free knee up fast; chair against a wall'),
              ('Single-leg Romanian deadlift', '8 per leg', '1 x 12.5 kg', '3-0-1', 60, 2, 'Hips square'),
              ('Lateral lunge (goblet hold)', '8 per side', '1 x 12.5 kg', '2-1-1', 60, 2, 'Sit back into the hip'),
              ('Single-leg glute bridge, foot on chair', '12 per leg', 'bodyweight', '2-2-1', 45, 2, 'Push through heel'),
              ('Suitcase march on the spot', '45 s per side', '1 x 12.5 kg', 'steady', 45, 2, 'Stay upright'),
              ('Russian twist', '20 (10 per side)', '1 x 10 kg', 'controlled', 45, 2, 'Rotate ribs'),
              ('Superman', '12', 'bodyweight', '3 s hold', 45, 2, 'Long neck')]},
    4: {'name': 'Phase 4 (weeks 13-16): race maintenance',
        'A': [('Bulgarian split squat (rear foot on chair)', '6 per leg', '2 x 12.5 kg', '2-0-X', 120, 2, 'Stop 2-3 reps before failure'),
              ('Romanian deadlift (2 dumbbells)', '8', '2 x 12.5 kg', '3-0-X', 90, 2, 'Drive hips forward fast'),
              ('Front squat (2 dumbbells on shoulders)', '8', '2 x 12.5 kg', '2-0-X', 90, 2, 'Fast up'),
              ('Single-leg calf raise holding dumbbell', '12 per leg', '1 x 12.5 kg', '2-1-1', 45, 2, 'Full range'),
              ('Plank shoulder tap', '20 taps', 'bodyweight', 'controlled', 45, 2, 'Hips still'),
              ('Side plank', '45 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high')],
        'B': [('Push-up, feet on chair', '10', 'bodyweight', '2-0-1', 75, 2, 'Stop 2-3 reps before failure'),
              ('One-arm dumbbell row (hand on chair)', '8 per arm', '1 x 12.5 kg', '2-2-1', 60, 2, '2 s squeeze at the top'),
              ('Push press', '6', '2 x 12.5 kg', 'X', 90, 2, 'Drive with the legs'),
              ('Prone Y-T raise', '12 Y + 12 T', '2 x 1 kg', 'slow', 45, 2, 'Thumbs up'),
              ('Dead bug holding dumbbell above chest', '10 per side', '1 x 7.5 kg', 'slow', 45, 2, 'Lower back on the mat'),
              ('Side plank', '45 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high'),
              ('Side-lying external rotation', '15 per side', '1 x 2.5 kg', 'slow', 30, 2, 'Elbow fixed at your side')],
        'M': [('Cat-cow', '10', 'bodyweight', 'slow', 0, 1, 'Move every segment of the spine'),
              ('World\'s greatest stretch', '5 per side', 'bodyweight', 'slow', 0, 2, 'Elbow towards instep, then rotate and reach up'),
              ('90/90 hip switch', '8 per side', 'bodyweight', 'slow', 0, 2, 'Sit tall'),
              ('Glute bridge', '15', 'bodyweight', '2-2-1', 30, 2, 'Activation only, no fatigue'),
              ('Bird dog', '10 per side', 'bodyweight', '3 s hold', 30, 2, 'Hips level'),
              ('Dead bug', '10 per side', 'bodyweight', 'slow', 30, 2, 'Lower back on the mat'),
              ('Side plank', '30 s per side', 'bodyweight', 'hold', 30, 2, 'Hips high'),
              ('Couch stretch (hip flexor, knee on mat by the wall)', '60 s per side', 'bodyweight', 'hold', 0, 1, 'Squeeze glute of the stretched leg')]},
}
SESSION_TITLE = {'A': 'Strength A: heavy legs + posterior chain', 'B': 'Strength B: upper body + core',
                 'C': 'Strength C: single-leg + core', 'M': 'Core + mobility'}
SESSION_MIN = {'A': 45, 'B': 40, 'C': 40, 'M': 25}


def strength_for(week, day):
    """Returns (phase, session letter, sets cap or None, note)."""
    phase = min((week - 1) // 4 + 1, 4)
    if week <= 12:
        letter = {'Wed': 'B', 'Fri': 'C', 'Sun': 'A'}[day]
        if week == 1:
            return phase, letter, 2, 'Intro week: 2 sets of everything, learn the movements, stop 3-4 reps before failure.'
        if week % 4 == 0:
            return phase, letter, 2, 'Recovery week: 2 sets, same loads as last week, stop 3 reps before failure.'
        return phase, letter, None, 'Last set of each exercise should end 1-2 reps before failure. Add load as described in "Strength sessions".'
    if week in (13, 14):
        letter = {'Wed': 'B', 'Fri': 'M', 'Sun': 'A'}[day]
        note = {'B': 'Maintenance: 2 sets, keep the loads.', 'M': 'No leg fatigue before Saturday\'s outdoor ride.',
                'A': 'Only leg session of the week: 2 sets, heavy but 2-3 reps in reserve.'}[letter]
        return 4, letter, None, note
    if week == 15:
        letter = {'Wed': 'A', 'Fri': 'B', 'Sun': 'M'}[day]
        note = {'A': 'LAST leg session before the race: 2 sets, stop 3 reps before failure.',
                'B': 'Last upper-body session: 2 sets, easy.', 'M': 'Taper: mobility and activation only.'}[letter]
        return 4, letter, None, note
    return 4, 'M', None, 'Race week: 20 min, one round less of the core exercises if you feel any fatigue. No strength work after today.'


GUIDE = [
    ('Goblet squat', 'Hold one dumbbell vertically against the chest. Feet shoulder width, toes slightly out. Sit down between the heels until thighs are parallel, stand up.', 'Heels lifting; knees caving in; rounding the lower back.', 'Squat to a chair seat.', 'Slower lowering (4 s) or 2 s pause at the bottom.'),
    ('Front squat (2 dumbbells on shoulders)', 'One dumbbell resting on each shoulder, elbows pointing forward. Squat as in the goblet squat.', 'Elbows dropping so the torso tips forward.', 'Goblet squat.', '1.5 reps: down, half up, down, all the way up.'),
    ('Squat jump', 'Quarter squat, jump as high as possible, land softly on the whole foot with bent knees. Reset before each jump.', 'Stiff, loud landings; rushing reps.', 'Fast bodyweight squat rising onto the toes without leaving the floor.', 'Hold 2 x 2.5 kg.'),
    ('Romanian deadlift (2 dumbbells)', 'Stand tall, dumbbells in front of thighs. Push hips back with soft knees, slide the weights down to mid-shin with a flat back, then drive hips forward.', 'Rounding the back; turning it into a squat.', 'Shorter range (to the knees).', '4 s lowering; single-leg version.'),
    ('Single-leg Romanian deadlift', 'Stand on one leg, dumbbell in the opposite hand. Hinge at the hip while the free leg goes straight back, torso and leg in one line. Return.', 'Hip of the free leg opening outwards; bending the spine instead of the hip.', 'Fingertips on a wall, or toe of the back foot on the floor.', 'Dumbbell in each hand.'),
    ('Reverse lunge', 'Dumbbells at your sides. Step back, lower until the back knee nearly touches the floor, push through the front heel to return.', 'Front knee collapsing inwards; short step.', 'Bodyweight, hand on chair.', 'Front foot on a 5 cm book for more range.'),
    ('Split squat', 'Staggered stance, feet hip width. Lower straight down and up without moving the feet.', 'Pushing forward instead of down.', 'Hold a chair.', 'Bulgarian split squat.'),
    ('Bulgarian split squat (rear foot on chair)', 'Top of the rear foot on a chair seat behind you, front foot about 60 cm ahead. Lower until the front thigh is parallel, drive up through the front heel.', 'Front foot too close; bouncing off the back leg.', 'Split squat on the floor.', 'Slower lowering, pause at the bottom.'),
    ('Step-up on chair', 'Place the chair against a wall. Whole foot on the seat, step up until standing tall, lower under control with the same leg.', 'Pushing off with the floor foot; knee caving inwards.', 'Lower step (stair).', '3 s lowering; heavier dumbbells.'),
    ('Lateral lunge (goblet hold)', 'Big step to the side, sit back into that hip with the other leg straight, push back to standing.', 'Knee travelling past the toes; chest collapsing.', 'Bodyweight, smaller step.', 'Do not put the foot down between reps.'),
    ('Glute bridge', 'On your back, knees bent, heels close to the hips. Lift hips until knees, hips and shoulders are in line; squeeze glutes at the top.', 'Arching the lower back instead of extending the hips.', 'Shorter hold.', 'Dumbbell on the hips; single leg; foot on chair.'),
    ('Single-leg calf raise', 'Stand on the ball of one foot, hand on a chair or wall. Rise as high as possible, pause, lower fully.', 'Bouncing; half range.', 'Both legs.', 'Hold a dumbbell; stand on a step for more range.'),
    ('Push-up', 'Hands slightly wider than shoulders, body straight from head to heels. Lower chest to 5 cm from the floor, press up.', 'Sagging hips; elbows flared to 90 degrees.', 'Hands on a chair seat.', 'Feet on a chair; explosive push-up.'),
    ('One-arm dumbbell row', 'One hand and the same-side knee (or just the hand) on a chair, back flat. Pull the dumbbell to the hip, pause, lower.', 'Rotating the torso; shrugging.', 'Lighter dumbbell.', '2 s hold at the top; 3 s lowering.'),
    ('Standing overhead press / push press', 'Dumbbells at shoulders, palms forward or facing. Press straight up until arms are locked. Push press: small knee dip and drive with the legs to start the movement.', 'Leaning back; flaring ribs.', 'Seated on a chair.', 'One arm at a time.'),
    ('Floor press', 'On your back, knees bent, dumbbells above the chest. Lower until the upper arms touch the floor, press up.', 'Bouncing the elbows off the floor.', 'Lighter dumbbells.', '3 s lowering; one arm at a time.'),
    ('Renegade row', 'Push-up position with hands on the dumbbells, feet wide. Row one dumbbell to the hip, lower, change side.', 'Hips rotating.', 'Knees on the mat.', 'Add a push-up between rows.'),
    ('Prone Y-T raise', 'Face down on the mat, 1 kg in each hand, thumbs up. Lift arms in a Y shape, lower; then in a T shape.', 'Lifting the chest; shrugging.', 'No weights.', '2 s hold at the top.'),
    ('Side-lying external rotation', 'Lie on your side, upper elbow bent 90 degrees and resting on your waist. Rotate the forearm up, lower slowly.', 'Elbow leaving the body.', 'No weight.', 'Slower lowering.'),
    ('Front plank and variations', 'Forearms and toes, body straight. Variations: lift one leg at a time; shoulder taps from the push-up position.', 'Hips sagging or piking.', 'Knees on the mat.', 'Longer holds; leg lift; shoulder taps.'),
    ('Side plank', 'On one forearm, feet stacked, hips lifted so the body is straight.', 'Hips dropping or rolling forward.', 'Bottom knee on the mat.', 'Top leg raised.'),
    ('Dead bug', 'On your back, arms straight up, hips and knees at 90 degrees. Lower opposite arm and leg towards the floor without the lower back leaving the mat. Return, change side.', 'Lower back arching.', 'Move legs only.', 'Hold a dumbbell above the chest.'),
    ('Bird dog', 'On hands and knees. Extend opposite arm and leg until level with the back, hold 3 s, return.', 'Hips rotating; arching the back.', 'Leg only.', 'Elbow to knee between reps without touching down.'),
    ('Suitcase march on the spot', 'Stand tall with a dumbbell in one hand. March on the spot lifting knees to hip height without leaning sideways.', 'Leaning away from the weight.', 'Lighter dumbbell.', 'Slower marching, 2 s pause with the knee up.'),
    ('Russian twist', 'Sit with knees bent, lean back to 45 degrees with a straight back, hold a dumbbell with both hands and rotate side to side.', 'Rounding the back; moving only the arms.', 'No weight.', 'Feet off the floor.'),
    ('Slow bicycle crunch', 'On your back, hands by the ears. Bring opposite elbow and knee together while the other leg extends; 2 s per rep.', 'Pulling on the neck.', 'Feet higher.', 'Slower.'),
    ('Superman', 'Face down, arms forward. Lift arms, chest and thighs a few centimetres, hold, lower.', 'Throwing the head back.', 'Arms by your sides.', 'Longer holds.'),
    ('Mobility: cat-cow, world\'s greatest stretch, 90/90 hip switch, couch stretch', 'Cat-cow: on all fours, round and arch the spine slowly. World\'s greatest stretch: long lunge, same-side elbow towards the instep, then rotate that arm to the ceiling. 90/90: sit with both knees bent 90 degrees, rotate the knees to the other side. Couch stretch: back knee on the mat with the shin up a wall, front foot flat, torso upright.', 'Forcing the range; holding the breath.', 'Smaller range.', 'Longer holds.'),
]
