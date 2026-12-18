# Provenance

The `principle-*/SKILL.md` files in this directory are verbatim copies from Cursor's official Pstack.

- Source: https://github.com/cursor/plugins/tree/main/pstack/skills
- Revision: 8b41f6814e682e6c9614ab8537724a0dc72bdc3a
- Licence: MIT, Copyright (c) 2026 Lauren Tan. See `LICENSE`.
- Local modifications: none.
- Integrity: `SHA256SUMS` records the SHA-256 of each file as published at the pinned revision. Every repository test run (`python3 -m tests`) checks the copies against it. With `VIAL_PSTACK_SKILLS` pointing at a checkout of the pinned revision, the tests also confirm that checkout is the pinned revision without local changes, then compare the copies and the list with upstream. To check the copies yourself against the official source:

  ```sh
  git clone https://github.com/cursor/plugins.git /tmp/cursor-plugins
  git -C /tmp/cursor-plugins checkout --detach 8b41f6814e682e6c9614ab8537724a0dc72bdc3a
  VIAL_PSTACK_SKILLS=/tmp/cursor-plugins/pstack/skills python3 -m tests entry
  ```
- Upgrading the pin: update the files, `SHA256SUMS`, the revision above and the one in the commands in the same change, regenerate the list from the new upstream checkout (not from the copies), and run the tests with `VIAL_PSTACK_SKILLS` set so the upstream comparison passes before the change is accepted. Review the upstream diff as for any new dependency.

Vial does not claim affiliation with or endorsement by the upstream authors. The short summaries in `core/ENTRY.md` are Vial's own index, not upstream text.
