# AWS recovery notes

Configuration captured 30 November 2026 in eu-central-1. Provision a fresh environment from source. Seed demo data and retrieve deployment credentials through authorized stores. The AWS resource IDs and addresses are historical.

## avelius-production

```text
Compute: t3.medium, x86_64, AMI ami-05c004dfbe7bcbe3a, eu-central-1a. Choose a supported equivalent AMI when needed.
Boot: uefi. Reuse the corresponding VPC and subnet.
SSH key pair: none. IAM profile: AveliusProductionHost. IMDS tokens: required.
Disk /dev/xvda: 32 GiB gp3, encryption True, 3000 IOPS, 125 MiB/s.
Security group avelius-production-HostSecurity-fdiA7kehJ5QZ. Historical inbound:
  tcp 80-80 from 0.0.0.0/0
  tcp 443-443 from 0.0.0.0/0
Use the new public endpoint in DNS.
Read deploy/production.yaml, deploy/backend-release-access.yaml, docs/first-provisioning.md and docs/backend-release.md.
Provision private PostgreSQL, bootstrap roles over SSM, then apply both Alembic histories and seed. Publish a fresh signed release before routing doubleu.team. Review a CloudFormation change set before deploying because the retained stack can still list removed compute. Reuse or import the empty ECR repositories and release bucket if provisioning a fresh stack.
RDS: PostgreSQL 17.12, db.t4g.micro, 20 GiB gp3, database avelius, admin role avelius_admin, subnet group avelius-production.
Release infrastructure: ECR avelius/cases, avelius/encounters and avelius/frontend plus the versioned releases bucket.
CloudFormation parameter PostgresVersion = 17.12.
CloudFormation parameter ProvisionDatabase = true.
CloudFormation parameter HostImage = /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64.
```

## DNS for doubleu.team.

```text
Create a public zone and change nameserver delegation at the registrar. Recreate the following records, replacing former A values with the new endpoint addresses. Use the provider's new SOA and nameservers.

doubleu.team. 300 IN A <NEW_PUBLIC_IP>
dkong6klbmetdx4hjrw27dfsmf5eettq._domainkey.doubleu.team. 1800 IN CNAME dkong6klbmetdx4hjrw27dfsmf5eettq.dkim.amazonses.com
hm6fte4mwj33vql6mebbqzugijyetqob._domainkey.doubleu.team. 1800 IN CNAME hm6fte4mwj33vql6mebbqzugijyetqob.dkim.amazonses.com
iwjywzljolfbqptubmhoomqa4x4f56g7._domainkey.doubleu.team. 1800 IN CNAME iwjywzljolfbqptubmhoomqa4x4f56g7.dkim.amazonses.com
www.doubleu.team. 300 IN A <NEW_PUBLIC_IP>
```

Create the current certificate validation record if the chosen CA requires one.
