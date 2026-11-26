# notification-service (planned, Week 13+)

Second service of the Campus Facility Ticketing system. **Not built in Week 12.**

**Purpose:** notify the reporter when a ticket changes status (OPEN → IN_PROGRESS → RESOLVED),
and send technicians a daily summary of open HIGH-priority tickets.

**Plan**
- Own Docker image `notification-service`, stored in its own ECR repository.
- `ticket-service` calls `POST /notify` on this service (internal Docker network / later via ECS service discovery)
  whenever `status` changes; the service sends email through Amazon SNS (or SES when available).
- Endpoints: `POST /notify`, `GET /health`.
- Runs on the same EC2 host first (port 8081, internal only), then on Amazon ECS.
