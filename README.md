# 🗄️ DB Cloud Monitor

<div align="center">

**Sistema de Monitoramento de Bancos de Dados com Arquitetura GCP-Ready**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![SQLite](https://img.shields.io/badge/SQLite-local%2Fdev-003B57?style=flat&logo=sqlite&logoColor=white)](https://sqlite.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Cloud%20SQL-336791?style=flat&logo=postgresql&logoColor=white)](https://cloud.google.com/sql)
[![GCP](https://img.shields.io/badge/GCP-Ready-4285F4?style=flat&logo=googlecloud&logoColor=white)](https://cloud.google.com)
[![Docker](https://img.shields.io/badge/Docker-Cloud%20Run-2496ED?style=flat&logo=docker&logoColor=white)](https://cloud.google.com/run)
[![License](https://img.shields.io/badge/License-MIT-22c55e?style=flat)](LICENSE)

*por [Giovanni Galindo Dias](https://linkedin.com/in/giovanni-galindo-dias) — Backend Developer | Cloud Engineer*

</div>

---

## 📋 Sobre o Projeto

O **DB Cloud Monitor** é um sistema de monitoramento de bancos de dados relacionais desenvolvido para demonstrar habilidades práticas em SQL/PL-SQL, Python Backend e Google Cloud Platform — refletindo o tipo de trabalho realizado em ambientes de sustentação de sistemas críticos.

O sistema coleta métricas de saúde de bancos Oracle e PostgreSQL em intervalos regulares, detecta anomalias automaticamente via thresholds configuráveis, abre incidentes com severidade e SLA definidos (espelhando o fluxo do ServiceNow/ITIL), e disponibiliza tudo em uma API REST com dashboard web.

**Inspirado em ferramentas reais como:**
- Oracle Enterprise Manager (coleta de métricas e alertas)
- ServiceNow (gestão de incidentes com SLA)
- GCP Cloud Monitoring (observabilidade em nuvem)

---

## 🏗️ Arquitetura

```
┌─────────────────────────────────────────────────────────────────┐
│                       GCP Architecture                           │
│                                                                  │
│  ┌─────────────┐    ┌──────────────┐    ┌────────────────────┐  │
│  │  Cloud Run  │───▶│   REST API   │───▶│    Cloud SQL       │  │
│  │  (Dashboard │    │  Python HTTP │    │ PostgreSQL/Oracle  │  │
│  │     Web)    │    │              │    │                    │  │
│  └─────────────┘    └──────────────┘    └────────────────────┘  │
│                            │                      ▲              │
│                     ┌──────▼──────┐               │              │
│                     │   Monitor   │───────────────┘              │
│                     │   Service   │    coleta métricas           │
│                     └──────┬──────┘                              │
│                            │                                     │
│                     ┌──────▼──────┐    ┌────────────────────┐   │
│                     │   Cloud     │    │  Cloud Monitoring  │   │
│                     │  Scheduler  │    │  + Cloud Logging   │   │
│                     └─────────────┘    └────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

**Localmente:** SQLite substitui o Cloud SQL sem nenhuma alteração de código. A troca de ambiente é feita por uma única variável de ambiente (`DB_URL`).

---

## 🔄 Fluxo de Funcionamento

```
[Monitor Service]
  a cada 30s coleta: CPU, memória, disco, conexões, tempo de resposta
        │
        ▼
[health_checks table]
        │
        ▼  INSERT → trigger SQL dispara automaticamente
[trg_auto_incident]
  condição: status = 'critical' ou 'unreachable'
            AND nenhum incidente aberto para o banco
        │
        ▼
[incidents table]
  ticket_id:   INC0000001
  severity:    P1 (unreachable) | P2 (critical)
  sla_minutes: 60 (P1) | 240 (P2)
  SLA contagem inicia automaticamente
        │
        ▼
[REST API]  expõe os dados em JSON
        │
        ▼
[Dashboard Web]  consome a API e exibe em tempo real
```

---

## 🗃️ Modelo de Dados

### Tabelas

| Tabela | Descrição |
|---|---|
| `databases` | Bancos monitorados: nome, host, tipo (oracle/postgresql/sqlite), ambiente |
| `health_checks` | Cada verificação: status, response_time_ms, CPU%, memória%, disco%, conexões ativas |
| `incidents` | Incidentes com ticket_id (INC0000001), severidade P1–P4, SLA em minutos, status |
| `slow_queries` | Queries que excederam o threshold de 1000ms, com texto e tempo de execução |
| `sla_rules` | Tabela de referência: tempo de resposta e resolução por severidade e ambiente |
| `audit_log` | Log imutável de todas as operações do sistema |

### Views SQL

| View | Finalidade |
|---|---|
| `vw_current_health` | Último status de cada banco (subquery correlacionada com ORDER BY + LIMIT 1) |
| `vw_incidents_summary` | Incidentes com tempo decorrido calculado em minutos via `julianday()` |
| `vw_sla_metrics` | Compliance de SLA agrupado por severidade |
| `vw_top_slow_queries` | Top 10 queries lentas ordenadas por tempo de execução |

### Triggers (equivalente PL/SQL Oracle)

| Trigger | Evento | Ação |
|---|---|---|
| `trg_auto_incident` | `AFTER INSERT ON health_checks` | Abre incidente automaticamente se status for `critical` ou `unreachable` |
| `trg_check_sla_breach` | `AFTER UPDATE OF status ON incidents` | Marca `sla_breached = 1` se o tempo de resolução excedeu o SLA |
| `trg_audit_incident_update` | `AFTER UPDATE ON incidents` | Registra toda mudança de status e responsável no audit log |

### Regras de SLA

| Severidade | Descrição | Resposta (prod) | Resolução (prod) |
|---|---|---|---|
| **P1** | Sistema inacessível | 15 min | 60 min |
| **P2** | Degradação severa | 30 min | 240 min |
| **P3** | Impacto parcial | 60 min | 480 min |
| **P4** | Impacto mínimo | 120 min | 1440 min |

---

## 🚀 Como Rodar Localmente

### Pré-requisitos

- Python 3.11+
- Git

### 1. Clone o repositório

```bash
git clone https://github.com/giovanni-galindo-dias/db-cloud-monitor.git
cd db-cloud-monitor
```

### 2. (Opcional) Crie um ambiente virtual

```bash
python -m venv venv

# Linux/macOS
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

> O projeto usa apenas a stdlib do Python para rodar localmente (SQLite nativo). Sem dependências externas obrigatórias.

### 4. Inicialize o banco de dados

```bash
python scripts/setup_db.py
```

Saída esperada:
```
🚀 Inicializando DB Cloud Monitor...
✅ Banco inicializado! Status: ok | Modo: sqlite_local
```

O script aplica o `schema.sql` (tabelas, índices, views) e o `procedures.sql` (triggers).

### 5. Popule com dados de demonstração

```bash
python scripts/seed_data.py
```

Saída esperada:
```
🌱 Populando banco com dados de demonstração...
📦 Inserindo bancos de dados...
   ✓ 4 bancos cadastrados
💓 Gerando histórico de health checks (últimas 48h)...
   ✓ 5760 registros de health check gerados
🚨 Inserindo histórico de incidentes...
   ✓ 8 incidentes inseridos
🐌 Inserindo queries lentas de exemplo...
   ✓ 5 queries lentas inseridas
```

### 6. Inicie a API

```bash
python src/api/main.py
```

```
╔══════════════════════════════════════════════╗
║         DB Cloud Monitor — API Server        ║
║  Giovanni Galindo Dias                       ║
╠══════════════════════════════════════════════╣
║  URL:       http://localhost:8000            ║
║  Dashboard: http://localhost:8000/dashboard  ║
║  Health:    http://localhost:8000/api/health ║
╚══════════════════════════════════════════════╝
```

### 7. (Opcional) Inicie o monitor automático

Em um segundo terminal:

```bash
python src/monitor.py
```

O monitor coleta métricas a cada 30 segundos. Quando detecta status `critical` ou `unreachable`, o trigger SQL abre o incidente automaticamente — sem intervenção manual.

### 8. Acesse o dashboard

```
http://localhost:8000/dashboard
```

---

## 📡 API Reference

Base URL: `http://localhost:8000`

| Método | Endpoint | Descrição |
|---|---|---|
| `GET` | `/` | Informações do serviço e lista de endpoints disponíveis |
| `GET` | `/api/health` | Status da API, tempo de resposta e modo do banco |
| `GET` | `/api/databases` | Saúde atual de todos os bancos monitorados |
| `GET` | `/api/incidents` | Incidentes ordenados por severidade e data de abertura |
| `GET` | `/api/sla` | Métricas de SLA por severidade (compliance %) |
| `GET` | `/api/queries` | Top 10 queries lentas capturadas |
| `GET` | `/api/metrics` | Histórico hora a hora das últimas 24h |
| `PATCH` | `/api/incidents/{ticket_id}/resolve` | Resolve um incidente aberto |

### Exemplos de Resposta

**GET /api/health**
```json
{
  "status": "ok",
  "response_time_ms": 3.56,
  "total_health_checks": 5760,
  "db_mode": "sqlite_local"
}
```

**GET /api/databases**
```json
{
  "databases": [
    {
      "database_id": 1,
      "database_name": "oracle-prod-odonto",
      "db_type": "oracle",
      "environment": "production",
      "status": "degraded",
      "response_time_ms": 1961,
      "cpu_usage_pct": 91.6,
      "memory_usage_pct": 86.9,
      "active_connections": 170,
      "disk_usage_pct": 77.1,
      "last_check": "2026-05-27 12:02:12"
    }
  ],
  "total": 4
}
```

**PATCH /api/incidents/INC0000001/resolve**
```json
// Request body
{ "resolution_notes": "Reinicialização do serviço de conexão resolveu o problema." }

// Response 200
{ "success": true, "ticket_id": "INC0000001", "message": "Incidente resolvido." }
```

---

## 📁 Estrutura do Projeto

```
db-cloud-monitor/
├── src/
│   ├── api/
│   │   └── main.py              # REST API — handlers HTTP, roteamento, serialização JSON
│   ├── database/
│   │   ├── schema.sql           # DDL: CREATE TABLE, índices, views
│   │   ├── procedures.sql       # Triggers PL/SQL equivalentes (auto-incidente, SLA, audit)
│   │   └── connection.py        # Gerenciador singleton (SQLite local / Cloud SQL GCP)
│   └── monitor.py               # Serviço de coleta: métricas, thresholds, slow queries
├── dashboard/
│   └── index.html               # Dashboard dark-themed (HTML/CSS/JS + Chart.js)
├── scripts/
│   ├── setup_db.py              # Aplica schema.sql + procedures.sql
│   └── seed_data.py             # 48h de histórico sintético para demonstração
├── docs/
│   └── gcp_deploy.md            # Guia passo a passo de deploy no GCP
├── Dockerfile                   # Imagem otimizada para Cloud Run
├── .env.example                 # Variáveis de ambiente documentadas
├── requirements.txt             # Dependências (cx_Oracle/psycopg2 opcionais para GCP)
└── README.md
```

---

## ⚙️ Variáveis de Ambiente

Copie `.env.example` para `.env` e ajuste conforme o ambiente:

```bash
cp .env.example .env
```

| Variável | Padrão | Descrição |
|---|---|---|
| `DB_URL` | `sqlite:///./db_monitor.sqlite` | String de conexão com o banco de dados |
| `PORT` | `8000` | Porta em que a API irá escutar |

**Exemplos de `DB_URL` por ambiente:**

```bash
# SQLite — desenvolvimento local, sem configuração extra
DB_URL=sqlite:///./db_monitor.sqlite

# Cloud SQL PostgreSQL — produção no GCP via Unix socket
DB_URL=postgresql+pg8000://user:password@/dbname?unix_sock=/cloudsql/PROJECT:REGION:INSTANCE/.s.PGSQL.5432

# Oracle — produção on-premises ou OCI
DB_URL=oracle+cx_oracle://user:password@host:1521/service_name
```

---

## 🐳 Docker

```bash
# Build da imagem
docker build -t db-cloud-monitor .

# Execução local
docker run -p 8000:8080 db-cloud-monitor

# Acesse: http://localhost:8000/dashboard
```

---

## ☁️ Deploy no GCP

Consulte o guia detalhado em [`docs/gcp_deploy.md`](docs/gcp_deploy.md), cobrindo:
- Criação da instância Cloud SQL
- Deploy no Cloud Run
- Agendamento via Cloud Scheduler
- Configuração de IAM com least privilege
- Estimativa de custos

**Deploy rápido:**
```bash
gcloud run deploy db-cloud-monitor \
  --source . \
  --region us-central1 \
  --allow-unauthenticated
```

---

## 🔍 Decisões de Design

**SQLite + dual-mode (local/GCP)**
Permite rodar o projeto com zero configuração em qualquer máquina, mantendo a mesma lógica de negócio que rodaria em Cloud SQL PostgreSQL ou Oracle em produção. A troca é feita por uma variável de ambiente, sem alterar uma linha de código.

**Lógica de incidentes em triggers SQL**
Colocar a abertura automática de incidentes no nível do banco garante que nenhum evento seja perdido, mesmo que o serviço de monitoramento falhe ou seja reiniciado. Reflete o mesmo padrão usado em bancos Oracle enterprise com triggers de auditoria e alertas automáticos.

**HTTP server nativo vs FastAPI**
A decisão de usar `http.server` da stdlib foi intencional para demonstrar entendimento da camada HTTP sem abstrações. A migração para FastAPI está mapeada no roadmap e é direta — os handlers já estão isolados como métodos separados, facilitando a conversão para rotas FastAPI.

---

## 🗺️ Roadmap

- [ ] Migração da API para FastAPI + Uvicorn
- [ ] Testes unitários com pytest (schema, triggers, endpoints)
- [ ] CI/CD com GitHub Actions (lint + testes a cada push)
- [ ] Autenticação JWT na API
- [ ] Notificações por email/Slack ao abrir incidentes P1/P2
- [ ] Conexão real com PostgreSQL via `pg_stat_activity` e `pg_stat_statements`
- [ ] Conexão real com Oracle via `v$session` e `v$sql`
- [ ] Deploy no GCP Free Tier (Cloud Run + Cloud SQL)
- [ ] Badges de cobertura de testes e status de CI no README

---

## 🛠️ Stack Técnica

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.11 |
| Banco (local/dev) | SQLite 3 (stdlib nativa) |
| Banco (produção) | Cloud SQL PostgreSQL 15 / Oracle |
| SQL | Views, índices compostos, triggers, procedures, CTEs |
| API | HTTP server nativo Python (migração para FastAPI planejada) |
| Frontend | HTML5 + CSS3 + JavaScript + Chart.js |
| Containerização | Docker (imagem python:3.11-slim) |
| Cloud | GCP — Cloud Run, Cloud SQL, Cloud Scheduler, IAM |

---

## 👨‍💻 Autor

**Giovanni Galindo Dias**
Backend Developer com foco em SQL/PL-SQL, Oracle e Google Cloud Platform.
Atualmente estudando para a certificação **Google Cloud Associate Cloud Engineer**.

📧 giovannigdias1@gmail.com
🔗 [linkedin.com/in/giovanni-galindo-dias](https://linkedin.com/in/giovanni-galindo-dias)
🐙 [github.com/giovanni-galindo-dias](https://github.com/giovanni-galindo-dias)

---

## 📄 Licença

MIT © Giovanni Galindo Dias
