"""Build cover text metadata from issue details and the saved parish profile."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .issue_metadata import IssueMetadata

@dataclass(frozen=True)
class CoverMetadata:
    publication_title: str
    church_name: str
    volume_label: str
    period_label: str
    church_address: str
    official_email: str
    website: str
    church_seal_asset: str

def build_cover_metadata(issue: IssueMetadata, parish_profile: Mapping[str, Any]) -> CoverMetadata:
    """The admin supplies artwork; the application generates all other cover details."""
    identity = parish_profile.get("identity", {})
    contacts = parish_profile.get("contacts", {})
    return CoverMetadata(
        publication_title=str(identity.get("publication_title") or "Stephanian Koinonia"),
        church_name=str(identity.get("church_name") or ""),
        volume_label=issue.cover_volume,
        period_label=issue.cover_period,
        church_address=str(contacts.get("church_address") or ""),
        official_email=str(contacts.get("official_email") or ""),
        website=str(contacts.get("website") or ""),
        church_seal_asset=str(identity.get("church_seal_asset") or ""),
    )
