#!/usr/bin/env python3
"""
AWS Resource Tracker
---------------------
A command-line tool that scans an AWS account and reports on active
resources across EC2, S3, RDS, and Lambda — helping track what's
running, spot idle/unused resources, and export a summary report
for cost visibility and cleanup.

Usage:
    python aws_resource_tracker.py --region us-east-1
    python aws_resource_tracker.py --region us-east-1 --services ec2,s3
    python aws_resource_tracker.py --region us-east-1 --output json
    python aws_resource_tracker.py --region us-east-1 --output both --outfile report

Requires:
    pip install boto3
    AWS credentials configured via `aws configure` or environment variables.
"""

import argparse
import csv
import json
import logging
import sys
from datetime import datetime, timezone

import boto3
from botocore.exceptions import (
    NoCredentialsError,
    PartialCredentialsError,
    ClientError,
    EndpointConnectionError,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("aws-resource-tracker")


# --------------------------------------------------------------------------
# Resource collectors — one function per AWS service
# --------------------------------------------------------------------------

def get_ec2_instances(session, region):
    """Return a list of EC2 instances with key details."""
    ec2 = session.client("ec2", region_name=region)
    instances = []
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate():
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                name = next(
                    (t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"),
                    "-",
                )
                instances.append(
                    {
                        "Name": name,
                        "InstanceId": inst["InstanceId"],
                        "Type": inst["InstanceType"],
                        "State": inst["State"]["Name"],
                        "AZ": inst.get("Placement", {}).get("AvailabilityZone", "-"),
                        "LaunchTime": str(inst.get("LaunchTime", "-")),
                    }
                )
    return instances


def get_s3_buckets(session, region):
    """Return a list of S3 buckets with approximate size/object count."""
    s3 = session.client("s3", region_name=region)
    cw = session.client("cloudwatch", region_name=region)
    buckets = []
    response = s3.list_buckets()
    for b in response.get("Buckets", []):
        name = b["Name"]
        created = str(b["CreationDate"])
        size_bytes = _get_bucket_metric(cw, name, "BucketSizeBytes", "StandardStorage")
        object_count = _get_bucket_metric(cw, name, "NumberOfObjects", "AllStorageTypes")
        buckets.append(
            {
                "Name": name,
                "CreationDate": created,
                "SizeBytes": size_bytes if size_bytes is not None else "N/A",
                "ObjectCount": object_count if object_count is not None else "N/A",
            }
        )
    return buckets


def _get_bucket_metric(cw, bucket_name, metric_name, storage_type):
    """Fetch a CloudWatch storage metric for a bucket (best-effort, may be delayed)."""
    from datetime import timedelta
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=2)
        stats = cw.get_metric_statistics(
            Namespace="AWS/S3",
            MetricName=metric_name,
            Dimensions=[
                {"Name": "BucketName", "Value": bucket_name},
                {"Name": "StorageType", "Value": storage_type},
            ],
            StartTime=start,
            EndTime=end,
            Period=86400,
            Statistics=["Average"],
        )
        points = stats.get("Datapoints", [])
        if points:
            return round(points[-1]["Average"], 2)
    except ClientError:
        pass
    return None


def get_rds_instances(session, region):
    """Return a list of RDS database instances."""
    rds = session.client("rds", region_name=region)
    dbs = []
    paginator = rds.get_paginator("describe_db_instances")
    for page in paginator.paginate():
        for db in page["DBInstances"]:
            dbs.append(
                {
                    "DBIdentifier": db["DBInstanceIdentifier"],
                    "Engine": db["Engine"],
                    "Class": db["DBInstanceClass"],
                    "Status": db["DBInstanceStatus"],
                    "MultiAZ": db.get("MultiAZ", False),
                    "StorageGB": db.get("AllocatedStorage", "-"),
                }
            )
    return dbs


def get_lambda_functions(session, region):
    """Return a list of Lambda functions."""
    lam = session.client("lambda", region_name=region)
    functions = []
    paginator = lam.get_paginator("list_functions")
    for page in paginator.paginate():
        for fn in page["Functions"]:
            functions.append(
                {
                    "FunctionName": fn["FunctionName"],
                    "Runtime": fn.get("Runtime", "-"),
                    "MemoryMB": fn.get("MemorySize", "-"),
                    "TimeoutSec": fn.get("Timeout", "-"),
                    "LastModified": fn.get("LastModified", "-"),
                }
            )
    return functions


COLLECTORS = {
    "ec2": ("EC2 Instances", get_ec2_instances),
    "s3": ("S3 Buckets", get_s3_buckets),
    "rds": ("RDS Instances", get_rds_instances),
    "lambda": ("Lambda Functions", get_lambda_functions),
}


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

def print_table(title, rows):
    print(f"\n{'=' * 60}")
    print(f"  {title}  ({len(rows)} found)")
    print(f"{'=' * 60}")
    if not rows:
        print("  No resources found.")
        return
    headers = list(rows[0].keys())
    col_widths = [max(len(h), max(len(str(r[h])) for r in rows)) for h in headers]
    header_line = " | ".join(h.ljust(w) for h, w in zip(headers, col_widths))
    print(header_line)
    print("-" * len(header_line))
    for r in rows:
        print(" | ".join(str(r[h]).ljust(w) for h, w in zip(headers, col_widths)))


def export_json(report, outfile):
    path = f"{outfile}.json"
    with open(path, "w") as f:
        json.dump(report, f, indent=2, default=str)
    log.info("JSON report saved to %s", path)


def export_csv(report, outfile):
    path = f"{outfile}.csv"
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Service", "Field", "Value"])
        for service, rows in report.items():
            if service == "_meta":
                continue
            if not rows:
                writer.writerow([service, "-", "No resources found"])
                continue
            for row in rows:
                for key, value in row.items():
                    writer.writerow([service, key, value])
    log.info("CSV report saved to %s", path)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Scan an AWS account and report on active resources."
    )
    parser.add_argument("--region", required=True, help="AWS region, e.g. us-east-1")
    parser.add_argument(
        "--profile", default=None, help="Named AWS CLI profile to use (optional)"
    )
    parser.add_argument(
        "--services",
        default="ec2,s3,rds,lambda",
        help="Comma-separated services to scan (default: ec2,s3,rds,lambda)",
    )
    parser.add_argument(
        "--output",
        choices=["console", "json", "csv", "both"],
        default="console",
        help="Output format (default: console)",
    )
    parser.add_argument(
        "--outfile",
        default="aws_resource_report",
        help="Base filename for exported reports (no extension)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    requested = [s.strip().lower() for s in args.services.split(",")]
    unknown = [s for s in requested if s not in COLLECTORS]
    if unknown:
        log.error("Unknown service(s): %s. Valid options: %s", unknown, list(COLLECTORS))
        sys.exit(1)

    session_kwargs = {"profile_name": args.profile} if args.profile else {}

    try:
        session = boto3.Session(**session_kwargs)
    except Exception as e:  # profile not found, etc.
        log.error("Failed to create AWS session: %s", e)
        sys.exit(1)

    report = {
        "_meta": {
            "region": args.region,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "services_scanned": requested,
        }
    }

    log.info("Starting AWS resource scan in region '%s'...", args.region)

    try:
        for key in requested:
            title, collector_fn = COLLECTORS[key]
            log.info("Scanning %s...", title)
            rows = collector_fn(session, args.region)
            report[key] = rows
            if args.output in ("console", "both"):
                print_table(title, rows)
    except NoCredentialsError:
        log.error(
            "No AWS credentials found. Run 'aws configure' or set "
            "AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY environment variables."
        )
        sys.exit(1)
    except PartialCredentialsError:
        log.error("Incomplete AWS credentials found. Check your AWS config.")
        sys.exit(1)
    except EndpointConnectionError as e:
        log.error("Could not reach AWS endpoint: %s", e)
        sys.exit(1)
    except ClientError as e:
        log.error("AWS API error: %s", e)
        sys.exit(1)

    if args.output in ("json", "both"):
        export_json(report, args.outfile)
    if args.output in ("csv", "both"):
        export_csv(report, args.outfile)

    total = sum(len(v) for k, v in report.items() if k != "_meta")
    log.info("Scan complete. Total resources found: %d", total)


if __name__ == "__main__":
    main()
