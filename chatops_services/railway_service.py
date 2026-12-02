import os, time, requests
from chatops_services.github_service import parse_repo, detect_project_type, inject_deployment_files

API = "https://backboard.railway.app/graphql/v2"
TOKEN = os.environ.get("RAILWAY_TOKEN", "")
PROJECT_ID = os.environ.get("RAILWAY_PROJECT_ID", "")

def gql(query, variables=None):
    r = requests.post(API, json={"query": query, "variables": variables or {}},
                      headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30)
    data = r.json()
    if data.get("errors"):
        raise Exception(data["errors"][0]["message"])
    return data["data"]

def get_domain(service_id, env_id):
    try:
        return gql("""mutation($i:ServiceDomainCreateInput!){
            serviceDomainCreate(input:$i){domain}}""",
            {"i": {"serviceId": service_id, "environmentId": env_id,
                   "targetPort": 8080}})["serviceDomainCreate"]["domain"]
    except Exception:
        d = gql("""query($p:String!,$e:String!,$s:String!){
            domains(projectId:$p, environmentId:$e, serviceId:$s){
            serviceDomains{domain}}}""",
            {"p": PROJECT_ID, "e": env_id, "s": service_id})
        return d["domains"]["serviceDomains"][0]["domain"]

def deploy_repo(repo_url, environment):
    owner, repo = parse_repo(repo_url)
    name = f"{repo}-{environment}".lower()[:40]
    inject_deployment_files(owner, repo, detect_project_type(owner, repo))

    project = gql("""query($id:String!){ project(id:$id){
        environments{edges{node{id name}}}
        services{edges{node{id name}}} } }""", {"id": PROJECT_ID})["project"]
    envs = project["environments"]["edges"]
    env_id = next((e["node"]["id"] for e in envs if e["node"]["name"] == environment),
                  envs[0]["node"]["id"])
    svc = next((s["node"] for s in project["services"]["edges"]
                if s["node"]["name"] == name), None)

    if svc:
        service_id = svc["id"]
        gql("""mutation($e:String!,$s:String!){
            serviceInstanceRedeploy(environmentId:$e, serviceId:$s)}""",
            {"e": env_id, "s": service_id})
    else:
        service_id = gql("""mutation($i:ServiceCreateInput!){
            serviceCreate(input:$i){id}}""",
            {"i": {"projectId": PROJECT_ID, "name": name,
                   "source": {"repo": f"{owner}/{repo}"}}})["serviceCreate"]["id"]
        gql("""mutation($e:String!,$s:String!){
            serviceInstanceDeployV2(environmentId:$e, serviceId:$s)}""",
            {"e": env_id, "s": service_id})

    domain = get_domain(service_id, env_id)

    for _ in range(18):
        time.sleep(10)
        edges = gql("""query($i:DeploymentListInput!){
            deployments(input:$i, first:1){edges{node{status}}}}""",
            {"i": {"projectId": PROJECT_ID, "environmentId": env_id,
                   "serviceId": service_id}})["deployments"]["edges"]
        status = edges[0]["node"]["status"] if edges else "NONE"
        print(f"Railway status: {status}", flush=True)
        if status == "SUCCESS":
            return {"success": True, "url": f"https://{domain}"}
        if status in ("FAILED", "CRASHED"):
            return {"success": False, "error": f"Railway deployment {status}"}
    return {"success": False, "error": "Timed out waiting for deployment"}