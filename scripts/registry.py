"""Small helper for reading the model registry (a DynamoDB table)."""
import boto3

TABLE = "alert-triage-registry"


def all_versions():
    items = boto3.resource("dynamodb").Table(TABLE).scan(ConsistentRead=True)["Items"]
    return sorted(items, key=lambda i: int(i["version"]))


def find_approved(items, version=None):
    """Return the newest approved version, or the chosen one if it is approved."""
    if version is not None:
        items = [i for i in items if int(i["version"]) == version]
        if items and items[0]["status"] != "Approved":
            raise SystemExit(f"STOPPED: version {version} is {items[0]['status']}, not Approved.")
    approved = [i for i in items if i["status"] == "Approved"]
    if not approved:
        raise SystemExit("STOPPED: no approved model version was found.")
    return max(approved, key=lambda i: int(i["version"]))
