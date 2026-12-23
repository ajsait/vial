#!/usr/bin/env bash
# Command checks (SPEC-022), for Claude Code's hooks and pi/command-check.ts. Before a shell command, refuses one form: a
# test piped into a filter and then "&&" a push or merge, because the filter hides a failed test. After a command, adds a
# note when a stash entry it made is still there. Everything else, and anything it cannot read, runs untouched: when in
# doubt, exit 0. It does not look at what the command printed.
# Input: Claude Code's hook JSON. Off: the word off in ~/.config/vial/command-checks.
{ read -r mode < "${XDG_CONFIG_HOME:-$HOME/.config}/vial/command-checks"; } 2> /dev/null
[ "${mode-}" != off ] || exit 0
input=$(cat)
case $input in *push*|*merge*|*stash*) ;; *) exit 0 ;; esac

# Prints a verdict (push, stash or none), the event, the call's ID and the folder of the stash.
IFS='|' read -r verdict event id folder < <(printf '%s' "$input" | LC_ALL=C awk '
  function value(key,  r) {   # the first string with this key; quotes inside strings are escaped, so it is a real key
    if (!match(json, "\"" key "\" *: *\"")) return ""
    r = substr(json, RSTART + RLENGTH); match(r, /^([^"\\]|\\.)*/); r = substr(r, 1, RLENGTH)
    gsub(/\\\\/, "\001", r); gsub(/\\n/, "\n", r); gsub(/\\[tr]/, " ", r); gsub(/\\u..../, "?", r); gsub(/\\/, "", r); gsub(/\001/, "\\", r)
    return r
  }
  function word(x) { return x ~ /[ \t\n]/ ? "Q" : x }   # quoted text is not a command, but a quoted name is
  function stage() { gsub(/[ \t]+/, " ", w); sub(/^ /, "", w); sub(/ $/, "", w)
    while (sub(/^([A-Za-z_][A-Za-z_0-9]*=[^ ]*|time|env|command|timeout [0-9]+[smh]?) /, "", w)); part[n, ++parts[n]] = w; all = all "\n" w; w = "" }
  function end(op) {   # a command ends; a line break after && does not end the chain
    stage(); if (parts[n] == 1 && part[n, 1] == "") { parts[n] = 0; if (op != ";") join = op; return }
    before[n++] = join; join = op }
  function test(x) { return x ~ /^((uv|poetry|pipenv) run |npx |bundle exec )?([^ ]*\/)?(python[0-9.]*( -[^ ]+)* -m (unittest|pytest|tests)|pytest|(npm|pnpm|yarn|bun) (run )?test|go test|cargo test|make test|node --test|gradlew test|mvn test|swift test|jest|vitest|rspec|bats)( |$)/ }
  function push(x) { return x ~ /^((bash |sh )?[^ ]*(scan-write\.sh (push|commit-push)|merge-guard\.sh)|gh pr merge|git( -[Cc] [^ ]+)* push)( |$)/ && x !~ / (-n|--dry-run|--delete)( |$)/ }
  function filter(k) { return parts[k] > 1 && part[k, parts[k]] ~ /^(tail|head|e?grep|sed|awk|cut|tee|cat|tr|sort|uniq|wc)( |$)/ && part[k, parts[k]] !~ /^e?grep .*-[a-zA-Z]*q/ }
  { json = json $0 "\n" }
  END {
    cmd = value("command"); event = value("hook_event_name"); total = split(cmd, c, ""); n = 1; join = ";"
    for (i = 1; i <= total; i++) { ch = c[i]; top = d ? t[d] : ""
      if (ch == "\\") { ch = c[++i]; if (ch == "\n") ch = " "; if (!d) w = w ch; else if (d == 1) text = text ch; continue }
      if (top == "\"") {
        if (ch == "\"") { if (!--d) w = w word(text) }
        else if (ch == "$" && c[i + 1] == "(") { t[++d] = "("; i++ } else if (ch == "`") t[++d] = ch
        else if (d == 1) text = text ch
        continue }
      if (ch == "`") { if (top == ch) d--; else t[++d] = ch; continue }
      if (ch == "\047") { text = ""; while (++i <= total && c[i] != "\047") text = text c[i]; if (i > total) exit; if (!d) w = w word(text); continue }
      if (ch == "\"") { t[++d] = ch; if (d == 1) text = ""; continue }
      if (ch == "(") { t[++d] = ch; if (d == 1) w = w "()"; continue }
      if (ch == ")") { if (top != "(") exit; d--; continue }
      if (ch == "#" && (i == 1 || c[i - 1] ~ /[ \t\n;]/)) { while (i < total && c[i + 1] != "\n") i++; continue }
      if (ch == "<" && c[i + 1] == "<") {
        if (c[i + 2] == "<") { i += 2; continue }
        i += 2; if (c[i] == "-") i++; while (c[i] == " ") i++
        for (x = ""; i <= total && c[i] !~ /[ \t\n;&|)<>]/; i++) if (c[i] !~ /["\047\\]/) x = x c[i]
        here[++docs] = x; i--; continue }
      if (ch == "\n") for (h = 1; h <= docs; h++) do { line = ""; while (++i <= total && c[i] != "\n") line = line c[i]; sub(/^\t+/, "", line) } while (line != here[h] && i <= total)
      if (ch == "\n") docs = 0
      if (d) continue
      if (ch c[i + 1] == "&&" || ch c[i + 1] == "||") { end(ch ch); i++ }
      else if (ch == "\n" && parts[n] && w ~ /^[ \t]*$/) continue   # a line break after a pipe
      else if (ch == ";" || ch == "\n") end(";")
      else if (ch == "|") { stage(); if (c[i + 1] == "&") i++ }
      else if (ch == "&" && c[i - 1] !~ /[<>]/ && c[i + 1] != ">") end("&")
      else w = w ch }
    if (d) exit
    end(";"); verdict = "none"
    pipefail = all ~ /\n(set|setopt) [^\n]*[Pp][Ii][Pp][Ee]_?[Ff][Aa][Ii][Ll]/ || cmd ~ /PIPESTATUS|pipestatus/
    for (k = 1; k < n; k++) { x = part[k, 1]
      if (x ~ /^(function |[^ ]+ ?\(\) ?\{)/) inside = 1   # a function is defined here, not run
      if (inside) { if (x ~ /^}/) inside = 0; continue }
      if (x ~ /^cd [^ ]+$/) folder = substr(x, 4)
      if (x ~ /^git( -C [^ ]+)? stash( (push|save|-[^ ]+)|$)/) { stashed = 1; if (x ~ /^git -C /) { split(x, f, " "); folder = f[3] } }
      if (push(x) && !pipefail) for (b = k; b > 1 && before[b] == "&&"; b--) if (test(part[b - 1, 1]) && filter(b - 1)) bad = 1 }
    if (event == "PreToolUse") { if (bad) verdict = "push"; else if (stashed) verdict = "stash" }
    if (folder !~ /^\//) folder = value("cwd") "/" folder
    id = value("tool_use_id"); gsub(/[^A-Za-z0-9_-]/, "", id)
    print verdict "|" event "|" id "|" folder
  }' 2> /dev/null)

list=${TMPDIR:-/tmp}/vial-stash-${id-}   # the stash entries there were before the command
say() { printf '{"hookSpecificOutput":{"hookEventName":"%s",%s"%s"}}\n' "$event" "$1" "$2"; exit 0; }
case ${verdict-} in
  push) say '"permissionDecision":"deny","permissionDecisionReason":' 'Vial command check: not run. It pipes a test into a filter and then pushes or merges with &&. The && sees only the result of the filter, so a failed test would be pushed too. Safe forms: set -o pipefail; at the start, or the tests in a command of their own first.' ;;
  stash) [ -n "$id" ] && { git -C "$folder" stash list --format=%H > "$list" || rm -f "$list"; } 2> /dev/null ;;
esac
[ "${event-}" != PreToolUse ] || exit 0
[ -n "${id-}" ] && [ -f "$list" ] || exit 0
left=$(git -C "$folder" stash list --format=%H 2> /dev/null | grep -vxF -f "$list")
rm -f "$list"
[ -z "$left" ] || say '"additionalContext":' 'Vial command check: a stash entry that this command made is still there (git stash list shows it). Unless the user asked for the stash, edits that are only there still have to come back, once any merge or rebase in progress is settled.'
exit 0
