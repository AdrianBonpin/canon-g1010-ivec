#!/usr/bin/env python3
"""Generate a canon-ivec model profile for the Canon PIXMA G1010 series.

Source of truth: Canon's own G1000-series PPD
(CanonIJG1000series.ppd -- *PageSize / *ImageableArea / *CNIJMediaType),
which is the same print engine as the G1010.

Printable pixel dimensions are derived exactly the way canon-ivec derives them
for its other models:  px = points * 600 / 72.
Borderless sizes are the sheet plus the G-series overprint measured from
canon-ivec's G3010 profile (+132 px wide, +165 px tall).
"""
import json, sys

RES = 600
BL_EXTRA = (132, 165)            # borderless overprint, from G3010 profile
OVERHANG = [200, 280, 500, 280]  # device constant, identical across G-series sizes

# Canon PPD page key -> (canon-ivec name, PWG 5101.1 name)
# Anything not listed falls back to custom_canon_WxHmm.
PWG = {
    'Letter':  ('Letter', 'na_letter_8.5x11in'),
    'Legal':   ('legal',  'na_legal_8.5x14in'),
    'A4':      ('A4',     'iso_a4_210x297mm'),
    'A5':      ('A5',     'iso_a5_148x210mm'),
    'B5':      ('B5',     'jis_b5_182x257mm'),
    '4x6':     ('4x6',    'na_index-4x6_4x6in'),
    '5x7':     ('5x7in',  'na_5x7_5x7in'),
    '8x10':    ('8x10',   'custom_canon_203x254mm'),
    '89x127mm': ('l',     'custom_canon_89x127mm'),
    '127x127mm': ('square127', 'custom_canon_127x127mm'),
    'Postcard': ('Postcard', 'jpn_hagaki_100x148mm'),
    'DoublePostcard': ('doublepostcard', 'jpn_hagaki_200x148mm'),
    'Env10':   ('envelop10p', 'na_number-10_4.125x9.5in'),
    'EnvDL':   ('envelopdlp', 'iso_dl_110x220mm'),
}

# Canon *CNIJMediaType code -> canon-ivec media entry.
# 'stationery' and 'photographic' are protocol-generic;
# custom-media-type-canon-N is the G-series family numbering (identical on
# G3010 and G3020), reused here and flagged unverified in the README.
MEDIA = [
    (0,  'plain',       'Plain Paper',                'stationery'),
    (50, 'glossygold',  'Photo Paper Plus Glossy II', 'custom-media-type-canon-3'),
    (63, 'luster',      'Photo Paper Pro Luster',     'custom-media-type-canon-17'),
    (42, 'semigloss',   'Photo Paper Plus Semi-gloss','custom-media-type-canon-6'),
    (68, 'glossypaper', 'Glossy Photo Paper',         'custom-media-type-canon-14'),
    (28, 'matte',       'Matte Photo Paper',          'custom-media-type-canon-15'),
    (36, 'photopaper',  'Other Photo Paper',          'photographic'),
    (8,  'envelope',    'Envelope',                   'custom-media-type-canon-18'),
    (27, 'ijpostcard',  'Ink Jet Hagaki',             'custom-media-type-canon-11'),
    (7,  'postcard',    'Hagaki',                     'custom-media-type-canon-12'),
    (16, 'highres',     'High Resolution Paper',      'custom-media-type-canon-9'),
]


def pwg_for(key, w, h):
    if key in PWG:
        return PWG[key][1]
    return 'custom_canon_%dx%dmm' % (round(w / 72 * 25.4), round(h / 72 * 25.4))


def build(tables, device_id):
    sizes = []
    for key, s in tables['sizes'].items():
        base = key.split('.')[0]
        borderless = key.endswith('.FullBleed')
        if borderless and base not in tables['sizes']:
            continue
        name, pwg = PWG.get(base, (None, None))
        if name is None:
            name = base.lower().replace('-', '')
            pwg = pwg_for(base, s['w'], s['h'])
        if borderless:
            entry_name = name + '.bl'
            px = [round(s['w'] * RES / 72) + BL_EXTRA[0],
                  round(s['h'] * RES / 72) + BL_EXTRA[1]]
        else:
            entry_name = name
            px = s['print']
        text = s['label'] if not borderless else s['label']
        e = {'name': entry_name, 'text': text, 'w': s['w'], 'h': s['h'],
             'ia': s['ia'], 'print': px, 'pwg': pwg}
        if borderless:
            e['overhang'] = OVERHANG
        sizes.append(e)

    media = [{'name': n, 'text': t, 'ivec': v} for _, n, t, v in MEDIA]
    return {
        'id': 'canong1010',
        'model': 'G1010 series',
        'nickname': 'Canon G1010 series',
        'device_id': device_id,
        'protocol': 2,
        'datetime': True,
        'mono_only': False,
        'default_gray': False,
        'color': True,
        'duplex': False,
        'optimization': False,
        'resolution': RES,
        'default_size': 'A4',
        'default_media': 'plain',
        'quality': {'levels': ['auto', 'best', 'normal', 'fast_draft'],
                    'draft_res': 300, 'draft_media': ['stationery']},
        'maint_style': 'ivec',
        # Verified on hardware: this printer needs neither datetime nor
        # host_environment in maintenance jobs.
        'maint_datetime': False,
        'maint_hostenv': False,
        'maint': {
            'Cleaning': {'regular': ['all', 'group1', 'group2'],
                         'deep': ['all', 'group1', 'group2'],
                         'choke': ['all', 'group1', 'group2']},
            'RollerCleaning': {'roller': [], 'platen': []},
            'TestPrint': {'nozzle_check': [],
                          'half_auto_registration': [],
                          'manual_registration': [],
                          'regi_check': []},
        },
        'sizes': sizes,
        'media': media,
    }


if __name__ == '__main__':
    tables = json.load(open(sys.argv[1]))
    device_id = sys.argv[2]
    model = build(tables, device_id)
    json.dump(model, open(sys.argv[3], 'w'), indent=1)
    print('sizes: %d   media: %d' % (len(model['sizes']), len(model['media'])))
    for s in model['sizes']:
        print('  %-18s %-10s print=%s' % (s['name'], s['pwg'], s['print']))
