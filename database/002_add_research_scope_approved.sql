BEGIN;

ALTER TABLE projects
DROP CONSTRAINT IF EXISTS projects_status_check;

ALTER TABLE projects
ADD CONSTRAINT projects_status_check
CHECK (
    status IN (
        'draft',
        'intake',
        'awaiting_research_approval',
        'research_scope_approved',
        'researching',
        'awaiting_experiment_approval',
        'experimenting',
        'awaiting_final_approval',
        'reporting',
        'completed',
        'archived',
        'cancelled',
        'failed'
    )
);

COMMIT;