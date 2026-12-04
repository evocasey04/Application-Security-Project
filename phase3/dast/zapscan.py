"""Drive a ZAP 2.17.1 daemon (127.0.0.1:8090) against SpendScope v2 on 127.0.0.1:5062.

Usage: python zapscan.py baseline | auth | active | report
"""
import http.client
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = open(os.path.join(HERE, "zapkey.txt")).read().strip()
TARGET = "http://127.0.0.1:5062"
CTX = "spendscope-v2"
ZAP = "http://127.0.0.1:8090"


def zap(path, **params):
    params["apikey"] = KEY
    url = f"{ZAP}/JSON/{path}/?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)


def zap_other(path, **params):
    params["apikey"] = KEY
    url = f"{ZAP}/OTHER/{path}/?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=300) as r:
        return r.read()


def wait(kind, scan_id, limit_s):
    start = time.time()
    while True:
        status = int(zap(f"{kind}/view/status", scanId=scan_id)["status"])
        print(f"{kind} {status}%", flush=True)
        if status >= 100:
            return
        if time.time() - start > limit_s:
            zap(f"{kind}/action/stop", scanId=scan_id)
            print(f"{kind} stopped at time limit", flush=True)
            return
        time.sleep(10)


def wait_passive():
    while int(zap("pscan/view/recordsToScan")["recordsToScan"]) > 0:
        time.sleep(2)


def setup():
    zap("core/action/newSession", name="spendscope-v2", overwrite="true")
    zap("context/action/newContext", contextName=CTX)
    zap("context/action/includeInContext", contextName=CTX, regex=r"http://127\.0\.0\.1:5062.*")
    zap("context/action/excludeFromContext", contextName=CTX, regex=r"http://127\.0\.0\.1:5062/logout.*")
    zap("spider/action/setOptionMaxDuration", Integer="5")
    zap("ascan/action/setOptionMaxScanDurationInMins", Integer="25")
    zap("ascan/action/setOptionThreadPerHost", Integer="4")
    # Keep ZAP's spider/scanner off every other host.
    zap("spider/action/excludeFromScan", regex=r"^(?!http://127\.0\.0\.1:5062).*")
    zap("spider/action/excludeFromScan", regex=r"http://127\.0\.0\.1:5062/logout.*")
    zap("ascan/action/excludeFromScan", regex=r"http://127\.0\.0\.1:5062/logout.*")


def save_alerts(name):
    alerts = zap("core/view/alerts", baseurl=TARGET, start="0", count="5000")["alerts"]
    with open(os.path.join(HERE, f"{name}-alerts.json"), "w") as f:
        json.dump(alerts, f, indent=1)
    summary = {}
    for a in alerts:
        k = (a["risk"], a["alert"], a["pluginId"])
        summary.setdefault(k, set()).add(a["url"])
    for (risk, alert, pid), urls in sorted(summary.items()):
        print(f"{risk:13} {pid:6} {alert}  [{len(urls)} URLs]")


def baseline():
    setup()
    for path in ("/", "/login", "/console", "/static/css/app.css"):
        zap("core/action/accessUrl", url=TARGET + path, followRedirects="false")
    wait("spider", zap("spider/action/scan", url=TARGET + "/login", contextName=CTX, recurse="true")["scan"], 600)
    wait_passive()
    save_alerts("baseline")


def login_cookie():
    """Sign in as admin directly and return the Cookie header value (session cookie is Secure, so set by hand)."""
    password = open(os.path.join(HERE, "seed_password.txt")).read().strip()
    conn = http.client.HTTPConnection("127.0.0.1", 5062, timeout=30)
    conn.request("GET", "/login")
    r = conn.getresponse()
    body = r.read().decode()
    jar = {c.split("=", 1)[0]: c.split(";", 1)[0].split("=", 1)[1] for c in r.headers.get_all("Set-Cookie") or []}
    token = re.search(r'name="csrf_token" value="([^"]+)"', body).group(1)
    form = urllib.parse.urlencode({"username": "admin", "password": password, "csrf_token": token})
    cookie = "; ".join(f"{k}={v}" for k, v in jar.items())
    conn.request("POST", "/login", body=form, headers={"Content-Type": "application/x-www-form-urlencoded", "Cookie": cookie})
    r = conn.getresponse()
    r.read()
    assert r.status == 302, f"login failed: {r.status}"
    for c in r.headers.get_all("Set-Cookie") or []:
        jar[c.split("=", 1)[0]] = c.split(";", 1)[0].split("=", 1)[1]
    cookie = "; ".join(f"{k}={v}" for k, v in jar.items())
    # The CSRF token lives in the signed session cookie and is created on the first form render after
    # sign-in, so load a form page and keep the cookie that now carries the token.
    conn.request("GET", "/vendors/new", headers={"Cookie": cookie})
    r = conn.getresponse()
    r.read()
    assert r.status == 200, f"session check failed: {r.status}"
    for c in r.headers.get_all("Set-Cookie") or []:
        jar[c.split("=", 1)[0]] = c.split(";", 1)[0].split("=", 1)[1]
    return "; ".join(f"{k}={v}" for k, v in jar.items())


def auth():
    cookie = login_cookie()
    try:
        zap("replacer/action/removeRule", description="admin-session")
    except Exception:
        pass  # no earlier rule
    zap("replacer/action/addRule", description="admin-session", enabled="true", matchType="REQ_HEADER",
        matchRegex="false", matchString="Cookie", replacement=cookie, initiators="")
    for path in ("/dashboard", "/vendors", "/renewals", "/import_csv", "/users", "/audit_log"):
        zap("core/action/accessUrl", url=TARGET + path, followRedirects="false")
    wait("spider", zap("spider/action/scan", url=TARGET + "/dashboard", contextName=CTX, recurse="true")["scan"], 600)
    wait_passive()
    print("authenticated spider done; signed in still:",
          zap("core/action/sendRequest", request=f"GET {TARGET}/dashboard HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n\r\n")
          ["sendRequest"][0]["responseHeader"].split("\r\n", 1)[0], flush=True)
    save_alerts("auth-spider")


def active():
    scan = zap("ascan/action/scan", url=TARGET, contextId=zap("context/view/context", contextName=CTX)["context"]["id"],
               recurse="true", inScopeOnly="false")["scan"]
    wait("ascan", scan, 30 * 60)
    wait_passive()
    print("active scan done; signed in still:",
          zap("core/action/sendRequest", request=f"GET {TARGET}/dashboard HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n\r\n")
          ["sendRequest"][0]["responseHeader"].split("\r\n", 1)[0], flush=True)
    msgs = zap("ascan/view/messagesIds", scanId=scan)["messagesIds"]
    print("active scan requests:", len(msgs))
    save_alerts("active")


def active2():
    """Second active scan: cookie now carries the CSRF token, and vendors beyond 1-3 are skipped."""
    cookie = login_cookie()
    zap("replacer/action/removeRule", description="admin-session")
    zap("replacer/action/addRule", description="admin-session", enabled="true", matchType="REQ_HEADER",
        matchRegex="false", matchString="Cookie", replacement=cookie, initiators="")
    zap("ascan/action/excludeFromScan", regex=r"http://127\.0\.0\.1:5062/vendors/([4-9]|\d\d+)(/.*)?")
    # Prove a CSRF-protected POST now gets through ZAP before scanning.
    probe = zap("core/action/sendRequest", request=f"GET {TARGET}/vendors/new HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n\r\n")
    token = re.search(r'name="csrf_token" value="([^"]+)"', probe["sendRequest"][0]["responseBody"]).group(1)
    print("token stable across GETs:", token in zap("core/action/sendRequest",
          request=f"GET {TARGET}/users/new HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n\r\n")["sendRequest"][0]["responseBody"], flush=True)
    scan = zap("ascan/action/scan", url=TARGET, contextId=zap("context/view/context", contextName=CTX)["context"]["id"],
               recurse="true", inScopeOnly="false")["scan"]
    wait("ascan", scan, 30 * 60)
    wait_passive()
    msgs = zap("ascan/view/messagesIds", scanId=scan)["messagesIds"]
    print("active scan 2 requests:", len(msgs), flush=True)
    save_alerts("active2")


def active3():
    """Third active scan: ZAP replays stale tokens from spider history, so rewrite csrf_token in every body."""
    cookie = login_cookie()
    zap("replacer/action/removeRule", description="admin-session")
    zap("replacer/action/addRule", description="admin-session", enabled="true", matchType="REQ_HEADER",
        matchRegex="false", matchString="Cookie", replacement=cookie, initiators="")
    page = zap("core/action/sendRequest", request=f"GET {TARGET}/vendors/new HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n\r\n")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page["sendRequest"][0]["responseBody"]).group(1)
    try:
        zap("replacer/action/removeRule", description="csrf-body")
    except Exception:
        pass
    zap("replacer/action/addRule", description="csrf-body", enabled="true", matchType="REQ_BODY_STR",
        matchRegex="true", matchString=r"csrf_token=[^&]*", replacement=f"csrf_token={token}", initiators="")
    probe = zap("core/action/sendRequest", request=(
        f"POST {TARGET}/vendors/new HTTP/1.1\r\nHost: 127.0.0.1:5062\r\n"
        "Content-Type: application/x-www-form-urlencoded\r\nContent-Length: 30\r\n\r\n"
        "csrf_token=stale&name=probe-xx"))
    print("probe POST status:", probe["sendRequest"][0]["responseHeader"].split("\r\n", 1)[0], flush=True)
    scan = zap("ascan/action/scan", url=TARGET, contextId=zap("context/view/context", contextName=CTX)["context"]["id"],
               recurse="true", inScopeOnly="false")["scan"]
    wait("ascan", scan, 30 * 60)
    wait_passive()
    print("active scan 3 requests:", len(zap("ascan/view/messagesIds", scanId=scan)["messagesIds"]), flush=True)
    save_alerts("active3")


def report():
    save_alerts("final")
    with open(os.path.join(HERE, "v2-zap-report.html"), "wb") as f:
        f.write(zap_other("core/other/htmlreport"))
    print("version", zap("core/view/version")["version"])


if __name__ == "__main__":
    {"baseline": baseline, "auth": auth, "active": active, "active2": active2, "active3": active3,"report": report}[sys.argv[1]]()
