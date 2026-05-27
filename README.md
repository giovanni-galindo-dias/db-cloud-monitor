# 🗄️ DB Cloud Monitor

**Sistema de Monitoramento de Banco de Dados com Arquitetura GCP-Ready**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat&logo=sqlite&logoColor=white)](https://sqlite.org)
[![GCP Ready](https://img.shields.io/badge/GCP-Ready-4285F4?style=flat&logo=googlecloud&logoColor=white)](https://cloud.google.com)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> Monitoramento em tempo real de saúde, performance e incidentes de bancos de dados relacionais, com arquitetura preparada para deploy no Google Cloud Platform.

---

## 📋 Sobre o Projeto

Este sistema foi desenvolvido para demonstrar habilidades em:
- **SQL / PL/SQL**: Queries complexas, views, triggers e procedures
- **Banco de Dados Relacional**: Modelagem, indexação e otimização
- **Google Cloud Platform**: Arquitetura pronta para Cloud Run, Cloud SQL e Cloud Monitoring
- **Backend Python**: API REST com FastAPI
- **ITIL / ServiceNow**: Fluxo de gestão de incidentes e SLA

O sistema coleta métricas de saúde do banco de dados, detecta anomalias automaticamente, abre incidentes e fornece um dashboard web para visualização — espelhando o tipo de trabalho real feito em sustentação de sistemas críticos.

---

## 🏗️ Arquitetura

```
┌─────────────────────────────────────────────────────────┐
│                    GCP Architecture                      │
│                                                          │
│  ┌──────────┐    ┌──────────┐    ┌───────────────────┐  │
│  │Cloud Run │───▶│  API     │───▶│   Cloud SQL       │  │
│  │(Dashboard│    │ FastAPI  │    │ (PostgreSQL/Oracle)│  │
│  │   Web)   │    │          │    │                   │  │
│  └──────────┘    └──────────┘    └───────────────────┘  │
│                       │                                  │
│                  ┌────▼─────┐    ┌───────────────────┐  │
│                  │ Monitor  │───▶│ Cloud Monitoring  │  │
│                  │ Service  │    │ + Cloud Logging   │  │
│                  └──────────┘    └───────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

**Localmente**: SQLite simula o Oracle/PostgreSQL. Em produção, troca para Cloud SQL com uma variável de ambiente.

---

## 🚀 Como Rodar

### Pré-requisitos
- Python 3.11+
- pip

### Instalação

```bash
# Clone o repositório
git clone https://github.com/SEU_USUARIO/db-cloud-monitor.git
cd db-cloud-monitor

# Crie o ambiente virtual
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Instale as dependências
pip install -r requirements.txt

# Inicialize o banco e popule com dados de exemplo
python scripts/setup_db.py
python scripts/seed_data.py

# Inicie a API
python src/api/main.py

# Em outro terminal, inicie o monitor automático
python src/monitor.py

# Abra o dashboard
# Acesse: http://localhost:8000/dashboard
```

---

## 📁 Estrutura do Projeto

```
db-cloud-monitor/
├── src/
│   ├── api/
│   │   └── main.py           # API REST (FastAPI)
│   ├── database/
│   │   ├── schema.sql         # DDL: tabelas, índices, views
│   │   ├── procedures.sql     # PL/SQL: procedures e triggers
│   │   └── connection.py      # Gerenciador de conexão (local/GCP)
│   ├── models/
│   │   └── models.py          # Modelos de dados
│   └── monitor.py             # Serviço de monitoramento automático
├── dashboard/
│   └── index.html             # Dashboard web (HTML/CSS/JS)
├── scripts/
│   ├── setup_db.py            # Inicialização do banco
│   └── seed_data.py           # Dados de exemplo
├── docs/
│   └── gcp_deploy.md          # Guia de deploy no GCP
├── requirements.txt
├── Dockerfile                 # Para Cloud Run
├── .env.example
└── README.md
```

---

## 🔍 Funcionalidades

| Funcionalidade | Descrição |
|---|---|
| **Health Check** | Verifica conectividade, tempo de resposta e uso de recursos |
| **Query Analyzer** | Identifica queries lentas e sugere otimizações |
| **Incident Manager** | Abre, rastreia e resolve incidentes com SLA automático |
| **SLA Dashboard** | Monitora cumprimento de SLAs em tempo real |
| **Alert System** | Dispara alertas por threshold configurável |
| **Audit Log** | Rastreabilidade completa de todas as operações |

---

## ☁️ Deploy no GCP

Veja o guia completo em [`docs/gcp_deploy.md`](docs/gcp_deploy.md).

```bash
# Build e deploy no Cloud Run
gcloud run deploy db-cloud-monitor \
  --source . \
  --region us-central1 \
  --allow-unauthenticated
```

---

## 🛠️ Stack Técnica

- **Backend**: Python 3.11, FastAPI, SQLAlchemy
- **Banco de Dados**: SQLite (local) / Cloud SQL PostgreSQL ou Oracle (produção)
- **Cloud**: Google Cloud Platform — Cloud Run, Cloud SQL, Cloud Monitoring, IAM
- **Containerização**: Docker
- **Monitoramento**: Custom metrics + GCP Cloud Operations

---

## 👨‍💻 Autor

**Giovanni Galindo Dias**  
Backend Developer | Cloud Engineer  
📧 giovannigdias1@gmail.com  
🔗 [linkedin.com/in/giovanni-galindo-dias](https://linkedin.com/in/giovanni-galindo-dias)
