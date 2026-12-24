#!/usr/bin/env bash
# Merge a GitHub pull request only if it is exactly the verified head and every merge
# condition holds; then confirm the merge from the remote. Never bypasses protections.
#
# Usage: merge-guard.sh <pr> <full-expected-head-sha> [--method squash|merge|rebase] [--subject <text>]
#                       [--require-check <name>]... [--actions-required <workflow>]... [--allow-no-checks [--not-pr-ci <name>]...] [--allow-untested]
#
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
#  10  checks could not be read
#  11  a required workflow is absent although every run on the head has finished (misnamed or not triggered)
#  12  --allow-no-checks, but the host shows signs of CI (workflow files, or statuses or check runs on the base) that no
#      --not-pr-ci names; they are listed. Name one, exactly as listed, only when the user has said that it does not
#      check pull requests. The guard does not read the workflow files.
#  13  a check or workflow that must pass was skipped, neutral or (a check) absent; or every check was skipped
#
# --allow-untested lets a head merge although no check passed on it (7: none ran, for example a workflow that ignores
# documentation; 13: all were skipped): only when the user says so for this head, in the current conversation.
#
# Checks come from the host's check API. When the credentials cannot read it (for example a
# fine-grained token, which has no Checks permission), the guard can use GitHub Actions runs for
# the exact head commit instead, but only for the workflows named with --actions-required: each
# must have run on that commit and succeeded. Without them it exits 10. The fallback cannot see
# checks reported by anything other than Actions, and the names come from the caller, so it does
# not replace branch protection on the host. The guard also cannot see Vial's independent review:
# the caller must confirm that review covered the expected SHA before calling it.
set -u
usage() { echo "usage: merge-guard.sh <pr> <full-expected-head-sha> [--method squash|merge|rebase] [--subject <text>] [--require-check <name>]... [--actions-required <workflow>]... [--allow-no-checks [--not-pr-ci <name>]...] [--allow-untested]" >&2; exit 2; }
[ $# -ge 2 ] || usage
pr=$1 expected=$2; shift 2
printf '%s\n' "$expected" | grep -Eq '^[0-9a-f]{40}([0-9a-f]{24})?$' || { echo "merge-guard: expected head must be a full commit SHA" >&2; exit 2; }
method=squash allow_no_checks=0 allow_untested=0 required_checks='' required_workflows='' not_pr_ci='' subject='' has_subject=0
nl='
'
while [ $# -gt 0 ]; do
  case $1 in
    --method) [ $# -ge 2 ] || usage; method=$2; shift 2 ;;
    --subject) [ $# -ge 2 ] || usage; subject=$2; has_subject=1; shift 2 ;;
    --require-check) [ $# -ge 2 ] && [ -n "$2" ] || usage; required_checks="$required_checks$2$nl"; shift 2 ;;
    --actions-required) [ $# -ge 2 ] || usage; required_workflows="$required_workflows$2$nl"; shift 2 ;;
    --allow-no-checks) allow_no_checks=1; shift ;;
    --allow-untested) allow_untested=1; shift ;;
    --not-pr-ci) [ $# -ge 2 ] && [ -n "$2" ] || usage; not_pr_ci="$not_pr_ci$2$nl"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
[ -z "$not_pr_ci" ] || [ "$allow_no_checks" -eq 1 ] || { echo "--not-pr-ci needs --allow-no-checks" >&2; exit 2; }
case $method in squash|merge|rebase) ;; *) echo "bad --method: $method" >&2; exit 2 ;; esac
[ "$has_subject" -eq 0 ] || { [ -n "$subject" ] && [ "$method" != rebase ]; } || { echo "--subject needs a non-empty title and --method squash or merge" >&2; exit 2; }
say() { printf 'merge-guard: %s\n' "$*" >&2; }

view=$(gh pr view "$pr" --json state,headRefOid,isDraft,mergeable,reviewDecision,baseRefOid,url \
  --jq 'def review:
          if has("reviewDecision") and (.reviewDecision == null or .reviewDecision == "") then "NONE"
          elif .reviewDecision == "APPROVED" or .reviewDecision == "CHANGES_REQUESTED" or .reviewDecision == "REVIEW_REQUIRED"
          then .reviewDecision else "UNKNOWN" end;
        [.state, .headRefOid, (.isDraft|tostring), .mergeable, review, .baseRefOid, .url]
        | if any(.[]; tostring | test("[|\r\n]")) then error("invalid PR field") else join("|") end') || { say "cannot read PR $pr"; exit 4; }
IFS='|' read -r state head draft mergeable review base url <<EOF
$view
EOF
[ "$state" = "OPEN" ] || { say "PR $pr is $state"; exit 4; }
[ "$draft" = "false" ] || { say "PR $pr is a draft"; exit 4; }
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
  host=$(printf '%s\n' "$url" | sed -n 's|^https://\([^/]*\)/[^/]*/[^/]*/pull/[0-9]*$|\1|p')
  repo=$(printf '%s\n' "$url" | sed -n 's|^https://[^/]*/\([^/]*/[^/]*\)/pull/[0-9]*$|\1|p')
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
  [ -n "$all" ] || [ -z "$buckets" ] || [ -z "$required_checks" ] || { say "cannot read checks: $(cut -c1-200 "$err" | head -n 1)"; exit 10; }
  all=${all:-$buckets} buckets=${buckets:-$all}
elif denied; then
  [ -n "$required_workflows" ] || { say "checks are unreadable with these credentials; pass --actions-required <workflow> for each required check"; exit 10; }
  [ -z "$required_checks" ] || { say "checks are unreadable with these credentials, so --require-check cannot be confirmed"; exit 10; }
  source="Actions runs for $head" all=''
  runs=$(gh run list --commit "$head" --json name,status,conclusion --jq '.[] |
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

say "merging PR $pr at $head ($method)"
if [ "$has_subject" -eq 1 ]; then
  gh pr merge "$pr" "--$method" --subject "$subject" --match-head-commit "$head" || { say "merge command failed"; exit 9; }
else
  gh pr merge "$pr" "--$method" --match-head-commit "$head" || { say "merge command failed"; exit 9; }
fi
result=$(gh pr view "$pr" --json state,mergeCommit --jq '[.state, (.mergeCommit.oid // "")] | join("|")')
case $result in
  MERGED\|?*) echo "merged: PR $pr head $head merge-commit ${result#MERGED|}"; exit 0 ;;
  *) say "remote does not show PR $pr as merged ($result)"; exit 9 ;;
esac
