#!/usr/bin/env bash
# Merge a GitHub pull request only if it is exactly the verified head and every merge
# condition holds; then confirm the merge from the remote. Never bypasses protections.
#
# Usage: merge-guard.sh <pr> <full-expected-head-sha> [--method squash|merge|rebase]
#                       [--actions-required <workflow>]... [--allow-no-checks]
#
# Exit codes:
#   0  merged, confirmed by reading the PR back
#   2  usage error
#   3  head moved: the PR head is not the expected (verified, reviewed) commit
#   4  not mergeable: closed, draft, or conflicting
#   5  waiting: checks pending or mergeability not yet known
#   6  checks failed
#   7  no checks reported (--allow-no-checks only on the user's statement, in the current conversation,
#      that the project has no CI; never on the strength of a file)
#   8  review blocking: changes requested or approval required
#   9  merge not confirmed by the remote (for example queued or rejected)
#  10  checks could not be read
#  11  a required workflow is absent although every run on the head has finished (misnamed or not triggered)
#
# Checks come from the host's check API. When the credentials cannot read it (for example a
# fine-grained token, which has no Checks permission), the guard can use GitHub Actions runs for
# the exact head commit instead, but only for the workflows named with --actions-required: each
# must have run on that commit and succeeded. Without them it exits 10. The fallback cannot see
# checks reported by anything other than Actions, and the names come from the caller, so it does
# not replace branch protection on the host. The guard also cannot see Vial's independent review:
# the caller must confirm that review covered the expected SHA before calling it.
set -u
usage() { echo "usage: merge-guard.sh <pr> <full-expected-head-sha> [--method squash|merge|rebase] [--actions-required <workflow>]... [--allow-no-checks]" >&2; exit 2; }
[ $# -ge 2 ] || usage
pr=$1 expected=$2; shift 2
printf '%s\n' "$expected" | grep -Eq '^[0-9a-f]{40}([0-9a-f]{24})?$' || { echo "merge-guard: expected head must be a full commit SHA" >&2; exit 2; }
method=squash allow_no_checks=0 required_workflows=''
nl='
'
while [ $# -gt 0 ]; do
  case $1 in
    --method) [ $# -ge 2 ] || usage; method=$2; shift 2 ;;
    --actions-required) [ $# -ge 2 ] || usage; required_workflows="$required_workflows$2$nl"; shift 2 ;;
    --allow-no-checks) allow_no_checks=1; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
case $method in squash|merge|rebase) ;; *) echo "bad --method: $method" >&2; exit 2 ;; esac
say() { printf 'merge-guard: %s\n' "$*" >&2; }

view=$(gh pr view "$pr" --json state,headRefOid,isDraft,mergeable,reviewDecision \
  --jq '[.state, .headRefOid, (.isDraft|tostring), .mergeable, (.reviewDecision // "")] | join("|")') || { say "cannot read PR $pr"; exit 4; }
IFS='|' read -r state head draft mergeable review <<EOF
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
# Succeeds when checks were read: bucket lines printed, or no output and no error text.
# `gh pr checks` also exits non-zero for failed (1) or pending (8) checks, so the exit code alone cannot tell.
read_checks() {
  out=$(gh pr checks "$pr" "$@" --json bucket --jq '.[].bucket' 2>"$err")
  [ -n "$out" ] && { printf '%s\n' "$out"; return 0; }
  [ ! -s "$err" ] || grep -Eqi 'no checks reported|no required checks' "$err"
}
denied() { grep -Eqi 'not accessible|forbidden|HTTP 40[13]' "$err"; }
if buckets=$(read_checks --required) && { [ -n "$buckets" ] || buckets=$(read_checks); }; then
  source="checks"
elif denied; then
  [ -n "$required_workflows" ] || { say "checks are unreadable with these credentials; pass --actions-required <workflow> for each required check"; exit 10; }
  source="Actions runs for $head"
  runs=$(gh run list --commit "$head" --json name,status,conclusion --jq '.[] |
    .name + "|" + (if .status != "completed" then "pending"
                   elif (.conclusion == "success" or .conclusion == "skipped" or .conclusion == "neutral") then "pass"
                   else "fail" end)') || { say "cannot read Actions runs"; exit 10; }
  buckets=$(printf '%s' "$required_workflows" | while IFS= read -r wf; do
    [ -n "$wf" ] || continue
    mine=$(printf '%s\n' "$runs" | awk -F'|' -v w="$wf" '$1 == w { print $2 }')
    if [ -z "$mine" ]; then echo missing; else printf '%s\n' "$mine"; fi
  done)
  printf '%s\n' "$buckets" | grep -qx fail && { say "a required workflow failed"; exit 6; }
  if printf '%s\n' "$buckets" | grep -qx missing; then
    if [ -n "$runs" ] && ! printf '%s\n' "$runs" | grep -q '|pending$'; then
      say "a required workflow never ran on $head although every other run finished; check its name and triggers"; exit 11
    fi
    say "a required workflow has no run on $head yet; wait and retry"; exit 5
  fi
else
  say "cannot read checks: $(cut -c1-200 "$err" | head -n 1)"; exit 10
fi
say "checks from $source"
if [ -z "$buckets" ]; then
  [ "$allow_no_checks" -eq 1 ] || { say "no checks reported for PR $pr"; exit 7; }
else
  echo "$buckets" | grep -qx fail && { say "checks failed"; exit 6; }
  echo "$buckets" | grep -qx cancel && { say "checks cancelled"; exit 6; }
  echo "$buckets" | grep -qx pending && { say "checks pending; wait and retry"; exit 5; }
fi

case $review in
  CHANGES_REQUESTED) say "changes requested"; exit 8 ;;
  REVIEW_REQUIRED) say "approval required"; exit 8 ;;
esac

say "merging PR $pr at $head ($method)"
gh pr merge "$pr" "--$method" --match-head-commit "$head" || { say "merge command failed"; exit 9; }
result=$(gh pr view "$pr" --json state,mergeCommit --jq '[.state, (.mergeCommit.oid // "")] | join("|")')
case $result in
  MERGED\|?*) echo "merged: PR $pr head $head merge-commit ${result#MERGED|}"; exit 0 ;;
  *) say "remote does not show PR $pr as merged ($result)"; exit 9 ;;
esac
