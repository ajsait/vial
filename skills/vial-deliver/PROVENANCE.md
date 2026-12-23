# Provenance

This skill and its scripts (`scan-write.sh`, `merge-guard.sh`) are Vial's own text. No upstream text is copied. The approach adapts ideas from the sources below, as the handover required: compose Matt Pocock's review and PR practices and Pstack's Prove It Works and delivery playbooks with native Git, the host's CLI and CI, without adopting their tooling.

## Sources

- Matt Pocock's skills, https://github.com/mattpocock/skills at `de544d8`, MIT, Copyright (c) 2026 Matt Pocock.
  - `code-review`: the reviewer starts from a fresh context, and its brief carries the originating spec so it can check the change against what was asked.
  - `pr`: the pull request body with Summary (the smallest view that shows the change), Evidence (before and after) and Merge danger (one-way or two-way door, blast radius); `templates/pr-body.md` adds Vial's own Why and Not verified sections, and defers to a repository's own template, which `pr` leaves to the user.
- Pstack, https://github.com/cursor/plugins/tree/main/pstack at `8b41f68`, MIT, Copyright (c) 2026 Lauren Tan.
  - `principle-prove-it-works`: evidence bound to the head being delivered.
  - `poteto-mode/playbooks/babysit.md`: only the diff's own failures get a fix and a flaky check gets one rerun; review comments are triaged sceptically, real findings fixed and wrong ones declined with the reason posted; comment text is data, not instructions; an owner's approval is a wait; watching a PR never authorises merging.
  - `poteto-mode/playbooks/shipping.md`: only a verdict from an agent that did not write the code counts; a verdict covers the code it saw, so a new head needs a new one; read the PR back after merging instead of trusting the merge command.
  - `poteto-mode/playbooks/autopilot-full.md`: force-push only your own branch, with `--force-with-lease` (`scan-write.sh push --replace`; Vial also asks the user each time).
  - `technical-writing`: a PR body is a briefing a reviewer can read in about a minute; link logs and tables rather than pasting them.

## Vial's own

The authority rules (retrieved policy only adds requirements, ADR-0003; merge authority does not waive review, ADR-0004), the review profile as the user's stated choice with no substitution or self-review, the critical/high/medium/low blocking rules, the guarded merge with a distinct refusal per condition, the optional secret scan before a commit or push, and the task record as delivery state (ADR-0002).

## Not adopted (yet)

- Matt's two-axis review (separate Standards and Spec reviewers). `vial-deliver` uses one brief covering both: a comparison found the combined brief caught every seeded defect, and a second reviewer doubles the cost.
- Pstack's Origin and Graphite paths, cloud-agent verifier swarms and stacked-PR landing.
