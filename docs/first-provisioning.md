# First production provisioning

Run these commands from the repository root. The operator and owner use the separate local profiles in the [access guide](HUMAN_DEPLOYMENT.md). For Frankfurt use `region=eu-central-1`. The first release uses an x86 t3.medium with 32 GiB of encrypted gp3, Single-AZ db.t4g.micro with 20 GiB of encrypted gp3, seven days of RDS backups, and one public IPv4. The two private database subnets have no internet route.

## Access and budget

With the owner profile, deploy the two dedicated roles and the project budget. Set `alert_email` in your shell. In Billing activate the user-defined cost allocation tag `Project` when AWS lists it. The budget tracks tagged spend before credits. Notifications are sent at 75 percent actual spend and 100 percent forecast against USD 200 per month. Usage attribution lags resource creation. Untagged costs, taxes and external providers need separate accounting.

```sh
region=eu-central-1
aws cloudformation deploy --profile avelius-bootstrap --region "$region" \
  --stack-name avelius-production-access --template-file deploy/production-access.yaml \
  --capabilities CAPABILITY_NAMED_IAM --tags Project=Avelius
aws cloudformation deploy --profile avelius-bootstrap --region "$region" \
  --stack-name avelius-budget --template-file deploy/budget.yaml \
  --parameter-overrides AlertEmail="$alert_email" --tags Project=Avelius
```

## Production change set

To stage the initial install, pass `ParameterKey=ProvisionDatabase,ParameterValue=false` alongside PostgresVersion on CREATE, then use UPDATE with `ParameterKey=ProvisionDatabase,ParameterValue=true` to add the database. Keep the database enabled on later updates. Inspect each change set before execution.

Select an orderable PostgreSQL 17 minor in this region. The Compose fixture uses 17.12. Use CREATE on first install (also for an empty REVIEW_IN_PROGRESS stack) or UPDATE for an existing deployment. Each change set needs a unique name.

```sh
account=$(aws sts get-caller-identity --profile avelius-deploy --query Account --output text)
change=foundation-$(date +%s)
aws cloudformation create-change-set --profile avelius-deploy --region "$region" \
  --stack-name avelius-production --change-set-type CREATE --change-set-name "$change" \
  --role-arn "arn:aws:iam::${account}:role/AveliusCloudFormationExecution" \
  --template-body file://deploy/production.yaml --parameters ParameterKey=PostgresVersion,ParameterValue=17.12 \
  --tags Key=Project,Value=Avelius
aws cloudformation wait change-set-create-complete --profile avelius-deploy --region "$region" \
  --stack-name avelius-production --change-set-name "$change"
aws cloudformation describe-change-set --profile avelius-deploy --region "$region" \
  --stack-name avelius-production --change-set-name "$change" \
  --query 'Changes[].ResourceChange.[Action,LogicalResourceId,Replacement]' --output table
aws cloudformation execute-change-set --profile avelius-deploy --region "$region" \
  --stack-name avelius-production --change-set-name "$change"
aws cloudformation wait stack-create-complete --profile avelius-deploy --region "$region" \
  --stack-name avelius-production
aws cloudformation describe-stacks --profile avelius-deploy --region "$region" \
  --stack-name avelius-production --query 'Stacks[0].Outputs' --output table
```

Use an authorized operations session to confirm the instance is SSM Online, cloud-init finished successfully, Docker and Compose report versions, and RDS reports available, private, encrypted and backed up. Check the current database endpoint and AWS CA from the application host. EC2 user data installs host tooling and trust material. Complete the application migrations, verified release and HTTPS probes before routing existing traffic.

## DNS cutover

Verify the authoritative hosted zone, the apex and www records, any other names on the old address, and whether the old host retains its IP after a stop. Preserve the existing record sets and TTLs for recovery. Verify the new origin with the intended hostname and certificate, then change the application records together, leaving mail and certificate-validation records in place. Check public resolution and HTTPS and allow cached records to expire before stopping the old instance. If its address was dynamically assigned, restarting it can require new DNS values.

## First-install HTTPS maintenance

For an explicitly scheduled outage, install the two maintenance files together on the host, set `PUBLIC_HOST` to the apex domain, and run `docker compose -f maintenance.compose.yaml up -d` in that directory. Point apex and www A records to the assigned Elastic IP. Caddy obtains certificates and responds with HTTP 503 until the first tested application release is ready. Verify the certificate and status for each name. Use the same Compose project and certificate volumes for the serving proxy. This maintenance response is separate from application readiness.
