"""Saved plans: a reviewed lock change, bound to the files it was resolved from, and its application."""
import hashlib
import json
import sys

from . import (
    BASE, LOCK_FILE, MANIFEST, OUTPUT, PACK_PROPERTIES, PLAN, PROJECT,
    backup, deploy, files, lock, mrpack, require, resolve, runtime,
)

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def inputs():
    """Digest the pack files that shape a deployment or export."""
    members = {
        "mods.json": MANIFEST.read_bytes(),
        "server.properties": PACK_PROPERTIES.read_bytes(),
        **deploy.overlay(),
        **mrpack.client_templates(),
    }
    listing = "".join(f"{name} {sha256(data)}\n" for name, data in sorted(members.items()))
    return sha256(listing.encode("utf-8"))

def changes(base, target):
    """Every file applying the target would write (or remove, as None), in publish order: the lock comes last."""
    return {**runtime.deployment(base, target), OUTPUT: mrpack.archive(target), LOCK_FILE: lock.encode(target)}

def create(refresh=False, loader=None, installer=None):
    """Resolve the change, show the diff and the files it would write, and save it as the pending plan. Exit code: 0 ok, 1 blocked."""
    base = lock.read()
    document, blockers = resolve.candidate(
        base["minecraft"], loader or base["loader"], installer or base["installer"],
        base["java"], base, refresh,
    )
    if blockers:
        print(f"Blocked by:\n{blockers}")
        return 1
    diff = lock.diff(base, document)
    if not diff:
        print("No changes; no plan written.")
        return 0
    print("\n".join(diff))
    print("Apply would change:")
    for path, data in changes(base, document).items():
        print("  Remove" if data is None else "  Write ", path.relative_to(BASE))
    plan = {"base": sha256(LOCK_FILE.read_bytes()), "inputs": inputs(), "lock": document}
    files.write(PLAN, (json.dumps(plan, indent=2) + "\n").encode("utf-8"))
    print(f"Plan saved: {PLAN}. Nothing was installed or started.")
    return 0

def read(path):
    """Return the plan's lock if it still matches the current lock and pack files; else raise PackError."""
    require(path.is_file(), "No pending plan. Run 'upgrade plan' first.")
    plan = files.read_json(path)
    require(plan["base"] == sha256(LOCK_FILE.read_bytes()), "Stale plan: the lock changed. Run 'upgrade plan' again.")
    require(plan["inputs"] == inputs(), "Stale plan: pack files changed. Run 'upgrade plan' again.")
    lock.validate(plan["lock"])
    return plan["lock"]

def apply(path):
    """Under the runtime lock, snapshot, then publish (server files, .mrpack, the lock last). Exit code: 0 ok.

    A failure restores the snapshot and re-raises the original error, keeping the plan for a retry.
    Success deletes the plan, so it cannot be applied again.
    """
    with runtime.locked():
        pending = changes(lock.read(), read(path))
        folder = backup.take(pending, runtime.world())
        print("Backup:", folder)
        try:
            runtime.publish(pending)
        except BaseException:
            try:
                backup.restore(folder)
                print(f"Failed; restored from {folder}.", file=sys.stderr)
            except Exception as error:
                print(f"Failed, and the restore failed too ({error!r}). Backup kept: {folder}", file=sys.stderr)
            raise
        path.unlink()
    print("Plan applied. No server was started.")
    print(f"Smoke-test it, then commit: git -C {PROJECT} add pack && git -C {PROJECT} commit")
