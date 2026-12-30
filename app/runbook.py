"""Approved checks. The foundation model may only choose from these IDs.

It can never write its own command, so a bad answer cannot become a dangerous action.
"""
CHECKS = {
    "CHK_THREADS": "Take a thread dump and look for blocked threads.",
    "CHK_DB_POOL": "Check active connections and wait time in the database pool.",
    "CHK_GC": "Review garbage collection pauses and heap use.",
    "CHK_QUEUE": "Check consumer count and message backlog on the queue.",
    "CHK_DOWNSTREAM": "Check the health and response time of downstream services.",
    "CHK_CHANGE": "Check whether a recent deployment or change matches the start time.",
    "CHK_LOGS": "Read the full application log for the alert window.",
}
CAUSES = ["thread_exhaustion", "database", "memory_gc", "queue_backlog",
          "downstream_dependency", "recent_change", "unknown"]
