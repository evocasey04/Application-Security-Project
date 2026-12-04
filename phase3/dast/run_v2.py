"""Seed a throwaway DB and run the v2 worktree's app on 127.0.0.1:5062 (debug server, like app.py)."""
import os
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORKTREE = r"C:\Users\parit\Downloads\phase3-v2"
DB = os.path.join(HERE, "v2-dast.db").replace("\\", "/")

pw_file = os.path.join(HERE, "seed_password.txt")
if not os.path.exists(pw_file):
    with open(pw_file, "w") as f:
        f.write("Dast-" + secrets.token_hex(12))
password = open(pw_file).read().strip()

env = dict(os.environ)
env.update({
    "SPENDSCOPE_SECRET_KEY": secrets.token_hex(32),
    "SPENDSCOPE_SEED_PASSWORD": password,
    "SPENDSCOPE_DATABASE_URL": f"sqlite:///{DB}",
    "PYTHONDONTWRITEBYTECODE": "1",
})

if os.path.exists(DB):
    os.remove(DB)
subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=WORKTREE, env=env, check=True)
code = ("import app as m; a = m.create_app(); "
        "a.run(host='127.0.0.1', port=5062, debug=True, use_reloader=False)")
os.execve(sys.executable, [sys.executable, "-c", code], env) if os.name != "nt" else \
    sys.exit(subprocess.call([sys.executable, "-c", code], cwd=WORKTREE, env=env))
