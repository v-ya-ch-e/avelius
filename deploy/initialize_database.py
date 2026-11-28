"""Initialize an empty Avelius RDS database through a local SSM tunnel."""
import argparse
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import tempfile

import psycopg
from psycopg import sql


SCHEMAS = ("cases", "encounters")


def aws_json(args, *command):
    result = subprocess.run(
        ["aws", "--profile", args.profile, "--region", args.region, *command, "--output", "json"],
        capture_output=True, check=True,
    )
    return json.loads(result.stdout)


def credentials(path, endpoint):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        passwords = {role: secrets.token_urlsafe(36) for schema in SCHEMAS
                     for role in (schema, schema + "_migrate")}
        values = {"endpoint": endpoint, "passwords": passwords}
        # Publish the complete file before touching PostgreSQL. Concurrent starts
        # read the winner's passwords, including after an interrupted transaction.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            try:
                file.write(json.dumps(values).encode())
                file.flush()
                os.fsync(file.fileno())
                try:
                    os.link(file.name, path)
                except FileExistsError:
                    pass
            finally:
                os.unlink(file.name)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
        raise ValueError("Credentials must be in an owner-only regular file")
    values = json.loads(path.read_text())
    if values["endpoint"] != endpoint:
        raise ValueError("Credentials belong to a different database")
    return values["passwords"]


def initialize(db, passwords, master):
    db.execute("SELECT pg_advisory_xact_lock(hashtext('avelius-role-bootstrap'))")
    db.execute("REVOKE ALL ON DATABASE avelius FROM PUBLIC")
    db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
    for schema in SCHEMAS:
        migrator = schema + "_migrate"
        for name in (schema, migrator):
            role = sql.Identifier(name)
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)).fetchone():
                verifier = db.pgconn.encrypt_password(passwords[name].encode(), name.encode(), b"scram-sha-256")
                db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(verifier.decode())))
            db.execute(sql.SQL("GRANT CONNECT ON DATABASE avelius TO {}").format(role))
            db.execute(sql.SQL("ALTER ROLE {} IN DATABASE avelius SET search_path = {}").format(role, sql.Identifier(schema)))
        owner, runtime, admin = map(sql.Identifier, (migrator, schema, master))
        db.execute(sql.SQL("GRANT {} TO {} WITH SET TRUE, INHERIT FALSE").format(owner, admin))
        existing = db.execute("SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone()
        if existing and existing[0] != migrator:
            raise ValueError("Unexpected schema owner")
        db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION {}").format(runtime, owner))
        db.execute(sql.SQL("SET LOCAL ROLE {}").format(owner))
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(runtime, runtime))
        for kind, rights in (("TABLES", "SELECT, INSERT, UPDATE, DELETE"), ("SEQUENCES", "USAGE, SELECT")):
            db.execute(sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA {} GRANT {} ON {} TO {}")
                       .format(owner, runtime, sql.SQL(rights), sql.SQL(kind), runtime))
        db.execute("RESET ROLE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--region", default="eu-central-1")
    parser.add_argument("--instance", default="avelius-production")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ca", type=Path, required=True)
    parser.add_argument("--credentials", type=Path, required=True)
    args = parser.parse_args()
    if args.credentials.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("Keep credentials outside the checkout")
    instance = aws_json(args, "rds", "describe-db-instances", "--db-instance-identifier", args.instance)["DBInstances"][0]
    endpoint = instance["Endpoint"]["Address"]
    secret = aws_json(args, "secretsmanager", "get-secret-value", "--secret-id", instance["MasterUserSecret"]["SecretArn"])
    admin = json.loads(secret["SecretString"])
    passwords = credentials(args.credentials, endpoint)
    connection = dict(host=endpoint, hostaddr="127.0.0.1", port=args.port, dbname="avelius",
                      sslmode="verify-full", sslrootcert=str(args.ca), connect_timeout=10)
    with psycopg.connect(**connection, user=admin["username"], password=admin["password"]) as db:
        initialize(db, passwords, admin["username"])
    for schema in SCHEMAS:
        for name in (schema, schema + "_migrate"):
            with psycopg.connect(**connection, user=name, password=passwords[name]) as db:
                row = db.execute("SELECT current_schema(), current_user, has_schema_privilege(current_schema(), 'CREATE')").fetchone()
                if row != (schema, name, name.endswith("_migrate")):
                    raise RuntimeError("Schema privilege verification failed")
    print("Verified both schema owners and both runtime logins over TLS.")


if __name__ == "__main__":
    main()
