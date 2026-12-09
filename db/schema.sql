-- Run once as the admin user (the app user has no CREATE privilege):
--   mysql -h <endpoint> -u admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca=global-bundle.pem < db/schema.sql
-- Run db/create-app-user.sql first (it creates the database).
USE campus_ticketing;

CREATE TABLE IF NOT EXISTS tickets (
  ticketId      INT          NOT NULL AUTO_INCREMENT,
  title         VARCHAR(120) NOT NULL,
  description   TEXT         NOT NULL,
  category      VARCHAR(20)  NOT NULL,
  location      VARCHAR(120) NOT NULL,
  reporterName  VARCHAR(120) NOT NULL,
  reporterEmail VARCHAR(160) NOT NULL,
  priority      VARCHAR(10)  NOT NULL DEFAULT 'MEDIUM',
  status        VARCHAR(20)  NOT NULL DEFAULT 'OPEN',
  assignee      VARCHAR(120) NULL,
  createdAt     VARCHAR(32)  NOT NULL,
  updatedAt     VARCHAR(32)  NOT NULL,
  PRIMARY KEY (ticketId)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
