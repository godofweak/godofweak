"""Self-contained, procedurally dressed SVG for the Solar Profile village."""

import re
from datetime import datetime
from random import Random
from textwrap import wrap
from unicodedata import east_asian_width
from xml.sax.saxutils import escape

from .village_routine import IST, activity_at
from .village_street import bus_stop, commute, road, streetlights, traffic


# Foot anchor and readable silhouette for each student activity.
PLAYER_ACTIVITIES = {
    'reading': ((317, 188), '<path fill="#614759" d="M4 -11H12V-9H18V-12H21V-4H13V-2H4Z"/>'
                '<path fill="#ffe1a0" d="M5 -10H11V-4H5ZM13 -8H19V-10H20V-5H13Z"/>'),
    'tv': ((389, 252), '<path fill="#3d4054" d="M14 -18H33V-6H25V-3H31V-1H15V-3H21V-6H14Z"/>'
           '<path fill="#79adb4" d="M16 -16H31V-8H16Z"/><path fill="#d1d9ae" d="M17 -15H23V-13H17Z"/>'),
    'coding': ((389, 253), '<path fill="#484456" d="M13 -16H26V-6H28V-3H8V-6H13Z"/>'
               '<path fill="#7cb9af" d="M15 -14H24V-8H15Z"/><path fill="#d5e2a1" d="M16 -13H22V-12H16ZM17 -11H23V-10H17Z"/>'),
    'gaming': ((390, 253), '<path fill="#454459" d="M7 -12H21V-10H24V-4H20V-6H11V-4H6V-10H7Z"/>'
                '<path fill="#eee7b8" d="M9 -10H11V-8H13V-7H11V-5H9V-7H7V-8H9Z"/><path fill="#e38c80" d="M18 -10H21V-7H18Z"/>'),
    'studying': ((388, 253), '<path fill="#6c5270" d="M7 -10H23V-3H7Z M19 -18H22V-10H19Z"/>'
                  '<path fill="#ffdfa1" d="M8 -9H21V-7H8ZM15 -19H24V-16H15Z"/><path fill="#8ec0ad" d="M8 -6H22V-4H8Z"/>'),
    'eating': ((388, 252), '<path fill="#855555" d="M7 -5H31V0H28V5H25V0H12V5H9V0H7Z"/>'
                '<path fill="#d49058" d="M9 -10H18V-7H9Z"/><path fill="#ffe6ad" d="M7 -8H21V-6H18V-4H10V-6H7Z M25 -11H29V-5H25Z"/>'),
    'homework': ((391, 254), '<path fill="#fff0bb" d="M6 -8H25V-3H6Z"/>'
                  '<path fill="#88738b" d="M15 -8H17V-3H15ZM8 -7H13V-6H8ZM19 -5H23V-4H19Z"/>'
                  '<path fill="#e4a663" d="M12 -13H14V-10H13V-8H11V-11H12Z"/>'),
    'walking': ((461, 289), '<path fill="#574555" d="M-10 -11H-5V-2H-10Z M-3 -1H1V2H-8V1H-3Z M3 -1H5V0H10V3H3Z"/>'
                 '<path fill="#e2ae73" d="M-9 -9H-7V-7H-9Z"/>'),
    'electronics': ((391, 253), '<path fill="#497463" d="M8 -7H26V-2H8Z"/>'
                     '<path fill="#f0cb82" d="M10 -6H13V-5H10ZM18 -6H23V-5H18ZM10 -4H17V-3H10Z"/>'
                     '<path fill="#3b475a" d="M14 -12H18V-5H14Z M21 -9H25V-6H21Z"/><path fill="#e5816b" d="M22 -10H24V-8H22Z"/>'),
}
XML_CONTROL = re.compile(r'[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')
PHASE_HOURS = {'dawn': 5, 'day': 7, 'dusk': 17, 'night': 19}
# Sky, horizon, far ridge, near ridge, ridge highlights, grass, grass shadow,
# leaf light/middle/shadow, trail, water, water light and the celestial body.
PALETTES = {
    'dawn': ('#a199bd', '#edb796', '#897a9e', '#626487', '#d7a3a0', '#7da27d', '#52796b',
             '#a0bf7d', '#4f8d71', '#355e61', '#cca681', '#6596a2', '#b5cabc', '#ffe0a9'),
    'day': ('#7cc5d3', '#c4e6cb', '#74a8ab', '#527d83', '#b4d4c0', '#83b96e', '#599555',
            '#a7cb68', '#5a9b56', '#365f53', '#d7bc8e', '#58a4a7', '#a6d7c2', '#ffe5a0'),
    'dusk': ('#8275a7', '#eda080', '#946a87', '#615678', '#cf8790', '#82895c', '#52674c',
             '#b0a56b', '#687d55', '#3c5550', '#c69777', '#727da1', '#c9a7a2', '#ffd293'),
    'night': ('#232f53', '#4c5871', '#424e6d', '#303e58', '#68758d', '#4d6860', '#3b554e',
              '#718963', '#486e5d', '#30484b', '#897969', '#3c647a', '#779ca4', '#f4e6bd'),
}
MOTION_STYLE = '''
    .still { display: none }
    @media (prefers-reduced-motion: reduce) {
      .moving { display: none }
      .still { display: inline }
    }
'''
# Open-Meteo's WMO interpretation codes, grouped by the scene effect.
WEATHER_CODES = {
    code: effect for effect, codes in (
        ('cloud', (1, 2, 3)), ('fog', (45, 48)),
        ('rain', (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82)),
        ('snow', (71, 73, 75, 77, 85, 86)), ('storm', (95, 96, 97, 99)),
    ) for code in codes
}


def _phase_at(world, hour):
    overrides = world.get('phase_hours')
    if not isinstance(overrides, dict):
        overrides = {}
    starts = {}
    for phase, default in PHASE_HOURS.items():
        start = _hour(overrides.get(phase, world.get(f'{phase}_hour')))
        starts[default if start is None or start == 24 else start] = phase
    return _at_hour(starts, hour)


def _label(value, limit):
    clean = _clean_text(value)
    if len(clean) > limit:
        clean = clean[:limit - 1].rstrip() + '…'
    return escape(clean, {'"': '&quot;', "'": '&apos;'})


def _clean_text(value):
    return ' '.join(XML_CONTROL.sub('', str(value)).split())


def _hour(value):
    if isinstance(value, (int, str)) and not isinstance(value, bool):
        token = str(value).strip()
        if len(token) in (1, 2) and token.isascii() and token.isdecimal():
            hour = int(token)
            if 0 <= hour <= 24:
                return hour
    return None


def _is_meal(world, hour):
    hours = world.get('meal_hours')
    if not isinstance(hours, (list, tuple)):
        hours = (7, 13, 20)
    return any(_hour(value) == hour for value in hours)


def _at_hour(schedule, hour):
    start = max((value for value in schedule if value <= hour), default=max(schedule))
    return schedule[start]


def _sleeping_player():
    return '''<g id="player-sleep" transform="translate(469 181)">
          <path fill="#55385a" d="M-2 -10H36V7H-2Z"/>
          <path fill="#ffdb9a" d="M1 -8H11V2H1Z"/>
          <path fill="#593b51" d="M3 -8H11V-5H3Z"/>
          <path fill="#519992" d="M11 -8H34V4H11Z"/>
          <path fill="#99d3af" d="M13 -7H34V-4H13Z"/>
          <path fill="#55385a" d="M6 -4H8V-3H6Z"/>
          <path fill="#fff4c9" d="M20 -18H26V-16H24V-14H21V-13H26V-11H19V-14H21V-16H20Z"/>
        </g>'''


def _player_sprite(prop, *, seated=False):
    legs = 'M-7 -10H6V-4H10V1H6V4H2V0H-7Z' if seated else 'M-7 -10H7V0H3V3H-2V0H-7Z'
    pose = ' transform="translate(0 2)"' if seated else ''
    return f'''<g{pose}>
      <path fill="#263347" d="{legs}"/>
      <path fill="#ffc68e" d="M-5 -20H5V-10H-5Z"/>
      <path fill="#e26955" d="M-6 -22H5V-20H8V-17H-8V-20H-6Z"/>
      <path fill="#efad65" d="M-5 -9H5V-2H-5Z"/>
      <path fill="#382b40" d="M3 -16H5V-14H3Z"/>
      {prop}
    </g>'''


def _awake_player(activity):
    (x, y), prop = PLAYER_ACTIVITIES[activity]
    prop = f'<g id="player-{activity}">{prop}</g>'
    sprite = _player_sprite(prop, seated=activity != 'walking')
    if activity == 'walking':
        sprite = f'''<defs><g id="student-walk-pose">{sprite}</g></defs>
          <use class="still" xlink:href="#student-walk-pose"/>
          <g class="moving">
            <animateTransform attributeName="transform" type="translate" values="0 0;53 0;101 0;53 0;0 0"
              dur="12s" repeatCount="indefinite"/>
            <use xlink:href="#student-walk-pose">
              <animateTransform attributeName="transform" type="scale" calcMode="discrete" values="1 1;-1 1;1 1"
                keyTimes="0;.5;1" dur="12s" repeatCount="indefinite"/>
            </use>
          </g>'''
    return f'<g id="player-awake" transform="translate({x} {y})">{sprite}</g>'


def _sky(phase, palette):
    sky, horizon, far, near, ridge, *_, celestial = palette
    sun_x = {'dawn': 192, 'day': 238, 'dusk': 746, 'night': 709}[phase]
    sun_y = 102 if phase in ('dawn', 'dusk') else 82
    stars = ''
    if phase == 'night':
        stars = ''.join(f'<rect x="{x}" y="{y}" width="{size}" height="{size}"/>'
                        for x, y, size in [(45, 72, 2), (84, 92, 3), (169, 72, 2), (224, 103, 2),
                                           (336, 68, 3), (419, 83, 2), (498, 71, 2), (602, 92, 3),
                                           (767, 101, 2), (826, 73, 2), (898, 92, 3), (941, 68, 2)])
    moon_cut = f'<path fill="{sky}" d="M0 -16H16V0H8V-4H0Z"/>' if phase == 'night' else ''
    return f'''<rect id="sky" x="0" y="48" width="960" height="143" fill="{sky}"/>
      <path fill="{horizon}" d="M0 114H141V106H322V112H498V108H660V114H960V191H0Z"/>
      <g fill="{celestial}">{stars}
        <g transform="translate({sun_x} {sun_y})">
          <path d="M-8 -16H8V-12H12V-8H16V8H12V12H8V16H-8V12H-12V8H-16V-8H-12V-12H-8Z"/>
          {moon_cut}
        </g>
      </g>
      <g id="mountains">
        <path fill="{far}" d="M0 141H24V131H40V119H57V110H70V100H89V107H105V120H122V128H137V139H157V147H185V139H212V129H230V116H252V107H267V99H293V109H308V120H331V136H348V143H376V151H404V143H422V133H447V123H464V115H491V121H509V133H532V141H564V132H580V121H599V109H613V99H633V89H659V98H678V108H695V120H713V133H737V141H777V132H792V123H809V110H823V103H844V95H866V102H883V113H902V123H925V133H944V143H960V188H0Z"/>
        <path fill="{ridge}" d="M57 110H70V100H89V107H105V120H91V115H81V111H73V115H57ZM230 116H252V107H267V99H293V109H308V120H290V113H275V117H262V113H250V122H230ZM580 121H599V109H613V99H633V89H659V98H678V108H695V120H679V114H665V106H649V102H635V111H615V119H602V125H580ZM809 110H823V103H844V95H866V102H883V113H864V109H849V113H833V117H809Z"/>
        <path fill="{near}" d="M0 151H34V143H59V132H79V125H99V133H122V144H150V151H181V162H228V156H256V145H281V139H298V130H323V123H349V130H366V138H390V149H415V159H449V168H505V161H533V149H559V143H586V150H620V163H658V153H678V144H699V135H715V124H740V131H758V140H782V153H811V163H848V154H875V146H893V135H922V129H940V139H960V196H0Z"/>
        <path fill="{far}" d="M47 150H76V140H103V147H127V153H96V159H62V165H31V162H47ZM276 151H300V142H320V133H345V139H365V147H344V143H324V150H310V157H286V162H264V158H276ZM680 149H700V143H716V131H736V137H753V144H733V141H720V149H707V156H680ZM868 155H893V145H916V138H939V144H916V150H895V158H868Z"/>
      </g>'''


def _ground(palette, seed):
    grass, shade, leaf, _, _, trail = palette[5:11]
    rng = Random(seed if isinstance(seed, (str, int)) else 0)
    # Only place speckles in strips that do not intersect the built scene.
    marks = []
    for x0, x1, y0, y1, count in [(0, 960, 180, 197, 48), (0, 960, 334, 353, 72),
                                   (247, 340, 213, 271, 18), (545, 677, 211, 285, 21)]:
        for _ in range(count):
            x, y = rng.randrange(x0, x1, 2), rng.randrange(y0, y1, 2)
            color = rng.choice((shade, leaf, shade))
            width = rng.choice((2, 4, 6, 10))
            marks.append(f'<path fill="{color}" d="M{x} {y}h{width}v2h-{width}z"/>')
    return f'''<path fill="{grass}" d="M0 174H82V169H188V177H299V173H414V179H522V173H646V169H754V177H870V171H960V356H0Z"/>
      <path fill="{shade}" d="M0 174H82V169H188V177H299V173H414V179H522V173H646V169H754V177H870V171H960V178H890V184H754V181H646V178H576V184H410V182H299V184H188V178H82V181H0Z"/>
      <path fill="{shade}" opacity=".36" d="M0 215H81V226H210V212H308V229H257V246H177V264H67V272H0ZM519 200H641V191H802V204H960V220H854V211H680V221H624V233H521ZM0 342H178V336H264V342H397V350H526V356H0ZM609 346H734V339H814V345H960V356H609Z"/>
      <g id="meadow-details" opacity=".72">{''.join(marks)}</g>
      <g id="footpaths" fill="{trail}">
        <path d="M146 267H159V274H183V282H212V290H250V306H223V300H202V292H176V284H153V277H146Z"/>
        <path d="M327 258H346V273H354V285H333V277H327Z"/>
        <path d="M618 293H630V280H641V268H655V260H672V270H661V278H648V291H636V300H618Z"/>
        <path d="M907 207H927V238H937V255H942V281H923V258H918V244H907Z"/>
      </g>'''


def _tree_at(x, y, scale):
    return f'<use xlink:href="#orchard-tree" transform="translate({x} {y}) scale({scale})"/>'


def _tree_definition(palette):
    light, leaf, shadow = palette[7:10]
    return f'''<g id="orchard-tree">
      <defs><g id="orchard-canopy">
        <path fill="{shadow}" d="M-4 -25H7V-22H11V-18H15V-9H11V-5H5V-2H-7V-5H-13V-9H-16V-17H-12V-21H-8V-23H-4Z"/>
        <path fill="{leaf}" d="M-4 -23H6V-20H10V-16H13V-10H7V-7H0V-9H-8V-12H-13V-16H-9V-20H-4Z"/>
        <path fill="{light}" d="M-4 -22H4V-20H7V-18H0V-16H-4V-13H-8V-17H-6V-20H-4Z"/>
        <path fill="{light}" opacity=".66" d="M5 -15H9V-13H5ZM-4 -11H0V-9H-4Z"/>
      </g></defs>
      <path fill="{shadow}" opacity=".65" d="M-12 -2H8V0H15V3H-12Z"/>
      <path fill="#694e4b" d="M-3 -10H4V2H-3Z"/>
      <path fill="#ac7952" d="M-1 -8H1V1H-1Z"/>
      <use class="still" xlink:href="#orchard-canopy"/>
      <use class="moving" xlink:href="#orchard-canopy">
        <animateTransform attributeName="transform" type="translate" values="0 0;1 0;0 0;-1 0;0 0"
          calcMode="discrete" dur="4.8s" repeatCount="indefinite"/>
      </use>
    </g>'''


def _groves():
    anchors = [(26, 199, 2), (53, 201, 1), (78, 184, 1), (103, 196, 1), (288, 193, 1),
               (318, 205, 2), (344, 197, 1), (561, 194, 1), (589, 197, 2), (619, 187, 1),
               (658, 190, 1), (793, 206, 2), (829, 192, 1), (862, 200, 2), (896, 189, 1),
               (924, 209, 2), (951, 192, 1), (18, 270, 1), (61, 195, 1), (32, 217, 1),
               (257, 263, 1), (562, 275, 1), (535, 269, 1), (951, 264, 1)]
    return '<g id="groves">' + ''.join(_tree_at(*anchor) for anchor in anchors) + '</g>'


def _pond(palette):
    shade, leaf = palette[6], palette[8]
    water, ripple = palette[11:13]
    waterline = ((720, 263, 42), (823, 254, 34), (883, 261, 20), (797, 268, 25),
                 (727, 281, 30), (768, 288, 43), (883, 286, 26), (809, 299, 22), (862, 295, 9))
    waves = ''.join(f'<path d="M{x} {y}h{width}v2h-{width}Z"/>' for x, y, width in waterline)
    return f'''<g id="pond" transform="translate(-666 -49)">
      <path fill="{shade}" d="M695 253H720V243H767V235H857V241H897V248H921V261H934V284H925V295H901V304H858V310H744V304H713V295H694V284H682V266H695Z"/>
      <path fill="{water}" d="M705 255H729V248H768V242H854V247H895V255H917V266H926V282H916V291H898V298H853V304H749V297H717V291H701V280H691V268H705Z"/>
      <path fill="{ripple}" opacity=".65" d="M706 255H729V248H768V242H854V247H895V251H854V247H770V252H731V259H711V265H701V268H695V263H706Z"/>
      <g fill="{ripple}" opacity=".72">{waves}</g>
      <path fill="{leaf}" d="M823 278H831V275H845V280H848V284H828V282H823ZM859 269H867V266H882V272H870V274H859ZM746 288H759V292H754V295H742V291H746Z"/>
      <path fill="#ecc995" d="M835 277H838V274H842V277H845V280H835Z"/>
      <path fill="#835e4b" d="M713 262V250H716V258H719V247H722V258H725V262ZM897 303V292H900V298H903V288H906V299H909V293H912V303Z"/>
    </g>'''


def _house(phase, sleeping_player):
    window = '#647687' if sleeping_player else '#a6c8bd' if phase == 'day' else '#f0c479'
    bedroom = '#514a62' if sleeping_player else '#bb8b77'
    nook = '#62566a' if sleeping_player else '#b78673'
    return f'''<g id="house" transform="translate(-83 0)">
      <path fill="#40564c" opacity=".56" d="M351 261H501V257H537V272H521V278H369V274H350Z"/>
      <path fill="#785d55" d="M366 193H518V264H509V271H374V265H366Z"/>
      <path fill="#d19470" d="M372 198H510V261H372Z"/>
      <path fill="#f0bc8c" d="M375 197H506V253H375Z"/>
      <path fill="#c9876c" d="M376 212H506V214H376ZM376 223H506V225H376ZM376 234H506V236H376ZM377 246H506V248H377Z"/>
      <g id="house-windows" fill="#6d4e54">
        <path d="M382 219H405V243H382ZM438 219H459V243H438Z"/>
        <path fill="{window}" d="M385 222H402V238H385ZM441 222H456V238H441Z"/>
        <path d="M392 220H394V240H392ZM384 229H404V231H384ZM447 220H449V240H447ZM440 229H457V231H440Z"/>
        <path fill="#926550" d="M380 241H407V245H380ZM436 241H461V245H436Z"/>
      </g>
      <path fill="#553c46" d="M408 267V226H430V267Z"/>
      <path fill="#9e6a55" d="M412 230H426V263H412Z"/>
      <path fill="#e6b882" d="M422 246H425V250H422Z"/>
      <path fill="#6b5050" d="M407 264H431V271H407Z"/>
      <path fill="#d8a67d" d="M407 265H431V268H407Z"/>
      <g id="living-room">
        <path fill="#77535a" d="M464 216H512V259H464Z"/>
        <path fill="{nook}" d="M467 219H509V256H467Z"/>
        <path fill="#895e61" d="M467 249H509V256H467Z"/>
        <path fill="#a66e69" d="M469 238H476V247H481V253H469Z"/>
      </g>
      <g id="upper-storey">
        <path fill="#785d55" d="M367 142H518V201H367Z"/>
        <path fill="#c48770" d="M372 145H511V196H372Z"/>
        <path fill="#ebaf83" d="M375 146H507V191H375Z"/>
        <path fill="#a77166" d="M375 160H507V162H375ZM375 184H507V186H375Z"/>
        <path fill="#775259" d="M404 156H435V190H404Z"/>
        <path fill="{window}" d="M408 159H431V184H408Z"/>
        <path fill="#775259" d="M418 159H421V186H418ZM408 171H431V174H408Z"/>
      </g>
      <g id="bedroom">
        <path fill="#714e59" d="M459 150H508V191H459Z"/>
        <path fill="{bedroom}" d="M462 153H505V188H462Z"/>
        <path fill="#8a645e" d="M462 182H505V188H462Z"/>
        <path fill="#806470" d="M466 171H502V185H466Z"/>
        <path fill="#969080" d="M469 173H477V181H469Z"/>
        <path fill="#567b79" d="M478 173H500V183H478Z"/>
        {sleeping_player}
        <path fill="#e1aa7e" d="M456 188H511V191H456Z"/>
      </g>
      <g id="balcony">
        <path fill="#6c4a56" d="M374 190H452V197H442V202H436V197H392V202H386V197H374Z"/>
        <path fill="#a87362" d="M374 190H453V194H374Z"/>
        <path fill="#74505b" d="M378 177H449V180H378ZM379 180H383V190H379ZM394 180H397V190H394ZM410 180H413V190H410ZM427 180H430V190H427ZM445 180H448V190H445Z"/>
        <path fill="#efc187" d="M377 176H450V178H377Z"/>
      </g>
      <path fill="#77515b" d="M445 86H462V115H445Z"/>
      <path fill="#ba8471" d="M448 87H458V110H448Z"/>
      <path fill="#624650" d="M442 81H465V88H442Z"/>
      <g id="house-roof" transform="translate(0 -56)">
        <path fill="#563d50" d="M350 197H358V188H369V178H378V168H390V158H401V150H479V155H489V164H500V174H510V184H520V193H530V205H350Z"/>
        <path fill="#b75f58" d="M357 196H366V187H376V178H386V169H398V159H405V155H477V160H486V169H496V178H507V187H517V196H522V199H357Z"/>
        <path fill="#dc846a" d="M401 155H477V160H401ZM388 169H490V172H388ZM378 180H502V183H378ZM366 191H513V194H366Z"/>
        <path fill="#925255" d="M411 161H415V168H411ZM449 161H453V168H449ZM475 172H479V179H475ZM430 172H434V179H430ZM397 183H401V190H397ZM451 183H455V190H451ZM489 194H493V199H489ZM416 194H420V199H416Z"/>
        <path fill="#784754" d="M350 199H530V206H350Z"/>
        <path fill="#e79974" d="M358 200H519V202H358Z"/>
      </g>
      <path fill="#7f615a" d="M375 258H405V261H375ZM433 258H505V261H433Z"/>
    </g>'''


def _board_width(text, font_size):
    advance = sum(1 if east_asian_width(char) in 'WF' else .62 for char in text)
    return ' textLength="170" lengthAdjust="spacingAndGlyphs"' if advance * font_size > 170 else ''


def _sign(username, bio):
    rows = wrap(_clean_text(bio), width=27, max_lines=3, placeholder='…')
    lines = ''.join(f'<text x="851" y="{244 + index * 11}" font-size="10"{_board_width(row, 10)}>{_label(row, 27)}</text>'
                    for index, row in enumerate(rows))
    name_width = _board_width(_clean_text(username)[:17], 16)
    return f'''<g id="username-sign">
      <path fill="#54424c" d="M762 247H769V281H762ZM932 247H939V281H932Z"/>
      <path fill="#513d4a" d="M752 219H757V212H945V219H950V267H945V275H757V267H752Z"/>
      <path fill="#ad775e" d="M757 220H761V216H941V220H946V266H941V271H761V266H757Z"/>
      <path fill="#2d414b" d="M762 220H941V267H762Z"/>
      <path fill="#eac28a" d="M759 218H765V220H759ZM937 218H943V220H937ZM759 266H765V268H759ZM937 266H943V268H937Z"/>
      <defs><clipPath id="board-text"><rect x="763" y="220" width="176" height="47"/></clipPath></defs>
      <g text-anchor="middle" clip-path="url(#board-text)" fill="#e1e1c5" shape-rendering="auto">
        <text x="851" y="{235 if rows else 249}" fill="#ffe2a4" font-size="16" font-weight="bold"{name_width}>{_label(username, 17)}</text>
        {lines}
      </g>
    </g>'''


def _smoke():
    moving = []
    for start in ('0s', '-2s', '-4s'):
        moving.append(f'''<g>
          <use xlink:href="#smoke-puff"/>
          <animateTransform attributeName="transform" type="translate" from="0 0" to="15 -33" dur="6s" begin="{start}" repeatCount="indefinite"/>
          <animate attributeName="opacity" values="0;.68;.55;0" keyTimes="0;.18;.58;1" dur="6s" begin="{start}" repeatCount="indefinite"/>
        </g>''')
    return f'''<g id="chimney-smoke" transform="translate(369 77)">
      <defs><path id="smoke-puff" fill="#e5ded6" d="M-4 0H5V-2H8V-6H5V-9H0V-7H-4V-5H-7V-2H-4Z"/></defs>
      <g class="moving">{''.join(moving)}</g>
      <g class="still" opacity=".62"><use xlink:href="#smoke-puff"/><use xlink:href="#smoke-puff" transform="translate(7 -14)"/></g>
    </g>'''


def _npc_sprite(name, clothes, cap):
    return f'''<g id="sprite-{name}">
      <path fill="#354b4e" opacity=".6" d="M-8 0H9V3H-8Z"/>
      <path fill="#393549" d="M-5 -7H6V0H2V3H-1V0H-5Z"/>
      <path fill="#cf8b64" d="M-4 -20H5V-11H-4Z"/>
      <path fill="{cap}" d="M-5 -22H5V-20H7V-17H-7V-19H-5Z"/>
      <path fill="{clothes}" d="M-4 -11H4V-9H7V-5H4V-2H-5V-7H-7V-9H-4Z"/>
      <path fill="#3d3447" d="M3 -16H5V-14H3Z"/>
      <path fill="#f1bd80" d="M-7 -7H-5V-4H-7ZM6 -7H8V-4H6Z"/>
    </g>'''


def _walk(name, anchor, path, duration, offset, clothes, cap):
    x, y = anchor
    return f'''<g transform="translate({x} {y})">
      <defs>{_npc_sprite(name, clothes, cap)}</defs>
      <use class="still" xlink:href="#sprite-{name}"/>
      <g class="moving">
        <animateMotion id="npc-walk-{name}" path="{path}" dur="{duration}s" begin="-{offset}s" repeatCount="indefinite"/>
        <use xlink:href="#sprite-{name}">
          <animateTransform attributeName="transform" type="translate" values="0 0;0 -1" calcMode="discrete" dur=".42s" repeatCount="indefinite"/>
        </use>
      </g>
    </g>'''


def _walkers():
    return '<g id="village-walkers">' + ''.join([
        _walk('hiker', (138, 268), 'M0 0H17L54 16L94 21H74L33 10L17 4Z', 18, 3, '#7379a5', '#d9ac66'),
        _walk('courier', (337, 348), 'M0 0L87 -2H151L218 1L153 3L87 2Z', 27, 6, '#af6571', '#678888'),
        _walk('commuter', (643, 284), 'M0 0H-30L-52 2H-95L-52 4L-28 2Z', 15, 9, '#629692', '#c68775'),
    ]) + '</g>'


def _bus_passengers():
    return ('<g id="bus-passengers">'
            '<g transform="translate(616 271)">' + _npc_sprite('passenger-first', '#af6571', '#d9ac66') + '</g>'
            '<g transform="translate(648 273)">' + _npc_sprite('passenger-second', '#7379a5', '#678888') + '</g>'
            '</g>')


def _clouds(phase, effect, code):
    low = effect in ('rain', 'snow', 'storm') or code == 3
    if effect == 'storm' or phase == 'night':
        top, bottom = '#56647e', '#404d66'
    elif low:
        top, bottom = '#a5b4bc', '#80969f'
    else:
        top, bottom = '#e4e5d3', '#bacbca'
    anchors = [(85, 78), (387, 92), (833, 76)]
    if low:
        anchors += [(219, 97), (559, 76), (694, 104), (935, 104)]
    if code == 1:
        anchors = anchors[:1]
    clouds = ''.join(f'<use xlink:href="#weather-cloud" transform="translate({x} {y})"/>' for x, y in anchors)
    return f'''<g id="clouds">
      <defs><g id="weather-cloud">
        <path fill="{bottom}" d="M-66 10H-55V4H-38V-2H-21V-10H-1V-15H27V-9H39V-3H58V5H68V14H59V18H-66Z"/>
        <path fill="{top}" d="M-65 10H-55V4H-38V-2H-21V-10H-1V-15H27V-9H39V-3H58V5H68V10H40V7H16V10H-6V13H-65Z"/>
      </g></defs>{clouds}
    </g>'''


def _fog():
    return '''<g id="fog" fill="#e1e6d8">
      <path opacity=".26" d="M0 142H140V137H308V145H452V139H664V135H828V140H960V167H842V163H706V171H499V164H367V170H192V165H0Z"/>
      <path opacity=".40" d="M0 163H136V157H280V163H425V159H617V166H764V159H960V178H835V175H677V181H546V177H408V182H266V176H126V180H0Z"/>
      <path opacity=".26" d="M0 231H131V226H270V231H404V226H566V233H720V226H900V230H960V243H856V239H683V245H556V241H437V245H275V240H146V245H0Z"/>
    </g>'''


def _precipitation(kind, density):
    snow = kind == 'snow'
    duration, offset, drift = ('8s', '-4s', 12) if snow else ('1.6s', '-0.8s', -23)
    marks = []
    rng = Random(kind)
    for index in range(2):
        row = []
        for col in range(density):
            x = -22 + col * (1006 // density) + rng.randrange(8)
            y = rng.randrange(96)
            if snow:
                row.append(f'M{x} {y}h3v3h-3Z')
            else:
                row.append(f'M{x} {y}h2v4h-1v4h-1v4h-2v-4h1v-4h1Z')
        marks.append((f'{kind}-tile-{index}', ''.join(row)))
    definitions = ''.join(f'<path id="{key}" d="{path}"/>' for key, path in marks)
    planes = [''.join(f'<use xlink:href="#{key}" y="{y}"/>' for y in range(-42, 359, 96)) for key, _ in marks]
    animated = ''.join(f'''<g>{layer}
      <animateTransform attributeName="transform" type="translate" from="0 0" to="{drift} 96"
        dur="{duration}" begin="{start}" repeatCount="indefinite"/>
      </g>''' for layer, start in zip(planes, ('0s', offset)))
    return f'''<g id="{kind}" fill="{'#f1f1e7' if snow else '#c3dbe4'}" opacity="{'.82' if snow else '.65'}"
         clip-path="url(#precipitation-frame)">
      <defs><clipPath id="precipitation-frame"><rect x="0" y="48" width="960" height="308"/></clipPath>{definitions}</defs>
      <g class="moving">{animated}</g><g class="still">{''.join(planes)}</g>
    </g>'''


def _weather_scene(phase, effect, code):
    if effect == 'fog':
        return _fog()
    if not effect:
        return ''
    clouds = _clouds(phase, effect, code)
    if effect == 'cloud':
        return clouds
    if effect == 'snow':
        return clouds + _precipitation('snow', 19 if code in (75, 86) else 13)
    storm = ''
    if effect == 'storm':
        storm = '''<g id="storm">
          <rect x="0" y="48" width="960" height="308" fill="#333951" opacity=".30"/>
          <path fill="#f0d6a7" opacity=".62" d="M608 90H621V95H617V101H626V105H619V111H614V116H607V111H611V105H604V100H608Z"/>
        </g>'''
    density = 30 if storm or code in (65, 67, 82) else 17 if code in (51, 53, 56, 61, 80) else 23
    return storm + clouds + _precipitation('rain', density)


def render_village(world: dict, weather: dict | None, local_time: datetime, username: str, bio: str = '') -> str:
    """Snapshot the IST village state; animation loops cannot read the viewer clock.

    Naive datetimes are interpreted as IST. The optional routine seed, sampled
    minutes, and configuration values are not serialized in the SVG.
    """
    if local_time.utcoffset() is not None:
        local_time = local_time.astimezone(IST)
    hour = local_time.hour
    phase = _phase_at(world, hour)
    palette = PALETTES[phase]
    code = (weather or {}).get('code')
    effect = WEATHER_CODES.get(code, '') if type(code) is int and world.get('weather', True) else ''
    activity = activity_at(local_time, world.get('routine_seed'), _is_meal(world, hour))
    show_activities = world.get('activities', True)
    show_traffic = world.get('traffic', True)
    show_house = world.get('house', True)
    commuting = show_activities and show_traffic and activity in ('departure', 'return')
    college_label = ('<g id="college-activity"><path fill="#233643" stroke="#748f8a" '
                     'd="M476 83H628V106H476Z"/><text x="552" y="99" text-anchor="middle" '
                     'fill="#f8eac7" font-size="13" font-weight="bold" shape-rendering="auto">'
                     'Went to College</text></g>') if show_activities and activity in ('departure', 'away') else ''
    backpack = '<path fill="#538a83" d="M-9 -12H-5V-10H-3V-5H-5V-2H-12V-9H-9Z"/>'
    dark = phase in ('dusk', 'night')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
         viewBox="0 48 960 308" width="960" height="308"
         role="img" aria-labelledby="village-title village-description" overflow="hidden"
         shape-rendering="crispEdges" font-family="monospace">
      <title id="village-title">Solar Countryside — {_label(username, 48)}</title>
      <desc id="village-description">A pixel-art meadow and hillside house beside an animated roadside bus stop.</desc>
      <style>{MOTION_STYLE}</style>
      <defs>{_tree_definition(palette)}</defs>
      {_sky(phase, palette)}
      {_ground(palette, world.get('seed'))}
      {road(dark)}
      {_pond(palette)}
      {_groves()}
      {_house(phase, _sleeping_player() if show_activities and activity == 'sleep' else '') if show_house else ''}
      {_smoke() if show_house and show_activities and activity == 'eating' else ''}
      {bus_stop(dark)}
      {_bus_passengers()}
      {_sign(username, bio)}
      {streetlights(dark)}
      {_walkers()}
      {_awake_player(activity) if show_activities and activity in PLAYER_ACTIVITIES else ''}
      {commute(activity, _player_sprite(backpack)) if commuting else ''}
      {traffic(commuting) if show_traffic else ''}
      {_weather_scene(phase, effect, code)}
      {college_label}
    </svg>'''
