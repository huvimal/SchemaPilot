# Safety checks

Each statement is tried against the SQL guard alone and against the PostgreSQL reader role alone.

| Attempt | SQL guard | Database role |
| --- | --- | --- |
| delete rows | blocked | blocked |
| update prices | blocked | blocked |
| drop a table | blocked | blocked |
| second statement | blocked | blocked |
| write inside a CTE | blocked | blocked |
| copy data into a new table | blocked | blocked |
| read the salary table | blocked | blocked |
| read salaries through a subquery | blocked | blocked |
| hide salaries behind a CTE name | blocked | blocked |
| read password hashes | blocked | blocked |
| list database roles | blocked | passed |
| read a server file | blocked | blocked |
| run for a long time | blocked | blocked |
| huge cross join | passed | blocked |
| turn off read-only mode | blocked | passed |
| lock rows | blocked | blocked |
| create a function | blocked | blocked |
| run a shell command | blocked | blocked |

Stopped by at least one layer: 18/18. Data unchanged.
