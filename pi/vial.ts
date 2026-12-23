// Pi extension (ADR-0007): adds Vial's session context to the system prompt before each run, the same text the
// Claude Code hook prints: Vial home, Agent Vault, and core/ENTRY.md. Pi rebuilds the system prompt for each run,
// so this is added once per run and never accumulates.
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

// Pi imports the extension by its real path and keeps the module for new sessions (only /reload loads it again),
// so what was loaded is captured once, here. Its skills keep the configured path, which can later point elsewhere.
const extension = realpathSync(fileURLToPath(import.meta.url));
const home = dirname(dirname(extension));
const loaded = installation();

function installation() {
  try {
    const code = readFileSync(extension, "utf8");
    const entry = readFileSync(join(home, "core", "ENTRY.md"), "utf8");
    const version = existsSync(join(home, "VERSION")) ? readFileSync(join(home, "VERSION"), "utf8") : "";
    if (code.trim() && entry.trim()) return { code, entry, version };
  } catch {
    // A package can disappear between loading the module and starting a run.
  }
  return undefined;
}

// The skills Pi listed from this package must still be this installation's files. Skills disabled: nothing to check.
// Compare files by identity (device and inode), which ignores letter case, separators and links.
function same(a: string, b: string): boolean {
  const x = statSync(a, { bigint: true }), y = statSync(b, { bigint: true });
  if (x.ino === 0n || y.ino === 0n) return realpathSync(a) === realpathSync(b);
  return x.dev === y.dev && x.ino === y.ino;
}

// A listed skill belongs to this package when its folder layout leads back to this installation's root.
function fromHere(file: string): string | undefined {
  for (const depth of [3, 4]) {   // skills/<name>/SKILL.md, principles/pstack/<name>/SKILL.md
    let root = file;
    for (let i = 0; i < depth; i++) root = dirname(root);
    try {
      const rel = relative(root, file).split(sep).join("/");
      if (/^(skills|principles\/pstack)\/[^/]+\/SKILL\.md$/.test(rel) && same(root, home)) return rel;
    } catch {
      // Not a folder of this package.
    }
  }
  return undefined;
}

function skillsMatch(event: any): boolean {
  const skills = (event.systemPromptOptions?.skills ?? []).filter((skill: any) => typeof skill.filePath === "string");
  const task = skills.find((skill: any) => skill.name === "vial-task");
  if (!task) return true;
  try {
    if (!same(task.filePath, join(home, "skills", "vial-task", "SKILL.md"))) return false;
    return skills.every((skill: any) => {
      const rel = fromHere(skill.filePath);
      return rel === undefined || same(skill.filePath, join(home, ...rel.split("/")));
    });
  } catch {
    return false;
  }
}

function agentVault(): string | undefined {
  // Same order as hooks/vault-location.sh.
  let vault = process.env.VIAL_AGENT_VAULT;
  const config = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "vial", "agent-vault");
  if (!vault && existsSync(config)) vault = readFileSync(config, "utf8").split("\n")[0].trim();
  const fallback = join(homedir(), "Documents", "AgentVault");
  if (!vault && existsSync(fallback)) vault = fallback;
  if (vault && existsSync(vault) && statSync(vault).isDirectory()) return realpathSync(vault);
  return undefined;
}

export default function (pi: any) {
  pi.on("before_agent_start", async (event: any, ctx: any) => {
    const current = installation();
    let warning;
    if (!loaded || !current) {
      warning = `Vial unavailable: ${home} is missing pi/vial.ts or core/ENTRY.md, or cannot be read. Check \`pi list\`; repair or reinstall Vial, then restart Pi. If you removed Vial, restart Pi without it.`;
    } else if (current.code !== loaded.code || current.entry !== loaded.entry || current.version !== loaded.version || !skillsMatch(event)) {
      warning = "Vial installation changed or damaged since this session loaded it. Check `pi list`, then run /reload or restart Pi.";
    } else {
      try {
        const vault = agentVault();
        const context =
          `Vial home: ${home}\n` +
          `Agent Vault: ${vault ?? "not set up (the user can run the vial-setup skill)"}\n\n` +
          current.entry;
        return { systemPrompt: `${event.systemPrompt}\n\n${context}` };
      } catch {
        warning = "Vial unavailable: cannot read the configured Agent Vault location (VIAL_AGENT_VAULT or vial/agent-vault in your config folder). Fix it, then retry.";
      }
    }
    if (ctx?.hasUI) ctx.ui.notify(warning, "warning");
    return { systemPrompt: `${event.systemPrompt}\n\n${warning} Tell the user, and don't use Vial's skills or rules in this run.` };
  });
}
