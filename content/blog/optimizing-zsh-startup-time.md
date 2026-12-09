+++
title = "Speeding up zsh for me and my agents"
slug = "how-i-optimized-my-zsh-startup-time"
date = "2026-05-11"
lastmod = "2026-12-09"
description = "Two audits of my zsh config, seven months apart. The first got a new terminal to about 200 ms, and tools I added later pushed it back to 261 ms. The second got it to 42 ms, and agent shells now skip everything meant for a person."
tags = ["shell", "performance", "harness"]
+++

I first published this post in May and rewrote it in December 2026. In May I audited my zsh config and made eight changes. By December, tools I had added since then had pushed startup back up to 261 ms, and it turned out most of the shells on my machine weren't started by me.

Round one is the May audit, with corrections where it was wrong. Round two is the December audit, with real numbers and a config that treats my coding agents differently from me.

## Round one, May: the shell I type into

My zsh prompt was taking close to a second to appear on a fresh terminal. Not catastrophic. But you feel it every time tmux spawns a new pane, and for me that is constantly. The config had grown for years, one `eval` and one plugin at a time, and nobody had been auditing it, least of all me.

What follows is the audit, and the eight things I changed. The savings I give for each change are estimates I made at the time. Round two has measured numbers.

### Measure first

Before I touched anything, I measured. Two tools did the work:

```zsh
# Cold-start benchmark (run a few times, watch the variance):
for i in {1..5}; do time zsh -i -c exit; done

# In-shell flamegraph:
#   1. Uncomment `zmodload zsh/zprof` at the top of .zshrc
#   2. Add `zprof` at the bottom
#   3. Open a new shell
zprof | head -40
```

`zprof` prints which functions are burning time, sorted by self-time and call count. In May I thought that was enough to stop guessing. It wasn't, and round two explains why.

### 1. Stop forking `brew --prefix` five times per shell

My macOS config had this:

```zsh
export PATH=$(brew --prefix coreutils)/libexec/gnubin:$PATH
export PATH=$(brew --prefix findutils)/libexec/gnubin:$PATH
export PATH=$(brew --prefix gnu-sed)/libexec/gnubin:$PATH
export PATH=$(brew --prefix grep)/libexec/gnubin:$PATH
export PATH=$(brew --prefix curl)/bin:$PATH
```

Five forks of `brew`, which is a Ruby program, on every shell, just to resolve paths that always end up under `${HOMEBREW_PREFIX}/opt/<formula>` anyway. Each fork is about 35 ms on Apple Silicon, so that is roughly 180 ms gone before I have typed a single character.

Fix:

```zsh
_brew_opt="${HOMEBREW_PREFIX:-/opt/homebrew}/opt"
[ -d "$_brew_opt" ] || _brew_opt="/usr/local/opt"
export PATH="$_brew_opt/coreutils/libexec/gnubin:$_brew_opt/findutils/libexec/gnubin:$_brew_opt/gnu-sed/libexec/gnubin:$_brew_opt/grep/libexec/gnubin:$_brew_opt/curl/bin:$PATH"
unset _brew_opt
```

A path-prefix lookup costs nothing. The `/usr/local/opt` fallback is there for Intel macOS, where `HOMEBREW_PREFIX` may be unset, for example in bash without `brew shellenv`.

Saves about 180 ms.

### 2. Defer plugins with zinit's `wait` ice

If you use a plugin manager, this is probably the biggest single win on the table. Syntax highlighting, autosuggestions, history-substring-search, completion add-ons: none of these need to load before the first prompt renders. They only need to be there by the time you type something.

With [zinit](https://github.com/zdharma-continuum/zinit)'s `wait` ice, you defer them until after the first prompt:

```zsh
zinit wait lucid light-mode for \
    atinit"ZINIT[COMPINIT_OPTS]=-C; zicompinit; zicdreplay" \
        zdharma-continuum/fast-syntax-highlighting \
    atload"_zsh_autosuggest_start" \
        zsh-users/zsh-autosuggestions \
    blockf atpull'zinit creinstall -q .' \
        zsh-users/zsh-completions \
    atload"bindkey '^[[A' history-substring-search-up; bindkey '^[[B' history-substring-search-down" \
        zsh-users/zsh-history-substring-search \
    wfxr/forgit
```

The `atinit` ice on the first plugin runs `compinit` once and replays cached completions via `zicdreplay`. One `compinit` covers every turbo-loaded plugin. The `atload"_zsh_autosuggest_start"` line re-initializes autosuggestions after deferred loading. Without it the plugin silently no-ops, which took me an embarrassing amount of time to work out.

Saves 100-300 ms.

### 3. Compile `.zcompdump` to bytecode

`compinit` parses thousands of completion functions on every startup. Compiling its dump file to bytecode means subsequent shells skip the parser:

```zsh
zcompdump="${ZDOTDIR:-$HOME}/.zcompdump"
[[ -s "$zcompdump" && (! -s "${zcompdump}.zwc" || "$zcompdump" -nt "${zcompdump}.zwc") ]] \
    && zcompile "$zcompdump"
```

It recompiles only when the source is newer than the cached `.zwc`. Saves 30-80 ms.

### 4. Pick one version manager

I had both `fnm` and `mise` active, which is one more than anyone needs. Mise manages everything I actually use, Node, Python, Go; `fnm env` in `.zshrc` was a leftover that nothing depended on. Deleting it saved another 30-80 ms per shell.

Mise itself has a second optimization, `--shims` mode:

```zsh
eval "$(~/.local/bin/mise activate zsh --shims)"
```

Default `mise activate` installs a `precmd` hook that runs on every prompt to keep tool versions in sync with `.mise.toml`. Shim mode replaces that hook with symlinks on `PATH` that resolve the right version the first time you call each tool. That is about 17 ms saved at startup, paid back as 10-30 ms on the first invocation per shell. For interactive use it is a fine trade.

In December I dropped the `eval` too. With `--shims`, `mise activate zsh` prints a single line that puts the shims directory on `PATH`, so I wrote that line into my config myself.

### 5. Cache the slow `eval`s

A lot of tools want you to run `eval "$(tool init zsh)"` at startup. Each one forks the tool, runs its setup, and pipes the result back. You pay that cost every shell, even though the output rarely changes between runs.

A small helper fixes it:

```zsh
_cache_eval() {
  local name=$1; shift
  local cache=~/.zsh/cache/$name.zsh
  [[ -s $cache && $cache -nt ${commands[$1]:-/dev/null} ]] \
    || { mkdir -p ~/.zsh/cache; "$@" > $cache; }
  source $cache
}
_cache_eval zoxide zoxide init zsh --cmd j
_cache_eval uv     uv generate-shell-completion zsh
```

The `$cache -nt ${commands[$1]:-/dev/null}` test compares mtimes. When brew or mise upgrades the binary, the cache invalidates on its own. No stale-cache surprises after a `brew upgrade`.

{{< diagram name="eval-cache" alt="Shell 1 runs the tool and writes the cache; shell 2 only reads it; after the binary is upgraded, shell 3 runs the tool and writes the cache again." >}}
Box widths are illustrative, not timings.
{{< /diagram >}}

Here is the embarrassing part. This post presented the helper as done, but my notes from that day list it as not applied yet, and I never went back to it. Every `eval` above kept running on every shell until December. I also said to leave `starship init zsh` alone because it was fast. It cost 16 ms. Round two has the version I actually use.

### 6. Audit plugins; cut what you don't use

I was loading the [Oh My Zsh git plugin](https://github.com/ohmyzsh/ohmyzsh/tree/master/plugins/git) via zinit's snippet feature. The plugin ships roughly 150 aliases.

So I grepped my last few months of shell history against its alias list. Five OMZ-only aliases came back: `gsw`, `glo`, `gf`, `gclean`, `gss`. Everything else I either did not use or had already redefined to my own taste. I copied those five into `shell/.aliases` and dropped the `OMZP::git` snippet from zinit.

There is a second reason to do this, and it has nothing to do with startup time. Because the OMZ plugin loaded in turbo mode, after my eager `shell/.aliases`, it was quietly overwriting aliases I had defined myself. My `gc='git commit -m'` was getting clobbered to `git commit --verbose`, and `gg='lazygit'` to `git gui`. The plugin "worked" because turbo-loaded aliases land before you type, but the behavior was not the one I had configured. Dropping the plugin put my own aliases back in charge.

While I was at it I found `zsh/.zsh/plugins/git/git.plugin.zsh` in my dotfiles, 150 lines of git aliases, sourced from nowhere. Years of dead code I had been carrying around. Gone.

### 7. Move PATH and env to `.zshenv`

`.zshrc` runs only for interactive shells. If you set `PATH` there, then cron jobs, `zsh -c "command"` invocations, and IDE-spawned non-interactive shells do not see your tools. That is how you end up burning half a day on "works in my terminal, breaks in CI."

The right home is `.zshenv`, which runs for every zsh invocation:

```zsh
# ~/.zshenv
export PNPM_HOME="$HOME/Library/pnpm"

typeset -U path PATH    # auto-dedupe
path=(
  "$HOME/.local/bin"
  "$PNPM_HOME"
  $path
)

[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
```

`typeset -U path PATH` ties the `path` array to the `PATH` scalar and deduplicates automatically. No more 8 KB `PATH` strings with the same entry six times because nested shells kept prepending.

This is not a cold-start win, since `.zshenv` still runs. It is a correctness fix. A shorter `PATH` does make command lookups faster, so you get a little of both.

### 8. Fix the things you didn't know were broken

While I was in there, `zprof` and a slow re-read of the config surfaced a stack of small bugs that had nothing to do with cold start. They were just wrong:

- `~/.profile` was being sourced twice, once from `.zshrc` and once from `.zshenv`. 20-80 ms of pure waste.
- `compinit`'s cache-staleness check had inverted-looking logic and a misleading comment. It happened to do the right thing, but only by accident.
- `zsh/.zsh/lib/completions.zsh` referenced `$ZSH`, an Oh My Zsh leftover that was unset in my setup. The completion cache-path was silently expanding to `/cache/`, the filesystem root. Nothing got written there because the directory was not writable, so completions had no cache at all. Caching had quietly been off the whole time.
- `compdef` calls from eager tool initializations were arriving _before_ turbo-mode `compinit` had run, so completions for those tools were not registering. I fixed it with a small shim that queues the calls until `compinit` is ready:

```zsh
if ! (( ${+functions[compdef]} )); then
  typeset -ga __deferred_compdefs
  compdef() { __deferred_compdefs+=("${(j: :)@}") }
fi
```

Then in the turbo block's `atinit`, after `zicompinit; zicdreplay`:

```zsh
(( ${#__deferred_compdefs} )) && \
  for c in "${__deferred_compdefs[@]}"; do eval "compdef $c"; done
unset __deferred_compdefs
```

None of those moved the startup number. They were still bugs, and now they are not.

### What round one estimated

| Change | Savings |
| --- | ---: |
| Stop forking `brew --prefix` × 5 | ~180 ms |
| Defer plugins with `zinit wait` | 100–300 ms |
| Cache remaining `eval`s | 50–100 ms |
| Compile `.zcompdump` | 30–80 ms |
| Drop `fnm` (mise covers it) | 30–80 ms |
| **Total** | **~400–700 ms** |

I ended round one by saying that under 200 ms was doable. In December I checked out the May config and timed it with today's tools: 199 ms, so that held. The config as it stood in December took 261 ms. bun's installer had added a completion line two weeks after this post (31 ms), clove's init came in November (17 ms), and smaller additions made up the rest. The cached `eval`s, one of the five rows above, never happened.

## Round two, December: my agents start most of my shells

In December, Cody Brouwers posted his own zsh audit:

{{< quote author="Cody Brouwers" url="https://x.com/codybrouwers/status/2130522198469185853" context="on X" >}}
Realized I barely touch the terminal anymore, so I audited my zsh setup. In November I ran only 145 terminal commands while my agents ran 56,000, and all the random stuff I had installed in my shell config was slowing them down
{{< /quote >}}

He uninstalled most of his shell tools and got interactive startup from 252 ms to 15 ms. I wanted to know if my numbers looked like his.

### Count who starts your shells

For me, I counted the commands in `~/.zsh_history`. For the agents, I counted the shell commands in the session logs of the three I use: [pi](https://github.com/badlogic/pi-mono), Claude Code and Codex.

| Month | Me | pi | Claude Code | Codex |
| --- | ---: | ---: | ---: | ---: |
| May | 5,101 | 2,296 | 0 | 0 |
| June | 698 | 8,266 | 0 | 0 |
| July | 322 | 8,903 | 0 | 0 |
| August | 161 | 4,595 | 0 | 0 |
| September | 231 | 10,774 | 34 | 79 |
| October | 150 | 7,383 | 0 | 33 |
| November | 161 | 9,669 | 218 | 10 |

In May I still typed most of my commands. From June on, pi alone ran between 12 and 60 times as many as I did. In November I typed 161 and the agents ran 9,897. My numbers looked a lot like Cody's.

### Find out what each agent reads

Cody's fix was about startup time. Mine needed more than that, because each of my agents loads a different part of the config.

- pi runs its commands in bash, so zsh startup costs it nothing. My pi settings have a `shellCommandPrefix` that greps every line starting with `alias` out of `~/.aliases` and evals it before each command.
- Claude Code sources `.zshrc` once per session, in a shell without a terminal. It writes the functions, aliases and options it finds to a snapshot file under `~/.claude/shell-snapshots/`, and every command it runs sources that file first. My snapshot was 3,862 lines long, with 106 of my aliases. Most of the lines were zinit's internals.
- Codex runs each command with `/bin/zsh -lc`. That is a login shell but not an interactive one, so it reads `.zshenv` and `.zprofile` and never reads `.zshrc`.

So for pi the problem was my aliases. For Claude Code it was all of `.zshrc`. For Codex it was `.zprofile`.

### Aliases that shadow real commands

Cody had aliased `ls` to eza and `du` to dust, and counted 1,897 crashes in his Claude Code logs. My aliases were milder and nothing crashed. Two of them still did damage, or could have.

The first was `alias ls="command ls --color"`. With no value, GNU `ls` reads `--color` as `--color=always`, so the color codes go into pipes and into whatever an agent reads. In 39 of Claude Code's 76 `ls` runs, the output came back with escape codes in it. pi got away with it by accident. Its prefix copies the alias line but not the `colorflag` variable the line uses, so in pi, `ls` ran with no flag at all.

The same alias was broken in my own terminal. `.aliases` ran before my macOS file put GNU coreutils on `PATH`. So the test for `--color` ran against BSD `ls`, failed, and picked BSD's `-G`. The alias then ran GNU `ls`, which reads `-G` as `--no-group`. `ls -l` in a new terminal had been hiding the group column, and I never noticed.

The second was `cc`. `cc` is the C compiler. In my config it meant `claude`, and I had just changed it to `claude --dangerously-skip-permissions`. An agent that ran `cc hello.c` would have started Claude Code with its permission checks off. The logs show that no agent did. I didn't want to wait for the first one.

`du -hs`, `df -h`, `grep --color=auto`, `w` for `cd ~/work`, and a few more were the same kind of problem: a short word that already names a real command.

### Stop at the terminal check

Agents need my `PATH` and environment. They don't need plugins, a prompt, completion, key bindings, aliases or functions. A person's shell has a terminal on standard input and output, and an agent's shell has neither. So after the `PATH` and env setup, `.zshrc` now stops for anything without a terminal:

```zsh
# Coding agents start zsh without a terminal. They need PATH and env,
# not plugins, prompt, completion or key bindings.
[[ -t 0 && -t 1 ]] || return 0
```

`~/.profile` has the same check before it sources `~/.aliases` and `~/.functions`, and so does my macOS file before its aliases. To test it, run `zsh -ic 'alias | wc -l' </dev/null`. Mine prints 2, which are zsh's own `run-help` and `which-command`. Claude Code's snapshot no longer has any of my aliases, and in its shell `type cc du ls` finds `/usr/bin/cc`, `/usr/bin/du` and `/bin/ls`.

pi doesn't read `.zshrc`, so the check never reaches it. Its prefix only matches lines that start with `alias`, so I moved the aliases that shadow real commands into an indented block:

```sh
if [ -t 1 ]; then
  alias cc='claude --dangerously-skip-permissions'
  alias du='du -hs'
  alias grep='grep --color=auto'
  alias w="cd ~/work"
  # ...and the rest that shadow a real command
fi
```

The indent hides them from pi's grep, and the test keeps them out of any other shell without a terminal. pi keeps my other 66 aliases.

`ls` now picks its flag from the `ls` that comes first on `PATH`, and uses `--color=auto`, which colors output only when it goes to a terminal.

Cody's fix sped his agents up. Mine mostly made them correct. pi never started zsh in the first place, and Codex runs too few commands for its 15 ms to add up. What changed is that every agent now gets the real `cc`, `du`, `grep` and `ls`.

### Measure with a terminal attached

The terminal check changes what `time zsh -i -c exit` measures. In a terminal you get the full startup. From a script, or from an agent asked to benchmark your shell, there is no terminal, so you time the short path. `script -q /dev/null zsh -i -c exit` gives zsh a pseudo-terminal from anywhere. I used a small Python script that does the same with `pty.openpty()`, ran each case 15 times, and took the median.

The May audit also trusted `zprof`. `zprof` times functions. Most of my startup was top-level `eval "$(tool init zsh)"` lines, which aren't functions, so `zprof` never showed them. This time I put a timestamp between the lines of a copy of `.zshrc`:

```zsh
zmodload zsh/datetime
typeset -F _t=$EPOCHREALTIME
_mark() {
  printf '%6.1f ms  %s\n' $(( (EPOCHREALTIME - _t) * 1000 )) "$1" >&2
  _t=$EPOCHREALTIME
}
# ...then `_mark 'line 92'` after each line of .zshrc
```

Here is where 232 ms of `.zshrc` went. The rest of the 261 ms was zsh itself and the files it reads first.

| Line in `.zshrc` | Time |
| --- | ---: |
| `eval "$(uv generate-shell-completion zsh)"` | 71 ms |
| `eval "$(wt config shell init zsh)"` | 32 ms |
| `source ~/.bun/_bun` | 31 ms |
| `source .../zinit.zsh` | 19 ms |
| `eval "$(clove shell-init zsh)"` | 17 ms |
| `eval "$(starship init zsh)"` | 16 ms |
| `source ~/.profile` | 14 ms |
| `source ~/.zsh/lib/completions.zsh` | 12 ms |
| `eval "$(mise activate zsh --shims)"` | 9 ms |
| `eval "$(zoxide init zsh --cmd j)"` | 5 ms |

### Fix the lines that cost the most

**uv, 71 ms.** `uv generate-shell-completion zsh` prints a completion function that starts with `#compdef uv`. I write it once to a file named `_uv` in a directory on `fpath`. compinit then loads it the first time I press Tab after `uv`, instead of every shell parsing it at startup. compinit runs with `-C` here and doesn't rescan `fpath`, so the helper deletes `.zcompdump` whenever it writes a new file.

**bun, 31 ms.** bun's installer adds `source ~/.bun/_bun` to `.zshrc`. That file runs `compinit` itself when compinit isn't loaded yet. Mine loads after the first prompt, so every new shell ran a full compinit and rewrote `.zcompdump`. I moved the `source` into the function that runs right after compinit.

**wt, clove, starship and zoxide, 70 ms together.** These now go through the cache helper from round one, which I finally call:

```zsh
_zsh_cache=${XDG_CACHE_HOME:-$HOME/.cache}/zsh
_cache_eval() {  # name binary generator-command
  local cache=$_zsh_cache/$1.zsh bin=${commands[$2]}
  [[ -n $bin ]] || return 0
  if [[ ! -s $cache || $bin -nt $cache || ~/.zshrc -nt $cache ]]; then
    mkdir -p $_zsh_cache
    eval "$3" >| $cache || { rm -f $cache; return 1; }
  fi
  source $cache
}
_cache_eval zoxide zoxide 'zoxide init zsh --cmd j'
_cache_eval wt wt 'command wt config shell init zsh'
```

It also rebuilds the cache when `.zshrc` is newer, so a changed generator command takes effect in the next shell. Two of the scripts ran their tool again while loading. clove's init ends with `source <(COMPLETE=zsh clove)`, and starship's sets `PROMPT2="$(starship prompt --continuation)"`. A plain cache would keep those calls, so for these two the generator runs them once and stores their output:

```zsh
_cache_eval clove clove 'command clove shell-init zsh | grep -v "COMPLETE=zsh"; COMPLETE=zsh command clove'
_cache_eval starship starship 'starship init zsh --print-full-init | grep -v "^PROMPT2="; print -r -- "PROMPT2=${(q)$(STARSHIP_SHELL=zsh starship prompt --continuation)}"'
```

Without `STARSHIP_SHELL=zsh`, starship prints `PROMPT2` without the `%{ %}` markers that tell zsh which characters take no space on screen. I compared the cached `PROMPT2` byte for byte with the one starship's own init sets.

**mise, 9 ms.** The single `PATH` line from round one.

**Homebrew, about 15 ms per login shell.** My `.zprofile` had `eval "$(/opt/homebrew/bin/brew shellenv)"`. Every terminal tab is a login shell, and so is every Codex command. I wrote out the lines `brew shellenv` prints. My first version dropped the one that adds `/opt/homebrew/share/zsh/site-functions` to `fpath`, and with it 58 completion files, `brew` and `gh` among them. Compare your copy with the real output line by line, and again after a Homebrew upgrade.

**Small forks.** `uname` became `$OSTYPE`, `whoami` became `$USER`, and `cat ~/.ssh/config | sed` became a zsh expansion. The prompt divider ran `printf` and `seq` before every prompt and now uses `${(l:width::─:)}`. I also ran `zcompile` on zinit's own files, which took zinit from 22 ms to 16 ms.

### Two bugs I caused on the way

My first terminal after these changes printed this:

```text
_prompt_divider:2: bad substitution
```

The divider used `${(l:${COLUMNS:-80}::─:)}`. The `:` in `:-80` ended the flag's argument early. The fix reads the width into a variable first:

```zsh
local width=${COLUMNS:-80}
printf '\e[38;5;238m%s\e[0m\n' "${(l:width::─:)}"
```

The second showed up after `source ~/.zshrc`:

```text
compdef: I need arguments
```

That was the replay loop from round one's item 8. I had moved it into a function and dropped the `(( ${#__deferred_compdefs} ))` guard. On a re-source the array is unset, and `"${__deferred_compdefs[@]}"` in quotes still gives one empty word, so the loop called `compdef` with nothing. Unquoted, an unset or empty array gives no words at all:

```zsh
for c in $__deferred_compdefs; do eval "compdef $c"; done
```

My test had driven a real interactive shell in a pseudo-terminal and waited for the plugins to load. Then it searched the output for "error" and "not found". Neither message has those words. A clean start prints the prompt and nothing else, so test for that.

### What round two measured

| Shell | Before | After |
| --- | ---: | ---: |
| New terminal tab, `zsh -l -i` | 277 ms | 45 ms |
| Interactive shell, `zsh -i` | 261 ms | 42 ms |
| `zsh -i` with no terminal, as Claude Code starts it | 261 ms | 13 ms |
| Codex command, `zsh -lc` | 24 ms | 9 ms |

That's on an M1 Pro. zsh with an empty config takes 15 ms to start in a terminal on the same machine. Agent shells now cost about the same as zsh with no config at all.

zinit is the largest cost left, about 16 of the 42 ms. Replacing it with plain clones and a small deferred loader would probably get a terminal near 25 ms. That's for round three.

## Doing this on your own config

Count who starts your shells. If agents run most of your commands, find out how each one loads your config. Some read `.zshrc`, some read `.zprofile`, and some only take your aliases.

Measure with a terminal attached, and measure per line. `time zsh -i -c exit` typed into a terminal is fine. `zprof` misses everything that isn't a function.

Put everything meant for a person behind `[[ -t 0 && -t 1 ]]`. Never alias over a real command name outside that check.

Defer what can be deferred. First-prompt latency is what you feel, and almost nothing has to load before you can type. Cache expensive `eval`s whose output only changes when the binary changes, and key the cache on the binary's mtime so upgrades invalidate it for you. Then check that your config actually calls the cache. Hardcode the constants: `brew --prefix coreutils` is always `${HOMEBREW_PREFIX}/opt/coreutils`.

Keep environment variables in `.zshenv`, not `.zshrc`. Future-you, debugging why something works in iTerm but not in a cron job, will be grateful.

After every change, start a real shell, and then source your config a second time. Both should print nothing but a prompt.

Measure again every few months. Installers add lines to `.zshrc` without asking, and bun's cost me 31 ms.

My dotfiles are at [github.com/theskumar/dotfiles](https://github.com/theskumar/dotfiles). `zsh/OPTIMIZATION.md` there is the running log of what is done and what is still open.
