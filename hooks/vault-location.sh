# Sourced by Vial's session hook (and mirrored by the Pi extension). Sets: vault (the Agent Vault's path, or empty).
# Order: VIAL_AGENT_VAULT, then the one-line file ~/.config/vial/agent-vault (written by vial-setup), then the default
# ~/Documents/AgentVault if it exists.
# shellcheck shell=bash disable=SC2034
vault=${VIAL_AGENT_VAULT:-}
vial_config="${XDG_CONFIG_HOME:-$HOME/.config}/vial/agent-vault"
if [ -z "$vault" ] && [ -f "$vial_config" ]; then vault=$(sed -n '1p' "$vial_config"); fi
if [ -z "$vault" ] && [ -d "$HOME/Documents/AgentVault" ]; then vault="$HOME/Documents/AgentVault"; fi
if [ -n "$vault" ] && real=$(cd "$vault" 2>/dev/null && pwd -P); then vault=$real; fi
