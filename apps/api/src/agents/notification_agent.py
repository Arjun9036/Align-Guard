"""Change Impact & Notification Composer Agent."""

import json
import logging
from datetime import datetime
from typing import Any

from agents.llm_client import call_structured_llm
from schemas.agent_outputs import NotificationBundle

logger = logging.getLogger(__name__)

NOTIFICATION_SYSTEM_PROMPT = """You are the AlignGuard Compliance Communication Agent.
Generate a clear, supportive, actionable compliance remediation email and PM bullet summary.
Never alter or invent deadlines or rule requirements; cite exact clause_ref and due_at values.
Always include the deadline date in YYYY-MM-DD form and every clause_ref from the gaps list."""


def _bundle_respects_facts(bundle: NotificationBundle, *, gaps: list[dict[str, Any]], due_at: datetime) -> bool:
    """
    Guardrail: an AI-drafted notice must contain the exact deterministic deadline date and cite
    every failed clause. If it softened, dropped, or invented anything, use the template instead.
    """
    text = f"{bundle.employee_subject}\n{bundle.employee_message}"
    if due_at.strftime("%Y-%m-%d") not in text:
        logger.warning("AI notification dropped/changed the deadline; using deterministic template.")
        return False
    missing = [g["clause_ref"] for g in gaps if g.get("clause_ref") and g["clause_ref"] not in text]
    if missing:
        logger.warning("AI notification omitted clause refs %s; using deterministic template.", missing)
        return False
    return True


def compose_remediation_notification(
    *,
    person_name: str,
    project_name: str,
    gaps: list[dict[str, Any]],
    due_at: datetime,
    policy_diff_summary: str | None = None,
) -> NotificationBundle:
    """
    Compose a clear, actionable notification for an employee/applicant and a concise
    executive bullet summary for the Project Manager.
    """
    deadline_str = due_at.strftime("%Y-%m-%d %H:%M UTC")
    llm_bundle = call_structured_llm(
        system_prompt=NOTIFICATION_SYSTEM_PROMPT,
        user_prompt=json.dumps(
            {
                "person_name": person_name,
                "project_name": project_name,
                "due_at_utc": deadline_str,
                "policy_diff_summary": policy_diff_summary,
                "gaps": gaps,
            },
            indent=2,
        ),
        schema_cls=NotificationBundle,
    )
    if llm_bundle is not None and _bundle_respects_facts(llm_bundle, gaps=gaps, due_at=due_at):
        return llm_bundle

    lines = [
        f"Hi {person_name},",
        "",
        f"Your compliance status for project '{project_name}' requires action"
        + (f" following a policy update ({policy_diff_summary})." if policy_diff_summary else "."),
        "",
        "Required Action Items:",
    ]
    pm_bullets = [f"Personnel impacted: {person_name} on '{project_name}' ({len(gaps)} gap(s))"]

    for idx, gap in enumerate(gaps, start=1):
        lines.append(
            f"{idx}. [{gap['clause_ref']}] {gap['title']} — {gap['reason']}. "
            f"Action: {gap.get('remediation_hint', 'Submit verified evidence')}."
        )
        pm_bullets.append(f"Gap [{gap['severity']}]: {gap['title']} (due {deadline_str})")

    lines.extend(
        [
            "",
            f"Deadline to become compliant: {deadline_str}",
            "Please upload the required proof in the AlignGuard Self-Service Portal or contact your Project Manager if a waiver is needed.",
        ]
    )

    return NotificationBundle(
        employee_subject=f"[Action Required] Compliance Update for {project_name} (Due {due_at.strftime('%Y-%m-%d')})",
        employee_message="\n".join(lines),
        pm_summary_bullet_points=pm_bullets,
    )
