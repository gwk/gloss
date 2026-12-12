# Themes

`gloss-black.py` defines the gloss-black palette and writes it into each application's checked-in settings file:
* Zed: `zed/gloss/themes/gloss-black.json`
* Apple Terminal: `themes/apple-terminal.json`

Only the palette's keys are rewritten; edit other settings in those files directly.

Run these from this directory:
* `just gen`: rewrite the colors after changing the palette.
* `just validate`: check that Terminal profiles have the structure the generator expects.
* `just install-terminal`: write the profile into Terminal's preferences, replacing any existing copy. Restart Terminal afterwards.
* `just seed-terminal [profile]`: replace the Terminal JSON with a copy of a profile from the current user's preferences.

See the module docstring of `gloss-black.py` for the design.
