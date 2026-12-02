"""Check redacted entitlement metadata against the operator-selected five-member release scope."""

from datetime import date, datetime, timezone, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys


class MissingEvidence(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise MissingEvidence(reason)


def names(value):
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() == x and x for x in value) and len(value) == len(set(value))


def verify(scope, grant, document_hash, today):
    require(isinstance(scope, dict) and isinstance(grant, dict), "invalid metadata")
    require(scope.get("provider") in {"krx", "kis"} and scope["provider"] == grant.get("provider"),
            "provider differs from the selected release")
    require(isinstance(scope.get("entitlement_id"), str) and scope["entitlement_id"]
            and scope["entitlement_id"] == grant.get("entitlement_id"), "entitlement differs")
    require(scope.get("source_kind") == "market" and isinstance(scope.get("dataset_version"), str)
            and scope["dataset_version"].strip(), "market dataset version missing")
    members = scope.get("covered_users")
    require(names(members) and len(members) == 5 and "usr_owner" not in members, "five member identities required")
    granted_members = grant.get("covered_users")
    require(names(granted_members) and set(members) <= set(granted_members), "member coverage missing")
    datasets = scope.get("covered_datasets")
    granted_datasets = grant.get("covered_datasets")
    require(names(datasets) and datasets and names(granted_datasets) and set(datasets) <= set(granted_datasets),
            "dataset coverage missing")
    uses = grant.get("covered_uses")
    require(names(uses) and {"dataset", "factor", "recommendation", "backtest", "report", "benchmark"} <= set(uses),
            "member research uses missing")
    require(grant.get("lifecycle") == "ACTIVE" and date.fromisoformat(grant["effective_from"])
            <= today <= date.fromisoformat(grant["effective_until"]), "grant inactive or outside effective period")
    contract = grant["contract_document"]
    require(isinstance(contract, dict) and isinstance(contract.get("document_reference"), str)
            and contract["document_reference"].strip(), "contract reference missing")
    require(re.fullmatch(r"[0-9a-f]{64}", document_hash) and document_hash != "0" * 64
            and contract.get("document_hash") == {"algorithm": "SHA-256", "hex": document_hash}
            and scope.get("contract_sha256") == document_hash, "written document checksum differs")


def main():
    try:
        scope_path, grant_path, document_path = [
            Path(os.environ["PHASE1_MEMBER_" + name]) for name in ("SCOPE", "ENTITLEMENT", "DOCUMENT")
        ]
        require(grant_path.name.endswith(".json") and not grant_path.name.endswith(".example.json"),
                "example entitlement excluded")
        scope = json.loads(scope_path.read_text())
        grant = json.loads(grant_path.read_text())
        digest = sha256()
        with document_path.open("rb") as document:
            first = document.read(65536)
            require(bool(first), "written grant is empty")
            digest.update(first)
            for chunk in iter(lambda: document.read(65536), b""):
                digest.update(chunk)
        verify(scope, grant, digest.hexdigest(), datetime.now(timezone(timedelta(hours=9))).date())
    except MissingEvidence as error:
        print(str(error))
        return 1
    except (KeyError, ValueError, OSError, TypeError):
        print("operator-selected member scope, entitlement and written grant required")
        return 1
    print("active written grant matches selected provider, five members, datasets and uses")
    return 0


if __name__ == "__main__":
    sys.exit(main())
