"""Validate the rendered synthetic deployment without starting containers or reading secrets."""
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
environment = {
    "PATH": os.environ["PATH"],
    "INVITED_ETF_SECRETS": "/isolated-invited-secrets",
    "INVITED_ETF_AUTH0_DOMAIN": "synthetic.example.invalid",
    "INVITED_ETF_AUTH0_CLIENT_ID": "fixture",
    "INVITED_ETF_CALLBACK": "https://synthetic.example.invalid/auth/callback",
    "LAGRANGE_CODE_COMMIT": "1" * 40,
}
config = json.loads(subprocess.check_output(
    ["docker", "compose", "--env-file", "/dev/null", "-f", str(ROOT / "compose.yml"),
     "config", "--format", "json"], env=environment
))
services = config["services"]
assert config["name"] == "lagrange-invited-etf"
assert set(services) == {"postgres", "db-role-bootstrap", "db-migrate", "member-schema",
                         "api-server", "web", "reverse-proxy", "member-worker"}
assert set(config["volumes"]) == {"pgdata"}
assert config["volumes"]["pgdata"]["name"] == "lagrange-invited-etf_pgdata"
assert not config["volumes"]["pgdata"].get("external")
assert set(services["member-worker"]["networks"]) == {"database"}
assert config["networks"]["database"]["internal"]
assert services["postgres"]["environment"]["POSTGRES_DB"] == "lagrange_invited_synthetic"
for name, service in services.items():
    if name != "reverse-proxy":
        assert not service.get("ports"), name
    for mount in service.get("volumes", []):
        if mount["type"] == "bind":
            source = Path(mount["source"])
            assert (source.is_relative_to(ROOT) or source == ROOT.parent / "nginx/nginx.conf"), source
            assert mount.get("read_only"), source
    if "DB_NAME" in service.get("environment", {}):
        assert service["environment"]["DB_HOST"] == "postgres"
        assert service["environment"]["DB_PORT"] == "5432"
        assert service["environment"]["DB_NAME"] == "lagrange_invited_synthetic"
assert [p["target"] for p in services["reverse-proxy"]["ports"]] == [8443]
for name in ("api-server", "web", "member-worker"):
    assert services[name]["environment"]["INVITED_ETF_MODE"] == "synthetic"
assert services["api-server"]["environment"]["APP_ENV"] == "production"
for secret in config["secrets"].values():
    assert Path(secret["file"]).is_relative_to(environment["INVITED_ETF_SECRETS"])
assert all("kis" not in name.lower() for name in config["secrets"])
print("PASS: dedicated PostgreSQL volume, TLS edge, synthetic services and isolated worker network")
