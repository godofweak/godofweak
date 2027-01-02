"""Read and validate the public JSONC configuration for Solar Profile."""
from pathlib import Path
import re

from .data import load_jsonc


_PALETTES = {
    'midnight': {'panel': '#191e36', 'ink': '#f4ecd9', 'accent': '#8fe3d4',
                 'muted': '#d1d8ec', 'edge': '#373f62'},
    'paper': {'panel': '#fffaf0', 'ink': '#29241f', 'accent': '#176961',
              'muted': '#625951', 'edge': '#b6a997'},
}
_SECTIONS = ('profile', 'repos', 'city', 'study')
_FEATURES = ('banner', 'identity', 'bio', 'about', 'interests', 'status',
             'instagram', 'repos', 'city', 'study', 'credits')
_APPEARANCE_FIELDS = ('theme', 'colors', 'section_order', 'spacing', 'animation_speed', 'features')
_HEX_COLOR = re.compile(r'#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})')
_PROFILE_STRINGS = ('bio', 'headline', 'current_activity')
_PROFILE_LISTS = ('descriptions', 'interests')
_REPO_LISTS = ('major_repos', 'minor_repos', 'exclude_repos')
_REPO_SWITCHES = ('satellites', 'streak_stars', 'comets')
_WORLD_SWITCHES = ('house', 'traffic', 'activities', 'weather')
_CARD_STRINGS = ('title', 'language', 'description')
_CARD_LISTS = ('topics', 'repositories')
_PHASES = ('dawn', 'day', 'dusk', 'night')
_PRIVATE_WORLD_KEYS = {'latitude', 'longitude', 'routine_seed', 'location'}


def _object(value, field, allowed=None):
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    if allowed is not None and not value.keys() <= set(allowed):
        # An unrecognized key could itself contain sensitive text.
        raise ValueError(f'{field} contains an unsupported setting')
    return value


def _valid_number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def _boolean_settings(raw, fields, name):
    for field in fields:
        if field in raw and type(raw[field]) is not bool:
            raise ValueError(f'{name}.{field} must be true or false')
    return {field: raw.get(field, True) for field in fields}


def normalize_appearance(raw=None):
    """Return an independent appearance object with a complete palette and feature set."""
    raw = _object({} if raw is None else raw, 'appearance', _APPEARANCE_FIELDS)
    theme = raw.get('theme', 'midnight')
    if not isinstance(theme, str) or theme not in _PALETTES:
        raise ValueError('appearance.theme must be midnight or paper')
    spacing = raw.get('spacing', 'comfortable')
    if spacing not in ('compact', 'comfortable', 'airy'):
        raise ValueError('appearance.spacing must be compact, comfortable, or airy')
    speed = raw.get('animation_speed', 1)
    if not _valid_number(speed, .5, 2):
        raise ValueError('appearance.animation_speed must be a number from 0.5 through 2')
    order = raw.get('section_order', list(_SECTIONS))
    if (not isinstance(order, list) or len(order) != len(_SECTIONS)
            or any(not isinstance(item, str) for item in order) or set(order) != set(_SECTIONS)):
        raise ValueError('appearance.section_order must list profile, repos, city, and study once each')
    palette = _PALETTES[theme]
    colors = _object(raw.get('colors', {}), 'appearance.colors', palette)
    for field, color in colors.items():
        if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
            raise ValueError(f'appearance.colors.{field} must be a hex color such as #123 or #112233')
    features = _object(raw.get('features', {}), 'appearance.features', _FEATURES)
    return {'theme': theme, 'colors': {**palette, **colors}, 'section_order': order.copy(),
            'spacing': spacing, 'animation_speed': speed,
            'features': _boolean_settings(features, _FEATURES, 'appearance.features')}


def _read_public(directory, name):
    filename = f'{name}.jsonc'
    try:
        raw = load_jsonc(directory / filename)
    except FileNotFoundError:
        raise ValueError(f'missing config/{filename}') from None
    except (OSError, ValueError, RecursionError):
        raise ValueError(f'could not read config/{filename} as JSONC') from None
    return _object(raw, f'config/{filename}')


def _text_fields(raw, fields, name):
    for field in fields:
        if field in raw and not isinstance(raw[field], str):
            raise ValueError(f'{name}.{field} must be a string')


def _text_lists(raw, fields, name):
    for field in fields:
        value = raw.get(field, [])
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError(f'{name}.{field} must be an array of strings')


def _text_mapping(raw, field):
    mapping = _object(raw, field)
    if any(not isinstance(value, str) for value in mapping.values()):
        raise ValueError(f'{field} must map labels to strings')
    return mapping


def _link_list(raw, field):
    if not isinstance(raw, list):
        raise ValueError(f'{field} must be an array of link objects')
    for link in raw:
        _object(link, field, ('label', 'url'))
        if not all(isinstance(link.get(key), str) for key in ('label', 'url')):
            raise ValueError(f'{field} entries need string label and url fields')


def _normalize_profile(raw):
    _object(raw, 'config/profile.jsonc', (*_PROFILE_STRINGS, *_PROFILE_LISTS,
                                        'username', 'instagram', 'links', 'personal_info'))
    for field in ('username', 'instagram'):
        if raw.get(field) is not None:
            _text_fields(raw, (field,), 'profile')
    _text_fields(raw, _PROFILE_STRINGS, 'profile')
    _text_lists(raw, _PROFILE_LISTS, 'profile')
    _link_list(raw.get('links', []), 'profile.links')
    _text_mapping(raw.get('personal_info', {}), 'profile.personal_info')
    return {'username': None, 'personal_info': {}, 'current_activity': '', **raw}


def _normalize_repos(raw):
    _object(raw, 'config/repos.jsonc', (*_REPO_LISTS, *_REPO_SWITCHES, 'growth_scale', 'max_planets', 'seed'))
    _text_lists(raw, _REPO_LISTS, 'repos')
    cap = raw.get('max_planets', 12)
    if type(cap) is not int or not 0 <= cap <= 12:
        raise ValueError('repos.max_planets must be an integer from 0 through 12')
    if 'seed' in raw and type(raw['seed']) is not int:
        raise ValueError('repos.seed must be an integer')
    scale = raw.get('growth_scale', 1)
    if not _valid_number(scale, .25, 3):
        raise ValueError('repos.growth_scale must be a number from 0.25 through 3')
    return {**raw, **_boolean_settings(raw, _REPO_SWITCHES, 'repos'), 'growth_scale': scale}


def _validate_card(card):
    _object(card, 'study.cards', (*_CARD_STRINGS, *_CARD_LISTS, 'progress', 'resources'))
    if not isinstance(card.get('title'), str) or not card['title'].strip():
        raise ValueError('study.cards entries need a nonempty string title')
    _text_fields(card, _CARD_STRINGS, 'study.cards')
    _text_lists(card, _CARD_LISTS, 'study.cards')
    _link_list(card.get('resources', []), 'study.cards.resources')
    progress = card.get('progress')
    if progress is not None and (type(progress) is not int or not 0 <= progress <= 100):
        raise ValueError('study.cards.progress must be an integer from 0 through 100 or null')


def _normalize_study(raw):
    _object(raw, 'config/study.jsonc', ('cards', 'badge_thresholds', 'logos'))
    _text_mapping(raw.get('logos', {}), 'study.logos')
    thresholds = raw.get('badge_thresholds', [0, 20, 40, 60, 80])
    if (not isinstance(thresholds, list) or len(thresholds) != 5
            or any(type(value) is not int for value in thresholds) or thresholds[0] != 0
            or thresholds[-1] > 100 or any(a >= b for a, b in zip(thresholds, thresholds[1:]))):
        raise ValueError('study.badge_thresholds needs five strictly increasing integers from 0 through 100, starting at 0')
    cards = raw.get('cards', [])
    if not isinstance(cards, list):
        raise ValueError('study.cards must be an array of objects')
    for card in cards:
        _validate_card(card)
    return {'logos': {}, **raw}


def _valid_hour(value):
    return type(value) is int and 0 <= value <= 23


def _normalize_world(raw):
    if _PRIVATE_WORLD_KEYS.intersection(raw):
        raise ValueError('config/world.jsonc contains private settings; use config/world.private.jsonc or SOLAR_WORLD_PRIVATE')
    _object(raw, 'config/world.jsonc', (*_WORLD_SWITCHES, 'seed', 'meal_hours', 'phase_hours'))
    if 'seed' in raw and type(raw['seed']) is not int:
        raise ValueError('world.seed must be an integer')
    meals = raw.get('meal_hours', [])
    if not isinstance(meals, list) or any(not _valid_hour(hour) for hour in meals):
        raise ValueError('world.meal_hours must be an array of integers from 0 through 23')
    phases = _object(raw.get('phase_hours', {}), 'world.phase_hours', _PHASES)
    if any(not _valid_hour(hour) for hour in phases.values()):
        raise ValueError('world.phase_hours entries must be integers from 0 through 23')
    return {**raw, **_boolean_settings(raw, _WORLD_SWITCHES, 'world')}


def load_configs(root):
    """Return (profile with repo settings, study, public world, normalized appearance)."""
    directory = Path(root) / 'config'
    profile = _normalize_profile(_read_public(directory, 'profile'))
    repos = _normalize_repos(_read_public(directory, 'repos'))
    study = _normalize_study(_read_public(directory, 'study'))
    world = _normalize_world(_read_public(directory, 'world'))
    appearance = normalize_appearance(_read_public(directory, 'appearance'))
    return {**profile, **repos}, study, world, appearance
