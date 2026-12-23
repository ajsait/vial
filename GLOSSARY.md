# Vial

A portable, skills-first engineering system that makes AI coding agents disciplined, context-efficient and evidence-driven across harnesses.

## Language

**Agent Vault**:
The local, private, editor-independent Markdown workspace where Vial keeps durable project knowledge and **Task Records**.
_Avoid_: knowledge base, memory store, second brain

**Personal Vault**:
A human's own notes workspace; outside Vial's scope and never accessed by agents.
_Avoid_: vault (unqualified)

**Project**:
A codebase onboarded to the **Agent Vault**, identified by its repository identity rather than its folder name.

**Task Record**:
The single canonical Markdown record of one piece of work, holding what Git cannot: intent, findings, evidence, blockers and the next action.
_Avoid_: ticket, issue, handoff note

**Routing File**:
A short `CONTEXT.md` that tells an agent where to look next and contains no reference content itself.
_Avoid_: index, README

**Project Policy**:
A project's stated delivery requirements (required checks, reviews, approvals). It can only add requirements to a **Project**'s work, never remove one or grant permission. Two records of the user's own words there are used: the no-CI answer (ADR-0012) and a dated review profile the user chose for this project, which only selects the reviewer (ADR-0003).
_Avoid_: rules, config

**Higher Assurance**:
Delivery that needs an independent review before merging: the change is higher-risk (security, money, data migrations, permissions, deletions, broad refactors) and the user has not waived that default review (ADR-0004); or project policy, the repository or the host requires review; or the user asks for one.
_Avoid_: high-assurance mode
