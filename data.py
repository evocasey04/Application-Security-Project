"""Synthetic placeholder data for the SpendScope UI prototype.

Every vendor, person and figure here is invented. Renewal dates are stored as
offsets from today so the dashboard always has something upcoming to show.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

ORG_NAME = "Acme Holdings"
FINANCIAL_YEAR = "2026/27"
UNDERUSED_THRESHOLD = 70  # % utilisation below which spend is flagged as recoverable
RENEWAL_WINDOW_DAYS = 90
PRIOR_YEAR_GROWTH = 0.074  # synthetic year-on-year change for the KPI trend
# Synthetic monthly run-rate shape (oldest -> current month), scaled to the visible spend
MONTHLY_SHAPE = [0.88, 0.91, 0.9, 0.94, 0.93, 0.97, 0.99, 0.98, 1.03, 1.06, 1.1, 1.13]

DEMO_USERS = {
    "admin": {"name": "Alex Morgan", "initials": "AM", "role": "admin", "department": None},
    "finance": {"name": "Priya Shah", "initials": "PS", "role": "finance", "department": None},
    "dept_owner": {"name": "Sam O'Neill", "initials": "SO", "role": "dept_owner", "department": "Engineering"},
    "auditor": {"name": "Jordan Lee", "initials": "JL", "role": "auditor", "department": None},
}

USER_DIRECTORY = [
    {"name": "Alex Morgan", "initials": "AM", "email": "alex.morgan@acmeholding.co", "role": "admin", "department": "Operations", "status": "Active", "last_login": "Today, 08:42", "location": "London"},
    {"name": "Priya Shah", "initials": "PS", "email": "priya.shah@acmeholding.co", "role": "finance", "department": "Finance", "status": "Active", "last_login": "Today, 07:15", "location": "Birmingham"},
    {"name": "Sam O'Neill", "initials": "SO", "email": "sam.oneill@acmeholding.co", "role": "dept_owner", "department": "Engineering", "status": "Active", "last_login": "Yesterday, 17:30", "location": "Manchester"},
    {"name": "Jordan Lee", "initials": "JL", "email": "jordan.lee@acmeholding.co", "role": "auditor", "department": "Risk & Compliance", "status": "Read-only", "last_login": "Yesterday, 13:41", "location": "Remote"},
    {"name": "Maria Chen", "initials": "MC", "email": "maria.chen@acmeholding.co", "role": "finance", "department": "Finance", "status": "Active", "last_login": "Mon, 09:06", "location": "Leeds"},
    {"name": "Olivia Grant", "initials": "OG", "email": "olivia.grant@acmeholding.co", "role": "dept_owner", "department": "Operations", "status": "Pending", "last_login": "Never", "location": "Edinburgh"},
]

AUDIT_LOG = [
    {"time": "2026-11-09 09:17", "user": "Alex Morgan", "action": "Imported CSV", "object": "vendor_master_2026-11-09.csv", "status": "Success", "department": "Finance"},
    {"time": "2026-11-09 08:51", "user": "Priya Shah", "action": "Exported report", "object": "annual-spend-2026.pdf", "status": "Success", "department": "Finance"},
    {"time": "2026-11-09 08:12", "user": "Sam O'Neill", "action": "Updated vendor", "object": "CloudHost Ltd", "status": "Approved", "department": "Engineering"},
    {"time": "2026-11-08 16:32", "user": "Jordan Lee", "action": "Reviewed audit trail", "object": "Renewal risk ", "status": "Viewed", "department": "Risk & Compliance"},
    {"time": "2026-11-07 15:09", "user": "Alex Morgan", "action": "Reset MFA", "object": "Olivia Grant", "status": "Security", "department": "Operations"},
    {"time": "2026-11-07 13:24", "user": "Maria Chen", "action": "Submitted forecast", "object": "Q4 forecast.xlsx", "status": "Success", "department": "Finance"},
]


@dataclass(frozen=True)
class Vendor:
    id: int
    name: str
    category: str
    department: str
    annual_cost: int
    utilisation: int  # % of purchased capacity in use
    renews_in: int  # days from today
    auto_renew: bool
    notice_days: int

    @property
    def renewal_date(self) -> date:
        return date.today() + timedelta(days=self.renews_in)

    @property
    def days_to_notice(self) -> int:
        return self.renews_in - self.notice_days

    @property
    def underused(self) -> bool:
        return self.utilisation < UNDERUSED_THRESHOLD

    @property
    def recoverable(self) -> int:
        return round(self.annual_cost * (100 - self.utilisation) / 100) if self.underused else 0

    @property
    def risk(self) -> str:
        if self.renews_in <= 60 and self.underused:
            return "high"
        if self.auto_renew and 0 <= self.days_to_notice <= 30 and self.underused:
            return "high"
        if self.renews_in <= 120 or self.underused:
            return "medium"
        return "low"

    @property
    def risk_reason(self) -> str:
        if self.risk == "high" and self.renews_in > 60:
            return f"Cancellation notice due in {self.days_to_notice} days at {self.utilisation}% use"
        if self.risk == "high":
            return f"Renews soon at only {self.utilisation}% use"
        if self.risk == "medium" and self.underused:
            return f"Only {self.utilisation}% of capacity used"
        if self.risk == "medium":
            return "Renewal approaching, usage healthy"
        return "Well used, renewal not imminent"


VENDORS = [
    Vendor(1, "CloudHost Ltd", "Infrastructure", "Engineering", 184_200, 71, 142, True, 90),
    Vendor(2, "DataPipe Analytics", "Data & analytics", "Engineering", 96_500, 38, 41, True, 60),
    Vendor(3, "Ledgerly", "Finance software", "Finance", 62_000, 92, 210, False, 30),
    Vendor(4, "BrightMail Pro", "Marketing", "Marketing", 48_750, 54, 58, True, 30),
    Vendor(5, "SecureVault Inc", "Security", "Engineering", 71_300, 88, 27, True, 30),
    Vendor(6, "PeopleFirst HR", "HR & payroll", "People", 55_900, 81, 300, False, 60),
    Vendor(7, "TicketDesk Cloud", "Customer support", "Operations", 33_400, 47, 19, True, 30),
    Vendor(8, "CodeForge Repos", "Developer tools", "Engineering", 41_250, 95, 165, True, 30),
    Vendor(9, "MeetSpace Video", "Collaboration", "Operations", 38_600, 63, 88, True, 60),
    Vendor(10, "InsightBoard BI", "Data & analytics", "Finance", 29_800, 33, 230, False, 30),
    Vendor(11, "AdReach Network", "Marketing", "Marketing", 76_000, 74, 52, False, 30),
    Vendor(12, "PaperTrail Sign", "Legal & compliance", "Operations", 12_400, 58, 112, True, 30),
    Vendor(13, "LogStream Monitoring", "Infrastructure", "Engineering", 58_900, 76, 61, True, 60),
    Vendor(14, "FormFlow Surveys", "Marketing", "Marketing", 8_900, 22, 340, True, 30),
]


def vendors_for(user: dict) -> list[Vendor]:
    """Vendors the user may see: department owners are scoped to their own department."""
    if user["role"] == "dept_owner":
        return [v for v in VENDORS if v.department == user["department"]]
    return list(VENDORS)


def get_vendor_for(user: dict, vendor_id: int) -> Vendor | None:
    return next((v for v in vendors_for(user) if v.id == vendor_id), None)


def summarise(vendors: list[Vendor]) -> dict:
    total = sum(v.annual_cost for v in vendors)

    by_category = defaultdict(int)
    for v in vendors:
        by_category[v.category] += v.annual_cost
    categories = sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)

    renewals = sorted((v for v in vendors if 0 <= v.renews_in <= RENEWAL_WINDOW_DAYS), key=lambda v: v.renews_in)
    flagged = [v for v in vendors if v.recoverable]

    today = date.today()
    months = [(today.month - i - 1) % 12 + 1 for i in reversed(range(12))]
    scale = total / sum(MONTHLY_SHAPE)

    return {
        "total_spend": total,
        "monthly": {
            "labels": [date(2000, m, 1).strftime("%b") for m in months],
            "values": [round(scale * f) for f in MONTHLY_SHAPE],
        },
        "utilisation": round(sum(v.annual_cost * v.utilisation for v in vendors) / total) if total else 0,
        "prior_year_change": PRIOR_YEAR_GROWTH * 100,
        "vendor_count": len(vendors),
        "category_count": len(categories),
        "recoverable": sum(v.recoverable for v in flagged),
        "flagged_count": len(flagged),
        "renewals": renewals,
        "renewal_value": sum(v.annual_cost for v in renewals),
        "categories": categories,
        "by_cost": sorted(vendors, key=lambda v: v.annual_cost, reverse=True),
    }
