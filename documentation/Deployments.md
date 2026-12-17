
[SON State of the Nation data explorer](../README.md) >
[Developer documentation](README.md) >
Deployments

# Deployments

We use [GitHub Actions](https://docs.github.com/en/actions) for our deployments.  
Here are the [GitHub Actions pipelines for the SON service](https://github.com/ukgov-equality-hub/smc-son/actions).

## When are deployments run?
* Pushing to the `main` **branch** deploys to the `dev` environment  
  You can see the [dev deployments here](https://github.com/ukgov-equality-hub/smc-son/actions/workflows/build-and-deploy-dev.yml)

* Pushing a **tag** named `v*` deploys to the `production` environment  
  You can see the [production deployments here](https://github.com/ukgov-equality-hub/smc-son/actions/workflows/build-and-deploy-prod.yml)

* You can also run either deployment by hand, from its page in GitHub Actions ("Run workflow")

## What does a deployment do?
* **Terraform** creates / updates the AWS resources (the S3 bucket, the CloudFront distribution, etc.)
* **Build** builds the CSS and runs `freeze.py` to build the static site  
  The deployment stops here if `freeze.py` finds any broken internal links
* **Deploy** copies the static site to the S3 bucket and clears the CloudFront cache
