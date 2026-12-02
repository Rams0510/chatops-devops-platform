import requests, os

def notify_slack(deployment, status, environment, run_url=""):
    token = os.environ.get("SLACK_BOT_TOKEN")
    channel = os.environ.get("SLACK_DEPLOY_CHANNEL", "#deployments")
    ok = status == "SUCCESS"
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": (
        f"{'✅' if ok else '❌'} *Deployment {status}*\n"
        f"*Repo:* {deployment.repo_url}\n*Environment:* `{environment}`\n"
        f"*Triggered by:* @{deployment.user_name}\n*Deployment ID:* `{deployment.id}`")}}]

    buttons = []
    if ok and deployment.url:
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
                       "text": f"🌐 *Live URL:* <{deployment.url}|{deployment.url}>"}})
        buttons.append({"type": "button", "style": "primary",
                        "text": {"type": "plain_text", "text": "🌐 Open Live App"},
                        "url": deployment.url})
    if run_url:
        buttons.append({"type": "button",
                        "text": {"type": "plain_text", "text": "🔗 View GitHub Run"},
                        "url": run_url})
    if buttons:
        blocks.append({"type": "actions", "elements": buttons})

    r = requests.post("https://slack.com/api/chat.postMessage",
        json={"channel": channel,
              "attachments": [{"color": "#36a64f" if ok else "#ff0000", "blocks": blocks}]},
        headers={"Authorization": f"Bearer {token}"})
    print(f"Slack notify: {r.status_code} {r.text[:120]}", flush=True)