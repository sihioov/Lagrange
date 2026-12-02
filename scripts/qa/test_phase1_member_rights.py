from copy import deepcopy
from datetime import date
from pathlib import Path
import json
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
gate = runpy.run_path(str(ROOT / "scripts/qa/phase1-member-rights.py"))
verify, MissingEvidence = gate["verify"], gate["MissingEvidence"]


class MemberRightsTests(unittest.TestCase):
    def setUp(self):
        self.grant = json.loads((ROOT / "configs/data-rights/krx.entitlement.example.json").read_text())
        self.digest = "1" * 64
        self.grant["contract_document"]["document_hash"]["hex"] = self.digest
        self.scope = {key: deepcopy(self.grant[key]) for key in
                      ("covered_users", "provider", "entitlement_id", "covered_datasets")}
        self.scope.update(contract_sha256=self.digest, source_kind="market", dataset_version="approved-input-v1")
        self.day = date(2026, 12, 3)

    def test_selected_five_seats_and_document(self):
        verify(self.scope, self.grant, self.digest, self.day)

    def test_current_owner_contract_cannot_cover_five_members(self):
        grant = json.loads((ROOT / "configs/data-rights/kis.entitlement.json").read_text())
        scope = dict(self.scope, provider=grant["provider"], entitlement_id=grant["entitlement_id"])
        with self.assertRaisesRegex(MissingEvidence, "member coverage"):
            verify(scope, grant, grant["contract_document"]["document_hash"]["hex"], self.day)

    def test_missing_and_mismatched_evidence(self):
        cases = [
            ({"covered_users": ["usr_a"] * 5}, {}), ({"source_kind": "synthetic"}, {}),
            ({"covered_users": ["usr_a", "usr_b", "usr_c", "usr_d", "usr_z"]}, {}),
            ({"covered_datasets": ["a_different_feed"]}, {}), ({"dataset_version": ""}, {}),
            ({"contract_sha256": "2" * 64}, {}), ({}, {"lifecycle": "REVOKED"}),
            ({}, {"effective_until": "2020-01-01"}), ({}, {"effective_from": "2099-01-01"}),
            ({}, {"covered_uses": ["dataset", "backtest"]}),
        ]
        for scope, grant in cases:
            with self.subTest(scope=scope, grant=grant), self.assertRaises(MissingEvidence):
                verify({**self.scope, **scope}, {**self.grant, **grant}, self.digest, self.day)
