"""S02. A 30-frame reaction close-up on a transparent 1280 × 720 stage."""
from .head import head, _path, _ink


# Zero-based frame, look, brow tension, head dx/dy, tilt, shoulder lift, collar drag, wind.
# The pupils catch first. The head follows and stops before the cloth settles.
_KEYS = (
    (0,  -.36, .07,  0,     0,      .6,    .0,   .0,  -.18),
    (4,  -.32, .08,  0,     0,      .6,    .0,   .0,  -.18),
    (6,   .56, .03,  0,    -.15,    .6,    .0,   .0,  -.15),
    (8,   .79, .01,   .45, -.85,   -.55,   .15,  .0,  -.13),
    (10,  .74, .16,   .65,-1.25,   -.90,   .45,  .12, -.06),
    (12,  .65, .31,   .48, -.77,   -.56,  1.64,  .33,  .02),
    (14,  .61, .38,   .35, -.55,   -.40,  2.12,  .82,  .12),
    (16,  .61, .46,   .48, -.26,   -.30,  1.61, 1.14,  .23),
    (18,  .76, .91,  1.30,  .85,   1.25,   .88, 1.32,  .35),
    (20,  .80, 1.0,  1.65, 1.25,   1.62,  -.16,  .85,  .55),
    (22,  .78, .94,  1.52, 1.12,   1.45,  -.52,  .15,  .60),
    (25,  .76, .91,  1.47, 1.06,   1.37,  -.40, -.18,  .49),
    (28,  .76, .91,  1.47, 1.06,   1.37,  -.30, -.11,  .38),
    (29,  .76, .91,  1.47, 1.06,   1.37,  -.30, -.06,  .35),
)


def _pose(frame):
    frame = max(0, min(29, int(frame)))
    for key in reversed(_KEYS):
        if key[0] <= frame:
            return key[1:]


def _shoulders(lift):
    p, l = _path, _ink
    ink, blue, dark = '#15232e', '#304957', '#223643'
    jade, shadow_jade = '#568d88', '#3a6468'
    silver = '#a3bfaf'
    # An outer robe crosses the chest. Its shallow, broad folds keep the
    # strongest light-dark transitions around the uncovered face.
    art = [
        f'<g transform="translate(0 {-lift:.2f})">',
        p('M-149 66 L-145 43 Q-128 35 -117 26 Q-102 18 -85 15 '
          'L-61 9 -45 1 -30 -6 0 -3 20 10 34 15 66 23 '
          'Q85 29 93 48 L100 66Z', blue, ink, 1.6),
        p('M-143 45 Q-111 21 -92 18 L-59 12 -73 20 -107 32 -119 42Z', '#42616b'),
        p('M-147 60 L-130 48 -109 38 -76 30 -91 42 -120 59Z', dark),
        p('M-90 63 Q-71 46 -62 43 L-49 39 -57 50 -70 61Z', '#3b5864'),
        p('M25 15 Q60 20 77 33 L89 45 72 41 54 32 36 31Z', '#43616a'),
        p('M35 33 Q57 34 79 51 L84 65 69 59 55 46Z', dark),
        l('M-128 39 Q-104 24 -91 22 M64 30 L71.5 34', '#638176', .85),
        # Indigo shoulder piece over the near deltoid.
        p('M-133 47 Q-118 30 -96 21 L-75 15 -63 18 -68 28 -85 35 '
          '-105 53 -115 66 -149 66Z', dark, ink, 1.3),
        p('M-129 45 Q-109 25 -77 17 L-68 18 -73 21 -95 27 -116 42Z', shadow_jade),
        p('M-132 53 Q-114 34 -95 28 L-76 23 -83 29 Q-106 35 -122 53Z', '#344e5a'),
        l('M-110 39 Q-99 32 -90 29 M-126 55 L-117 45', '#527279', .85),
        # The raised rear collar closes the gap between the ponytail and back.
        p('M-70 12 Q-62 8 -53 -3 L-49 -15 -40 -21 -25 -14 '
          '-19 0 -38 17 -60 21Z', '#31535a', ink, 1.45),
        p('M-52 -4 L-47 -15 -40 -18 -33 -15 -41 -8 -45 6 -53 11Z', jade),
        p('M-47 -10 L-44 -15 -40 -17 -37 -16 -41 -13Z', silver),
        # Fold beneath the outer lapel.
        p('M-50 14 L-16 -5 0 -1 27 19 17 34 -2 55 -12 66 -50 66 '
          '-35 39Z', '#263c49', ink, 1.05),
        p('M-23 8 L-17 3 11 23 3 33 -13 22Z', '#3a515a'),
        p('M-23 29 L-11 36 -22 56 -34 66 -42 66Z', '#1c303d'),
        # Far lapel descends toward the left, across the torso.
        p('M2 -3 L12 1 Q18 7 29 12 L49 18 43 25 Q22 36 0 57 L-8 66 '
          '-31 66 -12 39 7 18Z', shadow_jade, ink, 1.5),
        p('M12 4 L28 14 42 18 37 20 22 18 12 12Z', jade),
        p('M34 22 L42 21 Q17 36 -3 57 L-12 66 -16 66 -7 53Z', '#789d92'),
        l('M29 26 Q11 39 -6 58', '#3c5c62', .65),
        '</g>',
    ]
    return art


def _collar(drag):
    p, l = _path, _ink
    ink, blue, teal, pale = '#15232e', '#2b474f', '#5d9087', '#acc5b0'
    art = [
        f'<g transform="translate(0 {-drag:.2f})">',
        # Near collar rolls out below the ear before turning down the chest.
        p('M-54 -4 Q-46 -13 -39 -16 L-34 -10 Q-35 2 -22 12 '
          'L-8 24 -17 39 -34 66 -54 66 -45 42 -41 28 -53 18 -61 13Z',
          '#3e6668', ink, 1.4),
        p('M-48 -8 L-41 -13 -38 -13 -39 -5 Q-40 5 -33 14 '
          'L-24 23 -23 28 -35 22 -45 11Z', '#587d78'),
        p('M-41 -14 Q-35 3 -22 12 L-8 24 -10 27 -27 15 '
          'Q-39 3 -43 -10Z', pale),
        p('M-10 26 L-15 39 -32 66 -39 66 Q-24 40 -18 29Z', blue),
        p('M-52 17 L-44 20 -36 28 -39 35 -43 28Z', '#345458'),
        # Embroidered wind pattern, two tapered strokes assisted by the
        # rough weave of interrupted metal-thread highlights.
        p('M-47 5 Q-48 12 -42 16 L-35 21 Q-31 24 -32 28 Q-29 23 '
          '-33 19 L-39 14 Q-44 10 -43 5 L-41 1 Q-46 2 -47 5Z', teal),
        p('M-42 4 Q-43 10 -37 14 L-32 17 -35 13 Q-39 10 -39 6 L-38 3Z', pale),
        l('M-45 9 Q-45 12 -41 15 M-35 19 L-33 21', '#97b5a6', .7),
        p('M-42 39 Q-34 37 -29 30 L-32 37 -38 43 -42 50 -45 56 '
          '-44 46 -39 40Z', teal),
        # Clasp lies on a second diagonal, outside the eye-line.
        p('M-62 16 Q-52 21 -44 30 L-43 34 -48 35 Q-53 27 -64 22Z',
          '#263c46', ink, 1),
        p('M-55 22 L-51 22 -45 28 -46 31 -50 30 -56 25Z', '#7c8d81', ink, .72),
        l('M-54 23 L-51 23 -47 27', '#c6cbb1', .65),
        '</g>',
    ]
    return art


def shot_closeup(frame):
    """Return S02 actor markup; frame is the zero-based shot index 0–29."""
    aim, resolve, dx, dy, tilt, lift, drag, wind = _pose(frame)
    p, l = _path, _ink
    # Four-and-a-half-times enlargement puts the brow on the upper third,
    # with free space on the right for the anticipated movement.
    a = ['<g transform="translate(537 542) scale(4.48)" stroke-linejoin="round" stroke-linecap="round">']
    a.extend(_shoulders(lift))
    # The root slides by less than the head so the far neck edge preserves
    # attachment while the lower end stays hidden inside the crossed collar.
    a.extend([
        f'<g transform="translate({dx*.51:.2f} {dy*.40:.2f})">',
        p('M-32 -45 Q-31 -27 -37 -16 L-40 -12 Q-41 -2 -32 7 '
          'L-17 20 -10 24 4 14 1 6 2 -8 -2 -21Z', '#d1a589', '#263039', 1.35),
        p('M-31 -39 L-7 -23 2 -11 1 -3 Q-8 1 -17 -1 Q-26 -9 -31 -16Z', '#a5796b'),
        p('M-34 -16 Q-32 -6 -19 4 L-11 13 -9 18 -18 13 -28 5 -36 -4Z', '#b98974'),
        l('M-26 -4 Q-20 1 -16 7 M-3 7 L-4 12', '#966d61', .78),
        '</g>',
    ])
    a.extend(_collar(drag))
    a.append(head('kaze', dx, dy, aim=aim, resolve=resolve, tilt=tilt, wind=wind))
    a.append('</g>')
    return ''.join(a)
