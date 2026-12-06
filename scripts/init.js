// This script runs only when MongoDB initializes a brand-new data directory.
const database = db.getSiblingDB("job_tracker");

database.createCollection("users");
database.createCollection("jobs");
database.createCollection("applications");

// Users
database.users.createIndex({ email: 1 }, { unique: true, name: "uq_users_email" });

// Jobs
database.jobs.createIndex({ company: 1, title: 1 }, { name: "idx_jobs_company_title" });
database.jobs.createIndex({ createdAt: -1 }, { name: "idx_jobs_created_at" });

// Applications: primary collection for the project's workload and benchmarks.
database.applications.createIndex(
  { userId: 1, appliedAt: -1 },
  { name: "idx_applications_user_applied_at" }
);
database.applications.createIndex(
  { jobId: 1 },
  { name: "idx_applications_job_id" }
);
database.applications.createIndex(
  { status: 1 },
  { name: "idx_applications_status" }
);
database.applications.createIndex(
  { createdAt: -1 },
  { name: "idx_applications_created_at" }
);

print("Initialized job_tracker database and collections.");
