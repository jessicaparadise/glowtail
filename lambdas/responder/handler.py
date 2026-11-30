import json
import os
import re
import time

import boto3
from botocore.config import Config

logs = boto3.client("logs")
route53 = boto3.client("route53")
sns = boto3.client("sns")
bedrock = boto3.client(
    "bedrock-runtime",
    config=Config(
        connect_timeout=3,
        read_timeout=10,
        retries={"max_attempts": 2, "mode": "standard"},
    ),
)

TOPIC_ARN = os.environ["TOPIC_ARN"]
LOOKBACK_MINUTES = 10
MODEL_ID = os.environ["MODEL_ID"]

SECRET_PATTERNS = [
    (re.compile(r"\b(AKIA|ASIA)[A-Z0-9]{16}\b"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(r"(?i)(secret|password|passwd|token|api[_-]?key)(\s*[=:]\s*)\S+"),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"(?i)bearer\s+[a-z0-9._\-]+"), "Bearer [REDACTED]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[REDACTED_EMAIL]"),
]

PROMPT = """You are an on-call assistant. An AWS alarm just fired.
Using only the evidence below, reply in plain English with three short lines:
What broke:
Likely cause:
Where to look first:
If the evidence is not enough to tell, say so. Do not invent details.

{context}"""


def scrub(text):
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def ask_claude(context):
    response = bedrock.converse(
        modelId=MODEL_ID,
        messages=[
            {"role": "user", "content": [{"text": PROMPT.format(context=context)}]}
        ],
        inferenceConfig={"maxTokens": 300, "temperature": 0},
    )
    return response["output"]["message"]["content"][0]["text"].strip()

def get_dimensions(event):
    metrics = event["detail"]["configuration"]["metrics"]
    return metrics[0]["metricStat"]["metric"]["dimensions"]


def get_error_logs(function_name):
    start = int((time.time() - LOOKBACK_MINUTES * 60) * 1000)
    response = logs.filter_log_events(
        logGroupName=f"/aws/lambda/{function_name}",
        startTime=start,
        filterPattern="?ERROR ?Exception ?Traceback",
        limit=50,
    )
    return [e["message"].rstrip() for e in response["events"]]


def get_health_check_failures(health_check_id):
    response = route53.get_health_check_last_failure_reason(
        HealthCheckId=health_check_id
    )
    failures = []
    for check in response["HealthCheckObservations"]:
        status = check.get("StatusReport", {}).get("Status", "")
        if status.startswith("Failure"):
            failures.append(f"{check.get('Region', 'unknown')}: {status}")
    return failures[:8]


def gather_evidence(event):
    dimensions = get_dimensions(event)

    if "FunctionName" in dimensions:
        name = dimensions["FunctionName"]
        return f"Function: {name}", "Latest error logs", get_error_logs(name)

    if "HealthCheckId" in dimensions:
        check_id = dimensions["HealthCheckId"]
        return (
            f"Route 53 health check: {check_id}",
            "What the health checkers saw",
            get_health_check_failures(check_id),
        )

    return "Unknown", "No evidence collected for this kind of alarm", []


def handler(event, context):
    print("Glowtail responder is awake!")
    print(json.dumps(event))

    detail = event["detail"]
    alarm_name = detail["alarmName"]
    reason = detail["state"]["reason"]
    watching, evidence_title, lines = gather_evidence(event)

    evidence = scrub("\n\n".join(lines)) if lines else "Nothing found."
    report = (
        f"Alarm: {alarm_name}\n"
        f"{watching}\n"
        f"Why: {reason}\n\n"
        f"{evidence_title}:\n\n{evidence}"
    )

    try:
        summary = ask_claude(report)
    except Exception as error:
        print(f"Claude summary failed, sending raw evidence only: {error}")
        summary = "(Claude's summary is unavailable. Raw evidence below.)"

    message = f"Claude's summary:\n{summary}\n\n-----\n\n{report}\n"

    sns.publish(
        TopicArn=TOPIC_ARN,
        Subject=f"Glowtail: {alarm_name} is in ALARM"[:100],
        Message=message,
    )
    print(f"Sent alert with {len(lines)} evidence lines.")
    return {"status": "sent", "lines": len(lines)}