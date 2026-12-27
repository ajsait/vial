#!/usr/bin/env bash
# Commit and push with a best-effort secret scan. Git does the work, with the project's own hooks; Gitleaks, if it is
# installed, scans once before each write, with the project's own settings. A finding stops the write. A scan that cannot
# run does not, unless --require-scan is given: the script says so. Bash 3.2; run it in the checkout.
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: scan-write.sh commit BRANCH MESSAGE -- FILE...
       scan-write.sh push [--require-scan] [--first | --replace REMOTE_SHA] BRANCH FULL_SHA ORIGIN_URL BASE
       scan-write.sh commit-push [--require-scan] BRANCH MESSAGE ORIGIN_URL BASE -- FILE...
       scan-write.sh check-range [--require-scan] BRANCH FULL_SHA ORIGIN_URL
FILE...      exactly the files to commit; anything else staged stops it. Only a merge commit goes without
--first      the first push to an empty repository: its base branch, which is checked out (after the user's yes)
--replace    replace the commits on your own task branch, only if the remote is still at REMOTE_SHA (after the user's yes)
--require-scan  the project or its host requires a secret scan: one that cannot run stops the push
check-range  before a direct push the user asked for: scans what would go to the default branch, writes nothing
EOF
  exit 2
}
stop() { printf 'Stopped: %s\n' "$1" >&2; exit 1; }

mode=${1-} old='' first='' base='' files=() hooked='' must_scan='' to_vault=''
[ "$#" -gt 0 ] && shift
while :; do
  case $mode:${1-} in
    push:--first) [ -z "$old" ] || usage; first=1; shift ;;
    push:--replace) [ -z "$first" ] || usage; old=${2-}; [[ $old =~ ^[0-9a-f]{40,64}$ ]] || usage; shift 2 ;;
    commit:--require-scan) usage ;;
    *:--require-scan) must_scan='the project requires a secret scan before publishing, and it did not run'; shift ;;
    *) break ;;
  esac
done
case $mode in commit) n=2 ;; push|commit-push) n=4 ;; check-range) n=3 ;; *) usage ;; esac
[ "$#" -ge "$n" ] || usage
args=("${@:1:$n}")
shift "$n"
if [ "$#" -gt 0 ]; then
  [[ $mode = commit* ]] && [ "$1" = -- ] && [ "$#" -gt 1 ] || usage
  shift; files=("$@")
fi
branch=${args[0]}
top=$(git rev-parse --show-toplevel) || stop 'not in a Git checkout'
# The project's own check before a push, its ignored tools and Gitleaks' settings are those of the files here, so they must be
# this branch's. A copy made for the push would lack what Git ignores.
checked_out() { [ "$(git symbolic-ref -q HEAD)" = "refs/heads/$branch" ]; }
if ! checked_out; then
  [ "$mode$first" = push ] && git rev-parse -q --verify "refs/heads/$branch" > /dev/null || stop "the checked-out branch is not $branch"
  at=$(git worktree list --porcelain | awk -v ref="branch refs/heads/$branch" '/^worktree / { at = substr($0, 10) } $0 == ref { print at }')
  [ -z "$at" ] || [ ! -d "$at" ] || stop "$branch is checked out in $at. Nothing was pushed: push it from there"
  at=$(printf '%q' "$top-${branch//\//-}")
  stop "the checked-out branch is not $branch. Nothing was pushed: push from a checkout of it. If work here is not finished, use a second folder: git worktree add $at $branch, set it up as the project asks (its hooks and tools), push from there, then git worktree remove $at"
fi
merging=''
if git rev-parse -q --verify MERGE_HEAD > /dev/null; then merging=1; fi
[[ $mode != commit* ]] || [ "${#files[@]}" -gt 0 ] || [ -n "$merging" ] || stop 'name the files to commit after --'

# --- The scan. scan WHAT...: 'staged', or the arguments of git log for the commits to push.
template='{{range .}}{{.File}}{{"\t"}}line {{.StartLine}}, rule {{.RuleID}}{{if .Commit}}, commit {{printf "%.7s" .Commit}}{{end}}{{"\n"}}{{end}}'
scan() {
  local what doing found rc=0 log file rest kept='' binary
  unscanned=''
  if [ "$1" = staged ]; then what=--staged doing=committed; else what="--log-opts=$*" doing=pushed; fi
  if ! command -v gitleaks > /dev/null; then
    not_scanned 'Gitleaks is not installed'
  else
    # Exit 3 is a finding. The report goes to the output, the log to a file.
    log=$(mktemp) || stop 'cannot create a temporary file'
    found=$(cd "$top" && gitleaks git "$what" --redact --no-banner --no-color --exit-code 3 --report-path - \
      --report-format template --report-template <(printf '%s' "$template") 2> "$log" < /dev/null) || rc=$?
    # The error itself, wherever it stands, before any other remark.
    rest=$(LC_ALL=C sed $'s/\033\\[[0-9;]*m//g' "$log" | LC_ALL=C awk '!bad && / (ERR|FTL) / { bad = $0 } !odd && /panic|unknown/ { odd = $0 } END { print bad ? bad : odd }')
    rest=${rest:-exit code $rc}
    rm -f "$log"
    if [ "$rc" = 3 ]; then
      while IFS=$'\t' read -r file rest; do
        # In a merge, a file that is the same as on the branch being merged is not this change's.
        if [ -n "$merging" ] && [ "$1" = staged ] && git -C "$top" diff --cached --quiet MERGE_HEAD -- ":(literal)$file"; then continue; fi
        kept="$kept  $file, $rest"$'\n'
      done <<< "$found"
      [ -z "$kept" ] || stop "Gitleaks found possible secrets, so nothing was $doing. Ask the user about each one:"$'\n'"${kept%$'\n'}"
    elif [ "$rc" != 0 ] || [[ $rest = *' ERR '* || $rest = *' FTL '* ]]; then
      not_scanned "Gitleaks could not run (${rest})"
    fi
  fi
  # What a merge brings in is not named: it is not this change's.
  if [ "$1" != staged ]; then binary=$(git -C "$top" log --format= --numstat --no-renames "$@")
  elif [ -z "$merging" ]; then binary=$(git -C "$top" diff --cached --numstat --no-renames)
  else binary=''; fi
  binary=$(awk -F '\t' '$1 == "-" && !seen[$3]++ { print "  " $3 }' <<< "$binary")
  [ -n "$binary" ] || return 0
  result="${result/#Clean/Clean text, unscanned binary files in}"
  printf 'Binary files, not scanned (say so in your reply and the pull request):\n%s\n' "$binary" >&2
}
result='Clean range' unscanned=''
need_scan() { [ -z "$must_scan" ] || [ -z "$unscanned" ] || stop "$must_scan. Nothing was pushed"; }
not_scanned() { unscanned=1 result='Unscanned range'; printf 'Not scanned for secrets: %s. Say so in your reply and the pull request.\n' "$1" >&2; }

# --- The commit: plain git commit, of the named files only.
commit() {
  local file others tree now
  tree=$(git write-tree) || stop 'cannot read what is staged'   # before the checks, so that nothing staged later slips by
  if [ "${#files[@]}" -gt 0 ]; then
    # Usually one staged file for each name. Only otherwise look at each name by itself, which is slow for many.
    if [ "$(git --literal-pathspecs diff --cached --name-only --no-renames -- "${files[@]}" | wc -l)" -ne "${#files[@]}" ]; then
      for file in "${files[@]}"; do ! git diff --cached --quiet -- ":(literal)$file" || stop "$file has nothing staged"; done
    fi
    others=$(git diff --cached --name-only --no-renames -- :/ "${files[@]/#/:(exclude,literal)}")
    [ -z "$others" ] || stop "other files are staged too (another session's?):"$'\n'"$others"
  fi
  scan staged
  now=$(git write-tree) || stop 'cannot read what is staged'
  [ "$now" = "$tree" ] || stop "something was staged while the checks ran (another session?), so nothing was committed:"$'\n'"$(git diff-tree -r --name-only --no-renames "$tree" "$now")"
  git commit -q -m "$1" >&2 || stop 'git commit failed; its message is above'
  [ "$tree" = "$(git rev-parse 'HEAD^{tree}')" ] || hooked="the project's hooks changed the commit, so it is not what was staged: verify it"
}

# --- The push.
# Is this the Agent Vault that vial-setup recorded, or another worktree of it?
shared() { (cd "$1" && cd "$(git rev-parse --git-common-dir)" && pwd -P) 2> /dev/null; }
in_vault() {
  vault=''
  if [ -f "${XDG_CONFIG_HOME:-$HOME/.config}/vial/agent-vault" ]; then vault=$(sed -n 1p "${XDG_CONFIG_HOME:-$HOME/.config}/vial/agent-vault"); fi
  vault=${vault:-$HOME/Documents/AgentVault}
  [ "$top" -ef "$vault" ] || { [ "$(git -C "$vault" rev-parse --show-toplevel 2> /dev/null)" -ef "$vault" ] && [ "$(shared "$vault")" = "$(shared "$top")" ]; }
}
# It may be pushed to its default branch, if the user's own lines there say so.
vault_allowed() {
  local prefs=$vault/user/preferences.md line
  [ -n "$to_vault" ] && line=$(grep -E '^- Agent Vault: push (the )?Agent Vault' "$prefs") && ! grep -qi '^- Agent Vault: do not push' "$prefs" || return 1
  # The 1.0.0 guide put a private backup beside an existing origin, so origin may be somewhere others can read.
  [ "$(git remote)" = origin ] || stop 'the Agent Vault has several remotes, so Vial cannot tell which one is its private backup. Nothing was pushed: ask the user to keep only that one, called origin'
  # Setup's line before 1.1.0 has this condition, and the user agreed to it.
  [[ $line != *'only after a passing secret scan'* ]] || must_scan="the user's line allows pushing the Agent Vault only after a passing secret scan"
}
# owner/name of a repository on github.com, or nothing for any other address.
on_github() { sed -nE 's#^(git@github\.com:|ssh://git@github\.com/|https://([^/@]*@)?github\.com/)([^/]+/[^/]+)$#\3#p' <<< "$url" | sed 's/\.git$//'; }
# The notes go only where GitHub says that others cannot read them, or into a plain folder.
vault_private() {
  local seen name
  name=$(on_github)   # empty for another host, so name and address together are then the address alone
  case $name$url in
    /*|file://*) ;;
    "$url") stop "the Agent Vault's remote is not on GitHub, so Vial cannot tell whether it is private. Nothing was pushed; the notes are committed on this computer. The user can push them" ;;
    *)
      seen=$(gh api --hostname github.com "repos/$name" --jq .visibility 2> /dev/null) || seen=''
      case $seen in
        private) ;;
        '') stop "GitHub did not say whether the Agent Vault's repository is private (offline, or gh is not signed in). Nothing was pushed; the notes are committed on this computer. Tell the user" ;;
        *) stop "the Agent Vault's repository on GitHub is $seen, not private. Nothing was pushed; the notes are committed on this computer. Tell the user, who can make it private there" ;;
      esac ;;
  esac
}
# Asks the remote; sets default (its default branch) and tip (the commit of our branch there, or nothing).
ask_remote() {
  local refs
  [ "$(git remote get-url --push --all origin)" = "$url" ] || stop "origin does not push to $url"
  refs=$(git ls-remote --symref "$url" HEAD "refs/heads/$branch") || stop 'cannot reach the remote'
  default=$(awk '$1 == "ref:" { sub("refs/heads/", "", $2); print $2 }' <<< "$refs")
  tip=$(awk -v ref="refs/heads/$branch" 'NF == 2 && $2 == ref { print $1 }' <<< "$refs")
}
check_target() {
  local refs name
  if in_vault; then to_vault=1; fi
  ask_remote
  if [ -z "$default" ]; then
    refs=$(git ls-remote "$url") || stop 'cannot reach the remote'
    [ -z "$refs" ] || stop "the remote's default branch is not known"
    [ -z "$to_vault" ] || stop "the Agent Vault's repository on the host is still empty, and agents do not make its first push. Tell the user: if it is private, git -C $(printf '%q' "$vault") push -u origin HEAD"
    [ -n "$first" ] || stop "the remote repository is empty, and the first branch pushed becomes its default. Ask the user; after a yes, and only in an onboarded project, push the base branch, $base, with --first"
    [ "$branch" = "$base" ] || stop "the first push is the base branch, $base: check it out"
    return 0
  fi
  [ -z "$first" ] || stop 'the remote repository is not empty, so --first does not apply'
  # The Agent Vault has one push only, so that no other route needs the same checks.
  [ -z "$to_vault" ] || [ "$branch" = "$default" ] || stop "of the Agent Vault only the default branch, $default, may be pushed. Nothing was pushed"
  if [ -n "$to_vault" ]; then
    [ -z "$old" ] || stop "commits of the Agent Vault that were pushed are never replaced. Nothing was pushed"
    vault_allowed || stop "the user's Agent Vault lines do not let agents push it. Nothing was pushed: the user can push it, or turn automatic pushes on with the vial-setup skill"
  elif [ "$branch" = "$default" ]; then stop "$branch is the default branch: open a pull request instead"; fi
  [ -n "$old" ] || return 0
  [ "$tip" = "$old" ] || stop "$branch on the remote is at ${tip:-no commit}, not $old: look at what changed and ask the user again"
  name=$(on_github)   # empty for another host, so name and address together are then the address alone
  case $name$url in
    /*|file://*) ;;   # a plain folder has no protection
    "$url") stop "cannot tell whether $branch is protected on this host" ;;
    *) [ "$(gh api --hostname github.com "repos/$name/branches/$branch" --jq .protected 2> /dev/null)" = false ] ||
        stop "$branch is protected, or GitHub did not say that it is not" ;;
  esac
}
push() {
  local lease=() to=origin with=()
  [ "$branch" != "$base" ] || [ "$branch" = "$default" ] || [ -n "$first" ] || stop "$branch is the pull request's base"
  [ -z "$old" ] || lease=("--force-with-lease=refs/heads/$branch:$old")
  if [ -n "$first" ]; then
    lease=("--force-with-lease=refs/heads/$branch:")   # only while the branch is not there
    scan "$1"   # all of it: what is known of origin may be from another repository
  else scan "$1" --not --remotes=origin; fi
  need_scan
  # All again, now that the scan is over: another session may have been at work. (The Agent Vault goes to the address itself.)
  [ -n "$to_vault" ] || [ "$(git remote get-url --push --all origin)" = "$url" ] || stop "origin does not push to $url any more (another session?). Nothing was pushed"
  [ "$(git rev-parse -q --verify "refs/heads/$branch")" = "$1" ] || stop "$1 is not at the tip of $branch (another session?). Nothing was pushed"
  checked_out || stop "$branch is not checked out any more (another session?). Nothing was pushed"
  if [ -n "$to_vault" ]; then
    vault_private
    # To the address that was just checked, even if origin has been changed since.
    to=vault with=(-c "remote.vault.url=$url" -c "remote.vault.pushurl=$url" -c 'remote.vault.fetch=+refs/heads/*:refs/remotes/origin/*')
    [ "$(git ls-remote --get-url "$url")" = "$url" ] || stop "Git's settings on this computer send $url somewhere else. Nothing was pushed"
  fi
  git ${with[@]+"${with[@]}"} push -q --no-follow-tags ${lease[@]+"${lease[@]}"} "$to" "$1:refs/heads/$branch" >&2 || stop 'git push failed; its message is above. Do not force it'
  ask_remote
  if [ "$tip" != "$1" ]; then
    git fetch -q "$url" "refs/heads/$branch" && git merge-base --is-ancestor "$1" "$tip" 2> /dev/null ||
      stop "pushed, but the remote does not show $1 on $branch: check it before you report"
    printf 'Note: someone has pushed on top since; %s is now at %s.\n' "$branch" "$tip" >&2
  fi
  # So that plain git pull and git push work there. The Agent Vault, and a branch being replaced, keep what they have.
  if [ -n "$first" ] || [ "$branch" != "$default" ] && { [ -z "$old" ] || ! git rev-parse -q --verify '@{upstream}' > /dev/null 2>&1; }; then
    git branch -q --set-upstream-to="origin/$branch" 2> /dev/null || :
  fi
  printf 'Pushed %s to origin/%s\n' "$1" "$branch"
}
at_head() { [ "$(git rev-parse HEAD)" = "$1" ] || stop "$branch is not at $1"; }

case $mode in
  commit)
    commit "${args[1]}"
    [ -z "$hooked" ] || printf 'Note: %s.\n' "$hooked" >&2
    git rev-parse HEAD ;;
  push)
    url=${args[2]} base=${args[3]}
    at_head "${args[1]}"
    check_target
    push "${args[1]}" ;;
  commit-push)
    url=${args[2]} base=${args[3]}
    check_target
    commit "${args[1]}"
    merging=''
    sha=$(git rev-parse HEAD)
    printf 'Committed %s\n' "$sha"
    [ -z "$hooked" ] || stop "$hooked, then use push. Nothing was pushed"
    push "$sha" ;;
  check-range)
    url=${args[2]}
    ! in_vault || stop 'the Agent Vault is not pushed directly: use push, which checks that its repository is private'
    at_head "${args[1]}"
    ask_remote
    [ "$branch" = "$default" ] || stop "$branch is not the default branch"
    git merge-base --is-ancestor "$tip" "${args[1]}" 2> /dev/null || stop 'the remote has commits that are not here: fetch and merge them first'
    scan "$tip..${args[1]}"
    need_scan
    [ "$(git remote get-url --push --all origin)" = "$url" ] || stop "origin does not push to $url any more (another session?)"
    printf '%s %s..%s. No write or authorisation.\n' "$result" "$tip" "${args[1]}" ;;
esac
