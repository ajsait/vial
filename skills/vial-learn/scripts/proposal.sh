#!/usr/bin/env bash
# Record a Vial proposal's status change: date from the clock, one Status history line, the text otherwise unchanged.
#   proposal.sh set <vault>/proposals/<slug>.md STATUS "SOURCE"
#     STATUS: approved | adopted | "adopted in part" | declined | superseded (proposed is set when a proposal is created).
#     SOURCE, one line: approved and declined quote the user; adopted and superseded name what settled it (a PR or
#     commit, a spec or ADR, a link); "adopted in part" also says what remains ("...; remaining: ...").
#   proposal.sh migrate <vault>/proposals/<slug>.md
#     adds created, updated and a Status history to an older proposal, keeping its text byte for byte.
# Open: proposed, approved, adopted in part. Closed: adopted, declined, superseded. A closed proposal never reopens:
# stage a new one. The script never decides or infers approval; the caller states the source.
set -eu
unset CDPATH
fail() { printf 'proposal.sh: %s\n' "$1" >&2; exit 1; }
usage='set FILE STATUS SOURCE | migrate FILE'
action=${1:-}; file=${2:-}; value=${3:-}; source=${4:-}
case "$action:$#" in set:4|migrate:2) ;; *) fail "$usage" ;; esac
case "$file" in /*) ;; ?*) file=./$file ;; *) fail "$usage" ;; esac
case "$file" in */proposals/*.md) ;; *) fail 'expected <vault>/proposals/<slug>.md' ;; esac
dir=${file%/*}
[ "${dir##*/}" = proposals ] && [ -d "$dir" ] && [ ! -L "$dir" ] || fail 'use the real proposals folder'
[ -f "$file" ] && [ ! -L "$file" ] || fail 'proposal not found, or a symbolic link'
if [ "$action" = set ]; then
  case "$value" in approved|adopted|'adopted in part'|declined|superseded) ;; *) fail "unknown status '$value'" ;; esac
  [[ $source =~ [^[:space:]] && ! $source =~ [[:cntrl:]] ]] || fail 'give the source as one line'
  # What settled it: a link, a PR or issue number, a spec or ADR ID, or a commit ID.
  ref='(https?://[^[:space:]]+|(^|[^[:alnum:]])#[0-9]+|PR ?#?[0-9]+|SPEC-[0-9]+|ADR-[0-9]+|(^|[^[:alnum:]])[0-9a-f]{7,40}([^[:alnum:]]|$))'
  case "$value" in
    adopted|superseded)
      [[ $source =~ $ref ]] || fail "$value needs what settled it: a PR, commit, spec, ADR or link" ;;
    'adopted in part')
      [[ $source =~ $ref && $source =~ remaining:[[:space:]]*[^[:space:]] ]] || fail 'adopted in part needs what settled the part done and what remains: "PR #N; remaining: ..."' ;;
  esac
fi

# The proposal's status by its recognised first words: proposed, approved, adopted in part (open);
# adopted, declined, superseded (closed); anything else unknown.
base() {
  case "$1" in
    'adopted in part'|'adopted in part '*|'adopted in part('*|'adopted in part;'*|'adopted in part:'*) echo 'adopted in part' ;;
    proposed|'proposed '*|'proposed('*|'proposed;'*|'proposed:'*) echo proposed ;;
    approved|'approved '*|'approved('*|'approved;'*|'approved:'*) echo approved ;;
    adopted|'adopted '*|'adopted('*|'adopted;'*|'adopted:'*) echo adopted ;;
    declined|'declined '*|'declined('*|'declined;'*|'declined:'*) echo declined ;;
    superseded|'superseded '*|'superseded('*|'superseded;'*|'superseded:'*) echo superseded ;;
    *) echo unknown ;;
  esac
}

lock=$file.proposal-lock
mkdir "$lock" 2>/dev/null || fail 'proposal busy; check for a running writer before retrying'
trap 'rm -f "$lock/before" "$lock/after"; rmdir "$lock"' EXIT
trap 'exit 1' HUP INT TERM
cp "$file" "$lock/before"
cp -p "$file" "$lock/after"
end=$(awk 'NR == 1 { if ($0 != "---") exit } NR > 1 && $0 == "---" { print NR; exit }' "$lock/before")
[ -n "$end" ] || fail 'missing or unclosed front matter'
[ "$(head -n "$end" "$lock/before" | grep -c '^status:')" = 1 ] || fail 'expected exactly one status field'
old=$(head -n "$end" "$lock/before" | sed -n 's/^status:[[:space:]]*//p' | sed 's/[[:space:]]*$//')
date=$(head -n "$end" "$lock/before" | sed -n 's/^date:[[:space:]]*//p' | head -n 1)
history=$(tail -n "+$((end + 1))" "$lock/before" | grep -c '^## Status history[[:space:]]*$' || true)
[ "$history" -le 1 ] || fail 'duplicate status history'
now=$(date '+%Y-%m-%dT%H:%M:%S%z')
was=$(base "$old")
if [ "$action" = set ]; then
  case "$was" in
    adopted|declined|superseded) fail "proposal is closed ($old); stage a new proposal instead" ;;
    unknown) fail "unrecognised status '$old'; fix it by hand first" ;;
  esac
  [ "$value" != "$was" ] || [ "$value" = 'adopted in part' ] || fail "already $old"
  [ "$value" != approved ] || [ "$was" = proposed ] || fail 'only a proposed proposal can be approved'
  new=$value
else
  [ "$history" = 0 ] || fail 'already migrated'
  new=$old
fi

# New front matter, then the original body byte for byte, then the history lines.
{
  head -n "$end" "$lock/before" | awk -v new="$new" -v now="$now" -v date="$date" '
    NR == 1 { print; next }
    /^---$/ { if (!created) print "created: " (date != "" ? date : "unknown"); print "updated: " now; print; next }
    /^status:/ { print "status: " new; next }
    /^updated:/ { next }
    /^created:/ { created = 1 }
    { print }'
  tail -n "+$((end + 1))" "$lock/before"
  [ -z "$(tail -c 1 "$lock/before")" ] || printf '\n'
  if [ "$history" = 0 ]; then
    printf '\n## Status history\n\n- %s %s — status recorded before dated history\n' "$now" "$old"
  fi
  if [ "$action" = set ]; then printf -- '- %s %s — %s\n' "$now" "$value" "$source"; fi
} > "$lock/after"
[ ! -L "$file" ] && cmp -s "$file" "$lock/before" || fail 'proposal changed while updating; read it again'
mv "$lock/after" "$file"
echo "proposal.sh: $file is now $new"
