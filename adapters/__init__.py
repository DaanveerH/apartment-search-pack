"""Explicitly configured sources. Importing this package never starts a read."""
from .base import SourceAdapter
from .hpd import HpdBuildings, hpd_source
from .partner import PartnerFeed
from .registry import Registry

__all__ = ["HpdBuildings", "PartnerFeed", "Registry", "SourceAdapter", "hpd_source"]
