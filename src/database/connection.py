"""
DB Cloud Monitor — Connection Manager
Suporta SQLite (local/dev) e Cloud SQL PostgreSQL/Oracle (GCP produção).
A troca de ambiente é feita apenas via variável de ambiente DB_URL.

Autor: Giovanni Galindo Dias
"""

import os
import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

# ------------------------------------------------------------
# Configuração: lê do ambiente, padrão é SQLite local
# Em GCP, defina: DB_URL=postgresql+pg8000://user:pass@/dbname?unix_sock=/cloudsql/...
# ------------------------------------------------------------
DB_URL = os.getenv("DB_URL", "sqlite:///./db_monitor.sqlite")
DB_PATH = Path(__file__).parent.parent.parent / "db_monitor.sqlite"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"
PROCEDURES_PATH = Path(__file__).parent / "procedures.sql"


class DatabaseConnection:
    """Gerenciador de conexão com suporte a SQLite local e Cloud SQL (GCP)."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._is_gcp = not DB_URL.startswith("sqlite")
        logger.info(f"Modo de banco: {'GCP Cloud SQL' if self._is_gcp else 'SQLite local'}")

    def get_sqlite_connection(self) -> sqlite3.Connection:
        """Retorna conexão SQLite com Row Factory para acessar colunas por nome."""
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")   # Melhor performance com concorrência
        conn.execute("PRAGMA foreign_keys=ON")     # Garante integridade referencial
        return conn

    @contextmanager
    def get_connection(self):
        """
        Context manager para conexão.
        Uso:
            with db.get_connection() as conn:
                result = conn.execute("SELECT ...").fetchall()
        """
        if self._is_gcp:
            # Em GCP, use SQLAlchemy com pg8000 ou cx_Oracle
            # pip install sqlalchemy pg8000
            from sqlalchemy import create_engine, text
            engine = create_engine(DB_URL, echo=False)
            with engine.connect() as conn:
                yield conn
        else:
            conn = self.get_sqlite_connection()
            try:
                yield conn
                conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"Erro na transação: {e}")
                raise
            finally:
                conn.close()

    def initialize_schema(self):
        """Cria todas as tabelas, índices e views a partir do schema.sql."""
        logger.info("Inicializando schema do banco de dados...")

        with self.get_connection() as conn:
            schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
            # SQLite não suporta executescript via connection padrão
            if not self._is_gcp:
                conn.executescript(schema_sql)
            else:
                for statement in schema_sql.split(";"):
                    stmt = statement.strip()
                    if stmt:
                        conn.execute(stmt)

        logger.info("Schema criado com sucesso.")
        self._apply_procedures()

    def _apply_procedures(self):
        """Aplica triggers e regras de SLA."""
        logger.info("Aplicando procedures e triggers...")
        with self.get_connection() as conn:
            proc_sql = PROCEDURES_PATH.read_text(encoding="utf-8")
            if not self._is_gcp:
                conn.executescript(proc_sql)
            else:
                for statement in proc_sql.split(";"):
                    stmt = statement.strip()
                    if stmt:
                        try:
                            conn.execute(stmt)
                        except Exception as e:
                            logger.warning(f"Aviso ao aplicar procedure: {e}")
        logger.info("Procedures aplicadas.")

    def execute_query(self, query: str, params: tuple = ()) -> list[dict]:
        """
        Executa uma query SELECT e retorna lista de dicionários.
        Útil para relatórios e API.
        """
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            # Converte sqlite3.Row para dict
            if rows and hasattr(rows[0], "keys"):
                return [dict(row) for row in rows]
            return rows

    def execute_write(self, query: str, params: tuple = ()) -> int:
        """
        Executa INSERT/UPDATE/DELETE e retorna o ID gerado ou rows affected.
        """
        with self.get_connection() as conn:
            cursor = conn.execute(query, params)
            return cursor.lastrowid or cursor.rowcount

    def health_check(self) -> dict:
        """Verifica se o banco está acessível e retorna métricas básicas."""
        import time
        start = time.time()
        try:
            result = self.execute_query("SELECT COUNT(*) as total FROM health_checks")
            elapsed = round((time.time() - start) * 1000, 2)
            return {
                "status": "ok",
                "response_time_ms": elapsed,
                "total_health_checks": result[0]["total"] if result else 0,
                "db_mode": "gcp_cloud_sql" if self._is_gcp else "sqlite_local"
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}


# Instância singleton — importar de outros módulos
db = DatabaseConnection()
