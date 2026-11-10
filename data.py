"""Synthetic data definitions and business rules for SpendScope.

Every vendor, person and figure here is invented. SEED and BASE_DATE make the
dataset reproducible: rebuilding the database always gives the same vendors,
and renewal risk is worked out from BASE_DATE so evidence doesn't drift daily.
"""
import random
from collections import defaultdict
from datetime import date, timedelta

SEED = 4013
BASE_DATE = date(2026, 11, 2)  # the app's "today" for all renewal calculations

ORG_NAME = "Acme Holdings"
FINANCIAL_YEAR = "2026/27"
UNDERUSED_THRESHOLD = 70  # % utilisation below which spend is flagged as recoverable
RENEWAL_WINDOW_DAYS = 90
RENEWAL_HORIZON_DAYS = 120  # how far ahead the Renewals board looks before "Later"
NOTICE_WARNING_DAYS = 30  # auto-renew notice deadlines closer than this are highlighted
BOARD_PREVIEW_CARDS = 5  # cards shown per Renewals board column before "Show more"

# Renewals board columns: (key, label, lowest days, highest days). None means open-ended.
RENEWAL_WINDOWS = [
    ("overdue", "Past renewal date", None, -1),
    ("30", "Next 30 days", 0, 30),
    ("60", "31 to 60 days", 31, 60),
    ("90", "61 to 90 days", 61, 90),
    ("120", "91 to 120 days", 91, 120),
    ("later", "Later", 121, None),
]
PRIOR_YEAR_GROWTH = 0.074  # synthetic year-on-year change for the KPI trend
# Synthetic monthly run-rate shape (oldest -> current month), scaled to the visible spend
MONTHLY_SHAPE = [0.88, 0.91, 0.9, 0.94, 0.93, 0.97, 0.99, 0.98, 1.03, 1.06, 1.1, 1.13]

DEPARTMENTS = ["Finance", "Marketing", "IT", "Operations", "HR"]
CATEGORIES = [
    "Collaboration", "Customer support", "Data & analytics", "Developer tools", "Finance software",
    "HR & payroll", "Infrastructure", "Legal & compliance", "Marketing", "Security",
]

# Everything the app can check for. Routes and templates test these, never role names.
PERMISSIONS = ["view_all", "manage_vendors", "import_csv", "export", "manage_users", "view_audit", "delete"]

# To add, remove or merge roles: edit this and SEED_USERS, then rebuild with `python -m scripts.seed`.
# A role without view_all only sees vendors in the user's own department.
ROLES = {
    "admin": {"label": "Admin", "permissions": set(PERMISSIONS)},
    "finance": {"label": "Finance analyst", "permissions": {"view_all", "import_csv", "export"}},
    "dept_owner": {"label": "Department owner", "permissions": set()},
    "auditor": {"label": "Auditor", "permissions": {"view_all", "export", "view_audit"}},
}

# Passwords are not stored here: the seeder takes one from SPENDSCOPE_SEED_PASSWORD.
SEED_USERS = [
    {"username": "admin", "name": "Alex Morgan", "role": "admin", "department": None},
    {"username": "analyst", "name": "Priya Shah", "role": "finance", "department": None},
    {"username": "owner_fin", "name": "Sam O'Neill", "role": "dept_owner", "department": "Finance"},
    {"username": "owner_mkt", "name": "Dana Kowalski", "role": "dept_owner", "department": "Marketing"},
    {"username": "viewer", "name": "Jordan Lee", "role": "auditor", "department": None},
    {"username": "locked", "name": "Robin Vale", "role": "dept_owner", "department": "Finance", "locked": True},
]

# (name, category, department, annual cost, utilisation, renews in days, auto-renew, notice days)
CURATED_VENDORS = [
    ("CloudHost Ltd", "Infrastructure", "IT", 184_200, 71, 142, True, 90),
    ("DataPipe Analytics", "Data & analytics", "IT", 96_500, 38, 41, True, 60),
    ("Ledgerly", "Finance software", "Finance", 62_000, 92, 210, False, 30),
    ("BrightMail Pro", "Marketing", "Marketing", 48_750, 54, 58, True, 30),
    ("SecureVault Inc", "Security", "IT", 71_300, 88, 27, True, 30),
    ("PeopleFirst HR", "HR & payroll", "HR", 55_900, 81, 300, False, 60),
    ("TicketDesk Cloud", "Customer support", "Operations", 33_400, 47, 19, True, 30),
    ("CodeForge Repos", "Developer tools", "IT", 41_250, 95, 165, True, 30),
    ("MeetSpace Video", "Collaboration", "Operations", 38_600, 63, 88, True, 60),
    ("InsightBoard BI", "Data & analytics", "Finance", 29_800, 33, 230, False, 30),
    ("AdReach Network", "Marketing", "Marketing", 76_000, 74, 52, False, 30),
    ("PaperTrail Sign", "Legal & compliance", "Operations", 12_400, 58, 112, True, 30),
    ("LogStream Monitoring", "Infrastructure", "IT", 58_900, 76, 61, True, 60),
    ("FormFlow Surveys", "Marketing", "Marketing", 8_900, 22, 340, True, 30),
]

# Boundary cases for input-handling and risk-rule tests. An empty name is left out on
# purpose: it isn't valid data, so it belongs in the create-vendor validation tests.
EDGE_CASE_VENDORS = [
    ("Exceptionally Long Vendor Name " * 6 + "Ltd", "Collaboration", "Operations", 1_200, 80, 200, False, 30),
    ("Müller & Søn 株式会社 Ñandú", "Developer tools", "IT", 2_400, 85, 180, False, 30),
    ("Zero Usage Trial Co", "Marketing", "Marketing", 3_100, 0, 150, True, 30),
    ("Full Capacity Systems", "Finance software", "Finance", 3_600, 100, 150, False, 30),
    ("Renews Today Services", "Customer support", "Operations", 2_800, 75, 0, True, 30),
    ("Far Future Holdings", "Legal & compliance", "HR", 1_900, 90, 3650, False, 90),
]

GENERATED_VENDOR_COUNT = 46
_NAME_FIRST = ["Amberline", "Bluequill", "Copperfen", "Driftmark", "Elmsgate", "Foxglove", "Greywick", "Hollowbrook",
               "Ironmere", "Juniper", "Kestrelby", "Larkfield", "Moorcroft", "Nettleton", "Oakhurst", "Pinemoor"]
_NAME_SECOND = ["Cloud", "Data", "Labs", "Systems", "Software", "Works", "Digital", "Partners"]
_CATEGORIES_BY_DEPARTMENT = {
    "Finance": ["Finance software", "Data & analytics", "Legal & compliance"],
    "Marketing": ["Marketing", "Data & analytics", "Collaboration"],
    "IT": ["Infrastructure", "Security", "Developer tools"],
    "Operations": ["Customer support", "Collaboration", "Legal & compliance"],
    "HR": ["HR & payroll", "Collaboration"],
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


def generate_vendors() -> list[dict]:
    """The full synthetic vendor list. Same SEED, same vendors, in the same order."""
    rng = random.Random(SEED)
    names = rng.sample([f"{a} {b}" for a in _NAME_FIRST for b in _NAME_SECOND], GENERATED_VENDOR_COUNT)
    generated = []
    for name in names:
        department = rng.choice(DEPARTMENTS)
        generated.append((
            name,
            rng.choice(_CATEGORIES_BY_DEPARTMENT[department]),
            department,
            rng.randrange(4_000, 60_000, 100),
            rng.randint(15, 100),
            rng.randint(3, 360),
            rng.random() < 0.6,
            rng.choice([30, 60, 90]),
        ))

    fields = ("name", "category", "department", "annual_cost", "utilisation", "renews_in", "auto_renew", "notice_days")
    rows = [dict(zip(fields, row)) for row in CURATED_VENDORS + EDGE_CASE_VENDORS + generated]
    for row in rows:
        row["renewal_date"] = BASE_DATE + timedelta(days=row.pop("renews_in"))
    return rows


class VendorRules:
    """Risk and recoverable-spend rules, shared by anything with these vendor fields."""

    @property
    def renews_in(self) -> int:
        return (self.renewal_date - BASE_DATE).days

    @property
    def days_to_notice(self) -> int:
        return self.renews_in - self.notice_days

    @property
    def notice_date(self) -> date:
        """Last day to give cancellation notice before an auto-renewal locks in."""
        return self.renewal_date - timedelta(days=self.notice_days)

    @property
    def notice_status(self) -> str | None:
        """'due' when an auto-renew notice deadline is close, 'missed' once it has passed."""
        if not self.auto_renew or self.renews_in < 0:
            return None
        if self.days_to_notice < 0:
            return "missed"
        if self.days_to_notice <= NOTICE_WARNING_DAYS:
            return "due"
        return None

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


def filter_vendors(vendors: list, q="", category="", department="", risk="") -> list:
    q = q.strip().lower()
    return [
        v for v in vendors
        if (not q or q in v.name.lower())
        and (not category or v.category == category)
        and (not department or v.department.name == department)
        and (not risk or v.risk == risk)
    ]


def renewal_board(vendors: list) -> list[dict]:
    """Group vendors into the Renewals board columns, soonest first within each."""
    columns = []
    for key, label, low, high in RENEWAL_WINDOWS:
        items = sorted(
            (v for v in vendors
             if (low is None or v.renews_in >= low) and (high is None or v.renews_in <= high)),
            key=lambda v: v.renews_in,
        )
        columns.append({
            "key": key,
            "label": label,
            "vendors": items,
            "value": sum(v.annual_cost for v in items),
            "high": sum(1 for v in items if v.risk == "high"),
        })
    return columns


def summarise(vendors: list) -> dict:
    total = sum(v.annual_cost for v in vendors)

    by_category = defaultdict(int)
    for v in vendors:
        by_category[v.category] += v.annual_cost
    categories = sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)

    renewals = sorted((v for v in vendors if 0 <= v.renews_in <= RENEWAL_WINDOW_DAYS), key=lambda v: v.renews_in)
    flagged = [v for v in vendors if v.recoverable]

    months = [(BASE_DATE.month - i - 1) % 12 + 1 for i in reversed(range(12))]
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
