-- Run once as the RDS master user (admin). Replace CHANGE_ME with a real password
-- locally; never commit the real password.
--   mysql -h <endpoint> -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/create-app-user.sql
CREATE DATABASE IF NOT EXISTS campus_ticketing
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

-- REQUIRE SSL: the account cannot connect without TLS
CREATE USER IF NOT EXISTS 'ticket_app'@'%' IDENTIFIED BY 'CHANGE_ME' REQUIRE SSL;

-- Least privilege: data access on this one database only (no CREATE/DROP/ALTER)
GRANT SELECT, INSERT, UPDATE, DELETE ON campus_ticketing.* TO 'ticket_app'@'%';
