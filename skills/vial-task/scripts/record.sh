#!/usr/bin/env bash
# Write only the named Task Record. No host queries or inferred history. create and set read Git (never write it) for the
# checkout's branch and commit: agents never type the record's times or Git fields.
set -eu
unset CDPATH
umask 077
fail() { printf 'record.sh: %s\n' "$1" >&2; exit 1; }
usage='create FILE pending|in-progress REASON [--title T] [--objective T] [--acceptance T] [--next T]; set FILE STATUS REASON; pr FILE VERIFIED_URL'
action=${1:-}; file=${2:-}; value=${3:-}; reason=${4:-}
# create's section values: written verbatim, never interpreted.
title='' objective='' acceptance='' next='' seen='' n=$#
if [ "$action" = create ] && [ $# -gt 4 ]; then
  shift 4
  while [ $# -gt 0 ]; do
    [ $# -ge 2 ] || fail "$usage"
    case $1 in
      --title|--objective|--acceptance|--next) ;;
      *) fail "$usage" ;;
    esac
    case " $seen " in *" $1 "*) fail "$1 given twice" ;; esac
    case $2 in --title|--objective|--acceptance|--next) fail "$1 needs a value" ;; esac
    seen="$seen $1"
    case $1 in --title) title=$2 ;; --objective) objective=$2 ;; --acceptance) acceptance=$2 ;; --next) next=$2 ;; esac
    shift 2
  done
  n=4
  for v in "$title" "$objective" "$acceptance" "$next"; do
    ! printf '%s' "$v" | LC_ALL=C grep -q "$(printf '[\001-\010\013-\037\177]')" || fail 'section values are text: no control characters'
    # Only the heading that later status changes look for would break the record.
    ! printf '%s\n' "$v" | grep -qx '## Status history' || fail 'section values cannot contain a "## Status history" line'
  done
  case $title in *$'\n'*) fail 'give a single-line title' ;; esac
fi
case "$file" in /*.md) ;; ?*.md) file=./$file ;; *) fail "$usage" ;; esac
case "$action:$n" in
  create:4|set:4)
    case "$action:$value" in
      create:pending|create:in-progress|set:pending|set:in-progress|set:blocked|set:paused|set:done|set:cancelled) ;;
      *) fail 'invalid status for this operation' ;;
    esac
    [[ $reason =~ [^[:space:]] && ! $reason =~ [[:cntrl:]] ]] || fail 'give a short, single-line reason'
    ;;
  pr:3)
    # The caller verifies the host and task association. Never construct a URL from a branch.
    [[ $value =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*$ ]] || fail 'expected a GitHub pull request URL'
    ;;
  *) fail "$usage" ;;
esac

# Serialize helper calls. The final comparison detects intervening edits, not a race with mv.
parent=${file%/*}
[ ! -L "$parent" ] || fail 'use the real tasks directory'
if [ "$action" = create ] && [ ! -d "$parent" ]; then
  [ "${parent##*/}" = tasks ] || fail 'missing record directory'
  mkdir "$parent"
fi
lock=$file.record-lock
mkdir "$lock" || fail 'record busy; check for a running writer before retrying'
trap 'rm -f "$lock/before" "$lock/after" "$lock/unchanged"; rmdir "$lock"' EXIT
trap 'exit 1' HUP INT TERM
[ ! -L "$file" ] || fail 'use the real record, not a symbolic link'
if [ "$action" = create ]; then
  [ ! -e "$file" ] || fail 'already exists; resume the existing record'
  source=$(dirname "$0")/../templates/task-record.md
else
  [ -f "$file" ] || fail 'record not found'
  source=$file
fi
cp "$source" "$lock/before"
# Keep existing permissions when replacing a record. New records are private.
if [ "$action" != create ]; then cp -p "$source" "$lock/after"; fi
now=$(date '+%Y-%m-%dT%H:%M:%S%z')
branch=none head=none checkout=
# The task's checkout is the working directory's repository, never the record's own (the Agent Vault), found without
# inherited repository-selection variables. Read only; any failure leaves `none`.
g() { env -u GIT_DIR -u GIT_WORK_TREE -u GIT_COMMON_DIR -u GIT_INDEX_FILE -u GIT_OBJECT_DIRECTORY GIT_OPTIONAL_LOCKS=0 git "$@" 2>/dev/null; }
common() { c=$(cd "$1" && g rev-parse --path-format=absolute --git-common-dir) && (cd "$c" && pwd -P); }
if [ "$action" != pr ] && here=$(common .); then
  there=$(common "$parent" || true)
  # Same repository as the record: the vault's own, unless the record lies in a folder that repository ignores.
  if [ "$here" != "$there" ] || (cd "$parent" && g check-ignore -q .); then checkout=1; fi
fi
if [ -n "$checkout" ]; then
  branch=$(g symbolic-ref -q --short HEAD || echo none)
  if head=$(g rev-parse --short HEAD); then
    status=$(g status --porcelain) || head=none
    [ "$head" = none ] || [ -z "$status" ] || head=$head+uncommitted
  else
    head=none
  fi
fi
# A status change refreshes the fields only from the same repository the record already names, or, while they are
# still none, from the repository the project's CONTEXT.md registers (repo:).
old=''
if [ "$action" = set ] && [ -n "$checkout" ]; then
  old=$(sed -n '2,/^---$/s/^as-of-commit:[ \t]*\([0-9a-f]\{4,40\}\).*/\1/p' "$lock/before" | head -n 1)
  if [ -n "$old" ]; then
    g cat-file -e "$old^{commit}" || checkout=
  else
    # Only both fields still none, in <vault>/<project>/tasks, with the project's closed front matter naming this repo.
    ctx=$parent/../CONTEXT.md registered='' root_commit=''
    if [ "${parent##*/}" = tasks ] && [ -f "$ctx" ] && [ ! -L "$ctx" ] && [ "$(sed -n 1p "$ctx")" = --- ] &&
       sed -n '2,$p' "$ctx" | grep -qx -- --- &&
       [ "$(sed -n '2,/^---$/s/^branch:[ \t]*//p' "$lock/before" | head -n 1)" = none ] &&
       [ "$(sed -n '2,/^---$/s/^as-of-commit:[ \t]*//p' "$lock/before" | head -n 1)" = none ]; then
      registered=$(sed -n '2,/^---$/s/^repo:[ \t]*//p' "$ctx" | head -n 1)
      root_commit=$(sed -n '2,/^---$/s/^repo-root:[ \t]*\([0-9a-f]\{40,64\}\)[ \t]*$/\1/p' "$ctx" | head -n 1)
    fi
    case $registered in /*) ;; *) registered= ;; esac
    # The same identity the locator uses: the registered Git folder and the repository's first commit.
    [ "$(g rev-parse --is-shallow-repository)" = false ] || registered=
    [ -n "$registered" ] && [ -d "$registered" ] && [ "$(cd "$registered" && pwd -P)" = "$here" ] &&
      [ -n "$root_commit" ] && g rev-list --max-parents=0 HEAD | grep -qx "$root_commit" || checkout=
  fi
fi
# Ownership hint: a second session resuming a task another session started minutes ago. Not at a checkpoint, which has a
# new branch or commit to record.
was="$(sed -n '2,/^---$/s/^branch: //p' "$lock/before" | head -n 1) $old"
if [ "$action" = set ] && [ "$value" = in-progress ] &&
   { [ -z "$checkout" ] || [ -z "$old" ] || [ "$was" = "$branch ${head%+uncommitted}" ]; } &&
   [ "$(sed -n '2,/^---$/s/^status:[ \t]*//p' "$lock/before" | head -n 1)" = in-progress ]; then
  now_s=$(date +%s 2>/dev/null) || now_s=
  mtime=$(stat -c %Y "$file" 2>/dev/null) || mtime=$(stat -f %m "$file" 2>/dev/null) || mtime=
  if [[ $now_s =~ ^[0-9]+$ && $mtime =~ ^[0-9]+$ ]] && [ "$now_s" -ge "$mtime" ] && age=$(( (now_s - mtime) / 60 )) &&
     [ "$age" -lt 30 ]; then
    printf 'record.sh: this task is already in progress, last written %s minutes ago. If another session may still be working on it, check its branch, commits and record before continuing; if it was yours or was interrupted, continue.\n' "$age" >&2
  fi
fi
# Fenced code (a fence closes only on the same character, at least as long, alone on its line): headings inside are text.
fences='function fenced(line,   f, c) {
  if (!match(line, /^ ? ? ?(```+|~~~+)/)) return fence
  f = substr(line, RSTART, RLENGTH); sub(/^ +/, "", f); c = substr(f, 1, 1)
  if (!fence) { if (c == "`" && index(substr(line, RSTART + RLENGTH), "`")) return fence; fence = 1; fc = c; fl = length(f); return 2 }
  if (c == fc && length(f) >= fl && substr(line, RSTART + RLENGTH) ~ /^[ \t]*$/) { fence = 0; return 2 }
  return fence
}'
# Blockers headings outside fenced code, counted first: a duplicate is refused rather than guessed at.
BLOCKERS=$(awk "$fences"' { f = fenced($0) } !f && $0=="## Blockers" { n++ } END { print n+0 }' "$lock/before") || fail 'cannot read record'
BLOCKERS=$BLOCKERS LOCK=$lock ACTION=$action VALUE=$value REASON=$reason NOW=$now BRANCH=$branch HEAD_SHA=$head REFRESH=$checkout TITLE=$title OBJECTIVE=$objective ACCEPTANCE=$acceptance NEXT=$next awk "$fences"'
function refuse(message) { print "record.sh: " message > "/dev/stderr"; bad=1; exit 1 }
function event() { print "- " now " " value " — " ENVIRON["REASON"] }
# Entering blocked adds the reason under Blockers (the agent updates that section when it resumes). Headings inside fenced
# code are text, not sections.
function flush(   n, lines, i, only_none, last) {
  # Entering blocked: a section holding exactly "None." becomes the reason; otherwise every line stays and the reason is
  # added. Nothing else is ever removed, however the end of the section is read.
  inb=0; n=split(buf, lines, "\n"); only_none=0
  for (i=1; i<n; i++) { if (lines[i] ~ /^[ \t]*$/) continue; if (lines[i]=="None." && !only_none) { only_none=1; continue }; only_none=-1; break }
  last=0
  if (only_none!=1) for (i=1; i<n; i++) if (lines[i] !~ /^[ \t]*$/) last=i
  if (!last) { print ""; print "- " ENVIRON["REASON"]; print ""; return }
  # Every line verbatim, the reason directly after the last one with text.
  for (i=1; i<n; i++) { print lines[i]; if (i==last) print "- " ENVIRON["REASON"] }
  if (last==n-1) print ""
}
function addblockers() { if (mode=="block" && ENVIRON["BLOCKERS"]==0 && !inserted) { print "## Blockers"; print ""; print "- " ENVIRON["REASON"]; print ""; inserted=1 } }
BEGIN {
  action=ENVIRON["ACTION"]; value=ENVIRON["VALUE"]; now=ENVIRON["NOW"]
  number=value; sub(/^.*\//, "", number); link="PR: [#" number "](" value ")"
}
NR==1 { if ($0!="---") refuse("missing front matter"); print; next }
!closed && $0=="---" {
  if (statuses>1 || updates>1) refuse("duplicate status or updated fields")
  if (action=="set" && (old=="done" || old=="cancelled") && old!=value) refuse("closed task; start a new record")
  if (action=="set" && value=="done" && (old=="blocked" || old=="paused"))
    refuse("task is " old "; record resumption as in-progress before completing it")
  if (action=="create") print "created: " now
  if (action!="pr") { print "status: " value; print "updated: " now }
  if (action=="set" && value=="blocked" && old!="blocked") mode="block"
  # The same status again is a checkpoint: only the fields above change. A closed record stays as it is.
  same = action=="set" && old==value
  if (mode!="" && ENVIRON["BLOCKERS"]>1) refuse("duplicate Blockers sections; merge them by hand first")
  closed=1; print; next
}
!closed && /^status:/ { statuses++; old=$0; sub(/^status:[ \t]*/, "", old); sub(/[ \t]+$/, "", old); if (action!="pr") next }
!closed && /^updated:/ { updates++; if (action!="pr") next }
action=="create" && !closed && $0=="branch: {{BRANCH}}" { print "branch: " ENVIRON["BRANCH"]; next }
action=="create" && !closed && $0=="as-of-commit: {{HEAD_SHA}}" { print "as-of-commit: " ENVIRON["HEAD_SHA"]; next }
action=="create" && closed && $0=="# {{TITLE}}" && ENVIRON["TITLE"]!="" { print "# " ENVIRON["TITLE"]; next }
action=="create" && closed && $0=="{{What the user asked for, in their words where possible.}}" && ENVIRON["OBJECTIVE"]!="" { print ENVIRON["OBJECTIVE"]; next }
action=="create" && closed && $0=="- {{Observable condition that means done.}}" && ENVIRON["ACCEPTANCE"]!="" { print ENVIRON["ACCEPTANCE"]; next }
action=="create" && closed && $0=="{{One concrete step a fresh session can take without guessing.}}" && ENVIRON["NEXT"]!="" { print ENVIRON["NEXT"]; next }
action=="set" && ENVIRON["REFRESH"]!="" && !closed && /^branch:/ { print "branch: " ENVIRON["BRANCH"]; next }
action=="set" && ENVIRON["REFRESH"]!="" && !closed && /^as-of-commit:/ { print "as-of-commit: " ENVIRON["HEAD_SHA"]; next }
# Recognise ambiguous Markdown labels, but only move exact, verified declarations.
closed { infence = fenced($0) }
closed && !infence && /^## / { sections=1 }
action=="pr" && !sections && !infence && /^[ \t]*([-+*][ \t]+)?[*_]*[pP][rR]([ \t]+#[0-9]+)?[*_]*[ \t]*:/ {
  legacy = !closed && ($0=="pr: " value || $0=="pr: " number " (" value ")")
  if (!legacy && $0!=link && $0!="PR: " value)
    refuse("conflicting PR; check the record and host")
  links++
  if (title && NR==title+2 && $0==link) placed=1
  next
}
closed && action=="pr" && !title && !infence && /^# / { title=NR; print; print ""; print link; next }
closed && inb && !infence && /^## / { flush() }
closed && action!="pr" && !infence && /^## Status history$/ {
  if (history++) refuse("duplicate status history")
  addblockers(); print; next
}
history && !appended && !same && !infence && /^#/ { event(); print ""; appended=1 }
closed && mode!="" && !infence && !seenb && /^## Blockers$/ { seenb=1; print; inb=1; buf=""; next }
inb { buf = buf $0 "\n"; next }
{ print }
END {
  if (bad) exit 1
  if (!closed) refuse("unclosed front matter")
  if (action=="pr" && !title) refuse("missing task title")
  if ((action=="pr" && placed && links==1) || (same && (old=="done" || old=="cancelled"))) {
    print "unchanged" > (ENVIRON["LOCK"] "/unchanged"); exit
  }
  # Appending a history inside an unclosed code block would hide it and add another at every change.
  if (same) exit
  if (action=="set" && !history && fence) refuse("unclosed code block; close it first")
  if (inb) flush()
  if (action=="pr" || appended) exit
  if (!history) { print ""; addblockers(); print "## Status history\n" }
  event()
}' "$lock/before" > "$lock/after"
[ ! -e "$lock/unchanged" ] || exit 0
if [ "$action" = create ]; then
  ln "$lock/after" "$file" || fail 'cannot create record'
else
  [ ! -L "$file" ] && cmp -s "$file" "$lock/before" || fail 'record changed; read it again'
  cmp -s "$file" "$lock/after" || mv "$lock/after" "$file"
fi
