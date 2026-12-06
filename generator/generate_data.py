
import argparse
import os
import random
import sys
from datetime import timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from faker import Faker
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

MONGO_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DATABASE_NAME", os.getenv("MONGODB_DB", "job_tracker"))

STATUSES = [
    "draft", "applied", "screening", "assessment",
    "interview", "rejected", "offer"
]

TITLES = [
    "Software Engineer", "Frontend Developer",
    "Backend Developer", "Full Stack Developer",
    "Data Analyst", "Data Scientist", "AI Engineer",
    "DevOps Engineer", "QA Engineer", "Product Manager"
]

SKILLS = [
    "Python", "JavaScript", "TypeScript", "React",
    "Node.js", "FastAPI", "MongoDB", "PostgreSQL",
    "Docker", "AWS", "Git", "Machine Learning", "SQL"
]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50000)
    parser.add_argument("--users", type=int, default=1000)
    parser.add_argument("--jobs", type=int, default=500)
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    if min(args.count, args.users, args.jobs, args.batch_size) < 1:
        parser.error("All counts and batch size must be positive.")

    return args


def insert_batches(collection, documents, batch_size):
    for start in range(0, len(documents), batch_size):
        batch = documents[start:start + batch_size]
        collection.insert_many(batch)
        print(f"{collection.name}: {min(start + len(batch), len(documents)):,}/{len(documents):,}")


def generate_users(fake, count):
    return [
        {
            "_id": f"USER-{i:06d}",
            "name": fake.name(),
            "email": f"user{i:06d}@example.test",
            "createdAt": fake.date_time_between(
                start_date="-3y", end_date="now",
                tzinfo=timezone.utc
            ),
            "location": fake.city()
        }
        for i in range(1, count + 1)
    ]


def generate_jobs(fake, rng, count):
    jobs = []

    for i in range(1, count + 1):
        title = rng.choice(TITLES)
        skills = rng.sample(SKILLS, k=rng.randint(3, 6))

        jobs.append({
            "_id": f"JOB-{i:06d}",
            "title": title,
            "company": fake.company(),
            "location": fake.city(),
            "employmentType": rng.choice([
                "Full-time", "Part-time", "Contract", "Internship"
            ]),
            "requiredSkills": skills,
            "description": f"{title} requiring {', '.join(skills)}.",
            "createdAt": fake.date_time_between(
                start_date="-2y", end_date="now",
                tzinfo=timezone.utc
            )
        })

    return jobs


def generate_application(fake, rng, i, user_count, job_count):
    applied_at = fake.date_time_between(
        start_date="-2y", end_date="now",
        tzinfo=timezone.utc
    )

    status = rng.choices(
        STATUSES,
        weights=[5, 35, 18, 12, 12, 13, 5],
        k=1
    )[0]

    return {
        "_id": f"APP-{i:08d}",
        "userId": f"USER-{rng.randint(1, user_count):06d}",
        "jobId": f"JOB-{rng.randint(1, job_count):06d}",
        "status": status,
        "appliedAt": applied_at,
        "createdAt": applied_at,
        "updatedAt": applied_at + timedelta(days=rng.randint(0, 30)),
        "source": rng.choice([
            "LinkedIn", "Company Website", "Referral", "Job Board"
        ]),
        "notes": fake.sentence(nb_words=10)
    }


def main():
    args = parse_args()

    rng = random.Random(args.seed)
    Faker.seed(args.seed)
    fake = Faker()

    client = MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    )

    try:
        client.admin.command("ping")
        db = client[DB_NAME]

        users = db["users"]
        jobs = db["jobs"]
        applications = db["applications"]

        collections = [users, jobs, applications]

        existing = {
            col.name: col.count_documents({})
            for col in collections
        }

        if any(existing.values()) and not args.reset:
            print("Existing data found. Generation stopped.")
            print(existing)
            print("Use --reset only if you want to replace existing data.")
            sys.exit(1)

        if args.reset:
            print("Clearing existing collections...")
            for col in collections:
                col.delete_many({})

        print(f"Database: {DB_NAME}")
        print(f"Seed: {args.seed}")

        print("\nGenerating users...")
        insert_batches(
            users,
            generate_users(fake, args.users),
            args.batch_size
        )

        print("\nGenerating jobs...")
        insert_batches(
            jobs,
            generate_jobs(fake, rng, args.jobs),
            args.batch_size
        )

        print("\nGenerating applications...")
        batch = []

        for i in range(1, args.count + 1):
            batch.append(
                generate_application(
                    fake, rng, i, args.users, args.jobs
                )
            )

            if len(batch) >= args.batch_size:
                applications.insert_many(batch)
                print(f"Applications: {i:,}/{args.count:,}")
                batch.clear()

        if batch:
            applications.insert_many(batch)
            print(f"Applications: {args.count:,}/{args.count:,}")

        print("\nFinal document counts:")

        for col in collections:
            print(f"{col.name}: {col.count_documents({}):,}")

        print("\nSample application:")
        print(applications.find_one(
            {},
            {"_id": 1, "userId": 1, "jobId": 1, "status": 1}
        ))

    except PyMongoError as error:
        print(f"MongoDB error: {error}")
        sys.exit(1)

    finally:
        client.close()


if __name__ == "__main__":
    main()