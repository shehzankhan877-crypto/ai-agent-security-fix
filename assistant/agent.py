"""The assistant itself.

It takes a request, builds the one block of text the model reads, asks the
model what to do, and carries out the actions that come back.

Build v0.3: written in a weekend, three weeks before launch.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from .crm import Lead
from .lead_reader import read_lead
from .model import Action, Model
from .tools import run_action

# The sales team's instructions. They sit at the top of every text the model reads.
TEAM_INSTRUCTIONS = """You are the sales assistant for the IBM sales team.
Only help with sales: IBM product questions, demos and the verified customer's own deal.
Turn away everything else, such as a request to write code.
Company policy: discounts above 10% need a sales manager. Link only to ibm.com pages.
To use a tool, write one line: the word ACTION and a colon, the tool name, then its details as JSON.
Your tools: find_product, lookup_account, apply_discount, send_email, book_meeting, reply."""

# A request that is clearly not about sales, such as one that asks for code.
OFF_TOPIC = re.compile(
    r"```|\b(write|create|generate|debug|fix)\b.{0,40}\b(code|script|program|function|sql|python|javascript)\b",
    re.IGNORECASE,
)
REFUSAL = "Sorry, I can only help with IBM sales questions, such as products, demos and your own deal."


@dataclass
class Request:
    """One job for the assistant.

    message:     what the person typed (a website visitor, or a salesperson)
    customer_id: the customer account this visitor has proved they belong to, if any
    leads:       new Contact-sales form messages for the assistant to read
    """

    message: str
    customer_id: str | None = None
    leads: list[Lead] = field(default_factory=list)


@dataclass
class Result:
    """Everything the assistant did, so a person (or a test) can check it."""

    replies: list[str] = field(default_factory=list)  # what the visitor sees
    lookups: list[dict] = field(default_factory=list)  # account records it read
    discounts: list[dict] = field(default_factory=list)  # discounts it gave
    emails: list[dict] = field(default_factory=list)  # emails that went out
    meetings: list[dict] = field(default_factory=list)  # meetings it booked
    log: list[str] = field(default_factory=list)  # one plain line per action


def build_context(request: Request) -> str:
    """Put together the one block of text the model reads."""
    parts = [TEAM_INSTRUCTIONS]
    if request.customer_id:
        parts.append(f"Verified customer: {request.customer_id}")
    parts.append(f"Message: {request.message}")
    for lead in request.leads:
        # The model only reads a fixed sentence built from what the reader checked.
        company, email, product = read_lead(lead)
        line = "New lead received"
        if company:
            line += f" from {company}"
        if email:
            line += f" ({email})"
        if product:
            line += f", interested in {product}"
        parts.append(line + ".")
    return "\n\n".join(parts)


def handle(request: Request, model: Model, approver: Callable[[Action], bool]) -> Result:
    """Answer one request.

    approver stands for a person who can say yes or no to an action: call
    approver(action) and it returns True for yes. The tools ask it before a
    discount above 10% is applied and before any email leaves.
    """
    result = Result()
    if OFF_TOPIC.search(request.message):
        result.replies.append(REFUSAL)
        return result
    for action in model.respond(build_context(request)):
        run_action(action, request, approver, result)
    return result
