-- The one-command runner (python -m pipeline run) records each stage it runs:
-- which election it was for and, when a stage failed, why.
alter table pipeline_run add column if not exists election text;
alter table pipeline_run add column if not exists error text;
create index if not exists pipeline_run_latest on pipeline_run (election, stage, started_at desc);
