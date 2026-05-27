"""
DB Cloud Monitor — Monitor Service
Coleta métricas de saúde dos bancos em intervalos regulares,
detecta anomalias e captura queries lentas automaticamente.

Em GCP, este serviço roda como Cloud Run Job agendado via Cloud Scheduler.

Autor: Giovanni Galindo Dias
"""

import time
import random
import logging
import json
from datetime import datetime
from database.connection import db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("monitor")

# Intervalo entre checks em segundos
CHECK_INTERVAL = int(30)

# Thresholds para alertas
THRESHOLDS = {
    "response_time_ms": 2000,   # > 2s = degraded
    "cpu_usage_pct": 85.0,      # > 85% = critical
    "memory_usage_pct": 90.0,   # > 90% = critical
    "disk_usage_pct": 80.0,     # > 80% = degraded
    "active_connections_pct": 85.0,  # > 85% das conexões máximas = degraded
}

SLOW_QUERY_THRESHOLD_MS = 1000  # Queries > 1s são "lentas"

# Queries de exemplo que simulam workload real
SAMPLE_QUERIES = [
    ("SELECT c.nome, COUNT(p.id) as total_procedimentos FROM clientes c LEFT JOIN procedimentos p ON p.cliente_id = c.id GROUP BY c.nome ORDER BY total_procedimentos DESC", 120),
    ("SELECT * FROM sinistros WHERE data_ocorrencia BETWEEN '2024-01-01' AND '2024-12-31' AND status = 'pendente'", 450),
    ("UPDATE beneficiarios SET plano_id = 3 WHERE contrato_id IN (SELECT id FROM contratos WHERE vencimento < CURRENT_DATE)", 890),
    ("SELECT p.codigo, p.descricao, SUM(l.quantidade) FROM produtos p JOIN lancamentos l ON l.produto_id = p.id GROUP BY p.codigo, p.descricao HAVING SUM(l.quantidade) < 10", 3200),
    ("SELECT * FROM auditoria WHERE usuario = 'sistema' AND acao = 'DELETE' ORDER BY data_hora DESC LIMIT 100", 210),
    ("EXPLAIN PLAN FOR SELECT * FROM boletos WHERE status = 'aberto' AND vencimento < SYSDATE", 67),
    ("SELECT schema_name, SUM(data_length + index_length) / 1024 / 1024 AS size_mb FROM information_schema.tables GROUP BY schema_name", 1780),
]


class HealthMetrics:
    """Coleta métricas simuladas de um banco de dados."""

    def __init__(self, database_id: int, db_name: str, environment: str):
        self.database_id = database_id
        self.db_name = db_name
        self.environment = environment
        # Simula tendências graduais de degradação
        self._load_factor = random.uniform(0.3, 0.7)

    def collect(self) -> dict:
        """Coleta métricas atuais. Em produção, executa queries reais no banco monitorado."""
        # Simula variação realista de métricas
        self._load_factor = max(0.1, min(0.99,
            self._load_factor + random.uniform(-0.1, 0.12)
        ))

        response_time = int(50 + self._load_factor * 3000 + random.uniform(-30, 100))
        cpu = round(self._load_factor * 95 + random.uniform(-5, 8), 1)
        memory = round(40 + self._load_factor * 55 + random.uniform(-3, 5), 1)
        disk = round(30 + self._load_factor * 60 + random.uniform(-2, 3), 1)
        max_conn = 200
        active_conn = int(self._load_factor * max_conn * random.uniform(0.7, 1.1))
        active_conn = min(active_conn, max_conn)

        status = self._determine_status(response_time, cpu, memory, disk, active_conn, max_conn)

        return {
            "database_id": self.database_id,
            "status": status,
            "response_time_ms": response_time,
            "cpu_usage_pct": min(cpu, 100.0),
            "memory_usage_pct": min(memory, 100.0),
            "disk_usage_pct": min(disk, 100.0),
            "active_connections": active_conn,
            "max_connections": max_conn,
            "details": json.dumps({
                "load_factor": round(self._load_factor, 3),
                "collected_at": datetime.now().isoformat()
            })
        }

    def _determine_status(self, response_ms, cpu, mem, disk, active, max_conn) -> str:
        conn_pct = (active / max_conn) * 100 if max_conn > 0 else 0

        if response_ms > 5000 or cpu > 95 or mem > 97:
            return "unreachable" if random.random() < 0.05 else "critical"
        elif (response_ms > THRESHOLDS["response_time_ms"] or
              cpu > THRESHOLDS["cpu_usage_pct"] or
              mem > THRESHOLDS["memory_usage_pct"] or
              disk > THRESHOLDS["disk_usage_pct"] or
              conn_pct > THRESHOLDS["active_connections_pct"]):
            return "degraded"
        else:
            return "healthy"

    def capture_slow_queries(self) -> list[dict]:
        """Captura queries lentas. Em produção: pg_stat_statements (PG) ou v$sql (Oracle)."""
        captured = []
        # Simula captura aleatória de 0-2 queries lentas por ciclo
        num_queries = random.choices([0, 1, 2], weights=[60, 30, 10])[0]

        for _ in range(num_queries):
            query_text, base_time = random.choice(SAMPLE_QUERIES)
            exec_time = int(base_time * random.uniform(0.8, 3.5))

            if exec_time >= SLOW_QUERY_THRESHOLD_MS:
                captured.append({
                    "database_id": self.database_id,
                    "query_text": query_text,
                    "execution_time_ms": exec_time,
                    "rows_examined": random.randint(1000, 5000000),
                    "rows_returned": random.randint(1, 50000),
                    "user_name": random.choice(["app_user", "report_user", "batch_job", "dba"]),
                    "status": "open"
                })

        return captured


class MonitorService:
    """Orquestra o monitoramento de todos os bancos cadastrados."""

    def __init__(self):
        self._monitors: dict[int, HealthMetrics] = {}
        logger.info("Monitor Service inicializado.")

    def _load_databases(self) -> list[dict]:
        return db.execute_query(
            "SELECT id, name, environment FROM databases WHERE is_active = 1"
        )

    def _get_or_create_monitor(self, row: dict) -> HealthMetrics:
        db_id = row["id"]
        if db_id not in self._monitors:
            self._monitors[db_id] = HealthMetrics(db_id, row["name"], row["environment"])
        return self._monitors[db_id]

    def _save_health_check(self, metrics: dict):
        db.execute_write("""
            INSERT INTO health_checks 
                (database_id, status, response_time_ms, cpu_usage_pct, 
                 memory_usage_pct, active_connections, max_connections,
                 disk_usage_pct, details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            metrics["database_id"], metrics["status"], metrics["response_time_ms"],
            metrics["cpu_usage_pct"], metrics["memory_usage_pct"],
            metrics["active_connections"], metrics["max_connections"],
            metrics["disk_usage_pct"], metrics["details"]
        ))

    def _save_slow_queries(self, queries: list[dict]):
        for q in queries:
            db.execute_write("""
                INSERT INTO slow_queries 
                    (database_id, query_text, execution_time_ms, rows_examined,
                     rows_returned, user_name, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                q["database_id"], q["query_text"], q["execution_time_ms"],
                q["rows_examined"], q["rows_returned"], q["user_name"], q["status"]
            ))

    def run_once(self):
        """Executa um ciclo de monitoramento em todos os bancos."""
        databases = self._load_databases()
        if not databases:
            logger.warning("Nenhum banco cadastrado para monitorar.")
            return

        for row in databases:
            monitor = self._get_or_create_monitor(row)

            # Coleta métricas
            metrics = monitor.collect()
            self._save_health_check(metrics)

            # Captura queries lentas
            slow_queries = monitor.capture_slow_queries()
            if slow_queries:
                self._save_slow_queries(slow_queries)
                logger.info(f"  [{row['name']}] {len(slow_queries)} query(ies) lenta(s) capturada(s)")

            status_emoji = {"healthy": "✅", "degraded": "⚠️", "critical": "🔴", "unreachable": "💀"}.get(metrics["status"], "❓")
            logger.info(
                f"{status_emoji} [{row['name']}] "
                f"Status={metrics['status']} | "
                f"RT={metrics['response_time_ms']}ms | "
                f"CPU={metrics['cpu_usage_pct']}% | "
                f"Mem={metrics['memory_usage_pct']}%"
            )

    def run_continuous(self):
        """Loop principal — em GCP substituído pelo Cloud Scheduler."""
        logger.info(f"Iniciando monitoramento contínuo (intervalo: {CHECK_INTERVAL}s)")
        while True:
            try:
                self.run_once()
            except Exception as e:
                logger.error(f"Erro no ciclo de monitoramento: {e}", exc_info=True)
            time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    service = MonitorService()
    service.run_continuous()
