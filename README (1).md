# 📊 AWS Resource Tracker

A Python command-line tool that scans an AWS account and generates a consolidated report of active resources across **EC2, S3, RDS, and Lambda** — built for visibility into what's running in an account and to support cost and resource cleanup reviews.

---

## 📌 Overview

In real AWS environments, resources are spread across multiple services and regions, making it easy to lose track of what's actually running — and what's quietly costing money. This tool connects to an AWS account via `boto3`, pulls live resource details from each service, and prints a clean console report or exports it as JSON/CSV for further analysis.

## ✨ Features

- **EC2** — lists all instances with ID, type, state, availability zone, and launch time
- **S3** — lists all buckets with creation date, approximate size, and object count (via CloudWatch storage metrics)
- **RDS** — lists all database instances with engine, class, status, Multi-AZ setting, and allocated storage
- **Lambda** — lists all functions with runtime, memory, timeout, and last modified date
- **Flexible scanning** — scan all services or just the ones you specify (`--services ec2,s3`)
- **Multiple output formats** — clean console tables, JSON, CSV, or both
- **Safe by default** — read-only AWS API calls only; the tool never creates, modifies, or deletes any resource
- **Proper error handling** — clear messages for missing credentials, permission errors, or connectivity issues instead of raw stack traces

## 🛠️ Tech Stack

- **Language:** Python 3
- **AWS SDK:** boto3 / botocore
- **AWS Services:** EC2, S3, RDS, Lambda, CloudWatch

## 🚀 Getting Started

### Prerequisites
- Python 3.8+
- An AWS account with an IAM user/role that has **read-only** access (e.g. the `ReadOnlyAccess` managed policy, or scoped `Describe*`/`List*`/`Get*` permissions for EC2, S3, RDS, and Lambda)
- AWS credentials configured locally via `aws configure` or environment variables

### Installation
```bash
git clone https://github.com/Gnaneshambati1/AWS_Resource_Tracker.git
cd AWS_Resource_Tracker
pip install -r requirements.txt
```

### Usage

Scan all supported services in a region and print to console:
```bash
python aws_resource_tracker.py --region us-east-1
```

Scan only specific services:
```bash
python aws_resource_tracker.py --region us-east-1 --services ec2,s3
```

Export the report as JSON, CSV, or both:
```bash
python aws_resource_tracker.py --region us-east-1 --output json
python aws_resource_tracker.py --region us-east-1 --output csv
python aws_resource_tracker.py --region us-east-1 --output both --outfile my_account_report
```

Use a named AWS CLI profile instead of the default:
```bash
python aws_resource_tracker.py --region us-east-1 --profile my-profile
```

### Sample Console Output
```
============================================================
  EC2 Instances  (2 found)
============================================================
Name        | InstanceId          | Type      | State   | AZ           | LaunchTime
--------------------------------------------------------------------------------
web-server  | i-0abc123def4567890 | t3.micro  | running | us-east-1a   | 2026-05-01 ...
db-server   | i-0def456abc7890123 | t3.small  | stopped | us-east-1b   | 2026-04-15 ...
```

## 📂 Project Structure
```
AWS_Resource_Tracker/
├── aws_resource_tracker.py   # Main CLI tool
├── requirements.txt          # Python dependencies
├── .gitignore
└── README.md
```

## 📈 Roadmap

- [ ] Add cost estimation via AWS Cost Explorer API
- [ ] Add multi-region scanning in a single run
- [ ] Flag idle/underutilized resources (e.g. stopped EC2 instances running for days, empty S3 buckets)
- [ ] Add Slack/email notification support for scheduled scans
- [ ] Package as a pip-installable CLI

## ⚠️ Permissions Note

This tool only performs **read-only** API calls (`Describe*`, `List*`, `Get*`). It does not create, modify, stop, or delete any AWS resource. Recommended IAM policy: AWS-managed `ReadOnlyAccess`, or a custom policy scoped to EC2, S3, RDS, Lambda, and CloudWatch read permissions.

## 👤 Author

**Gnanesh Ambati**
[LinkedIn](https://www.linkedin.com/in/gnanesh-ambati-b64975259/) · [GitHub](https://github.com/Gnaneshambati1)
