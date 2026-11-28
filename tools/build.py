"""Runemind pack helper."""
import argparse
import os
import pwd
import sys

from runemind import PLAN, PROJECT, PackError, check, lock, mrpack, plan, reference, resolve, runtime, sandbox, source

def main():
    """Run the chosen command and return its exit code: 0 ok, 1 blocked or failed."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text, run):
        subparser = commands.add_parser(name, help=text)
        subparser.set_defaults(run=run)
        return subparser

    lock_parser = command("lock", "pin the server target and newest releases into a new lock", lambda a: resolve.create_lock(a.minecraft, a.loader, a.java))
    lock_parser.add_argument("minecraft")
    lock_parser.add_argument("loader")
    lock_parser.add_argument("java", help="Java toolchain directory under toolchains/")
    command("build", "export the Prism .mrpack from the lock", lambda _: mrpack.build())
    command("install", "sync runtime/mods, stage the launcher, and write serve.sh", lambda _: runtime.install())
    upgrade_steps = commands.add_parser("upgrade", help="change mod releases or the Fabric loader: plan, apply, or roll back").add_subparsers(dest="step", required=True)
    plan_parser = upgrade_steps.add_parser("plan", help="resolve the change, show the diff, and save it as the pending plan; changes nothing else")
    plan_parser.set_defaults(run=lambda a: plan.create(a.refresh, a.loader, a.installer))
    plan_parser.add_argument("--refresh", action="store_true", help="re-resolve every mod to its newest release instead of keeping locked pins")
    plan_parser.add_argument("--loader", help="Fabric loader version; default: the lock's")
    plan_parser.add_argument("--installer", help="Fabric installer version; default: the lock's")
    apply_parser = upgrade_steps.add_parser("apply", help="publish the pending plan (plan.json), after a backup; never starts the server")
    apply_parser.set_defaults(run=lambda _: plan.apply(PLAN))
    rollback_parser = upgrade_steps.add_parser("rollback", help="restore the files from a backup taken by apply")
    rollback_parser.set_defaults(run=lambda a: runtime.rollback(a.backup, a.world))
    rollback_parser.add_argument("backup", help="folder name under runtime/backups/, or a path")
    rollback_parser.add_argument("--world", action="store_true", help="also replace the world with the backup's copy")
    command("upstream", "clone each mod's source and unpack each locked datapack under reference/, if missing", lambda _: source.fetch_missing(lock.read()))
    command("reference", "decompile the locked Minecraft server and client into reference/minecraft/<version>/, with their resources and data reports", lambda _: reference.run())
    command("sandbox", "rebuild the throwaway server from the locked set plus every mod built under mods/; deletes its world, keeps its EULA, starts nothing", lambda _: sandbox.run())
    check_parser = command("check", "read-only: could the lock move to another Minecraft version?", lambda a: check.run(a.minecraft, a.loader, a.java))
    check_parser.add_argument("minecraft")
    check_parser.add_argument("loader", nargs="?", help="default: newest stable loader")
    check_parser.add_argument("--java", help="Java toolchain to check against; default: the lock's")

    args = parser.parse_args()
    require_minecraft_user()
    return args.run(args) or 0

def require_minecraft_user():
    if pwd.getpwuid(os.geteuid()).pw_name != "minecraft":
        raise PackError("Run this as the minecraft user.")
    if not PROJECT.is_dir():
        raise PackError(f"Project directory missing: {PROJECT}")

if __name__ == "__main__":
    try:
        sys.exit(main())
    except PackError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, KeyError) as error:
        print(f"Could not finish: {error!r}", file=sys.stderr)
        sys.exit(2)
