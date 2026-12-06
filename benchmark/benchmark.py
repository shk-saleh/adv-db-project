
import argparse
import csv
import math
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.write_concern import WriteConcern
import os


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_URI = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27018")
DEFAULT_DATABASE = (
    os.getenv("DATABASE_NAME")
    or os.getenv("MONGODB_DB")
    or "job_tracker"
)

RESULTS_DIR = PROJECT_ROOT / "benchmark" / "results"

STATUSES = [
    "screening",
    "assessment",
    "interview",
    "rejected",
    "offer",
]


def percentile_95(values):
    if not values:
        return 0.0

    ordered = sorted(values)
    index = math.ceil(0.95 * len(ordered)) - 1
    return ordered[index]


def calculate_metrics(values):
    if not values:
        return {
            "count": 0,
            "avg_ms": 0.0,
            "p95_ms": 0.0,
        }

    return {
        "count": len(values),
        "avg_ms": fmean(values),
        "p95_ms": percentile_95(values),
    }


def run_worker(
    worker_id,
    start_event,
    deadline,
    client,
    database,
    user_ids,
    job_ids,
    write_concern,
):
    rng = random.Random(42 + worker_id)

    applications = database["applications"]
    critical_applications = applications.with_options(
        write_concern=write_concern
    )

    latencies = {
        "read": [],
        "insert": [],
        "critical_update": [],
    }

    errors = 0
    error_samples = []

    start_event.wait()

    while time.perf_counter() < deadline:
        choice = rng.random()

        if choice < 0.70:
            operation = "read"

        elif choice < 0.90:
            operation = "insert"

        else:
            operation = "critical_update"

        operation_start = time.perf_counter()

        try:
            if operation == "read":
                user_id = rng.choice(user_ids)

                # Fetch the latest 20 applications for a user.
                list(
                    applications.find(
                        {"userId": user_id}
                    )
                    .sort("appliedAt", -1)
                    .limit(20)
                )

            elif operation == "insert":
                now = datetime.now(timezone.utc)

                document = {
                    "_id": f"BENCH-{uuid.uuid4().hex}",
                    "userId": rng.choice(user_ids),
                    "jobId": rng.choice(job_ids),
                    "status": "applied",
                    "appliedAt": now,
                    "createdAt": now,
                    "updatedAt": now,
                    "source": "benchmark",
                    "notes": "Benchmark-generated application",
                }

                applications.insert_one(document)

            else:
                user_id = rng.choice(user_ids)

                # Update the latest application belonging to this user.
                # The baseline uses w=1; the distributed test can use majority.
                critical_applications.find_one_and_update(
                    {"userId": user_id},
                    {
                        "$set": {
                            "status": rng.choice(STATUSES),
                            "updatedAt": datetime.now(timezone.utc),
                        }
                    },
                    sort=[("appliedAt", -1)],
                )

            elapsed_ms = (
                time.perf_counter() - operation_start
            ) * 1000

            latencies[operation].append(elapsed_ms)

        except Exception as exc:
            errors += 1

            if len(error_samples) < 5:
                error_samples.append(str(exc))

    return {
        "latencies": latencies,
        "errors": errors,
        "error_samples": error_samples,
    }


def main():
    parser = argparse.ArgumentParser(
        description="MongoDB single-node baseline benchmark"
    )

    parser.add_argument(
        "--clients",
        type=int,
        required=True,
        help="Number of concurrent clients",
    )

    parser.add_argument(
        "--duration",
        type=int,
        default=60,
        help="Benchmark duration in seconds",
    )

    parser.add_argument(
        "--uri",
        default=DEFAULT_URI,
        help="MongoDB connection URI",
    )

    parser.add_argument(
        "--database",
        default=DEFAULT_DATABASE,
        help="MongoDB database name",
    )

    parser.add_argument(
        "--write-concern",
        choices=["1", "majority"],
        default="1",
        help="Write concern for critical updates",
    )

    args = parser.parse_args()

    if args.clients < 1 or args.duration < 1:
        parser.error("Clients and duration must be positive.")

    if args.write_concern == "majority":
        write_concern = WriteConcern(w="majority")
    else:
        write_concern = WriteConcern(w=1)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\nConnecting to MongoDB...")
    print(f"URI: {args.uri}")
    print(f"Database: {args.database}")
    print(f"Clients: {args.clients}")
    print(f"Duration: {args.duration} seconds")
    print(f"Critical update write concern: {args.write_concern}")

    client = MongoClient(
        args.uri,
        serverSelectionTimeoutMS=5000,
        appname="JobTrackerBenchmark",
    )

    client.admin.command("ping")

    database = client[args.database]

    # Load IDs once, before the timed benchmark.
    user_ids = [
        doc["_id"]
        for doc in database["users"].find({}, {"_id": 1})
    ]
    
    job_ids = [
        doc["_id"]
        for doc in database["jobs"].find({}, {"_id": 1})
    ]

    if not user_ids or not job_ids:
        raise RuntimeError(
            "Could not load userId/jobId values. "
            "Check your users and jobs collection schema."
        )

    print(f"Loaded {len(user_ids):,} users.")
    print(f"Loaded {len(job_ids):,} jobs.")

    start_event = threading.Event()

    start_time = time.perf_counter()
    deadline = start_time + args.duration

    print("\nStarting benchmark...\n")

    with ThreadPoolExecutor(
        max_workers=args.clients
    ) as executor:

        futures = [
            executor.submit(
                run_worker,
                worker_id,
                start_event,
                deadline,
                client,
                database,
                user_ids,
                job_ids,
                write_concern,
            )
            for worker_id in range(args.clients)
        ]

        # Release all workers at approximately the same time.
        start_event.set()

        results = [future.result() for future in futures]

    actual_duration = time.perf_counter() - start_time

    combined = {
        "read": [],
        "insert": [],
        "critical_update": [],
    }

    total_errors = 0
    all_error_samples = []

    for result in results:
        for operation in combined:
            combined[operation].extend(
                result["latencies"][operation]
            )

        total_errors += result["errors"]
        all_error_samples.extend(result["error_samples"])

    successful_operations = sum(
        len(values) for values in combined.values()
    )

    throughput = (
        successful_operations / actual_duration
        if actual_duration > 0
        else 0
    )

    all_latencies = [
        latency
        for values in combined.values()
        for latency in values
    ]

    overall_metrics = calculate_metrics(all_latencies)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S"
    )

    summary_file = RESULTS_DIR / "baseline_summary.csv"

    summary = {
        "timestamp_utc": timestamp,
        "clients": args.clients,
        "requested_duration_sec": args.duration,
        "actual_duration_sec": round(actual_duration, 3),
        "write_concern": args.write_concern,
        "successful_operations": successful_operations,
        "failed_operations": total_errors,
        "throughput_ops_sec": round(throughput, 3),
        "average_latency_ms": round(
            overall_metrics["avg_ms"], 3
        ),
        "p95_latency_ms": round(
            overall_metrics["p95_ms"], 3
        ),
    }

    for operation, values in combined.items():
        metrics = calculate_metrics(values)

        summary[f"{operation}_count"] = metrics["count"]
        summary[f"{operation}_avg_ms"] = round(
            metrics["avg_ms"], 3
        )
        summary[f"{operation}_p95_ms"] = round(
            metrics["p95_ms"], 3
        )

    write_header = (
        not summary_file.exists()
        or summary_file.stat().st_size == 0
    )

    with summary_file.open(
        "a", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=list(summary.keys())
        )

        if write_header:
            writer.writeheader()

        writer.writerow(summary)

    # Save individual operation latencies for later analysis.
    raw_file = RESULTS_DIR / (
        f"baseline_{args.clients}clients_{timestamp}_latencies.csv"
    )

    with raw_file.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)

        writer.writerow([
            "operation",
            "latency_ms",
        ])

        for operation, values in combined.items():
            for latency in values:
                writer.writerow([
                    operation,
                    round(latency, 4),
                ])

    print("\n========== BENCHMARK RESULTS ==========")
    print(f"Clients: {args.clients}")
    print(f"Actual duration: {actual_duration:.2f} seconds")
    print(f"Successful operations: {successful_operations:,}")
    print(f"Failed operations: {total_errors:,}")
    print(f"Throughput: {throughput:.2f} ops/sec")
    print(
        f"Average latency: "
        f"{overall_metrics['avg_ms']:.2f} ms"
    )
    print(
        f"P95 latency: "
        f"{overall_metrics['p95_ms']:.2f} ms"
    )

    print("\nOperation counts:")
    for operation, values in combined.items():
        print(f"{operation}: {len(values):,}")

    print(f"\nSummary saved to: {summary_file}")
    print(f"Raw latencies saved to: {raw_file}")

    if all_error_samples:
        print("\nExample errors:")
        for error in all_error_samples[:5]:
            print(f"- {error}")

    client.close()


if __name__ == "__main__":
    main()