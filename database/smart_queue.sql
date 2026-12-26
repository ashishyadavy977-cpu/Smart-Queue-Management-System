PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT UNIQUE,
    password_hash TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TEXT,
    CHECK (is_active = 0 OR password_hash IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS admins (
    admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'admin'
        CHECK (role IN ('admin', 'super_admin')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS services (
    service_id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS counters (
    counter_id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id INTEGER NOT NULL REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    counter_code TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (service_id, counter_code),
    UNIQUE (service_id, name),
    UNIQUE (service_id, counter_id)
);

CREATE TABLE IF NOT EXISTS tokens (
    token_id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id INTEGER NOT NULL REFERENCES services (service_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    token_date TEXT NOT NULL,
    token_number INTEGER NOT NULL,
    user_id INTEGER REFERENCES users (user_id)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    counter_id INTEGER,
    priority_type TEXT NOT NULL DEFAULT 'normal'
        CHECK (priority_type IN ('normal', 'senior', 'emergency')),
    status TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting', 'serving', 'completed', 'skipped', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    called_at TEXT,
    completed_at TEXT,
    active_user_id INTEGER GENERATED ALWAYS AS (
        CASE WHEN user_id IS NOT NULL AND status IN ('waiting', 'serving')
        THEN user_id ELSE NULL END
    ) STORED,
    UNIQUE (service_id, token_date, token_number),
    UNIQUE (service_id, active_user_id),
    FOREIGN KEY (service_id, counter_id) REFERENCES counters (service_id, counter_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_tokens_queue
    ON tokens (service_id, token_date, status, priority_type, created_at);
CREATE INDEX IF NOT EXISTS idx_tokens_counter_status ON tokens (counter_id, status);
CREATE INDEX IF NOT EXISTS idx_tokens_user ON tokens (user_id);

CREATE TABLE IF NOT EXISTS queue_history (
    queue_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER NOT NULL REFERENCES tokens (token_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    event_type TEXT NOT NULL CHECK (event_type IN (
        'created', 'called', 'completed', 'skipped', 'cancelled', 'requeued',
        'priority_changed', 'counter_assigned'
    )),
    status TEXT NOT NULL CHECK (status IN (
        'waiting', 'serving', 'completed', 'skipped', 'cancelled'
    )),
    counter_id INTEGER REFERENCES counters (counter_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    changed_by_user_id INTEGER REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    note TEXT,
    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_queue_history_token_time
    ON queue_history (token_id, changed_at);
CREATE INDEX IF NOT EXISTS idx_queue_history_actor ON queue_history (changed_by_user_id);

INSERT INTO services (service_code, name, description)
SELECT 'GEN', 'General Enquiry', 'General information and assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'GEN');
INSERT INTO services (service_code, name, description)
SELECT 'STU', 'Student Services', 'Student records and academic assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'STU');
INSERT INTO services (service_code, name, description)
SELECT 'FEE', 'Fee Payment', 'Student fee and payment assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'FEE');
INSERT INTO services (service_code, name, description)
SELECT 'ADM', 'Admissions', 'Applications, enrollment, and course admission support'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'ADM');
INSERT INTO services (service_code, name, description)
SELECT 'LIB', 'Library Services', 'Borrowing, returns, study resources, and library assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'LIB');
INSERT INTO services (service_code, name, description)
SELECT 'EXM', 'Examination Services', 'Exam schedules, registration, results, and rechecking'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'EXM');
INSERT INTO services (service_code, name, description)
SELECT 'CERT', 'Certificates', 'Certificate requests, transcripts, and verification documents'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'CERT');
INSERT INTO services (service_code, name, description)
SELECT 'IT', 'IT Support', 'Account, portal, Wi-Fi, device, and technical assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'IT');
INSERT INTO services (service_code, name, description)
SELECT 'MED', 'Medical Services', 'Basic campus medical and health assistance'
WHERE NOT EXISTS (SELECT 1 FROM services WHERE service_code = 'MED');
INSERT INTO users (full_name, email, password_hash, is_active)
SELECT 'Sample Queue Administrator', 'queue-admin@example.test', NULL, FALSE
WHERE NOT EXISTS (SELECT 1 FROM users WHERE email = 'queue-admin@example.test');
INSERT INTO admins (user_id, role)
SELECT user_id, 'super_admin' FROM users
WHERE email = 'queue-admin@example.test'
  AND NOT EXISTS (
      SELECT 1 FROM admins WHERE admins.user_id = users.user_id
  );
