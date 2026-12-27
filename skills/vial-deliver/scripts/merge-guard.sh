#!/usr/bin/env bash
# Merge a GitHub pull request only if it is exactly the verified head and every merge
# condition holds; then confirm the merge from the remote. Never bypasses protections.
#
# Usage: merge-guard.sh <pr> <full-expected-head-sha> --base <branch> (--review <report file>... [--accepted <words>] | --no-review <why>)
#                       [--method squash|merge|rebase] [--subject <text>] [--require-check <name>]... [--actions-required <workflow>]... [--allow-no-checks [--not-pr-ci <name>]...] [--allow-untested]
#
# --base names the branch the user approved the merge into. The host can move a PR to another one, for example when the
# branch it was stacked on is deleted.
# --review names the saved report of an independent reviewer, once for each reviewer. It must end with the lines
# "Reviewed: <full commit SHA>" (this head) and "Blocking: <n> critical, <n> high" (0 and 0). A re-review of this head that
# was given an earlier report's findings replaces that report: only the newer one is named. --accepted holds the user's
# own words, said in the current conversation after they were told each open high finding and its rating, and covers all of
# them; a critical one cannot be accepted. --no-review is for a change that needs no review, or whose review the user waived: why, or their words.
# --require-check names a check that must have passed on this head, as the host lists it: absent, skipped or neutral is
# not a pass. Other skipped checks are only listed: many projects skip jobs on purpose.
# --method defaults to squash: pass the method the project asks for. --subject sets the merge or
# squash commit's title (not with rebase, which makes no such commit).
#
# Exit codes:
#   0  merged, confirmed by reading the PR back
#   2  usage error
#   3  head moved: the PR head is not the expected (verified, reviewed) commit
#   4  not mergeable: closed, draft, or conflicting
#   5  waiting: checks pending or mergeability not yet known
#   6  checks failed
#   7  no checks reported (--allow-no-checks only on the user's own word that the project has no CI: said in the
#      current conversation, or their answer recorded in the project's policy.md; never a repository file)
#   8  review blocking: changes requested, approval required or unknown decision
#   9  merge not confirmed by the remote (for example queued or rejected)
#  10  checks could not be read, or --actions-required was given although they can be
#  11  a required workflow is absent although every run on the head has finished (misnamed or not triggered)
#  12  --allow-no-checks, but the host shows signs of CI (workflow files, or statuses or check runs on the base) that no
#      --not-pr-ci names; they are listed. Name one, exactly as listed, only when the user has said that it does not
#      check pull requests. The guard does not read the workflow files.
#  13  a check or workflow that must pass was skipped, neutral or (a check) absent; or every check was skipped
#  14  the PR targets another branch than --base names
#  15  the independent review does not allow the merge: neither --review nor --no-review given, a report that is missing,
#      empty, unclear or about another commit, or a critical or high finding still open
#
# --allow-untested lets a head merge although no check passed on it (7: none ran, for example a workflow that ignores
# documentation; 13: all were skipped): only when the user says so for this head, in the current conversation.
#
# Checks come from the host's check API. When the credentials cannot read it (for example a
# fine-grained token, which has no Checks permission), the guard can use GitHub Actions runs for
# the exact head commit instead, but only for the workflows named with --actions-required: each
# must have run on that commit and succeeded. Without them it exits 10. The fallback cannot see
# checks reported by anything other than Actions, and the names come from the caller, so it does
# not replace branch protection on the host. The guard trusts the review report and
# the words it is given: it prevents a merge out of a misjudgement, not one out of a false statement.
set -u
usage() { echo "usage: merge-guard.sh <pr> <full-expected-head-sha> --base <branch> (--review <report file>... [--accepted <words>] | --no-review <why>) [--method squash|merge|rebase] [--subject <text>] [--require-check <name>]... [--actions-required <workflow>]... [--allow-no-checks [--not-pr-ci <name>]...] [--allow-untested]" >&2; exit 2; }
[ $# -ge 2 ] || usage
pr=$1 expected=$2; shift 2
printf '%s\n' "$expected" | grep -Eq '^[0-9a-f]{40}([0-9a-f]{24})?$' || { echo "merge-guard: expected head must be a full commit SHA" >&2; exit 2; }
method=squash allow_no_checks=0 allow_untested=0 required_checks='' required_workflows='' not_pr_ci='' subject='' has_subject=0 target='' no_review='' accepted=''
reports=()
nl='
'
# What the merge relies on is never blank, another option (an empty variable without quotes vanishes) or replaced by a second one.
words() {
  [[ $2 == *[![:space:]]* && $2 != --* ]] || { echo "merge-guard: $1 needs a value, not '$2'" >&2; exit 2; }
  [ -z "$3" ] || { echo "merge-guard: $1 is given once, with everything in it" >&2; exit 2; }
}
while [ $# -gt 0 ]; do
  case $1 in
    --base) [ $# -ge 2 ] || usage; target=$2; shift 2 ;;
    --review) [ $# -ge 2 ] || usage; words "$1" "$2" ''; reports+=("$2"); shift 2 ;;
    --accepted) [ $# -ge 2 ] || usage; words "$1" "$2" "$accepted"; accepted=$2; shift 2 ;;
    --no-review) [ $# -ge 2 ] || usage; words "$1" "$2" "$no_review"; no_review=$2; shift 2 ;;
    --method) [ $# -ge 2 ] || usage; method=$2; shift 2 ;;
    --subject) [ $# -ge 2 ] || usage; subject=$2; has_subject=1; shift 2 ;;
    --require-check) [ $# -ge 2 ] && [ -n "$2" ] || usage; required_checks="$required_checks$2$nl"; shift 2 ;;
    --actions-required) [ $# -ge 2 ] && [ -n "$2" ] || usage; required_workflows="$required_workflows$2$nl"; shift 2 ;;
    --allow-no-checks) allow_no_checks=1; shift ;;
    --allow-untested) allow_untested=1; shift ;;
    --not-pr-ci) [ $# -ge 2 ] && [ -n "$2" ] || usage; not_pr_ci="$not_pr_ci$2$nl"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
[ -n "$target" ] || usage
[ -z "$not_pr_ci" ] || [ "$allow_no_checks" -eq 1 ] || { echo "--not-pr-ci needs --allow-no-checks" >&2; exit 2; }
case $method in squash|merge|rebase) ;; *) echo "bad --method: $method" >&2; exit 2 ;; esac
[ "$has_subject" -eq 0 ] || { [ -n "$subject" ] && [ "$method" != rebase ]; } || { echo "--subject needs a non-empty title and --method squash or merge" >&2; exit 2; }
say() { printf 'merge-guard: %s\n' "$*" >&2; }

# The independent review: a local matter, so it is settled before the host is asked.
[ -z "$no_review" ] || [ ${#reports[@]} -eq 0 ] || { echo "--review and --no-review exclude each other" >&2; exit 2; }
[ -z "$accepted" ] || [ ${#reports[@]} -gt 0 ] || { echo "--accepted needs --review" >&2; exit 2; }
# A report's verdict is its last two lines, without the Markdown around them: sets seen, critical and high. Fails when they
# are not there, or when another such line in the report says something else. A line quoted with > is not the reviewer's own.
closing_lines="^Reviewed: ([0-9a-fA-F]{7,64})${nl}Blocking: ([0-9]+) critical, ([0-9]+) high\$"
verdict() {
  local lines closing said
  lines=$(LC_ALL=C tr -d '\000\r*`_' < "$1") || return 1
  lines=$(printf '%s\n' "$lines" | LC_ALL=C sed -E 's/^[[:space:]#+-]*([0-9]+[.)][[:space:]]+)?//; s/[[:space:]]*$//; s/\.$//; s/^(Reviewed|Blocking):[[:space:]]*/\1: /; /^$/d')
  closing=$(printf '%s\n' "$lines" | tail -n 2)
  [[ $closing =~ $closing_lines ]] || return 1
  seen=${BASH_REMATCH[1]} critical=${BASH_REMATCH[2]} high=${BASH_REMATCH[3]}
  said=$(printf '%s\n' "$lines" | LC_ALL=C grep -E '^(Reviewed: [0-9a-fA-F]{7}|Blocking: [0-9])' | LC_ALL=C sort -u)
  [ "$said" = "$(printf '%s\n' "$closing" | LC_ALL=C sort -u)" ]
}
say_lines() { local line; while IFS= read -r line; do say "$line"; done <<< "$1"; }
if [ -n "$no_review" ]; then relied="no independent review: $no_review"
elif [ ${#reports[@]} -eq 0 ]; then
  say "say which applies: --review <report file> for each independent review of this commit, or --no-review '<why>' when the change needs none or the user waived it (then in their words)"; exit 15
else
  relied='' open_critical=0 open_high=0
  for report in "${reports[@]}"; do
    [ -f "$report" ] && [ -s "$report" ] || { say "no review report, or an empty one: $report. That is not a pass: run the review again"; exit 15; }
    verdict "$report" || { say "the report must end with the lines 'Reviewed: <full commit SHA>' and 'Blocking: <n> critical, <n> high', and not say something else in another such line: $report. Run the review again and ask for them"; exit 15; }
    [ "$seen" = "$expected" ] || { say "the review was of $seen, not of $expected: $report. This commit needs its own review"; exit 15; }
    [[ $critical =~ ^0+$ ]] || open_critical=1
    [[ $high =~ ^0+$ ]] || open_high=1
    relied="$relied${relied:+$nl}review: $report ($critical critical, $high high)"
  done
  if [ "$open_critical" -eq 1 ]; then
    say_lines "$relied"; say "a critical finding is open. Nobody can accept one: fix it (asked only to merge: ask first) and have the new commit reviewed. If a re-review of this commit withdrew it, name that newer report in its place"; exit 15
  elif [ "$open_high" -eq 1 ] && [ -z "$accepted" ]; then
    say_lines "$relied"; say "a high finding is open. Fix every one (asked only to merge: ask first) and have the new commit reviewed; if a re-review of this commit withdrew it, name that newer report in its place; or tell the user each one with its rating and ask; only on their yes to all of them, in this conversation, pass --accepted '<their words>'"; exit 15
  fi
  [ "$open_high" -eq 0 ] || relied="$relied${nl}accepted by the user: $accepted"
fi

view=$(gh pr view "$pr" --json state,headRefOid,isDraft,mergeable,reviewDecision,baseRefOid,url,baseRefName \
  --jq 'def review:
          if has("reviewDecision") and (.reviewDecision == null or .reviewDecision == "") then "NONE"
          elif .reviewDecision == "APPROVED" or .reviewDecision == "CHANGES_REQUESTED" or .reviewDecision == "REVIEW_REQUIRED"
          then .reviewDecision else "UNKNOWN" end;
        [.state, .headRefOid, (.isDraft|tostring), .mergeable, review, .baseRefOid, .url, .baseRefName]
        | if any(.[]; tostring | test("[|\r\n]")) then error("invalid PR field") else join("|") end') || { say "cannot read PR $pr"; exit 4; }
IFS='|' read -r state head draft mergeable review base url into <<EOF
$view
EOF
# The PR's own repository: a PR given by its address can be in another one than this checkout's.
host=$(printf '%s\n' "$url" | sed -n 's|^https://\([^/]*\)/[^/]*/[^/]*/pull/[0-9]*$|\1|p')
repo=$(printf '%s\n' "$url" | sed -n 's|^https://[^/]*/\([^/]*/[^/]*\)/pull/[0-9]*$|\1|p')
[ "$state" = "OPEN" ] || { say "PR $pr is $state"; exit 4; }
[ "$draft" = "false" ] || { say "PR $pr is a draft"; exit 4; }
on_target() { [ "$1" = "$target" ] || { say "PR $pr targets $1, not $target; ask the user before merging into another branch"; exit 14; }; }
on_target "$into"
[ "$head" = "$expected" ] || { say "head moved: PR head is $head, expected $expected"; exit 3; }
case $mergeable in
  MERGEABLE) ;;
  CONFLICTING) say "PR $pr has conflicts"; exit 4 ;;
  *) say "mergeability is $mergeable; wait and retry"; exit 5 ;;
esac

err=$(mktemp); trap 'rm -f "$err"' EXIT
# A line break in a name becomes a control character, so one check is one line and never matches another name.
# Succeeds when checks were read: "bucket|name" lines printed, or no output and no error text.
# `gh pr checks` also exits non-zero for failed (1) or pending (8) checks, so the exit code alone cannot tell.
read_checks() {
  out=$(gh pr checks "$pr" "$@" --json bucket,name --jq '.[] | .bucket + "|" + (.name | gsub("[\r\n]"; "\u0001"))' 2>"$err")
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }
  [ ! -s "$err" ] || grep -Eqi 'no checks reported|no required checks' "$err"
}
denied() { grep -Eqi 'not accessible|forbidden|HTTP 40[13]' "$err"; }
# Signs of CI the PR's own checks would not show, by name, one per line: workflow files on the head and the base, and the
# statuses and check runs on the base (those of GitHub Actions come from the workflow files). Asks the PR's own repository.
# Returns 1 when the host cannot tell; a 404 means no workflows folder only once that commit has been read.
ci_signs() {
  [ -n "$host" ] && [ -n "$repo" ] && [ -n "$base" ] || { echo "cannot resolve the PR's repository or base commit" >"$err"; return 1; }
  one='if test("[\r\n]") then error("a name with a line break") else . end'
  for ref in "$head" "$base"; do
    [ "$(gh api --hostname "$host" "repos/$repo/commits/$ref" --jq .sha 2>"$err")" = "$ref" ] || return 1
    # The contents API lists at most 1,000 entries: a full listing may be cut short.
    if files=$(gh api --hostname "$host" "repos/$repo/contents/.github/workflows?ref=$ref" \
      --jq 'if length >= 1000 then error("listing may be truncated") else .[] end
            | select(.type == "file" and (.name | test("\\.ya?ml$"))) | .path | '"$one" 2>"$err"); then printf '%s\n' "$files"
    else grep -q 'HTTP 404' "$err" || return 1; fi
  done
  gh api --hostname "$host" --paginate "repos/$repo/commits/$base/status?per_page=100" --jq ".statuses[].context | $one" 2>"$err" &&
    gh api --hostname "$host" --paginate "repos/$repo/commits/$base/check-runs?per_page=100" \
      --jq '.check_runs[] | select(.app.slug != "github-actions") | .name | '"$one" 2>"$err"
}
# The states of the check or workflow with this exact name, from "state|name" lines.
named() { NAME=$1 awk '{ i = index($0, "|") } substr($0, i + 1) == ENVIRON["NAME"] { print substr($0, 1, i - 1) }'; }
# Every check is read once, for the decision when the host requires none, --require-check and the list of skipped ones.
if buckets=$(read_checks --required) && { all=$(read_checks) || [ -n "$buckets" ]; }; then
  source="checks"
  [ -z "$required_workflows" ] || { say "checks can be read, so --actions-required is not looked at: name each required check with --require-check instead"; exit 10; }
  [ -n "$all" ] || [ -z "$buckets" ] || [ -z "$required_checks" ] || { say "cannot read checks: $(cut -c1-200 "$err" | head -n 1)"; exit 10; }
  all=${all:-$buckets} buckets=${buckets:-$all}
elif denied; then
  [ -n "$required_workflows" ] || { say "checks are unreadable with these credentials; pass --actions-required <workflow> for each required check"; exit 10; }
  [ -z "$required_checks" ] || { say "checks are unreadable with these credentials, so --require-check cannot be confirmed"; exit 10; }
  source="Actions runs for $head" all=''
  [ -n "$host" ] && [ -n "$repo" ] || { say "cannot tell which repository PR $pr is in"; exit 10; }
  runs=$(gh run list -R "$host/$repo" --commit "$head" --limit 100 --json name,status,conclusion --jq '.[] |
    (if .status != "completed" then "pending"
                   elif .conclusion == "success" then "pass"
                   elif (.conclusion == "skipped" or .conclusion == "neutral") then "skipping"
                   else "fail" end) + "|" + (.name | gsub("[\r\n]"; "\u0001"))') || { say "cannot read Actions runs"; exit 10; }
  buckets=$(printf '%s' "$required_workflows" | while IFS= read -r wf; do
    [ -n "$wf" ] || continue
    mine=$(printf '%s\n' "$runs" | named "$wf")
    if [ -z "$mine" ]; then echo missing
    elif ! printf '%s\n' "$mine" | grep -qvx skipping; then echo "skipped or neutral, not passed: $wf"
    else printf '%s\n' "$mine"; fi
  done)
  printf '%s\n' "$buckets" | grep -qx fail && { say "a required workflow failed"; exit 6; }
  printf '%s\n' "$buckets" | grep '^skipped or neutral' >&2 && exit 13
  if printf '%s\n' "$buckets" | grep -qx missing; then
    if [ -n "$runs" ] && ! printf '%s\n' "$runs" | grep -q '^pending|'; then
      say "a required workflow never ran on $head although every other run finished; check its name and triggers"; exit 11
    fi
    say "a required workflow has no run on $head yet; wait and retry"; exit 5
  fi
else
  say "cannot read checks: $(cut -c1-200 "$err" | head -n 1)"; exit 10
fi
say "checks from $source"
skipped=$(printf '%s\n' "$all" | sed -n 's/^skipping|//p' | paste -s -d , -)
[ -z "$skipped" ] || say "skipped checks: $skipped"
while IFS= read -r name; do
  [ -n "$name" ] || continue
  mine=$(printf '%s\n' "$all" | named "$name")
  case "$nl$mine$nl" in
    *"${nl}fail$nl"*|*"${nl}cancel$nl"*) say "required check failed: $name"; exit 6 ;;
    *"${nl}pending$nl"*) say "required check pending: $name; wait and retry"; exit 5 ;;
    *"${nl}pass$nl"*) continue ;;
  esac
  if [ -z "$mine" ] && printf '%s\n' "$all" | grep -q '^pending|'; then say "required check not there yet: $name; wait and retry"; exit 5; fi
  say "required check ${mine:-absent}, not passed: $name"; exit 13
done <<EOF
$required_checks
EOF
echo "$buckets" | grep -Eq '^fail(\||$)' && { say "checks failed"; exit 6; }
echo "$buckets" | grep -Eq '^cancel(\||$)' && { say "checks cancelled"; exit 6; }
echo "$buckets" | grep -Eq '^pending(\||$)' && { say "checks pending; wait and retry"; exit 5; }
# Named before any question to the user: a check that failed is not the same as one that never ran.
others=$(printf '%s\n' "$all" | awk '/^(fail|cancel|pending)\|/ { i = index($0, "|"); print substr($0, i + 1) " (" substr($0, 1, i - 1) ")" }' | paste -s -d , - | sed 's/),/), /g')
[ -z "$others" ] || say "other checks not passed: $others"
# Skipped jobs satisfy the host, but when nothing passed, nothing tested this head.
passed=$(printf '%s\n%s\n' "$all" "$buckets" | grep -Ec '^pass(\||$)')
[ "$passed" -gt 0 ] || ! printf '%s\n' "$all" | grep -q '^pending|' || { say "nothing passed yet and checks are pending; wait and retry"; exit 5; }
if [ "$passed" -eq 0 ] && [ "$allow_untested" -eq 0 ]; then
  if [ "$allow_no_checks" -eq 0 ]; then
    [ -n "$buckets" ] || { say "no checks reported for PR $pr"; exit 7; }
    say "no check passed on this head, every one that counts was skipped: find out why, or ask the user whether it may merge untested (--allow-untested only on their yes, in this conversation)"; exit 13
  fi
  signs=$(ci_signs) || { say "cannot tell whether the project has CI: $(cut -c1-200 "$err" | head -n 1)"; exit 10; }
  unnamed=$(printf '%s\n' "$signs" | LC_ALL=C sort -u | while IFS= read -r sign; do
    [ -z "$sign" ] || [[ "$nl$not_pr_ci" == *"$nl$sign$nl"* ]] || printf '%s\n' "$sign"
  done)
  [ -z "$unnamed" ] || { say "--allow-no-checks, but the host shows signs of CI. Ask the user whether any of these checks pull requests:$nl$unnamed"; exit 12; }
fi

case $review in
  CHANGES_REQUESTED) say "changes requested"; exit 8 ;;
  REVIEW_REQUIRED) say "approval required"; exit 8 ;;
  APPROVED|NONE) ;;
  *) say "unrecognised review decision; check the host before merging"; exit 8 ;;
esac

# Again, as late as possible: reading the checks takes a while, and gh can pin the head for the merge but not the target.
into=$(gh pr view "$pr" --json baseRefName --jq .baseRefName) || { say "cannot read PR $pr"; exit 4; }
on_target "$into"
say_lines "$relied"
say "merging PR $pr at $head into $target ($method)"
if [ "$has_subject" -eq 1 ]; then
  gh pr merge "$pr" "--$method" --subject "$subject" --match-head-commit "$head"; merged=$?
else
  gh pr merge "$pr" "--$method" --match-head-commit "$head"; merged=$?
fi
# Asked in any case: the connection can break after GitHub has merged.
result=$(gh pr view "$pr" --json state,mergeCommit,baseRefName,headRefOid --jq '[.state, .headRefOid, (.mergeCommit.oid // ""), .baseRefName] | join("|")')
case $result in
  MERGED\|"$head"\|?*\|"$target") result=${result#MERGED|"$head"|}; echo "merged: PR $pr head $head merge-commit ${result%%|*}"; exit 0 ;;
  MERGED\|"$head"\|?*\|*) say "PR $pr was merged into ${result##*|}, not $target: it was moved while merging. Tell the user"; exit 9 ;;
  MERGED\|"$head"\|*) say "PR $pr is merged at $head, but the remote names no merge commit ($result): check it"; exit 9 ;;
  MERGED\|*) result=${result#MERGED|}; say "PR $pr was merged with another commit, ${result%%|*}, not $head: what was checked and reviewed does not cover it. Tell the user"; exit 9 ;;
  *) [ "$merged" -eq 0 ] || say "merge command failed"; say "remote does not show PR $pr as merged ($result)"; exit 9 ;;
esac
