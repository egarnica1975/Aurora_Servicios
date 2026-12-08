"""Punto de entrada para Vercel (Python): expone la aplicación FastAPI que vive en api/app.
Vercel carga este archivo desde la raíz del repositorio; el código y el front (web/) viajan en el mismo paquete."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "api"))

from app.main import app  # noqa: E402,F401
