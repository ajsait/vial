// Drives pi/command-check.ts with the events Pi sends. Arguments: the extension, a repository with an edit, the case.
import assert from "node:assert";
import { execSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
const [file, cwd, kind] = process.argv.slice(2);
if (process.env.UPDATED_HOME) globalThis[Symbol.for("vial.home")] = process.env.UPDATED_HOME;   // as pi/vial.ts leaves it after an update
const on = {};
(await import(file)).default({ on: (name, handler) => { on[name] = handler; } });
const call = (command, toolName = "bash") => on.tool_call({ toolName, toolCallId: "call|1", input: { command } }, { cwd });
const content = [{ type: "text", text: "FAILED (failures=1)\n" }], structuredContent = { a: 1 };
const result = (command, isError = false) => on.tool_result({ toolName: "bash", toolCallId: "call|1", input: { command }, content, structuredContent, isError }, { cwd });
const hidden = "python3 -m unittest 2>&1 | tail -1 && git push", stash = "git -c user.name=t -c user.email=t@t stash -q";
if (kind === "works") {
  assert.equal(call(hidden).block, true);
  assert.match(call(hidden).reason, /^Vial command check: not run/);
  assert.equal(call(hidden, "read"), undefined);
  assert.equal(result(hidden, true), undefined);
  assert.equal(call("git stash -q"), undefined);
  execSync(stash, { cwd });
  const changed = result("git stash -q", true);
  assert.deepEqual(changed.content[0], content[0]);
  assert.match(changed.content[1].text, /^Vial command check: a stash entry/);
  assert.deepEqual(Object.keys(changed).sort(), ["content", "structuredContent"]);
  assert.equal(changed.structuredContent, structuredContent);
  assert.equal(content.length, 1);
  assert.equal(result("ls"), undefined);
  // After a push or merge the script has nothing to say, so it is not started; before one it is.
  const calls = process.env.CHECK_CALLS, count = () => existsSync(calls) ? readFileSync(calls, "utf8").length : 0;
  if (calls) {
    const before = count();
    result("git push"); result("gh pr merge 5");
    assert.equal(count(), before);
    call("git push");
    assert.equal(count(), before + 1);
    result("git stash -q && git push");
    assert.equal(count(), before + 2);
  }
} else {   // off, or the script is missing, broken or slow
  const start = Date.now();
  assert.equal(call(hidden), undefined);
  assert.equal(result("git stash -q"), undefined);
  assert.ok(Date.now() - start < 9000);
}
