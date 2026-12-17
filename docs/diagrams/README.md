# Architecture diagrams

This directory holds the evidence-bound PlantUML architecture diagrams for Lagrange Station and four legacy design PNGs. Every drawn edge in the `.puml` sources carries a `' evidence: <path>:<line>` comment pointing to real code in the current revision.

## Top-level overviews

- [component_architecture.puml](component_architecture.puml) ([PNG](component_architecture.png)): static code-dependency overview of the active system, including the frontend, Rust workspace crates, Python NT workspace, external clients, storage, and the 13 folded `domain` and `auth` edges in its header.
- [runtime_deployment.puml](runtime_deployment.puml) ([PNG](runtime_deployment.png)): single-host Docker Compose runtime and deployment overview covering edge routing, backend services, isolated backtest workers, profile-gated services, storage mounts, and active opt-in overlays.

## Focused domain diagrams

- [r2_daily_and_backup.puml](r2_daily_and_backup.puml) ([PNG](r2_daily_and_backup.png)): R2 Daily overlay (`compose.owner-beta-daily.yml`), first-rollout cold recovery preparation, opt-in nightly combined backup and restore, Owner service status (`compose.service-status.yml`), and manual market-stream WS preparation.
- [r4_simulation.puml](r4_simulation.puml) ([PNG](r4_simulation.png)): R4-05 and R4-06 price-only simulation queue, attested parent and child runner, migrations 0063 through 0065, and the optional simulation overlay (`compose.owner-beta-simulation.yml`).
- [r5_paper_frozen.puml](r5_paper_frozen.puml) ([PNG](r5_paper_frozen.png)): internal Paper subsystem, frozen per [ADR-0012](../decisions/0012-track-consolidation-and-operational-policies.md) (`ENABLE=false`), covering the R5 source witness, R5-03 execution, R5-04 maintenance, and P5 archive and restore.

## Legacy design-doc PNGs

These four PNGs come from earlier design documents and have no `.puml` sources in this directory. Do not edit or regenerate them as part of structural updates.

- [system_context.png](system_context.png)
- [logical_architecture.png](logical_architecture.png)
- [backtest_flow.png](backtest_flow.png)
- [live_execution.png](live_execution.png)

## Local rendering

Render all five `.puml` diagrams locally with the pinned PlantUML Docker image and commit the PNGs with their `.puml` sources.

```bash
docker run --rm -e PLANTUML_LIMIT_SIZE=16384 -v "$PWD/docs/diagrams:/data" \
  plantuml/plantuml@sha256:9b5071ab56a4192aac458ab4b0d42261c22c8109695894ae5be6013c3be6cac1 \
  -charset UTF-8 -tpng -nometadata -failfast2 \
  /data/component_architecture.puml \
  /data/runtime_deployment.puml \
  /data/r2_daily_and_backup.puml \
  /data/r4_simulation.puml \
  /data/r5_paper_frozen.puml
```

CI renders `component_architecture.puml` and `runtime_deployment.puml` inside `scripts/ci/render-architecture.py` using the same pinned image digest and flags.
