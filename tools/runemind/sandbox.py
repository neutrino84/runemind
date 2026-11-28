"""A throwaway server beside the managed runtime, for trying the mods built under mods/ against the locked pack."""
import hashlib
import json
import shutil
import zipfile

from . import BASE, MOD_PROJECTS, SANDBOX, deploy, lock, require, runtime

KEPT = ("eula.txt", ".runemind.lock")  # the EULA is accepted by hand once; the lock is held while the sandbox is rebuilt

def built_jar(folder):
    """The one JAR Gradle left for the mod project, after checking it is that mod at the version gradle.properties names."""
    jars = list((folder / "build/libs").glob("*.jar"))
    require(len(jars) == 1, f"Expected one JAR in {folder}/build/libs, found {len(jars)}. Run ./gradlew build there.")
    (jar,) = jars
    with zipfile.ZipFile(jar) as archive:
        found = json.loads(archive.read("fabric.mod.json"))
    wanted = deploy.parse_properties((folder / "gradle.properties").read_text(encoding="utf-8").splitlines())["version"]
    require(
        (found["id"], found["version"]) == (folder.name, wanted),
        f"{jar.name} is {found['id']} {found['version']}, but mods/{folder.name} is {folder.name} {wanted}. Rebuild it.",
    )
    return jar

def built_jars():
    """The built JAR of every mod project under mods/. An unbuilt project is an error, so it is never silently left out."""
    return [built_jar(folder) for folder in sorted(MOD_PROJECTS.glob("*")) if folder.is_dir()]

def clear(server):
    """Remove everything in the server folder, the world included, except the files kept between runs."""
    for path in sorted(server.root.iterdir()):
        if path.name in KEPT:
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        print("Removed:", path.relative_to(BASE))

def run():
    """Rebuild the sandbox from the lock plus every mod built under mods/, keeping only its EULA. Starts nothing and never touches runtime/."""
    jars = built_jars()
    pack = lock.read()
    server = runtime.Server(SANDBOX, SANDBOX / "serve.sh")
    server.root.mkdir(exist_ok=True)
    with runtime.locked(server):
        clear(server)
        changes = runtime.deployment(pack, pack, server)
        for jar in jars:
            data = jar.read_bytes()
            changes[server.mods / jar.name] = data
            print(f"Test JAR: {jar.name} ({len(data)} bytes, sha1 {hashlib.sha1(data).hexdigest()})")
        runtime.publish(changes, server)
    print(f"Sandbox ready: {server.root}. No server was started.")
    print(f"Start {server.script} yourself. The EULA in {server.root / 'eula.txt'} is kept between runs; accept it once, after the first start.")
