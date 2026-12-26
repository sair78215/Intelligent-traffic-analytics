import os, shutil, time

ARTIFACTS_DIR = "artifacts"
MAX_AGE_DAYS = 7
cutoff = time.time() - (MAX_AGE_DAYS * 86400)
removed = 0

if os.path.isdir(ARTIFACTS_DIR):
    for name in os.listdir(ARTIFACTS_DIR):
        path = os.path.join(ARTIFACTS_DIR, name)
        if os.path.isdir(path) and os.path.getmtime(path) < cutoff:
            shutil.rmtree(path, ignore_errors=True)
            removed += 1

print(f"Cleaned {removed} job folder(s) older than {MAX_AGE_DAYS} days.")
