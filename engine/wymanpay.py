# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""BuckMe won't take Wyman's $1,500 ('wymanPay'), shown by storyfixes.py in the Completion tab. Experimental.

WHAT IT IS FOR (GitHub #889, Lx152-G4)
  Wyman asks for $1,500 when a car of his Classic Car Collection is ready. In a stuck save BuckMe doesn't let the player
  pay, so the car is never delivered. Sleeping, waiting and loading the save again don't help.

WHERE IT LIVES
  Two unlock ids per car in the save's unlock lists (activities2.py, THE UNLOCK LISTS), unlock_flow_story000_wyman_<car>
  with _payment_enabled (he has asked) and _payment_paid (the money is there). The states are bits; 2 is unlocked.

WHAT THE SAVES SHOW (28 Dec 2026, 187 saves read)
  Every save has all ten ids. In the 11 saves where he has asked for a car's money that car is paid too, both with 2,
  and in the other 176 both are 0. No save has a car paid that he never asked for, and none is from the stuck moment.

WHAT WAS TESTED (Lx152-G4, PS5 Pro, 1.002.001)
  _paid went from 0 to 2 where _enabled was set, nothing else. After loading, Wyman texted that the money arrived. All
  five cars came this way. BuckMe refused the payment for each of them again, so the fix was needed once per car.

WHAT IT WRITES
  2 on _payment_paid of every car he has asked for that isn't paid. No money moves.

WHEN IT IS OFFERED
  He has asked for at least one car that isn't paid. A save made right after he asked looks the same as a stuck one, so
  the page says to try BuckMe first.
"""
import activities2
import featurelib as fl
import weaponunlocks

KEY = 'wymanPay'
NAME = 'BuckMe won’t take Wyman’s $1,500'
CARS = {'transgressor': 'Transgressor', 'riata_classic': 'Riata Classic', 'mamba_gt': 'Mamba GT', 'kit_car': 'Kit Car', 'deviant': 'Deviant'}
ASKED = {c: fl.joaat('unlock_flow_story000_wyman_%s_payment_enabled' % c) for c in CARS}
PAID = {c: fl.joaat('unlock_flow_story000_wyman_%s_payment_paid' % c) for c in CARS}


def _look(s):
    """(state, the cars he waits for the money of), or None when the save can't be read for it."""
    try:
        found, _ = weaponunlocks._lists(s)
    except (fl.money.SaveError, fl.FeatureError):
        return None
    if any(u not in found for u in (*ASKED.values(), *PAID.values())):
        return 'unknown', []
    asked = [c for c in CARS if found[ASKED[c]][2] & activities2.UNLOCKED]
    owed = [c for c in asked if not found[PAID[c]][2] & activities2.UNLOCKED]
    return ('stuck' if owed else 'clear' if asked else 'not_reached'), owed


def read_fix(s):
    """This entry of storyfixes.read(), or None when the save can't be read for it."""
    got = _look(s)
    if got is None:
        return None
    state, owed = got
    return {'key': KEY, 'name': NAME, 'state': state, 'canFix': state == 'stuck', 'status': 'reported',
            'missing': [CARS[c] for c in owed]}


def apply(b):
    """-> (new bytes, log). No change when everything he asked for is paid ('clear'). 'fix_not_applicable' (detail: the
    state) otherwise; activities2._raise_unlocks checks that nothing but the state tokens changed."""
    got = _look(fl.Save(b))
    if got is None:
        raise fl.FeatureError('layout_changed')
    state, owed = got
    if state == 'clear':
        return b, []
    if state != 'stuck':
        raise fl.FeatureError('fix_not_applicable', detail=state)
    out, _ = activities2._raise_unlocks(b, [PAID[c] for c in owed], {PAID[c]: CARS[c] for c in owed})
    return out, [{'what': 'story_fix', 'fix': KEY, 'label': 'Story fix: ' + NAME, 'name': NAME, 'from': 'stuck', 'to': 'clear',
                  'cars': [CARS[c] for c in owed]}]
