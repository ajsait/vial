# Retrieved policy only adds requirements; mandatory delivery controls cannot be lifted in-task

Status: accepted on 2026-12-12 after an independent review of M1-M4. The rule that the default branch changes only through pull requests is superseded by ADR-0005; the rest stands.

Vial agents read project policy from files they can also write, such as the Agent Vault's `policy.md` and repository docs. Any such file could therefore be used to grant the agent new authority, whether by the agent itself or by injected text. So retrieved text, policy files included, can only add requirements. It never grants permission or removes a requirement.

The mandatory delivery controls are: the default and protected branches change only through pull requests (the default branch: amended by ADR-0005), and required checks, required reviews and secret scanning must pass. Neither a request within a task nor any file can lift them. ~~An agent always delivers to the default branch through a pull request. A user who wants a direct push does it themselves, or changes the host's settings.~~ Superseded by ADR-0005 (direct push only on the user's request in the conversation, under conditions).

## Considered Options

- **Let a project's delivery policy allow direct pushes**: removed. In a live test an in-task request led to a direct push to `main`. With the policy exception, an agent could also write the policy that grants itself the push.
- **Trust policy signed or committed by the user**: possible later. Markdown cannot be authenticated today, so host-side enforcement (branch protection) remains the strong control.

## Consequences

- ~~Solo projects that push straight to `main` still get pull requests from Vial agents.~~ See ADR-0005.
- One file does unblock something: the review profile in `user/preferences.md` lets higher-risk delivery proceed with that reviewer. It is recorded only from the user's own words and changed only on their statement in the conversation; an agent that edited it could weaken review. Accepted residual risk until profiles can be authenticated.
- A second accepted exception (M6, maintainer decision 7; approved explicitly by the maintainer on 2026-12-13): the `Agent Vault:` lines in `user/preferences.md`, written by the `vial-setup` skill from the user's own answers (or by the user), let agents commit, and if chosen push, the Agent Vault's own repository. They never cover a project repository; a push still needs a passing secret scan, is never forced, and a failure never blocks work. Without those lines nothing in the Agent Vault is committed or pushed. An agent that edited them could publish vault notes to the user's own remote: accepted residual risk, as for the review profile.
- `merge-guard.sh --allow-no-checks` is used only when the user says, in the current conversation, that the project has no CI. It is never taken from a file.
