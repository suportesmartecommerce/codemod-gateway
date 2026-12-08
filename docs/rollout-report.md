# Pilot rollout report (simulated data)

| Week | Prompt | Validation | Teams | Devs | Requests | Raw malformed rate | Malformed caught | **Malformed returned** | Acceptance | PRs/dev/week |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-W32 | int-v3 | shadow | 2 | 6 | 140 | 2.9% | 3 | **1** | 67.9% | 4.17 |
| 2026-W33 | int-v4 | shadow | 2 | 7 | 170 | 16.5% | 0 | **28** | 70.0% | 4.14 |
| 2026-W34 | int-v3 | enforced | 2 | 7 | 160 | 3.7% | 6 | **0** | 98.8% | 4.00 |
| 2026-W35 | int-v3 | enforced | 3 | 11 | 260 | 1.5% | 4 | **0** | 100.0% | 4.18 |
| 2026-W36 | int-v3 | enforced | 3 | 14 | 340 | 1.2% | 4 | **0** | 100.0% | 4.07 |
| 2026-W37 | int-v3 | enforced | 4 | 19 | 470 | 2.1% | 10 | **0** | 100.0% | 4.21 |
| 2026-W38 | int-v3 | enforced | 5 | 24 | 610 | 0.7% | 4 | **0** | 100.0% | 4.12 |
| 2026-W39 | int-v3 | enforced | 6 | 29 | 780 | 0.8% | 6 | **0** | 100.0% | 4.17 |

## Headline

- Adoption: 6 -> 29 developers, 2 -> 6 teams.
- Malformed outputs returned to developers in the last week: **0** (peak: 28).
- Velocity held steady: 4.00-4.21 merged PRs per developer per week.
