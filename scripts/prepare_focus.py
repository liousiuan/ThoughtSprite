"""Build focus atlas metadata and desktop-scale previews."""
from scripts.prepare_environment import index, preview
from src.services.focus import ART


if __name__ == "__main__":
    index("focus", ART)
    preview("focus", ART, "096")
