import os
import sys

from pymongo import MongoClient
from pymongo.errors import PyMongoError

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("MONGODB_DATABASE", "job_tracker")


def main() -> int:
    print(f"Connecting to MongoDB at {MONGODB_URI} ...")
    try:
        client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        database = client[DATABASE_NAME]

        print("Connection successful.")
        print(f"Database: {DATABASE_NAME}")
        print(f"Collections: {database.list_collection_names()}")

        for collection_name in ("users", "jobs", "applications"):
            collection = database[collection_name]
            print(
                f"- {collection_name}: "
                f"{collection.count_documents({})} documents"
            )

        client.close()
        return 0
    except PyMongoError as exc:
        print(f"MongoDB connection failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
