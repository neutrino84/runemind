"""Reference snapshot of the locked Minecraft version: decompiled source, shipped resources, and the server's data reports."""
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

from . import MINECRAFT_REFERENCE, PackError, files, java, lock, mojang, require

# The regular JAR bundles Vineflower's plugins; the slim one does not. Pinned like the launcher, by size and SHA-1.
VINEFLOWER = {
    "filename": "vineflower-1.12.0.jar",
    "url": "https://repo1.maven.org/maven2/org/vineflower/vineflower/1.12.0/vineflower-1.12.0.jar",
    "size": 1633863,
    "hashes": {"sha1": "85570609a0a5941a7d2918b6260b209de810f66f"},
    "evidence": "Maven Central regular JAR; size and SHA-1 as published there",
}
HEAP_LIMIT = "-Xmx3G"  # per Java run; the container is shared with another server
GENERATOR_FLAGS = ("--reports", "--output", "generated")  # no --server: its data pack output duplicates the JAR's own data/

def run_java(java_bin, arguments, folder=None):
    """Run the pinned Java, in the folder if given. A failing exit becomes a PackError."""
    try:
        subprocess.run([java_bin, HEAP_LIMIT, *arguments], cwd=folder, check=True)
    except subprocess.CalledProcessError as error:
        raise PackError(f"Java exited with {error.returncode}: {' '.join(map(str, arguments))}") from error

def extract_resources(jar, folder):
    """Extract a JAR's non-class files, leaving out META-INF, which holds only packaging data."""
    with zipfile.ZipFile(jar) as archive:
        archive.extractall(folder, [
            member.filename for member in archive.infolist()
            if not member.is_dir() and not member.filename.endswith(".class") and not member.filename.startswith("META-INF/")
        ])

def extract_server_jar(bundle, folder):
    """Extract the one server JAR inside a bundler JAR into the folder. Return its path."""
    with zipfile.ZipFile(bundle) as archive:
        inner = [name for name in archive.namelist() if name.startswith("META-INF/versions/") and name.endswith(".jar")]
        require(len(inner) == 1, f"Expected one server JAR in {bundle.name}, found {len(inner)}.")
        return archive.extract(inner[0], folder)

def snapshot(java_bin, decompiler, jar, folder):
    """Extract a JAR's resources and decompile its classes, side by side in the folder."""
    extract_resources(jar, folder / "resources")
    source = folder / "source"
    source.mkdir(parents=True)
    run_java(java_bin, ["-jar", decompiler, jar, source])

def run():
    """Write reference/minecraft/<locked version>/ for the locked server and its client. Never touches runtime/ and starts no server."""
    pack = lock.read()
    minecraft = pack["minecraft"]
    folder = MINECRAFT_REFERENCE / minecraft
    require(not folder.exists(), f"Reference already exists; delete it to rebuild: {folder}")
    java_bin = java.home(pack["java"]) / "bin/java"
    server = pack["server"]
    client = mojang.jar(mojang.metadata(minecraft), minecraft, "client")
    decompiler, bundle, client_jar = files.cached(VINEFLOWER), files.cached(server), files.cached(client)
    # staged() creates MINECRAFT_REFERENCE before the scratch folder goes into it.
    with files.staged(folder) as staging, tempfile.TemporaryDirectory(dir=MINECRAFT_REFERENCE) as temporary:
        scratch = Path(temporary)
        snapshot(java_bin, decompiler, extract_server_jar(bundle, scratch), staging / "server")
        # The bundler unpacks its libraries into the working directory, so the generator runs in scratch.
        run_java(java_bin, ["-DbundlerMainClass=net.minecraft.data.Main", "-jar", bundle, *GENERATOR_FLAGS], scratch)
        (scratch / "generated/reports").rename(staging / "server/reports")
        snapshot(java_bin, decompiler, client_jar, staging / "client")
        provenance = {
            "minecraft": minecraft,
            "java": pack["java"],
            "server": server,
            "client": client,
            "decompiler": VINEFLOWER,
            "generator_flags": GENERATOR_FLAGS,
        }
        files.write(staging / "provenance.json", json.dumps(provenance, indent=2).encode("utf-8"))
    print("Created:", folder)
