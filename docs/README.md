# Docs

Design notes and plans. The plugin itself is in `skills/` and `agents/`; nothing here is loaded by Claude Code.

| File | What it is | Status |
|---|---|---|
| [`team-workflow.md`](team-workflow.md) | The team workflow: six steps, risk levels, what "better than the plain CLI" means, and the open decisions | Current |
| [`superpowers/specs/2026-12-20-robust-ticket-agent-design.md`](superpowers/specs/2026-12-20-robust-ticket-agent-design.md) | Design for a more robust `/openedx:ticket` | History: replaced by `team-workflow.md` |
| [`superpowers/plans/2026-12-20-robust-ticket-agent.md`](superpowers/plans/2026-12-20-robust-ticket-agent.md) | Plan for that design: the guard hook, better steps | History: not followed. The plugin has no hooks; limits come from the research agent's tools list and permission prompts |
