import os, base64, requests

HEADERS = {
    "Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN')}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

def parse_repo(repo_url):
    p = repo_url.rstrip("/").split("/")
    return p[-2], p[-1]

def detect_project_type(owner, repo):
    checks = {"python": ["requirements.txt", "app.py", "main.py"],
              "node": ["package.json", "index.js", "server.js"]}
    for kind, files in checks.items():
        for f in files:
            r = requests.get(f"https://api.github.com/repos/{owner}/{repo}/contents/{f}",
                             headers=HEADERS)
            if r.status_code == 200:
                return kind
    return "static"

def get_dockerfile(kind):
    if kind == "python":
        return ("FROM python:3.11-slim\nWORKDIR /app\nCOPY requirements.txt .\n"
                "RUN pip install --no-cache-dir -r requirements.txt\nCOPY . .\n"
                "ENV PORT=8080\nEXPOSE 8080\nCMD [\"python\", \"app.py\"]\n")
    if kind == "node":
        return ("FROM node:18-slim\nWORKDIR /app\nCOPY package*.json ./\nRUN npm install\n"
                "COPY . .\nENV PORT=8080\nEXPOSE 8080\nCMD [\"npm\", \"start\"]\n")
    return ("FROM nginx:alpine\nCOPY . /usr/share/nginx/html\n"
            "COPY nginx.conf /etc/nginx/conf.d/default.conf\nEXPOSE 8080\n")

NGINX_CONF = "server {\n  listen 8080;\n  root /usr/share/nginx/html;\n  index index.html;\n}\n"

def put_file(owner, repo, path, content):
    url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
    body = {"message": f"chore: add {path} [chatops-auto]",
            "content": base64.b64encode(content.encode()).decode()}
    old = requests.get(url, headers=HEADERS)
    if old.status_code == 200:
        body["sha"] = old.json()["sha"]
    r = requests.put(url, headers=HEADERS, json=body)
    if r.status_code not in (200, 201):
        raise Exception(f"GitHub write failed for {path}: {r.status_code}")

def inject_deployment_files(owner, repo, kind):
    put_file(owner, repo, "Dockerfile", get_dockerfile(kind))
    if kind == "static":
        put_file(owner, repo, "nginx.conf", NGINX_CONF)