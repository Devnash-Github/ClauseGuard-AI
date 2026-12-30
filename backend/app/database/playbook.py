"""The seven playbook rules. Bump `version` whenever a rule changes."""

PLAYBOOK_RULES = [
    {
        "rule_id": "R1",
        "version": 1,
        "rule_name": "Liability cap",
        "category": "liability",
        "description": "The liability cap must not exceed 12 months of fees paid.",
        "condition": {"type": "max_liability_months", "value": 12},
        "keywords": ["liability", "liable"],
        "severity": "critical",
    },
    {
        "rule_id": "R2",
        "version": 1,
        "rule_name": "Termination for convenience",
        "category": "termination",
        "description": "Termination for convenience requires at least 30 days' written notice.",
        "condition": {"type": "min_convenience_notice_days", "value": 30},
        "keywords": ["termination", "terminate"],
        "severity": "medium",
    },
    {
        "rule_id": "R3",
        "version": 1,
        "rule_name": "Auto-renewal",
        "category": "renewal",
        "description": (
            "Non-renewal notice must be given at least 30 days before renewal, and cancellation "
            "must be possible without penalty."
        ),
        "condition": {"type": "min_renewal_notice_days", "value": 30, "no_penalty": True},
        "keywords": ["renew", "renewal", "renews"],
        "severity": "medium",
    },
    {
        "rule_id": "R4",
        "version": 1,
        "rule_name": "Data ownership",
        "category": "data_ownership",
        "description": "Data ownership must remain with Zycus or the applicable customer.",
        "condition": {"type": "customer_owns_data"},
        "keywords": ["data ownership", "ownership of data", "customer data", "data"],
        "severity": "critical",
    },
    {
        "rule_id": "R5",
        "version": 1,
        "rule_name": "Mutual indemnification",
        "category": "indemnification",
        "description": "Indemnification must be mutual.",
        "condition": {"type": "mutual_indemnity"},
        "keywords": ["indemnification", "indemnify", "indemnity", "hold harmless"],
        "severity": "high",
    },
    {
        "rule_id": "R6",
        "version": 1,
        "rule_name": "Payment terms",
        "category": "payment",
        "description": "Payment terms must be Net 30 or longer. Shorter terms must be escalated.",
        "condition": {"type": "min_payment_days", "value": 30, "mandatory_review": True},
        "keywords": ["payment", "invoice", "net"],
        "severity": "medium",
    },
    {
        "rule_id": "R7",
        "version": 1,
        "rule_name": "Governing law",
        "category": "governing_law",
        "description": (
            "Governing law and jurisdiction must be neutral or Zycus-favorable. Vendor home "
            "jurisdiction must not be automatically accepted."
        ),
        # The approved list was not supplied. Until it is filled in, every clause goes to a human.
        "condition": {"type": "approved_jurisdiction", "approved": []},
        "keywords": ["governing law", "governed by", "exclusive jurisdiction", "venue"],
        "severity": "high",
    },
]
