-- GAME CLUB — طرح پایگاه داده Supabase
-- این فایل را یک‌بار در SQL Editor همان پروژه اجرا کنید.

create extension if not exists pgcrypto;

-- ===== مدیران (فقط کاربرانی که اینجا هستند می‌توانند تغییر دهند) =====
create table if not exists public.admin_users (
  user_id uuid primary key references auth.users(id) on delete cascade
);

create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (select 1 from public.admin_users where user_id = auth.uid());
$$;

-- ===== بازی‌ها =====
create table if not exists public.games (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  developer text,
  release_year int,
  genre text,
  categories text[] not null default '{}',
  rating numeric(2,1) check (rating between 0 and 5),
  description text,
  platforms text[] not null default '{}',
  download_size text,
  cover_url text,
  video_url text,
  gallery text[] not null default '{}',
  official_store_url text,
  download_url text,
  min_specs jsonb,
  rec_specs jsonb,
  is_featured boolean not null default false,
  is_popular boolean not null default false,
  created_at timestamptz not null default now()
);

-- ===== لینک‌های پلتفرم‌ها =====
create table if not exists public.social_links (
  id uuid primary key default gen_random_uuid(),
  platform text not null check (platform in ('instagram','youtube','rubika','telegram','custom')),
  title text,
  url text not null,
  sort_order int not null default 0,
  enabled boolean not null default true
);

-- ===== تنظیمات سایت (مثلاً لوگو) =====
create table if not exists public.site_settings (
  key text primary key,
  value jsonb
);

-- ===== امنیت سطر (RLS) =====
alter table public.admin_users enable row level security;
alter table public.games enable row level security;
alter table public.social_links enable row level security;
alter table public.site_settings enable row level security;

create policy "admin self read" on public.admin_users
  for select to authenticated using (user_id = auth.uid());

create policy "games public read" on public.games
  for select using (true);
create policy "games admin write" on public.games
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

create policy "social public read" on public.social_links
  for select using (enabled or public.is_admin());
create policy "social admin write" on public.social_links
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

create policy "settings public read" on public.site_settings
  for select using (true);
create policy "settings admin write" on public.site_settings
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

-- ===== ذخیره‌سازی فایل (کاور، گالری، ویدیو، لوگو) =====
insert into storage.buckets (id, name, public)
values ('game-media', 'game-media', true), ('site-assets', 'site-assets', true)
on conflict (id) do nothing;

create policy "media public read" on storage.objects
  for select using (bucket_id in ('game-media', 'site-assets'));
create policy "media admin insert" on storage.objects
  for insert to authenticated with check (bucket_id in ('game-media', 'site-assets') and public.is_admin());
create policy "media admin update" on storage.objects
  for update to authenticated using (bucket_id in ('game-media', 'site-assets') and public.is_admin());
create policy "media admin delete" on storage.objects
  for delete to authenticated using (bucket_id in ('game-media', 'site-assets') and public.is_admin());

-- ===== نمونه بازی (خیالی؛ از پنل مدیریت ویرایش یا حذف کنید) =====
insert into public.games (title, developer, release_year, genre, categories, rating, description, platforms, download_size, min_specs, rec_specs, is_featured, is_popular) values
('Iron Horizon', 'Sample Studio', 2024, 'Action-Adventure', array['action','adventure'], 4.6,
 'توضیح نمونه — از پنل مدیریت ویرایش کنید.', array['PC','PS5'], '60 GB',
 '{"os":"Windows 10 64-bit","cpu":"Quad-core 3.0 GHz","gpu":"4 GB VRAM","ram_gb":8,"storage_gb":60}',
 '{"os":"Windows 11 64-bit","cpu":"6-core 3.6 GHz","gpu":"8 GB VRAM","ram_gb":16,"storage_gb":60}', true, true),
('Neon Circuit', 'Sample Studio', 2023, 'Racing', array['racing'], 4.3,
 'توضیح نمونه.', array['PC'], '35 GB',
 '{"os":"Windows 10 64-bit","cpu":"4-core 3.2 GHz","gpu":"4 GB VRAM","ram_gb":8,"storage_gb":35}',
 '{"os":"Windows 11 64-bit","cpu":"6-core 3.6 GHz","gpu":"8 GB VRAM","ram_gb":16,"storage_gb":35}', false, true),
('Harbor Tactics', 'Sample Studio', 2022, 'Strategy', array['strategy','simulation'], 4.1,
 'توضیح نمونه.', array['PC'], '18 GB',
 '{"os":"Windows 10 64-bit","cpu":"Dual-core 2.8 GHz","gpu":"2 GB VRAM","ram_gb":4,"storage_gb":18}',
 '{"os":"Windows 11 64-bit","cpu":"Quad-core 3.2 GHz","gpu":"4 GB VRAM","ram_gb":8,"storage_gb":18}', false, false),
('Hollow Depths', 'Sample Studio', 2025, 'Horror', array['horror','adventure'], 4.8,
 'توضیح نمونه.', array['PC','PS5'], '22 GB',
 '{"os":"Windows 10 64-bit","cpu":"Quad-core 3.0 GHz","gpu":"4 GB VRAM","ram_gb":8,"storage_gb":22}',
 '{"os":"Windows 11 64-bit","cpu":"6-core 3.4 GHz","gpu":"8 GB VRAM","ram_gb":16,"storage_gb":22}', false, true);

-- پیشنهاد بازی از کاربران (صفحه بازی‌ها). درج برای همه، مدیریت فقط برای مدیر.
create table if not exists public.game_requests (
  id uuid primary key default gen_random_uuid(),
  game_name text not null check (char_length(game_name) between 1 and 120),
  note text check (note is null or char_length(note) <= 1000),
  contact text check (contact is null or char_length(contact) <= 120),
  status text not null default 'new' check (status in ('new', 'done')),
  created_at timestamptz not null default now()
);
alter table public.game_requests enable row level security;
create policy "requests public insert" on public.game_requests for insert to anon, authenticated with check (true);
create policy "requests admin read" on public.game_requests for select to authenticated using (public.is_admin());
create policy "requests admin update" on public.game_requests for update to authenticated using (public.is_admin()) with check (public.is_admin());
create policy "requests admin delete" on public.game_requests for delete to authenticated using (public.is_admin());

-- حساب کاربری، علاقه‌مندی‌ها، بازی‌های اخیر، XP و نشان‌ها
alter table public.profiles add column if not exists username text;
alter table public.profiles add column if not exists avatar_url text;
alter table public.profiles add column if not exists pc_specs jsonb not null default '{}'::jsonb;
alter table public.profiles add column if not exists xp integer not null default 0;
alter table public.profiles drop constraint if exists profiles_username_format;
alter table public.profiles add constraint profiles_username_format check (username is null or username ~ '^[a-z0-9_]{3,20}$');
create unique index if not exists profiles_username_key on public.profiles (username) where username is not null;
revoke update on public.profiles from authenticated;
grant update (display_name, username, avatar_url, language, last_seen, pc_specs) on public.profiles to authenticated;

create table if not exists public.user_favorites (
  user_id uuid not null references auth.users(id) on delete cascade,
  game_id uuid not null references public.games(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (user_id, game_id)
);
alter table public.user_favorites enable row level security;
create policy "favorites own all" on public.user_favorites for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

create table if not exists public.user_recent_games (
  user_id uuid not null references auth.users(id) on delete cascade,
  game_id uuid not null references public.games(id) on delete cascade,
  viewed_at timestamptz not null default now(),
  primary key (user_id, game_id)
);
alter table public.user_recent_games enable row level security;
create policy "recent own all" on public.user_recent_games for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

create table if not exists public.xp_events (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  action text not null,
  game_id uuid,
  points integer not null,
  day date not null,
  created_at timestamptz not null default now()
);
create unique index if not exists xp_events_once on public.xp_events
  (user_id, action, coalesce(game_id, '00000000-0000-0000-0000-000000000000'::uuid), day);
alter table public.xp_events enable row level security;
create policy "xp own read" on public.xp_events for select to authenticated using (user_id = auth.uid());

-- امتیاز فقط از این تابع اضافه می‌شود؛ هر اقدام یک بار (روزانه یا همیشگی) و سقف روزانه ۶۰ XP دارد.
create or replace function public.award_xp(p_action text, p_game uuid default null)
returns integer language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  pts integer;
  once_ever boolean;
  d date;
  spent integer;
  n integer;
  daily_cap constant integer := 60;
begin
  if uid is null then raise exception 'not signed in'; end if;
  select v.pts, v.once_ever into pts, once_ever
  from (values ('view', 2, false), ('download', 5, false), ('rate', 5, true), ('favorite', 3, true), ('profile', 10, true), ('compat', 3, false))
    as v(action, pts, once_ever)
  where v.action = p_action;
  if pts is null then raise exception 'unknown action'; end if;
  if p_action in ('view', 'download', 'rate', 'favorite') and p_game is null then raise exception 'game required'; end if;
  select coalesce(sum(points), 0) into spent from public.xp_events where user_id = uid and created_at >= date_trunc('day', now());
  if spent >= daily_cap then return 0; end if;
  d := case when once_ever then date '1970-01-01' else current_date end;
  insert into public.xp_events (user_id, action, game_id, points, day) values (uid, p_action, p_game, pts, d) on conflict do nothing;
  get diagnostics n = row_count;
  if n = 0 then return 0; end if;
  update public.profiles set xp = xp + pts where id = uid;
  return pts;
end;
$$;
revoke all on function public.award_xp(text, uuid) from public;
grant execute on function public.award_xp(text, uuid) to authenticated;

-- سخت‌گیری دسترسی توابع SECURITY DEFINER
revoke execute on function public.handle_new_user() from public, anon, authenticated;
revoke execute on function public.refresh_game_rating() from public, anon, authenticated;
revoke execute on function public.award_xp(text, uuid) from anon;
