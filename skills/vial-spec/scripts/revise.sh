#!/usr/bin/env bash
# Replace an approved spec with its next revision, archiving the approved bytes first.
#   revise.sh draft SPEC_FILE
#     copies the spec as it is now into a new private folder and prints the copy's path. Edit that copy into
#     revision k+1 (same id); the folder also records which spec, revision and bytes the copy came from.
#   revise.sh apply SPEC_FILE DRAFT_FILE
#     archives revision k unchanged at specs/archive/<name>.r<k>.md, then replaces the spec with the edited copy,
#     refusing if the spec or the archive changed since the draft.
# Exit status: 0 done (or already done), 1 usage or refused input, 3 spec changed since the draft, 4 archive conflict,
# 5 busy, 6 uncertain (interrupted or unconfirmed: inspect both files; nothing is restored).
# Serializes uses of this script on one spec. A writer outside it can still race the final rename.
set -eu
unset CDPATH
fail() { printf 'revise.sh: %s\n' "$2" >&2; exit "$1"; }
usage='draft SPEC_FILE | apply SPEC_FILE DRAFT_FILE'

sha() {
  local h
  if command -v sha256sum >/dev/null 2>&1; then h=$(sha256sum < "$1")
  elif command -v shasum >/dev/null 2>&1; then h=$(shasum -a 256 < "$1")
  else h=$(openssl dgst -sha256 -r < "$1"); fi
  h=${h%% *}
  [[ $h =~ ^[0-9a-f]{64}$ ]] || fail 1 'no working sha256 tool (sha256sum, shasum or openssl)'
  printf '%s' "$h"
}
# A field of the front matter (the block between the first two --- lines), empty if absent or repeated.
field() {
  awk -v k="$1" '{ sub(/\r$/, "") } NR==1 { if ($0 != "---") exit; next } $0=="---" { done=1; exit }
    index($0, k ":")==1 { n++; v=substr($0, length(k) + 2); gsub(/^[ \t]+|[ \t]+$/, "", v) }
    END { if (done && n==1) print v }' "$2"
}
# Validate a spec path; sets file_id and real (the spec's physical path).
spec_path() {
  local dir name
  case "$1" in /*) file=$1 ;; *) file=./$1 ;; esac
  dir=${file%/*}; name=${file##*/}
  [[ $name =~ ^(SPEC-[0-9]+)(-.*)?\.md$ ]] || fail 1 'expected a specs/SPEC-<NNN>-<slug>.md file'
  file_id=${BASH_REMATCH[1]}
  [ "${dir##*/}" = specs ] && [ -d "$dir" ] && [ ! -L "$dir" ] || fail 1 'use the project'"'"'s real specs folder'
  [ -f "$file" ] && [ ! -L "$file" ] || fail 1 'spec not found, or a symbolic link'
  real=$(cd -P "$dir" && pwd -P)/$name
}

action=${1:-}
case "$action:$#" in draft:2|apply:3) ;; *) fail 1 "$usage" ;; esac

if [ "$action" = draft ]; then
  spec_path "$2"
  folder=$(umask 077; mktemp -d "${TMPDIR:-/tmp}/revise.XXXXXX")
  trap '[ -f "$folder/.revise" ] || rm -rf "$folder"' EXIT
  copy=$folder/${real##*/}
  cp "$file" "$copy"
  # Validate and hash the copy itself: one snapshot for the checks, the record and the edit.
  revision=$(field revision "$copy"); status=$(field status "$copy")
  case "$revision" in ''|*[!0-9]*) fail 1 'missing or invalid revision' ;; esac
  [ "$(field id "$copy")" = "$file_id" ] || fail 1 "the spec's id does not match its file name"
  case "$status" in approved|implemented) ;; *) fail 1 "status is '$status': edit a draft spec directly; only approved or implemented specs keep archived revisions" ;; esac
  digest=$(sha "$copy")
  printf '%s\n%s\n%s\n' "$real" "$revision" "$digest" > "$folder/.revise.tmp"
  mv "$folder/.revise.tmp" "$folder/.revise"
  echo "revise.sh: revision $revision copied to $copy"
  printf 'Edit that file into revision %s, then run: revise.sh apply %q %q\n' "$((revision + 1))" "$2" "$copy"
  exit 0
fi

proposed=$3
meta=$(dirname "$proposed")/.revise
[ -f "$proposed" ] && [ ! -L "$proposed" ] && [ -f "$meta" ] && [ ! -L "$meta" ] || fail 1 'not a draft made by revise.sh draft'
# Exactly three complete lines: the spec's real path, its revision and the sha256 of the drafted bytes.
[ "$(wc -l < "$meta" | tr -d ' ')" = 3 ] && [ -z "$(tail -c 1 "$meta" | tr -d '\n')" ] || fail 1 'damaged draft record'
{ IFS= read -r recorded; IFS= read -r want; IFS= read -r read_sha; } < "$meta" || fail 1 'damaged draft record'
case "$want" in ''|*[!0-9]*) fail 1 'damaged draft record' ;; esac
[[ $read_sha =~ ^[0-9a-f]{64}$ ]] || fail 1 'damaged draft record'
[ "${recorded##*/}" = "${proposed##*/}" ] || fail 1 'the draft file was renamed; run draft again'
spec_path "$2"
[ "$real" = "$recorded" ] || fail 1 'this draft was made from another spec, or the spec moved since the draft: nothing written'
specs=${file%/*}
archive_dir=$specs/archive
name=${file##*/}
archive=$archive_dir/${name%.md}.r$want.md
tmp=$archive_dir/.${archive##*/}.$$.tmp

lock=$file.revise-lock
(umask 077; mkdir "$lock") 2>/dev/null || fail 5 "spec busy: if no revision is running, inspect and remove $lock"
trap 'rm -f "$lock/live" "$lock/new" "$lock/copy" "$tmp"; rmdir "$lock"' EXIT
trap 'exit 6' HUP INT TERM
cp "$proposed" "$lock/new"
cp -p "$file" "$lock/live"
id=$(field id "$lock/live"); revision=$(field revision "$lock/live"); status=$(field status "$lock/live")
[ "$(field id "$lock/new")" = "$file_id" ] || fail 1 "the edited draft's id is not $file_id"
[ "$(field revision "$lock/new")" = "$((want + 1))" ] || fail 1 "the edited draft must be revision $((want + 1))"
case "$(field status "$lock/new")" in
  approved|draft) ;;
  implemented) fail 1 "revision $((want + 1)) still says implemented, but its changes are not built yet: set its status to approved and update approved-on (nothing written)" ;;
  *) fail 1 'the edited draft needs exactly one status: approved (or draft)' ;;
esac
new_sha=$(sha "$lock/new")
live_sha=$(sha "$lock/live")
[ ! -L "$archive_dir" ] || fail 1 'use a real specs/archive folder'

# Retrying a completed revision changes nothing.
if [ "$live_sha" = "$new_sha" ] && [ -f "$archive" ] && [ ! -L "$archive" ] && [ "$(sha "$archive")" = "$read_sha" ]; then
  echo "revise.sh: already done: $file is revision $((want + 1)); revision $want is archived at $archive"
  exit 0
fi
if [ "$live_sha" != "$read_sha" ]; then
  [ ! -e "$archive" ] || fail 3 "revision $want is already archived and the spec differs from the draft's source: check whether your change is already in the spec, and report it rather than redo it (nothing written)"
  fail 3 'the spec changed since the draft: run draft again and redo your change in the new copy (nothing written)'
fi
[ "$id" = "$file_id" ] || fail 1 "the spec's id does not match its file name"
[ "$revision" = "$want" ] || fail 1 "the spec is revision $revision, not $want"
case "$status" in approved|implemented) ;; *) fail 1 "status is '$status': only approved or implemented specs keep archived revisions" ;; esac
[ "$new_sha" != "$live_sha" ] || fail 1 'the draft is unchanged: edit it into the next revision first'

# Publish the archive without overwriting one: a hard link fails if the name exists.
[ -d "$archive_dir" ] || mkdir "$archive_dir" || fail 1 'cannot create specs/archive'
if [ -e "$archive" ] || [ -L "$archive" ]; then
  [ -f "$archive" ] && [ ! -L "$archive" ] && [ "$(sha "$archive")" = "$read_sha" ] \
    || fail 4 "$archive already exists with different content: inspect it (nothing written)"
else
  rm -f "$tmp"
  cp -p "$lock/live" "$tmp" && [ "$(sha "$tmp")" = "$read_sha" ] || { rm -f "$tmp"; fail 4 'could not copy the approved revision (nothing replaced)'; }
  if ! ln "$tmp" "$archive" 2>/dev/null; then
    rm -f "$tmp"
    [ -e "$archive" ] && fail 4 "$archive appeared while archiving: inspect it (spec not replaced)"
    fail 4 "could not publish $archive (does this filesystem allow hard links?): spec not replaced"
  fi
  rm -f "$tmp"
fi
[ "$(sha "$archive")" = "$read_sha" ] || fail 6 "$archive does not hold the approved revision after archiving: inspect it (spec not replaced)"

# Prepare the replacement first, then recheck the live spec immediately before replacing it; keep any edit made meanwhile.
cp -p "$lock/live" "$lock/copy"
cat "$lock/new" > "$lock/copy"
[ -f "$archive" ] && [ ! -L "$archive" ] && [ ! -L "$archive_dir" ] && [ "$(sha "$archive")" = "$read_sha" ] || { rm -f "$lock/copy"; fail 6 "$archive no longer holds the approved revision: inspect it (spec not replaced)"; }
[ ! -L "$file" ] && cmp -s "$file" "$lock/live" \
  || { rm -f "$lock/copy"; fail 3 "the spec changed while archiving: revision $want is archived and the spec was not replaced; report it rather than redo your change"; }
mv "$lock/copy" "$file"
[ "$(sha "$file")" = "$new_sha" ] && [ "$(sha "$archive")" = "$read_sha" ] \
  || fail 6 "could not confirm the result: inspect $file and $archive (nothing restored)"
echo "revise.sh: $file is now revision $((want + 1)); revision $want is archived unchanged at $archive"
