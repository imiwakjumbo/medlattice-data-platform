# ADR-011 — Design tokens: reconciling the two palettes in Stage 06

**Status:** Interpreted

## Context

Stage 06 lists an application palette (navy `#183153`, teal `#087E8B`, background `#F7F9FC`) and, in a
later dated section, the approved brand direction (blue `#0757B7`, teal `#00A8A0`, canvas `#F6FAFC`,
ink `#123044`, muted `#64748B`). The brand guideline states these are design proposals, not sampled
authoritative values.

## Decision

| Role | Token | Value | Source |
|---|---|---|---|
| Brand / primary action | `--color-brand` | `#0757B7` | Brand guidelines |
| Accent / active state | `--color-accent` | `#00A8A0` | Brand guidelines |
| Page background | `--color-canvas` | `#F6FAFC` | Brand guidelines |
| Surface | `--color-surface` | `#FFFFFF` | Both |
| Primary text | `--color-ink` | `#123044` | Brand guidelines |
| Secondary text | `--color-muted` | `#64748B` | Both |
| Border | `--color-border` | `#D8E1EB` | Stage 06 design system |
| Success | `--color-success` | `#18794E` | Stage 06 |
| Warning | `--color-warning` | `#9A6700` | Stage 06 |
| Error | `--color-error` | `#B42318` | Both |

The brand guideline palette governs brand and accent colours because it is the dated, approved direction.
Status colours are never the only indicator: every status also has a text label and an icon. Typography
uses the system sans-serif stack with no external font dependency. The approved logo raster is used
unchanged from `web/public/brand/`.
