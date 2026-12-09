-- Create public Supabase Storage bucket for distributing QRDrop releases.
-- Public buckets allow anyone with the public URL to download release archives
-- and installers, while uploads/updates/deletes remain restricted to service_role.

insert into storage.buckets (
  id,
  name,
  public,
  file_size_limit,
  allowed_mime_types
)
values (
  'qrdrop-releases',
  'qrdrop-releases',
  true,
  52428800,
  array[
    'application/gzip',
    'application/x-gzip',
    'application/zip',
    'text/x-shellscript',
    'text/plain',
    'application/octet-stream'
  ]
)
on conflict (id) do update
set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;
