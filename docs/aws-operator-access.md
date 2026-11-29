# AWS operator access

Use separate owner and operator profiles for initial provisioning. Sign in from the workstation that runs the provisioning commands. AWS CLI v2.32.0 and later supports browser sign-in. Verify the account before applying an infrastructure template. [AWS CLI browser login](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)

```sh
aws --version
aws login --profile avelius-bootstrap
aws sts get-caller-identity --profile avelius-bootstrap --query '{Account:Account,Arn:Arn}'
```

The protected GitHub production environment uses OIDC for automated releases. Configure the release role, public DNS and separate OpenAI project credentials through the provisioning and release runbooks. [First production provisioning](first-provisioning.md) · [GitHub release setup](backend-release.md)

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
