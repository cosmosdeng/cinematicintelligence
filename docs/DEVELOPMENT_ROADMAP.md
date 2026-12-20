# Cinematic Intelligence — Development Roadmap

- Document ID: CI-ROADMAP-001
- Version: 0.4 (M0 accepted; GitHub state re-verified 2026-12-20)
- Status: **M0 accepted — user approval recorded 2026-12-20; proposed backlog items, DOC-006 and M1–M3 remain unapproved**
- Baseline date: 2026-12-17
- Repository: `cosmosdeng/cinematicintelligence`
- Canonical status document: `docs/DEVELOPMENT_ROADMAP.md`

> This roadmap is the single entry point for project status, backlog and milestones. It does not replace the PRD, architecture specification, technical decision record or evaluation reports.
>
> **2026-12-17 repository audit:** the repository-reported Phase 0–8 history was checked against the current tree, tests, migration head, release tag and local runtime. Current-main evidence and the limits of this audit are recorded below and in [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md). Passing the local Windows suite does not replace GitHub Actions evidence or a new signed release.

### Audit snapshot (2026-12-17)

| Item | Audited fact |
|---|---|
| Branch / commit | `main` at `dc8ce28fd995ce8401ec32eb7d967a99ebaca8dd` |
| Working tree at audit start | Dirty only because the user supplied this roadmap as untracked input (`?? docs/DEVELOPMENT_ROADMAP.md`); no conflicting user change found. Per instruction no branch switch was made. |
| Local tests | `116 passed, 2 warnings in 123.55s` using the local Windows `.venv` and `cinematic_intelligence_test`; warnings were dependency/deprecation warnings |
| Database migrations | `alembic heads` resolved a single head `b7c1d9e2f4a6`; no migration was run during this documentation audit |
| Release artifact | annotated tag `v0.8.0` exists at commit `af53dc6f5bdb32dccc386c56bbf777bc6de6fb35` (2026-12-15) |
| Current Windows runtime | PostgreSQL, backend, frontend and FilmSens responded; repo-local dependencies include torch `2.9.1+cu128`, torchcodec `0.9.1`, transformers `5.2.0` |
| GitHub Issues / PR / Actions | At audit start **not verified:** `gh` unavailable, unauthenticated GitHub API returned HTTP 403 rate-limit. **Re-verified 2026-12-20 via GitHub web UI** (API still 403): CI #24 on `62fe7c4` succeeded; 0 open PRs (7 closed); 0 open/closed issues. |

The documentation governance deliverables are [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md),
[`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md) and
[`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md).

## 1. Authority and status rules

### Source-of-truth hierarchy

1. Actual code, migrations, tests, CI results and release artifacts.
2. `docs/TECHNICAL_DECISIONS.md` for approved decisions and history.
3. `docs/ARCHITECTURE.md`, `docs/COMPONENTS.md`, `docs/FILMSENS_INTEGRATION.md` for current architecture and contracts.
4. `docs/PRD.md` for product scope and requirements.
5. Evaluation reports for measured capability and limitations.
6. This roadmap for current status, backlog and forward milestones.
7. `README.md` for concise overview and navigation.
8. Dated historical audits/reports as historical evidence only.

When sources conflict, record the discrepancy and evidence. Do not silently rewrite historical records or make an unapproved technical/product decision.

### Status vocabulary

| Status | Meaning |
|---|---|
| `DONE` | Implemented and acceptance evidence exists |
| `IN_PROGRESS` | Actively underway |
| `PLANNED` | Approved for implementation, not started |
| `PROPOSED` | Candidate work; requires user approval |
| `BLOCKED` | Waiting on a named dependency/decision |
| `DEFERRED` | Deliberately postponed |
| `NEEDS_REVALIDATION` | Previously reported complete; current evidence not checked |

Priority: P0 = project integrity/unblocking; P1 = high-value next capability; P2 = important follow-on; P3 = optional/long-term.

## 2. Executive status

The tagged `v0.8.0` release is historical evidence dated 2026-12-15: its signed checklist reports 93 tests passing, `environment_check.py` passing in the original WSL/Linux environment, a 20-minute synthetic API-responsiveness test, simulated OOM and backup/restore reconciliation. Those historical operational runs were **not rerun** by this documentation audit and remain attributed to that release record.

The current `main` tree is a later native-Windows integration with FilmSens parsing,
manual FilmSens→FilmMind handoff, WeMM GPU inference and FilmMind progress UI. A fresh local run
on this tree produced **116 passed**. GitHub Actions status could not be read (see audit snapshot).

| Area | Audited status | Evidence / qualification |
|---|---|---|
| Product requirements and MVP scope | `DONE` (baseline exists) | [`PRD.md`](PRD.md); product requirements are preserved; detailed implementation gaps are in [`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md) |
| Backend/database foundation | `DONE` | FastAPI routes, SQLAlchemy domain/repos, migrations; migration head `b7c1d9e2f4a6`; local pytest 116 passed |
| Media probing and shot/scene/frame timeline | `DONE` | `FFprobeAdapter`, frame extraction, scene detection, shot pipeline; `test_ffprobe_adapter`, `test_shot_pipeline`, `test_timeline_api`; historical shot evaluation below |
| WeMM model adapter and execution tracking | `DONE` (functional) | `wemm_adapter.py`, `model_executions`, tests in `test_wemm_adapter.py`, `test_model_execution.py`; real GPU inference verified on 2026-12-17; broad model quality not established |
| Audio/video modality isolation | `DONE` (functional; limited evidence) | `MODEL_EVALUATION.md` TEST-A/B; mechanisms in adapter/tests; evaluation n=1 short English/mixed-subtitle clip |
| Person observations and association | `DONE` (functional) | `run_person_pipeline.py`, `test_person_pipeline.py`, `test_person_association.py`; small-scene evaluation only |
| Cinematic analysis/report generation | `DONE` (functional) | `run_cinematic_analysis.py`, `cinematic_deterministic.py`, deterministic tests; quality limits in `CINEMATIC_QUALITY.md` |
| Human review, annotations and exports | `DONE` | review/export API and tests (`test_review_export.py`); React workspace implementation; no broad usability evaluation |
| FilmSens parsing / FilmMind understanding boundary and manual handoff | `DONE` (2026-12-17) | commits `6bcc37f`, `860e388`, `4d50f22`; `shot_parser.py`, `/send-to-filmind`, handoff tests, Vite/Chrome checks recorded in audit |
| Web review interface | `DONE` (functional) | pages/components, typed `tsc` pass recorded in install doc; current audit did not rerun browser interaction |
| Task lifecycle, cache, retry, cancellation and operational hardening | `DONE` (historical Phase 8 evidence) | decisions D-15, tests `test_task_lifecycle.py`, `test_stage_cache.py`, `test_oom_cancel.py`; stress/OOM/restore values are historical release records, not re-executed in this audit |
| Native Windows install and GPU runtime | `DONE` (local environment verified) | [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md), commit `6bcc37f`; one real FilmMind GPU inference recorded; clean-machine install not verified (`OPS-004`) |
| Backup and recovery | `DONE` (historical drill) | `BACKUP.md`, Phase 8 record; current Windows backup script path was not re-drilled in this audit |
| Cross-title generalization and production-grade accuracy | `NEEDS_REVALIDATION` | evaluations are largely one short asset and small manually inspected sets |
| GitHub Actions / open PR / issue state | `VERIFIED` (2026-12-20, web UI) | CI #24 on `62fe7c4` succeeded (24 runs total; only historical #1 failed); 0 open PRs, 7 closed; 0 open/closed issues. Unauthenticated API still 403 and `gh` absent, so verification is web-UI only. |

### Product components

- **FilmSens — parsing layer:** media/technical and temporal parsing, including shot detection, keyframes, low-level motion measurements, audio features and transcription. It can run independently and produces a handoff package.
- **FilmMind — understanding layer:** consumes the user-approved FilmSens handoff and performs person association, cinematic semantics, emotion/narrative interpretation and evidence-based explanation. It is currently embedded in the main backend.

The handoff is user-triggered. Do not change this boundary or tightly couple the components without an explicit architecture/product decision.

## 3. Completed delivery history

The following Phase 0–8 history was signed off for the `v0.8.0` Linux/WSL release.
On the audited `main` tree its core implementation and tests still exist and the local backend
suite passes; the original stress/OOM/restore runs are historical evidence, not results freshly
reproduced by this documentation-only audit. Detailed records remain in the relevant specifications and decision log.

| Phase | Scope | Reported result |
|---|---|---|
| 0 | Technical validation and baseline audit | Environment, model and initial experiments documented |
| 1 | Engineering foundation | Backend, PostgreSQL, migrations and initial APIs |
| 2 | Media and timeline | Shot/Scene/Frame pipeline, FFmpeg scene detection and evaluation |
| 3 | Model integration | WeMM adapter, fixed model revision, structured outputs and execution records |
| 4 | Modality evaluation | Audio-only, video-only and person-association experiments |
| 5 | Person/entity analysis | Evidence-linked observations and conservative pairwise association |
| 6 | Cinematic analysis | Shot profiles, movement, color, rhythm, audio events, sequences and report |
| 7 | Review and web workspace | Annotation history, review/export APIs and React/TypeScript UI |
| 8 | Stability and release readiness | Task lifecycle, stage cache, resume/retry, timeout/OOM handling, logs, stress test and operations docs |

`docs/BASELINE_AUDIT.md` describes the repository before Phases 1–8. Keep it as a historical audit; do not rewrite its dated observations as current state.

**Status:** Phase 0–8 are `DONE` for their historical signed release scope, with the qualifications above.
The post-`v0.8.0` native-Windows/FilmSens/FilmMind work is not a new signed release; see backlog
`REL-001` and the open decisions in the audit report.

## 4. Capability boundaries and known limitations

Successful execution does not establish production-grade accuracy.

### Model capability

`docs/MODEL_EVALUATION.md` reports WeMM-Video-2B as an auxiliary/cross-check model, not the sole source of production decisions. On the reported single-asset tests:

- Audio-only transcription: CER 3.64%, WER 6.21% against an English reference; draft-level evidence, not a multilingual ASR benchmark.
- Video-only understanding: coarse descriptions, but missed shot changes/persons in the tested clip and misinterpreted some subtitle content.
- Initial multi-image person clustering: pairwise accuracy 0.40 with overconfident incorrect merges.
- Later conservative single-frame detection + pairwise comparison: pairwise accuracy 1.00 with zero false/missed associations in the same small test scenario.

These results are limited by sample size and scene diversity. Do not generalize to arbitrary films, languages, genres, lighting, occlusion or crowd scenes.

### Shot boundary detection

`docs/SHOT_BOUNDARY_EVALUATION.md` reports F1 1.000 at threshold 0.10–0.15 on one 64-second, 16-shot clip. This is not evidence of generalization across genres, motion intensity, flashes, dissolves or complex transitions.

### Cinematic analysis

`docs/CINEMATIC_QUALITY.md` reports broad coverage of ten analysis capabilities, but documents uncertainties including camera movement classification, sequence grouping, audiovisual source attribution and limited manual review. Preserve `unknown`/uncertain states rather than forcing confident answers.

### Operational quality

The release checklist reports synthetic long-video/API responsiveness and simulated OOM injection. It distinguishes simulated OOM from a real GPU OOM event, and synthetic long-media pipeline testing from a full-length film semantic-understanding benchmark. Do not overstate either.

### Current native-Windows implementation facts

- The current tree uses FilmSens (`components/filmsens`) for shot detection, keyframes,
  low-level optical flow, librosa features and Whisper transcription. Its default parsing path
  does not call a semantic VLM; semantic fields are `delegated_to_filmind`.
- FilmMind is embedded in the CI backend and runs WeMM-Video-2B only after the user sends the
  FilmSens result (local `.env` has `FILMSENS_AUTO_DOWNSTREAM=true`, meaning automatic downstream
  *after manual send*, not automatic FilmSens push).
- Native Windows GPU environment uses torch `2.9.1+cu128` / torchcodec `0.9.1` /
  transformers `5.2.0`; one real WeMM GPU inference record exists. Missing
  `flash-linear-attention`/`causal-conv1d` means torch fallback; observed inference calls were
  roughly 62–168 seconds, so long-film full understanding remains a long running job. This is
  an implementation/performance limitation, not a general quality evaluation.
- WeMM is not a shot-boundary detector. Authoritative in/out points are FilmSens/OmniShotCut;
  model timestamps are coarse semantic hints only.
- The `cat.mp4` project was inspected as a runtime artifact, not as a new benchmark. Its earlier
  semantic `analysis_status=failed` was a legacy FilmSens responsibility mismatch; after migration
  the 123 parsed shots are `parse_status=completed` and semantic ownership is FilmMind. No full
  123-shot FilmMind quality result is claimed.

## 5. Prioritized backlog

This backlog was reconciled with the local tree and documentation during the 2026-12-17 audit.
Items other than the five completed documentation-governance tasks remain proposals; do not treat
`PROPOSED` as approved commitments. GitHub issue/PR availability was not verified at audit
start; it was re-verified via the GitHub web UI on 2026-12-20 (see §10).

### P0 — Documentation integrity and project control

| ID | Task | Status | Acceptance criteria |
|---|---|---|---|
| DOC-001 | Audit all repository docs against code, tests, migrations and CI | `DONE` | Completed 2026-12-17 in [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md); GitHub API limits explicitly recorded |
| DOC-002 | Establish roadmap as canonical status/backlog index | `DONE` | README/ARCHITECTURE/INDEX link here; see [`README.md`](../README.md) and [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md) |
| DOC-003 | Reconcile README, PRD, Architecture, Components, integration, decisions and operations docs | `DONE` | Existing factual/cross-link corrections listed in audit; PRD requirements and historical decision/evaluation records preserved |
| DOC-004 | Add document ownership/update rules and index | `DONE` | [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md) lists every Markdown document, authority, update trigger and audit rule |
| DOC-005 | Verify completion claims against repository/CI | `DONE` | Current local pytest 116 passed, migration head/tag checked; GitHub Actions/PR/issue state re-verified via web UI 2026-12-20 (CI #24 on `62fe7c4` success; 0 open PRs/issues; unauthenticated API still 403). Unsupported/gap claims recorded in audit and [`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md) |
| DOC-006 | Ratify and record post-v0.8.0 architecture decisions (FilmSens parse-only, manual FilmMind handoff, native-Windows WeMM runtime) | `PROPOSED` | User approval; append a new dated decision without rewriting D-01…D-15; link implementation commits/tests. **No decision is approved by this roadmap edit.** |

### P1 — Evaluation coverage and generalization

| ID | Task | Status | Acceptance criteria |
|---|---|---|---|
| EVAL-001 | Expand shot-boundary benchmark beyond `test.mov` | `PROPOSED` | Diverse manually annotated clips; per-clip and aggregate precision/recall/F1; failure cases |
| EVAL-002 | Expand person-association evaluation | `PROPOSED` | Occlusion, profile faces, similar-looking people, wardrobe/lighting changes, multi-person scenes; false merges, missed links and abstention rate |
| EVAL-003 | Expand cinematic-analysis quality review | `PROPOSED` | Representative clips and rubric for composition, shot size, movement, action, color, emotion, sequence and audiovisual relations |
| EVAL-004 | Evaluate multilingual/difficult-audio transcription | `PROPOSED` | Chinese/English, overlapping speech, music/noise and timestamps; CER/WER and timestamp error |
| EVAL-005 | Establish reproducible benchmark manifests | `PROPOSED` | Asset hash, annotations, model revision, prompt/config, software version, execution ID and metric script recorded |

### P1 — Product workflow and analysis quality

| ID | Task | Status | Acceptance criteria |
|---|---|---|---|
| PROD-001 | Review FilmSens-to-FilmMind handoff | `DONE` | Existing contract validation/versioning/provenance/idempotency/failure paths verified by `test_filmsens_handoff.py` and commits `6bcc37f`/`4d50f22`; current manual boundary documented in ARCHITECTURE/FILMSENS_INTEGRATION |
| PROD-002 | Improve evidence navigation and review | `PROPOSED` | Report claim links to timecode, shot, frame/audio evidence and execution; corrections remain append-only |
| PROD-003 | Improve Sequence grouping | `PROPOSED` | Evaluated against manual labels; ambiguous boundaries remain explicit |
| PROD-004 | Improve audiovisual source attribution | `PROPOSED` | Temporal overlap distinguished from visible-source evidence; unsupported attribution remains `unknown` |
| PROD-005 | Review report usefulness for film-analysis workflows | `PROPOSED` | Report structure, navigation and export validated against representative use cases |

### P2 — Model and runtime strategy

| ID | Task | Status | Acceptance criteria |
|---|---|---|---|
| MODEL-001 | Evaluate dedicated ASR alternatives | `PROPOSED` | Reproducible local benchmark; language coverage, timestamps, VRAM, throughput and license documented |
| MODEL-002 | Evaluate larger VLMs (9B/35B class, if relevant) | `PROPOSED` | Quality, latency, VRAM/RAM, context and throughput measured on identical inputs; no parameter-count assumptions |
| MODEL-003 | Evaluate serving/concurrency strategy | `PROPOSED` | Compare in-process serialized inference with isolated service only when evidence justifies it |
| MODEL-004 | Improve model/prompt regression tests | `PROPOSED` | Model, prompt or adapter changes trigger benchmark comparisons and preserve previous results |
| MODEL-005 | Evaluate/accelerate WeMM on native Windows (fast-path kernels or approved alternative serving path) | `PROPOSED` | Reproducible before/after latency per call and per short project, GPU memory, output parity, failure recovery; no dependency upgrade without approval |

### P2 — Engineering and operations

| ID | Task | Status | Acceptance criteria |
|---|---|---|---|
| OPS-001 | Validate real GPU OOM/recovery in controlled test | `PROPOSED` | Cleanup, error context, retry and output integrity verified safely |
| OPS-002 | Validate long-form media beyond synthetic pipeline tests | `PROPOSED` | Representative long media, resource envelope, cancellation, resume and output integrity documented |
| OPS-003 | Review observability/support diagnostics | `PROPOSED` | Failures diagnosable without unnecessary exposure of secrets/media |
| OPS-004 | Validate install/update on clean machine | `PROPOSED` | Clean install and upgrade walkthrough succeeds using documented instructions |
| OPS-005 | Make environment-check tooling platform-aware and version-current | `PROPOSED` | `scripts/environment_check.py` reports truthful Windows/WSL dependency/path checks; current hard-coded `/usr/bin` and torch `2.10` expectations are documented in audit; no code changed in this task |
| OPS-006 | Revalidate operational evidence on current native Windows stack | `PROPOSED` | Re-run backup/restore, stress, cancellation and controlled GPU OOM with recorded environment/commit; current audit only ran pytest/migration-head inspection |
| REL-001 | Prepare a new release sign-off for post-v0.8.0 Windows/FilmSens/FilmMind work | `PROPOSED` | User-approved version/date/commit, fresh CI and local gates, updated release record/tag; historical `RELEASE_CHECKLIST.md` remains the v0.8.0 record |

### P3 — Longer-term options (not committed)

- Optional cloud-model adapter, disabled by default and subject to explicit privacy/product approval.
- Vector search (pgvector or alternative) only when a defined retrieval use case justifies it.
- Distributed task queue only when measured concurrency exceeds the current single-machine process model.
- External production/creative-application integrations only after core analysis and review workflows are stable and explicitly prioritized.

## 6. Milestones

### M0 — Documentation and backlog reconciliation

**Status: `DONE` (documentation-only, 2026-12-17) — accepted by the user on 2026-12-20 and published in this documentation commit.**

Deliverables:
1. `docs/DEVELOPMENT_ROADMAP.md` — audited roadmap.
2. `docs/DOCUMENTATION_INDEX.md` — document map, authority, ownership and update triggers.
3. `docs/DOCUMENTATION_AUDIT.md` — discrepancies and corrections.
4. Updated `README.md` — concise status and canonical links.
5. Necessary factual/cross-link corrections in relevant docs.
6. A proposed next milestone plan, not automatically approved.

Acceptance:
- All Markdown docs inventoried.
- Implementation claims checked against code/tests or marked reported/unverified.
- PRD requirements mapped to implementation evidence or a gap/deferral.
- Historical evaluations and decisions preserved.
- No code, schema, dependency, model, media or runtime behavior changed.
- No unresolved decision silently made.
- Final report lists changed files, discrepancies, checks and remaining decisions.

**Completion evidence:** the deliverables listed above exist in the working tree; the detailed
results, unresolved decisions and commands actually run are in
[`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md). No code/schema/dependency/model/media/runtime
change was made by this audit. User acceptance on 2026-12-20 covers the M0 deliverables only;
it does not approve DOC-006, the proposed backlog items or M1–M3.

### M1 — Benchmark and quality baseline

**Status: `PROPOSED`.** Start only after M0 is accepted and benchmark scope approved. Prioritize representative benchmark design before changing models/prompts.

### M2 — Targeted quality improvements

**Status: `PROPOSED`.** Select one or two high-impact failure modes based on M1 evidence. Require reproducible before/after evaluation and regression tests.

### M3 — Product workflow refinement

**Status: `PROPOSED`.** Use reviewer feedback and real analysis sessions to prioritize evidence navigation, handoff, review, sequence organization and report usability.

## 7. Requirement-to-evidence traceability

The audited requirement-to-code/test/evaluation table lives in
[`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md). It covers every PRD `FR-*` and
`NFR-*` identifier, distinguishes implemented mechanisms from quality evidence, and leaves
unimplemented or unverified requirements as `PROPOSED` / `NEEDS_REVALIDATION`. Its columns are:

| Field | Required content |
|---|---|
| Requirement ID | Stable PRD FR/NFR identifier |
| Summary | Short requirement description |
| Implementation | Code module/API/UI location |
| Test | Automated test or manual procedure |
| Evaluation | Benchmark/report if quality-sensitive |
| Status | `DONE`, `IN_PROGRESS`, `PLANNED`, `DEFERRED`, `BLOCKED`, `NEEDS_REVALIDATION` |
| Gap/decision | Remaining limitation or decision reference |

A feature is not `DONE` merely because an endpoint or UI control exists. Functional implementation, tests and quality evidence are distinct.

## 8. Document map

Paths below were checked in the repository on 2026-12-17. Detailed ownership, authority and update
rules are maintained in [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md).

| Document | Authority / purpose | Update trigger |
|---|---|---|
| `README.md` | Public overview, quick start, navigation | User-facing capability/setup/status changes |
| `docs/DEVELOPMENT_ROADMAP.md` | Canonical status, backlog and milestones | Accepted task/milestone status changes |
| `docs/PRD.md` | Product scope and requirements | Product scope/requirement changes |
| `docs/ARCHITECTURE.md` | Current architecture and data flow | Component/deployment/data-flow changes |
| `docs/COMPONENTS.md` | Component responsibilities and boundaries | FilmSens/FilmMind boundary or naming changes |
| `docs/FILMSENS_INTEGRATION.md` | FilmSens handoff contract | Handoff schema/protocol changes |
| `docs/TECHNICAL_DECISIONS.md` | Approved decisions and history | Decision approved/superseded/reversed |
| `docs/CINEMATIC_ANALYSIS.md` | Analysis contracts, schemas, evidence and confidence | Analysis behavior/schema changes |
| `docs/*_EVALUATION.md`, `docs/CINEMATIC_QUALITY.md` | Experiment methods, results and limitations | New evaluation/implementation changes |
| `docs/INSTALL*.md` | Installation and environment setup | Dependency/platform/startup changes |
| `docs/BACKUP.md` | Backup and recovery | Data layout/backup implementation changes |
| `docs/RELEASE_CHECKLIST.md` | Release gates and sign-off | Release criteria/execution changes |
| `docs/BASELINE_AUDIT.md` | Historical baseline snapshot | Normally immutable; dated addendum only |
| `docs/DOCUMENTATION_INDEX.md` | Document map, authority, owner, update trigger | Documents added/retired or responsibilities change |
| `docs/DOCUMENTATION_AUDIT.md` | Dated audit evidence, conflicts and decisions | New audit; historical findings preserved |
| `docs/REQUIREMENT_TRACEABILITY.md` | PRD requirement → implementation/test/evaluation/gap | Requirement status or evidence changes |
| `components/filmsens/README.md` | FilmSens operating guide and current component boundary | FilmSens commands/behavior change |
| `components/filmsens/progress.md` | Historical original FilmSens engineering log | Preserve as history; dated addendum only |
| `tests/fixtures/MANIFEST.md` | Historical fixture/evaluation inventory and hashes | Fixture inventory changes; not current status |
| `.github/workflows/ci.yml`, `.github/pull_request_template.md` | Automated gates and PR checks | Workflow/process changes |

## 9. Documentation maintenance rules

1. One canonical home per fact; link rather than duplicate long explanations.
2. README stays concise and links to detailed documents.
3. Roadmap tracks status, not implementation detail.
4. PRD describes intended product behavior; record implementation gaps instead of deleting requirements.
5. Technical decisions are append-only history; supersede with a new decision and rationale.
6. Evaluation reports are immutable evidence snapshots; new experiments create new reports/addenda.
7. Historical audits remain historical.
8. Every `DONE` has code/test evidence; quality claims also need evaluation evidence.
9. Every proposed task has acceptance criteria.
10. No undocumented scope expansion; integrations, cloud, queues and major dependencies require explicit decisions.
11. Update docs in the same PR as implementation.
12. Record last audit date, branch and commit.

## 10. Change log

| Date | Version | Change |
|---|---|---|
| 2026-12-17 | 0.1 | Initial roadmap drafted from repository-reported Phase 0–8 status and existing evaluation/decision records. Requires repository audit and user approval. |
| 2026-12-17 | 0.2 | Repository-audited draft: current local tests/migrations/tag/runtime checked; statuses qualified; documentation-governance backlog marked done; new proposed follow-ups for decision ratification, Windows performance, environment checks, operational revalidation and release; historical evidence preserved. User acceptance still pending. |
| 2026-12-20 | 0.3 | M0 accepted by the user. Acceptance covers the M0 documentation deliverables only; DOC-006, proposed backlog items and M1–M3 remain `PROPOSED`/unapproved. |
| 2026-12-20 | 0.4 | GitHub Actions / PR / issue state re-verified via GitHub web UI after the 2026-12-17 audit: CI #24 on `62fe7c4` succeeded; 0 open PRs (7 closed); 0 open/closed issues. Unauthenticated API still returned HTTP 403 and `gh` is absent, so this is web-UI evidence only; no task status was upgraded on this basis. |

### Audit metadata

- **Audited branch:** `main` (no branch created/switched because the supplied roadmap made the worktree dirty; instruction forbids switching on user changes)
- **Audited commit:** `dc8ce28fd995ce8401ec32eb7d967a99ebaca8dd` (HEAD and `origin/main` at audit start)
- **Working tree:** pre-audit only `?? docs/DEVELOPMENT_ROADMAP.md` (the user-supplied starting roadmap); post-audit documentation changes only, uncommitted by instruction
- **Audit date:** 2026-12-17
- **Test command/result:** `TEST_DATABASE_URL=postgresql+psycopg://dengyu@127.0.0.1:5432/cinematic_intelligence_test .venv\Scripts\python.exe -m pytest backend\tests -o addopts='' -q` → `116 passed, 2 warnings in 123.55s` (exit 0)
- **Migration evidence:** `.venv\Scripts\python.exe -m alembic -c backend\alembic.ini heads` → `b7c1d9e2f4a6 (head)`; only inspected, no migration executed
- **CI status:** local pytest passed; GitHub Actions/PR/issue state **not verified at audit start** (`gh` absent; unauthenticated GitHub API returned HTTP 403 rate-limit) — **re-verified 2026-12-20 via GitHub web UI:** CI #24 on `62fe7c4` succeeded, 0 open PRs (7 closed), 0 open/closed issues; API still 403
- **Documents inventoried:** 21 Markdown inputs before creating index/audit/traceability (20 tracked + supplied untracked roadmap); full list in [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md)
- **Open discrepancies:** see [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md) — historical release vs current Windows baseline, environment_check assumptions, unratified post-tag architecture decisions, quality/generalization and operational revalidation gaps
- **User approval:** M0 audited draft accepted 2026-12-20; still pending for the proposed backlog items and ratification of new architecture decisions; no approval inferred
