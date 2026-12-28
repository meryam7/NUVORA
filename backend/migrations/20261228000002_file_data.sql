-- Uploaded files live in the database: app hosts such as Render's free plan have no permanent disk.
create table file_data (
  file_id uuid primary key references files(id) on delete cascade,
  data bytea not null
);
alter table file_data enable row level security;
