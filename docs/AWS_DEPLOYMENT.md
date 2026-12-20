# AWS Deployment Guide — Clear Air Window

This architecture uses **only** the four mandatory AWS services:
1. **Amazon DynamoDB** (`PAY_PER_REQUEST` on-demand tables with TTL)
2. **AWS Lambda** (5 Python 3.11 functions + Function URL for `dashboard_api`)
3. **Amazon EventBridge** (15-minute scheduled rule invoking `data_collector`)
4. **AWS Amplify Hosting** (React + TypeScript + Vite frontend)

---

## 1. Prerequisites
- AWS CLI v2 configured (`aws configure`)
- AWS SAM CLI installed (`sam --version`)
- Git repository pushed to GitHub / GitLab / CodeCommit (for AWS Amplify)
- Optional API keys: `OPENAQ_API_KEY` and `CPCB_API_KEY` (data.gov.in)

## 2. Deploy Backend (DynamoDB + Lambdas + EventBridge)
Run from the repository root:
```powershell
.\infra\deploy.ps1 -StackName clear-air-window -Region ap-south-1 -OpenAQKey "<key>" -CpcbKey "<key>"
```
Note the `DashboardApiUrl` printed at the end of the deployment (e.g. `https://<id>.lambda-url.ap-south-1.on.aws/`).

### Seed Initial Verified Coimbatore Grounds into DynamoDB
```powershell
$env:STORAGE_BACKEND="dynamodb"
$env:AWS_REGION="ap-south-1"
$env:DYNAMODB_GROUNDS_TABLE="clear-air-grounds-prod"
python -c "import json, sys; sys.path.insert(0,'backend'); from clear_air.db import get_repository; from clear_air.schemas import Ground; repo=get_repository(); [repo.save_ground(Ground(**g)) for g in json.load(open('backend/data/verified_grounds.json'))]; print('Seeded 3 Coimbatore grounds')"
```

## 3. Deploy Frontend on AWS Amplify Hosting
1. Open the **AWS Amplify Console** -> **Create new app** -> **Host web app**.
2. Connect your Git repository and select the `main` branch.
3. Amplify auto-detects `frontend/amplify.yml` (monorepo `appRoot: frontend`).
4. Under **Environment variables**, add:
   - `VITE_API_BASE_URL` = `<DashboardApiUrl from step 2>`
   - `VITE_DEFAULT_CITY` = `Coimbatore`
5. Click **Save and deploy**. Amplify builds `dist/` and serves it over HTTPS.
6. Update the `CorsAllowedOrigin` parameter in `infra/template.yaml` to your Amplify URL (e.g. `https://main.<app-id>.amplifyapp.com`) for strict production CORS.

## 4. Cost & Free-Tier Assumptions
- **AWS Lambda**: 1M free requests & 400,000 GB-seconds/month. `data_collector` running every 15 min = ~2,880 invocations/month (< 0.3% of free tier).
- **Amazon EventBridge**: Scheduled rules are free.
- **Amazon DynamoDB**: 25 GB storage + 25 WCU/RCU free tier; `PAY_PER_REQUEST` avoids idle provisioned costs. TTL (`observation_ttl_days=30`, `prediction_ttl_days=7`) prevents unbounded storage growth.
- **AWS Amplify**: 1,000 build minutes/month and 15 GB served/month in Free Tier.
- **Avoided Paid Services**: No SageMaker, Bedrock, NAT Gateway, or API Gateway required (uses Lambda Function URL directly).
