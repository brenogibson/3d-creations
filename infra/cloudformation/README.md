# AWS deployment (CloudFormation)

Two stacks keep concerns separate:

| Stack | File | What it creates |
|-------|------|-----------------|
| Network | `01-network.yaml` | VPC (2 AZs), public + private subnets, NAT, S3 Gateway endpoint, VPC Flow Logs |
| Application | `02-app.yaml` | KMS CMK, S3 (uploads/web/logs), Cognito, ECS Fargate + ALB, WAF, CloudFront |

The WAF is `Scope: CLOUDFRONT` so **the application stack must be deployed
in `us-east-1`** (CloudFront-scoped WAFs can only live there). The network
stack can live in any single region — most customers deploy both in
`us-east-1` for simplicity.

## Security & privacy design

- **Compute isolation** — ECS tasks run in private subnets only. The ALB is
  internet-facing but its Security Group allows ingress only from CloudFront's
  managed prefix list, and its listener requires a secret header
  (`AlbAuthHeaderName` / `AlbAuthHeaderValue`) that CloudFront injects.
  Direct ALB hits return `403`.
- **Encryption at rest** — A dedicated KMS CMK with automatic key rotation
  encrypts the uploads bucket and CloudWatch log group. The static website
  bucket uses SSE-S3 (it's public content served via CloudFront).
- **Encryption in transit** — CloudFront enforces TLS >= 1.2 and uses its
  managed SecurityHeaders response policy (HSTS, XFO, etc.).
- **Data retention / privacy** — Because uploads contain customer imagery,
  the uploads bucket has a **7-day lifecycle expiration** and a 3-day expiry
  for noncurrent versions. Logs buckets retain 365 days for audit.
- **Identity** — Cognito user pool with **MFA enforced** (TOTP), strict
  password policy (12+ chars, upper/lower/digit/symbol), advanced security
  features on. `AdminCreateUserOnly` — no self-signup.
- **IAM least-privilege** — The task role can only read/write objects inside
  the uploads bucket and use the app CMK. No broad `s3:*` or `kms:*`.
- **Runtime hardening** — The container runs non-root, read-only rootfs,
  writable volumes scoped to `/tmp`, model cache, and uploads.
- **WAF** — AWS managed CommonRuleSet + KnownBadInputs + IP rate limiting
  (2000 requests / 5 minutes).
- **Audit** — VPC Flow Logs to CloudWatch Logs, ALB and CloudFront access
  logs to the logs bucket. Enable CloudTrail at the account level (outside
  this template).

## Deployment

Prereqs: AWS CLI v2, an ECR repo with the backend image already pushed.

```bash
REGION=us-east-1
AWS_ACCT=$(aws sts get-caller-identity --query Account --output text)

# 1) network
aws cloudformation deploy \
  --region "$REGION" \
  --stack-name heatmap-net \
  --template-file infra/cloudformation/01-network.yaml \
  --parameter-overrides Environment=prod

# 2) app
aws cloudformation deploy \
  --region "$REGION" \
  --stack-name heatmap-app \
  --template-file infra/cloudformation/02-app.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
      Environment=prod \
      NetworkStackName=heatmap-net \
      BackendImage="$AWS_ACCT.dkr.ecr.$REGION.amazonaws.com/heatmap-backend:latest" \
      AlbAuthHeaderValue="$(openssl rand -hex 24)" \
      AdminEmail=ops@example.com

# 3) build + upload the static site
(cd frontend && npm install && npm run build)
BUCKET=$(aws cloudformation describe-stacks \
    --stack-name heatmap-app \
    --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" \
    --output text)
aws s3 sync frontend/dist "s3://$BUCKET/" --delete
```

The stack output `DistributionDomain` is your app URL. The admin receives a
one-time password at `AdminEmail`; first login forces an MFA enrollment.

## Rotating the shared secret

The CloudFront→ALB shared secret (`AlbAuthHeaderValue`) should be rotated on a
schedule. Update the stack parameter; CloudFormation updates the ALB listener
rule and the CloudFront origin custom header atomically.

## What this template does NOT include

- ACM certificate + custom domain (add via Route53 + ACM in us-east-1).
- AWS Config / Security Hub / GuardDuty — enable at account level.
- Backup Vault for RPO beyond S3 versioning — add if required.
- Per-tenant data isolation — for multi-tenant deployments, prefix uploads by
  tenant id and scope the task role with `s3:prefix` conditions.
