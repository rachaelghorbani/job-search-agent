DROP TABLE IF EXISTS notes;
DROP TABLE IF EXISTS applications;

CREATE TABLE applications (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company text NOT NULL,
    role text NOT NULL,
    status text NOT NULL CHECK (status IN ('saved', 'applied', 'recruiter screen', 'interviewing', 'rejected', 'offer')),
    applied_on date,
    next_step text,
    next_step_due date,
    salary_min integer,
    salary_max integer,
    remote boolean,
    source text,
    last_contact_on date,
    company_summary text,
    contact text
);

CREATE TABLE notes (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    application_id integer NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    body text NOT NULL,
    created_on date NOT NULL DEFAULT CURRENT_DATE
);