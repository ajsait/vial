// Pi extension (SPEC-022): runs hooks/command-check.sh, the check Claude Code's hooks use, before and after each shell
// command. It may refuse a command or add a note after its output; if anything goes wrong it does nothing.
import { spawnSync } from "node:child_process";
import { realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const loadedFrom = dirname(dirname(realpathSync(fileURLToPath(import.meta.url))));
// After an update vial.ts knows the current folder; the one loaded from may be gone.
const script = () => join((globalThis as any)[Symbol.for("vial.home")] ?? loadedFrom, "hooks", "command-check.sh");

function check(name: string, event: any, ctx: any): any {
  try {
    if (event.toolName !== "bash" || !(name === "PreToolUse" ? /push|merge|stash/ : /stash/).test(event.input.command)) return {};   // afterwards only a stash matters
    const input = JSON.stringify({ hook_event_name: name, tool_use_id: event.toolCallId, cwd: ctx.cwd, tool_input: { command: event.input.command } });
    const { status, stdout } = spawnSync("bash", [script()], { input, encoding: "utf8", timeout: 3000 });
    return status === 0 ? JSON.parse(stdout).hookSpecificOutput ?? {} : {};
  } catch {
    return {};
  }
}

export default function (pi: any) {
  pi.on("tool_call", (event: any, ctx: any) => {
    const reason = check("PreToolUse", event, ctx).permissionDecisionReason;
    if (reason) return { block: true, reason };
  });
  pi.on("tool_result", (event: any, ctx: any) => {
    const text = check("PostToolUse", event, ctx).additionalContext;
    if (text) return { content: [...event.content, { type: "text", text }], structuredContent: event.structuredContent };
  });
}
