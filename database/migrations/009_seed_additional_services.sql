-- Version: 009
-- Purpose: Add common campus services to existing installations.
-- Safe rerun: Each insert checks for an existing service code.
-- Rollback: DELETE FROM services WHERE service_code IN ('ADM', 'LIB', 'EXM', 'CERT', 'IT', 'MED');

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
