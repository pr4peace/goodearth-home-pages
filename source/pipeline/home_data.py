"""What a home's own files must say, and the defaults for homes written before those keys existed.

Used by extract_shell.py, build_shell.py and design_check.py (plain Python, no Blender imports).

A trace.json with "schema": 2 (every home started from kit/templates/home-blank/) states these itself:
  default_view        which opening the first check render looks through, and the name used in its file names
  floor_above         whether another floor sits directly above (outside views repeat this floor's walls one storey up)
  opening_types       the door and window types of this home's own schedule
  check_wall_layers   the DXF layers whose lines the design check expects a modelled wall edge on
  rooms.<name>.kind   room, toilet or outdoor
  rooms.<name>.level  finished floor level against the rooms, metres
  railing             none, one or several, each with its own path and, if it has one, its planting bed
A missing key stops the run with a message that names the key.

G-304's trace.json was written on 17 Dec 2026, before these keys. It has no "schema", so legacy_defaults() fills
in what the scripts used to assume for it. Once homes/g-304/trace.json carries the keys, delete legacy_defaults().
"""

SCHEMA = 2
BLANKS = 'kit/templates/home-blank/'


def fail(msg):
    raise SystemExit('STOPPED: ' + msg)


def need(d, key, where, hint=''):
    """d[key], or stop with a message naming the key and the file it belongs in."""
    if not isinstance(d, dict) or key not in d:
        fail(f"{where} has no '{key}'." + (' ' + hint if hint else '') + f" See {BLANKS} for what each key means.")
    return d[key]


# Opening types of Cadence, from the G-204 working drawing and elevations DW-02 (kit/RULES.md section 3). Widths in metres.
# Each panel: kind, width, hinge side. w = window shutter (grill fixed to the frame), d = door leaf (bars on the leaf),
# k = kitchen door leaf (bars over a solid lower panel), v = ventilator, '|' = mullion. A fourth value is the sill of a part that starts above the floor.
G204_OPENING_TYPES = {
    'W5':  {'panels': [('w', .63, 'a'), ('w', .63, 'b'), '|', ('w', .63, 'b')]},                       # pair of 134 on the left seen from inside, single on the right
    'W2a': {'panels': [('w', .555, 'a'), ('w', .555, 'b')]},
    'FD3': {'panels': [('w', .57, 'a'), '|', ('d', .555, 'a'), ('d', .555, 'b'), '|', ('w', .57, 'b')], 'mid': True},
    'DW1': {'panels': [('k', .71, 'a'), '|', ('w', .51, 'b', 1.05)]},
    'BW3': {'panels': [('w', .55, 'a'), '|', ('w', .55, 'a'), ('w', .55, 'b')]},                       # three shutters; post at one third, as on the DW-02 plan
    'BW7': {'panels': [('w', .505, 'a'), ('w', .505, 'b')]},
    'W1':  {'panels': [('w', .51, 'a')]}, 'W': {'panels': [('w', .46, 'a')]},
    'V3':  {'panels': [('v', .46, 'a')]}, 'V3a': {'panels': [('v', .51, 'a')]},                         # top-hung frosted ventilators, no grill drawn
}
G304_CHECK_WALL_LAYERS = ['Wall plan$1$Wall', '0', 'wall']

ROOM_KINDS = ('room', 'toilet', 'outdoor')
SCENE_KEYS = ('schema', 'default_view', 'floor_above', 'opening_types', 'placeholders')     # copied from trace.json into shell.json as they are


def is_legacy(d):
    return d.get('schema', 1) < SCHEMA


def railings(d):
    """The railing entry of a trace or shell as a list: it may be absent, one dict or a list."""
    r = d.get('railing')
    return [] if not r else [r] if isinstance(r, dict) else list(r)


def legacy_defaults(S, P):
    """Fill a shell.json made from a trace without "schema" (G-304) with what build_shell.py used to hard-code.
    P is build_shell's PLACEHOLDERS. Changes S in place and returns it."""
    if not is_legacy(S): return S
    S['default_view'] = {'opening': 'living_w5', 'name': 'living'}
    S['floor_above'] = True
    S['opening_types'] = G204_OPENING_TYPES
    fixed = {'terrace': P['terrace_finish_level'], 'verandah': P['verandah_finish_level']}
    for name, r in S['rooms'].items():
        r['kind'] = 'toilet' if r['floor'] == 'toilet_granite' else 'room' if r['floor'] == 'kota' else 'outdoor'
        r['level'] = fixed.get(name, r.get('level', P['toilet_drop'] if r['floor'] == 'toilet_granite' else 0.0))
        r['furniture_level'] = fixed.get(name, 0.0)      # as it was: loose furniture in a toilet stood at 0.0, not on the lowered floor
    for rl in railings(S):
        rl.setdefault('planting_bed', {'room': 'terrace', 'tree': 'plumeria'})
    return S


def check_scene(S, where='shell.json'):
    """Stop with the missing key's name if a schema-2 shell lacks what build_shell.py needs."""
    hint = 'It is set in trace.json and copied by extract_shell.py.'
    dv = need(S, 'default_view', where, hint); need(dv, 'opening', where + ' default_view'); need(dv, 'name', where + ' default_view')
    ids = [o['id'] for o in S['openings']]
    if dv['opening'] not in ids: fail(f"{where} default_view.opening is '{dv['opening']}', which is not an opening of this home. Openings: {', '.join(ids)}.")
    need(S, 'floor_above', where, hint); need(S, 'opening_types', where, hint + " Take the types from this home's own door and window schedule.")
    for name, r in S['rooms'].items():
        k = need(r, 'kind', f"{where} rooms.{name}", 'One of: ' + ', '.join(ROOM_KINDS) + '.')
        if k not in ROOM_KINDS: fail(f"{where} rooms.{name}.kind is '{k}'; it must be one of: {', '.join(ROOM_KINDS)}.")
    for i, rl in enumerate(railings(S)):
        bed = rl.get('planting_bed')
        if bed and need(bed, 'room', f"{where} railing[{i}].planting_bed") not in S['rooms']:
            fail(f"{where} railing[{i}].planting_bed.room is '{bed['room']}', which is not a room of this home. Rooms: {', '.join(S['rooms'])}.")
    return S
