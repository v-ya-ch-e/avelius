# What I need from you to set up AWS

You can set up temporary CLI access now. The [first provisioning runbook](first-provisioning.md) deploys the production infrastructure and its execution role after the region and spending range are agreed. [Implementation plan](../plans_and_specs/DEPLOYMENT_PLAN.md)

1. **Choose the destination.** Share the AWS account ID, region, public hostname, monthly spending range and alert contact. Mention any existing VPC or DNS zone to reuse and any required retention period. I can propose sizes and show you estimated charges before provisioning.
2. **Sign in from the terminal that will run the commands.** For a personal account, use your existing AWS Console sign-in with AWS CLI v2.32.0 or later. If the SSO wizard is asking for a start URL, press Ctrl+C. Check the CLI version, then start a browser login. Choose the profile's default AWS region if prompted. [AWS CLI browser login](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)

   ```sh
   aws --version
   aws login --profile avelius-bootstrap
   aws sts get-caller-identity --profile avelius-bootstrap --query '{Account:Account,Arn:Arn}'
   ```

   Confirm the account. If the ARN ends in `:root`, follow the [personal account steps below](#set-up-the-operator-in-a-personal-account) to set up the operator. Use the resulting `avelius-deploy` profile for project work. A separate cloud runner needs its own authorized session. Keep credentials and login cache files private.

3. **Arrange GitHub, DNS and provider access.** Delegate the GitHub `production` environment or have a maintainer set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_SESSION_TOKEN` when temporary, using the separate release identity. Renew temporary credentials before expiry. Enter the ElevenLabs, webhook and review-provider settings through a protected file or secret-entry UI. From the repository, a maintainer can upload the completed multiline configuration, with `runtime_file` pointing to a private file outside the checkout.

   ```sh
   gh secret set PRODUCTION_ENV_FILE --env production < "$runtime_file"
   ```

   If DNS is outside the delegated account, add the record I supply after provisioning. If you administer ElevenLabs, register `https://<your-host>/webhooks/elevenlabs` for `post_call_transcription`, disable audio callbacks and raw audio retention, and set the agreed transcript retention window.

I can then create and verify the network, EC2 host, RDS database, IAM roles, ECR repositories, S3 release bucket, SSM access and delegated DNS. Once the application and workflow exist, GitHub Actions handles releases. The team supplies a target iOS device for the final live-audio check.

## Set up the operator in a personal account

1. In IAM → Users → Create user, create `avelius-operator` with AWS Management Console access. Choose “I want to create an IAM user” if prompted. Set the password locally. Under “Attach policies directly” select `SignInLocalDevelopmentAccess`. Open the user's Security credentials → Assign MFA device and register your device. The CLI uses the browser sign-in and MFA. Leave the user's access keys empty. [AWS login permissions](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)
2. From the repository root, in the terminal with your existing owner profile, apply the [IAM role template](../deploy/bootstrap-role.yaml). Use the region you intend for the project. The template creates one IAM role. If the user or role name already belongs to another project, stop before applying.

   ```sh
   region=$(aws configure get region --profile avelius-bootstrap)
   aws cloudformation deploy --profile avelius-bootstrap --region "$region" \
     --stack-name avelius-access --template-file deploy/bootstrap-role.yaml \
     --capabilities CAPABILITY_NAMED_IAM --no-fail-on-empty-changeset
   ```

   If `region` is empty or differs from the region you want, set it explicitly before the deploy command (for Frankfurt, `region=eu-central-1`). The stack should finish with `CREATE_COMPLETE` on first use. For `Invalid principal`, check that the IAM user was created in the same account at the default path. Allow IAM changes a moment to propagate.
3. In the same shell, read the role ARN, then log in using a separate profile. Select the IAM user `avelius-operator` in the browser. If the browser offers the owner session, choose to sign in to another identity using the account ID, IAM username, password and MFA.

   ```sh
   role_arn=$(aws cloudformation describe-stacks --profile avelius-bootstrap --region "$region" \
     --stack-name avelius-access --query 'Stacks[0].Outputs[?OutputKey==`BootstrapRoleArn`].OutputValue | [0]' --output text)
   aws login --profile avelius-operator --region "$region"
   aws sts get-caller-identity --profile avelius-operator --query Arn --output text
   ```

   Check that the ARN ends in `user/avelius-operator` before continuing.
4. Configure the project profile to assume the role. Verify both the identity and a permitted read of the access stack.

   ```sh
   aws configure set source_profile avelius-operator --profile avelius-deploy
   aws configure set role_arn "$role_arn" --profile avelius-deploy
   aws configure set region "$region" --profile avelius-deploy
   aws sts get-caller-identity --profile avelius-deploy --query Arn --output text
   aws cloudformation describe-stacks --profile avelius-deploy --stack-name avelius-access \
     --query 'Stacks[0].StackStatus' --output text
   aws logout --profile avelius-bootstrap
   ```

   The ARN should contain `assumed-role/AveliusBootstrap/` and the stack should report `CREATE_COMPLETE` or `UPDATE_COMPLETE`. Sign back in with `aws login --profile avelius-operator` when the operator's session expires. Production change sets use the separate `AveliusCloudFormationExecution` service role from [production-access.yaml](../deploy/production-access.yaml).
