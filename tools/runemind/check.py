"""Read-only check: could the lock move to another Minecraft version?"""
from . import lock, resolve

def run(minecraft, loader=None, toolchain=None):
    """Report every blocker for moving the lock to a Minecraft version. Exit code: 0 ready, 1 blocked."""
    pack = lock.read()
    print(f"Lock targets Minecraft {pack['minecraft']} with loader {pack['loader']}; checking {minecraft}.")
    document, blockers = resolve.candidate(minecraft, loader, None, toolchain or pack["java"])
    if blockers:
        print(f"Blocked by:\n{blockers}")
        return 1
    print("\n".join(lock.diff(pack, document)) or "No changes.")
    print("No blockers found. Nothing was installed or started.")
    return 0
