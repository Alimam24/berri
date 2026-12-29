# Recommendation history and parent feedback

Central checks the guardian relationship on every request. The child owner can set or clear `age_years` through the child PATCH API. The mobile app offers age entry on the parent dashboard. The profile stores a nullable age in completed years (1–17), and the parent can update it as the child ages. Eligible catalogue activities currently cover ages 9–12.

| Endpoint under `/api/v1/children/{child_id}` | Behavior |
| --- | --- |
| `POST /recommendation-requests` | Send a client-generated `client_request_id` and optional `top_k`. Completed batches return 200, including empty results. An active reservation returns 202. |
| `GET /recommendation-requests` | List authorized history newest first, with `limit` and `offset`. |
| `GET /recommendation-requests/{request_id}` | Read a saved batch and its stable item UUIDs and completion status. |
| `GET /recommendations?top_k=5` | Generate a fresh persisted batch and return the legacy recommendation shape. |
| `POST /recommendations/{recommendation_id}/completion-feedback` | Send `submission_id`, `completed`, and, for an explicit completion, `feedback` with integer `usefulness_rating` and `child_engagement_rating` (1–5) and optional `comments`. First acceptance returns 201 and identical replay returns 200. |

Central reserves each client request UUID per child and binds it to the original requester and top_k. It freezes measured observations and their provenance, age, target, and exclusions. Completed requests replay the stored result. Failed Path calls record a safe error code and replay that failure. A new request UUID generates a fresh result. An interrupted reservation can be reclaimed after its five-minute lease and retains the original inputs. Child deletion cascades through all four lifecycle tables.

Viewing activity details does not write a completion. An incomplete submission accepts no feedback and writes nothing. Completion and feedback commit together. Until the configured cooldown expires, a new generation excludes that activity and another recommendation item for the same activity cannot be completed. At the exact expiry timestamp it is eligible again. Earlier batches retain their activity snapshots.

## Canonical measurements

The approved [registry](../contracts/skill-registry.json) maps SK01–SK03 in order to Path 1 SK1 C1–C3 (recognizing perspectives, accepting differences, and responding respectfully), and SK04–SK06 to SK2 C1–C3 (supporting a shared goal, doing one's part, and helping teammates). SK07 maps to `skill.problem_solving`, the existing Path 2 aggregate based on each of the five challenges' last successfully evaluated attempt. The drawing-task aggregate is a proxy for the catalogue's broader problem-solving skill.

Central uses the latest valid, execution-linked skill observations from `progress_records`. A measured zero contributes to the gap. An absent score stays unassessed. Completion percentage and stars remain progression metrics. Path 2 emits the aggregate at the fifth completion when its objective is configured. Earlier children with no aggregate retain their Path 1 measurements and have SK07 unassessed.

The original prototype database remains an archive. Migration `0003` adds nullable child age and the four lifecycle tables to Central without importing legacy prototype records.
