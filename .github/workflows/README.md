# Backend checks

backend.yml runs locked service suites, migrations and the cross-service HTTP gates on pushes and pull requests.

clients.yml builds the native learner and desktop workspace, and runs the learner regression suite on an iPhone simulator and the editor's publish flow in Chromium.

The infrastructure job validates the CloudFormation templates against the Frankfurt resource schemas.

On main the production job publishes the tested API images and runs migrations and activation on EC2. See the [backend release runbook](../../docs/backend-release.md).
