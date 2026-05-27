"""
DB Cloud Monitor — Seed de Dados
Popula o banco com dados realistas para demonstração.

Uso: python scripts/seed_data.py

Autor: Giovanni Galindo Dias
"""

import sys
import os
import random
import json
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from database.connection import db


DATABASES = [
    ("oracle-prod-odonto", "10.0.1.10", 1521, "oracle", "production"),
    ("oracle-prod-boletos", "10.0.1.11", 1521, "oracle", "production"),
    ("postgresql-staging", "10.0.2.10", 5432, "postgresql", "staging"),
    ("sqlite-dev-local", "localhost", 5432, "sqlite", "development"),
]

INCIDENTS_DATA = [
    ("oracle-prod-odonto", "P1", "resolved", "Banco inacessível após deploy emergencial",
     "Rollback aplicado, serviço restaurado em 45 min", 60),
    ("oracle-prod-odonto", "P2", "resolved", "Degradação severa — queries > 5s",
     "Índice faltante identificado via EXPLAIN PLAN e criado", 240),
    ("oracle-prod-boletos", "P2", "in_progress", "Processo de OCR falhando em lote noturno",
     None, 240),
    ("oracle-prod-odonto", "P3", "resolved", "Relatório financeiro com dados inconsistentes",
     "Inconsistência de dados corrigida via script PL/SQL", 480),
    ("postgresql-staging", "P3", "open", "Timeout em query de auditoria",
     None, 480),
    ("oracle-prod-boletos", "P4", "resolved", "Lentidão em relatório de inadimplência",
     "Query reescrita com CTE e índice composto", 1440),
    ("oracle-prod-odonto", "P1", "resolved", "Falha em procedure de faturamento mensal",
     "Bug em cursor PL/SQL corrigido e reprocessamento executado", 60),
    ("oracle-prod-odonto", "P2", "resolved", "Alto consumo de CPU — 92%",
     "Query sem índice identificada, otimização aplicada", 240),
]


def seed_databases():
    print("📦 Inserindo bancos de dados...")
    for name, host, port, db_type, env in DATABASES:
        db.execute_write("""
            INSERT OR IGNORE INTO databases (name, host, port, db_type, environment)
            VALUES (?, ?, ?, ?, ?)
        """, (name, host, port, db_type, env))
    print(f"   ✓ {len(DATABASES)} bancos cadastrados")


def seed_health_checks():
    print("💓 Gerando histórico de health checks (últimas 48h)...")
    databases = db.execute_query("SELECT id, environment FROM databases")
    total = 0

    for row in databases:
        db_id = row["id"]
        env = row["environment"]
        load = random.uniform(0.2, 0.6)

        for minutes_ago in range(48 * 60, 0, -2):  # A cada 2 minutos
            ts = datetime.now() - timedelta(minutes=minutes_ago)
            load = max(0.1, min(0.98, load + random.uniform(-0.05, 0.06)))

            rt = int(50 + load * 2000 + random.uniform(-20, 80))
            cpu = round(load * 90 + random.uniform(-5, 8), 1)
            mem = round(35 + load * 55 + random.uniform(-3, 5), 1)
            disk = round(25 + load * 55, 1)
            active = int(load * 180)

            if rt > 4000 or cpu > 94:
                status = "critical"
            elif rt > 1500 or cpu > 80 or mem > 88:
                status = "degraded"
            else:
                status = "healthy"

            db.execute_write("""
                INSERT INTO health_checks 
                    (database_id, checked_at, status, response_time_ms,
                     cpu_usage_pct, memory_usage_pct, active_connections,
                     max_connections, disk_usage_pct, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                db_id, ts.strftime("%Y-%m-%d %H:%M:%S"),
                status, rt, min(cpu, 100.0), min(mem, 100.0),
                active, 200, min(disk, 100.0),
                json.dumps({"seed": True})
            ))
            total += 1

    print(f"   ✓ {total} registros de health check gerados")


def seed_incidents():
    print("🚨 Inserindo histórico de incidentes...")
    databases = {row["name"]: row["id"] for row in db.execute_query("SELECT id, name FROM databases")}
    # Continua a contagem a partir do último ticket existente (triggers automáticos podem ter criado alguns)
    last = db.execute_query("SELECT COALESCE(MAX(id), 0) AS max_id FROM incidents")
    counter = (last[0]["max_id"] if last else 0) + 1

    for db_name, severity, status, title, resolution, sla_min in INCIDENTS_DATA:
        db_id = databases.get(db_name)
        if not db_id:
            continue

        ticket_id = f"INC{counter:07d}"
        counter += 1

        opened_at = datetime.now() - timedelta(
            days=random.randint(1, 30),
            hours=random.randint(0, 23)
        )
        resolved_at = None
        sla_breached = 0

        if status in ("resolved", "closed"):
            resolution_hours = random.uniform(0.3, sla_min / 60 * 1.5)
            resolved_at = opened_at + timedelta(hours=resolution_hours)
            elapsed_min = resolution_hours * 60
            sla_breached = 1 if elapsed_min > sla_min else 0

        db.execute_write("""
            INSERT INTO incidents 
                (ticket_id, database_id, title, severity, status, opened_at,
                 resolved_at, resolution_notes, sla_minutes, sla_breached, assigned_to)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ticket_id, db_id, title, severity, status,
            opened_at.strftime("%Y-%m-%d %H:%M:%S"),
            resolved_at.strftime("%Y-%m-%d %H:%M:%S") if resolved_at else None,
            resolution, sla_min, sla_breached, "giovanni.dias"
        ))

    print(f"   ✓ {len(INCIDENTS_DATA)} incidentes inseridos")


def seed_slow_queries():
    print("🐌 Inserindo queries lentas de exemplo...")
    queries = [
        ("SELECT b.numero, b.valor, c.nome, c.cpf FROM boletos b JOIN clientes c ON c.id = b.cliente_id WHERE b.status = 'vencido' AND b.data_vencimento < SYSDATE - 30 ORDER BY b.valor DESC", 4200, "report_user"),
        ("UPDATE sinistros SET status = 'processado', data_processamento = SYSDATE WHERE id IN (SELECT s.id FROM sinistros s JOIN contratos c ON c.id = s.contrato_id WHERE c.status = 'ativo' AND s.status = 'pendente')", 2800, "batch_job"),
        ("SELECT COUNT(*), SUM(valor), AVG(valor) FROM procedimentos WHERE data_realizacao BETWEEN '2024-01-01' AND '2024-12-31' GROUP BY especialidade, convenio_id HAVING COUNT(*) > 100", 3100, "app_user"),
        ("SELECT * FROM auditoria a LEFT JOIN usuarios u ON u.id = a.usuario_id WHERE a.data_hora > SYSDATE - 7 ORDER BY a.data_hora DESC", 1800, "dba"),
        ("SELECT p.codigo, p.descricao, SUM(l.quantidade * l.valor_unitario) AS total FROM produtos p JOIN lancamentos l ON l.produto_id = p.id JOIN notas_fiscais nf ON nf.id = l.nota_fiscal_id WHERE nf.emissao >= '2024-01-01' GROUP BY p.codigo, p.descricao ORDER BY total DESC FETCH FIRST 50 ROWS ONLY", 5600, "report_user"),
    ]

    databases = db.execute_query("SELECT id FROM databases")
    for i, (query_text, exec_time, user) in enumerate(queries):
        db_id = databases[i % len(databases)]["id"]
        captured_at = datetime.now() - timedelta(hours=random.randint(1, 72))
        status = "optimized" if i % 2 == 0 else "open"
        notes = "Índice composto criado em (status, data_vencimento)" if status == "optimized" else None

        db.execute_write("""
            INSERT INTO slow_queries 
                (database_id, captured_at, query_text, execution_time_ms,
                 rows_examined, rows_returned, user_name, status, optimization_notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            db_id, captured_at.strftime("%Y-%m-%d %H:%M:%S"),
            query_text, exec_time,
            random.randint(500000, 8000000),
            random.randint(100, 50000),
            user, status, notes
        ))

    print(f"   ✓ {len(queries)} queries lentas inseridas")


def main():
    print("🌱 Populando banco com dados de demonstração...\n")
    seed_databases()
    seed_health_checks()
    seed_incidents()
    seed_slow_queries()
    print("\n✅ Seed concluído! Execute: python src/api/main.py")
    print("   Acesse: http://localhost:8000/dashboard")


if __name__ == "__main__":
    main()
