# Deploy no Google Cloud Platform

Guia de deploy do DB Cloud Monitor no GCP usando Cloud Run + Cloud SQL.

**Autor:** Giovanni Galindo Dias

---

## Pré-requisitos

- Google Cloud SDK (`gcloud`) instalado
- Projeto GCP criado
- APIs habilitadas: Cloud Run, Cloud SQL, Cloud Build, IAM

```bash
gcloud services enable run.googleapis.com sqladmin.googleapis.com cloudbuild.googleapis.com
```

---

## 1. Cloud SQL (PostgreSQL)

```bash
# Criar instância Cloud SQL
gcloud sql instances create db-monitor-instance \
  --database-version=POSTGRES_15 \
  --region=us-central1 \
  --tier=db-f1-micro \
  --storage-auto-increase

# Criar banco e usuário
gcloud sql databases create db_monitor --instance=db-monitor-instance
gcloud sql users create monitor_user --instance=db-monitor-instance --password=SENHA_SEGURA
```

---

## 2. Cloud Run

```bash
# Build e deploy
gcloud run deploy db-cloud-monitor \
  --source . \
  --region us-central1 \
  --platform managed \
  --allow-unauthenticated \
  --add-cloudsql-instances=SEU_PROJETO:us-central1:db-monitor-instance \
  --set-env-vars DB_URL="postgresql+pg8000://monitor_user:SENHA@/db_monitor?unix_sock=/cloudsql/SEU_PROJETO:us-central1:db-monitor-instance/.s.PGSQL.5432"
```

---

## 3. Cloud Scheduler (monitoramento automático)

```bash
# Agenda execução do monitor a cada 2 minutos
gcloud scheduler jobs create http db-monitor-job \
  --location=us-central1 \
  --schedule="*/2 * * * *" \
  --uri="https://SEU_CLOUD_RUN_URL/api/health" \
  --http-method=GET
```

---

## 4. IAM — Principle of Least Privilege

```bash
# Service account para o Cloud Run
gcloud iam service-accounts create db-monitor-sa \
  --display-name="DB Monitor Service Account"

# Apenas permissões necessárias
gcloud projects add-iam-policy-binding SEU_PROJETO \
  --member="serviceAccount:db-monitor-sa@SEU_PROJETO.iam.gserviceaccount.com" \
  --role="roles/cloudsql.client"
```

---

## 5. Cloud Monitoring — Alertas

```bash
# Criar alerta para incidentes P1 via Cloud Monitoring
gcloud alpha monitoring policies create \
  --notification-channels=CHANNEL_ID \
  --display-name="DB Monitor P1 Alert"
```

---

## Arquitetura Resultante

```
Internet → Cloud Load Balancer
              ↓
         Cloud Run (API + Dashboard)
              ↓
         Cloud SQL PostgreSQL  ←→  Cloud Monitoring
              ↓
         Cloud Scheduler (trigger monitor job)
```

---

## Custos Estimados (tier mínimo)

| Serviço | Custo/mês |
|---|---|
| Cloud Run (uso moderado) | ~$0–5 |
| Cloud SQL db-f1-micro | ~$7 |
| Cloud Scheduler | ~$0.10 |
| **Total** | **~$8–12/mês** |
