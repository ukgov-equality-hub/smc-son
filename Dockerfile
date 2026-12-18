
# syntax=docker/dockerfile:1

# Same Python version as the GitHub Actions build (see .github/workflows/_build-and-deploy-shared.yml)
FROM python:3.13

# Install Node.js
RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.4/install.sh | bash && \. "$HOME/.nvm/nvm.sh" && nvm install 24 && node -v && npm -v
RUN \. "$HOME/.nvm/nvm.sh" && npm -v

EXPOSE 5000

RUN mkdir -p /app/
WORKDIR /app

# Install Python dependencies
COPY requirements.txt requirements.txt
RUN pip3 install -r requirements.txt

# Install Node.JS dependencies
COPY package.json package.json
COPY package-lock.json package-lock.json

#RUN \. "$HOME/.nvm/nvm.sh" && npm ci

# Build the JS and CSS files
#RUN \. "$HOME/.nvm/nvm.sh" && npm run build

ADD . .

CMD flask run --host=0.0.0.0 --debug
