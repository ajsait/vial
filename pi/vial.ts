// Pi extension (ADR-0007): adds Vial's session context to the system prompt before each run, the same text the
// Claude Code hook prints: Vial home, Agent Vault, and core/ENTRY.md. Pi rebuilds the system prompt for each run,
// so this is added once per run and never accumulates.
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const home = realpathSync(join(dirname(fileURLToPath(import.meta.url)), ".."));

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
  pi.on("before_agent_start", async (event: any) => {
    const vault = agentVault();
    const context =
      `Vial home: ${home}\n` +
      `Agent Vault: ${vault ?? "not set up (the user can run the vial-setup skill)"}\n\n` +
      readFileSync(join(home, "core", "ENTRY.md"), "utf8");
    return { systemPrompt: `${event.systemPrompt}\n\n${context}` };
  });
}
