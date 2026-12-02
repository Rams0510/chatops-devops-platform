import os, time, requests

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

def get_project():
    return gql("""query($id:String!){ project(id:$id){
        environments{edges{node{id name}}}
        services{edges{node{id name}}} } }""", {"id": PROJECT_ID})["project"]

def deploy_repo(repo_url, environment):
    owner, repo = repo_url.rstrip("/").split("/")[-2:]
    name = f"{repo}-{environment}".lower()[:40]
    project = get_project()

    env_id = next((e["node"]["id"] for e in project["environments"]["edges"]
                   if e["node"]["name"] == environment),
                  project["environments"]["edges"][0]["node"]["id"])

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

    try:
        domain = gql("""mutation($i:ServiceDomainCreateInput!){
            serviceDomainCreate(input:$i){domain}}""",
            {"i": {"serviceId": service_id, "environmentId": env_id}}
        )["serviceDomainCreate"]["domain"]
    except Exception:  # domain already exists
        d = gql("""query($p:String!,$e:String!,$s:String!){
            domains(projectId:$p, environmentId:$e, serviceId:$s){
            serviceDomains{domain}}}""",
            {"p": PROJECT_ID, "e": env_id, "s": service_id})
        domain = d["domains"]["serviceDomains"][0]["domain"]

    # wait up to 5 min for a real deployment result
    for _ in range(30):
        time.sleep(10)
        dep = gql("""query($i:DeploymentListInput!){
            deployments(input:$i, first:1){edges{node{status}}}}""",
            {"i": {"projectId": PROJECT_ID, "environmentId": env_id,
                   "serviceId": service_id}})["deployments"]["edges"]
        status = dep[0]["node"]["status"] if dep else "NONE"
        if status == "SUCCESS":
            return {"success": True, "url": f"https://{domain}"}
        if status in ("FAILED", "CRASHED"):
            return {"success": False, "error": f"Railway deployment {status}"}
    return {"success": False, "error": "Timed out waiting for deployment"}