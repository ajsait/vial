#!/usr/bin/env bash
# Back up the Agent Vault to a private GitHub repository: create it (or use one that is private and empty), connect it as
# origin, push. Run only after the user's yes to that repository's name. Bash 3.2.
#
#   backup.sh <owner>/<name>
#
# It stops before anything is sent when something is not as it should be, and then takes the remote out again. When the
# connection breaks during the push, nobody knows whether the notes arrived: it says so and keeps the remote. It never
# deletes a repository, and changes no GitHub setting and no Git setting outside the Agent Vault.
set -euo pipefail
unset CDPATH GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES \
  GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT GIT_NAMESPACE
created='' added=''
stop() { printf 'Stopped, nothing was backed up: %s\n' "$1" >&2; [ -z "$created" ] || printf 'The new repository %s is there; no notes are in it. Look at it on GitHub, settle the reason, and run this again.\n' "$name" >&2; exit 1; }
clean_up() { if [ -n "$added" ]; then git remote remove origin; fi; }
trap clean_up EXIT

name=${1-}
[ "$#" = 1 ] && [[ $name =~ ^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+$ ]] || { echo 'usage: backup.sh <owner>/<name>' >&2; exit 2; }
config="${XDG_CONFIG_HOME:-$HOME/.config}/vial/agent-vault"
vault=''; if [ -f "$config" ]; then vault=$(sed -n 1p "$config"); fi
vault=${vault:-$HOME/Documents/AgentVault}
cd "$vault" 2> /dev/null || stop "there is no Agent Vault at $vault"
[ -f CONTEXT.md ] && [ "$(sed -n 1p CONTEXT.md)" = '# Agent Vault' ] || stop "$vault is not an Agent Vault"
[ "$(git rev-parse --show-toplevel 2> /dev/null)" = "$(pwd -P)" ] || stop 'the Agent Vault is not its own Git repository'
head=$(git rev-parse -q --verify HEAD) || stop 'the Agent Vault has no commit yet'
branch=$(git symbolic-ref -q --short HEAD) || stop 'the Agent Vault has no branch checked out'
[ -z "$(git remote)" ] || stop 'the Agent Vault already has a remote'
command -v gh > /dev/null || stop 'the GitHub CLI (gh) is not installed'

# The notes' whole history goes out. Best effort, as in scan-write.sh: only a finding stops, unless the user's own line
# about pushes (setup's before 1.1.0) asks for a passing scan.
not_scanned() {
  ! LC_ALL=C grep -aEqs '^- Agent Vault: push (the )?Agent Vault.*only after a passing secret scan' user/preferences.md ||
    stop "the user's line in user/preferences.md allows pushing the Agent Vault only after a passing secret scan, and $1"
  echo "Not scanned for secrets: $1. Tell the user." >&2
}
if ! command -v gitleaks > /dev/null; then not_scanned 'Gitleaks is not installed'
else
  log=$(mktemp) || stop 'cannot create a temporary file'
  rc=0; found=$(gitleaks git . --redact --no-banner --no-color --exit-code 3 --report-path - --report-format template \
    --report-template <(printf '%s' '{{range .}}  {{.File}}, line {{.StartLine}}, rule {{.RuleID}}, commit {{printf "%.7s" .Commit}}; its entry: {{.Fingerprint}}{{"\n"}}{{end}}') 2> "$log" < /dev/null) || rc=$?
  # It can say that it failed and still exit 0.
  if [ "$rc" = 0 ] && LC_ALL=C sed $'s/\033\\[[0-9;]*m//g' "$log" | LC_ALL=C grep -E ' (ERR|FTL) ' > /dev/null; then rc='0, with an error'; fi
  rm -f "$log"
  case $rc in
    0) ;;
    3) stop "Gitleaks found possible secrets in the notes or their history. Ask the user about each one:"$'\n'"$found" ;;
    *) not_scanned "Gitleaks could not run (exit code $rc)" ;;
  esac
fi

# What GitHub says about the repository: "PRIVATE true" (empty), or nothing when it does not exist.
look() { gh repo view "github.com/$name" --json visibility,isEmpty --jq '.visibility + " " + (.isEmpty | tostring)' 2>&1; }
if state=$(look); then
  case $state in
    'PRIVATE true') ;;
    PRIVATE*) stop "$name already has content. Choose another name" ;;
    *) stop "$name is not private" ;;
  esac
else
  case $state in *'Could not resolve to a Repository'*) ;; *) stop "cannot ask GitHub about $name: $(head -n 1 <<< "$state" | cut -c1-200)" ;; esac
  gh repo create "$name" --private > /dev/null < /dev/null || stop "GitHub did not create $name; its message is above"
  created=1
  state=$(look) || stop "cannot read $name after creating it"
  [ "$state" = 'PRIVATE true' ] || stop "$name is not private and empty after creating it"
fi

if [ "$(gh config get git_protocol --host github.com 2> /dev/null)" = ssh ]; then url=git@github.com:$name.git
else
  url=https://github.com/$name.git
  # Let gh answer for GitHub's password, in this repository only.
  if ! git config --local --get-all credential.https://github.com.helper > /dev/null; then
    git config credential.https://github.com.helper ''
    git config --add credential.https://github.com.helper '!gh auth git-credential'
  fi
fi
git remote add origin "$url"; added=1
[ "$(git remote get-url --push --all origin)" = "$url" ] ||
  stop "Git's settings on this computer send $url somewhere else$([ "${url#https:}" = "$url" ] || echo '. If they send it to GitHub over ssh, let gh use ssh too: gh config set git_protocol ssh --host github.com')"
added=''   # from here on the notes may have arrived
if ! GIT_TERMINAL_PROMPT=0 git push -q --no-follow-tags "$url" "$head:refs/heads/$branch" >&2 < /dev/null; then   # the commit that was scanned, to the address that was checked
  there=$(GIT_TERMINAL_PROMPT=0 git ls-remote "$url" "refs/heads/$branch" 2> /dev/null < /dev/null | cut -f1) || there=unknown
  case $there in
    "$head") ;;
    '') added=1; stop 'git push failed; its message is above' ;;
    *) echo "Not known whether the notes arrived in the private repository $name: the push failed (its message is above), and GitHub cannot be asked now or shows another commit. The remote origin stays. When GitHub can be reached, look at the setup status; if it still calls the repository private, the user can finish with: git -C $(printf '%q' "$vault") push -u origin HEAD" >&2; exit 1 ;;
  esac
fi
git update-ref "refs/remotes/origin/$branch" "$head"
git branch -q --set-upstream-to="origin/$branch" "$branch"
[ "$(git ls-remote origin "refs/heads/$branch" | cut -f1)" = "$head" ] || { echo "Pushed, but GitHub does not show $head on $branch: check it before you report." >&2; exit 1; }
rest=$(git status --porcelain --untracked-files=all | wc -l | tr -d ' ')
[ "$rest" = 0 ] || echo "Not in the backup: $rest changes that are not committed yet." >&2
echo "backup ok: private repository $name"
