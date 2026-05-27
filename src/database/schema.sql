-- ============================================================
-- DB CLOUD MONITOR — Schema SQL
-- Compatível com: SQLite (local), PostgreSQL e Oracle (produção)
-- Autor: Giovanni Galindo Dias
-- ============================================================

-- ------------------------------------------------------------
-- TABELA: databases
-- Registra os bancos de dados monitorados
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS databases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    host        TEXT NOT NULL,
    port        INTEGER NOT NULL DEFAULT 5432,
    db_type     TEXT NOT NULL CHECK(db_type IN ('oracle', 'postgresql', 'sqlite')),
    environment TEXT NOT NULL CHECK(environment IN ('production', 'staging', 'development')),
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active   INTEGER NOT NULL DEFAULT 1
);

-- ------------------------------------------------------------
-- TABELA: health_checks
-- Armazena cada verificação de saúde do banco
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS health_checks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    database_id     INTEGER NOT NULL REFERENCES databases(id),
    checked_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status          TEXT NOT NULL CHECK(status IN ('healthy', 'degraded', 'critical', 'unreachable')),
    response_time_ms INTEGER,
    cpu_usage_pct   REAL,
    memory_usage_pct REAL,
    active_connections INTEGER,
    max_connections    INTEGER,
    disk_usage_pct  REAL,
    details         TEXT  -- JSON com informações extras
);

-- ------------------------------------------------------------
-- TABELA: slow_queries
-- Rastreia queries lentas identificadas durante o monitoramento
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS slow_queries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    database_id     INTEGER NOT NULL REFERENCES databases(id),
    captured_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    query_text      TEXT NOT NULL,
    execution_time_ms INTEGER NOT NULL,
    rows_examined   INTEGER,
    rows_returned   INTEGER,
    user_name       TEXT,
    status          TEXT DEFAULT 'open' CHECK(status IN ('open', 'analyzed', 'optimized', 'ignored')),
    optimization_notes TEXT
);

-- ------------------------------------------------------------
-- TABELA: incidents
-- Gerenciamento de incidentes (espelho do ServiceNow)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS incidents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id       TEXT NOT NULL UNIQUE,  -- ex: INC0001234
    database_id     INTEGER NOT NULL REFERENCES databases(id),
    title           TEXT NOT NULL,
    description     TEXT,
    severity        TEXT NOT NULL CHECK(severity IN ('P1', 'P2', 'P3', 'P4')),
    status          TEXT NOT NULL DEFAULT 'open'
                        CHECK(status IN ('open', 'in_progress', 'resolved', 'closed')),
    opened_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    assigned_to     TEXT,
    resolved_at     TIMESTAMP,
    resolution_notes TEXT,
    -- SLA em minutos por severidade: P1=60, P2=240, P3=480, P4=1440
    sla_minutes     INTEGER NOT NULL,
    sla_breached    INTEGER DEFAULT 0
);

-- ------------------------------------------------------------
-- TABELA: sla_rules
-- Define os SLAs por severidade e ambiente
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sla_rules (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    severity        TEXT NOT NULL,
    environment     TEXT NOT NULL,
    response_minutes INTEGER NOT NULL,   -- Tempo para primeiro atendimento
    resolution_minutes INTEGER NOT NULL, -- Tempo para resolução
    description     TEXT,
    UNIQUE(severity, environment)
);

-- ------------------------------------------------------------
-- TABELA: audit_log
-- Rastreabilidade completa de todas as operações
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_time  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    event_type  TEXT NOT NULL,  -- 'incident_opened', 'health_check', 'query_captured', etc.
    entity_type TEXT,           -- 'incident', 'database', 'query'
    entity_id   INTEGER,
    actor       TEXT DEFAULT 'monitor_service',
    description TEXT,
    metadata    TEXT            -- JSON
);

-- ------------------------------------------------------------
-- ÍNDICES para performance
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_health_checks_database_id 
    ON health_checks(database_id);

CREATE INDEX IF NOT EXISTS idx_health_checks_checked_at 
    ON health_checks(checked_at DESC);

CREATE INDEX IF NOT EXISTS idx_health_checks_status 
    ON health_checks(status);

CREATE INDEX IF NOT EXISTS idx_incidents_status 
    ON incidents(status);

CREATE INDEX IF NOT EXISTS idx_incidents_severity 
    ON incidents(severity);

CREATE INDEX IF NOT EXISTS idx_incidents_opened_at 
    ON incidents(opened_at DESC);

CREATE INDEX IF NOT EXISTS idx_slow_queries_database_id 
    ON slow_queries(database_id);

CREATE INDEX IF NOT EXISTS idx_audit_log_event_time 
    ON audit_log(event_time DESC);

-- ------------------------------------------------------------
-- VIEWS para relatórios e dashboards
-- ------------------------------------------------------------

-- View: saúde atual de cada banco (último check)
CREATE VIEW IF NOT EXISTS vw_current_health AS
SELECT 
    d.id            AS database_id,
    d.name          AS database_name,
    d.db_type,
    d.environment,
    hc.status,
    hc.response_time_ms,
    hc.cpu_usage_pct,
    hc.memory_usage_pct,
    hc.active_connections,
    hc.disk_usage_pct,
    hc.checked_at   AS last_check
FROM databases d
LEFT JOIN health_checks hc ON hc.id = (
    SELECT id FROM health_checks 
    WHERE database_id = d.id 
    ORDER BY checked_at DESC 
    LIMIT 1
)
WHERE d.is_active = 1;

-- View: resumo de incidentes com SLA
CREATE VIEW IF NOT EXISTS vw_incidents_summary AS
SELECT
    i.ticket_id,
    d.name          AS database_name,
    i.title,
    i.severity,
    i.status,
    i.opened_at,
    i.resolved_at,
    i.sla_minutes,
    i.sla_breached,
    CASE 
        WHEN i.resolved_at IS NOT NULL 
        THEN CAST((julianday(i.resolved_at) - julianday(i.opened_at)) * 1440 AS INTEGER)
        ELSE CAST((julianday('now') - julianday(i.opened_at)) * 1440 AS INTEGER)
    END             AS elapsed_minutes,
    i.assigned_to
FROM incidents i
JOIN databases d ON d.id = i.database_id;

-- View: métricas de SLA por período
CREATE VIEW IF NOT EXISTS vw_sla_metrics AS
SELECT
    severity,
    COUNT(*)                                    AS total_incidents,
    SUM(CASE WHEN status IN ('resolved','closed') THEN 1 ELSE 0 END) AS resolved,
    SUM(sla_breached)                           AS sla_breaches,
    ROUND(
        100.0 * (COUNT(*) - SUM(sla_breached)) / COUNT(*), 2
    )                                           AS sla_compliance_pct,
    ROUND(AVG(
        CASE WHEN resolved_at IS NOT NULL
        THEN (julianday(resolved_at) - julianday(opened_at)) * 1440
        END
    ), 1)                                       AS avg_resolution_minutes
FROM incidents
GROUP BY severity;

-- View: queries lentas por banco (top 10)
CREATE VIEW IF NOT EXISTS vw_top_slow_queries AS
SELECT
    d.name          AS database_name,
    sq.query_text,
    sq.execution_time_ms,
    sq.rows_examined,
    sq.rows_returned,
    sq.captured_at,
    sq.status
FROM slow_queries sq
JOIN databases d ON d.id = sq.database_id
ORDER BY sq.execution_time_ms DESC
LIMIT 10;
