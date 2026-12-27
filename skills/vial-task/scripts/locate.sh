#!/usr/bin/env bash
# Resolve the Agent Vault project for a Git checkout and list its open Task Records.
#
# Usage: locate.sh <agent-vault> [--show | --check-lesson <lesson-path>] [checkout-dir]
# --check-lesson prints only the matching lesson line. Use the exact path the locator lists.
#
# Output on success (exit 0):
#   project: <agent-vault>/<project-id>
#   scope: never list or search the vault root or other projects' folders ... (a fixed reminder, read before any other vault command)
#   open: <task-record-path> | status: <status> | branch: <branch> | <title>
#   lesson: <lesson-path> | <applies-when>      (project and shared lessons with status: active)
#   proposals: <n> open about Vial itself, in <folder>   (--show only, if any)
# Symbolic links inside the vault are never followed or read.
# With --show, also prints the project's CONTEXT.md and policy.md (delivery requirements, if present) and, when exactly one record
# is open, that record and the specs and decisions it refers to (SPEC-<NNN> and
# ADR-<NNN> IDs, and relative links into the project's specs/ or decisions/, never
# archived revisions), plus the user's preferences under the order of ordinary choices, so a resuming agent needs no
# further vault reads to start.
#
# Exit codes:
#   0 exactly one project matched
#   1 usage error, unreadable vault, a Git older than 2.31, or a project note that cannot be read, so that the answer is not known
#   2 not onboarded: no active project declares this checkout. Offboarded projects never match. A project whose
#     recorded path no longer holds it (gone, or another repository) is listed as "moved?" when it could be this
#     checkout (no first commit recorded, or this history has it), for onboard.sh --rebind. A project that records
#     this path but whose first commit (repo-root) is not in this checkout is listed as "identity-mismatch".
#   3 not inside a Git checkout
#   4 ambiguous: more than one project declares this checkout
#   5 unconfirmed: the one project for this path has no recorded first commit, and this is not the checkout the user
#     confirmed for it; nothing of the project is shown until the user confirms (onboard.sh --confirm-identity <id>)
#   6 requested lesson not discoverable with a nonblank trigger
set -u
unset CDPATH

vault=${1:-}
show=0
target=''
case ${2:-} in
  --show) show=1; shift ;;
  --check-lesson)
    if [ -z "${3:-}" ] || [ "$#" -gt 4 ]; then
      echo 'usage: locate.sh <agent-vault> --check-lesson <lesson-path> [checkout-dir]' >&2
      exit 1
    fi
    target=$3; shift 2 ;;
esac
dir=${2:-$PWD}

while [ "${vault%/}" != "$vault" ] && [ "$vault" != "/" ]; do vault=${vault%/}; done
if [ -z "$vault" ] || [ ! -d "$vault" ]; then
  echo "error: Agent Vault not found: ${vault:-<unset>}" >&2
  exit 1
fi

common=$(git -C "$dir" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || {
  echo "error: not a Git checkout: $dir" >&2
  exit 3
}
# Git before 2.31 prints the option it does not know and goes on.
case $common in /*) ;; *) echo "error: Vial needs Git 2.31 or later, and this is $(git --version). Tell the user, and do not onboard this checkout" >&2; exit 1 ;; esac
common=$(cd "$common" && pwd -P)

# fields <keys> <file>...: one line for each file, with its values of these front-matter fields (first block between ---
# lines; nothing unless the block is closed) and, for the key #, its title; a control character (037) ends each value. One
# awk for all files: a program started for each takes seconds in a vault with many notes.
fields() {
  # In the C locale: a note in another encoding would stop awk, and with it all notes.
  keys=$1 LC_ALL=C awk 'BEGIN {
    n = split(ENVIRON["keys"], key, " "); for (k = 1; k <= n; k++) if (key[k] == "#") titled = 1
    for (a = 1; a < ARGC; a++) {
      split("", v); split("", value); title = ""; has_title = 0; line = 0; block = 1; got = 1
      while ((block || (titled && !has_title)) && (got = (getline l < ARGV[a])) > 0) {
        line++
        if (titled && !has_title && l ~ /^# /) { title = substr(l, 3); has_title = 1 }
        if (!block) continue
        if (line == 1) { if (l != "---") block = 0; continue }
        if (l == "---") { block = 0; for (k in v) value[k] = v[k]; continue }
        i = index(l, ":"); name = substr(l, 1, i - 1)
        if (i > 1 && !(name in v)) { x = substr(l, i + 1); sub(/^[ \t]+/, "", x); sub(/[ \t\r]+$/, "", x); v[name] = x }
      }
      if (got < 0) print "cannot read: " ARGV[a] > "/dev/stderr"
      close(ARGV[a])
      for (k = 1; k <= n; k++) { x = key[k] == "#" ? title : value[key[k]]; gsub(/\037/, " ", x); printf "%s\037", x }
      printf "\n"
    }
  }' "${@:2}"
}
field() { local v; IFS=$'\037' read -r v _ < <(fields "$2" "$1"); printf '%s\n' "$v"; }
# list <keys> <file>...: the files that are plain (below), in found, and their fields, in the same order, in rows.
list() {
  local keys=$1 f i n row
  found=() rows=(); shift
  for f in "$@"; do
    plain "$f" || continue
    found+=("$f")
  done
  [ -n "$keys" ] || return 0
  for ((i = 0; i < ${#found[@]}; i += 500)); do
    while IFS= read -r row; do rows+=("$row"); done < <(fields "$keys" "${found[@]:i:500}")
    # One row for each file, or a note would get the values of another.
    n=$((i + 500)); [ "$n" -le "${#found[@]}" ] || n=${#found[@]}
    [ "${#rows[@]}" -eq "$n" ] || { echo 'error: the notes could not all be read' >&2; exit 1; }
  done
}

matches=''
moved=''
mismatch=''
unknown=''
count=0
# This checkout's first commit(s): none for an empty repository or a shallow clone (its boundary is not a first commit).
shallow=$(git -C "$dir" rev-parse --is-shallow-repository 2>/dev/null || echo false)
roots=''; [ "$shallow" = true ] || roots=$(git -C "$dir" rev-list --max-parents=0 HEAD 2>/dev/null || true)
gone_or_other() { # gone_or_other <recorded repo> <recorded root>: the recorded path no longer holds that project
  [ -e "$1" ] || return 0
  [ -n "$2" ] || return 1
  ! git -C "$1" rev-list --max-parents=0 HEAD 2>/dev/null | grep -q -x -F "$2"
}
# A regular file inside the vault, reached without passing through any symbolic link.
plain() {
  [ -f "$1" ] || return 1
  p=$1
  while [ "$p" != "$vault" ] && [ "$p" != "/" ] && [ "$p" != "." ]; do
    [ ! -L "$p" ] || return 1
    p=${p%/*}; p=${p:-/}   # not dirname: a program started for every folder of every note takes seconds
  done
}

for ctx in "$vault"/*/CONTEXT.md; do
  plain "$ctx" || continue
  [ -r "$ctx" ] || { echo "cannot read: $ctx" >&2; unknown=1; continue; }
  repo=$(field "$ctx" repo)
  [ -n "$repo" ] || continue
  case $repo in /*) ;; *) continue ;; esac   # registrations record an absolute repository path
  # A moved project is suggested only if it could be this checkout: no first commit recorded, or this history has it
  # (a repository without commits has none, and a shallow clone cannot show it: fetch --unshallow first).
  hint_ok=yes; want=$(field "$ctx" repo-root)
  if [ -n "$want" ] && ! printf '%s\n' "$roots" | grep -q -x -F "$want"; then hint_ok=no; fi
  if [ "$(field "$ctx" status)" = offboarded ]; then
    [ "$hint_ok" = no ] || ! gone_or_other "$repo" "$want" || moved="$moved  moved?: $(dirname "$ctx") (offboarded; its recorded repository $repo no longer holds it)
"
    continue
  fi
  [ "$repo" = "$common" ] || [ "$hint_ok" = no ] || ! gone_or_other "$repo" "$want" || moved="$moved  moved?: $(dirname "$ctx") (its recorded repository $repo no longer holds it)
"
  [ -d "$repo" ] && repo=$(cd "$repo" && pwd -P)
  if [ "$repo" = "$common" ]; then
    want=$(field "$ctx" repo-root)
    # Fail closed: a recorded first commit must be found (an empty repository, or a shallow clone, cannot show it).
    if [ -n "$want" ] && ! printf '%s\n' "$roots" | grep -q -x -F "$want"; then
      why="a different repository, or a branch with a history of its own, such as gh-pages: then switch to a usual one"; [ "$shallow" != true ] || why="a different repository, or a shallow clone: git fetch --unshallow, then retry"
      mismatch="$mismatch  identity-mismatch: $(dirname "$ctx") records this path, but its first commit $want is not in this checkout ($why)
"
      continue
    fi
    count=$((count + 1))
    project=$(dirname "$ctx")
    matches="$matches  $project
"
  fi
done

if [ "$count" -eq 0 ] && [ -n "$unknown" ]; then
  echo "error: not known whether this checkout is onboarded, because a project note above cannot be read. Tell the user, and do not onboard it before that is settled" >&2
  exit 1
fi
if [ "$count" -eq 0 ]; then
  echo "not-onboarded: no project in $vault declares repo: $common" >&2
  if [ "$shallow" = true ]; then echo "  note: this is a shallow clone; a moved project is recognised only after git fetch --unshallow" >&2; fi
  [ -z "$mismatch" ] || printf '%s' "$mismatch" >&2
  [ -z "$moved" ] || printf '%s' "$moved" >&2
  exit 2
fi
if [ "$count" -gt 1 ]; then
  echo "ambiguous: several projects declare repo: $common" >&2
  printf '%s' "$matches" >&2
  exit 4
fi

# A project registered without its first commit (onboarded before any commit, or from a shallow clone) is never matched
# by path alone (fail closed, ADR-0001): only the exact checkout the user confirmed (its .git folder on disk, recorded as
# confirmed-checkout) matches. Any other checkout at that path: name the project, show nothing of it, and stop.
pending=''
if [ -z "$(field "$project/CONTEXT.md" repo-root)" ]; then
  # shellcheck disable=SC2012  # one known path; ls -i is the portable way to read its inode
  here_id=$(ls -di "$common" 2>/dev/null | awk '{print $1}')
  if [ -z "$here_id" ] || [ "$(field "$project/CONTEXT.md" confirmed-checkout)" != "$here_id" ]; then
    echo "unconfirmed: $project records this path but its identity cannot be checked; ask the user whether this checkout is that project. With their yes: onboard.sh <vault> --confirm-identity $(basename "$project")" >&2
    exit 5
  fi
  [ -z "$roots" ] || pending=yes   # the confirmed checkout now has a first commit to record
fi
# Check membership in the same listing a fresh session uses. Never open a caller-supplied path.
lessons() {
  local i lesson status trigger files=()
  for lesson in "$project"/lessons/*.md "$vault"/shared/lessons/*.md; do
    if [ -z "$target" ] || [ "$lesson" = "$target" ]; then files+=("$lesson"); fi
  done
  [ "${#files[@]}" -gt 0 ] || return 1   # only with a target
  list 'status applies-when' "${files[@]}"
  for ((i = 0; i < ${#found[@]}; i++)); do
    lesson=${found[i]}
    IFS=$'\037' read -r status trigger _ <<< "${rows[i]}"
    [ "$status" = active ] || continue
    if [ -n "$target" ] && [[ ! $trigger =~ [^[:space:]] ]]; then continue; fi
    printf 'lesson: %s | %s\n' "$lesson" "$trigger"
    if [ -n "$target" ]; then return 0; fi
  done
  [ -z "$target" ]
}
if [ -n "$target" ]; then
  if lessons; then exit 0; fi
  echo 'lesson not discoverable: check its path, active status and applies-when' >&2
  exit 6
fi
echo "project: $project"
echo "scope: never list or search the vault root or other projects' folders unless the user asks; open other vault files only by the exact paths Vial gives"
if [ -n "$pending" ]; then
  echo "identity: record this project's first commit now (same confirmed checkout; no question needed, but not on a read-only request): onboard.sh <vault> --confirm-identity $(basename "$project")"
fi
# The specs and decisions a record refers to, once each: SPEC-<NNN> and ADR-<NNN> IDs (the vial-spec file names) and
# relative links that resolve into this project's specs/ or decisions/ folder. Never archived revisions, nothing
# outside the project, never through a symbolic link.
linked() {
  rec_dir=$(dirname "$1")
  canon=$(cd "$project" && pwd -P)
  {
    grep -o -E '(SPEC|ADR)-[0-9]+' "$1" | while IFS= read -r id; do
      case $id in SPEC-*) sub=specs ;; *) sub=decisions ;; esac
      for doc in "$project/$sub/$id"-*.md; do printf '%s\n' "$doc"; done
    done
    grep -o -E '[^][()`<>"'"'"' ]+\.md' "$1" | while IFS= read -r rel; do
      case $rel in /*) continue ;; esac
      d=$(cd "$rec_dir" 2>/dev/null && cd "$(dirname "$rel")" 2>/dev/null && pwd -P) || continue
      case $d in "$canon/specs" | "$canon/decisions") printf '%s\n' "$project/${d##*/}/${rel##*/}" ;; esac
    done
  } | awk '!seen[$0]++' | while IFS= read -r doc; do
    case $doc in "$project"/specs/* | "$project"/decisions/*) plain "$doc" && printf '%s\n' "$doc" ;; esac
  done
}

open_count=0
open_last=''
list 'status branch #' "$project"/tasks/*.md
for ((i = 0; i < ${#found[@]}; i++)); do
  rec=${found[i]}
  IFS=$'\037' read -r status branch title _ <<< "${rows[i]}"
  case "$status" in
    done|cancelled) continue ;;
  esac
  echo "open: $rec | status: ${status:-unknown} | branch: $branch | $title"
  open_count=$((open_count + 1))
  open_last=$rec
done
lessons
unread=0
note() { printf '%s===== %s\n' "$2" "$1"; cat "$1" || unread=1; }   # note <file> <before the heading>
if [ "$show" -eq 1 ]; then
  # How many proposals to change Vial itself are open (proposed, approved, adopted in part, or older free text not yet
  # migrated); nothing when all are closed.
  list '' "$vault"/proposals/*.md
  open_props=0
  for ((i = 0; i < ${#found[@]}; i += 500)); do n=$(LC_ALL=C awk 'BEGIN {
    for (a = 1; a < ARGC; a++) {
      s = u = ""; line = closed_block = 0
      while ((got = (getline l < ARGV[a])) > 0) {
        if (++line == 1) { if (l != "---") break; continue }
        if (l == "---") { closed_block = 1; break }
        if (l ~ /^status:/) { s = l; sub(/^status:[ \t]*/, "", s); sub(/[ \t\r]+$/, "", s) }
        if (l ~ /^updated:/) { u = l; sub(/^updated:[ \t]*/, "", u) }
      }
      if (got < 0) print "cannot read: " ARGV[a] > "/dev/stderr"
      close(ARGV[a])
      closed = s ~ /^(adopted|declined|superseded)([ (;:]|$)/ && s !~ /^adopted in part([ (;:]|$)/
      if (closed_block && !(closed && u != "")) n++
    }
    print n + 0
  }' "${found[@]:i:500}") || { echo 'error: the proposals could not all be read' >&2; exit 1; }
    open_props=$((open_props + n))
  done
  [ "$open_props" -eq 0 ] || echo "proposals: $open_props open about Vial itself, in $vault/proposals"
  if plain "$vault/user/preferences.md"; then
    printf '\nOrdinary choices (formatting, naming): this request > trusted project conventions > these saved preferences > Vial defaults; none of them grants permission, except the saved `Agent Vault:` lines below, which set Agent Vault commits and pushes.\n'
    note "$vault/user/preferences.md" ''
  fi
  note "$project/CONTEXT.md" $'\n'
  if plain "$project/policy.md"; then note "$project/policy.md" $'\n'; fi
  if [ "$open_count" -eq 1 ]; then
    note "$open_last" $'\n'
    while IFS= read -r doc; do note "$doc" $'\n'; done < <(linked "$open_last")
  fi
fi
[ "$unread" -eq 0 ] || { echo 'error: a note above could not be read, so its requirements are not known: tell the user' >&2; exit 1; }
exit 0
