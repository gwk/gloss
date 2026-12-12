#!/usr/bin/env python3
# Dedicated to the public domain under CC0: https://creativecommons.org/publicdomain/zero/1.0/.

'''
Generate the gloss-black color theme for each supported application.

The palette is defined once here. Each target is a checked-in settings file that the generator rewrites in place,
replacing only the keys that the palette owns; everything else in the file is left as is.
Changes to the generated colors therefore show up in the git diff of the settings files.

Apple Terminal profiles are binary plists containing NSKeyedArchiver blobs, so the checked-in form is JSON
with colors as hex strings and the font as a name and size. `install-terminal` converts it to a profile and writes it
into the current user's Terminal preferences; `build-terminal` writes a standalone `.terminal` file instead.
'''

import json
import plistlib
from dataclasses import dataclass
from functools import cache
from os import listdir
from os.path import dirname, join as path_join
from plistlib import UID
from subprocess import run as run_proc
from sys import stderr
from tempfile import TemporaryDirectory
from typing import Any, ClassVar, get_args, Literal, Self

from pithy.cmdparse import Cmd, opt, pos, sub
from pithy.transtruct import Transtructor, TranstructorInputError


def main() -> None:
  GlossBlack.main(prog='gloss-black.py')


repo_dir = dirname(dirname(__file__))


# Palette.

@dataclass(frozen=True)
class Color:
  'An opaque sRGB color.'
  r:int
  g:int
  b:int

  @classmethod
  def hex(cls, s:str) -> Self:
    'Parse `#RRGGBB`.'
    if len(s) != 7 or s[0] != '#': raise ValueError(f'invalid hex color: {s!r}')
    return cls(int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))

  @property
  def hex6(self) -> str:
    return f'#{self.r:02X}{self.g:02X}{self.b:02X}'

  @property
  def hex8(self) -> str:
    return self.hex6 + 'FF'

  @property
  def fractions(self) -> tuple[float,float,float]:
    return (self.r/255, self.g/255, self.b/255)


type AnsiName = Literal['black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white']
type AnsiVariant = Literal['normal', 'bright', 'dim']
type UiRole = Literal['background', 'text', 'text_bold', 'text_dim', 'cursor', 'selection']
type Role = UiRole | tuple[AnsiName,AnsiVariant]
'''
A palette role is either a named interface role or an ANSI color and variant.
Targets map roles to their own setting keys.
'''

ansi_names:tuple[AnsiName,...] = ('black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white')


def ansi_key_roles(fmt:str, prefixes:dict[AnsiVariant,str], capitalize:bool=False) -> dict[str,Role]:
  '''
  Map setting keys to ANSI roles for each name and variant.
  `fmt` is a format string with `prefix` and `name` fields; `prefixes` gives the key prefix for each variant a target supports.
  '''
  return {fmt.format(prefix=prefix, name=(name.capitalize() if capitalize else name)): (name, variant)
    for name in ansi_names for variant, prefix in prefixes.items()}


def _ansi(normal:str, bright:str, dim:str) -> dict[AnsiVariant,Color]:
  return {'normal': Color.hex(normal), 'bright': Color.hex(bright), 'dim': Color.hex(dim)}


# Normal colors are true to their names, adjusted for legibility against the black background.
# Bright colors are lighter tints; bright black is the conventional gray. Dim colors are only used by some targets.
# White follows the terminal convention that third party tools expect: normal white matches the default text color,
# and bright white matches bold text.
ansi_palette:dict[AnsiName,dict[AnsiVariant,Color]] = {
  'black':   _ansi('#000000', '#808080', '#000000'),
  'red':     _ansi('#FF3030', '#FF8080', '#902020'),
  'green':   _ansi('#30E030', '#90FF90', '#208020'),
  'yellow':  _ansi('#F0F000', '#FFFF90', '#808000'),
  'blue':    _ansi('#4060FF', '#90A0FF', '#2030A0'),
  'magenta': _ansi('#F030F0', '#FF90FF', '#802080'),
  'cyan':    _ansi('#00F0F0', '#90FFFF', '#008080'),
  'white':   _ansi('#D0D0D0', '#FFFFFF', '#808080'),
}

ui_palette:dict[UiRole,Color] = {
  'background': Color.hex('#000000'),
  'text':       Color.hex('#D0D0D0'),
  'text_bold':  Color.hex('#FFFFFF'),
  'text_dim':   Color.hex('#808080'),
  'cursor':     Color.hex('#A0A0A0'),
  'selection':  Color.hex('#404040'),
}


def color_for(role:Role) -> Color:
  if isinstance(role, tuple):
    name, variant = role
    return ansi_palette[name][variant]
  return ui_palette[role]


# Targets.

class Target:
  '''
  A checked-in settings file containing generated colors.
  Subclasses map palette roles to setting keys and rewrite the file text.
  '''
  name:ClassVar[str]
  path:ClassVar[str] # Relative to the repository root.

  def render(self, text:str) -> str:
    'Return the updated file text.'
    raise NotImplementedError


class ZedTarget(Target):
  name = 'zed'
  path = 'zed/gloss/themes/gloss-black.json'
  theme_name = 'gloss-black'

  key_roles:dict[str,Role] = {
    'terminal.background': 'background',
    'terminal.foreground': 'text',
    'terminal.bright_foreground': 'text_bold',
    'terminal.dim_foreground': 'text_dim',
    **ansi_key_roles('terminal.ansi.{prefix}{name}', {'normal': '', 'bright': 'bright_', 'dim': 'dim_'}),
  }

  def render(self, text:str) -> str:
    doc = json.loads(text)
    themes = [t for t in doc['themes'] if t['name'] == self.theme_name]
    if len(themes) != 1: raise ValueError(f'{self.path}: expected one theme named {self.theme_name!r}.')
    style = themes[0]['style']
    for key, role in self.key_roles.items():
      style[key] = color_for(role).hex8
    return json.dumps(doc, indent=2) + '\n'


class AppleTerminalTarget(Target):
  name = 'apple-terminal'
  path = 'themes/apple-terminal.json'
  profile_name = 'Gloss Black'

  key_roles:dict[str,Role] = {
    'BackgroundColor': 'background',
    'TextColor': 'text',
    'TextBoldColor': 'text_bold',
    'CursorColor': 'cursor',
    'SelectionColor': 'selection',
    **ansi_key_roles('ANSI{prefix}{name}Color', {'normal': '', 'bright': 'Bright'}, capitalize=True),
  }

  def render(self, text:str) -> str:
    doc = json.loads(text)
    doc['name'] = self.profile_name
    for key, role in self.key_roles.items():
      doc[key] = color_for(role).hex6
    return format_json(doc)


targets:tuple[Target,...] = (ZedTarget(), AppleTerminalTarget())


# Commands.

class GlossBlack(Cmd):
  'Generate and validate the gloss-black theme for each target application.'
  cmd:Gen|Validate|SeedTerminal|BuildTerminal|InstallTerminal = sub()


class Gen(Cmd):
  'Rewrite the generated colors in each checked-in target file.'

  def run(self) -> None:
    for target in targets:
      path = path_join(repo_dir, target.path)
      with open(path) as f: text = f.read()
      updated = target.render(text)
      if updated == text:
        print(f'{target.name}: {target.path}: unchanged.')
        continue
      with open(path, 'w') as f: f.write(updated)
      print(f'{target.name}: {target.path}: updated.')


class Validate(Cmd):
  '''
  Validate that Apple Terminal profiles have the structure that this generator expects.
  Checks the system profiles bundled with Terminal, the checked-in profile, any given preference exports,
  and the current user's Terminal preferences if they are readable.
  '''
  prefs:list[str] = opt(default_factory=list, doc='A plist exported by `defaults export com.apple.Terminal`. Repeatable.')

  def run(self) -> None:
    for name in sorted(listdir(terminal_initial_settings_dir)):
      if not name.endswith('.terminal'): continue
      path = path_join(terminal_initial_settings_dir, name)
      with open(path, 'rb') as f: raw = plistlib.load(f)
      check_profile(f'system: {name}', raw)

    raw_profile = build_terminal_profile(load_terminal_json())
    profile = check_profile(f'checked-in: {AppleTerminalTarget.path}', raw_profile)
    for key, role in AppleTerminalTarget.key_roles.items():
      decoded = profile.colors[key].srgb_hex # type: ignore[index]
      if decoded != color_for(role).hex6:
        raise SystemExit(f'error: {key}: round trip mismatch: {decoded} != {color_for(role).hex6}.')

    for path in self.prefs:
      with open(path, 'rb') as f: check_prefs(f'export: {path}', plistlib.load(f))

    try: raw_prefs = export_live_prefs()
    except DefaultsError as e: print(f'live: skipped; {e}', file=stderr)
    else:
      if 'Window Settings' in raw_prefs: check_prefs('live', raw_prefs)
      else: print('live: skipped; the current user has no Terminal profiles.', file=stderr)


class SeedTerminal(Cmd):
  '''
  Create the checked-in Apple Terminal JSON from a profile in a preferences export.
  Colors are dropped, because `gen` writes all of the colors that the palette owns.
  '''
  prefs:str = pos(doc='A plist exported by `defaults export com.apple.Terminal`.')
  profile:str = opt(default='Basic', doc='The name of the profile to copy.')

  def run(self) -> None:
    with open(self.prefs, 'rb') as f: raw_prefs = plistlib.load(f)
    check_prefs(self.prefs, raw_prefs)
    raw = raw_prefs['Window Settings'][self.profile]
    doc:dict[str,Any] = {}
    for key, val in raw.items():
      if key.endswith('Color'): continue
      if key == 'Font':
        font:NSFont = ttor.transtruct(NSFont, val)
        doc[key] = {'name': font.NSName, 'size': font.NSSize, 'flags': font.NSfFlags}
      elif isinstance(val, bytes): raise SystemExit(f'error: {key}: unsupported binary value.')
      else: doc[key] = val
    doc = json.loads(AppleTerminalTarget().render(format_json(doc)))
    path = path_join(repo_dir, AppleTerminalTarget.path)
    with open(path, 'w') as f: f.write(format_json(doc))
    print(f'wrote: {AppleTerminalTarget.path}')


class BuildTerminal(Cmd):
  'Convert the checked-in Apple Terminal JSON to a `.terminal` profile.'
  out:str = pos(doc='Output path, e.g. `Gloss Black.terminal`.')

  def run(self) -> None:
    raw = build_terminal_profile(load_terminal_json())
    check_profile(self.out, raw)
    with open(self.out, 'wb') as f: plistlib.dump(raw, f, fmt=plistlib.FMT_BINARY)
    #^ Binary, because the key bindings contain control characters that XML plists cannot represent.


class InstallTerminal(Cmd):
  '''
  Write the checked-in Apple Terminal profile into the current user's Terminal preferences.
  An existing profile of the same name is replaced; all other preferences are left as they are.
  Terminal reads its profiles at launch, so the change takes effect when Terminal is restarted.
  '''

  def run(self) -> None:
    name = AppleTerminalTarget.profile_name
    raw = build_terminal_profile(load_terminal_json())
    check_profile(f'checked-in: {AppleTerminalTarget.path}', raw)
    try:
      prefs = export_live_prefs()
      profiles = prefs.setdefault('Window Settings', {})
      action = 'replaced' if name in profiles else 'added'
      profiles[name] = raw
      import_live_prefs(prefs)
      if export_live_prefs().get('Window Settings', {}).get(name) != raw:
        raise DefaultsError('`defaults import` reported success but the profile was not stored.')
        #^ Observed when the process is sandboxed and cannot write preferences.
    except DefaultsError as e: raise SystemExit(f'error: {e}') from e
    print(f'{action} Terminal profile {name!r}.')
    print('note: restart Terminal to load it. Editing profiles in Terminal settings before restarting will discard it.')


# Apple Terminal preferences access.

terminal_domain = 'com.apple.Terminal'


class DefaultsError(Exception):
  'The `defaults` tool failed.'


def export_live_prefs() -> dict[str,Any]:
  'Return the Terminal preferences of the current user.'
  with TemporaryDirectory() as tmp_dir:
    path = path_join(tmp_dir, 'prefs.plist')
    run_defaults('export', terminal_domain, path)
    #^ Exported to a file, which is binary; export to stdout is XML, which cannot represent the control characters in key bindings.
    with open(path, 'rb') as f: prefs = plistlib.load(f)
  if not isinstance(prefs, dict): raise DefaultsError(f'expected the {terminal_domain} preferences to be a dictionary.')
  return prefs


def import_live_prefs(prefs:dict[str,Any]) -> None:
  'Write the Terminal preferences of the current user.'
  with TemporaryDirectory() as tmp_dir:
    path = path_join(tmp_dir, 'prefs.plist')
    with open(path, 'wb') as f: plistlib.dump(prefs, f, fmt=plistlib.FMT_BINARY)
    run_defaults('import', terminal_domain, path)


def run_defaults(*args:str) -> None:
  res = run_proc(['defaults', *args], capture_output=True)
  if res.returncode != 0: raise DefaultsError(f'`defaults {args[0]}` failed: {res.stderr.decode().strip()}')


# Apple Terminal profile encoding.

terminal_initial_settings_dir = '/System/Applications/Utilities/Terminal.app/Contents/Resources/Initial Settings'
srgb_icc_path = '/System/Library/ColorSync/Profiles/sRGB Profile.icc'

expected_profile_version = 2.09
'The `ProfileCurrentVersion` that this generator was written against; newer versions produce a warning.'

ns_color_space_calibrated_rgb = 1
ns_color_space_device_rgb = 2
ns_color_space_gray = 3
ns_color_space_id_srgb = 7 # The `NSID` that Terminal's own profiles use for an embedded sRGB profile.


def load_terminal_json() -> dict[str,Any]:
  with open(path_join(repo_dir, AppleTerminalTarget.path)) as f: doc = json.load(f)
  if not isinstance(doc, dict): raise ValueError(f'{AppleTerminalTarget.path}: expected a JSON object.')
  return doc


def build_terminal_profile(doc:dict[str,Any]) -> dict[str,Any]:
  'Convert the JSON profile to its plist form.'
  raw:dict[str,Any] = {}
  for key, val in doc.items():
    if key.endswith('Color'): raw[key] = archive_srgb_color(Color.hex(val))
    elif key == 'Font': raw[key] = archive_font(val['name'], val['size'], val['flags'])
    else: raw[key] = val
  return raw


def archive_srgb_color(color:Color) -> bytes:
  icc = srgb_icc()
  components = ' '.join(f'{c:.10g}' for c in color.fractions)
  return keyed_archive([
    {'$class': UID(5), 'NSColorSpace': ns_color_space_calibrated_rgb, 'NSComponents': f'{components} 1'.encode(),
      'NSRGB': f'{components}\0'.encode(), 'NSCustomColorSpace': UID(2), 'NSLinearExposure': b'1'},
    {'$class': UID(4), 'NSID': ns_color_space_id_srgb, 'NSICC': UID(3)},
    icc,
    {'$classname': 'NSColorSpace', '$classes': ['NSColorSpace', 'NSObject']},
    {'$classname': 'NSColor', '$classes': ['NSColor', 'NSObject']},
  ])


@cache
def srgb_icc() -> bytes:
  'The system sRGB ICC profile, which each archived color embeds.'
  with open(srgb_icc_path, 'rb') as f: return f.read()


def archive_font(name:str, size:float, flags:int) -> bytes:
  return keyed_archive([
    {'$class': UID(3), 'NSName': UID(2), 'NSSize': float(size), 'NSfFlags': flags},
    name,
    {'$classname': 'NSFont', '$classes': ['NSFont', 'NSObject']},
  ])


def keyed_archive(objects:list[Any]) -> bytes:
  'Return a binary NSKeyedArchiver plist whose root is the first of `objects`.'
  archive = {'$archiver': 'NSKeyedArchiver', '$version': 100000, '$top': {'root': UID(1)}, '$objects': ['$null', *objects]}
  return plistlib.dumps(archive, fmt=plistlib.FMT_BINARY)


def unarchive(blob:bytes) -> tuple[str,dict[str,Any]]:
  '''
  Decode a binary NSKeyedArchiver plist into the root class name and a plain dict of its fields.
  References to other objects are resolved recursively; the class names of nested objects are dropped.
  '''
  archive = plistlib.loads(blob)
  if archive.get('$archiver') != 'NSKeyedArchiver': raise ValueError(f'not a keyed archive: {archive.get("$archiver")!r}')
  objects = archive['$objects']

  def resolve(val:Any) -> Any:
    if isinstance(val, UID):
      obj = objects[val.data]
      if obj == '$null': return None
      if isinstance(obj, dict): return {k: resolve(v) for k, v in obj.items() if k != '$class'}
      return obj
    return val

  root_obj = objects[archive['$top']['root'].data]
  class_name = objects[root_obj['$class'].data]['$classname']
  return class_name, resolve(archive['$top']['root'])


# Validation structures.

ttor = Transtructor(strict=True, sensitive=False)


@dataclass(frozen=True)
class NSColorSpaceArchive:
  NSID:int|None = None
  NSSpaceID:int|None = None
  NSICC:bytes|None = None
  NSModel:int|None = None


@dataclass(frozen=True)
class NSColor:
  NSColorSpace:int
  NSRGB:bytes|None = None
  NSWhite:bytes|None = None
  NSComponents:bytes|None = None
  NSCustomColorSpace:NSColorSpaceArchive|None = None
  NSLinearExposure:bytes|None = None

  @property
  def srgb_hex(self) -> str|None:
    'The hex value of an sRGB color, or None for other color spaces.'
    cs = self.NSCustomColorSpace
    if self.NSColorSpace != ns_color_space_calibrated_rgb or cs is None or cs.NSID != ns_color_space_id_srgb: return None
    assert self.NSComponents is not None
    r, g, b, _a = (round(float(s) * 255) for s in self.NSComponents.decode().split())
    return Color(r, g, b).hex6


@dataclass(frozen=True)
class NSFont:
  NSName:str
  NSSize:float
  NSfFlags:int


type TerminalColorKey = Literal['ANSIBlackColor', 'ANSIBlueColor', 'ANSIBrightBlackColor', 'ANSIBrightBlueColor',
  'ANSIBrightCyanColor', 'ANSIBrightGreenColor', 'ANSIBrightMagentaColor', 'ANSIBrightRedColor', 'ANSIBrightWhiteColor',
  'ANSIBrightYellowColor', 'ANSICyanColor', 'ANSIGreenColor', 'ANSIMagentaColor', 'ANSIRedColor', 'ANSIWhiteColor',
  'ANSIYellowColor', 'BackgroundColor', 'CursorColor', 'SelectionColor', 'TextBoldColor', 'TextColor']


assert set(get_args(TerminalColorKey.__value__)) == set(AppleTerminalTarget.key_roles)
#^ `seed-terminal` drops every validated color key and `gen` restores only the palette's keys, so the two sets must match.


@dataclass(frozen=True)
class TerminalProfile:
  '''
  The parts of a Terminal profile that the generator depends on.
  Color and font blobs are decoded; all other settings pass through in `other`.
  '''
  name:str
  type:Literal['Window Settings']
  colors:dict[TerminalColorKey,NSColor]
  Font:NSFont|None
  other:dict[str,bool|int|float|str|bytes|dict[str,str]]


@dataclass(frozen=True)
class TerminalPrefs:
  'The parts of the `com.apple.Terminal` preferences domain that the generator depends on.'
  window_settings:dict[str,TerminalProfile]
  default_window_settings:str
  startup_window_settings:str


def _prefigure_archive(class_:type) -> None:
  'Register a prefigure that decodes a keyed archive blob into the fields of `class_`.'
  @ttor.prefigure(class_)
  def prefigure(desired:Any, val:Any, ctx:Any) -> Any:
    if not isinstance(val, bytes): return val
    class_name, fields = unarchive(val)
    if class_name != class_.__name__: raise ValueError(f'expected archived {class_.__name__}; received {class_name}.')
    return fields

_prefigure_archive(NSColor)
_prefigure_archive(NSFont)


@ttor.prefigure(TerminalProfile)
def _prefigure_profile(desired:Any, raw:Any, ctx:Any) -> dict[str,Any]:
  'Group the color settings and the settings that pass through.'
  doc:dict[str,Any] = {'name': None, 'type': None, 'colors': {}, 'Font': None, 'other': {}}
  for key, val in raw.items():
    if key.endswith('Color'): doc['colors'][key] = val
    elif key in ('name', 'type', 'Font'): doc[key] = val
    else: doc['other'][key] = val
  return doc


@ttor.prefigure(TerminalPrefs)
def _prefigure_prefs(desired:Any, raw:Any, ctx:Any) -> dict[str,Any]:
  return {
    'window_settings': raw['Window Settings'],
    'default_window_settings': raw.get('Default Window Settings'),
    'startup_window_settings': raw.get('Startup Window Settings'),
  }


def check_profile(label:str, raw:dict[str,Any]) -> TerminalProfile:
  profile = transtruct_or_exit(label, TerminalProfile, raw)
  version = profile.other.get('ProfileCurrentVersion')
  if isinstance(version, float) and version > expected_profile_version:
    print(f'{label}: warning: ProfileCurrentVersion is {version}; expected {expected_profile_version}.', file=stderr)
  print(f'{label}: ok.')
  return profile


def check_prefs(label:str, raw:dict[str,Any]) -> TerminalPrefs:
  prefs = transtruct_or_exit(label, TerminalPrefs, raw)
  print(f'{label}: ok; {len(prefs.window_settings)} profiles; default: {prefs.default_window_settings!r}.')
  return prefs


def transtruct_or_exit[T](label:str, class_:type[T], raw:Any) -> T:
  try: return ttor.transtruct(class_, raw)
  except TranstructorInputError as e:
    print(f'{label}: error: unexpected structure: {e}', file=stderr)
    for note in getattr(e, '__notes__', ()): print(f'  {note}', file=stderr)
    raise SystemExit(1) from e


def format_json(doc:dict[str,Any]) -> str:
  return json.dumps(doc, indent=2, sort_keys=True) + '\n'


if __name__ == '__main__': main()
