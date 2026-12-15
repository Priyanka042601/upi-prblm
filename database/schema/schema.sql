-- MuleShield AI PostgreSQL Schema Reference (Managed by SQLAlchemy + Alembic)

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'investigator',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    fcm_token VARCHAR(512),
    notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS accounts (
    id SERIAL PRIMARY KEY,
    account_id VARCHAR(64) UNIQUE NOT NULL,
    holder_name VARCHAR(120) NOT NULL,
    upi_handle VARCHAR(120) UNIQUE NOT NULL,
    bank_code VARCHAR(16) NOT NULL,
    ifsc_code VARCHAR(20) NOT NULL,
    account_type VARCHAR(32) NOT NULL DEFAULT 'savings',
    balance DOUBLE PRECISION NOT NULL DEFAULT 25000.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ground_truth_is_mule BOOLEAN NOT NULL DEFAULT FALSE,
    ground_truth_scenario VARCHAR(64) NOT NULL DEFAULT 'normal',
    ground_truth_ring_id VARCHAR(64),
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    transaction_id VARCHAR(64) UNIQUE NOT NULL,
    sender_account_id VARCHAR(64) NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
    receiver_account_id VARCHAR(64) NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
    amount DOUBLE PRECISION NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'INR',
    channel VARCHAR(32) NOT NULL DEFAULT 'UPI',
    timestamp TIMESTAMPTZ NOT NULL,
    reference_note VARCHAR(255),
    ground_truth_is_fraud BOOLEAN NOT NULL DEFAULT FALSE,
    ground_truth_scenario VARCHAR(64) NOT NULL DEFAULT 'normal',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS ix_tx_sender_receiver_ts
    ON transactions(sender_account_id, receiver_account_id, timestamp);
