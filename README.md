# ApplyTrack

A small multi-cloud web application for tracking internship and job applications.
Users sign in with Microsoft Entra ID, keep a list of their applications and upload a CV (PDF)
for each one. Every upload triggers a serverless function that runs a rule-based ATS
(Applicant Tracking System) check on the CV and shows the score next to the application.

**Demo video:** https://youtu.be/EngsrgSrRRc

**Live application:** https://ashy-rock-0a57e380f.5.azurestaticapps.net
(the environment is destroyed with `terraform destroy` after the recording to avoid costs, so
this link may no longer work; the video shows the application running)

## Architecture

```mermaid
flowchart LR
    U([User's browser])
    GA[Google Analytics 4]

    subgraph Azure
        E[Entra ID<br/>app registration]
        SWA[Static Web Apps<br/>front end]
        FN[Azure Functions<br/>Python API]
        KV[Key Vault<br/>AWS key pair]
    end

    subgraph AWS
        DDB[(DynamoDB<br/>applications)]
        S3[(S3<br/>private CV bucket)]
        L[Lambda<br/>ATS check]
    end

    U -->|1. load the page| SWA
    U -->|2. sign in, get a token| E
    U -->|3. API call with bearer token| FN
    U -.->|events| GA
    FN -->|token signing keys| E
    FN -->|managed identity| KV
    FN -->|read and write| DDB
    FN -->|store PDF, create signed link| S3
    S3 ==>|4. ObjectCreated event| L
    L -->|score and issues| DDB
```

**Sign-in and API calls.** The page signs the user in with MSAL and gets an access token for the
`access_as_user` scope. The API checks the signature, issuer, audience, expiry and scope of the
token on every request, and uses the Entra object id (`oid`) as the DynamoDB partition key, so
users can only reach their own records.

**CV upload and ATS check (event-driven).** The API accepts a PDF of up to 5 MB, stores it in the
private bucket and marks the CV as `pending`. The S3 `ObjectCreated` event starts the Lambda
function, which reads the PDF, scores it and writes the result to DynamoDB. Nothing calls the
function over HTTP. The page polls the API until the result is there.

**CV download.** The API creates a signed S3 link that is valid for 60 seconds. The bucket itself
blocks all public access.

## Which component runs on which cloud, and why

| Component | Cloud | Service | Why |
|---|---|---|---|
| Front end | Azure | Static Web Apps (Free) | Free static hosting with HTTPS, no server to run |
| API | Azure | Functions (Flex Consumption) | Scales to zero; its managed identity reads Key Vault without a password |
| Sign-in | Azure | Entra ID | Required by the assignment; managed in Terraform with the rest of the Azure stack |
| Secrets | Azure | Key Vault | Sits next to the only component that needs the secrets, the API |
| Database | AWS | DynamoDB | Always-free tier, no server; every query is a key lookup per user |
| File storage | AWS | S3 (private) | Cheap, with native events to Lambda |
| Event function | AWS | Lambda (Python) | Started directly by S3 events; runs for a moment per upload |
| Terraform state | AWS | S3 (versioned, encrypted) | One place for the state of both stacks, with native locking |
| Analytics | Google | Analytics 4 | Page views and the custom events `add_application`, `upload_cv` and `ats_result` |
| CI/CD | GitHub | Actions with OIDC | Short-lived access to both clouds, no stored keys |

**Regions.** AWS runs in Frankfurt (`eu-central-1`). The API, Key Vault and storage run in
`germanywestcentral`, also Frankfurt, because the API talks to DynamoDB and S3 on every request.
The Static Web App resource is in `eastus2`: the service exists in only a few regions and West
Europe did not accept new customers. Its files are served from a global network, and no
application data passes through it.

**Why CVs are uploaded through the API.** Uploading from the browser straight to S3 would need the
Static Web App address in the bucket's CORS rules, while the Azure stack already needs the bucket
name. Going through the API avoids that circular dependency between the two stacks.

## Repository layout

```
frontend/            single-page app (plain JavaScript, Vite, MSAL)
backend/             API on Azure Functions (Python) and its tests
lambda/ats_check/    event-triggered ATS check (Python) and its tests
infra/bootstrap/     state bucket, GitHub OIDC identities, Azure resource group (run once)
infra/aws/           DynamoDB, S3, Lambda, IAM user of the API
infra/azure/         Static Web App, Functions, Key Vault, Entra ID app
scripts/             build, configuration and teardown scripts
.github/workflows/   pull request checks and plan, deployment
```

## How to deploy

### 1. Prerequisites

- An AWS account and an Azure subscription, with a budget alert on each
- A Google Analytics 4 web data stream (measurement id `G-...`)
- Terraform 1.10+, AWS CLI, Azure CLI, Python 3.12+, Node.js 22+
- Signed in with `aws login` and `az login`

### 2. Bootstrap (once, locally)

Set `github_repo`, `github_owner_id` and `github_repo_id` in `infra/bootstrap/variables.tf` to your
repository, then:

```bash
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output github_variables
```

Copy the printed values to **Settings > Secrets and variables > Actions > Variables** on GitHub,
and add `GA_MEASUREMENT_ID`. The Secrets tab stays empty.

### 3. Everything else: GitHub Actions

| Workflow | Runs on | What it does |
|---|---|---|
| `pr.yml` | pull request to `main` | lint, unit tests, front-end build, `terraform fmt` and `validate`, then `terraform plan` of both stacks in the job summary |
| `deploy.yml` | merge to `main` | same checks, `terraform apply` of `infra/aws` and then `infra/azure`, deploys the front end and the API, checks that the application answers |

The two workflows use different cloud identities. The pull request identity cannot change any
resource; the deploy identity is trusted only on the `main` branch.

On the very first deployment of `infra/azure`, Terraform can stop with *"Provider produced
inconsistent final plan"* for the Function App's CORS setting, because the address of the Static
Web App is not known yet. This is a provider bug; running the workflow again completes it.

### 4. Run the stacks locally (optional)

```bash
export TF_VAR_state_bucket=<TF_STATE_BUCKET>
python scripts/build_lambda.py
terraform -chdir=infra/aws init -backend-config="bucket=$TF_VAR_state_bucket"
terraform -chdir=infra/aws plan
terraform -chdir=infra/azure init -backend-config="bucket=$TF_VAR_state_bucket"
terraform -chdir=infra/azure plan
```

### Tests

```bash
pip install -r backend/requirements-dev.txt -r lambda/ats_check/requirements-dev.txt
(cd backend && python -m pytest)
(cd lambda/ats_check && python -m pytest)
```

### Teardown

```powershell
./scripts/destroy-all.ps1
```

Destroys the Azure stack, the AWS stack and the bootstrap stack in that order, then lists anything
left on either cloud. Every resource that supports tags carries `project = applytrack`.

## Resources created by hand, and why

| Item | Why it is not in Terraform |
|---|---|
| AWS and Azure budget alerts (USD 5) | Required before any resource is created. |
| Google Analytics 4 property | Not a resource of either cloud provider. |
| GitHub repository variables and branch protection | Repository settings, set once. The variables are identifiers, not secrets. |

`infra/bootstrap` is Terraform too, but it is applied locally and not by the pipeline: it creates
the state bucket and the identities the pipeline itself needs. For the same reason its state is a
local file, which holds no secrets and is kept out of Git.

## Secrets management

The only secret in the system is the AWS key pair the API uses to reach DynamoDB and S3.

1. `infra/aws` creates the IAM user `applytrack-api`. It can read and write items in one table and
   objects under `cv/` in one bucket, and nothing else.
2. `infra/azure` reads the key pair from the remote state and stores it in Key Vault.
3. The Function App settings contain only Key Vault *references*. The platform resolves them with the
   app's managed identity, which may only read secrets.

- **GitHub** holds no cloud keys. Each workflow run exchanges a short-lived GitHub OIDC token for
  temporary credentials on both clouds.
- **The Static Web Apps deployment token** is read during the deployment, masked in the log and
  never stored.
- **Terraform state contains the key pair in plain text**, as Terraform always stores the values it
  manages. The state bucket is therefore private, encrypted, versioned and TLS-only.
- **The pull request identity can read sensitive values**, because `terraform plan` needs the
  state and the current settings of every resource. Plans therefore run only for branches of this
  repository: pull requests from forks get no cloud access, and plan files are never uploaded.

## The ATS check and its limits

An Applicant Tracking System usually converts a CV to plain text, splits it into sections and fills
in fields such as contact details, dates and skills, which recruiters then search and filter. The
check follows those steps and scores how likely they are to work:

| Group | Rule | Points |
|---|---|---|
| Readability | At least 200 characters of text can be extracted | 15 |
| | Few unreadable characters | 5 |
| | 1-2 pages (3 pages: 2 points) | 5 |
| | File is at most 2 MB | 5 |
| Contact | Email address | 10 |
| | Phone number | 5 |
| | LinkedIn, GitHub or portfolio address written as text | 5 |
| Sections | Education, Experience and Skills, each under a clear heading (5 points if only mentioned) | 10 each |
| Content | Dates for jobs and schools | 5 |
| | At least 5 separate skills in the Skills section | 5 |
| | At least 2 action verbs, such as *built* or *improved* | 5 |
| | 100 to 1,200 words | 5 |

The rules add up to 100 and a score of 70 or more passes. Headings and verbs are recognised in
English and Turkish. Two cases can never pass: a **scanned CV**, because there is no OCR, and a
document that is **not a CV**. The second is recognised by its sections: with fewer than two of the
three, or with none under a heading, the score is capped at 40.

This is a **rule-based heuristic**, not the result of any real ATS product:

- It looks at whether software can read the CV, not at how good the candidate is.
- Real systems mainly compare a CV with one job posting, through recruiter searches and
  application questions. The check does not know the posting, so it does not match keywords.
- It does not detect multi-column layouts, and a document written to imitate a CV can pass.

Uploaded CVs are deleted automatically after 30 days.

## Cost

Estimate for the project period (a few days, one or two users):

| Item | Expected |
|---|---|
| DynamoDB (5 RCU / 5 WCU), Lambda, S3, CloudWatch Logs | about USD 0, within or close to the free tiers |
| Azure Functions (Flex Consumption) | about USD 0, within the monthly free grant |
| Storage account of the Function App | a few cents |
| Key Vault | a few cents (charged per operation) |
| Static Web Apps (Free), Entra ID, Google Analytics, GitHub Actions (public repository) | USD 0 |
| **Total** | **USD 0-2** (limit: USD 30) |

Nothing runs permanently: there are no virtual machines, NAT gateways or managed clusters.

### Actual cost

Taken on 13 December 2026, before the recording, for 1-13 December. Resources were created on
10 December.

| Cloud | Actual cost |
|---|---|
| AWS | USD 0.00 |
| Azure (`applytrack-rg`) | less than USD 0.01 |

**AWS Cost Explorer**, whole account, by service. Services that ApplyTrack does not use (for
example Glue, SNS, VPC) come from earlier tests on this account and also cost USD 0.

![AWS cost overview](docs/cost/aws-cost-overview.png)

![AWS cost by service](docs/cost/aws-cost-by-service.png)

**Azure Cost Management**, resource group `applytrack-rg`.

![Azure cost analysis](docs/cost/azure-cost-analysis.png)

## What could be improved

- Replace the long-lived AWS key pair with OIDC federation from the Function App's managed identity
  to an AWS role, which would leave no secret to store.
- Scan uploads for malware before they can be downloaded.
- Send a reminder when an application has had no update for some time.

## Contribution

Single-member project: all work by Furkan.
