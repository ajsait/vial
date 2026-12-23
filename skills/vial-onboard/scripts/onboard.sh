#!/usr/bin/env bash
# Register a Git checkout as a project in the Agent Vault. Writes only to the vault.
#
# Usage: onboard.sh inspect-instructions [checkout-dir]  (read-only; no vault needed)
#        onboard.sh <agent-vault> [--id <project-id>] [checkout-dir]
#        onboard.sh <agent-vault> --rebind <project-id> [checkout-dir]   (the project's repository moved or was re-cloned)
#        onboard.sh <agent-vault> --offboard <project-id>                (keep all its knowledge; stop matching it)
#        onboard.sh <agent-vault> --confirm-identity <project-id> [checkout-dir]
#                  (the user confirmed this checkout is the project its path is recorded for: record its first commit)
#
# Re-onboarding a checkout whose project was offboarded reactivates that project instead of creating another.
#
# Exit codes:
#   0 created, reactivated, rebound, offboarded, or already onboarded (prints the project folder)
#     or inspection complete (ready, create-both, create-agents, add-import;
#     a second line names the importing file when present)
#   1 usage error or missing vault
#   2 instruction conflict: leave both paths alone
#   3 not inside a Git checkout
#   4 project id already used by a different repository (prints that repository: if it moved, use --rebind)
#   5 project id reserved for the vault's own folders (shared, user, proposals)
#   6 could not write the registration
#   7 another onboarding of this vault is in progress
#   8 several projects already claim the checkout
#   9 --rebind refused: the project's recorded repository still exists (this is a second clone, not a move)
#  10 --rebind, --offboard or --confirm-identity: no such project, or not the project this checkout is recorded for
#  11 --rebind refused: this checkout already belongs to another project
#  12 --rebind refused: this checkout's history does not contain the project's first commit (a different repository,
#     or a shallow clone: git fetch --unshallow, then retry)
#  13 this checkout's path is recorded for a project whose identity is unconfirmed: confirm it first (--confirm-identity)
#
# Identity: a project records its repository's path (repo) and, when the repository has commits, its first commit
# (repo-root). A checkout matches only if both agree, so a different repository at the old path is not that project.
# shellcheck disable=SC2015  # "a && b || error" below means: if either step fails, report it
set -u
unset CDPATH

# Recognise direct imports of the root instructions, not arbitrary Markdown
# or import graphs. Never follow another import to find out what it loads.
count_imports() {
  LC_ALL=C awk -v path="$1" '
    { sub(/\r$/, "") }
    # Skip examples only within matched fences. A closing fence can be
    # longer than the opener; a backtick in a backtick info string is invalid.
    fence {
      if ($0 ~ /^ *(```+|~~~+)[ \t]*$/ && index($0, fence)) {
        if (/^    /) exit 1
        fence = ""
      }
      next
    }
    /^ *(```|~~~)/ {
      if (/^    /) exit 1
      sub(/^ */, "")
      fence = substr($0, 1, 3)
      if (fence == "```" && index(substr($0, 4), "`")) exit 1
      if (fence == "~~~" && substr($0, 4, 1) == "~") exit 1
      next
    }
    {
      if (/``/ || /<!--/ || /-->/) exit 1
      gsub(/`[^`]+`/, " ")
      if (/`/ || /[^[:alnum:]_. \t-]@/ || /^(    |\t).*@/) exit 1
      for (i = 1; i <= NF; i++) {
        if ($i !~ /^@/) continue
        if (path == "AGENTS.md") exit 1
        if (path == ".claude/CLAUDE.md") {
          if ($i != "@../AGENTS.md") exit 1
        } else if ($i != "@AGENTS.md" && $i != "@./AGENTS.md") exit 1
        count++
      }
    }
    END { if (fence) exit 1; print count + 0 }
  ' "$1"
}

conflict() {
  echo conflict
  echo "Leave both instruction files untouched: $1" >&2
  exit 2
}

inspect_instructions() {
  local up path found importer='' imports=0
  cd -P -- "$1" && up=$(git rev-parse --show-cdup) && cd -P "${up:-.}" || exit 3
  [ "$(git rev-parse --is-inside-work-tree)" = true ] || exit 3
  # Check the actual spelling even on case-insensitive macOS volumes.
  [ -r . ] || conflict 'cannot inspect repository root'
  # Inherited glob filters must not hide entries or weaken the exact match.
  unset GLOBIGNORE
  shopt -u nocasematch failglob
  shopt -s nullglob nocaseglob
  for path in [a]gents.md [c]laude.md [c]laude.local.md .[c]laude; do
    case $path in
      AGENTS.md|CLAUDE.md|CLAUDE.local.md|.claude) ;;
      *) conflict 'noncanonical instruction path casing' ;;
    esac
  done
  # Check the parent before probing even a missing nested file. -e alone
  # cannot distinguish a dangling symlink from an absent path.
  [ ! -L .claude ] || conflict '.claude is a symlink'
  if [ -e .claude ]; then
    [ -d .claude ] && [ -x .claude ] && [ -r .claude ] || conflict 'unsafe .claude directory'
    for path in .claude/[c]laude.md .claude/[r]ules; do
      [ "$path" = .claude/CLAUDE.md ] || conflict 'check .claude rules or path casing manually'
    done
  fi
  for path in AGENTS.md CLAUDE.md .claude/CLAUDE.md CLAUDE.local.md; do
    [ ! -L "$path" ] || conflict "$path is a symlink"
    [ -e "$path" ] || continue
    [ -f "$path" ] && [ -r "$path" ] || conflict "$path is not a readable regular file"
    if [ -s "$path" ] && ! LC_ALL=C grep -Iq '^' "$path"; then conflict "cannot read $path as text"; fi
    found=$(count_imports "$path") || conflict "unclear import or possible cycle in $path"
    if [ "$found" -gt 0 ]; then importer=$path; fi
    imports=$((imports + found))
  done
  if [ -f CLAUDE.md ]; then
    found=$(find CLAUDE.md -links +1 -print) && [ -z "$found" ] || conflict 'cannot safely edit hard-linked CLAUDE.md'
  fi
  [ "$imports" -le 1 ] || conflict 'multiple imports of AGENTS.md'
  if [ ! -e AGENTS.md ]; then
    if [ "$imports" = 0 ]; then echo create-both; else echo create-agents; fi
  elif [ "$imports" = 0 ]; then echo add-import
  else echo ready; fi
  if [ -n "$importer" ]; then echo "import: $importer"; fi
}

if [ "${1:-}" = inspect-instructions ]; then
  [ "$#" -le 2 ] || exit 1
  inspect_instructions "${2:-.}"
  exit 0
fi

here=$(cd "$(dirname "$0")" && pwd -P)
vault=${1:-}
while [ "${vault%/}" != "$vault" ] && [ "$vault" != / ]; do vault=${vault%/}; done   # as the locator does
[ -n "$vault" ] && [ -d "$vault" ] || { echo "error: Agent Vault not found: ${vault:-<unset>}" >&2; exit 1; }
shift
id='' action=onboard
case ${1:-} in
  --id|--rebind|--offboard|--confirm-identity)
    [ -n "${2:-}" ] || { echo "error: $1 needs a project id" >&2; exit 1; }
    case $1 in --rebind) action=rebind ;; --offboard) action=offboard ;; --confirm-identity) action=confirm ;; esac
    id=$2; shift 2 ;;
esac
dir=${1:-$PWD}

# Front-matter edits are made on a copy (set_field, drop_field), checked, then published in one rename (publish).
set_field() { # set_field <file> <key> <value>: replace the field, or add it after the opening ---
  key="$2" val="$3" awk 'BEGIN { key = ENVIRON["key"]; val = ENVIRON["val"] }
    NR == 1 && $0 == "---" { infm = 1; print; next }
    infm && $0 == "---" { if (!done) print key ": " val; done = 1; closed = 1; infm = 0; print; next }
    infm { i = index($0, ":"); if (i > 0 && substr($0, 1, i - 1) == key) { if (!done) print key ": " val; done = 1; next } }
    { print } END { exit !closed }' "$1" > "$1.new" && cat "$1.new" > "$1" && rm -f "$1.new" && [ "$(field "$1" "$2")" = "$3" ]
}
drop_field() { # drop_field <file> <key>
  key="$2" awk 'BEGIN { key = ENVIRON["key"] } NR == 1 && $0 == "---" { infm = 1; print; next } infm && $0 == "---" { infm = 0; closed = 1 }
    infm { i = index($0, ":"); if (i > 0 && substr($0, 1, i - 1) == key) next } { print } END { exit !closed }' "$1" > "$1.new" && cat "$1.new" > "$1" && rm -f "$1.new" && [ -z "$(field "$1" "$2")" ]
}
field() { # the value of a front-matter field; nothing unless the front matter is closed
  key="$2" awk 'BEGIN { key = ENVIRON["key"] } NR == 1 && $0 != "---" { exit }
  NR > 1 && $0 == "---" { if (found) print v; exit }
  NR > 1 && !found { i = index($0, ":"); if (i > 0 && substr($0, 1, i - 1) == key) { v = substr($0, i + 1); sub(/^[ \t]+/, "", v); sub(/[ \t\r]+$/, "", v); found = 1 } }' "$1"; }
# The copy lives in a fresh private folder (no name an existing file or link could take), removed on exit.
edit_copy() { workdir=$(mktemp -d "$(dirname "$1")/.onboard-edit.XXXXXX") && work="$workdir/CONTEXT.md" && cp -p "$1" "$work" || { echo "error: could not update $1" >&2; exit 6; }; }
publish() { mv "$work" "$1" || { echo "error: could not update $1" >&2; exit 6; }; rm -rf "$workdir"; workdir=''; }
roots() { # first commit(s): none for an empty repository, and none for a shallow clone (its boundary is not a first commit)
  [ "$(git -C "$1" rev-parse --is-shallow-repository 2>/dev/null)" != true ] || return 0
  git -C "$1" rev-list --max-parents=0 HEAD 2>/dev/null || true
}
has_root() { [ -n "$2" ] && roots "$1" | grep -q -x -F "$2"; }
# Is this checkout the project whose CONTEXT.md is $1 (by identity, not path)? Its first commit when recorded, else the
# exact checkout the user onboarded or confirmed (ADR-0001: never by path alone).
same_project() {
  local w; w=$(field "$1" repo-root)
  if [ -n "$w" ]; then has_root "$dir" "$w"; else [ -n "$(field "$1" confirmed-checkout)" ] && [ "$(field "$1" confirmed-checkout)" = "$(checkout_id "$common")" ]; fi
}
# shellcheck disable=SC2012  # one known path; ls -i is the portable way to read its inode
checkout_id() { ls -di "$1" 2>/dev/null | awk '{print $1}'; }   # the .git folder on disk: survives a move, not a new repository
# Record what identifies the project: its first commit when the repository has one, else this exact checkout.
identify() { # identify <CONTEXT.md copy> : uses $dir and $common
  f1=$(roots "$dir" | LC_ALL=C sort | head -n 1)
  if [ -n "$f1" ]; then set_field "$1" repo-root "$f1" && drop_field "$1" confirmed-checkout
  else set_field "$1" confirmed-checkout "$(checkout_id "$common")"; fi
}
# An existing project named on the command line: a plain id, never a path, a link or a vault folder.
project_ctx() {
  case $id in ''|*[!a-z0-9-]*|-*|shared|user|proposals) echo "error: no project $id in $vault" >&2; exit 10 ;; esac
  ctx="$vault/$id/CONTEXT.md"
  [ -f "$ctx" ] && [ ! -L "$vault/$id" ] && [ ! -L "$ctx" ] || { echo "error: no project $id in $vault" >&2; exit 10; }
  case $(field "$ctx" repo) in /*) ;; *) echo "error: $vault/$id is not a registered project (its CONTEXT.md declares no repository path in closed front matter)" >&2; exit 10 ;; esac
}

# One onboarding, rebind or offboarding at a time per vault: lookup and publication must not interleave.
lock="$vault/.onboard.lock"
if ! mkdir "$lock" 2>/dev/null; then
  if [ -d "$lock" ]; then echo "error: another onboarding is in progress (remove $lock if it is stale)" >&2; exit 7; fi
  echo "error: cannot write to $vault" >&2; exit 6
fi
staging='' workdir=''
trap 'rm -rf "$lock" ${staging:+"$staging"} ${workdir:+"$workdir"}' EXIT
trap 'exit 130' INT TERM HUP

if [ "$action" = offboard ]; then
  project_ctx; edit_copy "$ctx"
  set_field "$work" status offboarded && set_field "$work" offboarded-on "$(date +%Y-%m-%d)" || { rm -f "$work"; echo "error: could not update $ctx (is its front matter intact?)" >&2; exit 6; }
  publish "$ctx"
  echo "offboarded: $vault/$id (all of its knowledge is kept; onboard the checkout again to reactivate it)"
  exit 0
fi

common=$(git -C "$dir" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || { echo "error: not a Git checkout: $dir" >&2; exit 3; }
common=$(cd "$common" && pwd -P)

found=$(bash "$here/../../vial-task/scripts/locate.sh" "$vault" "$dir" 2>&1); rc=$?
case $rc in
  0) if [ "$action" = confirm ]; then
       pj=$(printf '%s\n' "$found" | sed -n 's/^project: //p')
       [ "$pj" = "$vault/$id" ] || { echo "error: this checkout belongs to $pj, not $id" >&2; exit 10; }
       case $found in *"identity: record this project's first commit"*)   # the confirmed checkout now has one
         project_ctx; edit_copy "$ctx"; identify "$work" || { echo "error: could not update $ctx" >&2; exit 6; }; publish "$ctx"
         echo "identity recorded: $pj (first commit $(field "$ctx" repo-root))"; exit 0 ;; esac
       echo "already confirmed: $pj"; exit 0
     fi
     [ "$action" = rebind ] || { echo "already onboarded: $(printf '%s\n' "$found" | sed -n 's/^project: //p')"; exit 0; } 
     echo "error: this checkout already belongs to $(printf '%s\n' "$found" | sed -n 's/^project: //p')" >&2; exit 11 ;;
  5) if [ "$action" != confirm ]; then printf '%s\n' "$found" >&2; exit 13; fi
     project_ctx
     case $found in *"unconfirmed: $vault/$id records this path"*) ;; *) printf '%s\n' "$found" >&2; echo "error: $id is not the project this checkout's path is recorded for" >&2; exit 10 ;; esac
     edit_copy "$ctx"; identify "$work" || { echo "error: could not update $ctx" >&2; exit 6; }; publish "$ctx"
     echo "identity confirmed: $vault/$id ($(f=$(field "$ctx" repo-root); [ -n "$f" ] && echo "first commit $f" || echo "this checkout; its first commit is recorded once it has one"))"; exit 0 ;;
  2) if [ "$action" = confirm ]; then printf '%s\n' "$found" >&2; echo "error: no project's path matches this checkout: nothing to confirm" >&2; exit 10; fi
     hints=$(printf '%s\n' "$found" | grep '^  moved?:' || true) ;;
  4) printf '%s\n' "$found" >&2; echo "error: several projects already claim this checkout; resolve that first" >&2; exit 8 ;;
  *) printf '%s\n' "$found" >&2; exit 1 ;;
esac

if [ "$action" = rebind ]; then
  project_ctx
  for other in "$vault"/*/CONTEXT.md; do   # an offboarded project of this checkout: reactivate that instead
    [ -f "$other" ] && [ ! -L "$other" ] && [ ! -L "$(dirname "$other")" ] && [ "$other" != "$ctx" ] && [ "$(field "$other" status)" = offboarded ] || continue
    r=$(field "$other" repo); case $r in /*) ;; *) continue ;; esac; [ -d "$r" ] && r=$(cd "$r" && pwd -P)
    same_project "$other" || continue
    if [ "$r" = "$common" ]; then echo "error: this checkout already belongs to the offboarded project $(dirname "$other"): onboard it again to reactivate that project" >&2; exit 11; fi
  done
  old=$(field "$ctx" repo); want=$(field "$ctx" repo-root)
  if [ -n "$want" ] && ! has_root "$dir" "$want"; then
    if [ "$(git -C "$dir" rev-parse --is-shallow-repository 2>/dev/null)" = true ]; then
      echo "error: this checkout is a shallow clone, so its first commit cannot be checked: git fetch --unshallow, then retry" >&2; exit 12
    fi
    echo "error: this checkout's history does not contain $id's first commit ($want): it is a different repository" >&2; exit 12
  fi
  # The recorded path still holding this project (its first commit, or the confirmed checkout) means a second clone.
  held=no
  if [ -n "$old" ] && [ -e "$old" ]; then
    if [ -n "$want" ]; then has_root "$old" "$want" && held=yes
    else cc=$(field "$ctx" confirmed-checkout); { [ -z "$cc" ] || [ "$(checkout_id "$old")" = "$cc" ]; } && held=yes; fi
  fi
  if [ "$held" = yes ]; then
    echo "error: $id's recorded repository still exists ($old): this checkout is a second clone; onboard it with its own --id" >&2; exit 9
  fi
  edit_copy "$ctx"
  set_field "$work" repo "$common" && { [ -n "$want" ] || identify "$work"; } && drop_field "$work" status && drop_field "$work" offboarded-on || { rm -f "$work"; echo "error: could not update $ctx (is its front matter intact?)" >&2; exit 6; }
  publish "$ctx"
  echo "rebound: $vault/$id (was $old, now $common)"
  exit 0
fi

# Re-onboarding: an offboarded project of this same checkout is reactivated, never duplicated (several: ask).
claims=0 claimants=''
for c in "$vault"/*/CONTEXT.md; do
  [ -f "$c" ] && [ ! -L "$(dirname "$c")" ] && [ ! -L "$c" ] && [ "$(field "$c" status)" = offboarded ] || continue
  r=$(field "$c" repo); case $r in /*) ;; *) continue ;; esac; [ -d "$r" ] && r=$(cd "$r" && pwd -P)
  same_project "$c" || continue   # by identity, never by path alone
  if [ "$r" = "$common" ]; then claims=$((claims + 1)); claimants="$claimants  $(dirname "$c")
"; fi
done
if [ "$claims" -gt 1 ]; then printf '%s' "$claimants" >&2; echo "error: several offboarded projects claim this checkout; resolve that first" >&2; exit 8; fi
for ctx in "$vault"/*/CONTEXT.md; do
  [ -f "$ctx" ] && [ ! -L "$(dirname "$ctx")" ] && [ ! -L "$ctx" ] || continue
  [ "$(field "$ctx" status)" = offboarded ] || continue
  r=$(field "$ctx" repo); case $r in /*) ;; *) continue ;; esac; [ -d "$r" ] && r=$(cd "$r" && pwd -P)
  same_project "$ctx" || continue
  if [ "$r" = "$common" ]; then
    edit_copy "$ctx"
    drop_field "$work" status && drop_field "$work" offboarded-on || { rm -f "$work"; echo "error: could not update $ctx" >&2; exit 6; }
    publish "$ctx"
    echo "reactivated: $(dirname "$ctx")"; exit 0
  fi
done

if [ -z "$id" ]; then
  case "$common" in
    */.git) id=$(basename "$(dirname "$common")") ;;
    *) id=$(basename "$common" .git) ;;
  esac
fi
id=$(printf '%s' "$id" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9-' '-' | sed 's/--*/-/g; s/^-//; s/-$//')
[ -n "$id" ] || { echo "error: could not derive a project id; pass --id" >&2; exit 1; }
case $id in shared|user|proposals) echo "error: '$id' is reserved for the vault's own folders; pass a different --id" >&2; exit 5 ;; esac
if [ -e "$vault/$id" ]; then
  other=''
  if [ -f "$vault/$id/CONTEXT.md" ] && [ ! -L "$vault/$id" ] && [ ! -L "$vault/$id/CONTEXT.md" ]; then other=$(field "$vault/$id/CONTEXT.md" repo 2>/dev/null); fi
  echo "id-taken: $vault/$id belongs to another repository ($other)" >&2
  if [ -n "$other" ] && [ ! -e "$other" ]; then
    echo "that repository no longer exists: if this checkout is the same project moved or re-cloned, use --rebind $id" >&2
  else echo "choose a different --id" >&2; fi
  exit 4
fi

esc() { printf '%s' "$1" | sed 's/[&#\\]/\\&/g'; }
# Build the project folder beside its final name, then rename it into place in one step.
staging=$(mktemp -d "$vault/.onboard.XXXXXX") || { echo "error: cannot write to $vault" >&2; exit 6; }
sed -e "s#{{ABSOLUTE_GIT_COMMON_DIR}}#$(esc "$common")#" -e "s#{{PROJECT_NAME}}#$(esc "$id")#" \
  "$here/../templates/project-CONTEXT.md" > "$staging/CONTEXT.md" || { echo "error: could not write CONTEXT.md" >&2; exit 6; }
identify "$staging/CONTEXT.md" || { echo "error: could not write CONTEXT.md" >&2; exit 6; }   # onboarding this checkout confirms it
if [ ! -f "$vault/CONTEXT.md" ]; then
  if ! { cp "$here/../templates/vault-CONTEXT.md" "$staging/.vault-CONTEXT.md" && mv "$staging/.vault-CONTEXT.md" "$vault/CONTEXT.md"; }; then
    echo "error: could not write the vault CONTEXT.md" >&2; exit 6
  fi
fi
[ ! -e "$vault/$id" ] || { echo "id-taken: $vault/$id appeared during onboarding" >&2; exit 4; }
mv "$staging" "$vault/$id" || { echo "error: could not create $vault/$id" >&2; exit 6; }
staging=''
echo "created: $vault/$id"
if [ -n "${hints:-}" ]; then
  echo "note: if this checkout is one of these projects moved or re-cloned, use --rebind <id> instead (and remove $vault/$id):" >&2
  printf '%s\n' "$hints" >&2
fi
