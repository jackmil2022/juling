"""Install the Windows FFmpeg tools used by the bundled editing skills."""

from hashlib import file_digest
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

DESKTOP = Path(__file__).resolve().parent
RUNTIME = DESKTOP / 'ffmpeg'
PROBE_URL = "https://github.com/GyanD/codexffmpeg/releases/download/7.1/ffmpeg-7.1-essentials_build.zip"
PROBE_SHA256 = "fa7d4d7e795db0e2503f49f105f46ed5852386f0cfdd819899be3b65ebde24fc"


def fetch(url, destination):
    with urlopen(url, timeout=90) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def install_probe(cache: Path | None):
    destination = RUNTIME
    marker = destination / '.ffprobe-version'
    if marker.is_file() and marker.read_text().strip() == PROBE_SHA256 and all(
        (destination / name).is_file() for name in ('ffprobe.exe', 'LICENSE')
    ):
        return
    destination.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=destination) as temporary:
        archive = cache or Path(temporary) / 'ffmpeg.zip'
        if cache is None:
            fetch(PROBE_URL, archive)
        with archive.open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != PROBE_SHA256:
                raise RuntimeError('FFmpeg archive SHA-256 differs from the pinned value')
        with ZipFile(archive) as bundle:
            for suffix, name in (('/bin/ffprobe.exe', 'ffprobe.exe'), ('/LICENSE', 'LICENSE')):
                member, = (member for member in bundle.namelist() if member.endswith(suffix))
                with bundle.open(member) as source, (destination / name).open('wb') as output:
                    shutil.copyfileobj(source, output)
        marker.write_text(PROBE_SHA256 + '\n')


if __name__ == '__main__':
    install_probe(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    sys.path.insert(0, str(DESKTOP.parents[1] / 'backend'))
    from app.utils.ffmpeg import ffmpeg_executable

    executable = Path(ffmpeg_executable())
    destination = RUNTIME / 'ffmpeg.exe'
    if not destination.exists() or destination.stat().st_size != executable.stat().st_size:
        with TemporaryDirectory(dir=RUNTIME) as temporary:
            staged = Path(temporary) / destination.name
            shutil.copyfile(executable, staged)
            staged.replace(destination)
