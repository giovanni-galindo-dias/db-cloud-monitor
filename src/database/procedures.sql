-- ============================================================
-- DB CLOUD MONITOR — Stored Procedures & Triggers
-- Lógica de negócio em nível de banco de dados
-- Compatível com SQLite (local) | Equivalente PL/SQL no Oracle
-- Autor: Giovanni Galindo Dias
-- ============================================================

-- ------------------------------------------------------------
-- TRIGGER: auto_open_incident
-- Abre incidente automaticamente quando health check é crítico
-- Oracle equivalente: CREATE OR REPLACE TRIGGER trg_auto_incident
-- ------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_auto_incident
AFTER INSERT ON health_checks
WHEN NEW.status IN ('critical', 'unreachable')
BEGIN
    INSERT INTO incidents (
        ticket_id,
        database_id,
        title,
        description,
        severity,
        status,
        sla_minutes,
        assigned_to
    )
    SELECT
        'INC' || printf('%07d', (SELECT COALESCE(MAX(id), 0) + 1 FROM incidents)),
        NEW.database_id,
        CASE NEW.status
            WHEN 'unreachable' THEN '[AUTO] Banco inacessível — ' || d.name
            WHEN 'critical'    THEN '[AUTO] Status crítico detectado — ' || d.name
        END,
        'Incidente aberto automaticamente pelo monitor. Status: ' || NEW.status 
            || ' | CPU: ' || COALESCE(CAST(NEW.cpu_usage_pct AS TEXT), 'N/A') || '%'
            || ' | Mem: ' || COALESCE(CAST(NEW.memory_usage_pct AS TEXT), 'N/A') || '%'
            || ' | Resposta: ' || COALESCE(CAST(NEW.response_time_ms AS TEXT), 'N/A') || 'ms',
        CASE NEW.status
            WHEN 'unreachable' THEN 'P1'
            WHEN 'critical'    THEN 'P2'
        END,
        'open',
        CASE NEW.status
            WHEN 'unreachable' THEN 60
            WHEN 'critical'    THEN 240
        END,
        'on-call-team'
    FROM databases d
    WHERE d.id = NEW.database_id
      -- Só abre se não houver incidente aberto para este banco
      AND NOT EXISTS (
          SELECT 1 FROM incidents i
          WHERE i.database_id = NEW.database_id
            AND i.status IN ('open', 'in_progress')
      );

    -- Registra no audit log
    INSERT INTO audit_log (event_type, entity_type, entity_id, description)
    VALUES (
        'incident_auto_opened',
        'health_check',
        NEW.id,
        'Incidente automático criado para status: ' || NEW.status
    );
END;

-- ------------------------------------------------------------
-- TRIGGER: check_sla_breach
-- Marca incidentes com SLA estourado ao atualizar status
-- ------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_check_sla_breach
AFTER UPDATE OF status ON incidents
WHEN NEW.status IN ('resolved', 'closed') AND NEW.resolved_at IS NOT NULL
BEGIN
    UPDATE incidents
    SET sla_breached = CASE
        WHEN CAST((julianday(NEW.resolved_at) - julianday(NEW.opened_at)) * 1440 AS INTEGER) > NEW.sla_minutes
        THEN 1
        ELSE 0
    END
    WHERE id = NEW.id;

    INSERT INTO audit_log (event_type, entity_type, entity_id, description)
    VALUES (
        'incident_resolved',
        'incident',
        NEW.id,
        'Incidente ' || NEW.ticket_id || ' resolvido. Status SLA: ' ||
        CASE
            WHEN CAST((julianday(NEW.resolved_at) - julianday(NEW.opened_at)) * 1440 AS INTEGER) > NEW.sla_minutes
            THEN 'ESTOURADO'
            ELSE 'DENTRO DO PRAZO'
        END
    );
END;

-- ------------------------------------------------------------
-- TRIGGER: audit_incident_changes
-- Rastreabilidade de mudanças em incidentes
-- ------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_audit_incident_update
AFTER UPDATE OF status, assigned_to ON incidents
BEGIN
    INSERT INTO audit_log (event_type, entity_type, entity_id, description)
    VALUES (
        'incident_updated',
        'incident',
        NEW.id,
        'Incidente ' || NEW.ticket_id || 
        ' atualizado: status=' || OLD.status || '->' || NEW.status ||
        CASE 
            WHEN OLD.assigned_to != NEW.assigned_to 
            THEN ' | responsável=' || OLD.assigned_to || '->' || NEW.assigned_to
            ELSE ''
        END
    );
END;

-- ------------------------------------------------------------
-- INSERT: SLA Rules (dados de referência)
-- P1=missão crítica, P2=alto, P3=médio, P4=baixo
-- ------------------------------------------------------------
INSERT OR IGNORE INTO sla_rules 
    (severity, environment, response_minutes, resolution_minutes, description)
VALUES
    ('P1', 'production',   15,   60,  'Crítico - Sistema inacessível em produção'),
    ('P1', 'staging',      30,  120,  'Crítico - Sistema inacessível em staging'),
    ('P2', 'production',   30,  240,  'Alto - Degradação severa em produção'),
    ('P2', 'staging',      60,  480,  'Alto - Degradação em staging'),
    ('P3', 'production',   60,  480,  'Médio - Impacto parcial em produção'),
    ('P3', 'staging',     120,  960,  'Médio - Impacto parcial em staging'),
    ('P4', 'production',  120, 1440,  'Baixo - Impacto mínimo'),
    ('P4', 'staging',     240, 2880,  'Baixo - Impacto mínimo staging');
