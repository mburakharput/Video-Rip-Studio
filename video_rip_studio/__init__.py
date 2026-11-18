"""Version is injected for Windows builds; source defaults to the last stable version."""
try:
    from ._build_version import VERSION as __version__
except ImportError:
    __version__ = '0.3.1'
