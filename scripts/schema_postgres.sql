-- Praxion PostgreSQL Schema (generated from SQLAlchemy models)

CREATE TYPE userrole AS ENUM ('ADMIN', 'ANALYST', 'VIEWER');

CREATE TYPE agentstatus AS ENUM ('ACTIVE', 'SUSPENDED', 'DECOMMISSIONED');

CREATE TYPE resourcetype AS ENUM ('COMPUTE', 'STORAGE', 'DATABASE', 'NETWORK', 'IAM', 'CONTAINER', 'OTHER');

CREATE TYPE resourcestatus AS ENUM ('ACTIVE', 'INACTIVE', 'UNKNOWN');

CREATE TYPE severity AS ENUM ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFO');

CREATE TYPE findingstatus AS ENUM ('OPEN', 'REMEDIATED', 'ACCEPTED', 'FALSE_POSITIVE');

CREATE TYPE approvalstatus AS ENUM ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED');

CREATE TYPE remediationstatus AS ENUM ('PROPOSED', 'PENDING_APPROVAL', 'APPROVED', 'EXECUTING', 'COMPLETED', 'FAILED', 'REJECTED');

CREATE TABLE users (
	id VARCHAR NOT NULL, 
	username VARCHAR(64) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	hashed_password VARCHAR(255) NOT NULL, 
	role userrole NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
);

CREATE UNIQUE INDEX ix_users_username ON users (username);

CREATE TABLE agents (
	id VARCHAR NOT NULL, 
	name VARCHAR(128) NOT NULL, 
	role VARCHAR(64) NOT NULL, 
	permissions JSON NOT NULL, 
	status agentstatus NOT NULL, 
	metadata JSON, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_agents_name ON agents (name);

CREATE TABLE infrastructure_resources (
	id VARCHAR NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	resource_type resourcetype NOT NULL, 
	provider VARCHAR(64) NOT NULL, 
	region VARCHAR(64), 
	configuration JSON NOT NULL, 
	tags JSON NOT NULL, 
	status resourcestatus NOT NULL, 
	discovered_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE INDEX ix_infrastructure_resources_name ON infrastructure_resources (name);

CREATE TABLE policies (
	id VARCHAR NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	rego_content TEXT NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE resource_relationships (
	id VARCHAR NOT NULL, 
	source_id VARCHAR NOT NULL, 
	target_id VARCHAR NOT NULL, 
	relation_type VARCHAR(64) NOT NULL, 
	metadata JSON NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(source_id) REFERENCES infrastructure_resources (id), 
	FOREIGN KEY(target_id) REFERENCES infrastructure_resources (id)
);

CREATE INDEX ix_resource_relationships_target_id ON resource_relationships (target_id);

CREATE INDEX ix_resource_relationships_source_id ON resource_relationships (source_id);

CREATE TABLE security_findings (
	id VARCHAR NOT NULL, 
	resource_id VARCHAR, 
	scanner VARCHAR(64) NOT NULL, 
	check_id VARCHAR(128) NOT NULL, 
	title VARCHAR(512) NOT NULL, 
	description TEXT, 
	severity severity NOT NULL, 
	status findingstatus NOT NULL, 
	risk_score FLOAT, 
	details JSON NOT NULL, 
	discovered_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(resource_id) REFERENCES infrastructure_resources (id)
);

CREATE INDEX ix_security_findings_resource_id ON security_findings (resource_id);

CREATE TABLE activity_logs (
	id VARCHAR NOT NULL, 
	agent_id VARCHAR, 
	action VARCHAR(255) NOT NULL, 
	input_data JSON NOT NULL, 
	output_data JSON NOT NULL, 
	authorized BOOLEAN, 
	execution_time_ms FLOAT, 
	error TEXT, 
	timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE INDEX ix_activity_logs_agent_id ON activity_logs (agent_id);

CREATE INDEX ix_activity_logs_timestamp ON activity_logs (timestamp);

CREATE TABLE anomaly_records (
	id VARCHAR NOT NULL, 
	agent_id VARCHAR NOT NULL, 
	anomaly_score FLOAT NOT NULL, 
	is_anomalous BOOLEAN NOT NULL, 
	features JSON NOT NULL, 
	details TEXT, 
	detected_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE INDEX ix_anomaly_records_agent_id ON anomaly_records (agent_id);

CREATE TABLE approval_requests (
	id VARCHAR NOT NULL, 
	operation VARCHAR(255) NOT NULL, 
	payload JSON NOT NULL, 
	requested_by_agent_id VARCHAR, 
	reviewer_id VARCHAR, 
	status approvalstatus NOT NULL, 
	reviewer_notes TEXT, 
	requested_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITHOUT TIME ZONE, 
	expires_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(requested_by_agent_id) REFERENCES agents (id), 
	FOREIGN KEY(reviewer_id) REFERENCES users (id)
);

CREATE TABLE remediation_records (
	id VARCHAR NOT NULL, 
	finding_id VARCHAR, 
	approval_request_id VARCHAR, 
	proposed_action TEXT NOT NULL, 
	status remediationstatus NOT NULL, 
	execution_result JSON, 
	verification_result JSON, 
	proposed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	executed_at TIMESTAMP WITHOUT TIME ZONE, 
	verified_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(finding_id) REFERENCES security_findings (id), 
	FOREIGN KEY(approval_request_id) REFERENCES approval_requests (id)
);

CREATE INDEX ix_remediation_records_finding_id ON remediation_records (finding_id);
