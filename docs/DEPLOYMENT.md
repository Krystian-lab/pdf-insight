# Wdrożenie — jednorazowa konfiguracja

Po tej konfiguracji każdy push na `main` wdraża automatycznie:
- `frontend/**` → GitHub Pages (`.github/workflows/frontend.yml`),
- `backend/**` → Cloud Run (`.github/workflows/backend.yml`, logowanie przez Workload Identity Federation — **bez klucza JSON**).

Wartości do podstawienia: `PROJECT_ID`. Repozytorium: `Krystian-lab/pdf-insight`. Region: `europe-central2` (Warszawa).

## 1. Google Cloud (raz, ok. 20 min)

```bash
PROJECT_ID=twoj-projekt
REGION=europe-central2
REPO="Krystian-lab/pdf-insight"
gcloud config set project $PROJECT_ID
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')

gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com

# Rejestr obrazów
gcloud artifacts repositories create pdf-insight --repository-format=docker --location=$REGION

# Klucz Gemini (https://aistudio.google.com/apikey) — tylko w Secret Manager.
# read -s: klucz nie pojawia się na ekranie ani w historii poleceń.
read -rsp "Wklej klucz Gemini i naciśnij Enter: " GEMINI_KEY; echo
printf '%s' "$GEMINI_KEY" | gcloud secrets create gemini-api-key --data-file=- --replication-policy=automatic
unset GEMINI_KEY

# Konto, na którym działa backend — dostęp wyłącznie do tego jednego sekretu
gcloud iam service-accounts create pdf-insight-runtime --display-name="PDF Insight API (runtime)"
gcloud secrets add-iam-policy-binding gemini-api-key \
  --member="serviceAccount:pdf-insight-runtime@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor

# Konto serwisowe dla GitHub Actions — role zawężone do tego, co robi deploy
gcloud iam service-accounts create github-deployer
SA="github-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
RUNTIME_SA="pdf-insight-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
# run.developer: tworzy i aktualizuje usługi, ale nie zmienia ich uprawnień (to robi run.admin)
gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA" --role=roles/run.developer
# push obrazów tylko do jednego rejestru
gcloud artifacts repositories add-iam-policy-binding pdf-insight --location=$REGION \
  --member="serviceAccount:$SA" --role=roles/artifactregistry.writer
# „działanie jako” wyłącznie konto runtime, a nie każde konto w projekcie (np. domyślne z rolą Editor)
gcloud iam service-accounts add-iam-policy-binding $RUNTIME_SA \
  --member="serviceAccount:$SA" --role=roles/iam.serviceAccountUser

# Workload Identity Federation — ufamy TYLKO temu repozytorium
gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers create-oidc github-oidc \
  --location=global --workload-identity-pool=github \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository == '${REPO}' && assertion.ref == 'refs/heads/main'"
gcloud iam service-accounts add-iam-policy-binding $SA \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github/attribute.repository/${REPO}"

echo "WIF_PROVIDER=projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github/providers/github-oidc"
echo "WIF_SERVICE_ACCOUNT=${SA}"
```

## 2. GitHub — Settings → Secrets and variables → Actions → **Variables**

Żadna z tych wartości nie jest sekretem (to identyfikatory i publiczne adresy), dlatego są zmiennymi.

| Zmienna | Przykład |
|---|---|
| `GCP_PROJECT` | `twoj-projekt` |
| `GCP_REGION` | `europe-central2` |
| `WIF_PROVIDER` | `projects/123…/locations/global/workloadIdentityPools/github/providers/github-oidc` |
| `WIF_SERVICE_ACCOUNT` | `github-deployer@twoj-projekt.iam.gserviceaccount.com` |
| `ALLOWED_ORIGINS` | `https://krystian-lab.github.io` (origin, bez ścieżki repo) |
| `VITE_API_URL` | adres Cloud Run, np. `https://pdf-insight-api-xxxx.a.run.app` (znany po 1. wdrożeniu backendu) |

## 3. GitHub Pages

Settings → Pages → Source: **GitHub Actions**.

## Kolejność pierwszego wdrożenia

1. Push → workflow `backend` wdraża API. Deployer nie może zmieniać uprawnień usługi, więc
   publiczny dostęp włączasz raz, ręcznie, kontem właściciela:
   `gcloud run services add-iam-policy-binding pdf-insight-api --region=$REGION --member=allUsers --role=roles/run.invoker`.
   Potem skopiuj URL z konsoli Cloud Run (lub z logu kroku *Smoke test* przy kolejnym wdrożeniu).
2. Ustaw `VITE_API_URL` → uruchom ręcznie workflow `frontend` (Actions → frontend → Run workflow).
3. Otwórz `https://krystian-lab.github.io/pdf-insight/` i wgraj PDF.
