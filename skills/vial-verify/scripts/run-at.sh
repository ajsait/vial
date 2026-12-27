#!/usr/bin/env bash
# Run a command against another version of the code in a temporary copy. The working
# tree is never modified, and the run fails if it changes anyway.
#
# Usage: run-at.sh <revision|--worktree> [--with <path>]... [--replace <path> <file>]... [--patch <file>]... -- <command> [args...]
#
#   <revision>   start from that commit's files
#   --worktree   start from the current working tree (tracked and untracked, not ignored)
#   --with PATH  then copy PATH from the working tree over the copy (repeatable)
#   --replace PATH FILE  then put FILE in place of PATH inside the copy, e.g. a deliberately broken version (repeatable)
#   --patch F    then apply unified diff F (git-style a/ b/ paths) inside the copy (repeatable)
#
# Examples:
#   run-at.sh HEAD --with tests -- python3 -m unittest discover -s tests       # new tests vs old code
#   d=$(mktemp -d) && cp cart/checkout.py "$d/"   # then break "$d/checkout.py"
#   run-at.sh --worktree --replace cart/checkout.py "$d/checkout.py" -- python3 -m unittest discover -s tests
#
# Exit status: the command's, or 64 usage error, 65 unknown revision, 66 patch did not apply,
# 67 the working tree changed during the run, 70 internal error. The guard compares state
# before and after; a change fully undone within the run is not detectable.
set -u
unset CDPATH
usage() { echo "usage: run-at.sh <revision|--worktree> [--with <path>]... [--replace <path> <file>]... [--patch <file>]... -- <command> [args...]" >&2; exit 64; }
[ $# -ge 3 ] || usage
base=$1; shift
top=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "error: not a Git checkout" >&2; exit 64; }
prefix=$(git rev-parse --show-prefix)
here=$PWD

# Paths relative to the repository root, one per line. Names Git would have to quote
# (control characters, quotes, backslashes) are refused rather than silently skipped.
list_files() {
  git -C "$top" -c core.quotePath=false ls-files -co --exclude-standard | while IFS= read -r f; do
    case $f in \"*) echo "error: unsupported file name: $f" >&2; echo "!UNSUPPORTED"; return ;; esac
    printf '%s\n' "$f"
  done
}
files=$(set -o pipefail; list_files) || { echo "error: cannot list files" >&2; exit 70; }
case $files in *'!UNSUPPORTED'*) exit 70 ;; esac
# By folder: Git lists the files of a folder with its subfolders' files in between. No name has a tab (list_files).
files=$(set -o pipefail; LC_ALL=C awk '{ d = $0; if (!sub(/\/[^\/]*$/, "", d)) d = ""; print d "\t" $0 }' <<< "$files" | LC_ALL=C sort | cut -f 2-) || { echo "error: cannot list files" >&2; exit 70; }
fperr=$(mktemp "${TMPDIR:-/tmp}/vial-run-at-fp.XXXXXX") || exit 70
fingerprint() {
  git -C "$top" status --porcelain=v1 --untracked-files=all || echo status > "$fperr"
  git -C "$top" stash list || echo stash > "$fperr"
  # What is staged: a file can have a third version there, which neither its status nor the file on disk shows.
  { git -C "$top" ls-files --stage || echo 'what is staged' > "$fperr"; } | cksum
  # One cksum for many files: a program started for each file takes seconds in a large project.
  { while IFS= read -r f; do
    if [ -n "$f" ] && [ -f "$top/$f" ]; then printf '%s\0' "$top/$f"; fi
  done <<< "$files" || echo 'the list of files' > "$fperr"; } | xargs -0 cksum || echo 'a file could not be read' > "$fperr"
}
before=$(fingerprint)
[ ! -s "$fperr" ] || { echo "error: cannot fingerprint the working tree ($(cat "$fperr"))" >&2; rm -f "$fperr"; exit 70; }
# escapes <link-path-in-repo> <link-target>: true when the target leaves the repository.
escapes() {
  case $2 in /*) return 0 ;; esac
  depth=0 rest="$(dirname "$1")/$2"
  while [ -n "$rest" ]; do
    part=${rest%%/*}
    if [ "$part" = "$rest" ]; then rest=''; else rest=${rest#*/}; fi
    case $part in
      ''|.) ;;
      ..) depth=$((depth - 1)); [ "$depth" -ge 0 ] || return 0 ;;
      *) depth=$((depth + 1)) ;;
    esac
  done
  return 1
}
# A path given on the command line must stay inside the repository and reach its target in the
# copy without passing through a symbolic link.
inside() {
  case $1 in /*|..|../*|*/..|*/../*) echo "error: path must stay inside the repository: $1" >&2; exit 64 ;; esac
}
no_links() { # no_links <root> <relative-path>
  walk=$1 rest=$2
  while [ -n "$rest" ]; do
    part=${rest%%/*}
    if [ "$part" = "$rest" ]; then rest=''; else rest=${rest#*/}; fi
    walk=$walk/$part
    [ ! -L "$walk" ] || { echo "error: path passes through a symbolic link: $2" >&2; exit 64; }
  done
}

tmp=$(mktemp -d "${TMPDIR:-/tmp}/vial-run-at.XXXXXX") || exit 70
trap 'rm -rf "$tmp" "$fperr"' EXIT
trap 'exit 130' INT TERM
tmp_real=$(cd "$tmp" && pwd -P)
# Every symbolic link in the finished copy must resolve inside it.
links_escaping() {
  (cd "$tmp" && find . -type l) | while IFS= read -r l; do
    l=${l#./}; target=$(readlink "$tmp/$l")
    case $target in /*) echo "$l"; continue ;; esac
    # Lexical check first: a target such as `..` or `../..` names a directory, which the resolution below
    # (of the target's dirname) would otherwise not see.
    if escapes "$l" "$target"; then echo "$l"; continue; fi
    dir=$(cd "$tmp/$(dirname "$l")" && cd "$(dirname "$target")" 2>/dev/null && pwd -P) || { escapes "$l" "$target" && echo "$l"; continue; }
    case $dir/ in "$tmp_real"/*) ;; *) echo "$l" ;; esac
  done
}
# copy_listed <folder/ or "">: copies the listed files below it into the copy; prints what could not be copied. One mkdir
# for all folders and one cp for the files of each: programs started for every file take seconds in a large project.
copy_listed() {
  local f folder='' last='' take=() folders=() batch=()
  while IFS= read -r f; do
    case $f in "$1"*) ;; *) continue ;; esac
    if [ -z "$f" ] || { [ ! -e "$top/$f" ] && [ ! -L "$top/$f" ]; }; then continue; fi
    if [ "$f" = "$last" ]; then continue; fi   # Git lists a file in conflict once for each side
    last=$f
    # Submodules and nested repositories are not part of this repository's files.
    if [ -d "$top/$f" ] && [ ! -L "$top/$f" ]; then continue; fi
    # Symbolic links are copied only when they stay inside the repository.
    if [ -L "$top/$f" ] && escapes "$f" "$(readlink "$top/$f")"; then echo "$f (link points outside the repository)"; continue; fi
    case $f in */*) dir=/${f%/*} ;; *) dir='' ;; esac
    if [ "$dir" != "$folder" ]; then folder=$dir; folders+=("$tmp$dir"); fi
    take+=("$f")
  done <<< "$files" || { echo 'the list of files'; return 0; }
  [ "${#take[@]}" -gt 0 ] || return 0
  if [ "${#folders[@]}" -gt 0 ]; then printf '%s\0' "${folders[@]}" | xargs -0 mkdir -p || { echo 'its folders (the message is above)'; return 0; }; fi
  folder=''
  for f in "${take[@]}"; do
    case $f in */*) dir=/${f%/*} ;; *) dir='' ;; esac
    if [ "$dir" != "$folder" ] || [ "${#batch[@]}" -ge 500 ]; then copy_batch; folder=$dir; fi
    batch+=("$top/$f")
  done
  copy_batch
}
copy_batch() { # copies copy_listed's batch into its folder, and empties it
  [ "${#batch[@]}" -eq 0 ] || cp -P -p "${batch[@]}" "$tmp$folder/" || echo "files in ${folder:-the top folder} (the message is above)"
  batch=()
}
listed_below() { printf '%s\n' "$files" | while IFS= read -r f; do case $f in "$1"*) echo y; break ;; esac; done | grep -q y; }
if [ "$base" = "--worktree" ]; then
  failed=$(copy_listed "")
  [ -z "$failed" ] || { echo "error: could not copy: $failed" >&2; exit 70; }
else
  git -C "$top" rev-parse --verify --quiet "$base^{commit}" >/dev/null || { echo "error: unknown revision: $base" >&2; exit 65; }
  # Not git archive: it leaves out export-ignore files and rewrites export-subst ones. A private index, with no hooks run.
  # -f: on a Mac's usual disk, two names that differ only in case are one file; the later one stands, as in any checkout.
  index=$(mktemp -d "${TMPDIR:-/tmp}/vial-run-at-index.XXXXXX") && index=$(cd "$index" && pwd -P) || exit 70
  exported=0
  # With the copy as its working tree, Git reads that revision's own attributes, not the live checkout's.
  (cd "$tmp" && GIT_INDEX_FILE=$index/index && GIT_DIR=$(git -C "$top" rev-parse --absolute-git-dir) && GIT_WORK_TREE=$tmp_real &&
    export GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE && at() { git -c core.hooksPath=/dev/null -c core.sparseCheckout=false "$@"; } &&
    at read-tree "$base" && at checkout-index -q -f -a) || exported=$?
  rm -rf "$index"
  [ "$exported" -eq 0 ] || { echo "error: could not export $base" >&2; exit 70; }
fi

while [ $# -gt 0 ] && [ "$1" != "--" ]; do
  [ $# -ge 2 ] || usage
  case $1 in
    --with)
      inside "$2"; no_links "$tmp" "$prefix$2"
      src="$top/$prefix$2"
      [ -e "$src" ] || { echo "error: no such path in working tree: $2" >&2; exit 64; }
      path=$prefix$2 sub=''
      if [ -d "$src" ] && [ ! -L "$src" ]; then
        no_links "$top" "$path"   # else the copy would change another path than the one named
        sub=$(cd "$src" && pwd -P); path=${sub#"$top"}; path=${path#/} sub=$path/
        [ -n "$path" ] || { echo "error: --with takes a path below the root; use --worktree for the whole working tree" >&2; exit 64; }
      fi
      rm -rf "${tmp:?}/$path" && mkdir -p "$(dirname "$tmp/$path")" || { echo "error: could not replace $2 in the copy" >&2; exit 70; }
      # A folder comes as Git lists it, without ignored files; an ignored folder named itself comes whole.
      if [ -n "$sub" ] && { listed_below "$sub" || ! git -C "$top" check-ignore -q "$path"; }; then
        failed=$(copy_listed "$sub")
        [ -z "$failed" ] || { echo "error: could not copy: $failed" >&2; exit 70; }
        [ -e "$tmp/$path" ] || { echo "error: Git lists no files in $2 (all ignored, or a submodule or nested repository); name the ones the check needs" >&2; exit 64; }
        skipped=$(git -C "$top" ls-files --others --ignored --exclude-standard -- ":(literal)$path" | wc -l | tr -d ' ')
        [ "$skipped" -eq 0 ] || echo "run-at: left out $skipped ignored file$([ "$skipped" -eq 1 ] || echo s) in $2; name one with its own --with if the check needs it" >&2
      else cp -R "$src" "$tmp/$path" || { echo "error: could not copy $2" >&2; exit 70; }; fi ;;
    --replace)
      [ $# -ge 3 ] || usage
      case $3 in /*) file=$3 ;; *) file=$here/$3 ;; esac
      [ -f "$file" ] || { echo "error: no such file: $3" >&2; exit 64; }
      inside "$2"; no_links "$tmp" "$prefix$2"
      [ -e "$tmp/$prefix$2" ] || { echo "error: no such path in the copy: $2" >&2; exit 64; }
      cp "$file" "$tmp/$prefix$2" || { echo "error: could not replace $2" >&2; exit 70; }
      echo "run-at: replaced $2 with $3" >&2
      shift ;;
    --patch)
      case $2 in /*) patch=$2 ;; *) patch=$here/$2 ;; esac
      [ -f "$patch" ] || { echo "error: no such patch file: $2" >&2; exit 64; }
      (cd "$tmp" && GIT_CEILING_DIRECTORIES=$(dirname "$tmp") git apply "$patch") || { echo "error: patch did not apply: $2" >&2; exit 66; }
      echo "run-at: applied $2" >&2 ;;
    *) usage ;;
  esac
  shift 2
done
[ "${1:-}" = "--" ] && [ $# -ge 2 ] || usage
shift
echo "run-at: running in a temporary copy ($base)" >&2
outside=$(links_escaping)
[ -z "$outside" ] || { echo "error: links pointing outside the repository: $outside" >&2; exit 70; }
[ -d "$tmp/$prefix" ] || { echo "error: $prefix does not exist in the copy" >&2; exit 70; }
(cd "$tmp/$prefix" && "$@")
status=$?

after=$(fingerprint)
if [ -s "$fperr" ] || [ "$after" != "$before" ]; then
  echo "error: the working tree changed during the run; evidence from this run is invalid" >&2
  exit 67
fi
exit $status
