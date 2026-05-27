"""
DB Cloud Monitor — REST API
Endpoints para o dashboard e integrações externas.
Deploy: Cloud Run (GCP)

Autor: Giovanni Galindo Dias
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import urllib.parse
from datetime import datetime
from database.connection import db

PORT = int(os.getenv("PORT", 8000))


def json_response(data: dict | list, status: int = 200) -> tuple[int, str]:
    return status, json.dumps(data, default=str, ensure_ascii=False)


class APIHandler(BaseHTTPRequestHandler):
    """Handler HTTP simples — em produção substituído pelo FastAPI + Uvicorn."""

    def log_message(self, format, *args):
        pass  # Silencia logs do servidor HTTP padrão

    def send_json(self, data, status=200):
        body = json.dumps(data, default=str, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, content: str):
        body = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        routes = {
            "/":              self._route_root,
            "/dashboard":     self._route_dashboard,
            "/api/health":    self._route_api_health,
            "/api/databases": self._route_databases,
            "/api/incidents": self._route_incidents,
            "/api/sla":       self._route_sla,
            "/api/queries":   self._route_slow_queries,
            "/api/metrics":   self._route_metrics,
        }

        handler = routes.get(path, self._route_not_found)
        handler()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.end_headers()

    def do_PATCH(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/incidents/") and parsed.path.endswith("/resolve"):
            parts = parsed.path.split("/")
            ticket_id = parts[3]
            self._resolve_incident(ticket_id)
        else:
            self.send_json({"error": "Not found"}, 404)

    # ---- Routes ------------------------------------------------

    def _route_root(self):
        self.send_json({
            "service": "DB Cloud Monitor",
            "version": "1.0.0",
            "author": "Giovanni Galindo Dias",
            "docs": "/dashboard",
            "endpoints": [
                "GET /api/health",
                "GET /api/databases",
                "GET /api/incidents",
                "GET /api/sla",
                "GET /api/queries",
                "GET /api/metrics",
                "PATCH /api/incidents/{ticket_id}/resolve"
            ]
        })

    def _route_dashboard(self):
        dashboard_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "dashboard", "index.html"
        )
        if os.path.exists(dashboard_path):
            with open(dashboard_path, "r", encoding="utf-8") as f:
                self.send_html(f.read())
        else:
            self.send_json({"error": "Dashboard não encontrado"}, 404)

    def _route_api_health(self):
        result = db.health_check()
        self.send_json(result)

    def _route_databases(self):
        data = db.execute_query("SELECT * FROM vw_current_health")
        self.send_json({"databases": data, "total": len(data)})

    def _route_incidents(self):
        data = db.execute_query("""
            SELECT * FROM vw_incidents_summary 
            ORDER BY 
                CASE severity WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 
                               WHEN 'P3' THEN 3 ELSE 4 END,
                opened_at DESC
            LIMIT 50
        """)
        open_count = sum(1 for i in data if i["status"] in ("open", "in_progress"))
        self.send_json({
            "incidents": data,
            "total": len(data),
            "open": open_count
        })

    def _route_sla(self):
        data = db.execute_query("SELECT * FROM vw_sla_metrics")
        overall = db.execute_query("""
            SELECT 
                COUNT(*) as total,
                SUM(sla_breached) as breaches,
                ROUND(100.0 * (COUNT(*) - SUM(sla_breached)) / MAX(COUNT(*), 1), 2) as compliance_pct
            FROM incidents
        """)
        self.send_json({
            "by_severity": data,
            "overall": overall[0] if overall else {}
        })

    def _route_slow_queries(self):
        data = db.execute_query("SELECT * FROM vw_top_slow_queries")
        self.send_json({"queries": data, "total": len(data)})

    def _route_metrics(self):
        # Últimas 24h de health checks agregados por hora
        data = db.execute_query("""
            SELECT 
                strftime('%Y-%m-%d %H:00', checked_at) as hour,
                COUNT(*) as checks,
                ROUND(AVG(response_time_ms), 0) as avg_response_ms,
                ROUND(AVG(cpu_usage_pct), 1) as avg_cpu,
                ROUND(AVG(memory_usage_pct), 1) as avg_memory,
                SUM(CASE WHEN status = 'healthy' THEN 1 ELSE 0 END) as healthy,
                SUM(CASE WHEN status = 'degraded' THEN 1 ELSE 0 END) as degraded,
                SUM(CASE WHEN status IN ('critical','unreachable') THEN 1 ELSE 0 END) as critical
            FROM health_checks
            WHERE checked_at >= datetime('now', '-24 hours')
            GROUP BY hour
            ORDER BY hour DESC
        """)
        self.send_json({"hourly_metrics": data})

    def _resolve_incident(self, ticket_id: str):
        content_length = int(self.headers.get("Content-Length", 0))
        body = {}
        if content_length > 0:
            raw = self.rfile.read(content_length)
            try:
                body = json.loads(raw)
            except Exception:
                pass

        notes = body.get("resolution_notes", "Resolvido via API")
        rows = db.execute_write("""
            UPDATE incidents 
            SET status = 'resolved',
                resolved_at = CURRENT_TIMESTAMP,
                resolution_notes = ?
            WHERE ticket_id = ? AND status IN ('open', 'in_progress')
        """, (notes, ticket_id))

        if rows:
            self.send_json({"success": True, "ticket_id": ticket_id, "message": "Incidente resolvido."})
        else:
            self.send_json({"success": False, "message": "Incidente não encontrado ou já resolvido."}, 404)

    def _route_not_found(self):
        self.send_json({"error": "Rota não encontrada"}, 404)


def start_server():
    print(f"""
╔══════════════════════════════════════════════╗
║         DB Cloud Monitor — API Server        ║
║  Giovanni Galindo Dias                       ║
╠══════════════════════════════════════════════╣
║  URL:       http://localhost:{PORT}             ║
║  Dashboard: http://localhost:{PORT}/dashboard   ║
║  Health:    http://localhost:{PORT}/api/health  ║
╚══════════════════════════════════════════════╝
""")
    server = HTTPServer(("0.0.0.0", PORT), APIHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")


if __name__ == "__main__":
    start_server()
