-- NUVORA schema. Runs on Supabase or any Postgres 15+.
create extension if not exists pgcrypto;
create extension if not exists btree_gist;

create table roles (
  key text primary key,
  label text not null,
  permissions jsonb not null default '[]'
);
insert into roles(key,label,permissions) values
 ('client','Client','[]'),
 ('manager','Manager','["reservations.manage","reservations.price","payments.record","hr.manage","hr.documents","inventory.manage"]'),
 ('admin','Administrator','["*"]');

create table files (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('public_image','employee_document','employee_photo','expense_document')),
  path text not null unique,
  mime text not null,
  size int not null,
  original_name text not null,
  uploaded_by uuid,
  created_at timestamptz not null default now()
);

create table users (
  id uuid primary key default gen_random_uuid(),
  email text not null,
  password_hash text not null,
  full_name text not null,
  phone text,
  role text not null references roles(key),
  permissions jsonb,            -- null = role defaults
  status text not null default 'active' check (status in ('active','suspended')),
  locale text not null default 'en',
  last_login_at timestamptz,
  created_at timestamptz not null default now()
);
create unique index users_email_uq on users (lower(email));
alter table files add foreign key (uploaded_by) references users(id) on delete set null;

create table managers (
  user_id uuid primary key references users(id) on delete cascade,
  job_title text,
  created_by uuid references users(id) on delete set null
);

create table clients (
  id uuid primary key default gen_random_uuid(),
  user_id uuid unique references users(id) on delete set null,
  full_name text not null,
  email text not null,
  phone text,
  country text,
  created_at timestamptz not null default now()
);
create unique index clients_email_uq on clients (lower(email));

create table sessions (
  token_hash text primary key,
  user_id uuid not null references users(id) on delete cascade,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null
);
create index on sessions(user_id);
create table password_resets (
  token_hash text primary key,
  user_id uuid not null references users(id) on delete cascade,
  expires_at timestamptz not null,
  used_at timestamptz
);

create table room_categories (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique,
  name text not null,
  description text not null default '',
  images jsonb not null default '[]',
  amenities jsonb not null default '[]',
  max_occupancy int not null check (max_occupancy > 0),
  beds text not null default '1 double bed',
  bed_count int not null default 1,
  size_m2 int not null default 20,
  base_price numeric(12,2) not null check (base_price >= 0),
  featured boolean not null default false,
  active boolean not null default true,
  sort int not null default 0,
  i18n jsonb not null default '{}',
  created_at timestamptz not null default now()
);

create table rooms (
  id uuid primary key default gen_random_uuid(),
  number text not null unique,
  floor int not null default 0,
  category_id uuid not null references room_categories(id),
  status text not null default 'active' check (status in ('active','maintenance','inactive')),
  notes text,
  created_at timestamptz not null default now()
);
create index on rooms(category_id);

create table seasonal_rates (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  category_id uuid references room_categories(id) on delete cascade, -- null = all categories
  kind text not null default 'season' check (kind in ('high_season','low_season','season','weekend','holiday','special')),
  start_date date,
  end_date date,
  weekdays jsonb not null default '[]',   -- ISO weekdays 1..7, empty = every day
  adjust_type text not null check (adjust_type in ('percent','fixed','override')),
  value numeric(12,2) not null,
  priority int not null default 0,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  check (start_date is null or end_date is null or end_date >= start_date)
);

create table meal_plans (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  description text not null default '',
  includes jsonb not null default '[]',
  price_adult numeric(12,2) not null default 0 check (price_adult >= 0),
  price_child numeric(12,2) not null default 0 check (price_child >= 0),
  active boolean not null default true,
  sort int not null default 0,
  i18n jsonb not null default '{}',
  created_at timestamptz not null default now()
);

create table services (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  description text not null default '',
  icon text not null default 'Sparkles',
  price numeric(12,2) not null default 0 check (price >= 0),
  unit text not null default 'stay' check (unit in ('stay','night','person','person_night','unit')),
  max_quantity int not null default 1 check (max_quantity >= 1),
  min_notice_days int not null default 0,
  available_from date,
  available_to date,
  active boolean not null default true,
  sort int not null default 0,
  i18n jsonb not null default '{}',
  created_at timestamptz not null default now()
);

create table taxes (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  type text not null check (type in ('percent','person_night','stay')),
  value numeric(12,2) not null check (value >= 0),
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table promo_codes (
  id uuid primary key default gen_random_uuid(),
  code text not null,
  type text not null check (type in ('percent','fixed')),
  value numeric(12,2) not null check (value > 0),
  starts_on date,
  ends_on date,
  max_uses int,
  per_client_limit int,
  min_nights int not null default 0,
  min_total numeric(12,2) not null default 0,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  check (type <> 'percent' or value <= 100)
);
create unique index promo_codes_uq on promo_codes (upper(code));

create table promotions (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('popup','banner')),
  template text not null default 'classic' check (template in ('classic','split','midnight','coastal')),
  title text not null,
  description text not null default '',
  image text,
  discount_percent int check (discount_percent between 1 and 100),
  promo_code_id uuid references promo_codes(id) on delete set null,
  cta_label text,
  cta_url text,
  placement text not null default 'home' check (placement in ('home','rooms','all')),
  audience text not null default 'all' check (audience in ('all','visitors','clients','returning')),
  starts_on date,
  ends_on date,
  active boolean not null default false,
  i18n jsonb not null default '{}',
  created_at timestamptz not null default now(),
  check (starts_on is null or ends_on is null or ends_on >= starts_on)
);

create table reservations (
  id uuid primary key default gen_random_uuid(),
  reference text not null unique,
  client_id uuid not null references clients(id),
  user_id uuid references users(id) on delete set null,  -- account that owns the booking
  status text not null default 'pending' check (status in
    ('pending','under_review','awaiting_customer','confirmed','rejected','cancelled','completed')),
  contact_name text not null,
  contact_email text not null,
  contact_phone text not null,
  contact_country text,
  special_requests text,
  arrival_time text,
  arrival date not null,
  departure date not null,
  promo_code_id uuid references promo_codes(id) on delete set null,
  promo_code text,
  room_total numeric(12,2) not null default 0,
  meal_total numeric(12,2) not null default 0,
  service_total numeric(12,2) not null default 0,
  subtotal numeric(12,2) not null default 0,
  discount numeric(12,2) not null default 0,
  adjustment numeric(12,2) not null default 0,
  adjustment_reason text,
  tax_total numeric(12,2) not null default 0,
  total numeric(12,2) not null default 0 check (total >= 0),
  tax_lines jsonb not null default '[]',
  payment_status text not null default 'unpaid' check (payment_status in ('unpaid','partial','paid','refunded')),
  original_request jsonb not null,        -- never modified after submission
  decision_reason text,
  cancellation_fee numeric(12,2),
  cancelled_by text,
  checked_in_at timestamptz,
  checked_out_at timestamptz,
  holds_rooms boolean not null default false,  -- a confirmed stay keeps its rooms while a proposal awaits an answer
  is_demo boolean not null default false,
  locale text not null default 'en',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on reservations(status);
create index on reservations(arrival, departure);
create index on reservations(user_id);
create index on reservations(client_id);

create table reservation_items (
  id uuid primary key default gen_random_uuid(),
  reservation_id uuid not null references reservations(id) on delete cascade,
  category_id uuid not null references room_categories(id),
  check_in date not null,
  check_out date not null,
  adults int not null check (adults >= 1),
  children int not null default 0 check (children >= 0),
  quantity int not null default 1 check (quantity >= 1),
  meal_plan_id uuid not null references meal_plans(id),
  room_total numeric(12,2) not null,
  meal_total numeric(12,2) not null,
  service_total numeric(12,2) not null,
  total numeric(12,2) not null,
  lines jsonb not null default '[]',
  sort int not null default 0,
  check (check_out > check_in)
);
create index on reservation_items(reservation_id);
create index on reservation_items(category_id, check_in, check_out);

create table reservation_item_services (
  id uuid primary key default gen_random_uuid(),
  item_id uuid not null references reservation_items(id) on delete cascade,
  service_id uuid not null references services(id),
  quantity int not null default 1,
  unit_price numeric(12,2) not null,
  total numeric(12,2) not null
);
create index on reservation_item_services(item_id);

-- Physical room allocation. The exclusion constraint makes giving one room to two stays impossible.
create table room_assignments (
  id uuid primary key default gen_random_uuid(),
  item_id uuid not null references reservation_items(id) on delete cascade,
  room_id uuid not null references rooms(id),
  stay daterange not null,
  exclude using gist (room_id with =, stay with &&)
);
create index on room_assignments(item_id);

create table reservation_changes (
  id uuid primary key default gen_random_uuid(),
  reservation_id uuid not null references reservations(id) on delete cascade,
  kind text not null check (kind in ('manager_proposal','manager_correction','client_request')),
  status text not null default 'pending' check (status in ('pending','approved','declined','applied','superseded')),
  before jsonb not null,
  proposed jsonb not null,
  message text,
  response text,
  created_by uuid references users(id) on delete set null,
  created_by_label text not null,
  created_at timestamptz not null default now(),
  decided_at timestamptz
);
create unique index one_pending_change on reservation_changes(reservation_id) where status = 'pending';

create table reservation_messages (
  id uuid primary key default gen_random_uuid(),
  reservation_id uuid not null references reservations(id) on delete cascade,
  author text not null check (author in ('client','staff')),
  author_label text not null,
  body text not null,
  created_at timestamptz not null default now()
);
create index on reservation_messages(reservation_id);

create table payments (
  id uuid primary key default gen_random_uuid(),
  reservation_id uuid references reservations(id),
  kind text not null check (kind in ('payment','deposit','refund')),
  method text not null check (method in ('cash','bank_transfer','card')),
  amount numeric(12,2) not null check (amount > 0),
  source text not null default 'reservation' check (source in ('reservation','other')),
  external_ref text,
  note text,
  paid_on date not null default current_date,
  is_demo boolean not null default false,
  recorded_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now(),
  check ((source = 'reservation') = (reservation_id is not null))
);
create index on payments(reservation_id);
create index on payments(paid_on);

create table expenses (
  id uuid primary key default gen_random_uuid(),
  category text not null,
  amount numeric(12,2) not null check (amount > 0),
  spent_on date not null,
  description text not null default '',
  vendor text,
  file_id uuid references files(id) on delete set null,
  is_demo boolean not null default false,
  created_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);
create index on expenses(spent_on);

create table employees (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  full_name text not null,
  position text not null,
  department text not null check (department in ('reception','housekeeping','restaurant','kitchen','maintenance','security','management')),
  email text,
  phone text,
  status text not null default 'active' check (status in ('active','on_leave','inactive')),
  hired_on date,
  photo_id uuid references files(id) on delete set null,
  created_at timestamptz not null default now()
);

create table absence_records (
  id uuid primary key default gen_random_uuid(),
  employee_id uuid not null references employees(id) on delete cascade,
  type text not null check (type in ('medical','annual_leave','family','unpaid_leave','administrative','other')),
  start_date date not null,
  return_date date not null,              -- first day back at work
  reason text,
  notes text,
  approval text not null default 'pending' check (approval in ('pending','approved','rejected')),
  justified boolean not null default false,
  document_deadline date,
  decided_by uuid references users(id) on delete set null,
  decided_at timestamptz,
  created_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now(),
  check (return_date > start_date),
  check (not justified or approval = 'approved')   -- never justified without approval
);
create index on absence_records(employee_id);

create table attendance (
  id uuid primary key default gen_random_uuid(),
  employee_id uuid not null references employees(id) on delete cascade,
  day date not null,
  status text not null check (status in ('present','absent','leave')),
  check_in time,
  check_out time,
  late boolean not null default false,
  left_early boolean not null default false,
  note text,
  absence_id uuid references absence_records(id) on delete set null,
  recorded_by uuid references users(id) on delete set null,
  updated_at timestamptz not null default now(),
  unique (employee_id, day)
);
create index on attendance(day);

create table employee_documents (
  id uuid primary key default gen_random_uuid(),
  employee_id uuid not null references employees(id) on delete cascade,
  absence_id uuid references absence_records(id) on delete cascade,
  file_id uuid not null references files(id) on delete cascade,
  type text not null check (type in ('medical_certificate','doctor_document','administrative','other')),
  expires_on date,
  notes text,
  uploaded_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);

create table reviews (
  id uuid primary key default gen_random_uuid(),
  reservation_id uuid not null unique references reservations(id) on delete cascade,
  author_name text not null,
  rating int not null check (rating between 1 and 5),
  title text not null default '',
  body text not null,
  status text not null default 'pending' check (status in ('pending','approved','rejected')),
  is_demo boolean not null default false,
  created_at timestamptz not null default now()
);

create table notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id) on delete cascade,  -- one person, or
  permission text,                                       -- all staff holding a permission
  type text not null,
  title text not null,
  body text not null default '',
  link text,
  dedupe_key text unique,
  created_at timestamptz not null default now(),
  check (user_id is not null or permission is not null)
);
create index on notifications(created_at desc);
create table notification_reads (
  notification_id uuid references notifications(id) on delete cascade,
  user_id uuid references users(id) on delete cascade,
  primary key (notification_id, user_id)
);

create table audit_logs (
  id bigint generated always as identity primary key,
  user_id uuid references users(id) on delete set null,
  user_label text not null,
  role text not null,
  action text not null,
  entity text not null,
  entity_id text,
  entity_label text,
  before jsonb,
  after jsonb,
  created_at timestamptz not null default now()
);
create index on audit_logs(created_at desc);
create index on audit_logs(entity, entity_id);

create table inventory_items (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  category text not null check (category in ('restaurant','cleaning','amenities','maintenance','other')),
  unit text not null default 'pcs',
  quantity numeric(12,2) not null default 0 check (quantity >= 0),
  min_quantity numeric(12,2) not null default 0,
  created_at timestamptz not null default now()
);
create table inventory_movements (
  id uuid primary key default gen_random_uuid(),
  item_id uuid not null references inventory_items(id) on delete cascade,
  delta numeric(12,2) not null,
  reason text not null default '',
  created_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);

create table email_log (
  id uuid primary key default gen_random_uuid(),
  recipient text not null,
  subject text not null,
  status text not null,      -- sent | failed | not_sent
  detail text,
  created_at timestamptz not null default now()
);

create table settings (
  key text primary key,
  value jsonb not null
);

-- Supabase exposes the public schema through its auto-generated API. NUVORA only talks to the
-- database through its own backend, so row level security is on with no policies: the anon and
-- authenticated API keys can read nothing.
do $$ declare t text; begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;
