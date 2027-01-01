# ADR-015: Keep the runtime `.env` in SSM Parameter Store, rendered by Terraform

## Status
Accepted

## Context

Instances in the Auto Scaling group boot from a pre-baked AMI with no internet route (private subnets, VPC endpoints only, ADR-011). They need the application `.env`, which contains database and cache credentials and endpoints that only exist once Terraform has created RDS and ElastiCache. Compose files and monitoring config are fetched separately from an S3 bucket as tarballs.

## Decision

Store the `.env` as one SSM Parameter Store `SecureString` (`/urlshortener/env`). Terraform renders it with `templatefile()` (`infra/templates/env.tftpl`) from real resource attributes, so endpoints and credentials never get copied by hand. The parameter has `lifecycle { ignore_changes = [value] }`. Instances read it at boot through their IAM role, with a retry loop for the `ParameterNotFound` race on a fresh apply.

## Consequences

- No secrets in user-data, the AMI, or the compose files.
- The rendered values are in Terraform state, so the state must be protected.
- `ignore_changes = [value]` stops Terraform overwriting manual edits, but a change to `env.tftpl` does not reach the stored value on its own. It needs a targeted replace of the parameter. Importing an existing parameter with that lifecycle block also didn't reconcile the value until the block was removed temporarily.
- The `.env` is read at boot only, so changes need an instance refresh.
- One parameter holds everything, so there is no per-secret rotation.

## Alternatives considered

- **AWS Secrets Manager.** Adds a per-secret cost and rotation features this project doesn't use.
- **Values in user-data.** They are visible in instance metadata and the console.
- **Baking the `.env` into the AMI.** The values don't exist when the AMI is built.
- **A plain file in S3.** Weaker access control and no encryption-by-default semantics for secrets.
