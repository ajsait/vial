// Pi extension (ADR-0007): adds Vial's session context to the system prompt before each run, the same text the
// Claude Code hook prints: Vial home, Agent Vault, and core/ENTRY.md. Pi rebuilds the system prompt for each run,
// so this is added once per run and never accumulates.
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Pi imports the extension by its real path and keeps the module for new sessions (only /reload loads it again), while an
// update can replace the files or point the package's configured path elsewhere. So each run reads the installation anew
// (SPEC-011): `configured` is that path as Pi's skill list shows it, known as long as it once led to this very folder.
const loadedFrom = dirname(dirname(realpathSync(fileURLToPath(import.meta.url))));
let configured: string | undefined;
// What this Pi process knows; outside the module, which /reload starts afresh. Another shape needs another name.
const state: {
  ours: Map<string, string>;   // listed path of each Vial skill -> its place in the installation
  seen: Set<string>;           // every installation used
  used?: string;               // the one of the last run
  reread: boolean;             // this conversation may hold skills of another one
} = ((globalThis as any)[Symbol.for("vial.state.1")] ??= { ours: new Map(), seen: new Set(), reread: false });

function installation() {
  try {
    const home = realpathSync(configured ?? loadedFrom);
    const read = (...path: string[]) => readFileSync(join(home, ...path), "utf8");
    const code = read("pi", "vial.ts"), entry = read("core", "ENTRY.md");
    const version = existsSync(join(home, "VERSION")) ? read("VERSION") : "";
    if (code.trim() && entry.trim()) return { home, entry, id: JSON.stringify([home, version, entry, code]) };
  } catch {
    // Removed, moved, or in the middle of an update.
  }
  return undefined;
}

// Compare files by identity (device and inode), which ignores letter case, separators and links.
function same(a: string, b: string): boolean {
  try {
    const x = statSync(a, { bigint: true }), y = statSync(b, { bigint: true });
    if (x.ino === 0n || y.ino === 0n) return realpathSync(a) === realpathSync(b);
    return x.dev === y.dev && x.ino === y.ino;
  } catch {
    return false;
  }
}

const listed = (options: any): any[] => (options?.skills ?? []).filter((skill: any) => typeof skill.filePath === "string");

// Remember which listed skills are this installation's files, also ones linked from elsewhere, and where Pi's path to it is.
function learn(skills: any[], home: string) {
  for (const { filePath } of skills) {
    for (const folder of ["skills", "principles/pstack"]) {
      const place = `${folder}/${basename(dirname(filePath))}/SKILL.md`;
      if (!same(filePath, join(home, place))) continue;
      state.ours.set(filePath, place);
      const root = join(dirname(filePath), ...folder.split("/").map(() => ".."), "..");
      if (!configured && same(root, loadedFrom)) configured = root;
    }
  }
}

// Every Vial skill that Pi listed must be a readable file of this installation. Skills disabled: nothing to check.
function skillsMatch(skills: any[], home: string): boolean {
  return skills.every(({ name, filePath }) => {
    const place = state.ours.get(filePath) ?? `skills/${name}/SKILL.md`;
    // Not known as ours: only a skill with the name of one of Vial's own can be an older one, linked or copied.
    if (!state.ours.has(filePath) && !(/^vial-[a-z]+$/.test(name) && existsSync(join(home, place)))) return true;
    try {
      return same(filePath, join(home, place)) && readFileSync(filePath, "utf8").trim() !== "";
    } catch {
      return false;
    }
  });
}

function agentVault(): string {
  // Same order as hooks/vault-location.sh.
  let vault = process.env.VIAL_AGENT_VAULT;
  const config = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "vial", "agent-vault");
  if (!vault && existsSync(config)) vault = readFileSync(config, "utf8").split("\n")[0];   // as it is, like the hook
  const fallback = join(homedir(), "Documents", "AgentVault");
  if (!vault && existsSync(fallback) && statSync(fallback).isDirectory()) vault = fallback;
  if (vault && existsSync(vault) && statSync(vault).isDirectory()) return realpathSync(vault);
  if (vault) return `missing: ${vault} is recorded, but that folder is not there (moved or renamed, or a drive that is not connected?). Tell the user; set up a new one only if they ask for that`;
  return "not set up (the user can run the vial-setup skill)";
}

export default function (pi: any) {
  pi.on("session_start", (event: any) => {
    const current = installation();
    // A new conversation holds nothing from before an update; a resumed or forked one may. /reload keeps the conversation.
    if (event?.reason === "new") state.reread = false;
    else if (event?.reason !== "reload") state.reread = [...state.seen].some((id) => id !== current?.id);
    if (current && (!state.used || event?.reason === "new")) state.used = current.id;
    if (state.used) state.seen.add(state.used);
  });
  pi.on("before_agent_start", async (event: any, ctx: any) => {
    const skills = listed(event.systemPromptOptions);
    if (!configured) learn(skills, loadedFrom);
    const current = installation();
    if (current) learn(skills, current.home);
    let warning;
    if (!current) {
      warning = `Vial unavailable: ${configured ?? loadedFrom} is missing pi/vial.ts or core/ENTRY.md, or cannot be read. Check \`pi list\`; repair or reinstall Vial, then restart Pi. If you removed Vial, restart Pi without it.`;
    } else if (!skillsMatch(skills, current.home)) {
      warning = "Vial installation changed or damaged since this session loaded it: the skills listed here are not all in it. Check `pi list`, then run /reload or restart Pi.";
    } else {
      try {
        const vault = agentVault();
        if (state.used && state.used !== current.id) {
          state.reread = true;
          if (ctx?.hasUI) ctx.ui.notify("Vial was updated: this session goes on with the new version. /reload also loads new skills and Vial's Pi extension.", "info");
        }
        state.used = current.id;
        state.seen.add(current.id);
        (globalThis as any)[Symbol.for("vial.home")] = current.home;   // for command-check.ts
        const context =
          `Vial home: ${current.home}\n` +
          `Agent Vault: ${vault}\n\n` +
          (state.reread ? "Vial was updated while Pi was open. These are its current rules. A Vial skill or script path from earlier in this conversation may be the old version: read the skill again before you follow it.\n\n" : "") +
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
