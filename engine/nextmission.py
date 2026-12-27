# Based on Save Garage PR #837 (@Dimos11) - GNU GPL v3; see LICENSE.
"""One experimental Chapter 5 transition, Protective Custody -> The End of the Road.

The first outcome was traced on a PC save. These are the affected story records
for that path, not a full world state. Other outcomes, partial steps and unknown
layouts must fail closed.
"""
import json

import featurelib as fl
import missions
import socialposts
import storyfixes as flow
import tasks

KEY = 'nextMission'
NAME = 'Protective Custody -> The End of the Road (option 1)'
CURRENT, NEXT = 0x7acf21d1, 0x9fd04b65
TARGET, OTHER = 0x79791cd0, 0x35697ad2
DISCOVERY = 0x940e954d
TOKEN = 0x8de80995
# Active commands consumed or cancelled by the first result.
REMOVE = {0x94173328, 0x941a87d1, 0xf729f426, 0xff246b55, 0x0ddad7c9,
          0x1051abd4, 0x3e94b96d, 0x502c68d8, 0x700d37dd}
START = {0xe912df0b, TARGET}
# Cancelled commands do not all enter the finished list.
FINISH = {0x94173328, 0x941a87d1, 0x9479376b, 0xbc9acc39, 0xc4dfede8,
          0xce4f16d7, 0xff246b55, 0x04fdbe3a, 0x05c24190, 0x0ddad7c9,
          0x3b39e32c, 0x502c68d8, 0x58a1f518, 0x59e7b22c, 0x700d37dd, 0x74db7856}


def require(ok):
    if not ok:
        raise fl.FeatureError('layout_changed')


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode()


def ref(value):
    return {'$data': '0x%08x' % value}


def plan(s):
    # Only rewrite compact sections that can be round-tripped exactly.
    blocks = {}
    for key in (flow.SEC, tasks.SEC_COMPLETION, socialposts.SEC_TAGS, DISCOVERY):
        raw = s.text(key)
        blocks[key] = json.loads(raw)
        require(encode(blocks[key]) == raw)
    f = blocks[flow.SEC][flow.SCRIPT][fl.key(flow.SEC)][flow.INNER][flow.K_FLOW]
    header = f[flow.K_STATE]
    require(header['$0x53149a19'] == 4099 and header[flow.K_ID] == 0x5b5eeffe)
    require(socialposts.chapter(s) == (5, 4))
    require(missions.read(s.orig)['upNext'] == 'bil_preci')
    _, _, cmds, nodes = flow._lists(s.text(flow.SEC))
    require(flow._sorted_unique([c[0] for c in cmds]) and flow._sorted_unique([n[0] for n in nodes]))
    active = {i & fl.M32: (count, mask) for i, count, mask, *_ in cmds}
    finished = {i & fl.M32 for i, _ in nodes}
    require(all(active.get(i) == (1, 0) for i in REMOVE))
    require(not (START | FINISH | {OTHER}).intersection(active.keys() - REMOVE))
    require(not (START | FINISH | REMOVE | {OTHER}).intersection(finished))
    require(not finished.intersection(active))
    f[flow.K_CMDS] = [c for c in f[flow.K_CMDS] if c[flow.K_ID] & fl.M32 not in REMOVE]
    f[flow.K_CMDS].extend({flow.K_ID: flow._s32(i), flow.K_ACT: 1, flow.K_TRIG: 0} for i in START)
    f[flow.K_NODES].extend({flow.K_ID: flow._s32(i)} for i in FINISH)
    for key in (flow.K_CMDS, flow.K_NODES):
        f[key].sort(key=lambda row: row[flow.K_ID])

    records = tasks.records(s)
    require(flow._sorted_unique([flow._s32(i) for i, _ in records]))
    require(not any(missions.RECORDS.get(i) in ('bil_preci', 'bil_pent') for i, _ in records))
    rows = blocks[tasks.SEC_COMPLETION][flow.SCRIPT][fl.key(tasks.SEC_COMPLETION)][flow.INNER][tasks.K_RECORDS]
    rows.append({tasks.K_ID: ref(CURRENT), tasks.K_TYPE: 1})
    rows.sort(key=lambda row: flow._s32(int(row[tasks.K_ID]['$data'], 16)))

    tags = blocks[socialposts.SEC_TAGS][fl.CODE][fl.key(socialposts.SEC_TAGS)]['$0x87fcfc4b']
    def token(row):
        return int(row['$0x964561c1']['$data'], 16)
    require(all(token(row) != TOKEN for row in tags))
    tags.append({'$0x964561c1': ref(TOKEN), '$0xc4a17a2d': 0, '$0x75ccd129': 0})
    tags.sort(key=lambda row: token(row) & 511)

    disc = blocks[DISCOVERY][fl.CODE][fl.key(DISCOVERY)]
    entries, order = disc['$0xe7c7e525'], disc['$0x84a65919']
    current = [r for r in entries if r['$0xacec22be'] == ref(CURRENT)]
    require(len(current) == 1 and current[0]['$0x56df0684'] == 0x100)
    require(order.count(ref(CURRENT)) == 1 and ref(NEXT) not in order)
    require(all(r['$0xacec22be'] != ref(NEXT) for r in entries))
    current[0]['$0x56df0684'] |= 0x80
    entries.append({'$0xacec22be': ref(NEXT), '$0x56df0684': 0x140})
    order.remove(ref(CURRENT))
    order.append(ref(NEXT))

    stats = fl.Stats(s.text(fl.STATS))
    require(stats.value(0x88b7a27f, owner=CURRENT) == 0)
    require(stats.set(0x88b7a27f, 0, 1, NAME, owner=CURRENT))
    require(stats.set(0x702d5a0c, 0, CURRENT, NAME))
    story = stats.value(0xd3526971, 0xae6e9c22)
    total = stats.value(0xd3526971)
    count = sum(kind in (1, 3) for _, kind in records)
    require(abs(story - tasks.percent_for(count)) < 0.001)
    new = tasks.percent_for(count + 1)
    require(0 <= total <= 100 and new > story)
    stats.set(0xd3526971, 0xae6e9c22, new, NAME)
    stats.set(0xd3526971, 0, min(100, total + (new - story) / 2), NAME)
    edits = {key: encode(value) for key, value in blocks.items()}
    edits[fl.STATS] = stats.apply()[0]
    return edits


def checked_plan(s):
    try:
        if not any(i == flow._s32(0xf729f426) for i, *_ in flow._lists(s.text(flow.SEC))[2]):
            return None
        return plan(s)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, fl.FeatureError, fl.money.SaveError):
        return None


def preview(s):
    if checked_plan(s) is None:
        return None
    return dict(key=KEY, name=NAME, state='available', canFix=True, status='experimental')


def apply(data):
    s = fl.Save(data)
    edits = checked_plan(s)
    if edits is None:
        raise fl.FeatureError('layout_changed')
    for section, text in edits.items():
        s.set_text(section, text)
    out = s.build()
    after = fl.Save(out)
    _, _, cmds, nodes = flow._lists(after.text(flow.SEC))
    active = {i & fl.M32 for i, *_ in cmds}
    finished = {i & fl.M32 for i, _ in nodes}
    if (after.secs != s.secs or [e[0] for e in after.ents] != [e[0] for e in s.ents]
            or not START <= active or active & REMOVE or not FINISH <= finished or TARGET in finished
            or (CURRENT, 1) not in tasks.records(after) or missions.read(out)['upNext'] != 'bil_pent'):
        raise fl.FeatureError('verify_failed')
    return out, [dict(kind='storyFix', fix=KEY, label=NAME, name=NAME)]
