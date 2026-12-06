"""The 43 additive practical workspaces, separated from the legacy catalogue."""

from .crypto import CRYPTO
from .evidence import EVIDENCE
from .network import NETWORK
from .web import WEB

PRACTICAL_LABS = WEB + CRYPTO + NETWORK + EVIDENCE
