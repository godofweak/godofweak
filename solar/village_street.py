"""Pixel-art street fixtures and traffic for the village scene."""


STOP_CENTER = 640
BOARDING_X = STOP_CENTER + 24


def road(dark):
    asphalt, paving = ('#343e4b', '#7b7876') if dark else ('#485563', '#b8aa9b')
    seams = ''.join(f'M{x} 282v12m0 49v11' for x in range(12, 960, 24))
    return f'''<g id="road">
      <path id="pavement" fill="{paving}" d="M0 279H960V356H0Z"/>
      <path stroke="#4a4c57" opacity=".36" d="{seams}"/>
      <path fill="#d9c6a9" opacity=".55" d="M0 279H960V281H0ZM0 338H960V340H0Z"/>
      <path fill="#313b4a" d="M0 294H960V341H0Z"/>
      <path fill="{asphalt}" d="M0 296H960V338H0Z"/>
      <path id="lane-markings" fill="none" stroke="#e8d39b" stroke-width="2" d="M0 317H960"
        stroke-dasharray="23 17"/>
      <path fill="#e5d8b9" d="M0 297H960V298H0ZM0 336H960V337H0Z" opacity=".72"/>
    </g>'''


def streetlights(lit):
    bulb = '#ffdc95' if lit else '#e5d6a4'
    glow = '<path fill="#ffda8a" opacity=".19" d="M-3 -44H12L31 0H-18Z"/>' if lit else ''
    return ''.join(f'''<g id="streetlight-{i}" transform="translate({x} 285)">
      {glow}<path fill="#34434c" d="M-3 0V-47H0V-50H13V-47H16V-42H0V0Z M-6 0H4V3H-6Z"/>
      <path fill="#65808a" d="M-2 -43H-1V0H-2Z"/><path fill="{bulb}" d="M2 -45H14V-42H2Z"/>
    </g>''' for i, x in enumerate((30, 246, 508, 944), 1))


def bus_stop(dark):
    paving, asphalt = ('#7b7876', '#343e4b') if dark else ('#b8aa9b', '#485563')
    return f'''<g id="bus-stop">
      <path id="bus-platform" fill="{paving}" d="M551 258H725V270H739V279H747V295H541V279H551Z"/>
      <path fill="#d9c6a9" opacity=".7" d="M551 277H725V279H551Z"/>
      <path stroke="#625e61" opacity=".38" d="M561 260v17m24-17v17m24-17v17m24-17v17m24-17v17m24-17v17m24-17v17"/>
      <path id="bus-layby" fill="{asphalt}" d="M529 298L560 289H711L751 298V301H529Z"/>
      <path fill="none" stroke="#e8d39b" stroke-width="2" d="M546 294L560 289H711L733 294"/>
      <path fill="#f2d498" d="M{BOARDING_X - 7} 280h16v2h-16Z"/>
      <g id="bus-shelter" transform="translate(-205 59)">
      <path fill="#55675d" opacity=".6" d="M780 208H894V213H780Z"/>
      <path fill="#55666c" d="M782 169H886V207H880V175H788V209H782Z"/>
      <path fill="#91bfbb" opacity=".78" d="M789 173H879V204H789Z"/>
      <path fill="#c1d8bc" opacity=".68" d="M793 178H812V180H793ZM796 182H805V184H796Z"/>
      <path fill="#374b59" d="M777 169H783V162H885V165H891V173H777Z"/>
      <path fill="#54958d" d="M783 164H884V168H783Z"/>
      <path fill="#b6d4ad" d="M777 170H891V172H777Z"/>
      <path fill="#624956" d="M798 193H850V198H846V206H841V198H807V206H802V198H798Z"/>
      <path fill="#a87b66" d="M799 193H849V195H799Z"/>
      <path fill="#415866" d="M902 168H906V210H902Z M895 155H913V174H895Z"/>
      <path fill="#f2d498" d="M897 157H911V172H897Z"/>
      <path fill="#466878" d="M899 160H909V169H907V171H905V169H903V171H901V169H899Z"/>
      <path fill="#c8e2d2" d="M900 162H908V165H900Z"/>
      </g>
    </g>'''


def _bus(body, stripe):
    return f'''<path fill="#26323e" d="M-43 -3H41V1H-43Z"/>
      <path fill="#242f3c" d="M-42 -25H34V-22H40V-18H43V-5H39V-3H-43V-21H-42Z"/>
      <path fill="{body}" d="M-40 -23H33V-20H38V-16H41V-7H-41V-21H-40Z"/>
      <path fill="{stripe}" d="M-41 -13H41V-9H-41ZM-40 -23H33V-21H-40Z"/>
      <path fill="#3a5363" d="M-36 -20H-25V-14H-36ZM-22 -20H-11V-14H-22ZM-8 -20H3V-14H-8ZM6 -20H17V-14H6ZM20 -20H29V-6H20ZM32 -19H36V-16H39V-13H32Z"/>
      <path fill="#96bdb8" d="M-36 -20H-25V-18H-36ZM-22 -20H-11V-18H-22ZM-8 -20H3V-18H-8ZM6 -20H17V-18H6ZM21 -19H28V-14H21ZM32 -19H35V-16H32Z"/>
      <path fill="#fff0b9" d="M38 -11H42V-8H38Z"/><path fill="#ef866f" d="M-43 -11H-40V-8H-43Z"/>
      <path fill="#222d39" d="M-32 -8H-22V-5H-20V1H-22V3H-31V1H-34V-5H-32Z M25 -8H35V-5H37V1H35V3H26V1H23V-5H25Z"/>
      <path fill="#849498" d="M-29 -4H-25V0H-29ZM28 -4H32V0H28Z"/>'''


CAR = '''<path fill="#252e3d" d="M-24 -12H-17V-17H8V-14H14V-10H23V-3H-24Z"/>
  <path fill="#558e9a" d="M-22 -11H-15V-16H7V-13H13V-9H21V-5H-22Z"/>
  <path fill="#bdd1c5" d="M-13 -14H-5V-10H-15V-12H-13Z M-3 -14H7V-12H10V-10H-3Z"/>
  <path fill="#ffdf99" d="M18 -8H22V-6H18Z"/>
  <path fill="#26323e" d="M-17 -6H-9V2H-17ZM9 -6H17V2H9Z"/>
  <path fill="#8b9a9b" d="M-15 -3H-11V0H-15ZM11 -3H15V0H11Z"/>'''

BIKE = '''<path fill="#273543" d="M-15 -8H-8V-6H-6V0H-8V2H-15V0H-17V-6H-15Z M9 -8H16V-6H18V0H16V2H9V0H7V-6H9Z"/>
  <path fill="#96ad9a" d="M-14 -5H-9V-1H-14ZM10 -5H15V-1H10Z"/>
  <path fill="#d28662" d="M-12 -4H-5V-9H3V-7H11V-4H4V0H-4V-2H-12Z"/>
  <path fill="#384862" d="M-6 -14H2V-11H6V-9H0V-5H-5V-9H-8Z"/>
  <path fill="#c38d6d" d="M-5 -18H2V-13H-5Z"/>
  <path fill="#e0b978" d="M-6 -20H2V-19H4V-16H-6Z"/>'''


def _vehicle(name, sprite, y, still_x, *, westbound=False, offset=0):
    start, end = (1028, -68) if westbound else (-68, 1028)
    direction = ' transform="scale(-1 1)"' if westbound else ''
    return f'''<g id="traffic-{name}" transform="translate(0 {y})">
      <defs><g id="vehicle-{name}"{direction}>{sprite}</g></defs>
      <use class="still" xlink:href="#vehicle-{name}" x="{still_x}"/>
      <g class="moving" transform="translate({still_x} 0)">
        <use xlink:href="#vehicle-{name}"/>
        <animateTransform attributeName="transform" type="translate" from="{start} 0" to="{end} 0"
          dur="26s" begin="-{offset}s" repeatCount="indefinite"/>
      </g>
    </g>'''


def traffic(commute):
    bike = _vehicle('bike', BIKE, 332, 475, westbound=True, offset=13) if commute else _vehicle(
        'bike', BIKE, 310, 455, offset=12)
    return (bike + _vehicle('red-bus', _bus('#bf5557', '#f1d5a6'), 333, 776, westbound=True, offset=6)
            + _vehicle('car', CAR, 332, 200, westbound=True, offset=20))


def commute(event, student):
    returning = event == 'return'
    if returning:
        route = f'{BOARDING_X} 300;{BOARDING_X} 300;{BOARDING_X} 284;336 284;336 284'
        key_times, visibility, reveal = '0;.46;.57;.93;1', '0;1;1', '.46'
    else:
        route = f'336 284;{BOARDING_X} 284;{BOARDING_X} 300;{BOARDING_X} 300'
        key_times, visibility, reveal = '0;.44;.56;1', '1;0;0', '.56'
    direction = ' transform="scale(-1 1)"' if returning else ''
    cycle = '22s'
    return f'''<g id="commute-{event}">
      <defs><g id="commute-student"{direction}>{student}</g></defs>
      <use xlink:href="#commute-student" class="still" x="{BOARDING_X if returning else STOP_CENTER - 34}" y="284"/>
      <g class="moving" transform="translate(336 284)">
        <animateTransform attributeName="transform" type="translate" values="{route}"
          keyTimes="{key_times}" dur="{cycle}" repeatCount="indefinite"/>
        <animate attributeName="opacity" calcMode="discrete" values="{visibility}" keyTimes="0;{reveal};1"
          dur="{cycle}" repeatCount="indefinite"/>
        <use xlink:href="#commute-student">
          <animateTransform attributeName="transform" type="translate" values="0 0;0 -1"
            calcMode="discrete" dur=".44s" repeatCount="indefinite"/>
        </use>
      </g>
      <g id="traffic-college-bus" transform="translate(0 312)">
      <defs><g id="vehicle-college-bus">{_bus('#e3a944', '#ffe5a2')}</g></defs>
      <use class="still" xlink:href="#vehicle-college-bus" x="{STOP_CENTER}" y="-6"/>
      <g class="moving" transform="translate({STOP_CENTER} -6)">
        <use xlink:href="#vehicle-college-bus"/>
        <animateTransform attributeName="transform" type="translate" values="-65 0;{STOP_CENTER} -6;{STOP_CENTER} -6;1028 0;1028 0"
          keyTimes="0;.40;.65;.88;1" dur="{cycle}" repeatCount="indefinite"/>
      </g>
      </g>
    </g>'''
