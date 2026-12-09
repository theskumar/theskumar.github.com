+++
title = "Speeding up zsh for me and my agents"
slug = "how-i-optimized-my-zsh-startup-time"
date = "2026-05-11"
lastmod = "2026-12-09"
description = "My coding agents now run 60 times as many shell commands as I do. What each agent loads from a zsh config, the check that keeps the interactive setup away from them, and the fixes that took a new terminal from 261 ms to 42 ms."
tags = ["shell", "performance", "harness"]
+++

In November I typed 161 commands into a terminal. My coding agents ran 9,897.

I first wrote this post in May, about making zsh start faster for me. By December, new tools had pushed a new terminal back to 261 ms, and most of the shells on my machine weren't mine. This is the rewrite.

The first half is for anyone whose agents run commands on their machine. It covers what each agent loads from your shell config, and how to keep your interactive setup away from them. The second half makes the terminal fast, biggest measured saving first. Corrections to the May version are at the end.

## Your agents run your shell config

Cody Brouwers got me counting:

{{< quote author="Cody Brouwers" url="https://x.com/codybrouwers/status/2130522198469185853" context="on X" >}}
Realized I barely touch the terminal anymore, so I audited my zsh setup. In November I ran only 145 terminal commands while my agents ran 56,000, and all the random stuff I had installed in my shell config was slowing them down
{{< /quote >}}

He uninstalled most of his shell tools and got interactive startup from 252 ms to 15 ms. I wanted to know if my numbers looked like his.

### Count who starts your shells

My `.zshrc` sets `EXTENDED_HISTORY`, so `~/.zsh_history` has a timestamp on every command. The agents keep their session logs as JSONL files: pi in `~/.pi/agent/sessions/`, Claude Code in `~/.claude/projects/` and Codex in `~/.codex/sessions/`. I counted the shell commands in each, by month.

| Month | Me | pi | Claude Code | Codex |
| --- | ---: | ---: | ---: | ---: |
| May | 5,101 | 2,296 | 0 | 0 |
| June | 698 | 8,266 | 0 | 0 |
| July | 322 | 8,903 | 0 | 0 |
| August | 161 | 4,595 | 0 | 0 |
| September | 231 | 10,774 | 34 | 79 |
| October | 150 | 7,383 | 0 | 33 |
| November | 161 | 9,669 | 218 | 10 |

From June on, pi alone ran 12 to 60 times as many commands as I did. My history drops repeated commands, so my real count is higher, but not 60 times higher.

### Find out what each agent reads

Each of my agents loads a different part of the config.

- pi runs its commands in bash, so zsh startup costs it nothing. My pi settings have a `shellCommandPrefix` that greps every line starting with `alias` out of `~/.aliases` and evals it before each command.
- Claude Code sources `.zshrc` once per session, in a shell without a terminal. It writes the functions, aliases and options it finds to a snapshot file under `~/.claude/shell-snapshots/`, and every command it runs sources that file first. My snapshot was 3,862 lines long, with 106 of my aliases. Most of the lines were zinit's internals.
- Codex runs each command with `/bin/zsh -lc`. That is a login shell but not an interactive one, so it reads `.zshenv` and `.zprofile` and never reads `.zshrc`.

So for pi the problem was my aliases. For Claude Code it was all of `.zshrc`. For Codex it was `.zprofile`.

### Keep aliases off real command names

Cody had aliased `ls` to eza and `du` to dust, and counted 1,897 crashes in his Claude Code logs. My aliases were milder and nothing crashed. Two of them still did damage, or could have.

The first was `alias ls="command ls --color"`. With no value, GNU `ls` reads `--color` as `--color=always`, so color codes go into pipes and into whatever an agent reads. In 39 of Claude Code's 76 `ls` runs, the output came back full of escape codes.

The second was `cc`. `cc` is the C compiler. In my config it meant `claude`, and I had just changed it to `claude --dangerously-skip-permissions`. An agent that ran `cc hello.c` would have started Claude Code with its permission checks off. The logs show that no agent did. I didn't want to wait for the first one.

`du -hs`, `df -h`, `grep --color=auto`, `w` for `cd ~/work`, and a few more had the same problem. Each is a short word that already names a real command.

### Stop at the terminal check

Agents need my `PATH` and environment variables. They don't need plugins, a prompt, completion, key bindings, aliases or functions. A person's shell has a terminal on standard input and output, and an agent's shell has neither. So after setting up `PATH`, `.zshrc` stops for anything without a terminal:

```zsh
# Coding agents start zsh without a terminal. They need PATH and env,
# not plugins, prompt, completion or key bindings.
[[ -t 0 && -t 1 ]] || return 0
```

`~/.profile` has the same check before it sources `~/.aliases` and `~/.functions`. To test yours, run `zsh -ic 'alias | wc -l' </dev/null`. Mine prints 2, which are zsh's own `run-help` and `which-command`. Claude Code's snapshot no longer has any of my aliases, and in its shell `type cc du ls` finds `/usr/bin/cc`, `/usr/bin/du` and `/bin/ls`.

pi doesn't read `.zshrc`, and its prefix only matches lines that start with `alias`. So the aliases that shadow real commands moved into an indented `if [ -t 1 ]` block, which pi's grep skips. pi keeps my other 66 aliases. `ls` now uses `--color=auto`, which colors output only when it goes to a terminal.

Whatever agents do need has to load before the check. Codex never reads `.zshrc`, so for Codex that means `.zshenv`, which every zsh reads, or `.zprofile`.

Cody's fix sped his agents up. Mine mostly made them correct. pi never started zsh in the first place, and Codex runs too few commands for its 15 ms to add up. What changed is that every agent now gets the real `cc`, `du`, `grep` and `ls`.

## Make the terminal start fast

### Measure with a terminal attached, line by line

The terminal check changes what `time zsh -i -c exit` measures. In a terminal it times the full startup. From a script, or from an agent you asked to benchmark your shell, it times the short path. `script -q /dev/null zsh -i -c exit` gives zsh a pseudo-terminal from anywhere. I took the median of 15 runs.

`zprof`, which my May audit relied on, only times functions. Most of my startup was top-level `eval "$(tool init zsh)"` lines, so `zprof` never showed them. A timestamp between lines does:

```zsh
zmodload zsh/datetime
typeset -F _t=$EPOCHREALTIME
_mark() {
  printf '%6.1f ms  %s\n' $(( (EPOCHREALTIME - _t) * 1000 )) "$1" >&2
  _t=$EPOCHREALTIME
}
# ...then `_mark 'line 92'` after each line of a copy of .zshrc
```

These were the biggest lines. All of `.zshrc` took 232 ms, and zsh with the files it reads first took the rest of the 261.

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

The fixes below are in order of what they saved. Two of them came from May, and I timed both again in December.

### Hardcode `brew --prefix`: 86 ms

My macOS file put the GNU tools first on `PATH` with five lines like this one:

```zsh
export PATH=$(brew --prefix coreutils)/libexec/gnubin:$PATH
```

Each line starts brew, which is a Ruby program. The five took 86 ms together on my M1 Pro, and the answer never changes. It is always `$HOMEBREW_PREFIX/opt/<formula>`:

```zsh
_brew_opt="${HOMEBREW_PREFIX:-/opt/homebrew}/opt"
[ -d "$_brew_opt" ] || _brew_opt="/usr/local/opt"    # Intel Macs
export PATH="$_brew_opt/coreutils/libexec/gnubin:$_brew_opt/findutils/libexec/gnubin:$_brew_opt/grep/libexec/gnubin:$_brew_opt/curl/bin:$PATH"
unset _brew_opt
```

GNU sed is no longer on that list. Agents on a Mac write `sed -i ''`, which BSD sed reads as "edit in place, no backup". GNU sed reads the `''` as the script and the real script as a file name, and fails. My agents ran `sed -i ''` 498 times. GNU sed is still there as `gsed`.

### Load completions from `fpath`: 71 ms

`eval "$(uv generate-shell-completion zsh)"` made every new shell parse uv's whole completion function. The script starts with `#compdef uv`, so compinit can load it on demand. I write it once to a file named `_uv` in a directory on `fpath`, and compinit loads it the first time I press Tab after `uv`:

```zsh
_zsh_cache=${XDG_CACHE_HOME:-$HOME/.cache}/zsh
_cache_completion() {  # binary generator-command
  local file=$_zsh_cache/completions/_$1 bin=${commands[$1]}
  [[ -n $bin ]] || return 0
  [[ -s $file && $file -nt $bin ]] && return 0
  mkdir -p ${file:h}
  eval "$2" >| $file || { rm -f $file; return 1; }
  rm -f ${ZDOTDIR:-$HOME}/.zcompdump
}
_cache_completion uv 'uv generate-shell-completion zsh'
fpath=($_zsh_cache/completions $fpath)
```

compinit runs with `-C` here and doesn't rescan `fpath`, so the helper deletes `.zcompdump` when it writes a new file. Check the first line of any completion script you eval. If it starts with `#compdef`, this works for it.

### Cache tool init scripts: 70 ms

zoxide, starship, clove and many other tools ask you to put `eval "$(tool init zsh)"` in `.zshrc`. That starts the tool in every new shell to print a script that only changes when the tool does. Four of these cost me 70 ms together. This helper keeps each script in a file and rebuilds it when the tool's binary or `.zshrc` is newer, so upgrades and edits take effect in the next shell:

```zsh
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
```

{{< diagram name="eval-cache" alt="Shell 1 runs the tool and writes the cache; shell 2 only reads it; after the binary is upgraded, shell 3 runs the tool and writes the cache again." >}}
Box widths are illustrative, not timings.
{{< /diagram >}}

Read what each cached script does when it loads. clove's ran `COMPLETE=zsh clove` to load its completion, and starship's ran `starship prompt` to set `PROMPT2`, so the cache still started both tools. For those two, the generator runs that call once and stores its output. Both lines are in my [`.zshrc`](https://github.com/theskumar/dotfiles/blob/master/zsh/.zshrc).

### Defer plugins and compinit: 55 ms

Syntax highlighting, autosuggestions, extra completions and compinit don't need to load before the first prompt. They need to be there by the time you type. zinit's `wait` loads them right after the prompt appears. Without it, the same plugins take a new terminal from 46 ms to about 100 ms. With another plugin manager, [zsh-defer](https://github.com/romkatv/zsh-defer) does the same job.

```zsh
zinit wait lucid light-mode for \
    atinit"ZINIT[COMPINIT_OPTS]=-C; zicompinit; zicdreplay; _after_compinit" \
        zsh-users/zsh-syntax-highlighting \
    atload"_zsh_autosuggest_start" \
        zsh-users/zsh-autosuggestions \
    blockf atpull'zinit creinstall -q .' \
        zsh-users/zsh-completions \
    atload"bindkey '^[[A' history-substring-search-up; bindkey '^[[B' history-substring-search-down" \
        zsh-users/zsh-history-substring-search \
    wfxr/forgit
```

`atinit` on the first plugin runs compinit once for all of them. Without `atload"_zsh_autosuggest_start"`, autosuggestions load and then do nothing, which took me a while to work out.

A deferred compinit breaks init scripts that call `compdef` at startup, because `compdef` doesn't exist yet. My config defines a stand-in `compdef` that queues the calls, and `_after_compinit` replays them once compinit has run.

### Load bun's completion after compinit: 31 ms

bun's installer adds `source ~/.bun/_bun` to `.zshrc`. That file runs compinit itself if compinit isn't loaded yet, and with compinit deferred, it never is. So every new shell ran a full compinit and rewrote `.zcompdump`. I moved the `source` into `_after_compinit`. Installers add lines like this without asking, so read the end of your `.zshrc` now and then.

### Write out `brew shellenv`: 15 ms per login shell

My `.zprofile` had `eval "$(/opt/homebrew/bin/brew shellenv)"`. Every terminal tab is a login shell, and so is every Codex command. I wrote out the lines `brew shellenv` prints instead. My first copy dropped the line that adds `/opt/homebrew/share/zsh/site-functions` to `fpath`, and with it 58 completion files, `brew` and `gh` among them. Compare your copy with the real output line by line, and again after a Homebrew upgrade.

### Smaller fixes

mise in `--shims` mode only adds its shims directory to `PATH`, so I wrote that line into `.zshrc` and dropped the 9 ms `eval`. fnm, a second Node version manager next to mise, went. So did the Oh My Zsh git plugin. It defined about 150 aliases, I used five, and it overwrote some of mine. `zcompile` on zinit's files, `$OSTYPE` for `uname` and `$USER` for `whoami` saved a few ms more.

### Test with a real shell, then source it again

My first test drove an interactive shell in a pseudo-terminal and searched the output for "error" and "not found". It passed. Then my first real terminal printed `_prompt_divider:2: bad substitution`, and `source ~/.zshrc` printed `compdef: I need arguments`. Neither has those words.

Two zsh details caused them. In `${(l:${COLUMNS:-80}::─:)}`, the `:` in `:-80` ends the flag's argument early. And a quoted array that is empty or unset, `"${arr[@]}"`, still gives one empty word, so my replay loop called `compdef` with nothing.

A clean start prints the prompt and nothing else. Test for that, in a new shell and after sourcing your config again.

### Results

| Shell | Before | After |
| --- | ---: | ---: |
| New terminal tab, `zsh -l -i` | 277 ms | 45 ms |
| Interactive shell, `zsh -i` | 261 ms | 42 ms |
| `zsh -i` with no terminal, as Claude Code starts it | 261 ms | 13 ms |
| Codex command, `zsh -lc` | 24 ms | 9 ms |

That's on an M1 Pro. zsh with an empty config takes 15 ms to start in a terminal on the same machine, so agent shells now cost about the same as zsh with no config at all.

zinit is the largest cost left, about 16 of the 42 ms. Plain clones and a small deferred loader would probably get a terminal near 25 ms. That's for next time.

## Doing this on your own config

1. Compare your shell history with your agents' session logs.
2. Find out what each agent loads. Some read `.zshrc`, some read only `.zshenv` and `.zprofile`, and some take only your aliases.
3. Put everything meant for a person behind `[[ -t 0 && -t 1 ]]`, and keep aliases off real command names.
4. Keep `PATH` and environment variables in `.zshenv`, and keep forks out of `.zprofile`.
5. Measure with a terminal attached, line by line.
6. Fix the biggest lines first. Hardcode what never changes, load completions from `fpath`, cache init scripts and defer the rest.
7. After every change, start a real shell and source your config again. Both should print only a prompt.
8. Measure again every few months. Installers add lines without asking.

## If you read the May version

The May post said `zprof` was enough to stop guessing. It misses top-level `eval` lines, which were most of my startup. The post showed the cache helper as done, but every `eval` kept running until December. And leaving `starship init zsh` alone, as it advised, cost 16 ms.

The savings were estimates. Timed in December, `brew --prefix` cost 86 ms, not 180, and deferring plugins saved 55 ms, not 100 to 300. The May config started in 199 ms, so "under 200 ms is doable" held, barely. Then bun's completion added 31 ms, clove's init added 17 ms, and smaller additions made up the rest of the 261.

My dotfiles are at [github.com/theskumar/dotfiles](https://github.com/theskumar/dotfiles). `zsh/OPTIMIZATION.md` there is the running log of what is done and what is still open.
