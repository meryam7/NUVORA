-- Guests book with their details only; just administrators and managers sign in.
-- Any guest account that was created is closed. Its bookings and client record are kept.
delete from sessions where user_id in (select id from users where role = 'client');
delete from password_resets where user_id in (select id from users where role = 'client');
update users set status = 'suspended' where role = 'client';
-- Offers aimed at signed-in guests have no audience any more; the rest are for everyone.
update promotions set active = false where audience in ('clients', 'returning');
update promotions set audience = 'all' where audience <> 'all';
