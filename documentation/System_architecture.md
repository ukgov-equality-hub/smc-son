
[SON State of the Nation data explorer](../README.md) >
[Developer documentation](README.md) >
System architecture

# System architecture

The website is hosted on AWS, there is a [dev](https://dev.social-mobility.data.gov.uk/) and [prod](https://social-mobility.data.gov.uk/) environment. The current features are used:

* Route 53 to manage the domain name
* S3 to store the website (a static site, built by `freeze.py`)
* CloudFront to serve the website (a CloudFront Function handles HTTP Basic Authentication, redirects and page URLs)
* Certificate Manager for the HTTPS certificate

This is managed via Terraform

Please ask your manager for access to the AWS account.

# Terraform

Terraform files are stored in the `/terraform` folder.

# CI/CD & GitHub workflows

CI/CD is managed through GitHub Actions. Workflow files are located in the `/.github/workflows/` folder.

* **_build-and-deploy-shared.yml** is used by both the dev and production deployments: it runs Terraform, builds the static site and copies it to AWS (see [Deployments](Deployments.md))
* **build-and-deploy-dev.yml** and **build-and-deploy-prod.yml** pushes code to either the dev or production AWS environments
* **codeql-analysis.yml** scans the code for code quality
* **trivy-scan.yml** employs Trivy to scan the code base for vulnerabilities, erroneous password
