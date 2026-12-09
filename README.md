# ApplyTrack

A small multi-cloud web application for tracking internship and job applications.
Users sign in with Microsoft Entra ID, keep a list of their applications and upload a CV (PDF)
for each one. Every upload triggers a serverless function that runs a rule-based ATS check on the CV.

> Work in progress. Sections below will be completed as the project is built.

## Architecture

_TBD_

## Which component runs on which cloud, and why

_TBD_

## How to deploy

1. **Bootstrap** (run once, locally): `infra/bootstrap` creates the Terraform state bucket,
   the GitHub OIDC identities for AWS and Azure, and the Azure resource group.
2. **AWS stack**: `infra/aws`
3. **Azure stack**: `infra/azure`
4. **CI/CD**: GitHub Actions plans on pull requests and deploys on merge to `main`.

## Resources created by hand, and why

| Item | Why it is not in Terraform |
|---|---|
| AWS and Azure budget alerts (USD 5) | Required before any resource is created. |
| Google Analytics 4 property | Not a cloud-provider resource. |
| GitHub repository variables | Identifiers only (no secrets); set once in the repository settings. |
| Local state of `infra/bootstrap` | The bootstrap stack creates the remote state bucket itself, so it cannot store its own state there. The file holds no secrets and is kept out of Git. |

## Cost

_TBD_

## Secrets management

_TBD_

## Limits of the ATS check

_TBD_

## Contribution

Single-member project: all work by Furkan.

## Demo video

_TBD_
