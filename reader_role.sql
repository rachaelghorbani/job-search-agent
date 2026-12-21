grant usage on schema public to agent_reader;
grant select on all tables in schema public to agent_reader;
alter default privileges in schema public grant select on tables to agent_reader;
