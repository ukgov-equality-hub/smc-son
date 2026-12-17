
[SON State of the Nation data explorer](../README.md) >
Developer documentation

# Developer documentation

Information for new developers:
* [Accounts you will need to develop the service](Accounts_you_will_need_to_develop_the_service.md)
* [Software to install](Software_to_install.md)
* [Getting the code running](Getting_the_code_running.md)

Environments and deployments:
* [Our environments](Our_environments.md)
* [Deployments](Deployments.md)
* [HTTP Basic Authentication](HTTP_Basic_Authentication.md)

Website setup:
* [System architecture](System_architecture.md)
* [Data and content structure and editing](Data_and_content_structure_and_editing.md)
* [Charts](Charts.md)
* [Maps](Maps.md)
* [Data tables](Data_tables.md)

## Required software

The site is a Flask app (Python 3.13), which we run locally in Docker. Node is used to build the CSS.
When we deploy, `freeze.py` turns the Flask app into a static site, which is hosted on AWS S3 and CloudFront (see [System architecture](System_architecture.md)).
Python packages can be found in *requirements.txt* and Node packages in *package.json*.

To run the site, install Docker and run:  
`docker-compose up --build`

To tear down the site, run:  
`docker-compose down`

After changing *.scss pages, run `npm run build` to compile static css files.

The site uses Google Analytics to track user behaviour, please ask your manager for access to the GA property.

## How-to:
