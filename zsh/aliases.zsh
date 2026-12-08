# Dedicated to the public domain under CC0: https://creativecommons.org/publicdomain/zero/1.0/.

if [[ -o interactive ]]; then # Guard this to prevent Claude Code from getting tripped up with its weird shell setup.
  alias cp='cp -i' # confirm overwrites interactively.
  alias mv='mv -i' # confirm overwrites interactively.
  alias rm='rm -i' # confirm deletes interactively; encourages use of `del`.
fi

# Aliases for generated commands that are equivalent to simple commands.
[[ -f $GLOSS_DIR/zsh/aliases-generated.zsh ]] && source $GLOSS_DIR/zsh/aliases-generated.zsh
[[ -f $GLOSS_DIR/zsh/aliases-generated-platform.zsh ]] && source $GLOSS_DIR/zsh/aliases-generated-platform.zsh


alias venv-activate='source .venv/bin/activate'

# Zed's hidden `--classic` flag opens a new window for a directory unless that exact project root is already open,
# in which case it focuses the existing window. Files reuse the current window.
# The flag is undocumented and could be removed.
# Follow up: https://github.com/zed-industries/zed/pull/68018 (open as of 2026-12-08) adds a 'classic' setting
# for the CLI default open behavior. If it merges, use that setting instead and drop this alias.
alias zed='zed --classic'
