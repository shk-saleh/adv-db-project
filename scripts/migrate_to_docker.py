
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

SOURCE_URI = "mongodb://localhost:27017"
TARGET_URI = "mongodb://localhost:27018"
DATABASE = "job_tracker"

COLLECTIONS = ["users", "jobs", "applications"]
BATCH_SIZE = 5000


def main():
    source_client = MongoClient(SOURCE_URI)
    target_client = MongoClient(TARGET_URI)

    source_db = source_client[DATABASE]
    target_db = target_client[DATABASE]

    # Confirm both connections
    source_client.admin.command("ping")
    target_client.admin.command("ping")

    print("Connected to source and Docker MongoDB.")

    # Check source data
    for name in COLLECTIONS:
        count = source_db[name].count_documents({})
        print(f"Source {name}: {count:,}")

        if count == 0:
            raise RuntimeError(
                f"Source collection {name} is empty. Migration stopped."
            )

    # Never overwrite existing destination data
    for name in COLLECTIONS:
        count = target_db[name].count_documents({})
        if count != 0:
            raise RuntimeError(
                f"Destination collection {name} already has "
                f"{count:,} documents. Migration stopped."
            )

    print("\nStarting migration...\n")

    for name in COLLECTIONS:
        source_collection = source_db[name]
        target_collection = target_db[name]

        batch = []
        copied = 0

        cursor = source_collection.find({}).batch_size(BATCH_SIZE)

        for document in cursor:
            batch.append(document)

            if len(batch) >= BATCH_SIZE:
                target_collection.insert_many(batch, ordered=True)
                copied += len(batch)
                batch.clear()
                print(f"{name}: copied {copied:,}")

        if batch:
            target_collection.insert_many(batch, ordered=True)
            copied += len(batch)

        print(f"{name}: completed {copied:,} documents\n")

    print("Migration completed. Final destination counts:")

    for name in COLLECTIONS:
        print(
            f"{name}: "
            f"{target_db[name].count_documents({}):,}"
        )

    source_client.close()
    target_client.close()


if __name__ == "__main__":
    main()
