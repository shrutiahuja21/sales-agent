from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel, EmailStr
from typing import List, Dict
from datetime import datetime
import os, smtplib, json
from email.mime.text import MIMEText

class Trigger(BaseModel):
    account_id: str
    account_name: str
    contact_email: EmailStr | None
    contact_name: str | None
    trigger_type: str
    trigger_detail: str
    estimated_value_usd: float | None

class PlannerOutput(BaseModel):
    prioritized_channels: List[str]
    email_draft: str | None
    linkedin_draft: str | None
    phone_script: str | None
    bid_summary: str
    requires_approval: bool

class ApprovalItem(BaseModel):
    trigger: Trigger
    plan: PlannerOutput

class ExecutionResult(BaseModel):
    account_id: str
    status: str
    details: Dict

APPROVAL_QUEUE: Dict[str, ApprovalItem] = {}
CRM_LOG: List[Dict] = []

def rag_lookup(account_id: str, query: str) -> List[str]:
    return [f"Snippet about {query} relevant to account {account_id}."]

def planner_llm(trigger: Trigger) -> PlannerOutput:
    return PlannerOutput(
        prioritized_channels=["email", "linkedin"],
        email_draft=f"Hi {trigger.contact_name}, we noticed {trigger.trigger_detail} and would love to support.",
        linkedin_draft=f"Hello {trigger.contact_name}, saw news re: {trigger.trigger_detail}. Can we help?",
        phone_script=f"Voicemail: Opportunity around {trigger.trigger_detail}, call back if interested.",
        bid_summary=f"Bid opportunity around {trigger.trigger_detail}, est. value {trigger.estimated_value_usd}.",
        requires_approval=True if trigger.estimated_value_usd and trigger.estimated_value_usd > 20000 else False
    )

def critic_check(plan: PlannerOutput) -> bool:
    if plan.email_draft and "unsubscribe" not in plan.email_draft.lower():
        return False
    return True

def choose_channel(prioritized: List[str]) -> str:
    return prioritized[0] if prioritized else "email"

def send_email(recipient: str, subject: str, body: str):
    smtp_host = os.getenv("SMTP_HOST", "localhost")
    smtp_port = int(os.getenv("SMTP_PORT", "1025"))
    smtp_user = os.getenv("SMTP_USER", "test@example.com")
    smtp_pass = os.getenv("SMTP_PASS", "password")

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = recipient

    print(f"[Email] To {recipient}: {body[:50]}...")

def send_linkedin(contact: str, message: str):
    print(f"[LinkedIn] Would send to {contact}: {message}")

def send_phone(contact: str, script: str):
    print(f"[Phone] Would call {contact}: {script}")

def log_to_crm(trigger: Trigger, plan: PlannerOutput, result: ExecutionResult):
    CRM_LOG.append({
        "action": "outreach_sent",
        "account_id": trigger.account_id,
        "channel": result.details.get("sent", "none"),
        "timestamp": datetime.utcnow().isoformat(),
        "trigger": trigger.dict(),
        "plan": plan.dict(),
        "result": result.dict()
    })

app = FastAPI(title="Agentic Sales Prototype")

@app.post("/trigger")
def handle_trigger(trigger: Trigger, background_tasks: BackgroundTasks):
    plan = planner_llm(trigger)
    if not critic_check(plan):
        return {"status": "rejected_by_critic"}
    if plan.requires_approval:
        APPROVAL_QUEUE[trigger.account_id] = ApprovalItem(trigger=trigger, plan=plan)
        return {"status": "queued_for_approval"}
    channel = choose_channel(plan.prioritized_channels)
    background_tasks.add_task(execute_plan, trigger, plan, channel)
    return {"status": "executing", "channel": channel}

@app.get("/")
def root():
    return {"message": "Agentic Sales Prototype API running"}

@app.get("/crm/logs")
def get_logs():
    return CRM_LOG

@app.get("/approval/queue")
def get_queue():
    return {k: v.dict() for k, v in APPROVAL_QUEUE.items()}

@app.post("/approval/approve/{account_id}")
def approve(account_id: str, background_tasks: BackgroundTasks):
    if account_id not in APPROVAL_QUEUE:
        return {"error": "not found"}
    item = APPROVAL_QUEUE.pop(account_id)
    channel = choose_channel(item.plan.prioritized_channels)
    background_tasks.add_task(execute_plan, item.trigger, item.plan, channel)
    return {"status": "approved", "channel": channel}

def execute_plan(trigger: Trigger, plan: PlannerOutput, channel: str):
    details = {}
    try:
        if channel == "email" and trigger.contact_email:
            send_email(trigger.contact_email, "Opportunity for you", plan.email_draft or "")
            details["sent"] = "email"
        elif channel == "linkedin" and trigger.contact_name:
            send_linkedin(trigger.contact_name, plan.linkedin_draft or "")
            details["sent"] = "linkedin"
        elif channel == "phone" and trigger.contact_name:
            send_phone(trigger.contact_name, plan.phone_script or "")
            details["sent"] = "phone"
        else:
            details["error"] = "no valid channel"
        status = "success"
    except Exception as e:
        status = "failed"
        details["error"] = str(e)
    result = ExecutionResult(account_id=trigger.account_id, status=status, details=details)
    log_to_crm(trigger, plan, result)
    return result
