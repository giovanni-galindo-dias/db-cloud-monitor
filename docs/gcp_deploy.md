# ☁️ Deploy no Google Cloud Platform

Guia passo a passo para deploy do **DB Cloud Monitor** no GCP usando Cloud Run + Cloud SQL.

**Autor:** Giovanni Galindo Dias
**Stack:** Cloud Run · Cloud SQL PostgreSQL · Cloud Scheduler · IAM · Docker

---

## Visão Geral da Arquitetura em Produção

```
Internet
    │
    ▼
Cloud Load Balancer (HTTPS automático pelo Cloud Run)
    │
    ▼
Cloud Run — API + Dashboard
  (container Docker, escala automática de 0 a N instâncias)
    │
    ├──▶ Cloud SQL PostgreSQL  (banco de dados gerenciado)
    │         conexão via Unix socket (sem IP exposto)
    │
    └──▶ Cloud Monitoring + Cloud Logging
              (métricas, logs e alertas)

Cloud Scheduler ──▶ Cloud Run Job (monitor.py)
  a cada 2 minutos, coleta métricas de todos os bancos
```

---

## Pré-requisitos

- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) instalado e configurado
- Projeto GCP criado (anote o `PROJECT_ID`)
- Billing habilitado no projeto
- Docker instalado (apenas para build local opcional)

---

## Passo 1 — Configurar o Projeto GCP

```bash
# Autenticar na sua conta Google
gcloud auth login

# Definir o projeto ativo
gcloud config set project SEU_PROJECT_ID

# Habilitar as APIs necessárias
gcloud services enable \
  run.googleapis.com \
  sqladmin.googleapis.com \
  cloudbuild.googleapis.com \
  cloudscheduler.googleapis.com \
  secretmanager.googleapis.com
```

---

## Passo 2 — Cloud SQL (Banco de Dados)

### 2.1 Criar a instância PostgreSQL

```bash
gcloud sql instances create db-monitor-instance \
  --database-version=POSTGRES_15 \
  --region=us-central1 \
  --tier=db-f1-micro \
  --storage-type=SSD \
  --storage-size=10GB \
  --storage-auto-increase \
  --no-assign-ip \
  --enable-google-private-path
```

> `--no-assign-ip` e `--enable-google-private-path` garantem que a instância não fica exposta à internet pública — conexão apenas via Unix socket a partir do Cloud Run.

### 2.2 Criar o banco e o usuário da aplicação

```bash
# Banco de dados
gcloud sql databases create db_monitor --instance=db-monitor-instance

# Usuário com senha forte
gcloud sql users create monitor_user \
  --instance=db-monitor-instance \
  --password=SUBSTITUA_POR_SENHA_FORTE
```

### 2.3 Armazenar a senha no Secret Manager

```bash
# Nunca use senhas diretamente como variável de ambiente em produção
echo -n "SUBSTITUA_POR_SENHA_FORTE" | \
  gcloud secrets create db-monitor-password \
  --data-file=- \
  --replication-policy=automatic
```

### 2.4 Obter a connection string

```bash
# Anote o nome da conexão — será usado nos próximos passos
gcloud sql instances describe db-monitor-instance \
  --format="value(connectionName)"

# Formato: SEU_PROJECT_ID:us-central1:db-monitor-instance
```

---

## Passo 3 — IAM (Principle of Least Privilege)

Crie uma Service Account dedicada para o Cloud Run — nunca use a conta padrão com permissões amplas.

```bash
# Criar a service account
gcloud iam service-accounts create db-monitor-sa \
  --display-name="DB Monitor Service Account" \
  --description="Service account para o DB Cloud Monitor no Cloud Run"

# Permissão para conectar ao Cloud SQL
gcloud projects add-iam-policy-binding SEU_PROJECT_ID \
  --member="serviceAccount:db-monitor-sa@SEU_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/cloudsql.client"

# Permissão para ler o Secret Manager
gcloud projects add-iam-policy-binding SEU_PROJECT_ID \
  --member="serviceAccount:db-monitor-sa@SEU_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

---

## Passo 4 — Deploy no Cloud Run

### 4.1 Build e deploy via source (recomendado)

O Cloud Build faz o build da imagem automaticamente a partir do `Dockerfile`.

```bash
gcloud run deploy db-cloud-monitor \
  --source . \
  --region us-central1 \
  --platform managed \
  --service-account=db-monitor-sa@SEU_PROJECT_ID.iam.gserviceaccount.com \
  --add-cloudsql-instances=SEU_PROJECT_ID:us-central1:db-monitor-instance \
  --set-env-vars DB_URL="postgresql+pg8000://monitor_user:SENHA@/db_monitor?unix_sock=/cloudsql/SEU_PROJECT_ID:us-central1:db-monitor-instance/.s.PGSQL.5432" \
  --set-env-vars PORT=8080 \
  --memory=512Mi \
  --cpu=1 \
  --min-instances=0 \
  --max-instances=3 \
  --allow-unauthenticated
```

> Para produção real, remova `--allow-unauthenticated` e configure autenticação via Identity-Aware Proxy (IAP) ou JWT.

### 4.2 Verificar o deploy

```bash
# Listar serviços ativos
gcloud run services list --region us-central1

# Obter a URL do serviço
gcloud run services describe db-cloud-monitor \
  --region us-central1 \
  --format="value(status.url)"

# Testar o health check
curl https://SUA_URL.run.app/api/health
```

---

## Passo 5 — Cloud Scheduler (Monitor Automático)

O `monitor.py` é acionado periodicamente pelo Cloud Scheduler, funcionando como um Cloud Run Job agendado.

```bash
# Criar o job de monitoramento (a cada 2 minutos)
gcloud scheduler jobs create http db-monitor-job \
  --location=us-central1 \
  --schedule="*/2 * * * *" \
  --uri="https://SUA_URL.run.app/api/health" \
  --http-method=GET \
  --oidc-service-account-email=db-monitor-sa@SEU_PROJECT_ID.iam.gserviceaccount.com \
  --description="Dispara o ciclo de monitoramento do DB Cloud Monitor"
```

> Para o monitor completo (coleta de métricas + slow queries), prefira configurar um **Cloud Run Job** apontando para `python src/monitor.py` em vez de usar o endpoint da API.

---

## Passo 6 — Cloud Monitoring (Alertas)

### 6.1 Criar canal de notificação (email)

```bash
gcloud alpha monitoring channels create \
  --display-name="Alertas DB Monitor" \
  --type=email \
  --channel-labels=email_address=giovannigdias1@gmail.com
```

### 6.2 Criar política de alerta para incidentes P1

```bash
# Anote o ID do canal criado no passo anterior
gcloud alpha monitoring policies create \
  --notification-channels=CHANNEL_ID \
  --display-name="DB Monitor — Incidente P1" \
  --condition-display-name="Latência API > 5s" \
  --condition-filter='resource.type="cloud_run_revision" AND metric.type="run.googleapis.com/request_latencies"' \
  --condition-threshold-value=5000 \
  --condition-threshold-comparison=COMPARISON_GT \
  --condition-aggregation-alignment-period=60s
```

---

## Passo 7 — Inicializar o Banco em Produção

Após o primeiro deploy, execute os scripts de setup via Cloud Run Jobs:

```bash
# Setup do schema
gcloud run jobs create db-monitor-setup \
  --image=gcr.io/SEU_PROJECT_ID/db-cloud-monitor \
  --region=us-central1 \
  --service-account=db-monitor-sa@SEU_PROJECT_ID.iam.gserviceaccount.com \
  --add-cloudsql-instances=SEU_PROJECT_ID:us-central1:db-monitor-instance \
  --set-env-vars DB_URL="postgresql+pg8000://..." \
  --command="python" \
  --args="scripts/setup_db.py"

gcloud run jobs execute db-monitor-setup --region=us-central1 --wait
```

---

## Verificação Final

```bash
# Health check da API
curl https://SUA_URL.run.app/api/health

# Listar bancos monitorados
curl https://SUA_URL.run.app/api/databases

# Incidentes abertos
curl https://SUA_URL.run.app/api/incidents

# Acessar o dashboard
open https://SUA_URL.run.app/dashboard
```

---

## Custos Estimados (Tier Mínimo)

| Serviço | Configuração | Custo estimado/mês |
|---|---|---|
| Cloud Run | 0–3 instâncias, 512MB, escala para zero | ~$0–5 |
| Cloud SQL | db-f1-micro, 10GB SSD, PostgreSQL 15 | ~$7–10 |
| Cloud Scheduler | 1 job, execução a cada 2 minutos | ~$0.10 |
| Cloud Build | Build por deploy | ~$0–1 |
| Secret Manager | 1 secret, < 10k acessos/mês | ~$0 |
| **Total** | | **~$8–16/mês** |

> O Cloud Run escala para zero quando não há requisições, eliminando custo de idle. Para ambiente de portfólio com baixo tráfego, o custo real tende ao mínimo da tabela.

---

## Variáveis de Ambiente em Produção

| Variável | Valor em Produção |
|---|---|
| `DB_URL` | `postgresql+pg8000://monitor_user:SENHA@/db_monitor?unix_sock=/cloudsql/PROJECT:REGION:INSTANCE/.s.PGSQL.5432` |
| `PORT` | `8080` (padrão do Cloud Run) |

> Em produção, use o Secret Manager para injetar credenciais — nunca exponha senhas como variáveis de ambiente em texto plano no console do GCP.

---

## Troubleshooting

**Erro de conexão com Cloud SQL**
```
could not connect to server: No such file or directory
```
Verifique se `--add-cloudsql-instances` está configurado corretamente no deploy do Cloud Run e se a service account tem a role `roles/cloudsql.client`.

**Container não inicia**
```bash
# Ver logs do Cloud Run
gcloud run services logs read db-cloud-monitor --region=us-central1 --limit=50
```

**Scheduler não dispara**
```bash
# Verificar histórico de execuções
gcloud scheduler jobs describe db-monitor-job --location=us-central1
```
