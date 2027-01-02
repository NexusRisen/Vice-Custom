"""Stats tab: the quick buttons that clean a record.

plans(sec_txt) -> {'plans': {button: [row, ...]}, 'law': [[row, [part, ...]], ...]}. A row is [group, row, base, qual, owner,
value, new value, label], ready to be a pick of the Stats tab, so the ordinary stats write and its checks do the rest. Only
rows that would change are listed, for Lucia, Jason and the two together (owners 0 to 2).

ACCURACY:
  weaponaccuracy = hitspeds / rounds * 100
  accuracy of one weapon = hitspeds / shots * 100, at most 100
So 100% means hits equal to rounds. Headshots, misses and the kind of kill aren't in it; the misses go to 0 and the
headshots up to the weapon kills only so that the page reads as one record.

LAW ENFORCEMENT is police + NOOSE + military, so the page lowers it by what the three lose.
"""
import featurelib as fl
import gamelabels
import statnames

J = fl.joaat
KINDS = ('kills', 'incapacitations', 'knockouts', 'killsorknockouts', 'killsknockoutsorincapacitations')
DOWN = KINDS[1:3]
LAW = ('cop', 'swat', 'military')
ALL = None                                        # every qualifier of the base
CRIMES, WANTED_FAILED = 2267119442, 0xecd8759c     # crimes reported; wanted levels that ended in death or arrest
ZERO = {
    'deaths': (('deaths', ALL), ('diedinmission', ALL), ('suicides', ALL)),
    'civilians': (('kills', ('civilian',)),),
    'cops': (('kills', ('cop',)),),
    'noose': (('kills', ('swat',)),),
    'military': (('kills', ('military',)),),
    'animals': (('kills', ('animal', 'wildanimal')),),
    'runover': (('kills', ('runover',)),),
    'busted': (('busted', ALL),),
    'failures': ((WANTED_FAILED, ALL), ('stuntsfailed', ALL), ('raceslost', ALL), ('gameslost', ALL)),
    'down': tuple((k, ('civilian',) + LAW) for k in DOWN),
    'crimes': ((CRIMES, ('totalreported',)), ('reachedwantedlevel', ALL), ('timeinwantedlevel', ALL), ('longesttimeinwantedlevel', ALL)),
    'damage': (('numbercrashes', ALL), ('largeaccidents', ALL), ('vehiclesimpounded', ALL), ('owneddestroyed', ALL),
               ('hitsreceived', ALL), ('damagereceived', ALL), ('selfdamagereceived', ALL), ('numleveldowns', ALL)),
}
# the counts of killed or knocked out together go with the button that clears the kills
TOGETHER = {'civilians': 'civilian', 'cops': 'cop', 'noose': 'swat', 'military': 'military'}
_NAMES = {J(x): x for v in vars(statnames).values() if isinstance(v, (tuple, list, set, frozenset)) for x in v if isinstance(x, str)}
OWNERS = ('', ' (Lucia)', ' (Jason)')


def _h(x):
    return J(x) if isinstance(x, str) else x


def _label(base, qual, owner, owners):
    got = gamelabels.GAME_LABELS.get((base, qual, owners[owner])) or gamelabels.GAME_LABELS.get((base, qual, owners[0]))
    if got:
        text = got[:-8] if got.endswith((' (Lucia)', ' (Jason)')) else got
        return text[:1] + text[1:].lower() + OWNERS[owner]
    return (_NAMES.get(base, '%08x' % base) + (', ' + _NAMES.get(qual, '%08x' % qual) if qual else '')) + OWNERS[owner]


def plans(sec_txt):
    import savedit
    groups, tables = savedit.stat_rows(sec_txt)
    A, Q, O = tables['base'], tables['qual'], tables['owner']
    safe = savedit.money_bases(A)
    at, by_base = {}, {}
    for g, G in groups.items():
        for r in range(len(G['value'])):
            b, q, o = G['base'][r], G['qual'][r], G['owner'][r]
            if o > 2 or G['type'] == 'bool' or not isinstance(G['value'][r], (int, float)) or savedit.is_protected(g, b, safe):
                continue
            at[(A[b], Q[q], o)] = (g, r)
            by_base.setdefault(A[b], []).append((Q[q], o))

    def val(b, q, o):
        x = at.get((_h(b), _h(q), o))
        return None if x is None else groups[x[0]]['value'][x[1]]

    def row(b, q, o, new):
        g, r = at[(b, q, o)]
        G = groups[g]
        return [g, r, G['base'][r], G['qual'][r], o, G['value'][r], new, _label(b, q, o, O)]

    def zeros(wanted):
        out, seen = [], set()
        for base, quals in wanted:
            b = _h(base)
            for q, o in by_base.get(b, ()):
                if (quals is ALL or q in {J(x) for x in quals}) and (b, q, o) not in seen and val(b, q, o):
                    seen.add((b, q, o))
                    out.append(row(b, q, o, 0))
        return out

    out = {k: zeros(w + tuple((x, (TOGETHER[k],)) for x in KINDS[3:] if k in TOGETHER)) for k, w in ZERO.items()}
    got = {}
    for k in ZERO:
        for x in out[k]:
            got[(x[0], x[1])] = x
    out['clean'] = list(got.values())
    out['accuracy'] = _accuracy(val, row, at, by_base)

    law = []
    for k in KINDS:
        for o in range(3):
            if val(k, 'law', o):
                law.append([row(J(k), J('law'), o, 0), ['%s:%d' % at[(J(k), J(p), o)] for p in LAW if (J(k), J(p), o) in at]])
    return {'plans': out, 'law': law}


def _accuracy(val, row, at, by_base):
    """Hits equal to the rounds fired, for each of them, together and per weapon; [] when the save has no shot counted."""
    new = {}

    def put(b, q, o, v):
        if (_h(b), _h(q), o) in at and val(b, q, o) != v:
            new[(_h(b), _h(q), o)] = v
    sums = {'hitspeds': 0, 'headshots': 0}
    rounds = {}
    for o in (1, 2):
        acc, hits, shots = val('weaponaccuracy', 0, o), val('hitspeds', 0, o), val('shots', 0, o)
        if acc is None or hits is None or not shots:
            return []
        rounds[o] = max(hits, round(hits / acc * 100)) if acc and hits else shots
        head = max(val('headshots', 0, o) or 0, val('kills', 'armed', o) or 0)
        for b, v in (('hitspeds', rounds[o]), ('hitspedsvehicles', rounds[o]), ('misses', 0), ('weaponaccuracy', 100.0), ('headshots', head)):
            put(b, 0, o, v)
        sums['hitspeds'] += rounds[o]
        sums['headshots'] += head
    for b, v in (('hitspeds', sums['hitspeds']), ('hitspedsvehicles', sums['hitspeds']), ('misses', 0), ('weaponaccuracy', 100.0),
                 ('headshots', sums['headshots'])):
        put(b, 0, 0, v)
    for q, o in by_base.get(J('shots'), ()):
        name, shots = _NAMES.get(q, ''), val('shots', q, o)
        if o or not q or not shots or not name.startswith(('weaponspec_', 'vehicle_weaponspec', 'group_', 'ammo_', 'weaponslot_')):
            continue
        hits = val('hitspeds', q, 0)
        if hits is not None and hits < shots:
            put('hitspeds', q, 0, shots)
        if hits is not None and val('accuracy', q, 0) is not None:
            put('accuracy', q, 0, 100.0)
    return [row(b, q, o, v) for (b, q, o), v in new.items()]
