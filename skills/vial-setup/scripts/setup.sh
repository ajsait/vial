#!/usr/bin/env bash
# Vial setup helper (ADR-0007; the user-facing steps are in docs/setup-guide.md). Bash 3.2 or later (ADR-0008).
# It only reads: it never creates, changes or deletes a file. The agent makes the changes it lists, after the user's yes.
#
#   setup.sh status                 what is set up: ok, missing, warning, info, not run
#   setup.sh plan [options]         the steps to set up or change Vial, with exact text and commands, in order
#   setup.sh plan --remove [--codex] [--claude]
#                                   the steps to take setup out (default: everything setup adds; never the Agent Vault)
#   setup.sh show block             Vial's block for Codex's AGENTS.md, exactly
#
# Options: --vault <path> (default: the recorded location, else ~/Documents/AgentVault)
#          --git yes|no --autocommit yes|no --autopush yes|no (default: what the Agent Vault says, or the previous one
#          when moving; else git yes, the others no)
#          --backup <owner>/<name>|no: back the Agent Vault up to this private GitHub repository, new or empty (default: no)
#          --codex yes|no --claude yes|no (default: what is set up now; on a first setup, the agents installed)
#          --previous <path>: the Agent Vault being moved from, when a move's first step has already recorded the new
#          location (that step prints the exact command)
#
# Exit codes: 0 done; 1 usage error; 2 refused (the reasons are listed; there are no steps to follow).
# shellcheck disable=SC2016,SC2088  # literal backticks in the Codex block text; a literal "~" the user may type
set -eu
unset CDPATH GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES \
  GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT GIT_NAMESPACE

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$1" >&2; exit "${2:-1}"; }
usage() { sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; }

here=$(cd "$(dirname "$0")" && pwd -P)
run_here=$(printf '%q' "$here")   # for the commands it prints
vial_home=$(cd "$here/../../.." && pwd -P)   # skills/vial-setup/scripts -> the package root
template="$vial_home/skills/vial-onboard/templates/vault-CONTEXT.md"
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/vial"
config="$config_dir/agent-vault"
backups="$config_dir/backups"
codex_dir="${CODEX_HOME:-$HOME/.codex}"
codex_md="$codex_dir/AGENTS.md"
toml="$codex_dir/config.toml"
claude_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
claude_settings="$claude_dir/settings.json"
begin='<!-- vial:begin (managed by the vial-setup skill; its remove step takes this out) -->'
end='<!-- vial:end -->'

# --- reading the machine ----------------------------------------------------------------------------------------
codex_block() {
  printf '%s\n' "$begin"
  printf '%s\n' 'Vial is installed as a Codex plugin. Its home ("Vial home") is the folder that contains its `skills/` folder: two levels above the `vial-task` skill'"'"'s SKILL.md (your skill list shows where it is).'
  printf '%s\n' 'At the start of every session, read `core/ENTRY.md` in Vial home and follow it.'
  printf 'Agent Vault: the folder named on the one line of %s; if that file is missing, ~/Documents/AgentVault if it exists, else none.\n' "$config"
  printf '%s\n' "$end"
}
# Rule for maintainers: if the block's wording ever changes, block_ours must also accept every earlier wording.
markers() { if [ -f "$codex_md" ]; then grep -c -x -F -e "$begin" -e "$end" "$codex_md" || true; else echo 0; fi; }
has_block() { [ "$(markers)" != 0 ]; }
markers_ok() { [ "$(markers)" = 2 ] && [ "$(grep -n -x -F "$begin" "$codex_md" | cut -d: -f1)" -lt "$(grep -n -x -F "$end" "$codex_md" | cut -d: -f1)" ]; }
block_ours() { markers_ok && [ "$(awk -v b="$begin" -v e="$end" '$0==b{on=1} on{print} $0==e{on=0}' "$codex_md")" = "$(codex_block)" ]; }
push_yes='- Agent Vault: push Agent Vault commits automatically; never force; a failed push must not block work.'
# Before 1.1.0 the yes to pushing had a condition. A user who has that line keeps it.
keep_old_yes() {
  local old='- Agent Vault: push Agent Vault commits automatically, only after a passing secret scan; never force; a failed push must not block work.'
  if has_line "$old" "$1"; then push_yes=$old; fi
}
pref_line() {
  case $1:$2 in
    autocommit:yes) printf '%s' '- Agent Vault: commit my Agent Vault changes automatically after updating it (the Agent Vault only, never my repositories).' ;;
    autocommit:*) printf '%s' '- Agent Vault: do not commit Agent Vault changes; I commit them myself.' ;;
    autopush:yes) printf '%s' "$push_yes" ;;
    autopush:*) printf '%s' '- Agent Vault: do not push the Agent Vault; I push it myself.' ;;
  esac
}
negate() { if [ "$1" = yes ]; then printf no; else printf yes; fi; }
has_line() { [ -f "$2" ] && LC_ALL=C grep -a -q -x -F -e "$1" "$2"; }
pref_value() { # yes or no as the file says (the cautious no when both are there), else nothing
  if has_line "$(pref_line "$1" no)" "$2"; then printf no; elif has_line "$(pref_line "$1" yes)" "$2"; then printf yes; fi
}
line_count() { if [ -f "$2" ]; then LC_ALL=C grep -a -c -x -F -e "$1" "$2" || true; else echo 0; fi; }
pref_ok() { [ "$(line_count "$(pref_line "$1" "$2")" "$3")" = 1 ] && ! has_line "$(pref_line "$1" "$(negate "$2")")" "$3"; }
codex_roots() { # writable_roots of the top-level [sandbox_workspace_write] setting, in the common TOML forms
  [ -f "$toml" ] || return 0
  awk '/^[[:space:]]*#/ { next }
    /^[[:space:]]*\[/ { h = $0; sub(/#.*/, "", h); gsub(/[[:space:]"'"'"']/, "", h); sec = (h == "[sandbox_workspace_write]"); top = 0; if (h != "") intable = 1 }
    !intable && /^[[:space:]]*"?sandbox_workspace_write"?[[:space:]]*=[[:space:]]*\{/ { l = $0; if (sub(/.*writable_roots[[:space:]]*=[[:space:]]*\[/, "[", l)) { sub(/\].*/, "]", l); print l } next }
    (sec && /^[[:space:]]*writable_roots[[:space:]]*=/) || (!intable && /^[[:space:]]*"?sandbox_workspace_write"?\.writable_roots[[:space:]]*=/) { on = 1 }
    on { sub(/#.*/, ""); print; if (index($0, "]")) on = 0 }' "$toml" | grep -o '"[^"]*"' | tr -d '"'
}
codex_writable() { codex_roots | grep -q -x -F "$1"; }
claude_listed() { # claude_listed <list under permissions> <entry>: 0 yes, 4 no, anything else not known (no python3, invalid JSON)
  python3 -I -B -c 'import json,sys
try: p = json.load(open(sys.argv[1])).get("permissions") or {}; found = sys.argv[3] in (p.get(sys.argv[2]) or [])
except Exception: sys.exit(3)
sys.exit(0 if found else 4)' "$claude_settings" "$1" "$2" >/dev/null 2>&1
}
claude_has() { # not known: a plain search of the file
  [ -f "$claude_settings" ] || return 1
  rc=0; claude_listed "$1" "$2" || rc=$?
  case $rc in 0) return 0 ;; 4) return 1 ;; *) grep -q -F "\"$2\"" "$claude_settings" ;; esac
}
claude_unknown() { local rc=0; [ -f "$claude_settings" ] || return 1; claude_listed allow "$1" || rc=$?; [ "$rc" -ne 0 ] && [ "$rc" -ne 4 ]; }
claude_refused() { claude_listed deny "Edit(/$1/**)" || claude_listed ask "Edit(/$1/**)"; }   # both win over allow
claude_dir_entry() { claude_has additionalDirectories "$1"; }
claude_edit_entry() { claude_has allow "Edit(/$1/**)"; }
claude_permits() { claude_dir_entry "$1" && claude_edit_entry "$1"; }
settings_valid() { # ok, invalid, absent or not run (python3 for JSON; 3.11 or later for TOML)
  [ -f "$1" ] || { printf absent; return; }
  python3 -I -B -c 'import json' >/dev/null 2>&1 || { printf 'not run'; return; }   # absent, or Apple's stub without the tools
  if [ "$2" = json ]; then python3 -I -B -c 'import json,sys; json.load(open(sys.argv[1]))' "$1" >/dev/null 2>&1 && printf ok || printf invalid
  else python3 -I -B -c 'import tomllib' >/dev/null 2>&1 || { printf 'not run'; return; }
    python3 -I -B -c 'import tomllib,sys; tomllib.load(open(sys.argv[1],"rb"))' "$1" >/dev/null 2>&1 && printf ok || printf invalid; fi
}
is_vault() { [ -f "$1/CONTEXT.md" ] && [ "$(sed -n '1p' "$1/CONTEXT.md")" = "# Agent Vault" ]; }
has_commit() { git -C "$1" rev-parse -q --verify HEAD >/dev/null 2>&1; }
backup_line() { # one status line about the Agent Vault's backup; asks GitHub, never prints an address (it can hold a password)
  local r all url name seen branch left place loose
  r=$(own_remote "$1"); all=$r
  if [ -z "$r" ]; then say "info     Agent Vault backup: none, the notes are only on this computer (setup can create a private GitHub repository for them)"; return 0; fi
  if ! loose=$(git --no-optional-locks -C "$1" status --porcelain --untracked-files=all 2>/dev/null); then say "warning  Agent Vault backup: Git cannot say which files are not committed"
  elif [ -n "$loose" ]; then say "warning  Agent Vault backup: $(wc -l <<< "$loose" | tr -d ' ') changed or new files are not committed, so they are in no backup"; fi
  case $r in *$'\n'*) if grep -qx origin <<< "$r"; then r=origin; say "warning  Agent Vault backup: several remotes ($(paste -s -d , - <<< "$all")); only origin is looked at here"; else say "warning  Agent Vault backup: several remotes and none is called origin, so its backup is not known"; return 0; fi ;; esac
  url=$(git -C "$1" remote get-url --push --all "$r" 2>/dev/null) || url=''
  case $url in *$'\n'*) say "warning  Agent Vault backup: the remote $r pushes to several places, so setup cannot tell whether they are private"; return 0 ;; esac
  name=$(sed -nE 's#^(git@github\.com:|ssh://git@github\.com/|https://([^/@]*@)?github\.com/)([^/]+/[^/]+)$#\3#p' <<< "$url"); name=${name%.git}
  case $url in
    /*|file://*) place='a Git folder on this computer or a connected drive' seen=PRIVATE ;;
    *) if [ -z "$name" ]; then say "warning  Agent Vault backup: the remote $r is not on GitHub, so setup cannot tell whether it is private"; return 0; fi
      place="private GitHub repository $name"
      seen=$(gh repo view "github.com/$name" --json visibility --jq .visibility 2>/dev/null) || seen='' ;;
  esac
  case $seen in
    PRIVATE) branch=$(git -C "$1" symbolic-ref -q --short HEAD) || branch=''
      if [ "$(git -C "$1" remote get-url "$r" 2>/dev/null)" != "$url" ]; then left='and what is pushed there is not known: the remote fetches from another address'
      elif ! left=$(git -C "$1" rev-list --count "refs/remotes/$r/$branch..HEAD" 2>/dev/null); then left='nothing pushed yet, as far as this computer knows'
      elif [ "$left" = 0 ]; then left='every commit pushed, as far as this computer knows'; else left="$left commits not pushed yet"; fi
      say "ok       Agent Vault backup: $place, $left" ;;
    '') say "warning  Agent Vault backup: cannot tell whether $name is private (needs gh, signed in, and a connection)" ;;
    *) say "warning  Agent Vault backup: $name is not private ($(tr '[:upper:]' '[:lower:]' <<< "$seen")), so others can read the notes: the user can make it private in its settings on GitHub" ;;
  esac
}
only_origin() { [ "$(own_remote "$1")" = origin ]; }   # what scan-write.sh pushes the Agent Vault to
own_remote() { if [ -e "$1/.git" ]; then git -C "$1" remote 2>/dev/null || true; fi; }
in_repo() { local p=$1; while [ ! -e "$p" ] && [ "$p" != / ]; do p=$(dirname "$p"); done; git -C "$p" rev-parse --show-toplevel 2>/dev/null || true; }
real() { local p=$1; if [ -d "$p" ]; then (cd -P "$p" && pwd -P); else printf '%s' "$p"; fi; }
other_content() { local f; for f in "$1"/* "$1"/.[!.]*; do [ -e "$f" ] || [ -L "$f" ] || continue; case ${f##*/} in .git|user|CONTEXT.md|README.md|.DS_Store) ;; *) return 0 ;; esac; done; return 1; }
cloud_synced() {
  local p=$1 r
  while [ ! -e "$p" ] && [ "$p" != / ]; do p=$(dirname "$p"); done
  r=$(real "$p")
  case $r in *"/Library/Mobile Documents"*|*"/Library/CloudStorage"*) return 0 ;; esac
  case $r in "$HOME"/Documents|"$HOME"/Documents/*|"$HOME"/Desktop|"$HOME"/Desktop/*)
    [ -d "$HOME/Library/Mobile Documents/com~apple~CloudDocs/${r#"$HOME"/}" ] && return 0
    command -v xattr >/dev/null 2>&1 && xattr "$HOME/Documents" 2>/dev/null | grep -q -i 'com.apple.file-provider' && return 0 ;;
  esac
  return 1
}
plugin_codex() { printf '%s\n' "$codex_plugins" | grep -q -E '^vial@[^ ]+[[:space:]]+installed'; }
plugin_claude() { claude plugin list 2>/dev/null | grep -q -E '(^|[[:space:]])vial@'; }
package_pi() { pi list 2>/dev/null | grep -q -i -E '(^|[/:[:space:]])vial([@[:space:]]|$)'; }
overlaps() {
  local d n
  for d in "$HOME/.agents/skills" "$claude_dir/skills" "$codex_dir/skills" "$HOME/.pi/agent/skills"; do
    [ -d "$d" ] || continue
    for n in "$d"/*; do
      [ -e "$n" ] || continue
      case ${n##*/} in
        caveman*|*superpowers*) printf '%s\n' "$n" ;;
        principle-*) printf '%s (possibly a standalone Pstack principle)\n' "$n" ;;
        vial-*)   # a separate copy of one of Vial's own skills; a link into this installation is fine
          [ -d "$n" ] || continue
          case $(cd "$n" 2>/dev/null && pwd -P) in "$vial_home"/*) ;; *) printf '%s (a separate copy of a Vial skill: it can differ from the installed one)\n' "$n" ;; esac ;;
      esac
    done
  done
  if command -v claude >/dev/null 2>&1; then claude plugin list 2>/dev/null | grep -o -i -E '(superpowers|caveman)[^ ]*' | sed 's/^/Claude Code plugin: /' | sort -u; fi
  printf '%s\n' "$codex_plugins" | grep -i -E '^(superpowers|caveman)[^ ]*[[:space:]]+installed' | awk '{print "Codex plugin: " $1}'
  if command -v pi >/dev/null 2>&1; then pi list 2>/dev/null | grep -o -i -E '(superpowers|caveman)[^ ]*' | sed 's/^/Pi package: /' | sort -u; fi
}
claude_set_up() { [ -n "$1" ] && claude_edit_entry "$1"; }   # the Edit rule is Vial's; additionalDirectories is often the user's own

# --- arguments ----------------------------------------------------------------------------------------------------
mode=${1:-}; [ $# -gt 0 ] && shift
case $mode in
  -h|--help) usage; exit 0 ;;
  verify) mode=status ;;
  status|plan) ;;
  show) [ "${1:-}" = block ] || die "usage: setup.sh show block"; codex_block; exit 0 ;;
  *) die "usage: setup.sh status | plan [options] | plan --remove [--codex] [--claude] | show block (see --help)" ;;
esac
previous='' vault_given=no; remove=no; for a in "$@"; do if [ "$a" = --remove ]; then remove=yes; fi; done
vault='' git_on='' autocommit='' autopush='' do_codex='' do_claude='' rm_codex=no rm_claude=no backup=no
git_given=no ac_given=no ap_given=no
while [ $# -gt 0 ]; do
  case $1 in
    --remove) ;;
    --vault) case ${2:-} in ''|--*) die "--vault needs a path" ;; esac; vault=$2; vault_given=yes; shift ;;
    --backup) [[ ${2:-} =~ ^(no|[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+)$ ]] || die "--backup needs <owner>/<name> or no"; backup=$2; shift ;;
    --previous) case ${2:-} in /*) ;; *) die "--previous needs an absolute path" ;; esac; previous=$2; shift ;;
    --git|--autocommit|--autopush|--codex|--claude)
      if [ "$remove" = yes ] && { [ "$1" = --codex ] || [ "$1" = --claude ]; }; then
        if [ "$1" = --codex ]; then rm_codex=yes; else rm_claude=yes; fi
      else
        case ${2:-} in yes|no) ;; *) die "$1 needs yes or no" ;; esac
        case $1 in
          --git) git_on=$2 git_given=yes ;; --autocommit) autocommit=$2 ac_given=yes ;; --autopush) autopush=$2 ap_given=yes ;;
          --codex) do_codex=$2 ;; --claude) do_claude=$2 ;;
        esac; shift
      fi ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
  shift
done

# --- the settings in force --------------------------------------------------------------------------------------
recorded=''; if [ -f "$config" ]; then recorded=$(sed -n '1p' "$config"); fi
old_vault=${previous:-$recorded}   # the Agent Vault before this change
first=no; [ -z "$old_vault" ] && first=yes
current=${VIAL_AGENT_VAULT:-${recorded:-$HOME/Documents/AgentVault}}
vault=${vault:-${old_vault:-$HOME/Documents/AgentVault}}
case $vault in "~") vault=$HOME ;; "~/"*) vault="$HOME/${vault#\~/}" ;; esac
case $vault in /*) ;; *) vault="$PWD/$vault" ;; esac
if parent=$(cd "$(dirname "$vault")" 2>/dev/null && pwd); then vault="$parent/$(basename "$vault")"; vault="/${vault#/}"; fi   # else (not there, or not to be entered) as it is
while [ "${vault%/}" != "$vault" ] && [ "$vault" != / ]; do vault=${vault%/}; done
# shellcheck disable=SC1003  # '\' is a quoted backslash
if [ "$vault_given" = yes ]; then case $vault in *'"'*|*'\'*|*'$'*|*'`'*|*'*'*|*'?'*|*'['*|*'#'*|*$'\n'*|*$'\t'*) die "the Agent Vault path must not contain quotes, backslashes, \$, backticks, *, ?, [, #, tabs or newlines (it goes into commands, JSON, TOML and permission patterns)" ;; esac; fi
moved=no; [ -n "$old_vault" ] && [ "$old_vault" != "$vault" ] && moved=yes
prefs="$vault/user/preferences.md"; old_prefs="$old_vault/user/preferences.md"
keep_old_yes "$prefs"; keep_old_yes "$old_prefs"

if [ "$git_given" = yes ] && [ "$git_on" = no ]; then [ "$ac_given" = yes ] || autocommit=no; [ "$ap_given" = yes ] || autopush=no; fi
if [ "$ac_given" = yes ] && [ "$autocommit" = no ] && [ "$ap_given" = no ]; then autopush=no; fi
[ -n "$autocommit" ] || autocommit=$(pref_value autocommit "$prefs")
if [ -z "$autocommit" ] && [ "$moved" = yes ]; then autocommit=$(pref_value autocommit "$old_prefs"); fi
autocommit=${autocommit:-no}
[ -n "$autopush" ] || autopush=$(pref_value autopush "$prefs")
if [ -z "$autopush" ] && [ "$moved" = yes ]; then autopush=$(pref_value autopush "$old_prefs"); fi
autopush=${autopush:-no}
if [ -z "$git_on" ]; then
  if [ -e "$vault/.git" ]; then git_on=yes
  elif [ "$moved" = yes ] && [ -d "$old_vault" ]; then if [ -e "$old_vault/.git" ]; then git_on=yes; else git_on=no; fi
  elif is_vault "$vault"; then git_on=no
  else git_on=yes; fi
fi
push_note=''
if [ "$moved" = yes ] && [ "$autopush" = yes ] && [ "$backup" = no ] && ! only_origin "$vault"; then
  autopush=no; push_note="automatic pushes stay on only if the new Agent Vault has its own remote called origin: moving the notes with .git brings it (the rerun then keeps pushes on); otherwise they are off until the new one has its private backup (--backup) and a rerun with --autopush yes"
fi
if [ -z "$do_codex" ]; then
  if has_block; then do_codex=yes; elif [ "$first" = yes ] && command -v codex >/dev/null 2>&1; then do_codex=yes; else do_codex=no; fi
fi
if [ -z "$do_claude" ]; then
  if claude_set_up "$old_vault"; then do_claude=yes; elif [ "$first" = yes ] && command -v claude >/dev/null 2>&1; then do_claude=yes; else do_claude=no; fi
fi

# --- status -------------------------------------------------------------------------------------------------------
if [ "$mode" = status ]; then
  v=$current
  if [ -n "${VIAL_AGENT_VAULT:-}" ]; then say "info     Agent Vault from VIAL_AGENT_VAULT (testing): $v"
  elif [ -n "$recorded" ]; then say "ok       Agent Vault location recorded: $recorded ($config)"
  else say "missing  Agent Vault location not recorded ($config); default ~/Documents/AgentVault"; fi
  gone=no
  if is_vault "$v"; then say "ok       Agent Vault exists: $v"
  elif [ -n "${VIAL_AGENT_VAULT:-}$recorded" ] && [ ! -d "$v" ]; then gone=yes; say "missing  Agent Vault: $v is recorded, but not there (moved or renamed, or a drive that is not connected?): ask the user before running setup, which would start an empty one"
  else say "missing  Agent Vault: $v (run setup)"; fi
  case $(uname -s) in Darwin) say "info     platform: macOS (tested)" ;; Linux) say "info     platform: Linux (tested on Ubuntu 24.04, arm64; details in docs/support-matrix.md)" ;; *) say "info     platform: $(uname -s) (not tested; Vial is tested on macOS and Ubuntu 24.04)" ;; esac
  if [ "$gone" = yes ]; then say "info     Agent Vault's Git, backup and preferences: cannot tell while it is not there"
  elif ! command -v git >/dev/null 2>&1; then say "warning  Git is not installed (needed for a Git Agent Vault and for delivery)"; say "warning  Agent Vault backup: cannot tell without Git"
  elif [ -e "$v/.git" ] && ! has_commit "$v"; then say "missing  Agent Vault's first commit (run setup)"; say "info     Agent Vault backup: none, the notes are only on this computer"
  elif [ -e "$v/.git" ]; then say "ok       Agent Vault is a Git repository"; backup_line "$v"
  else say "info     Agent Vault is not a Git repository"; say "info     Agent Vault backup: none, the notes are only on this computer (a backup needs Git)"; fi
  vp="$v/user/preferences.md"; keep_old_yes "$vp"
  for k in autocommit autopush; do
    if [ "$gone" = yes ]; then :
    elif [ "$(line_count "$(pref_line $k yes)" "$vp")" -gt 1 ] || [ "$(line_count "$(pref_line $k no)" "$vp")" -gt 1 ]; then say "warning  $k: the same line more than once; run setup to keep one"
    elif has_line "$(pref_line $k yes)" "$vp" && has_line "$(pref_line $k no)" "$vp"; then say "warning  $k: both a yes and a no line; the cautious one (no) applies; run setup to keep one"
    else case $(pref_value $k "$vp") in yes) say "info     $k: yes" ;; no) say "info     $k: no" ;; *) say "missing  $k preference line (run setup)" ;; esac; fi
  done
  if [ "$(pref_value autopush "$vp")" = yes ] && ! only_origin "$v"; then
    s=$(own_remote "$v"); case $s in
      *$'\n'*) say "warning  automatic pushes stop while the Agent Vault has several remotes ($(paste -s -d , - <<< "$s")): keep only its private backup, called origin" ;;
      *) say "warning  automatic pushes need a remote called origin, and the Agent Vault has none: $([ -n "$s" ] && printf 'git -C %q remote rename %s origin' "$v" "$s" || printf 'run setup again, which can create its private backup')" ;;
    esac
  fi
  # One installed-plugin listing for both checks. Skip the network catalogue for this query only;
  # older Codex versions may not recognise the feature flag.
  codex_plugins=''
  if command -v codex >/dev/null 2>&1; then
    codex_plugins=$(codex plugin list --disable remote_plugin 2>/dev/null) || codex_plugins=$(codex plugin list 2>/dev/null) || codex_plugins=''
  fi
  if has_block; then
    if block_ours; then say "ok       Codex: Vial block in $codex_md"
    elif ! markers_ok; then say "warning  Codex: damaged Vial markers (vial:begin/vial:end) in $codex_md: fix them by hand"; else say "warning  Codex: Vial's block in $codex_md is not exactly setup's (run setup to see the edit)"; fi
    if [ -e "$codex_dir/AGENTS.override.md" ]; then say "warning  Codex: $codex_dir/AGENTS.override.md exists; Codex reads it instead of AGENTS.md"; fi
    case $(settings_valid "$toml" toml) in invalid) say "warning  Codex: $toml is not valid TOML" ;; ok) say "ok       Codex: $toml is valid TOML" ;; 'not run') say "not run  Codex: TOML check of $toml (needs Python 3.11 or later)" ;; esac
    if [ "$gone" = yes ]; then :
    elif codex_writable "$v"; then say "ok       Codex: Agent Vault writable"; else say "missing  Codex: \"$v\" in writable_roots under [sandbox_workspace_write] in $toml (run setup)"; fi
    if command -v codex >/dev/null 2>&1; then if plugin_codex; then say "ok       Codex: Vial plugin installed"; else say "missing  Codex: Vial plugin not installed (or its plugin list could not be read)"; fi
    else say "missing  Codex: set up, but codex is not installed"; fi
  elif command -v codex >/dev/null 2>&1; then say "info     Codex: installed, Vial not set up for it"; fi
  if claude_set_up "$v"; then
    case $(settings_valid "$claude_settings" json) in invalid) say "warning  Claude Code: $claude_settings is not valid JSON" ;; ok) say "ok       Claude Code: $claude_settings is valid JSON" ;; 'not run') say "not run  Claude Code: JSON check of $claude_settings (needs python3)" ;; esac
    if claude_refused "$v"; then say "warning  Claude Code: \"Edit(/$v/**)\" is also under deny or ask in $claude_settings, which wins over allow: ask the user whether to remove it there"
    elif [ "$gone" = yes ]; then :
    elif claude_permits "$v"; then
      if claude_listed allow "Edit(/$v/**)"; then say "ok       Claude Code: may edit the Agent Vault"; else say "not run  Claude Code: both permission entries are in $claude_settings, but not checked where (needs python3 and valid JSON)"; fi
    else say "missing  Claude Code: one of the two permission entries for the Agent Vault (run setup)"; fi
    if command -v claude >/dev/null 2>&1; then if plugin_claude; then say "ok       Claude Code: Vial plugin installed"; else say "missing  Claude Code: Vial plugin not installed (or its plugin list could not be read)"; fi
    else say "missing  Claude Code: set up, but claude is not installed"; fi
  elif [ "$gone" = no ] && claude_dir_entry "$v"; then say "info     Claude Code: the Agent Vault is in additionalDirectories but its Edit rule is missing (if Vial should be set up for Claude Code, run setup)"
  elif command -v claude >/dev/null 2>&1; then say "info     Claude Code: installed, Vial not set up for it"; fi
  if command -v pi >/dev/null 2>&1; then if package_pi; then say "ok       Pi: Vial package installed"; else say "info     Pi: Vial package not installed"; fi; fi
  if command -v gitleaks >/dev/null 2>&1; then say "ok       Gitleaks: scans changes for secrets before they are committed or pushed"
  else say "info     Gitleaks not installed: commits and pushes are not scanned for secrets (recommended, not needed; Vial installs none)"; fi
  o=$(overlaps); if [ -n "$o" ]; then say "warning  other skill packs whose working rules may pull against Vial's (left alone):"; printf '%s\n' "$o" | sed 's/^/           /'; fi
  say "not run  discovery by a session: start the agent and ask which vial-* skills it has"
  exit 0
fi

# --- plan: the steps, in order ------------------------------------------------------------------------------------
refusals='' notes='' n=0 out=''
refuse() { case $refusals in *"  - $1
"*) return 0 ;; esac; refusals="$refusals  - $1
"; }
note() { notes="$notes  - $1
"; }
need=0   # steps that must be done; "Ask the user" steps are optional in a setup plan
emit() { n=$((n + 1)); need=$((need + 1)); out="$out$n. $1
"; }
aux() { n=$((n + 1)); out="$out$n. $1
"; }   # a copy, check or status step: needed only with other steps
ask() { n=$((n + 1)); out="$out$n. Ask the user: $1
"; }
text() { out="${out}BEGIN TEXT
$1
END TEXT
"; }
stamp=$(date +%Y%m%d%H%M%S)
copy_cmd() { # copy_cmd <file>: a copy that reports its own success
  printf 'mkdir -p "%s" && cp -p "%s" "%s/%s.%s.%s" && echo "copy ok"' "$backups" "$1" "$backups" "$(printf '%s' "$1" | tr '/' '_')" "$stamp" "$$"
}
copy_first() { # copy_first <file>: the copy step, once per file
  case $copied in *"|$1|"*) return 0 ;; esac
  copied="$copied|$1|"
  if [ -f "$1" ]; then aux "Keep a copy first (run it on its own): $(copy_cmd "$1")"; fi
}
copied='' prefs_new=no
append_rule="if the file's last line has no line ending, add one first"
own_git='unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY'   # what the caller's shell may hold
# Before git add: a file that is staged in one version and changed since would lose the staged one.
one_version='{ ! git status --porcelain | grep "^[^ ?][^ ]" || { echo "Stopped, nothing was changed: these files are staged in one version and changed since. Ask the user which version counts." >&2; false; }; }'
vault_commit() { # vault_commit <message> <files>: a commit through Vial's own script, which scans for secrets first
  local who='' at=/
  if [ -e "$vault/.git" ]; then at=$vault; fi
  if [ -z "$(git -C "$at" config user.name 2>/dev/null || true)" ] || [ -z "$(git -C "$at" config user.email 2>/dev/null || true)" ]; then who='GIT_AUTHOR_NAME="Vial setup" GIT_AUTHOR_EMAIL=vial@localhost GIT_COMMITTER_NAME="Vial setup" GIT_COMMITTER_EMAIL=vial@localhost '; fi
  printf '%sbash "%s/skills/vial-deliver/scripts/scan-write.sh" commit "$(git symbolic-ref --short HEAD)" "%s" -- %s' "$who" "$vial_home" "$1" "$2"
}
step_block_out() { # step_block_out <why>
  has_block || return 0
  markers_ok || { refuse "$codex_md has damaged Vial markers (vial:begin/vial:end): fix them by hand"; return 0; }
  copy_first "$codex_md"
  if block_ours; then emit "In $codex_md, delete the lines from the vial:begin line to the vial:end line ($1). Keep every other line. If the file then holds nothing else, delete it only if the user agrees."
  else emit "In $codex_md, Vial's block was changed ($1): delete the lines of setup's block below that are still there, and the two marker lines, keeping any lines of the user's own (move them outside first). Setup's block:"; text "$(codex_block)"; fi
}
step_codex_out() { if codex_writable "$1"; then copy_first "$toml"; ask "did they add \"$1\" to writable_roots in $toml for Vial ($2)? Only if yes: remove that one entry, keeping every other entry."; fi; }
step_claude_out() {
  if claude_dir_entry "$1"; then copy_first "$claude_settings"; ask "did they add \"$1\" to \"additionalDirectories\" in $claude_settings for Vial ($2)? Only if yes: remove that one entry, keeping everything else."; fi
  if claude_edit_entry "$1"; then copy_first "$claude_settings"; ask "did they add \"Edit(/$1/**)\" to \"allow\" in $claude_settings for Vial ($2)? Only if yes: remove that one entry, keeping everything else."; fi
}
check_files() { aux "Check each settings file you edited is still valid, without printing it (JSON: python3 -I -c \"import json,sys; json.load(open(sys.argv[1]))\" <file>; TOML, Python 3.11 or later: python3 -I -c \"import tomllib,sys; tomllib.load(open(sys.argv[1],'rb'))\" <file>), or tell the user the check was not run. Then run: bash $run_here/setup.sh status"; }

if [ "$remove" = yes ]; then
  if [ "$rm_codex$rm_claude" = nono ]; then rm_codex=yes rm_claude=yes all=yes; else all=no; fi
  v=${recorded:-$vault}
  if [ "$rm_codex" = yes ]; then step_block_out "removing Vial from Codex"; step_codex_out "$v" "removing Vial from Codex"; fi
  if [ "$rm_claude" = yes ]; then step_claude_out "$v" "removing Vial from Claude Code"; fi
  if [ "$all" = yes ] && [ -f "$config" ]; then copy_first "$config"; emit "Delete $config (the recorded Agent Vault location)."; fi
  if [ "$n" -gt 0 ]; then check_files; fi
  note "the Agent Vault ($v) stays: it is the user's, and setup never removes it"
  if [ "$all" = yes ] && { [ -d "$backups" ] || [ -n "$copied" ]; }; then note "copies of earlier files are in $backups; the user may delete that folder when they no longer need them"; fi
else
  # refusals first: no steps are shown when any applies
  if { [ -e "$vault" ] || [ -L "$vault" ]; } && [ ! -d "$vault" ]; then refuse "$vault exists but is not a folder"; fi
  if [ -e "$vault/CONTEXT.md" ] && ! is_vault "$vault"; then refuse "$vault has a CONTEXT.md that is not an Agent Vault's (its first line is not \"# Agent Vault\"): choose another folder"; fi
  r=$(in_repo "$vault"); rv=$(real "$vault"); rh=$(real "$HOME")
  if [ -n "$r" ] && [ "$r" = "$rv" ]; then
    if ! is_vault "$vault" && { has_commit "$vault" || other_content "$vault"; }; then refuse "$vault is a Git repository with other content and no Agent Vault CONTEXT.md, so it looks like a project: choose another folder"; fi
  elif [ -n "$r" ] && [ "$r" = "$rh" ]; then note "$vault is inside the Git repository at your home folder (dotfiles?): keep the Agent Vault out of it, for example in its .gitignore"
  elif [ -n "$r" ]; then refuse "$vault is inside the Git repository $r: choose a folder outside your repositories"; fi
  for f in "$vault/user" "$vault/CONTEXT.md" "$prefs"; do if [ -L "$f" ]; then refuse "$f is a link: the Agent Vault's own files must be real files"; fi; done
  if [ -e "$vault/user" ] && [ ! -d "$vault/user" ]; then refuse "$vault/user is not a folder"; fi
  if [ "$git_on" = yes ] && ! command -v git >/dev/null 2>&1; then refuse "Git is not installed: install it, or choose --git no"; fi
  if [ "$git_on" = no ] && { [ "$autocommit" = yes ] || [ "$autopush" = yes ]; }; then refuse "automatic Agent Vault commits and pushes need --git yes"; fi
  if [ "$autopush" = yes ]; then
    [ "$autocommit" = yes ] || refuse "--autopush yes needs --autocommit yes"
    if only_origin "$vault" || [ "$backup" != no ]; then :
    elif [ "$ap_given" = no ]; then note "the saved yes to automatic pushes stays, but nothing is pushed until the Agent Vault has its private backup as its only remote, called origin (--backup <owner>/<name> creates it; --autopush no turns pushes off)"
    else refuse "--autopush yes needs a remote called origin, its private backup, and no other, on the Agent Vault's own repository (git remote rename <name> origin, or --backup <owner>/<name>, which creates it)"; fi
  fi
  if [ "$backup" != no ]; then
    [ "$git_on" = yes ] || refuse "--backup needs --git yes"
    [ -z "$(own_remote "$vault")" ] || refuse "the Agent Vault already has a remote, so --backup has nothing to create"
    command -v gh >/dev/null 2>&1 || refuse "--backup needs the GitHub CLI (gh), signed in: install it, or leave the backup for later"
  fi
  if has_block && ! markers_ok; then refuse "$codex_md has damaged Vial markers (vial:begin/vial:end): fix them by hand"; fi

  if [ -n "$push_note" ]; then note "$push_note"; fi
  if cloud_synced "$vault"; then note "$vault is in a folder synced by iCloud or another cloud service: Git repositories there can be damaged by sync; suggest a folder outside it"; fi
  if [ "$git_given" = yes ] && [ "$git_on" = no ] && [ -e "$vault/.git" ]; then note "the Agent Vault stays a Git repository: setup never deletes history"; fi
  if [ -e "$codex_dir/AGENTS.override.md" ] && [ "$do_codex" = yes ]; then note "$codex_dir/AGENTS.override.md exists: Codex reads it instead of AGENTS.md, so the block has no effect until it is removed or the block is added there too"; fi
  if [ -d "$vault" ] && ! is_vault "$vault" && other_content "$vault"; then note "$vault is not empty and is not an Agent Vault yet: agents will read and write notes there (never choose a Personal Vault or other private notes)"; fi

  # the Agent Vault. A move to a folder without the notes: moving them first changes the steps, so the plan stops there.
  if [ -n "$old_vault" ] && [ ! -d "$old_vault" ] && ! is_vault "$vault"; then
    emit "Ask the user first: the recorded Agent Vault, $old_vault, is not there. Was it moved or renamed, or is it on a drive that is not connected? The steps below start a new, empty one in $vault: go on only if the user wants that, else stop here: none of them is for the old one. If the notes are in another folder now, plan again with --vault <that folder>. If they are lost but had a backup, get that back first."
  elif [ "$moved" = yes ] && ! is_vault "$vault"; then
    note "the notes stay in the previous Agent Vault, $old_vault, unless the user moves them"
    again="bash $run_here/setup.sh plan --vault \"$vault\" --previous \"$old_vault\" --codex $do_codex --claude $do_claude"
    if [ "$git_given" = yes ]; then again="$again --git $git_on"; fi
    if [ "$ac_given" = yes ]; then again="$again --autocommit $autocommit"; fi
    if [ "$ap_given" = yes ]; then again="$again --autopush $(if [ -n "$push_note" ]; then echo yes; else echo "$autopush"; fi)"; fi
    if [ "$backup" != no ]; then again="$again --backup $backup"; fi
    cfg_copy=''; if [ -f "$config" ]; then cfg_copy="first keep a copy of $config by running this on its own: $(copy_cmd "$config"); once it prints copy ok, "; fi
    emit "Ask the user whether to move the notes from $old_vault to $vault. If yes: ${cfg_copy}move everything in $old_vault into $vault, including hidden files such as .git (if a file or folder of the same name is already in $vault, stop and ask the user instead); then write $vault as the only line of $config (mkdir -p \"$config_dir\" first); then stop, and plan again with exactly this command (the steps below are for a folder without the notes): $again
   If no: continue with the steps below."
  fi
  # A new Agent Vault: its folder, CONTEXT.md, preferences and first commit depend on each other, so they are one
  # command (one tool call) rather than steps an agent might run in parallel.
  fresh=no
  if ! is_vault "$vault" && [ ! -e "$prefs" ] && [ ! -e "$vault/.git" ] && [ ! -e "$vault/CONTEXT.md" ]; then
    fresh=yes
    for k in autocommit autopush; do
      if [ "$k" = autocommit ]; then val=$autocommit; else val=$autopush; fi
      case $(pref_line "$k" "$val") in *"'"*) fresh=no ;; esac
    done
  fi
  if [ "$fresh" = yes ]; then
    # Every path single-quoted for the shell; files created exclusively (noclobber), never through a linked folder;
    # Git first, so a failed run leaves the Git choice visible to the next plan.
    sq() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }
    qv=$(sq "$vault") qu=$(sq "$vault/user") qc=$(sq "$vault/CONTEXT.md") qp=$(sq "$prefs") qt=$(sq "$template")
    cmd="mkdir -p $qu && [ ! -L $qu ] && [ ! -e $qc ] && [ ! -e $qp ] && [ ! -e $qv/.git ] && [ -r $qt ]"
    id=''
    if [ "$git_on" = yes ]; then
      if [ -z "$(git -C / config user.name 2>/dev/null || true)" ] || [ -z "$(git -C / config user.email 2>/dev/null || true)" ]; then id=' -c user.name="Vial setup" -c user.email="vial@localhost"'; fi
      cmd="$own_git && $cmd && git -C $qv init -q"
    fi
    cmd="$cmd && (set -C; cat $qt > $qc) && (set -C; printf '%s\\n' '# User preferences' '' '$(pref_line autocommit "$autocommit")' '$(pref_line autopush "$autopush")' > $qp)"
    if [ "$git_on" = yes ]; then
      cmd="$cmd && git -C $qv add -- CONTEXT.md user/preferences.md && git -C $qv$id commit -q -m \"Agent Vault: initial files\" -- CONTEXT.md user/preferences.md"
    fi
    emit "Create the Agent Vault with this one command, run on its own, and check that it prints vault ok; if it does not, stop and tell the user what failed (do not finish it by hand): $cmd && echo \"vault ok\""
  else
    if ! is_vault "$vault"; then
      emit "Create the folder $vault/user (mkdir -p). Copy $template to $vault/CONTEXT.md only if $vault/CONTEXT.md does not exist; if it does, stop and run this plan again."
    elif [ ! -d "$vault/user" ]; then emit "Create the folder $vault/user (mkdir -p)."; fi
    for k in autocommit autopush; do
      if [ "$k" = autocommit ]; then val=$autocommit; else val=$autopush; fi
      if ! pref_ok "$k" "$val" "$prefs"; then
        copy_first "$prefs"
        if [ "$prefs_new" = yes ]; then emit "Add this line at the end of $prefs:"
        elif [ -f "$prefs" ]; then emit "In $prefs, delete every line that is exactly the line below or the opposite line after it, then add the line below once at the end ($append_rule). Keep every other line."
        else emit "Create $prefs only if it does not exist (if it does, stop and run this plan again), with the line \"# User preferences\", an empty line, and then this line:"; prefs_new=yes; fi
        text "$(pref_line "$k" "$val")"
        if [ -f "$prefs" ]; then out="${out}The opposite line:
BEGIN TEXT
$(pref_line "$k" "$(negate "$val")")
END TEXT
"; fi
      fi
    done
    if [ "$git_on" = yes ] && { [ ! -e "$vault/.git" ] || ! has_commit "$vault"; }; then
      emit "Make the Agent Vault its own repository: ($own_git && cd \"$vault\" && git init -q && $one_version && git add -- CONTEXT.md user/preferences.md && { $(vault_commit 'Agent Vault: initial files' 'CONTEXT.md user/preferences.md') || { git reset -q; false; }; })   (if the commit fails, stop and tell the user why)"
    fi

  fi

  # Codex
  if [ "$do_codex" = yes ]; then
    if ! has_block; then
      copy_first "$codex_md"
      emit "Add Vial's block at the end of $codex_md (create the file if missing; $append_rule). Keep every other line. The block:"
      text "$(codex_block)"
    elif ! block_ours; then
      copy_first "$codex_md"
      emit "In $codex_md, replace the lines from vial:begin to vial:end with the block below, keeping any lines of the user's own (move them outside the markers):"
      text "$(codex_block)"
    fi
    if ! codex_writable "$vault"; then copy_first "$toml"; emit "In $toml, add \"$vault\" to writable_roots of the top-level sandbox_workspace_write setting (a [sandbox_workspace_write] table, or an inline sandbox_workspace_write = { ... } if the file has one; create the table or the key if missing; keep everything else)."; fi
    if [ "$moved" = yes ]; then step_codex_out "$old_vault" "the previous Agent Vault"; fi
  else
    step_block_out "Codex is not chosen"; if [ -n "$old_vault" ]; then step_codex_out "$old_vault" "Codex is not chosen"; fi
  fi

  # Claude Code
  if [ "$do_claude" = yes ]; then
    e=''
    claude_dir_entry "$vault" || e="\"$vault\" to \"additionalDirectories\""
    claude_edit_entry "$vault" || e="${e:+$e and }\"Edit(/$vault/**)\" to \"allow\""
    if [ -n "$e" ]; then copy_first "$claude_settings"; emit "In $claude_settings, under \"permissions\", add $e (create the file or the keys if missing; keep everything else)."; fi
    if [ -z "$e" ] && claude_unknown "Edit(/$vault/**)"; then emit "Look in $claude_settings: \"Edit(/$vault/**)\" must be in the \"allow\" list under \"permissions\", and in neither \"deny\" nor \"ask\" (setup could not tell: that needs python3 and valid JSON)."; fi
    if claude_refused "$vault"; then need=$((need + 1)); copy_first "$claude_settings"; ask "\"Edit(/$vault/**)\" is under \"deny\" or \"ask\" in $claude_settings, which wins over \"allow\". May it go? Only if yes: remove that one entry there, keeping everything else."; fi
    if [ "$moved" = yes ]; then step_claude_out "$old_vault" "the previous Agent Vault"; fi
  elif [ -n "$old_vault" ]; then step_claude_out "$old_vault" "Claude Code is not chosen"; fi

  # the location, last
  if [ "$recorded" != "$vault" ]; then copy_first "$config"; emit "Write $vault as the only line of $config (mkdir -p \"$config_dir\" first)."; fi
  if [ "$backup" != no ]; then
    if [ "$autocommit" = no ]; then note "with automatic commits off, the backup holds what is committed today; later notes reach it only when the user commits and pushes them"; fi
    if [ -n "$(ls -A "$vault" 2>/dev/null)" ]; then emit "Ask the user whether everything in the Agent Vault that is not committed yet (show them: git -C \"$vault\" status --short --untracked-files=all) may be committed, so that the backup holds it. If yes: ($own_git && cd \"$vault\" && $one_version && git add -A && { git diff --cached --quiet || $(vault_commit 'Agent Vault: notes so far' .) || { git reset -q; false; }; })   (if it names possible secrets, nothing was committed: settle each one with the user, then run it again). If no: tell them that those files are not in the backup."; fi
    emit "Back up the Agent Vault to the private GitHub repository $backup, created if it does not exist. Unless gh uses ssh, this also sets in the Agent Vault's own Git settings that gh answers for GitHub's password. Run this on its own, and check that it prints backup ok; if it does not, tell the user what it says and do not finish it by hand: bash $run_here/backup.sh $backup"
  fi
  if [ "$n" -gt 0 ]; then case $out in *"$toml"*|*"$claude_settings"*) check_files ;; *) aux "Run: bash $run_here/setup.sh status" ;; esac; fi
fi

if [ -n "$refusals" ]; then say "Refused; there are no steps to follow until these are resolved:"; printf '%s' "$refusals"; exit 2; fi
if [ "$remove" = no ]; then say "Settings: Agent Vault $vault; git $git_on; autocommit $autocommit; autopush $autopush; codex $do_codex; claude $do_claude"; fi
if [ -n "$notes" ]; then say "Notes for the user:"; printf '%s' "$notes"; fi
if [ "$n" -eq 0 ]; then if [ "$remove" = yes ]; then say "Nothing to remove: setup's block, location and entries are already gone."; else say "Nothing to do: everything is already set up this way."; fi; exit 0; fi
if [ "$remove" = no ] && [ "$need" -eq 0 ]; then
  say "Nothing required: everything is set up this way. Optional steps, about entries the user may have added for Vial; do each only on the user's yes for it:"
  printf '%s' "$out"; exit 0
fi
say "Steps (nothing has been changed). Show them to the user; on their yes, do them in order, one at a time: later steps depend on earlier ones, so start each only after the previous one has finished (never as parallel tool calls). Copy text between BEGIN TEXT and END TEXT exactly, without those two lines:"
printf '%s' "$out"
