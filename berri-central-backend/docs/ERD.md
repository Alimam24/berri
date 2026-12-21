# Central database (ERD)

PostgreSQL, database `berri_central`, owned only by the Central Backend. Created by the Alembic
migrations 0001 and 0002. All cross-service ids are UUIDs; challenge ids
are stable strings shared with the Paths.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "logs in with"
    users ||--o{ child_guardians : "is guardian in"
    children ||--o{ child_guardians : "has"
    children ||--o{ activity_sessions : "does"
    challenges ||--o{ activity_sessions : "is played in"
    activity_sessions ||--o{ executions : "contains"
    children ||--o{ executions : "for"
    activity_sessions ||--o{ session_events : "queues"
    executions ||--o{ progress_records : "records"
    executions ||--o| results : "produces"
    children ||--o{ results : "has"
    activity_sessions ||--o{ results : "summarised in"
    challenges ||--o{ results : "about"
    results ||--o{ progress_records : "reports"
    children ||--o{ progress_records : "progresses in"

    users {
        uuid id PK
        string email UK "lower-case"
        string password_hash "argon2id"
        string role "parent | admin"
        string display_name
        bool is_active
        timestamptz created_at
        timestamptz updated_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        uuid family_id "one login"
        string token_hash UK "sha-256"
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz created_at
    }
    children {
        uuid id PK
        string display_name "first name or nickname"
        jsonb profile "fields the Paths need"
        timestamptz created_at
        timestamptz updated_at
    }
    child_guardians {
        uuid child_id PK, FK
        uuid user_id PK, FK
        string relationship "owner | guardian"
        timestamptz created_at
    }
    challenges {
        string id PK "e.g. p2.river"
        string path "path_1 | path_2 | path_3"
        string title
        int version
        bool is_active
        int sort_order
        jsonb path_metadata "Path-specific"
        timestamptz created_at
        timestamptz updated_at
    }
    activity_sessions {
        uuid id PK
        uuid child_id FK
        string path
        string challenge_id FK
        string status "active | completed | cancelled | expired"
        jsonb session_metadata
        timestamptz started_at
        timestamptz last_activity_at
        timestamptz ended_at
        string last_lifecycle_event
        bool lifecycle_delivered
    }
    executions {
        uuid id PK
        uuid request_id UK "idempotency key"
        uuid correlation_id
        uuid session_id FK
        uuid child_id FK
        string path
        string challenge_id FK
        string status "accepted | processing | completed | failed"
        string input_digest "sha-256; input itself not stored"
        string path_execution_id "the Path's id"
        int dispatch_attempts
        jsonb error
        timestamptz created_at
        timestamptz updated_at
        timestamptz completed_at
    }
    results {
        uuid id PK
        uuid child_id FK
        uuid session_id FK
        uuid execution_id FK, UK
        string challenge_id FK
        string path
        string kind "activity_summary | assessment_summary | ..."
        jsonb summary "Path-specific"
        timestamptz recorded_at
    }
    progress_records {
        uuid id PK
        uuid child_id FK
        string path
        string objective
        string level
        float score
        jsonb details
        uuid result_id FK
        timestamptz recorded_at
    }
```

## Constraints worth knowing

| Rule | How it is enforced |
|---|---|
| One account per email | unique `users.email` (stored lower-case) |
| One active session per child and Path | partial unique index `uq_activity_sessions_one_active` (`WHERE status = 'active'`) |
| A request runs once | unique `executions.request_id` |
| One result per execution | unique `results.execution_id` |
| Valid Paths, statuses, roles | `CHECK` constraints on every such column |
| Deleting a child removes their platform records | `ON DELETE CASCADE` from `children` |
| Challenges are never deleted while referenced | `ON DELETE RESTRICT`; deactivate with `is_active` instead |

Indexes cover every foreign key used in lookups, plus `(child_id, started_at)` on sessions,
`(child_id, recorded_at)` on results and `(child_id, path, objective)` on progress.

Migration 0002 also adds poll scheduling and the action identifier to executions. The deletions table retains owner and child UUIDs independently of the cascade, remaining services, retry time and completion time. Legacy progress rows without an unambiguous result link keep a null execution ID.
