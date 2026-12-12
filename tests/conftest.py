import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
# Las pruebas nunca tocan los archivos reales del usuario (perfil y ajustes).
import tempfile  # noqa: E402
os.environ["PLANETARY_SANDBOX_HOME"] = tempfile.mkdtemp(prefix="psandbox-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
